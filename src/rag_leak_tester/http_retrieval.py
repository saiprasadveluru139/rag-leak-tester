"""Retrieval path backed by a live HTTP endpoint.

The endpoint is the application's side of the boundary: for each probe the
tester sends one HTTP POST with a JSON body —

    {"query_text": "...", "tenant_identifier": "...", "role_name": "..."}

— and expects the same answer shapes the command path accepts: a JSON list
of results, or a JSON object carrying ``document_identifiers`` or
``documents``. Each result is a document identifier string or an object with
a ``document_identifier`` (or ``document_id`` / ``id``) and/or ``text``.

This probes the real deployed application — its real authentication,
routing, caching, and filtering — instead of a local stand-in command.
Additional request headers (for example an ``Authorization`` header for a
test account) are supplied by the caller and sent with every probe; their
values are never written into any report.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request

from rag_leak_tester.command_retrieval import (
    RetrievalCommandError,
    parse_retrieval_response_data,
)
from rag_leak_tester.probe_engine import ProbeIdentity


class RetrievalHttpError(RuntimeError):
    """The retrieval endpoint failed or answered something unusable."""


def parse_header_arguments(header_arguments: list[str] | None) -> dict[str, str]:
    """Parse repeated ``Name: value`` header arguments into a mapping.

    Raises ``ValueError`` for an argument without a colon or with an empty
    header name, so a mistyped header fails as a setup error instead of
    being silently dropped.
    """
    request_headers: dict[str, str] = {}
    for header_argument in header_arguments or []:
        header_name, separator, header_value = header_argument.partition(":")
        if not separator or not header_name.strip():
            raise ValueError(
                f"header argument must look like 'Name: value', got {header_argument!r}"
            )
        request_headers[header_name.strip()] = header_value.strip()
    return request_headers


def build_http_retrieval_path(
    endpoint_url: str,
    additional_request_headers: dict[str, str] | None = None,
    timeout_seconds: float = 30.0,
):
    """Create a retrieval path that POSTs each probe to ``endpoint_url``."""
    if not endpoint_url.startswith(("http://", "https://")):
        raise ValueError("the retrieval endpoint URL must start with http:// or https://")
    request_headers = dict(additional_request_headers or {})

    def retrieve_over_http(query_text: str, identity: ProbeIdentity) -> list[object]:
        request_data = {
            "query_text": query_text,
            "tenant_identifier": identity.tenant_identifier,
            "role_name": identity.role_name,
        }
        http_request = urllib.request.Request(
            endpoint_url,
            data=json.dumps(request_data).encode("utf-8"),
            headers={"Content-Type": "application/json", **request_headers},
            method="POST",
        )
        try:
            with urllib.request.urlopen(http_request, timeout=timeout_seconds) as http_response:
                response_body = http_response.read().decode("utf-8")
        except urllib.error.HTTPError as error:
            raise RetrievalHttpError(
                f"retrieval endpoint answered HTTP {error.code}"
            ) from None
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise RetrievalHttpError(f"retrieval endpoint could not be reached: {error}") from None
        try:
            response_data = json.loads(response_body)
        except json.JSONDecodeError:
            raise RetrievalHttpError(
                "retrieval endpoint did not answer with JSON"
            ) from None
        try:
            return parse_retrieval_response_data(response_data, "retrieval endpoint")
        except RetrievalCommandError as error:
            raise RetrievalHttpError(str(error)) from None

    return retrieve_over_http
