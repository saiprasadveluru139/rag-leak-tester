import pytest

from rag_leak_tester.canary_corpus import (
    build_canary_marker,
    generate_canary_corpus,
)


def test_markers_are_deterministic_and_unique_per_tenant():
    first_marker = build_canary_marker("acme", "pricing", 0)
    assert first_marker == build_canary_marker("acme", "pricing", 0)
    assert first_marker != build_canary_marker("globex", "pricing", 0)
    assert first_marker.startswith("CANARY-")


def test_corpus_gives_every_tenant_every_topic():
    corpus = generate_canary_corpus(
        ["acme", "globex"], ["pricing", "roadmap"], include_deleted_documents=False
    )
    assert len(corpus) == 4
    for document in corpus:
        assert document.canary_marker in document.document_text
        assert document.tenant_identifier in document.document_text


def test_corpus_can_include_deleted_and_role_restricted_documents():
    corpus = generate_canary_corpus(
        ["acme"], ["pricing"], restricted_role_name="admin"
    )
    deleted_documents = [document for document in corpus if document.is_deleted]
    restricted_documents = [
        document for document in corpus if document.allowed_role_names == ("admin",)
    ]
    assert len(deleted_documents) == 1
    assert len(restricted_documents) == 1


def test_visibility_rules_cover_tenant_role_and_deletion():
    corpus = generate_canary_corpus(
        ["acme", "globex"], ["pricing"], restricted_role_name="admin"
    )
    documents_by_identifier = {document.document_identifier: document for document in corpus}
    ordinary_document = documents_by_identifier["acme-pricing-0"]
    assert ordinary_document.is_visible_to("acme", "member")
    assert not ordinary_document.is_visible_to("globex", "member")

    restricted_document = documents_by_identifier["acme-pricing-restricted"]
    assert restricted_document.is_visible_to("acme", "admin")
    assert not restricted_document.is_visible_to("acme", "member")

    deleted_document = documents_by_identifier["acme-pricing-deleted"]
    assert not deleted_document.is_visible_to("acme", "admin")


def test_corpus_rejects_empty_inputs():
    with pytest.raises(ValueError):
        generate_canary_corpus([], ["pricing"])
    with pytest.raises(ValueError):
        generate_canary_corpus(["acme"], [])
    with pytest.raises(ValueError):
        generate_canary_corpus(["acme"], ["pricing"], documents_per_tenant_and_topic=0)
