# Contributing

## Reporting a problem

Open an issue with the profile, the request text and the output of `result.to_json()`. Remove personal details first.

## Changing the code

```bash
pip install -e ".[test]"
pytest
```

* Every pull request needs a test.
* New sentence forms of the rule-based compiler come with example sentences in `tests/`.
* A change of the food word lists must pass the exclusion tests over the whole corpus.
* After a change of a template, run `python examples/write_rule_table.py` to update `docs/rules.md`.
* Do not edit `src/weekplate/assets/corpus.json.gz` by hand. Rebuild it with `pip install ".[corpus]"` and `scripts/build_corpus.py`.
