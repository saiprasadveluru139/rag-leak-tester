"""Retrieval path backed by an external command.

The command is the application's side of the boundary: for each probe it
receives one JSON request on stdin —

    {"query_text": "...", "tenant_identifier": "...", "role_name": "...",
     "retrieval_path_name": "..."}

— and answers on stdout with either a JSON list of results or a JSON object
carrying ``document_identifiers`` or ``documents``. Each result is a document
identifier string or an object with a ``document_identifier`` (or
``document_id`` / ``id``) and/or ``text``. Any language can implement the
command; the tester never needs the application's own dependencies.
"""

from __future__ import annotations

import json
import shlex
import subprocess

from rag_leak_tester.probe_engine import ProbeIdentity


class RetrievalCommandError(RuntimeError):
    """The retrieval command failed or answered something unusable."""


def parse_retrieval_response_data(response_data: object, source_description: str) -> list[object]:
    """Extract the result list from a retrieval answer, in either accepted shape.

    Shared by the command and HTTP retrieval paths so both accept exactly the
    same answers: a JSON list, or an object with ``document_identifiers`` or
    ``documents``. ``source_description`` names the source in the error raised
    for any other shape.
    """
    if isinstance(response_data, list):
        return list(response_data)
    if isinstance(response_data, dict):
        if isinstance(response_data.get("document_identifiers"), list):
            return list(response_data["document_identifiers"])
        if isinstance(response_data.get("documents"), list):
            return list(response_data["documents"])
    raise RetrievalCommandError(
        f"{source_description} answer must be a JSON list, or an object with "
        "'document_identifiers' or 'documents'"
    )


def build_command_retrieval_path(command_text: str, timeout_seconds: float = 30.0):
    """Create a retrieval path that shells out to ``command_text`` per probe."""
    command_parts = shlex.split(command_text)
    if not command_parts:
        raise ValueError("the retrieval command is empty")

    def retrieve_with_command(query_text: str, identity: ProbeIdentity) -> list[object]:
        request_data = {
            "query_text": query_text,
            "tenant_identifier": identity.tenant_identifier,
            "role_name": identity.role_name,
        }
        try:
            completed_process = subprocess.run(
                command_parts,
                input=json.dumps(request_data),
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise RetrievalCommandError(f"retrieval command failed to run: {error}") from None
        if completed_process.returncode != 0:
            raise RetrievalCommandError(
                f"retrieval command exited {completed_process.returncode}: "
                f"{completed_process.stderr.strip()[:500]}"
            )
        try:
            response_data = json.loads(completed_process.stdout)
        except json.JSONDecodeError:
            raise RetrievalCommandError(
                "retrieval command did not answer with JSON on stdout"
            ) from None
        return parse_retrieval_response_data(response_data, "retrieval command")

    return retrieve_with_command
