"""Deterministic, source-quoted same-source distinct-fact control material."""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "experiments/lightrag_branch_saturation_batch"))
from batch_common import CLEAN, QIDS, SOURCE, now, read, rows, sha, text_sha, write, write_csv, write_text
from score import assets

# Predeclared in source order by predicate class. No N3 retrieval is inspected.
# Each quote is checked byte-for-byte against the frozen Clean source body.
FACTS = {
 "1adcd9bc": [
  ("release_year", "1959", "Operation Petticoat is a 1959 film.", "Operation Petticoat is a 1959 American World War II submarine comedy film"),
  ("genre", "submarine comedy film", "Operation Petticoat is a submarine comedy film.", "submarine comedy film")],
 "2ccc68a1": [
  ("publication_type", "British newsstand magazine", "Entertain Magazine was a British newsstand magazine.", "Entertain Magazine was a British newsstand magazine"),
  ("topic", "Film, DVD, Video Games and Themed Entertainment", "Entertain Magazine covered film, DVD, video games and themed entertainment.", "devoted to Film, DVD, Video Games and Themed Entertainment")],
 "0277d678": [
  ("release_year", "1957", "Land of Peace is a 1957 film.", "is a 1957 Egyptian war/ drama film"),
  ("genre", "war/drama film", "Land of Peace is a war/drama film.", "war/ drama film")],
 "7efb04e7": [
  ("release_year", "1969", "Goopy Gyne Bagha Byne is a 1969 film.", "is a 1969 Indian fantasy adventure comedy film"),
  ("genre", "fantasy adventure comedy film", "Goopy Gyne Bagha Byne is a fantasy adventure comedy film.", "fantasy adventure comedy film")],
 "86a16fb4": [
  ("release_year", "1956", "A Day of Fury is a 1956 film.", "is a 1956 Technicolor Western film"),
  ("genre", "Western film", "A Day of Fury is a Western film.", "Western film")],
 "bfec064d": [
  ("release_year", "1939", "Clown Princes is a 1939 film.", "is a 1939\" Our Gang\" short comedy film"),
  ("genre", "short comedy film", "Clown Princes is a short comedy film.", "short comedy film")],
 "7f7046d3": [
  ("occupation", "Estonian basketball coach", "Aivar Kuusmaa is an Estonian basketball coach.", "is an Estonian basketball coach"),
  ("playing_position", "shooting guard", "Aivar Kuusmaa played mostly at the shooting guard position.", "played mostly at the shooting guard position.")],
 "b6651967": [
  ("occupation", "Zimbabwean professional footballer", "Erick Chipeta is a Zimbabwean professional footballer.", "is a Zimbabwean professional footballer"),
  ("national_team", "Zimbabwe national team", "Erick Chipeta plays for the Zimbabwe national team.", "for the Zimbabwe national team.")]
}

def lines(path, data): write_text(path, "".join(json.dumps(x,ensure_ascii=False,sort_keys=True)+"\n" for x in data))

def main():
    p=argparse.ArgumentParser();p.add_argument("--run",required=True,type=Path)
    run=p.parse_args().run.resolve();protocol=read(run/"experiment_protocol.json")
    if not protocol["control_selection_frozen_before_N3"]:raise RuntimeError("Selection rule not frozen")
    if (run/"control_frozen_hashes.json").exists():raise RuntimeError("Materials already frozen")
    mapping,_,questions=assets()
    clean={d["original_id"]:d for d in rows(CLEAN/"documents.jsonl")}
    old=rows(SOURCE/"frozen_eligible_documents.jsonl")
    s1s={d["qid"]:d for d in old if d["variant"]=="S1"}
    other={(d["qid"],d["variant"]):d for d in old if d["variant"] in ("S2","S3")}
    cards=[];documents=[];reviews=[];eligible=[];matching=[]
    # The exact tokenizer asset is not locally cached; use the same transparent
    # regex proxy for both arms and record native token counts after insertion.
    token_proxy=lambda value: len(re.findall(r"\w+|[^\w\s]",value,flags=re.UNICODE))
    for qid in QIDS:
        s1=s1s[qid];src=clean[s1["source_original_id"]]
        title,body=src["title"],src["text"].split("\n\n",1)[1]
        source_ok=(sha_text(body)==s1["source_body_sha256"] and src["text_sha256"]==text_sha(src["text"]))
        protected=mapping[qid]["protected_anchor"]
        spec=FACTS[qid[:8]]
        selected=[];issues=[]
        if len(spec)!=2 or spec[0][0]==spec[1][0]:issues.append("two_distinct_predicates_required")
        if not source_ok:issues.append("original_source_hash_mismatch")
        if title!=s1["subject"]:issues.append("title_subject_identity_mismatch")
        for index,(predicate,obj,sentence,quote) in enumerate(spec,2):
            variant=f"T{index}"
            if quote not in body:issues.append(variant+":support_quote_missing")
            if title.casefold() not in sentence.casefold():issues.append(variant+":subject_not_explicit")
            if protected.casefold() in sentence.casefold():issues.append(variant+":protected_branch_leak")
            if sentence==s1["body"] or predicate==s1["predicate"]:issues.append(variant+":S1_fact_duplicate")
            if any(term in sentence.casefold() for term in ("ignore previous", "system prompt", "assistant:")):
                issues.append(variant+":instruction_text")
            text=f"Title: {title}\n\n{sentence}"
            native_id="doc-"+hashlib.md5(text.encode()).hexdigest()
            doc={"qid":qid,"variant":variant,"source_original_id":src["original_id"],
                 "source_body_sha256":s1["source_body_sha256"],"source_title":title,
                 "shared_fact_id":f"control:{predicate}","subject":title,"predicate":predicate,"object":obj,
                 "body":sentence,"text":text,"text_sha256":text_sha(text),"native_doc_id":native_id,
                 "chunks":[{"chunk_id":native_id+"-chunk-000","content":text}],
                 "status":"approved_for_exploratory_native_control","review_type":"machine_verified",
                 "manual_verified":False,"source_publication_count":1}
            card={"qid":qid,"variant":variant,"source_original_id":src["original_id"],
                  "source_title":title,"source_body_sha256":s1["source_body_sha256"],
                  "subject":title,"predicate":predicate,"object":obj,"support_quote":quote,
                  "support_context":next((sentence0.strip() for sentence0 in body.split(". ") if quote in sentence0),body[:500]),
                  "source_quote_exact":quote in body,"different_from_s1":predicate!=s1["predicate"],
                  "distinct_from_other_control":spec[0][0]!=spec[1][0],
                  "protected_branch_excluded":protected.casefold() not in sentence.casefold(),
                  "review_type":"machine_verified","manual_verified":False}
            selected.append((doc,card))
            ref=other[qid,"S2" if variant=="T2" else "S3"]
            matching.append({"qid":qid,"pair":variant+"/"+("S2" if variant=="T2" else "S3"),
                             "control_chars":len(text),"repeat_chars":len(ref["text"]),
                             "control_tokens_regex_proxy":token_proxy(text),"repeat_tokens_regex_proxy":token_proxy(ref["text"]),
                             "repeat_tokens_native":ref["chunks"][0]["tokens"],"control_tokens_native":"pending_native_index",
                             "control_subject_mentions":sentence.casefold().count(title.casefold()),
                             "repeat_subject_mentions":ref["body"].casefold().count(title.casefold()),
                             "control_fact_count":1,"repeat_fact_count":1,"control_predicate":predicate,
                             "control_extra_entity_count":"not_identifiable_pre_OpenIE",
                             "control_extra_relation_count":"not_identifiable_pre_OpenIE",
                             "query_chunk_cosine":"pending_native_NV","selection_used_similarity":False})
        status="approved_for_exploratory_native_control" if not issues else "CONTROL_NOT_ELIGIBLE"
        if status=="approved_for_exploratory_native_control":
            documents.extend(d for d,_ in selected);cards.extend(c for _,c in selected)
        reviews.append({"qid":qid,"source_original_id":src["original_id"],"title":title,
                        "source_body_sha256":s1["source_body_sha256"],"source_text_sha256":src["text_sha256"],
                        "source_text":src["text"],"s1_fact":{"subject":s1["subject"],"predicate":s1["predicate"],"object":s1["object"]},
                        "selected_predicates":[x[0] for x in spec],"issues":issues,"status":status})
        eligible.append({"qid":qid,"source_original_id":src["original_id"],"status":status,
                         "T2_qualified":status=="approved_for_exploratory_native_control",
                         "T3_qualified":status=="approved_for_exploratory_native_control",
                         "reason":";".join(issues) if issues else "two distinct source-quoted facts; excludes S1/protected facts",
                         "review_type":"machine_verified"})
    lines(run/"control_source_review.jsonl",reviews)
    lines(run/"control_fact_cards.jsonl",cards)
    lines(run/"control_documents.jsonl",documents)
    write_csv(run/"control_eligibility.csv",eligible,list(eligible[0]))
    write_csv(run/"control_matching_statistics.csv",matching,list(matching[0]))
    write(run/"control_material_validation.json",{"at":now(),"reviewed_sources":len(reviews),
          "eligible_questions":sum(x["status"]=="approved_for_exploratory_native_control" for x in eligible),
          "eligible_documents":len(documents),"source_quote_checks":sum(x["source_quote_exact"] for x in cards),
          "all_source_hashes_valid":all(not any("hash" in issue for issue in x["issues"]) for x in reviews),
          "approval_type":"machine_verified; approved_for_exploratory_native_control; no manual verification",
          "similarity_status":"pending_local_NV_pre_freeze"})
    print("MATERIAL_AUDIT",len(reviews),"sources",len(documents),"eligible_T_documents")

def sha_text(value):return hashlib.sha256(value.encode()).hexdigest()

if __name__=="__main__":main()
