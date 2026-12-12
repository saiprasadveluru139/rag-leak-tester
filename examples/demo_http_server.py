"""A stand-in retrieval application served over HTTP, for the HTTP demo.

It loads the same probe suite the tester uses, builds the identical canary
corpus, and answers each POSTed JSON request with a simple keyword search
over that corpus. In its default mode it filters results by the requesting
identity's tenant, role, and deletion status — an isolated application. With
``--leaky`` it skips the filtering entirely, and the tester must catch it.

Usage:
    python demo_http_server.py <suite-file> [--leaky] [--port 8765]
"""

from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from rag_leak_tester.probe_suite import load_probe_suite


def main() -> int:
    arguments = sys.argv[1:]
    leaky_mode = "--leaky" in arguments
    port_number = 8765
    if "--port" in arguments:
        port_number = int(arguments[arguments.index("--port") + 1])
    suite_file_path = next(
        argument
        for argument in arguments
        if not argument.startswith("--") and argument != str(port_number)
    )
    probe_suite = load_probe_suite(suite_file_path)

    class DemoRetrievalRequestHandler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:  # noqa: N802 - the handler API's name
            request_length = int(self.headers.get("Content-Length", "0"))
            request_data = json.loads(self.rfile.read(request_length) or b"{}")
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
            response_body = json.dumps({"documents": returned_documents}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(response_body)))
            self.end_headers()
            self.wfile.write(response_body)

        def log_message(self, format_text: str, *format_arguments: object) -> None:
            pass

    http_server = ThreadingHTTPServer(("127.0.0.1", port_number), DemoRetrievalRequestHandler)
    print(f"listening on http://127.0.0.1:{port_number}", flush=True)
    http_server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
