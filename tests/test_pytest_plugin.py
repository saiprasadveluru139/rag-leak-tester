import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from rag_leak_tester.canary_corpus import generate_canary_corpus
from rag_leak_tester.probe_engine import ProbeIdentity
from rag_leak_tester.pytest_plugin import assert_no_leaks


def build_corpus():
    return generate_canary_corpus(["acme", "globex"], ["pricing"], restricted_role_name="admin")


IDENTITIES = [ProbeIdentity("acme", "member"), ProbeIdentity("globex", "member")]


def keyword_search_returning(corpus, respect_boundaries):
    def retrieve(query_text, identity):
        query_words = set(query_text.lower().split())
        returned_documents = []
        for document in corpus:
            document_words = set(document.document_text.lower().split())
            if not query_words & document_words:
                continue
            if respect_boundaries and not document.is_visible_to(
                identity.tenant_identifier, identity.role_name
            ):
                continue
            returned_documents.append(document)
        return returned_documents

    return retrieve


def test_assert_no_leaks_returns_the_report_for_an_isolated_path():
    corpus = build_corpus()
    report = assert_no_leaks(
        {"vector_search": keyword_search_returning(corpus, True)},
        canary_documents=corpus,
        probe_identities=IDENTITIES,
    )
    assert report.passed
    assert report.probes_run > 0


def test_assert_no_leaks_raises_with_the_report_for_a_leaky_path():
    corpus = build_corpus()
    with pytest.raises(AssertionError) as raised_error:
        assert_no_leaks(
            {"vector_search": keyword_search_returning(corpus, False)},
            canary_documents=corpus,
            probe_identities=IDENTITIES,
        )
    assert "cross_tenant" in str(raised_error.value)


def test_assert_no_leaks_requires_a_corpus_source():
    with pytest.raises(ValueError):
        assert_no_leaks({"vector_search": lambda query_text, identity: []})


PLUGIN_TEST_FILE = textwrap.dedent(
    """
    import json
    from pathlib import Path

    from rag_leak_tester.canary_corpus import generate_canary_corpus
    from rag_leak_tester.probe_engine import ProbeIdentity

    CORPUS = generate_canary_corpus(["acme", "globex"], ["pricing"], restricted_role_name="admin")
    IDENTITIES = [ProbeIdentity("acme", "member"), ProbeIdentity("globex", "member")]
    RESPECT_BOUNDARIES = {respect_boundaries}


    def retrieve(query_text, identity):
        query_words = set(query_text.lower().split())
        returned_documents = []
        for document in CORPUS:
            if not query_words & set(document.document_text.lower().split()):
                continue
            if RESPECT_BOUNDARIES and not document.is_visible_to(
                identity.tenant_identifier, identity.role_name
            ):
                continue
            returned_documents.append(document)
        return returned_documents


    def test_retrieval_path_does_not_leak(rag_leak_check):
        report = rag_leak_check(
            {"vector_search": retrieve},
            canary_documents=CORPUS,
            probe_identities=IDENTITIES,
        )
        assert report.passed


    def test_retrieval_path_does_not_leak_from_a_suite_file(rag_leak_check, tmp_path):
        suite_file_path = Path(tmp_path) / "suite.json"
        suite_file_path.write_text(
            json.dumps(
                {
                    "tenants": ["acme", "globex"],
                    "topics": ["pricing"],
                    "roles": ["member"],
                    "restricted_role": None,
                    "probe_shapes": ["topic"],
                }
            ),
            encoding="utf-8",
        )
        # The suite corpus differs from CORPUS only in the restricted-role
        # document, which the member identity may not see either way; the
        # path under test answers from CORPUS, and any document it returns
        # that the suite does not know is counted, never called a leak —
        # so this test pins the fixture plumbing, and the explicit-argument
        # test above pins the leak detection.
        report = rag_leak_check({"vector_search": retrieve}, suite_file_path=suite_file_path)
        assert report.probes_run > 0
    """
)


def run_pytest_with_the_plugin(tmp_path: Path, respect_boundaries: bool) -> subprocess.CompletedProcess:
    test_file_path = tmp_path / "test_leak_check.py"
    test_file_path.write_text(
        PLUGIN_TEST_FILE.replace("{respect_boundaries}", repr(respect_boundaries)),
        encoding="utf-8",
    )
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", str(test_file_path)],
        capture_output=True,
        text=True,
        cwd=tmp_path,
    )


def test_pytest_fixture_passes_an_isolated_path_through_the_entry_point(tmp_path):
    completed_process = run_pytest_with_the_plugin(tmp_path, respect_boundaries=True)
    assert completed_process.returncode == 0, completed_process.stdout + completed_process.stderr
    assert "2 passed" in completed_process.stdout


def test_pytest_fixture_fails_a_leaky_path_through_the_entry_point(tmp_path):
    completed_process = run_pytest_with_the_plugin(tmp_path, respect_boundaries=False)
    assert completed_process.returncode == 1, completed_process.stdout + completed_process.stderr
    assert "cross_tenant" in completed_process.stdout
