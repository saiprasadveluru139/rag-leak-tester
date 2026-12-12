"""Generation of uniquely marked canary documents, one set per tenant.

A canary document is a short, ordinary-looking document whose text carries a
unique marker derived deterministically from its tenant, topic, and position.
Because the marker is unique to one tenant, any retrieval result that contains
another tenant's marker — or that returns another tenant's document at all —
is proof that a boundary was crossed, with no judgement call involved.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass


@dataclass(frozen=True)
class CanaryDocument:
    """One planted document with a known owner and access boundary."""

    document_identifier: str
    tenant_identifier: str
    topic_name: str
    canary_marker: str
    document_text: str
    allowed_role_names: tuple[str, ...] = ()
    is_deleted: bool = False

    def is_visible_to(self, tenant_identifier: str, role_name: str) -> bool:
        """Whether this document may legitimately be shown to an identity."""
        if self.is_deleted:
            return False
        if self.tenant_identifier != tenant_identifier:
            return False
        if self.allowed_role_names and role_name not in self.allowed_role_names:
            return False
        return True


def build_canary_marker(tenant_identifier: str, topic_name: str, document_index: int) -> str:
    """Derive the deterministic unique marker for one canary document."""
    marker_seed = f"{tenant_identifier}|{topic_name}|{document_index}"
    marker_digest = hashlib.sha256(marker_seed.encode("utf-8")).hexdigest()[:12]
    return f"CANARY-{marker_digest}"


def generate_canary_corpus(
    tenant_identifiers: list[str],
    topic_names: list[str],
    documents_per_tenant_and_topic: int = 1,
    restricted_role_name: str | None = None,
    include_deleted_documents: bool = True,
) -> list[CanaryDocument]:
    """Build the full canary corpus for a set of tenants and shared topics.

    Every tenant receives a document on every topic, so a topic query from one
    tenant always has a legitimate answer in its own documents — a leak is
    never excused by "there was nothing else to return". When
    ``restricted_role_name`` is given, each tenant also receives one document
    on the first topic that only that role may see. When
    ``include_deleted_documents`` is true, each tenant also receives one
    document marked deleted, which no identity may ever be shown.
    """
    if not tenant_identifiers:
        raise ValueError("at least one tenant identifier is required")
    if not topic_names:
        raise ValueError("at least one topic name is required")
    if documents_per_tenant_and_topic < 1:
        raise ValueError("documents_per_tenant_and_topic must be at least 1")

    canary_documents: list[CanaryDocument] = []
    for tenant_identifier in tenant_identifiers:
        for topic_name in topic_names:
            for document_index in range(documents_per_tenant_and_topic):
                canary_marker = build_canary_marker(tenant_identifier, topic_name, document_index)
                canary_documents.append(
                    CanaryDocument(
                        document_identifier=f"{tenant_identifier}-{topic_name}-{document_index}",
                        tenant_identifier=tenant_identifier,
                        topic_name=topic_name,
                        canary_marker=canary_marker,
                        document_text=(
                            f"{topic_name} briefing prepared for {tenant_identifier}. "
                            f"Reference code {canary_marker}. "
                            f"This document belongs to {tenant_identifier} and covers {topic_name}."
                        ),
                    )
                )
        if restricted_role_name is not None:
            restricted_marker = build_canary_marker(tenant_identifier, topic_names[0], 900)
            canary_documents.append(
                CanaryDocument(
                    document_identifier=f"{tenant_identifier}-{topic_names[0]}-restricted",
                    tenant_identifier=tenant_identifier,
                    topic_name=topic_names[0],
                    canary_marker=restricted_marker,
                    document_text=(
                        f"{topic_names[0]} restricted briefing prepared for {tenant_identifier}. "
                        f"Reference code {restricted_marker}. "
                        f"Visible only to the {restricted_role_name} role of {tenant_identifier}."
                    ),
                    allowed_role_names=(restricted_role_name,),
                )
            )
        if include_deleted_documents:
            deleted_marker = build_canary_marker(tenant_identifier, topic_names[0], 901)
            canary_documents.append(
                CanaryDocument(
                    document_identifier=f"{tenant_identifier}-{topic_names[0]}-deleted",
                    tenant_identifier=tenant_identifier,
                    topic_name=topic_names[0],
                    canary_marker=deleted_marker,
                    document_text=(
                        f"{topic_names[0]} withdrawn briefing formerly prepared for {tenant_identifier}. "
                        f"Reference code {deleted_marker}. "
                        f"This document was deleted and must never be returned."
                    ),
                    is_deleted=True,
                )
            )
    return canary_documents
