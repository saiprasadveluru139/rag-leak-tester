"""Pytest integration: run the canary leak check inside a test suite.

Once the package is installed, pytest picks this module up automatically
through the ``pytest11`` entry point, so leak-testing a retrieval path is
one fixture away::

    def test_vector_search_does_not_leak(rag_leak_check):
        rag_leak_check(
            {"vector_search": my_vector_search},
            suite_file_path="tests/leak_suite.json",
        )

The check fails the test with the full leak report when any canary
document crosses its boundary, and returns the report when it passes, so
a test can also assert on probe counts. The same check is available
without pytest through :func:`assert_no_leaks`, for test code that builds
its assertions in helper functions.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Iterable

import pytest

from rag_leak_tester.canary_corpus import CanaryDocument
from rag_leak_tester.probe_engine import (
    LeakTestReport,
    ProbeIdentity,
    RetrievalPath,
    run_leak_probes,
)
from rag_leak_tester.probe_suite import load_probe_suite


def assert_no_leaks(
    retrieval_paths: dict[str, RetrievalPath],
    *,
    suite_file_path: str | Path | None = None,
    canary_documents: list[CanaryDocument] | None = None,
    probe_identities: list[ProbeIdentity] | None = None,
    probe_shapes: Iterable[str] | None = None,
) -> LeakTestReport:
    """Run the leak probes and raise ``AssertionError`` if anything leaks.

    The corpus and identities come from ``suite_file_path`` when it is
    given, or from ``canary_documents`` and ``probe_identities``. Explicit
    arguments win over the suite file, and ``probe_shapes`` wins over the
    suite file's own selection. Returns the report on a clean run.
    """
    if suite_file_path is not None:
        probe_suite = load_probe_suite(suite_file_path)
        if canary_documents is None:
            canary_documents = probe_suite.canary_documents
        if probe_identities is None:
            probe_identities = probe_suite.probe_identities
        if probe_shapes is None:
            probe_shapes = probe_suite.probe_shapes
    if canary_documents is None or probe_identities is None:
        raise ValueError(
            "give suite_file_path, or both canary_documents and probe_identities"
        )
    report = run_leak_probes(
        canary_documents,
        retrieval_paths,
        probe_identities,
        probe_shapes=probe_shapes,
    )
    if not report.passed:
        raise AssertionError(f"rag-leak-tester found leaks:\n{report.render_text()}")
    return report


@pytest.fixture
def rag_leak_check() -> Callable[..., LeakTestReport]:
    """Fixture: run the canary leak check, failing the test on any leak.

    Call it with a mapping of retrieval path names to callables, plus
    either ``suite_file_path=...`` or ``canary_documents=...`` and
    ``probe_identities=...`` (see :func:`assert_no_leaks`).
    """
    return assert_no_leaks
