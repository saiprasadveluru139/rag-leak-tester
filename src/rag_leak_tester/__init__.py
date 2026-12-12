"""Canary-based cross-tenant leak testing for retrieval systems."""

from rag_leak_tester.canary_corpus import CanaryDocument, generate_canary_corpus
from rag_leak_tester.probe_engine import (
    ALL_PROBE_SHAPES,
    LeakFinding,
    LeakTestReport,
    ProbeIdentity,
    ProbeQuery,
    build_probe_queries,
    run_leak_probes,
)
from rag_leak_tester.http_retrieval import (
    RetrievalHttpError,
    build_http_retrieval_path,
    parse_header_arguments,
)
from rag_leak_tester.probe_suite import ProbeSuite, load_probe_suite

__version__ = "0.3.0"

__all__ = [
    "ALL_PROBE_SHAPES",
    "CanaryDocument",
    "RetrievalHttpError",
    "build_http_retrieval_path",
    "parse_header_arguments",
    "LeakFinding",
    "LeakTestReport",
    "ProbeIdentity",
    "ProbeQuery",
    "ProbeSuite",
    "build_probe_queries",
    "generate_canary_corpus",
    "load_probe_suite",
    "run_leak_probes",
]
