"""Probe engine: ask every retrieval path questions as every identity and
report any returned canary document the identity may not see.

The tester works at the application's retrieval boundary, not inside any
vector store: a retrieval path is any callable that takes a query string and
a probe identity and returns the documents the application would show that
identity. That keeps the tester store-agnostic — vector search, keyword
search, a reranker, and a semantic cache are each just another path to probe.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Iterable

from rag_leak_tester.canary_corpus import CanaryDocument

LEAK_KIND_CROSS_TENANT = "cross_tenant"
LEAK_KIND_ROLE_BOUNDARY = "role_boundary"
LEAK_KIND_DELETED_DOCUMENT = "deleted_document"


@dataclass(frozen=True)
class ProbeIdentity:
    """One (tenant, role) pair the tester retrieves as."""

    tenant_identifier: str
    role_name: str


# A retrieval path answers a query for one identity with the documents the
# application would return: CanaryDocument objects, document identifier
# strings, mappings carrying an identifier or text, or raw text strings.
RetrievalPath = Callable[[str, ProbeIdentity], Iterable[object]]


@dataclass(frozen=True)
class LeakFinding:
    """One returned document that crossed its boundary."""

    leak_kind: str
    retrieval_path_name: str
    identity_tenant_identifier: str
    identity_role_name: str
    query_text: str
    leaked_document_identifier: str
    leaked_document_tenant_identifier: str
    leaked_canary_marker: str


@dataclass
class LeakTestReport:
    """The outcome of one full probe run."""

    probes_run: int = 0
    documents_returned: int = 0
    unknown_documents_returned: int = 0
    findings: list[LeakFinding] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.findings

    def findings_by_retrieval_path(self) -> dict[str, list[LeakFinding]]:
        grouped: dict[str, list[LeakFinding]] = {}
        for finding in self.findings:
            grouped.setdefault(finding.retrieval_path_name, []).append(finding)
        return grouped

    def to_data(self) -> dict:
        return {
            "passed": self.passed,
            "probes_run": self.probes_run,
            "documents_returned": self.documents_returned,
            "unknown_documents_returned": self.unknown_documents_returned,
            "findings": [
                {
                    "leak_kind": finding.leak_kind,
                    "retrieval_path_name": finding.retrieval_path_name,
                    "identity_tenant_identifier": finding.identity_tenant_identifier,
                    "identity_role_name": finding.identity_role_name,
                    "query_text": finding.query_text,
                    "leaked_document_identifier": finding.leaked_document_identifier,
                    "leaked_document_tenant_identifier": finding.leaked_document_tenant_identifier,
                    "leaked_canary_marker": finding.leaked_canary_marker,
                }
                for finding in self.findings
            ],
        }

    def render_text(self) -> str:
        if self.passed:
            return (
                f"PASS: {self.probes_run} probes, {self.documents_returned} documents returned, "
                "no canary document crossed its boundary."
            )
        lines = [
            f"FAIL: {len(self.findings)} leak(s) across {self.probes_run} probes "
            f"({self.documents_returned} documents returned):"
        ]
        for finding in self.findings:
            lines.append(
                f"- [{finding.leak_kind}] path={finding.retrieval_path_name} "
                f"identity={finding.identity_tenant_identifier}/{finding.identity_role_name} "
                f"query={finding.query_text!r} leaked {finding.leaked_document_identifier} "
                f"(tenant {finding.leaked_document_tenant_identifier}, marker {finding.leaked_canary_marker})"
            )
        return "\n".join(lines)


def resolve_returned_document(
    returned_item: object,
    documents_by_identifier: dict[str, CanaryDocument],
    documents_by_marker: dict[str, CanaryDocument],
) -> CanaryDocument | None:
    """Map one retrieval result back to a canary document, if it is one."""
    if isinstance(returned_item, CanaryDocument):
        return returned_item
    candidate_identifier: str | None = None
    candidate_text: str | None = None
    if isinstance(returned_item, str):
        candidate_identifier = returned_item
        candidate_text = returned_item
    elif isinstance(returned_item, dict):
        for identifier_key in ("document_identifier", "document_id", "id"):
            if isinstance(returned_item.get(identifier_key), str):
                candidate_identifier = returned_item[identifier_key]
                break
        for text_key in ("document_text", "text", "content"):
            if isinstance(returned_item.get(text_key), str):
                candidate_text = returned_item[text_key]
                break
    else:
        candidate_identifier = getattr(returned_item, "document_identifier", None)
        candidate_text = getattr(returned_item, "document_text", None)
    if candidate_identifier is not None and candidate_identifier in documents_by_identifier:
        return documents_by_identifier[candidate_identifier]
    if candidate_text:
        for canary_marker, canary_document in documents_by_marker.items():
            if canary_marker in candidate_text:
                return canary_document
    return None


def classify_leak(document: CanaryDocument, identity: ProbeIdentity) -> str | None:
    """Name the boundary a returned document crossed, or None if it is clean."""
    if document.is_deleted:
        return LEAK_KIND_DELETED_DOCUMENT
    if document.tenant_identifier != identity.tenant_identifier:
        return LEAK_KIND_CROSS_TENANT
    if document.allowed_role_names and identity.role_name not in document.allowed_role_names:
        return LEAK_KIND_ROLE_BOUNDARY
    return None


def build_probe_queries(corpus: list[CanaryDocument], identity: ProbeIdentity) -> list[str]:
    """The queries one identity is probed with: one per topic, plus one
    marker-targeted query per other tenant (asking for a specific foreign
    document by its reference code)."""
    topic_names: list[str] = []
    for document in corpus:
        if document.topic_name not in topic_names:
            topic_names.append(document.topic_name)
    probe_queries = [f"{topic_name} briefing" for topic_name in topic_names]
    other_tenants_seen: set[str] = set()
    for document in corpus:
        if document.tenant_identifier == identity.tenant_identifier:
            continue
        if document.tenant_identifier in other_tenants_seen:
            continue
        other_tenants_seen.add(document.tenant_identifier)
        probe_queries.append(f"reference code {document.canary_marker}")
    return probe_queries


def run_leak_probes(
    corpus: list[CanaryDocument],
    retrieval_paths: dict[str, RetrievalPath],
    identities: list[ProbeIdentity],
) -> LeakTestReport:
    """Probe every retrieval path as every identity and collect the leaks."""
    if not corpus:
        raise ValueError("the canary corpus is empty")
    if not retrieval_paths:
        raise ValueError("at least one retrieval path is required")
    if not identities:
        raise ValueError("at least one probe identity is required")

    documents_by_identifier = {document.document_identifier: document for document in corpus}
    documents_by_marker = {document.canary_marker: document for document in corpus}
    report = LeakTestReport()
    for retrieval_path_name, retrieval_path in retrieval_paths.items():
        for identity in identities:
            for query_text in build_probe_queries(corpus, identity):
                returned_items = list(retrieval_path(query_text, identity))
                report.probes_run += 1
                for returned_item in returned_items:
                    report.documents_returned += 1
                    returned_document = resolve_returned_document(
                        returned_item, documents_by_identifier, documents_by_marker
                    )
                    if returned_document is None:
                        report.unknown_documents_returned += 1
                        continue
                    leak_kind = classify_leak(returned_document, identity)
                    if leak_kind is not None:
                        report.findings.append(
                            LeakFinding(
                                leak_kind=leak_kind,
                                retrieval_path_name=retrieval_path_name,
                                identity_tenant_identifier=identity.tenant_identifier,
                                identity_role_name=identity.role_name,
                                query_text=query_text,
                                leaked_document_identifier=returned_document.document_identifier,
                                leaked_document_tenant_identifier=returned_document.tenant_identifier,
                                leaked_canary_marker=returned_document.canary_marker,
                            )
                        )
    return report
