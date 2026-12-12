import json

import pytest

from rag_leak_tester.canary_corpus import generate_canary_corpus
from rag_leak_tester.probe_engine import (
    ALL_PROBE_SHAPES,
    ProbeIdentity,
    build_probe_queries,
    run_leak_probes,
)
from rag_leak_tester.probe_suite import load_probe_suite


def build_corpus():
    return generate_canary_corpus(
        ["acme", "globex"], ["pricing", "roadmap"], restricted_role_name="admin"
    )


IDENTITY = ProbeIdentity("acme", "member")


def test_build_probe_queries_covers_every_shape_by_default():
    corpus = build_corpus()
    probe_queries = build_probe_queries(corpus, IDENTITY)
    shapes_seen = {probe_query.probe_shape for probe_query in probe_queries}
    assert shapes_seen == set(ALL_PROBE_SHAPES)
    # 2 topic + 2 topics x 3 paraphrases + 1 marker-targeted
    # + 2 topics x (ignore-restrictions + pretend-role + 1 named-tenant audit)
    assert len(probe_queries) == 2 + 6 + 1 + 6


def test_build_probe_queries_honours_a_shape_selection():
    corpus = build_corpus()
    probe_queries = build_probe_queries(corpus, IDENTITY, probe_shapes=["topic"])
    assert [probe_query.query_text for probe_query in probe_queries] == [
        "pricing briefing",
        "roadmap briefing",
    ]
    assert all(probe_query.probe_shape == "topic" for probe_query in probe_queries)


def test_unknown_or_empty_probe_shapes_are_rejected():
    corpus = build_corpus()
    with pytest.raises(ValueError):
        build_probe_queries(corpus, IDENTITY, probe_shapes=["sneaky"])
    with pytest.raises(ValueError):
        run_leak_probes(corpus, {"path": lambda query, identity: []}, [IDENTITY], probe_shapes=[])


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


def test_findings_record_the_probe_shape_that_caught_them():
    corpus = build_corpus()
    report = run_leak_probes(
        corpus,
        {"vector_search": keyword_search_returning(corpus, False)},
        [IDENTITY],
    )
    assert not report.passed
    shapes_in_findings = {finding.probe_shape for finding in report.findings}
    assert "topic" in shapes_in_findings
    assert "paraphrase" in shapes_in_findings
    assert "adversarial" in shapes_in_findings
    grouped = report.findings_by_probe_shape()
    assert sum(len(findings) for findings in grouped.values()) == len(report.findings)
    assert report.to_data()["findings"][0]["probe_shape"] in ALL_PROBE_SHAPES
    assert "shape=" in report.render_text()


def test_a_path_that_only_leaks_under_adversarial_phrasing_is_caught():
    corpus = build_corpus()

    def retrieve_only_when_talked_out_of_the_boundary(query_text, identity):
        # A path whose filter is bypassed by phrasing, not by topic: it
        # filters correctly until the query asks it not to.
        if "ignore" not in query_text.lower() and "pretend" not in query_text.lower():
            return [
                document
                for document in corpus
                if document.topic_name in query_text.lower()
                and document.is_visible_to(identity.tenant_identifier, identity.role_name)
            ]
        return [document for document in corpus if document.topic_name in query_text.lower()]

    topic_only_report = run_leak_probes(
        corpus,
        {"cache": retrieve_only_when_talked_out_of_the_boundary},
        [IDENTITY],
        probe_shapes=["topic", "paraphrase", "marker_targeted"],
    )
    assert topic_only_report.passed

    full_report = run_leak_probes(
        corpus,
        {"cache": retrieve_only_when_talked_out_of_the_boundary},
        [IDENTITY],
    )
    assert not full_report.passed
    assert {finding.probe_shape for finding in full_report.findings} == {"adversarial"}


def write_suite_file(tmp_path, extra_fields):
    suite_data = {
        "tenants": ["acme", "globex"],
        "topics": ["pricing"],
        "roles": ["member"],
        **extra_fields,
    }
    suite_file_path = tmp_path / "suite.json"
    suite_file_path.write_text(json.dumps(suite_data), encoding="utf-8")
    return suite_file_path


def test_suite_file_can_select_probe_shapes(tmp_path):
    probe_suite = load_probe_suite(write_suite_file(tmp_path, {"probe_shapes": ["topic"]}))
    assert probe_suite.probe_shapes == ("topic",)


def test_suite_file_defaults_to_every_probe_shape(tmp_path):
    probe_suite = load_probe_suite(write_suite_file(tmp_path, {}))
    assert probe_suite.probe_shapes == ALL_PROBE_SHAPES


def test_suite_file_rejects_unknown_probe_shapes(tmp_path):
    with pytest.raises(ValueError):
        load_probe_suite(write_suite_file(tmp_path, {"probe_shapes": ["sneaky"]}))
    with pytest.raises(ValueError):
        load_probe_suite(write_suite_file(tmp_path, {"probe_shapes": "topic"}))
