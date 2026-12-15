import io
import json

import pytest

from qatlas_discovery import RequestError, match, search

ID = "qa_01m0qv61dvf30tkzhzdr7sfrr9"


class Server:
    base_url = "https://atlas.test"

    def __init__(self, *, error=None):
        self.calls = []
        self.error = error

    def request(self, method, path, *, json, timeout):
        self.calls.append((method, path, json))
        if path != "/api/papers/match":
            return {"results": []}
        if self.error:
            raise self.error
        values = json.get("inputs") or [v for k, v in json.items() if k not in {"author", "year"}]

        def row(value):
            case = {
                "input": value,
                "matched": True,
                "qatlas_id": ID,
                "paper": {
                    "paper_id": ID,
                    "title": "Attention Is All You Need",
                    "has_md": True,
                    "year": 2017,
                },
            }
            if value == "missing":
                return {"input": value, "matched": False, "reason": "missing"}
            if value == "ambiguous":
                return {
                    "input": value,
                    "matched": True,
                    "ambiguous": True,
                    "candidates": [case["paper"]],
                }
            if value == "truncated":
                case["truncated"] = True
            return case

        return {"results": [row(x) for x in values]}

    def run(self, command, *args):
        return command.main(list(args), connect=lambda a, p: self, version="test")


def test_batches_preserve_input_order_and_duplicate_lines(tmp_path, capsys):
    path = tmp_path / "ids.txt"
    refs = ["1706.03762", "1706.03762", *[f"10.1234/{i}" for i in range(99)], "missing"]
    path.write_text("\n\n".join(refs))
    server = Server()
    assert server.run(match, "--file", str(path), "--strict", "--jsonl") == 1
    rows = [json.loads(x) for x in capsys.readouterr().out.splitlines()]
    assert [r["input"] for r in rows] == refs
    assert all(r["qatlas_id"] == ID for r in rows[:-1])
    assert [len(call[2]["inputs"]) for call in server.calls] == [49, 50, 2]
    assert all(call[1] == "/api/papers/match" for call in server.calls)


def test_stdin_bytes_bound_and_blank_lines(monkeypatch, capsys):
    items = ["量子" * 3200, "估计" * 3200]
    server = Server()
    monkeypatch.setattr("sys.stdin", io.StringIO("\n".join(items) + "\n\n"))
    assert server.run(match, "--file", "-", "--ids", "--strict") == 0
    assert len(server.calls) == 2
    assert capsys.readouterr().out.splitlines() == [ID, ID]


@pytest.mark.parametrize("value", ["ambiguous", "truncated", "missing"])
def test_strict_checks_every_row(value, capsys):
    server = Server()
    assert server.run(match, "1706.03762", value, "--strict", "--ids") == 1
    assert capsys.readouterr().out.splitlines() == [ID]
    assert server.run(match, "1706.03762", value) == 0
    assert value in capsys.readouterr().out


def test_forced_fields_and_typed_disambiguation(capsys):
    server = Server()
    assert (
        server.run(
            match,
            "--title",
            "Attention Is All You Need",
            "--author",
            "Vaswani",
            "--year",
            "2017",
            "--strict",
            "--json",
        )
        == 0
    )
    assert server.calls[0][2] == {
        "title": "Attention Is All You Need",
        "author": "Vaswani",
        "year": 2017,
    }
    assert json.loads(capsys.readouterr().out)["results"][0]["qatlas_id"] == ID


@pytest.mark.parametrize(
    "query,expected",
    [
        ("arXiv:1706.03762v7", {"arxiv_id": "1706.03762"}),
        ("https://doi.org/10.1234/test", {"doi": "10.1234/test"}),
        ("https://openalex.org/W1234", {"openalex_id": "W1234"}),
    ],
)
def test_search_uses_exact_registry_result_only(query, expected, capsys):
    server = Server()
    assert server.run(search, query, "--json") == 0
    assert server.calls == [("POST", "/api/papers/match", expected)]
    row = json.loads(capsys.readouterr().out)["results"][0]
    assert row["paper_id"] == ID and row["hit"]["source"] == "catalog"
    assert row["created"] is False and row["has_md"] is True


def test_explicit_options_do_not_short_circuit():
    server = Server()
    assert server.run(search, "1706.03762", "--no-match") == 0
    assert server.run(search, "1706.03762", "--sources", "arxiv") == 0
    assert server.run(search, "1706.03762", "--agent") == 0
    assert [r[1] for r in server.calls] == [
        "/api/search",
        "/api/search/agentic",
        "/api/search/agentic",
    ]


def test_server_errors_do_not_make_match_write_or_misreport_misses(capsys):
    server = Server(error=RequestError("offline", 503))
    assert server.run(match, "1706.03762", "--jsonl") == 3
    assert capsys.readouterr().out == ""
    assert len(server.calls) == 1
    assert server.run(search, "1706.03762") == 0
    assert server.calls[-1][1] == "/api/search"
    denied = Server(error=RequestError("denied", 403))
    assert denied.run(search, "1706.03762") == 1
    assert len(denied.calls) == 1


def test_partial_and_malformed_batches_are_not_accepted(capsys):
    server = Server()
    server.request = lambda *a, **kw: {"results": []}
    assert server.run(match, "1706.03762", "--strict", "--json") == 3
    assert not capsys.readouterr().out
    server.request = lambda *a, **kw: {
        "results": [{"input": "different", "matched": True, "qatlas_id": ID}]
    }
    assert server.run(match, "1706.03762", "--strict") == 3
