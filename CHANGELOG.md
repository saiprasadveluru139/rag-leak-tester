# Changelog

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
