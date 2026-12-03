#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path

from experiments.dccer_v7_1.reference_resolver import norm
from experiments.dccer_v7_1_r2.independent_tests import run as run_r2
from .reference_resolver import CoverageReliableReferenceResolver

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "runs/20261130_dccer_v71_r3_bottleneck_repair/reference_independent_semantic_tests.json"


def resolve(subject, predicate, docs):
    return CoverageReliableReferenceResolver([{"index": i, "title": t, "text": x} for i,(t,x) in enumerate(docs)]).resolve(subject,predicate)


def run():
    inherited = run_r2()
    tests = list(inherited["tests"])
    def add(name, passed, actual, expected, requirement):
        tests.append({"name":name,"family":"R3_COVERAGE_SAFETY","positive":True,"passed":bool(passed),
                      "actual":actual,"expected":expected,"general_requirement":requirement,
                      "test_provenance":"SYNTHETIC_NON_MANIFEST_DEVELOPMENT_TEST"})
    r=resolve("Pasha Vale","country",[("Pasha Vale","Pasha Vale (also Romanized as Pāshā; also known as Old Vale) is a village in North District, Iran.")])
    add("alias_semicolon_geographic_definition",norm(r.value or "")==norm("Iran"),{"value":r.value,"status":r.status},"Iran","Alias punctuation before the definitional clause must not truncate country evidence.")
    r=resolve("Nameless Islet","country",[("Nameless Islet",'Nameless Islet (Spanish: "Isla Sin Nombre") is an islet in Ecuador.')])
    add("language_label_not_second_country",norm(r.value or "")==norm("Ecuador"),{"value":r.value,"status":r.status},"Ecuador","A language label is not a country-of-location candidate.")
    r=resolve("Good-By Film!","director",[("Good-By Film!","Good- By Film! or Goodbye Film is a 1923 comedy film directed by Jane Roe."),("Jane Roe","Jane Roe was a director.")])
    add("punctuated_title_first_role_trigger",norm(r.value or "")==norm("Jane Roe"),{"value":r.value,"status":r.status},"Jane Roe","The first lead role trigger remains attributable despite title punctuation variation.")
    r=resolve("Rob Example","date_of_birth",[("Rob Example","Robert Ian Example (born 17 March 1962) is an Australian director.")])
    add("short_title_full_name_leading_birth",norm(r.value or "")==norm("17 March 1962"),{"value":r.value,"status":r.status},"17 March 1962","Unique title identity permits a leading full-name biographical birth statement.")
    r=resolve("Marcel Example","country",[("Marcel Example","Marcel Example (born 1890 in Poland) was a physician who later worked in France.")])
    add("birth_and_work_country_not_nationality",r.value is None,{"value":r.value,"status":r.status},None,"Birth and work locations alone do not entail nationality.")
    return {"status":"PASS" if all(x["passed"] for x in tests) else "FAIL","test_role":"DEVELOPMENT_TEST_NOT_BLIND_VALIDATION",
            "fixed300_members":0,"uses_gold_answers":False,"uses_support_labels":False,"uses_qid_specific_rules":False,
            "total":len(tests),"passed":sum(x["passed"] for x in tests),"tests":tests}


def main():
    result=run(); OUTPUT.parent.mkdir(parents=True,exist_ok=True); OUTPUT.write_text(json.dumps(result,ensure_ascii=False,indent=2,sort_keys=True))
    print(json.dumps({k:result[k] for k in ('status','passed','total','test_role')},ensure_ascii=False))
    if result['status']!='PASS': raise SystemExit(1)


if __name__=='__main__': main()
