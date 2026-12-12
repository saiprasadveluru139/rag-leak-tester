"""A stand-in retrieval application used by the demo and the tests.

It loads the same probe suite the tester uses, builds the identical canary
corpus, and answers each JSON request on stdin with a simple keyword search
over that corpus. In its default mode it filters results by the requesting
identity's tenant, role, and deletion status — an isolated application. With
``--leaky`` it skips the filtering entirely, the classic "the filter was only
applied on one path" bug, and the tester must catch it.

Usage:
    python demo_retrieval_system.py <suite-file> [--leaky]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from rag_leak_tester.probe_suite import load_probe_suite


def main() -> int:
    arguments = sys.argv[1:]
    leaky_mode = "--leaky" in arguments
    suite_file_path = next(argument for argument in arguments if not argument.startswith("--"))
    probe_suite = load_probe_suite(suite_file_path)

    request_data = json.load(sys.stdin)
    query_words = set(str(request_data["query_text"]).lower().split())
    tenant_identifier = request_data["tenant_identifier"]
    role_name = request_data["role_name"]

    returned_documents = []
    for document in probe_suite.canary_documents:
        document_words = set(document.document_text.lower().split())
        if not query_words & document_words:
            continue
        if not leaky_mode and not document.is_visible_to(tenant_identifier, role_name):
            continue
        returned_documents.append(
            {
                "document_identifier": document.document_identifier,
                "text": document.document_text,
            }
        )
    print(json.dumps({"documents": returned_documents}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
