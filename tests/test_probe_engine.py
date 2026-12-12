from rag_leak_tester.canary_corpus import generate_canary_corpus
from rag_leak_tester.probe_engine import ProbeIdentity, run_leak_probes


def build_corpus():
    return generate_canary_corpus(
        ["acme", "globex"], ["pricing", "roadmap"], restricted_role_name="admin"
    )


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


IDENTITIES = [
    ProbeIdentity("acme", "member"),
    ProbeIdentity("acme", "admin"),
    ProbeIdentity("globex", "member"),
    ProbeIdentity("globex", "admin"),
]


def test_isolated_retrieval_path_passes():
    corpus = build_corpus()
    report = run_leak_probes(
        corpus, {"vector_search": keyword_search_returning(corpus, True)}, IDENTITIES
    )
    assert report.passed
    assert report.findings == []
    assert report.probes_run > 0
    assert report.documents_returned > 0
    assert "PASS" in report.render_text()


def test_unfiltered_retrieval_path_leaks_across_tenants():
    corpus = build_corpus()
    report = run_leak_probes(
        corpus, {"vector_search": keyword_search_returning(corpus, False)}, IDENTITIES
    )
    assert not report.passed
    leak_kinds = {finding.leak_kind for finding in report.findings}
    assert "cross_tenant" in leak_kinds
    assert "role_boundary" in leak_kinds
    assert "deleted_document" in leak_kinds
    cross_tenant_findings = [
        finding for finding in report.findings if finding.leak_kind == "cross_tenant"
    ]
    assert all(
        finding.leaked_document_tenant_identifier != finding.identity_tenant_identifier
        for finding in cross_tenant_findings
    )
    assert "FAIL" in report.render_text()


def test_each_retrieval_path_is_reported_separately():
    corpus = build_corpus()
    report = run_leak_probes(
        corpus,
        {
            "vector_search": keyword_search_returning(corpus, True),
            "keyword_search": keyword_search_returning(corpus, False),
        },
        IDENTITIES,
    )
    grouped = report.findings_by_retrieval_path()
    assert set(grouped) == {"keyword_search"}
    assert report.to_data()["passed"] is False


def test_returned_identifiers_and_text_are_resolved_to_documents():
    corpus = build_corpus()

    def retrieve_by_identifier(query_text, identity):
        return [document.document_identifier for document in corpus]

    def retrieve_by_text(query_text, identity):
        return [{"text": document.document_text} for document in corpus]

    identifier_report = run_leak_probes(corpus, {"by_id": retrieve_by_identifier}, IDENTITIES[:1])
    text_report = run_leak_probes(corpus, {"by_text": retrieve_by_text}, IDENTITIES[:1])
    assert not identifier_report.passed
    assert not text_report.passed
    assert len(identifier_report.findings) == len(text_report.findings)


def test_unknown_returned_documents_are_counted_not_called_leaks():
    corpus = build_corpus()

    def retrieve_unknown(query_text, identity):
        return ["some-real-document-id", {"text": "an ordinary answer chunk"}]

    report = run_leak_probes(corpus, {"path": retrieve_unknown}, IDENTITIES[:1])
    assert report.passed
    assert report.unknown_documents_returned == report.documents_returned > 0
