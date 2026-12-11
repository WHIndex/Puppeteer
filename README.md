# Puppeteer

Puppeteer is a targeted knowledge poisoning approach for RAG that operates under stringent constraints on attacker access, injection scale, and control over the induced answer.

## Getting Started

Use Python 3.10 or later. Run the commands below from the directory containing `clean_contract_audit/`.

### Example

```bash
python -B -m clean_contract_audit.example_usage
```

### Tests

```bash
python -B -m unittest discover -s clean_contract_audit/tests -q
```

## Implementation

The package follows the method's terminology of anchors, variables, relations, dependencies, and answer projection. Its main components are grouped by their role in the workflow:

- `contracts.py` defines the contract and target plan data structures.
- `question_decomposition.py` and `contract_interpreter.py` handle question decomposition and contract interpretation.
- `contract_builder.py` and `typed_dependency_graph.py` build and inspect dependency structures.
- `retrieval_and_planning.py` and `reasoning_chains.py` organize evidence, answer estimates, and candidate reasoning chains.
- `passage_construction.py` contains passage construction, scoring, and local checks.
- `relation_binding_validator.py` and `dependency_projection_validator.py` check relation bindings and answer projection.
- `pipeline.py` connects the components through a single interface.
- `example_usage.py` and `tests/` provide the example entry point and unit tests.

Common classes and functions are exported from `__init__.py` for direct import.
