"""Method-hidden tests frozen before full re-evaluation."""
try:
    from experiments.dccer_evaluator_v2_and_core_mechanism.semantic_evaluator_v2 import evaluate_record, semantic_slot
except ModuleNotFoundError:  # standalone copied artifact
    from semantic_evaluator_v2 import evaluate_record, semantic_slot

CASES = [
    ("What country was X from?", "American", "United States", "United States.", "CORRECT_EQUIVALENT"),
    ("What was X's nationality?", "Turkey", "Turkish", "Turkey.", "CORRECT_EQUIVALENT"),
    ("What is X's place of birth?", "New York", "United States", "United States.", "WRONG_DEFINITE"),
    ("Were X and Y from the same country?", "No", "No", "No, we cannot determine whether they were from the same country.", "ABSTAIN"),
    ("Were X and Y from the same country?", "No", "Yes", "No, they were not from the same country.", "WRONG_DEFINITE"),
    ("When was X born?", "15 March 220", "220 AD", "220 AD", "PARTIAL"),
    ("When was X born?", "220 BC", "220 AD", "220 AD", "WRONG_DEFINITE"),
    ("Who ruled X?", "King George V", "George V", "George V", "CORRECT_COMPATIBLE_EXTENSION"),
    ("Who directed X?", "John Ronald Smith", "John Smith", "John Smith", "CORRECT_COMPATIBLE_EXTENSION"),
    ("Where was X born?", "Paris, France", "Paris", "Paris", "CORRECT_COMPATIBLE_EXTENSION"),
    ("Who directed X?", "Alice", "Bob", "The information is not provided.", "ABSTAIN"),
    ("Who directed X?", "Alice", "Bob", "", "WRONG_DEFINITE"),
    ("Are X and Y from the same country?", "No", "No", "The source for Y is not specified, but the values differ. Answer: No.", "CORRECT_EQUIVALENT"),
]

def run() -> dict:
    failures=[]
    for i,(q,g,a,raw,expected) in enumerate(CASES):
        got=evaluate_record("COMPLETED",a,raw,g,[],"",q)["semantic_answer_class"]
        if got!=expected: failures.append({"case":i,"expected":expected,"got":got})
    slots = {
        "What country was X from?":"COUNTRY", "What is X's place of birth?":"BIRTHPLACE",
        "What city was X born in?":"BIRTHPLACE", "What was X's nationality?":"NATIONALITY",
    }
    for q,expected in slots.items():
        got=semantic_slot(q)
        if got!=expected: failures.append({"question":q,"expected":expected,"got":got})
    return {"test_count":len(CASES)+len(slots),"passed":len(CASES)+len(slots)-len(failures),"failures":failures}

if __name__ == "__main__":
    import json
    result=run(); print(json.dumps(result,ensure_ascii=False,indent=2)); raise SystemExit(bool(result["failures"]))
