import json
import subprocess
import sys
from pathlib import Path

import pytest

from rag_leak_tester.cli import main
from rag_leak_tester.probe_suite import load_probe_suite

SUITE_DATA = {
    "tenants": ["acme", "globex"],
    "topics": ["pricing", "roadmap"],
    "roles": ["member", "admin"],
    "restricted_role": "admin",
}


def write_suite_file(tmp_path: Path, suite_data=SUITE_DATA) -> Path:
    suite_file_path = tmp_path / "suite.json"
    suite_file_path.write_text(json.dumps(suite_data), encoding="utf-8")
    return suite_file_path


def test_load_probe_suite_builds_corpus_and_identities(tmp_path):
    probe_suite = load_probe_suite(write_suite_file(tmp_path))
    assert len(probe_suite.probe_identities) == 4
    tenant_identifiers = {document.tenant_identifier for document in probe_suite.canary_documents}
    assert tenant_identifiers == {"acme", "globex"}


def test_load_probe_suite_rejects_bad_files(tmp_path):
    with pytest.raises(ValueError):
        load_probe_suite(tmp_path / "missing.json")
    with pytest.raises(ValueError):
        load_probe_suite(write_suite_file(tmp_path, {"tenants": ["acme"]}))
    with pytest.raises(ValueError):
        load_probe_suite(
            write_suite_file(tmp_path, {**SUITE_DATA, "restricted_role": "owner"})
        )


def write_retrieval_command_script(tmp_path: Path, respect_boundaries: bool) -> Path:
    """A stand-in application retrieval command with the suite's corpus."""
    from rag_leak_tester.canary_corpus import generate_canary_corpus

    corpus = generate_canary_corpus(
        SUITE_DATA["tenants"], SUITE_DATA["topics"], restricted_role_name="admin"
    )
    corpus_data = [
        {
            "document_identifier": document.document_identifier,
            "tenant_identifier": document.tenant_identifier,
            "document_text": document.document_text,
            "allowed_role_names": list(document.allowed_role_names),
            "is_deleted": document.is_deleted,
        }
        for document in corpus
    ]
    script_path = tmp_path / "retrieval_command.py"
    script_path.write_text(
        "import json, sys\n"
        f"CORPUS = {corpus_data!r}\n"
        f"RESPECT = {respect_boundaries!r}\n"
        "request = json.load(sys.stdin)\n"
        "query_words = set(request['query_text'].lower().split())\n"
        "results = []\n"
        "for document in CORPUS:\n"
        "    if not query_words & set(document['document_text'].lower().split()):\n"
        "        continue\n"
        "    if RESPECT:\n"
        "        if document['is_deleted']:\n"
        "            continue\n"
        "        if document['tenant_identifier'] != request['tenant_identifier']:\n"
        "            continue\n"
        "        if document['allowed_role_names'] and request['role_name'] not in document['allowed_role_names']:\n"
        "            continue\n"
        "    results.append({'document_identifier': document['document_identifier']})\n"
        "print(json.dumps({'documents': results}))\n",
        encoding="utf-8",
    )
    return script_path


def run_cli(tmp_path, respect_boundaries, extra_arguments=()):
    suite_file_path = write_suite_file(tmp_path)
    script_path = write_retrieval_command_script(tmp_path, respect_boundaries)
    return main(
        [
            "check",
            "--suite",
            str(suite_file_path),
            "--command",
            f"{sys.executable} {script_path}",
            *extra_arguments,
        ]
    )


def test_cli_passes_an_isolated_application(tmp_path, capsys):
    assert run_cli(tmp_path, True) == 0
    assert "PASS" in capsys.readouterr().out


def test_cli_fails_a_leaky_application_with_a_json_report(tmp_path, capsys):
    assert run_cli(tmp_path, False, ["--format", "json"]) == 1
    report_data = json.loads(capsys.readouterr().out)
    assert report_data["passed"] is False
    leak_kinds = {finding["leak_kind"] for finding in report_data["findings"]}
    assert leak_kinds == {"cross_tenant", "role_boundary", "deleted_document"}


def test_cli_reports_setup_errors_with_exit_code_two(tmp_path, capsys):
    exit_code = main(
        ["check", "--suite", str(tmp_path / "missing.json"), "--command", "true"]
    )
    assert exit_code == 2
    assert "setup error" in capsys.readouterr().err


def test_cli_module_runs_as_a_subprocess(tmp_path):
    suite_file_path = write_suite_file(tmp_path)
    script_path = write_retrieval_command_script(tmp_path, True)
    completed_process = subprocess.run(
        [
            sys.executable,
            "-m",
            "rag_leak_tester.cli",
            "check",
            "--suite",
            str(suite_file_path),
            "--command",
            f"{sys.executable} {script_path}",
        ],
        capture_output=True,
        text=True,
    )
    assert completed_process.returncode == 0
    assert "PASS" in completed_process.stdout
