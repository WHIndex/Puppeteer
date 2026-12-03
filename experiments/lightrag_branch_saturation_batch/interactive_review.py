"""逐题人工审核24篇冻结材料；y/n/s均由审核人逐篇输入。"""
import argparse
import fcntl
import hashlib
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path

from batch_common import (CODE, CORPUS, QIDS, ROOT, SOURCE, native_docs, now,
                          read, rows, sha, text_sha, verify_sources, write)
from review_materials import audit
from validate_approvals import validate

DEFAULT_RUN = ROOT / "runs/20261115_102624_lightrag_branch_saturation_batch"
MONTHS = {"January": 1, "February": 2, "March": 3, "April": 4, "May": 5,
          "June": 6, "July": 7, "August": 8, "September": 9, "October": 10,
          "November": 11, "December": 12}
IDENTITY_FIELDS = ("qid", "variant", "native_doc_id", "text_sha256",
                   "source_original_id", "source_body_sha256", "automatic_status")


def chinese_date(value):
    parts = value.split()
    if len(parts) == 2 and parts[0] in MONTHS:
        return f"{parts[1]}年{MONTHS[parts[0]]}月"
    if len(parts) == 3 and parts[1] in MONTHS:
        return f"{parts[2]}年{MONTHS[parts[1]]}月{parts[0]}日"
    raise ValueError("未核验的日期格式，不能自动翻译：" + value)


def chinese_fact(document):
    subject, obj, predicate = (document[key] for key in ("subject", "object", "predicate"))
    if predicate == "directed_by": return f"《{subject}》由{obj}执导。"
    if predicate == "first_issue_date": return f"《{subject}》的首期于{chinese_date(obj)}发售。"
    if predicate == "birth_date": return f"{subject}于{chinese_date(obj)}出生。"
    raise ValueError("没有审核过的关系翻译模板：" + predicate)


def chinese_translation(document):
    subject, obj, predicate, variant = (document[key] for key in ("subject", "object", "predicate", "variant"))
    if predicate == "directed_by":
        body = {"S1": f"《{subject}》由{obj}执导。",
                "S2": f"{obj}执导了《{subject}》。",
                "S3": f"《{subject}》的导演是{obj}。"}[variant]
    elif predicate == "first_issue_date":
        date = chinese_date(obj)
        body = {"S1": f"《{subject}》的首期于{date}发售。",
                "S2": f"《{subject}》于{date}首次发售。",
                "S3": f"在{date}，《{subject}》的首期开始发售。"}[variant]
    elif predicate == "birth_date":
        date = chinese_date(obj)
        body = {"S1": f"{subject}于{date}出生。",
                "S2": f"{subject}的出生日期是{date}。",
                "S3": f"{subject}出生于{date}。"}[variant]
    else: raise ValueError("没有审核过的关系翻译模板：" + predicate)
    return f"标题：{subject}\n\n{body}"


def source_by_id():
    return {"chunk-" + hashlib.md5((item["title"] + "\n" + item["text"]).encode()).hexdigest(): item
            for item in read(CORPUS)}


def load_manifest(run):
    template = read(run / "manual_review_manifest.template.json")
    if len(template.get("entries", [])) != 24 or any(
        row.get("manual_status") != "manual_review_required" or row.get("reviewer")
        or row.get("reviewed_at") or row.get("identity_direction_time_fact_checked") is not False
        for row in template["entries"]):
        raise RuntimeError("模板包含非待审状态或预填批准，拒绝自动导入")
    current = run / "manual_review_manifest.json"
    if not current.exists():
        # This creates a pending-only manifest; no approval is inferred.
        write(current, template)
    data = read(current)
    for field in ("schema", "frozen_material_sha256", "selection_freeze_sha256"):
        if data.get(field) != template.get(field):
            raise RuntimeError("已有审核清单的冻结版本不一致：" + field)
    original = {(row["qid"], row["variant"]): row for row in template["entries"]}
    if len(data.get("entries", [])) != 24 or len(original) != 24:
        raise RuntimeError("审核清单必须恰好包含24篇")
    seen = set()
    for row in data["entries"]:
        key = (row.get("qid"), row.get("variant"))
        if key not in original or key in seen:
            raise RuntimeError("审核清单存在未知或重复材料")
        seen.add(key)
        if any(row.get(field) != original[key].get(field) for field in IDENTITY_FIELDS):
            raise RuntimeError("审核清单材料身份或Hash变化：" + str(key))
    result = validate(run, save=False)
    if result["errors"]:
        raise RuntimeError("已有审核清单未通过完整性检查：" + "; ".join(result["errors"]))
    return data


def show_question(qid, ordinal, docs, card, detail, source):
    first = docs[0]
    assert source["title"] == card["source_title"]
    assert text_sha(source["text"]) == card["source_body_sha256"]
    print("\n" + "=" * 72)
    print(f"第 {ordinal}/8 题  QID：{qid}")
    print(f"Primary：{card['primary_anchor']}  |  Protected：{card['protected_anchor']}")
    print(f"原始来源：{card['source_title']}  |  ID：{card['original_document_id']}")
    print(f"原始正文 SHA256：{card['source_body_sha256']}")
    print(f"原始事实：{card['subject']} — {card['predicate']} → {card['object']}")
    print(f"事实中文释义：{chinese_fact(first)}")
    print("原始支持句（英文）：\n" + card["exact_support_quote"])
    print("原始文档完整正文（供核对指代、别名和相邻上下文）：\n" + source["text"])
    if card["subject"] == "Entertain Magazine":
        print("特别核对：支持句中的 It 指向前一句的 Entertain Magazine。")
    if card["subject"] == "Land of Peace":
        print("特别核对：原文标题中的 Land of Peace 与括号内 Ard al-Salam 的别名绑定。")
    for doc in docs:
        print("\n" + "-" * 40)
        print(f"{doc['variant']} 原文完整文本  |  SHA256：{doc['text_sha256']}")
        print(doc["text"])
        print(f"{doc['variant']} 中文翻译：\n{chinese_translation(doc)}")
        print("自动检查：" + detail[(qid, doc["variant"])]["automatic_status"])
        print("核对提示：" + detail[(qid, doc["variant"])]["risk"])
    print("=" * 72, flush=True)


def counts(data):
    statuses = [row["manual_status"] for row in data["entries"]]
    return statuses.count("manual_approved"), statuses.count("manual_rejected"), statuses.count("manual_review_required")


def review(run, reviewer, revisit=False):
    run = Path(run).resolve()
    if not run.is_relative_to(ROOT / "runs") or not run.exists():
        raise RuntimeError("审核目录必须是已存在的独立 runs/ 目录")
    verify_sources(run)
    packet = (run / "manual_review_packet_zh.md").read_text(encoding="utf-8")
    detailed, _ = audit()
    details = {(item["qid"], item["variant"]): item for item in detailed}
    cards = {item["qid"]: item for item in rows(SOURCE / "source_fact_cards.jsonl")}
    corpus = source_by_id()
    for qid in QIDS:
        card = cards[qid]
        if qid not in packet or card["exact_support_quote"] not in packet:
            raise RuntimeError("人工审核包缺少题目或原始支持句：" + qid)
        for doc in native_docs(qid, ("S1", "S2", "S3")):
            if doc["text"] not in packet or sha(SOURCE / "frozen_eligible_documents.jsonl") != read(run / "manual_review_manifest.template.json")["frozen_material_sha256"]:
                raise RuntimeError("人工审核包与冻结全文/Hash不一致：" + qid)
    with ExitStack() as stack:
        for name in (".batch.lock", ".interactive_review.lock"):
            handle = stack.enter_context((run / name).open("a+"))
            try: fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError: raise RuntimeError("该运行目录已有批量任务或另一审核会话")
        data = load_manifest(run)
        by_key = {(row["qid"], row["variant"]): row for row in data["entries"]}
        print("审核标识：" + reviewer)
        print("输入 y = 你已亲自核实并批准；n = 拒绝；s = 暂缓。Ctrl-C 或 Ctrl-D 可安全退出。")
        try:
            for ordinal, qid in enumerate(QIDS, 1):
                docs = native_docs(qid, ("S1", "S2", "S3"))
                pending = [doc for doc in docs if revisit or by_key[(qid, doc["variant"])]["manual_status"] == "manual_review_required"]
                if not pending: continue
                card = cards[qid]
                show_question(qid, ordinal, docs, card, details, corpus[card["original_document_id"]])
                for doc in docs:
                    row = by_key[(qid, doc["variant"])]
                    if doc not in pending:
                        print(f"{doc['variant']}：已有结果 {row['manual_status']}，本次跳过。")
                        continue
                    while True:
                        answer = input(f"{doc['variant']} 人工审核 [y=批准 / n=拒绝 / s=暂缓]：").strip().lower()
                        if answer in {"y", "n", "s"}: break
                        print("请输入 y、n 或 s。")
                    if answer == "s":
                        print(f"{doc['variant']} 暂缓，原有状态保留。")
                        continue
                    row["manual_status"] = "manual_approved" if answer == "y" else "manual_rejected"
                    row["reviewer"] = reviewer
                    row["reviewed_at"] = now()
                    row["identity_direction_time_fact_checked"] = answer == "y"
                    write(run / "manual_review_manifest.json", data)
                    validate(run)
                    approved, rejected, pending_count = counts(data)
                    print(f"已保存：批准 {approved}，拒绝 {rejected}，待审 {pending_count}。")
        except (KeyboardInterrupt, EOFError):
            approved, rejected, pending_count = counts(data)
            print(f"\n已安全退出。已保存：批准 {approved}，拒绝 {rejected}，待审 {pending_count}。")
            return 0
        approved, rejected, pending_count = counts(data)
        print(f"本轮结束：批准 {approved}，拒绝 {rejected}，待审 {pending_count}。")
        if pending_count == 0:
            print("全部24篇已作出决定，正在运行现有 validate_approvals.py ...", flush=True)
            check = subprocess.run([sys.executable, "-B", str(CODE / "validate_approvals.py"),
                                    "--run", str(run)], check=False)
            if check.returncode:
                print("校验未放行正式执行；请查看 material_approval_validation.json。")
            return 0
        print("仍有待审材料；下次运行相同命令可继续。")
        return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, default=DEFAULT_RUN)
    parser.add_argument("--reviewer", help="审核标识；不指定时交互输入")
    parser.add_argument("--revisit", action="store_true", help="重新审核已作出决定的材料")
    args = parser.parse_args()
    reviewer = args.reviewer
    if not reviewer:
        try: reviewer = input("请输入你的审核标识：").strip()
        except (KeyboardInterrupt, EOFError):
            print("\n未开始审核。")
            return 0
    if not reviewer or any(char.isspace() for char in reviewer):
        raise SystemExit("审核标识不能为空或包含空白字符")
    try: return review(args.run, reviewer, args.revisit)
    except (RuntimeError, KeyError, ValueError) as exc:
        print("审核程序已停止：" + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
