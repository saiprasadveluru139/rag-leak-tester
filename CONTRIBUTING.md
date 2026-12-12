# Contributing

Thanks for considering a contribution.

## Setup

```bash
pip install -e ".[dev]"
pytest
```

All tests must pass before a change is merged. New behaviour needs new
tests, and names in the code are full descriptive words — no abbreviations
a new reader would need a glossary for.

## What is most useful right now

- New retrieval-path adapters: a path is any callable (or command) that
  answers a query for one identity. Adapters for specific frameworks are
  welcome as examples, as long as the core stays dependency-free.
- New probe shapes: query strategies that surface leaks the topic and
  marker-targeted probes miss (for example, paraphrase probes), with tests
  showing a system that passes today's probes and fails the new one.
- Reports of false negatives: a retrieval setup that leaked a canary
  document this tester did not flag is the most valuable issue you can file.
  Please include a minimal suite file and retrieval command that reproduce it.
