# Changelog

## 1.0.0 — 2026-12-12

Stability declaration — no behaviour change from 0.3.0. The stable 1.x
surface, changed only in a major release, is: the canary corpus format
and its deterministic generation, the probe suite JSON format, the four
probe shapes (`topic`, `paraphrase`, `marker_targeted`, `adversarial`)
and the per-finding shape recording, the three leak classifications
(`cross_tenant`, `role_boundary`, `deleted_document`), the command and
HTTP retrieval-path request/answer shapes, the `check` command with its
0/1/2 exit codes and text/JSON report forms, the Python library API, and
the `rag_leak_check` pytest fixture. Development Status moves to Beta.

## 0.3.0 — 2026-12-12

- HTTP retrieval path: a live application endpoint can now be probed
  directly, with no local stand-in command. `build_http_retrieval_path`
  POSTs each probe as a JSON body (`query_text`, `tenant_identifier`,
  `role_name`) and accepts the same answer shapes as the command path (a
  JSON list, or an object with `document_identifiers` or `documents`) —
  the response parsing is one shared function, so the two paths cannot
  drift apart. Non-200 answers, unreachable endpoints, and non-JSON or
  unusable answers raise `RetrievalHttpError`, which the CLI reports as a
  setup error (exit 2), never as a leak or a pass.
- CLI: `check` accepts `--url <endpoint>` instead of `--command`, plus
  repeatable `--header 'Name: value'` arguments for endpoints that need a
  test-account credential or tenant header; header values are sent with
  every probe and never written into the report. Exactly one of
  `--command` / `--url` is required; `--header` without `--url`, a
  malformed header, and a non-HTTP(S) URL are setup errors.
- Runnable HTTP demo (`examples/demo_http_server.py`): the demo retrieval
  system served over HTTP passes the same check (60 probes, exit 0) and
  fails with the same 256 named leaks with its filter off (exit 1), so
  the HTTP path is verified end-to-end against a real socket, not a mock.

## 0.2.0 — 2026-12-11

- Paraphrase and adversarial probe shapes: every identity is now probed
  in four shapes — `topic` (plain questions), `paraphrase` (the same
  topics in different words), `marker_targeted` (a specific foreign
  document by reference code), and `adversarial` (ignore-the-restrictions,
  pretend-a-role, and name-another-tenant phrasings). Every finding
  records the shape that caught it in both report forms, and the report
  groups findings by shape (`findings_by_probe_shape`). Probe sets are
  built as `ProbeQuery` values by the now-public `build_probe_queries`.
- Shape selection: `run_leak_probes(..., probe_shapes=[...])`, a suite
  file `probe_shapes` field, and a `--probe-shapes` CLI override;
  unknown or empty selections are setup errors.
- Pytest plugin: installing the package registers a `rag_leak_check`
  fixture via the `pytest11` entry point — the leak check becomes a
  normal pytest test that fails with the full report — plus
  `assert_no_leaks` for use without the fixture.
- Demo re-verified with the new probe set: the isolated system passes
  (60 probes, exit 0); the filter-off variant fails with 256 named
  leaks, 126 of them caught only by the adversarial probes.

## 0.1.0 — 2026-12-11

First release.

- Canary corpus generation (`generate_canary_corpus`): deterministic,
  uniquely marked documents per tenant and topic, plus an optional
  role-restricted document per tenant and a deleted document per tenant
  that no identity may ever be shown.
- Probe engine (`run_leak_probes`): probes every named retrieval path as
  every (tenant, role) identity with topic queries and marker-targeted
  queries, and classifies each returned canary document as a
  `cross_tenant`, `role_boundary`, or `deleted_document` leak. Returned
  results are resolved to canary documents by identifier or by the marker
  in their text; results that are not canary documents are counted, never
  called leaks.
- Probe suite files (JSON): tenants, topics, roles, an optional restricted
  role, documents per tenant and topic, and the deleted-document toggle,
  validated on load.
- Command retrieval path: any external command that reads one JSON request
  on stdin and answers with JSON on stdout can be probed, so the tester
  needs none of the application's dependencies.
- `rag-leak-tester check` CLI with text and JSON reports and exit codes
  0 (no leaks), 1 (leaks found), and 2 (setup error).
- Runnable demo: an isolated retrieval system passes; the same system
  with its tenant filter switched off fails with 66 named leaks.
