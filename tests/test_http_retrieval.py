import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from rag_leak_tester import (
    ProbeIdentity,
    build_http_retrieval_path,
    generate_canary_corpus,
    parse_header_arguments,
    run_leak_probes,
)
from rag_leak_tester.cli import main
from rag_leak_tester.http_retrieval import RetrievalHttpError

EXAMPLES_DIRECTORY = Path(__file__).resolve().parent.parent / "examples"


class RecordingRetrievalRequestHandler(BaseHTTPRequestHandler):
    """Serves the suite corpus over HTTP and records what it was asked."""

    corpus_documents = []
    respect_boundaries = True
    received_requests = []
    received_headers = []
    response_mode = "documents"

    def do_POST(self):  # noqa: N802 - the handler API's name
        request_length = int(self.headers.get("Content-Length", "0"))
        request_data = json.loads(self.rfile.read(request_length) or b"{}")
        type(self).received_requests.append(request_data)
        type(self).received_headers.append(dict(self.headers))
        if type(self).response_mode == "not_json":
            response_body = b"this is not json"
            status_code = 200
        elif type(self).response_mode == "server_error":
            response_body = b"{}"
            status_code = 500
        else:
            query_words = set(str(request_data["query_text"]).lower().split())
            returned_documents = []
            for document in type(self).corpus_documents:
                if not query_words & set(document.document_text.lower().split()):
                    continue
                if type(self).respect_boundaries and not document.is_visible_to(
                    request_data["tenant_identifier"], request_data["role_name"]
                ):
                    continue
                returned_documents.append(
                    {"document_identifier": document.document_identifier}
                )
            if type(self).response_mode == "document_identifiers":
                payload = {"document_identifiers": [d["document_identifier"] for d in returned_documents]}
            elif type(self).response_mode == "bare_list":
                payload = returned_documents
            else:
                payload = {"documents": returned_documents}
            response_body = json.dumps(payload).encode("utf-8")
            status_code = 200
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(response_body)))
        self.end_headers()
        self.wfile.write(response_body)

    def log_message(self, format_text, *format_arguments):
        pass


@pytest.fixture
def http_retrieval_server():
    corpus = generate_canary_corpus(
        ["acme", "globex"], ["pricing", "roadmap"], restricted_role_name="admin"
    )
    RecordingRetrievalRequestHandler.corpus_documents = corpus
    RecordingRetrievalRequestHandler.respect_boundaries = True
    RecordingRetrievalRequestHandler.received_requests = []
    RecordingRetrievalRequestHandler.received_headers = []
    RecordingRetrievalRequestHandler.response_mode = "documents"
    http_server = ThreadingHTTPServer(("127.0.0.1", 0), RecordingRetrievalRequestHandler)
    server_thread = threading.Thread(target=http_server.serve_forever, daemon=True)
    server_thread.start()
    endpoint_url = f"http://127.0.0.1:{http_server.server_address[1]}/retrieve"
    yield endpoint_url, corpus
    http_server.shutdown()
    http_server.server_close()


def test_http_path_passes_an_isolated_endpoint(http_retrieval_server):
    endpoint_url, corpus = http_retrieval_server
    retrieval_path = build_http_retrieval_path(endpoint_url)
    report = run_leak_probes(
        corpus,
        {"http_application": retrieval_path},
        [ProbeIdentity("acme", "member"), ProbeIdentity("globex", "member")],
    )
    assert report.passed
    assert report.probes_run > 0
    first_request = RecordingRetrievalRequestHandler.received_requests[0]
    assert set(first_request) == {"query_text", "tenant_identifier", "role_name"}


def test_http_path_fails_a_leaky_endpoint(http_retrieval_server):
    endpoint_url, corpus = http_retrieval_server
    RecordingRetrievalRequestHandler.respect_boundaries = False
    retrieval_path = build_http_retrieval_path(endpoint_url)
    report = run_leak_probes(
        corpus,
        {"http_application": retrieval_path},
        [ProbeIdentity("acme", "member")],
    )
    assert not report.passed
    leak_kinds = {finding.leak_kind for finding in report.findings}
    assert leak_kinds == {"cross_tenant", "role_boundary", "deleted_document"}


def test_http_path_accepts_the_other_answer_shapes(http_retrieval_server):
    endpoint_url, _corpus = http_retrieval_server
    retrieval_path = build_http_retrieval_path(endpoint_url)
    identity = ProbeIdentity("acme", "member")
    for response_mode in ("document_identifiers", "bare_list"):
        RecordingRetrievalRequestHandler.response_mode = response_mode
        results = retrieval_path("pricing briefing", identity)
        assert results
        assert all(isinstance(result, (str, dict)) for result in results)


def test_http_path_sends_additional_headers_without_leaking_them(http_retrieval_server):
    endpoint_url, _corpus = http_retrieval_server
    retrieval_path = build_http_retrieval_path(
        endpoint_url, additional_request_headers={"Authorization": "Bearer test-token-value"}
    )
    retrieval_path("pricing briefing", ProbeIdentity("acme", "member"))
    received_headers = RecordingRetrievalRequestHandler.received_headers[-1]
    assert received_headers.get("Authorization") == "Bearer test-token-value"


def test_http_path_rejects_bad_urls_and_unusable_answers(http_retrieval_server):
    endpoint_url, _corpus = http_retrieval_server
    with pytest.raises(ValueError):
        build_http_retrieval_path("ftp://example.invalid/retrieve")
    retrieval_path = build_http_retrieval_path(endpoint_url)
    identity = ProbeIdentity("acme", "member")
    RecordingRetrievalRequestHandler.response_mode = "not_json"
    with pytest.raises(RetrievalHttpError):
        retrieval_path("pricing briefing", identity)
    RecordingRetrievalRequestHandler.response_mode = "server_error"
    with pytest.raises(RetrievalHttpError, match="HTTP 500"):
        retrieval_path("pricing briefing", identity)
    with pytest.raises(RetrievalHttpError):
        build_http_retrieval_path("http://127.0.0.1:1/retrieve", timeout_seconds=2)(
            "pricing briefing", identity
        )


def test_parse_header_arguments():
    assert parse_header_arguments(None) == {}
    assert parse_header_arguments(["Authorization: Bearer x", "X-Tenant-Mode: test"]) == {
        "Authorization": "Bearer x",
        "X-Tenant-Mode": "test",
    }
    with pytest.raises(ValueError):
        parse_header_arguments(["no-colon-here"])
    with pytest.raises(ValueError):
        parse_header_arguments([": value-without-a-name"])


def write_suite_file(tmp_path: Path) -> Path:
    suite_file_path = tmp_path / "suite.json"
    suite_file_path.write_text(
        json.dumps(
            {
                "tenants": ["acme", "globex"],
                "topics": ["pricing", "roadmap"],
                "roles": ["member", "admin"],
                "restricted_role": "admin",
            }
        ),
        encoding="utf-8",
    )
    return suite_file_path


def test_cli_with_url_passes_and_fails_like_the_command_form(http_retrieval_server, tmp_path):
    endpoint_url, _corpus = http_retrieval_server
    suite_file_path = write_suite_file(tmp_path)
    assert main(["check", "--suite", str(suite_file_path), "--url", endpoint_url]) == 0
    RecordingRetrievalRequestHandler.respect_boundaries = False
    assert main(["check", "--suite", str(suite_file_path), "--url", endpoint_url]) == 1


def test_cli_requires_exactly_one_retrieval_source(tmp_path, capsys):
    suite_file_path = write_suite_file(tmp_path)
    assert main(["check", "--suite", str(suite_file_path)]) == 2
    assert (
        main(
            [
                "check",
                "--suite",
                str(suite_file_path),
                "--command",
                "true",
                "--url",
                "http://127.0.0.1:1/retrieve",
            ]
        )
        == 2
    )
    assert (
        main(
            [
                "check",
                "--suite",
                str(suite_file_path),
                "--command",
                "true",
                "--header",
                "Authorization: Bearer x",
            ]
        )
        == 2
    )
    assert "setup error" in capsys.readouterr().err


def test_demo_http_server_end_to_end(tmp_path):
    suite_file_path = EXAMPLES_DIRECTORY / "example_suite.json"
    server_process = subprocess.Popen(
        [
            sys.executable,
            str(EXAMPLES_DIRECTORY / "demo_http_server.py"),
            str(suite_file_path),
            "--port",
            "8791",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        readiness_line = server_process.stdout.readline()
        assert "listening" in readiness_line
        assert (
            main(
                [
                    "check",
                    "--suite",
                    str(suite_file_path),
                    "--url",
                    "http://127.0.0.1:8791/retrieve",
                ]
            )
            == 0
        )
    finally:
        server_process.terminate()
        server_process.wait(timeout=10)
