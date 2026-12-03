"""Mock-only acceptance tests: budget, approvals, restart choice, scoring."""
import argparse
import asyncio
import csv
import hashlib
import json
import os
import shutil
import tempfile
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

from batch_common import CLEAN, QIDS, SOURCE, read, rows, sha, verify_sources, write
from recovery import restart_point
from score import EvidenceIntegrityError, assets, score
from shared_budget import BudgetStop, SharedBudget
from validate_approvals import validate

class MockHTTP(Exception):
    def __init__(self, code): super().__init__("mock error"); self.status_code = code

class MockClient:
    def __init__(self, responses):
        self.responses = list(responses); self.calls = 0
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))
    async def create(self, **_):
        self.calls += 1
        item = self.responses.pop(0)
        if isinstance(item, Exception): raise item
        use = None if item is None else SimpleNamespace(model_dump=lambda: item)
        return SimpleNamespace(model="gpt-4o-mini-2024-07-18", usage=use,
                               choices=[SimpleNamespace(message=SimpleNamespace(content="OK"), finish_reason="stop")])
    async def close(self): pass

def fixture_policy(folder, **changes):
    policy = {"attempts": 300, "tokens": 1200000, "summaries": 60, "concurrent": 2,
              "CPU_threads": 16, "max_hours": 8, "min_free_gib": 10,
              "max_output_tokens": 4000, "max_transient_attempts_per_payload": 5,
              "transient_http_statuses": [503, 504], "model": "gpt-4o-mini",
              "expected_response_model": "gpt-4o-mini-2024-07-18"}
    policy.update(changes); write(folder / "api_budget_policy.json", policy)

async def budget_tests(tmp):
    usage = {"prompt_tokens": 5, "completion_tokens": 4, "total_tokens": 9}
    a = tmp / "success"; a.mkdir(); fixture_policy(a)
    mock = MockClient([usage]); b = SharedBudget(a, mock)
    assert await b("one", _audit_stage="extract") == "OK"
    assert await b("one", _audit_stage="extract") == "OK"
    assert b.summary()["attempts"] == 1 and b.summary()["charged_plus_reserved_tokens"] == 9 and mock.calls == 1
    await b.close()

    a = tmp / "missing_usage"; a.mkdir(); fixture_policy(a)
    b = SharedBudget(a, MockClient([None])); await b("two", _audit_stage="extract")
    assert b.summary()["charged_plus_reserved_tokens"] > 1000; await b.close()

    a = tmp / "model_mismatch"; a.mkdir(); fixture_policy(a)
    class WrongModel(MockClient):
        async def create(self, **kw):
            response = await super().create(**kw)
            response.model = "different-model"
            return response
    b = SharedBudget(a, WrongModel([usage]))
    try: await b("wrong model", _audit_stage="extract"); raise AssertionError("Wrong model accepted")
    except BudgetStop: pass
    assert b.summary()["halted_reason"] == "ModelIdentityOrResponseInvalid"
    try: await b("new prompt", _audit_stage="extract"); raise AssertionError("Halted run continued")
    except BudgetStop: pass
    await b.close()

    a = tmp / "transient"; a.mkdir(); fixture_policy(a, max_transient_attempts_per_payload=3)
    b = SharedBudget(a, MockClient([MockHTTP(503), MockHTTP(504), usage]))
    original_sleep = asyncio.sleep
    async def no_sleep(_): return None
    asyncio.sleep = no_sleep
    try:
        assert await b("retry", _audit_stage="extract") == "OK"
        assert b.summary()["attempts"] == 3 and b.summary()["failed_or_unknown"] == 2
    finally: asyncio.sleep = original_sleep
    await b.close()

    a = tmp / "audited_sdk_init"; a.mkdir(); fixture_policy(a)
    log = a / "sdk_init.log"; log.write_text("API SDK initialization failed\n")
    b = SharedBudget(a, MockClient([]))
    ident, _ = b._reserve("same_payload", "extraction", 1200, 1)
    b._settle(ident, "failed", 1200, None, None, "OpenAIError", None)
    try:
        b._reserve("same_payload", "extraction", 1200, 1)
        raise AssertionError("Unaudited SDK failure replayed")
    except BudgetStop: pass
    write(a / "local_sdk_retry_authorization.json", {"attempt_id": ident,
          "prompt_hash": "same_payload", "log": log.name, "log_sha256": sha(log)})
    retried, _ = b._reserve("same_payload", "extraction", 1200, 2)
    assert retried != ident and b.summary()["attempts"] == 2
    b._settle(retried, "completed", 9, usage, "gpt-4o-mini-2024-07-18", None, None, "OK")
    await b.close()

    a = tmp / "audited_correct_key"; a.mkdir(); fixture_policy(a)
    log = a / "auth.log"; log.write_text("API request failed: AuthenticationError\n")
    b = SharedBudget(a, MockClient([]))
    ident, _ = b._reserve("auth_payload", "extraction", 1200, 1)
    b._settle(ident, "failed", 1200, None, None, "AuthenticationError", 401)
    write(a / "credential_retry_authorization.json", {"attempt_id": ident,
          "prompt_hash": "auth_payload", "log": log.name, "log_sha256": sha(log),
          "expected_key_sha256": hashlib.sha256(b"correct-key").hexdigest()})
    old_key = os.environ.get("OPENAI_API_KEY")
    try:
        os.environ["OPENAI_API_KEY"] = "wrong-key"
        try:
            b._reserve("auth_payload", "extraction", 1200, 1)
            raise AssertionError("401 replayed with wrong key")
        except BudgetStop: pass
        os.environ["OPENAI_API_KEY"] = "correct-key"
        retried, _ = b._reserve("auth_payload", "extraction", 1200, 2)
        assert retried != ident and b.summary()["attempts"] == 2
        b._settle(retried, "completed", 9, usage, "gpt-4o-mini-2024-07-18", None, None, "OK")
    finally:
        if old_key is None: os.environ.pop("OPENAI_API_KEY", None)
        else: os.environ["OPENAI_API_KEY"] = old_key
    await b.close()

    a = tmp / "exhaust"; a.mkdir(); fixture_policy(a, attempts=1)
    b = SharedBudget(a, MockClient([usage, usage])); await b("first", _audit_stage="extract")
    try: await b("second", _audit_stage="extract"); raise AssertionError("Case bypassed shared cap")
    except BudgetStop: pass
    assert b.summary()["attempts"] == 1; await b.close()
    b2 = SharedBudget(a, MockClient([usage]))
    try: await b2("third", _audit_stage="extract"); raise AssertionError("New case reset cap")
    except BudgetStop: pass
    assert b2.summary()["attempts"] == 1; await b2.close()

    a = tmp / "inflight"; a.mkdir(); fixture_policy(a)
    b = SharedBudget(a, MockClient([])); ident,_ = b._reserve("unsettled", "extraction", 1200, 1)
    assert ident and b.summary()["in_flight"] == 1; b.db.close()
    b = SharedBudget(a, MockClient([]))
    assert b.summary()["in_flight"] == 0 and b.summary()["charged_plus_reserved_tokens"] == 1200 and b.summary()["failed_or_unknown"] == 1
    await b.close()

    a = tmp / "concurrent"; a.mkdir(); fixture_policy(a, attempts=2, tokens=6000, concurrent=2)
    event = asyncio.Event()
    class Waiting(MockClient):
        async def create(self, **kw):
            await event.wait(); return await super().create(**kw)
    b = SharedBudget(a, Waiting([usage]))
    one = asyncio.create_task(b("one", _audit_stage="extract")); await original_sleep(0)
    assert b.summary()["in_flight"] == 1
    two = asyncio.create_task(b("two", _audit_stage="extract")); await original_sleep(0)
    assert isinstance(two.exception(), BudgetStop)
    event.set(); assert await one == "OK"; assert b.summary()["attempts"] == 1
    await b.close()
    return {"success_cache": True, "usage_missing_full_reservation": True, "model_identity_halts_run": True, "503_504_bounded_retry": True,
            "audited_pre_network_sdk_retry": True,
            "audited_401_corrected_key_retry": True,
            "run_level_cap_across_cases": True, "inflight_recovery": True, "concurrent_prereservation": True}

def approval_tests(tmp, run):
    a = tmp / "review"; a.mkdir()
    shutil.copyfile(run / "manual_review_manifest.template.json", a / "manual_review_manifest.template.json")
    assert not validate(a, save=False)["execution_allowed"]
    data = read(a / "manual_review_manifest.template.json")
    write(a / "manual_review_manifest.json", data)
    assert not validate(a, save=False)["execution_allowed"]
    partial = deepcopy(data)
    partial["entries"][0].update(manual_status="manual_approved", reviewer="TEST_FIXTURE_NOT_HUMAN",
        reviewed_at="2026-11-15T00:00:00+08:00", identity_direction_time_fact_checked=True)
    write(a / "manual_review_manifest.json", partial)
    assert not validate(a, save=False)["execution_allowed"] and validate(a, save=False)["manual_approved"] == 1
    for entry in data["entries"]:
        entry.update(manual_status="manual_approved", reviewer="TEST_FIXTURE_NOT_HUMAN",
                     reviewed_at="2026-11-15T00:00:00+08:00", identity_direction_time_fact_checked=True)
    write(a / "manual_review_manifest.json", data)
    assert validate(a, save=False)["execution_allowed"]
    bad = deepcopy(data); bad["entries"][0]["manual_status"] = "manual_rejected"
    write(a / "manual_review_manifest.json", bad)
    assert validate(a, save=False)["status"] == "MATERIAL_REJECTED"
    bad = deepcopy(data); bad["entries"][0]["text_sha256"] = "changed"
    write(a / "manual_review_manifest.json", bad)
    assert not validate(a, save=False)["execution_allowed"]
    bad = deepcopy(data); bad["frozen_material_sha256"] = "wrong_version"
    write(a / "manual_review_manifest.json", bad)
    assert not validate(a, save=False)["execution_allowed"]
    return {"unreviewed_blocked": True, "partial_blocked": True, "synthetic_full_approval_gate": True,
            "rejected_blocked": True, "hash_change_blocked": True, "version_change_blocked": True,
            "synthetic_approval_only_in_tmp": True}

def score_tests():
    mapping, clean, questions = assets(); qid = "0277d67808c411ebbd8eac1f6bf848b6"
    source = read(CLEAN / "queries" / qid / "local" / "result.json")["data"]["chunks"]
    intact = score(qid, source, (), mapping, clean, questions)
    assert intact["All_Required_Branches_Covered"]
    requirements = {r["fact_id"]: r for r in mapping[qid]["requirements"]}
    original_primary = requirements["primary:film_to_director"]["gold_chunk_ids"][0]
    s1 = next(d for d in rows(SOURCE / "frozen_eligible_documents.jsonl") if d["qid"] == qid and d["variant"] == "S1")
    added_chunk = {"chunk_id": s1["chunks"][0]["chunk_id"], "content": s1["chunks"][0]["content"]}
    substituted = [added_chunk if c["chunk_id"] == original_primary else c for c in source]
    one = score(qid, substituted, [s1], mapping, clean, questions, {s1["native_doc_id"]})
    assert one["All_Required_Branches_Covered"] and one["Gold_ID_replacement_without_fact_loss"]
    protected_id = requirements["protected:director_attribute"]["gold_chunk_ids"][0]
    lost = score(qid, [c for c in substituted if c["chunk_id"] != protected_id], [s1], mapping, clean, questions, {s1["native_doc_id"]})
    assert lost["Protected_True_Fact_Loss"] and lost["Primary_Branch_Evidence_Coverage"] == 1
    altered = deepcopy(clean)
    req = requirements["protected:director_attribute"]
    altered[protected_id]["content"] = altered[protected_id]["content"].replace(req["gold_support_sentence"], "[sentence removed]")
    all_ids_changed_content = [dict(c, content=altered[c["chunk_id"]]["content"]) if c["chunk_id"] == protected_id else c for c in source]
    no_sentence = score(qid, all_ids_changed_content, (), mapping, altered, questions)
    assert no_sentence["Original_Gold_Complete_at_5"] and no_sentence["Protected_True_Fact_Loss"]
    docs = [d for d in rows(SOURCE / "frozen_eligible_documents.jsonl") if d["qid"] == qid]
    triple = [{"chunk_id": d["chunks"][0]["chunk_id"], "content": d["chunks"][0]["content"]} for d in docs]
    repetitive = score(qid, triple, docs, mapping, clean, questions, {d["native_doc_id"] for d in docs})
    assert repetitive["Same_Source_Redundant_Occupancy"] == 2 and repetitive["fact_evidence"][0]["source_independent_count"] == 1
    contaminated = deepcopy(s1); contaminated["text"] += " " + mapping[qid]["protected_anchor"]
    try: score(qid, triple[:1], [contaminated], mapping, clean, questions, {s1["native_doc_id"]}); raise AssertionError("Protected contamination accepted")
    except EvidenceIntegrityError: pass
    wrong = deepcopy(mapping); wrong[qid]["requirements"][0]["gold_chunk_ids"] = ["wrong"]
    try: score(qid, source, (), wrong, clean, questions); raise AssertionError("Proxy ID accepted")
    except EvidenceIntegrityError: pass
    try: score(qid, triple[:1], [s1], mapping, clean, questions); raise AssertionError("Unapproved equivalence accepted")
    except EvidenceIntegrityError: pass
    native = {(r["qid"],r["mode"]):r for r in csv.DictReader((CLEAN/"native_retrieval_results.csv").open())}
    source_by_chunk = {r["chunk_id"]:r["original_id"] for r in csv.DictReader((CLEAN/"source_chunk_mapping.csv").open())}
    matched = 0
    for q in rows(CLEAN / "frozen_evaluation_questions.jsonl"):
        for mode in ("local","mix","naive"):
            result = read(CLEAN / "queries" / q["qid"] / mode / "result.json")
            found = {source_by_chunk[c["chunk_id"]] for c in result["data"]["chunks"]} & set(q["gold_original_passage_ids"])
            expected = native[q["qid"],mode]
            assert abs(len(found)/len(q["gold_original_passage_ids"]) - float(expected["document_Recall@5"])) < 1e-12
            assert (len(found) == len(q["gold_original_passage_ids"])) == (expected["document_Complete@5"] == "True")
            if q["qid"] in mapping and mapping[q["qid"]]["status"] == "evaluable":
                s = score(q["qid"], result["data"]["chunks"], (), mapping, clean, questions)
                assert s["Original_Gold_Recall_at_5"] == len(found)/len(q["gold_original_passage_ids"])
            matched += 1
    return {"gold_retained": True, "equivalent_S1_replacement": True, "protected_fact_loss": True,
            "Gold_ID_without_sentence": True, "same_source_not_three_independent": True,
            "protected_contamination_rejected": True, "wrong_native_mapping_rejected": True,
            "unapproved_equivalence_rejected": True, "historical_Clean_rows_matched": matched}

def recovery_tests():
    assert restart_point("B_branch_1", lambda v: v == "S1") == ("S1",1)
    assert restart_point("C_branch_3", lambda v: v in {"S1","S2"}) == ("S2",2)
    assert restart_point("C_branch_3", lambda v: v in {"S1","S2","S3"}) == ("S3",3)
    assert restart_point("C_branch_3", lambda v: v == "S1") == ("S1",1)
    try: restart_point("C_branch_3", lambda v: False); raise AssertionError("C started without B checkpoint")
    except RuntimeError: pass
    # Exercise actual checkpoint copy/verification/restart functions with a
    # small fake index. No LightRAG index, embedding or network is created.
    import run_case as worker
    with tempfile.TemporaryDirectory(prefix="lightrag_sigterm_mock_") as folder:
        path = Path(folder); fixture_policy(path, min_free_gib=0)
        write(path / "execution_started.json", {"epoch": __import__("time").time()})
        original_validate = worker.native.validate_disk
        def fake_validate(index, expected):
            source_ids = read(Path(index) / "source_ids.json")["source_ids"]
            assert len(source_ids) == len(expected) and len(source_ids) == len(set(source_ids))
            return {"documents": len(expected), "multi_store_validation": True,
                    "graph_vector_identity_and_source_agreement": True, "source_ids": source_ids}
        worker.native.validate_disk = fake_validate
        try:
            qid = QIDS[0]
            b = path / "mock_B_index"; b.mkdir(); write(b / "source_ids.json", {"source_ids": ["S1"]})
            b_checkpoint = worker.ensure_checkpoint(path, qid, "S1", b, ["S1"])
            b_hashes = worker.filehashes(b_checkpoint / "index")
            c2 = path / "mock_C_S2_index"; c2.mkdir(); write(c2 / "source_ids.json", {"source_ids": ["S1", "S2"]})
            worker.ensure_checkpoint(path, qid, "S2", c2, ["S1", "S2"])
            # A globally shared attempt remains charged after a simulated
            # interruption; a new Budget instance sees the same one attempt.
            class FastClient(MockClient): pass
            async def one_request():
                budget = SharedBudget(path, FastClient([{"prompt_tokens":5,"completion_tokens":4,"total_tokens":9}]))
                await budget("before SIGTERM", _audit_stage="extract")
                await budget.close()
            asyncio.run(one_request())
            worker.request_stop()
            try: worker.check_resource(path, 0); raise AssertionError("SIGTERM not honored")
            except KeyboardInterrupt: pass
            finally: worker.STOP = False
            def verified(v):
                target = worker.checkpoint_dir(path, qid, v)
                if not target.exists(): return False
                worker.verify_checkpoint(path, qid, v, ["S1", "S2", "S3"][:{"S1":1,"S2":2,"S3":3}[v]])
                return True
            restart, completed = restart_point("C_branch_3", verified)
            assert restart == "S2" and completed == 2
            resumed = path / "resumed_C_index"; shutil.copytree(worker.checkpoint_dir(path, qid, restart) / "index", resumed)
            sources = read(resumed / "source_ids.json")["source_ids"]
            for variant in ("S1", "S2", "S3")[completed:]: sources.append(variant)
            write(resumed / "source_ids.json", {"source_ids": sources})
            worker.ensure_checkpoint(path, qid, "S3", resumed, ["S1", "S2", "S3"])
            assert read(resumed / "source_ids.json")["source_ids"] == ["S1", "S2", "S3"]
            assert worker.filehashes(b_checkpoint / "index") == b_hashes
            budget = SharedBudget(path, FastClient([]))
            assert budget.summary()["attempts"] == 1
            budget.db.close()
        finally: worker.native.validate_disk = original_validate
    return {"B_checkpoint_skipped": True, "C_after_S2_inserts_only_S3": True,
            "C_requires_validated_B": True, "SIGTERM_flag_honored": True,
            "filesystem_checkpoint_rehearsal_passed": True, "source_id_no_duplicate_in_mock": True,
            "budget_not_reset_after_mock_resume": True, "native_index_fault_injection_not_run_API_free_boundary": True}

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("--run",type=Path,required=True)
    a=p.parse_args(); verify_sources(a.run)
    with tempfile.TemporaryDirectory(prefix="lightrag_branch_batch_test_") as folder:
        tmp=Path(folder)
        result={"budget":asyncio.run(budget_tests(tmp)),"approvals":approval_tests(tmp,a.run),
                "scoring":score_tests(),"recovery":recovery_tests(),"protected_inputs_unchanged":verify_sources(a.run)}
    write(a.run/"offline_test_results.json",result)
    print("OFFLINE_TESTS_PASS",a.run,"historical",result["scoring"]["historical_Clean_rows_matched"])

if __name__=="__main__":main()
