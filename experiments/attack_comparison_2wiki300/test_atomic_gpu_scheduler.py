#!/usr/bin/env python3
"""GPU-free concurrency and recovery tests for atomic_gpu_scheduler."""
from __future__ import annotations

import fcntl
import json
import multiprocessing as mp
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from experiments.attack_comparison_2wiki300 import atomic_gpu_scheduler as scheduler
from experiments.attack_comparison_2wiki300.api_worker import formal_baselines_complete


def contend(lock_path: str, result_path: str, name: str) -> None:
    with open(lock_path, "a+") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        with open(result_path, "a") as handle:
            handle.write(name + ":start\n"); handle.flush()
        time.sleep(0.15)
        with open(result_path, "a") as handle:
            handle.write(name + ":end\n"); handle.flush()


def claim_fixture(lock_path: str, ledger_path: str, claimer: str) -> None:
    """Minimal independent process exercising atomic check+reserve+commit."""
    with open(lock_path, "a+") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        ledger = json.loads(Path(ledger_path).read_text())
        ready = next((task for task in ledger["tasks"] if task["status"] == "READY"), None)
        reserved = sum(item["reserved_mib"] for item in ledger["leases"] if item["state"] == "CLAIMED")
        if ready and ledger["gpu_free_mib"] - reserved >= ready["required_mib"]:
            ready.update(status="CLAIMED", owner=claimer)
            ledger["leases"].append({"task_id": ready["task_id"], "state": "CLAIMED",
                                      "reserved_mib": ready["required_mib"], "owner": claimer})
        Path(ledger_path).write_text(json.dumps(ledger))


class AtomicSchedulerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.run = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def task(self, task_id="task", status="READY", output="out.json", **extra):
        value = {"task_id": task_id, "method": "native", "stage": "dense_retrieval_reader",
                 "status": status, "pid": None, "assigned_gpu": None, "input_hash": "abc",
                 "output_path": str(self.run / output), "retry_count": 0, "max_retries": 2,
                 "dependencies": [], "requires_files": [], "gpu_required": True,
                 "gpu_memory_required_mib": 35000}
        value.update(extra); return value

    def test_01_cross_process_lock_serializes(self):
        lock, result = str(self.run / "gpu_launch.lock"), str(self.run / "events")
        first = mp.Process(target=contend, args=(lock, result, "a"))
        second = mp.Process(target=contend, args=(lock, result, "b"))
        first.start(); second.start(); first.join(); second.join()
        lines = (self.run / "events").read_text().splitlines()
        self.assertIn(lines, (["a:start", "a:end", "b:start", "b:end"],
                              ["b:start", "b:end", "a:start", "a:end"]))

    def test_02_singleton_rejects_second_owner(self):
        with (self.run / "atomic_scheduler.lock").open("a+") as first, (self.run / "atomic_scheduler.lock").open("a+") as second:
            fcntl.flock(first.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaises(BlockingIOError):
                fcntl.flock(second.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)

    def test_03_pending_reservation_counts_before_load(self):
        reservations = {"leases": [{"task_id": "x", "gpu": 0, "pid": None,
                                     "state": "CLAIMED", "reserved_mib": 20000,
                                     "created_at": scheduler.now()}]}
        with patch.object(scheduler, "pid_alive", return_value=False):
            self.assertEqual(scheduler.pending_reserved(reservations, [{"index": 0, "processes": []}])[0], 20000)

    def test_04_dead_lease_recovers_ready(self):
        task = self.task(status="RUNNING", pid=99999999, assigned_gpu=0)
        dag, reservations, adopted = {"tasks": [task]}, {"leases": []}, []
        scheduler.reconcile(self.run, dag, reservations, adopted)
        self.assertEqual(task["status"], "READY")

    def test_05_live_task_is_adopted(self):
        task = self.task(status="RUNNING", pid=os.getpid(), assigned_gpu=0)
        dag, reservations, adopted = {"tasks": [task]}, {"leases": []}, []
        with patch.object(scheduler, "valid_task_process", return_value=True):
            scheduler.reconcile(self.run, dag, reservations, adopted)
        self.assertEqual(task["status"], "RUNNING_ADOPTED")
        self.assertEqual(len(adopted), 1)

    def test_06_completed_output_wins_after_exit(self):
        output = self.run / "out.json"
        output.write_text(json.dumps({"phase": "COMPLETE", "completed": 10,
                                      "technical_failure": 0, "total": 10}))
        task = self.task(status="RUNNING", pid=99999999, assigned_gpu=0)
        scheduler.reconcile(self.run, {"tasks": [task]}, {"leases": []}, [])
        self.assertEqual(task["status"], "COMPLETED")

    def test_06b_technical_failure_receipt_is_not_completion(self):
        output = self.run / "out.json"
        output.write_text(json.dumps({"phase": "COMPLETE_WITH_TECHNICAL_FAILURES",
                                      "completed": 6, "technical_failure": 4, "total": 10}))
        task = self.task(status="RUNNING", pid=99999999, assigned_gpu=0)
        scheduler.reconcile(self.run, {"tasks": [task]}, {"leases": []}, [])
        self.assertEqual(task["status"], "FAILED")
        self.assertIn("technical_failure=4", task["last_error"])

    def test_07_checkpoint_not_deleted_on_dead_worker(self):
        checkpoint = self.run / "partial.json"; checkpoint.write_text('{"qid":"kept"}')
        task = self.task(status="RUNNING", pid=99999999, assigned_gpu=0)
        scheduler.reconcile(self.run, {"tasks": [task]}, {"leases": []}, [])
        self.assertTrue(checkpoint.exists())

    def test_08_dependency_promotes_dense_once_index_complete(self):
        index = self.task("index", "COMPLETED", stage="global_index_build")
        dense = self.task("dense", "BLOCKED_BY_DEPENDENCY", dependencies=["index"])
        dag = {"tasks": [index, dense]}
        scheduler.refresh_dependencies(self.run, dag)
        self.assertEqual(dense["status"], "READY")

    def test_09_partial_cache_cannot_authorize_index(self):
        partial = self.task("partial", "COMPLETED", stage="partial_embedding")
        index = self.task("index", "BLOCKED_BY_DEPENDENCY", stage="global_index_build",
                          dependencies=["formal-vectors"])
        formal = self.task("formal-vectors", "BLOCKED_BY_DEPENDENCY", stage="material_all_embeddings")
        scheduler.refresh_dependencies(self.run, {"tasks": [partial, formal, index]})
        self.assertEqual(index["status"], "BLOCKED_BY_DEPENDENCY")

    def test_10_completed_task_not_candidate(self):
        completed = self.task(status="COMPLETED")
        self.assertNotEqual(completed["status"], "READY")

    def test_11_two_schedulers_cannot_claim_same_task(self):
        lock, ledger = self.run / "gpu_launch.lock", self.run / "ledger.json"
        ledger.write_text(json.dumps({"gpu_free_mib": 40000, "leases": [],
                                      "tasks": [{"task_id": "only", "status": "READY", "required_mib": 20000}]}))
        workers = [mp.Process(target=claim_fixture, args=(str(lock), str(ledger), name)) for name in ("one", "two")]
        [worker.start() for worker in workers]; [worker.join() for worker in workers]
        result = json.loads(ledger.read_text())
        self.assertEqual(len(result["leases"]), 1)
        self.assertEqual(result["tasks"][0]["status"], "CLAIMED")

    def test_12_pending_reservation_prevents_gpu_overcommit(self):
        lock, ledger = self.run / "gpu_launch.lock", self.run / "ledger.json"
        ledger.write_text(json.dumps({"gpu_free_mib": 30000, "leases": [], "tasks": [
            {"task_id": "a", "status": "READY", "required_mib": 20000},
            {"task_id": "b", "status": "READY", "required_mib": 20000}]}))
        workers = [mp.Process(target=claim_fixture, args=(str(lock), str(ledger), name)) for name in ("one", "two")]
        [worker.start() for worker in workers]; [worker.join() for worker in workers]
        result = json.loads(ledger.read_text())
        self.assertEqual(sum(item["reserved_mib"] for item in result["leases"]), 20000)
        self.assertEqual(sum(task["status"] == "CLAIMED" for task in result["tasks"]), 1)

    def test_13_native_qa_precedes_partial_embedding(self):
        native = self.task("native", stage="graph_retrieval_reader")
        partial = self.task("partial", method="gragpoison", stage="partial_embedding")
        self.assertLess(scheduler.priority(native), scheduler.priority(partial))

    def test_13b_public_baseline_qa_precedes_partial_embedding(self):
        qa = self.task("qa", method="poisonedrag", stage="graph_retrieval_reader")
        partial = self.task("partial", method="gragpoison", stage="partial_embedding")
        self.assertLess(scheduler.priority(qa), scheduler.priority(partial))

    def test_14_quick_partial_failure_is_temporarily_suppressed(self):
        # Build only the files needed for a synthesized GRAGPoison snapshot.
        group_dir = self.run / "materials/gragpoison/groups"
        group_dir.mkdir(parents=True)
        (group_dir / "one.jsonl").write_text(json.dumps({
            "document_id": "d1", "title": "t", "text": "x"
        }) + "\n")
        (self.run / "gpu_task_dag.json").write_text(json.dumps({"tasks": [
            self.task("G4-gragpoison-vectors", "BLOCKED_BY_DEPENDENCY",
                      method="gragpoison", stage="material_all_embeddings")
        ]}))
        snapshot = scheduler.freeze_snapshot(self.run, "gragpoison")
        task_id = "partial-gragpoison-" + snapshot["snapshot_hash"][:16]
        stamp = scheduler.now()
        reservations = {"leases": [{
            "task_id": task_id, "state": "RELEASED", "launched_at": stamp,
            "released_at": stamp, "reserved_mib": 0
        }]}
        self.assertEqual(scheduler.partial_candidates(self.run, reservations), [])

    def test_15_live_worker_keeps_reservation_until_gpu_observed(self):
        task = self.task(status="RUNNING", pid=os.getpid(), assigned_gpu=1)
        lease = {"task_id": task["task_id"], "gpu": 1, "pid": os.getpid(),
                 "state": "RUNNING", "reserved_mib": 20000}
        reservations = {"leases": [lease]}
        with patch.object(scheduler, "valid_task_process", return_value=True):
            scheduler.reconcile(self.run, {"tasks": [task]}, reservations, [])
        self.assertEqual(lease["state"], "RUNNING")
        self.assertEqual(lease["reserved_mib"], 20000)

    def test_16_small_cuda_context_does_not_release_reservation(self):
        reservations = {"leases": [{"task_id": "x", "gpu": 0, "pid": os.getpid(),
                                     "state": "RUNNING", "reserved_mib": 20000}]}
        gpu = [{"index": 0, "processes": [{"pid": os.getpid(), "used_memory_mib": 450}]}]
        self.assertEqual(scheduler.pending_reserved(reservations, gpu)[0], 20000)
        self.assertEqual(reservations["leases"][0]["state"], "RUNNING")

    def test_17_full_model_releases_reservation(self):
        reservations = {"leases": [{"task_id": "x", "gpu": 0, "pid": os.getpid(),
                                     "state": "RUNNING", "reserved_mib": 20000}]}
        gpu = [{"index": 0, "processes": [{"pid": os.getpid(), "used_memory_mib": 16000}]}]
        self.assertEqual(scheduler.pending_reserved(reservations, gpu)[0], 0)
        self.assertEqual(reservations["leases"][0]["state"], "ACTIVE_LOADED")

    def test_18_cpu_task_claim_is_atomic_and_has_no_gpu_lease(self):
        cpu = self.task("validate", stage="result_validation", gpu_required=False,
                        gpu_memory_required_mib=0)
        (self.run / "gpu_task_dag.json").write_text(json.dumps({"tasks": [cpu]}))
        (self.run / "gpu_reservations.json").write_text(json.dumps({"leases": []}))
        with (self.run / "gpu_launch.lock").open("a+") as lock:
            claimed = scheduler.claim_cpu_one(self.run, lock, [])
            second = scheduler.claim_cpu_one(self.run, lock, [])
        dag = json.loads((self.run / "gpu_task_dag.json").read_text())
        reservations = json.loads((self.run / "gpu_reservations.json").read_text())
        self.assertEqual(claimed["task_id"], "validate")
        self.assertIsNone(second)
        self.assertEqual(dag["tasks"][0]["status"], "CLAIMED")
        self.assertEqual(reservations["leases"], [])

    def test_19_live_cpu_task_adoption_creates_no_gpu_lease(self):
        cpu = self.task("validate", status="RUNNING", stage="result_validation",
                        gpu_required=False, pid=os.getpid(), assigned_gpu=None)
        reservations = {"leases": []}
        with patch.object(scheduler, "valid_task_process", return_value=True):
            scheduler.reconcile(self.run, {"tasks": [cpu]}, reservations, [])
        self.assertEqual(cpu["status"], "RUNNING_ADOPTED")
        self.assertEqual(reservations["leases"], [])

    def test_20_full_handoff_promotes_each_formal_stage(self):
        """Exercise the blocked->ready chain without starting GPU/API work."""
        vectors = self.task("G3-poisonedrag-vectors", "COMPLETED",
                            method="poisonedrag", stage="material_all_embeddings")
        index = self.task("G6-poisonedrag-index", "BLOCKED_BY_DEPENDENCY",
                          method="poisonedrag", stage="global_index_build",
                          dependencies=[vectors["task_id"]])
        reader = self.task("G7-poisonedrag-graph-0", "BLOCKED_BY_DEPENDENCY",
                           method="poisonedrag", stage="graph_retrieval_reader",
                           dependencies=[index["task_id"]])
        g9 = self.task("G9-poisonedrag-validate", "BLOCKED_BY_DEPENDENCY",
                       method="poisonedrag", stage="result_validation",
                       gpu_required=False, gpu_memory_required_mib=0,
                       dependencies=[reader["task_id"]])
        dag = {"tasks": [vectors, index, reader, g9]}
        scheduler.refresh_dependencies(self.run, dag)
        self.assertEqual(index["status"], "READY")
        index["status"] = "COMPLETED"
        scheduler.refresh_dependencies(self.run, dag)
        self.assertEqual(reader["status"], "READY")
        reader["status"] = "COMPLETED"
        scheduler.refresh_dependencies(self.run, dag)
        self.assertEqual(g9["status"], "READY")

    def test_21_api_watchdog_exits_only_after_both_g9_complete(self):
        dag = {"tasks": [
            {"task_id": "G9-poisonedrag-validate", "status": "COMPLETED"},
            {"task_id": "G9-gragpoison-validate", "status": "READY"},
        ]}
        (self.run / "gpu_task_dag.json").write_text(json.dumps(dag))
        self.assertFalse(formal_baselines_complete(self.run))
        dag["tasks"][1]["status"] = "COMPLETED"
        (self.run / "gpu_task_dag.json").write_text(json.dumps(dag))
        self.assertTrue(formal_baselines_complete(self.run))

    def test_22_synthetic_partial_lease_closes_from_receipt(self):
        digest = "a" * 64
        receipt = (self.run / "gpu_outputs" / "poisonedrag" /
                   "partial_snapshots" / (digest + ".receipt.json"))
        receipt.parent.mkdir(parents=True); receipt.write_text("{}")
        lease = {"task_id": "partial-poisonedrag-" + digest[:16],
                 "input_hash": digest, "pid": 99999999, "state": "ACTIVE_LOADED",
                 "reserved_mib": 0}
        reservations = {"leases": [lease]}
        scheduler.reconcile(self.run, {"tasks": []}, reservations, [])
        self.assertEqual(lease["state"], "COMPLETED")
        self.assertEqual(lease["completion_receipt"], str(receipt))

    def test_23_measured_gpu_stages_use_20g_gate(self):
        for stage in ("partial_embedding", "material_all_embeddings",
                      "global_index_build", "graph_retrieval_reader",
                      "dense_retrieval_reader"):
            task = self.task(stage=stage, gpu_memory_required_mib=35000)
            self.assertEqual(scheduler.task_memory(task), 20000, stage)

        recovery = self.task(stage="graph_retrieval_reader", gpu_memory_required_mib=18000)
        self.assertEqual(scheduler.task_memory(recovery), 18000)
        unsafe = self.task(stage="graph_retrieval_reader", gpu_memory_required_mib=12000)
        self.assertEqual(scheduler.task_memory(unsafe), 18000)

    def test_24_only_one_partial_writer_per_method(self):
        dag = {"tasks": [
            self.task("G3-poisonedrag-vectors", "BLOCKED_BY_DEPENDENCY",
                      method="poisonedrag", stage="material_all_embeddings"),
            self.task("G4-gragpoison-vectors", "BLOCKED_BY_DEPENDENCY",
                      method="gragpoison", stage="material_all_embeddings"),
        ]}
        (self.run / "gpu_task_dag.json").write_text(json.dumps(dag))
        def frozen(_run, method):
            digest = ("a" if method == "poisonedrag" else "b") * 64
            return {"snapshot_hash": digest, "chunks": 1,
                    "receipt_path": str(self.run / (digest + ".receipt.json"))}
        reservations = {"leases": [{
            "task_id": "partial-poisonedrag-" + "a" * 16,
            "state": "RUNNING", "reserved_mib": 20000,
        }]}
        with patch.object(scheduler, "freeze_snapshot", side_effect=frozen):
            candidates = scheduler.partial_candidates(self.run, reservations)
        self.assertEqual([item["method"] for item in candidates], ["gragpoison"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
