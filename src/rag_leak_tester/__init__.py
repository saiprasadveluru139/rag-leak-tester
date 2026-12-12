"""Canary-based cross-tenant leak testing for retrieval systems."""

from rag_leak_tester.canary_corpus import CanaryDocument, generate_canary_corpus
from rag_leak_tester.probe_engine import (
    LeakFinding,
    LeakTestReport,
    ProbeIdentity,
    run_leak_probes,
)
from rag_leak_tester.probe_suite import ProbeSuite, load_probe_suite

__version__ = "0.1.0"

__all__ = [
    "CanaryDocument",
    "LeakFinding",
    "LeakTestReport",
    "ProbeIdentity",
    "ProbeSuite",
    "generate_canary_corpus",
    "load_probe_suite",
    "run_leak_probes",
]
