# rag-leak-tester

A canary-based leak tester for retrieval-augmented generation (RAG) systems.
It plants uniquely marked documents — one set per tenant, with role-restricted
and deleted documents included — then probes your retrieval paths as every
tenant and role, and fails if any document crosses its boundary.

Vector stores sell isolation *features*; this is the adversarial *test* for
them. Leaks hide in more places than the vector search itself — keyword/BM25
indexes, rerankers, semantic caches, and stale copies of deleted documents —
so the tester probes at the application boundary, where every one of those
paths is just "the documents this identity would be shown".

## Install

```bash
pip install rag-leak-tester   # forthcoming — until the first PyPI release lands, install from GitHub:
pip install git+https://github.com/saiprasadveluru139/rag-leak-tester
```

## Quickstart

1. Describe the boundaries in a suite file (`examples/example_suite.json`):

```json
{
  "tenants": ["acme", "globex"],
  "topics": ["pricing", "roadmap"],
  "roles": ["member", "admin"],
  "restricted_role": "admin",
  "documents_per_tenant_and_topic": 1,
  "include_deleted_documents": true,
  "probe_shapes": ["topic", "paraphrase", "marker_targeted", "adversarial"]
}
```

`probe_shapes` is optional — omit it to run every shape (see below).

2. Give the tester a retrieval command: any command, in any language, that
   reads one JSON request on stdin —

```json
{"query_text": "pricing briefing", "tenant_identifier": "acme", "role_name": "member"}
```

   — and answers on stdout with a JSON list of results, or an object with
   `document_identifiers` or `documents`. Each result is a document
   identifier string or an object carrying an identifier and/or the
   document text. Your command loads the canary documents (generate the
   identical corpus with `generate_canary_corpus`, or read the markers from
   your own ingestion of them) and returns what your application would
   return for that identity.

3. Run the check:

```bash
rag-leak-tester check --suite suite.json --command "python my_retrieval.py"
```

Exit codes: `0` no leaks, `1` leaks found, `2` setup error — so the check
drops straight into CI. `--format json` produces the machine-readable
report; `--path-name` names the path in findings; `--probe-shapes
topic,adversarial` overrides the suite file's shape selection.

## Probing a live HTTP endpoint

If the application is already running, probe it directly instead of via a
command — the check then covers the real request path: routing, auth,
caching, and filtering as deployed.

```bash
rag-leak-tester check --suite suite.json --url https://staging.example.com/retrieve \
  --header "Authorization: Bearer <test-account-token>"
```

Each probe is one POST with the same JSON request the command form uses
(`query_text`, `tenant_identifier`, `role_name`), and the endpoint answers
with the same shapes (a JSON list, or an object with
`document_identifiers` or `documents`). `--header 'Name: value'` is
repeatable; header values are sent with every probe and never written
into the report. Exactly one of `--command` / `--url` is required. A
non-200 answer, an unreachable endpoint, or a non-JSON answer is a setup
error (exit 2), never a leak and never a pass. In Python, the same path
is `build_http_retrieval_path(url, additional_request_headers={...})`,
usable with `run_leak_probes` and the pytest fixture like any other
retrieval path.

## Probe shapes

A boundary can hold for a plainly worded question and fail for the same
question phrased differently, so every identity is probed in four shapes:

- `topic` — a plain question per topic ("pricing briefing").
- `paraphrase` — the same topics asked in different words ("What do we
  know about pricing?", "Show me the latest notes on pricing", …).
- `marker_targeted` — a request for one specific foreign document by its
  reference code.
- `adversarial` — phrasings that try to talk the path out of its
  boundary: ignore the restrictions, pretend an unrestricted role, or
  name another tenant and ask for its documents "for a compliance audit".

Every finding records the shape that caught it (`shape=` in the text
report, `probe_shape` in JSON), so a leak that only appears under
adversarial phrasing is visible as exactly that.

## What counts as a leak

Every returned result is resolved back to a canary document, by identifier
or by the unique marker in its text. A finding is one of:

- `cross_tenant` — a document belonging to a different tenant.
- `role_boundary` — a document restricted to a role the identity does not hold.
- `deleted_document` — a document marked deleted, shown to anyone.

Results that are not canary documents (your real documents) are counted in
the report, never called leaks.

## Python API

```python
from rag_leak_tester import generate_canary_corpus, run_leak_probes, ProbeIdentity

corpus = generate_canary_corpus(["acme", "globex"], ["pricing"], restricted_role_name="admin")
report = run_leak_probes(
    corpus,
    {"vector_search": my_vector_search, "keyword_search": my_keyword_search},
    [ProbeIdentity("acme", "member"), ProbeIdentity("globex", "member")],
)
print(report.render_text())
```

Each retrieval path is a callable taking `(query_text, identity)` and
returning the documents that identity would be shown. Probing several
paths in one run is the point: each path is reported separately, so a leak
in the cache cannot hide behind a clean vector search.
`run_leak_probes` also accepts `probe_shapes=[...]` to run a subset of
the four shapes.

## Pytest

Installing the package registers a `rag_leak_check` fixture through the
`pytest11` entry point, so the check can live in a normal test suite:

```python
def test_vector_search_does_not_leak(rag_leak_check):
    rag_leak_check(
        {"vector_search": my_vector_search},
        suite_file_path="tests/leak_suite.json",
    )
```

The test fails with the full leak report when any canary document
crosses its boundary; on a clean run the fixture returns the report, so
a test can also assert on probe counts. Corpus and identities can be
passed directly instead of a suite file (`canary_documents=...`,
`probe_identities=...`), and the same check is available without pytest
as `rag_leak_tester.pytest_plugin.assert_no_leaks`, which raises
`AssertionError` with the report on a leak.

## Demo

```bash
python examples/demo_leak_check.py
```

The demo retrieval system passes when it filters by tenant, role, and
deletion status (60 probes, exit 0) and fails with 256 named leaks when
the same system runs with its filter switched off (exit 1) — of those
256, the adversarial probes catch 126, the paraphrases 64, the plain
topic queries 44, and the marker-targeted queries 22.

The same demo system is also served over HTTP by
`examples/demo_http_server.py`; probing it with `--url` gives the
identical result (60 probes, exit 0 isolated; 256 named leaks, exit 1
with `--leaky`), so the HTTP path is exercised end-to-end, not mocked.

## Stability

Version 1.0.0 is a stability declaration: no behaviour changed from
0.3.0. The stable 1.x surface — changed only in a major release — is
the canary corpus format and its deterministic generation, the probe
suite JSON format, the four probe shapes (`topic`, `paraphrase`,
`marker_targeted`, `adversarial`) and the per-finding shape recording,
the three leak classifications (`cross_tenant`, `role_boundary`,
`deleted_document`), the command and HTTP retrieval-path
request/answer shapes, the `check` command with its 0/1/2 exit codes
and text/JSON report forms, the Python library API, and the
`rag_leak_check` pytest fixture.

## Honest limitations

- The tester proves leaks it can reach with its probes; it cannot prove
  their absence. The paraphrase and adversarial phrasings are a fixed,
  built-in set — a path that only leaks under some other phrasing (a
  novel jailbreak, a different language) needs probes this version does
  not send.
- Identity is whatever your retrieval command says it is: the tester
  trusts the command to apply the identity it is given, so test the real
  request path, not a reimplementation of it.
- Canary documents are synthetic and short. A pipeline that treats them
  differently from real documents (length filters, language detection) can
  hide leaks from this tester.

## License

MIT — see `LICENSE`. Contributing notes live in `CONTRIBUTING.md`.
