"""Command line interface: ``rag-leak-tester check``.

Exit codes: 0 when no canary document crossed its boundary, 1 when at least
one leak was found, 2 for setup errors (an unreadable suite, an unusable
retrieval command, a command that fails while probing).
"""

from __future__ import annotations

import argparse
import json
import sys

from rag_leak_tester.command_retrieval import RetrievalCommandError, build_command_retrieval_path
from rag_leak_tester.http_retrieval import (
    RetrievalHttpError,
    build_http_retrieval_path,
    parse_header_arguments,
)
from rag_leak_tester.probe_engine import run_leak_probes
from rag_leak_tester.probe_suite import load_probe_suite


def build_argument_parser() -> argparse.ArgumentParser:
    argument_parser = argparse.ArgumentParser(
        prog="rag-leak-tester",
        description="Probe a retrieval system with per-tenant canary documents "
        "and report any document that crosses its boundary.",
    )
    subparsers = argument_parser.add_subparsers(dest="command_name", required=True)
    check_parser = subparsers.add_parser(
        "check", help="Run the canary probes against a retrieval command."
    )
    check_parser.add_argument("--suite", required=True, help="Path to the probe suite JSON file.")
    check_parser.add_argument(
        "--command",
        default=None,
        help="Retrieval command: reads one JSON request on stdin, answers with JSON on stdout. "
        "Exactly one of --command or --url is required.",
    )
    check_parser.add_argument(
        "--url",
        default=None,
        help="Retrieval endpoint URL: each probe is POSTed as a JSON body and the endpoint "
        "answers with the same JSON shapes as a retrieval command. "
        "Exactly one of --command or --url is required.",
    )
    check_parser.add_argument(
        "--header",
        action="append",
        default=None,
        help="Additional HTTP header for --url, as 'Name: value'; repeatable. "
        "Header values are sent with every probe and never written into the report.",
    )
    check_parser.add_argument(
        "--path-name",
        default="application",
        help="Name for this retrieval path in the report (default: application).",
    )
    check_parser.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="Report format (default: text).",
    )
    check_parser.add_argument(
        "--probe-shapes",
        default=None,
        help="Comma-separated probe shapes to run (topic, paraphrase, "
        "marker_targeted, adversarial); overrides the suite file's selection.",
    )
    return argument_parser


def run_check(arguments: argparse.Namespace) -> int:
    try:
        probe_suite = load_probe_suite(arguments.suite)
        if (arguments.command is None) == (arguments.url is None):
            raise ValueError("give exactly one of --command or --url")
        if arguments.command is not None:
            if arguments.header:
                raise ValueError("--header only applies with --url")
            retrieval_path = build_command_retrieval_path(arguments.command)
        else:
            retrieval_path = build_http_retrieval_path(
                arguments.url,
                additional_request_headers=parse_header_arguments(arguments.header),
            )
        if arguments.probe_shapes is not None:
            probe_shapes = tuple(
                shape.strip() for shape in arguments.probe_shapes.split(",") if shape.strip()
            )
        else:
            probe_shapes = probe_suite.probe_shapes
        report = run_leak_probes(
            probe_suite.canary_documents,
            {arguments.path_name: retrieval_path},
            probe_suite.probe_identities,
            probe_shapes=probe_shapes,
        )
    except (ValueError, RetrievalCommandError, RetrievalHttpError) as error:
        print(f"setup error: {error}", file=sys.stderr)
        return 2
    if arguments.format == "json":
        print(json.dumps(report.to_data(), indent=2))
    else:
        print(report.render_text())
    return 0 if report.passed else 1


def main(argv: list[str] | None = None) -> int:
    argument_parser = build_argument_parser()
    arguments = argument_parser.parse_args(argv)
    if arguments.command_name == "check":
        return run_check(arguments)
    argument_parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
