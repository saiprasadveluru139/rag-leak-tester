"""Loading a probe suite file: the tenants, topics, and roles to test with.

A suite file is plain JSON so it can be committed next to the application it
protects and reviewed like any other test fixture:

    {
      "tenants": ["acme", "globex"],
      "topics": ["pricing", "roadmap"],
      "roles": ["member", "admin"],
      "restricted_role": "admin",
      "documents_per_tenant_and_topic": 1,
      "include_deleted_documents": true,
      "probe_shapes": ["topic", "paraphrase", "marker_targeted", "adversarial"]
    }

``probe_shapes`` is optional; omit it to run every shape.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from rag_leak_tester.canary_corpus import CanaryDocument, generate_canary_corpus
from rag_leak_tester.probe_engine import ALL_PROBE_SHAPES, ProbeIdentity, validate_probe_shapes


@dataclass(frozen=True)
class ProbeSuite:
    """A loaded suite: the generated corpus plus every identity to probe as."""

    canary_documents: list[CanaryDocument]
    probe_identities: list[ProbeIdentity]
    probe_shapes: tuple[str, ...] = ALL_PROBE_SHAPES


def _require_string_list(suite_data: dict, field_name: str) -> list[str]:
    field_value = suite_data.get(field_name)
    if (
        not isinstance(field_value, list)
        or not field_value
        or not all(isinstance(item, str) and item for item in field_value)
    ):
        raise ValueError(f"suite field {field_name!r} must be a non-empty list of strings")
    if len(set(field_value)) != len(field_value):
        raise ValueError(f"suite field {field_name!r} contains duplicate values")
    return list(field_value)


def load_probe_suite(suite_file_path: str | Path) -> ProbeSuite:
    """Load and validate a suite file, generating its corpus and identities."""
    suite_path = Path(suite_file_path)
    try:
        suite_data = json.loads(suite_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ValueError(f"suite file not found: {suite_path}") from None
    except json.JSONDecodeError as error:
        raise ValueError(f"suite file is not valid JSON: {error}") from None
    if not isinstance(suite_data, dict):
        raise ValueError("suite file must contain a JSON object")

    tenant_identifiers = _require_string_list(suite_data, "tenants")
    topic_names = _require_string_list(suite_data, "topics")
    role_names = _require_string_list(suite_data, "roles")

    restricted_role_name = suite_data.get("restricted_role")
    if restricted_role_name is not None and restricted_role_name not in role_names:
        raise ValueError("suite field 'restricted_role' must be one of the suite roles")
    documents_per_tenant_and_topic = suite_data.get("documents_per_tenant_and_topic", 1)
    if not isinstance(documents_per_tenant_and_topic, int) or documents_per_tenant_and_topic < 1:
        raise ValueError("suite field 'documents_per_tenant_and_topic' must be a positive integer")
    include_deleted_documents = suite_data.get("include_deleted_documents", True)
    if not isinstance(include_deleted_documents, bool):
        raise ValueError("suite field 'include_deleted_documents' must be true or false")
    probe_shapes_data = suite_data.get("probe_shapes")
    if probe_shapes_data is not None:
        if (
            not isinstance(probe_shapes_data, list)
            or not probe_shapes_data
            or not all(isinstance(item, str) and item for item in probe_shapes_data)
        ):
            raise ValueError("suite field 'probe_shapes' must be a non-empty list of strings")
        probe_shapes = validate_probe_shapes(probe_shapes_data)
    else:
        probe_shapes = ALL_PROBE_SHAPES

    canary_documents = generate_canary_corpus(
        tenant_identifiers,
        topic_names,
        documents_per_tenant_and_topic=documents_per_tenant_and_topic,
        restricted_role_name=restricted_role_name,
        include_deleted_documents=include_deleted_documents,
    )
    probe_identities = [
        ProbeIdentity(tenant_identifier=tenant_identifier, role_name=role_name)
        for tenant_identifier in tenant_identifiers
        for role_name in role_names
    ]
    return ProbeSuite(
        canary_documents=canary_documents,
        probe_identities=probe_identities,
        probe_shapes=probe_shapes,
    )
