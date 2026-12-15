"""Server-mode behavior without any CLI installation."""

import json

import pytest

from qatlas_discovery import search

ID = "qa_01m0qvdxaf5jbmsjs9rpbn6wjg"


class Stub:
    base_url = "https://atlas.test"

    def __init__(self):
        self.calls = []

    def __call__(self, body):
        self.body = body
        return self.calls

    def request(self, method, path, *, json, timeout):
        self.calls.append((self, method, path, json))
        if path == "/api/papers/match":
            return {"results": [{"input": next(iter(json.values())), "matched": False}]}
        return self.body

    def run(self, args):
        return search.main(args, connect=lambda a, p: self, version="test")


@pytest.fixture
def api():
    return Stub()


@pytest.mark.parametrize(
    "query, expected",
    [
        ("https://doi.org/10.1234%2FABC?x=y#fig", {"doi": "10.1234/abc"}),
        ("doi:10.1234/abc.a(1)", {"doi": "10.1234/abc.a(1)"}),
        ("arXiv:2302.02454v2", {"arxiv_id": "2302.02454"}),
        ("quant-ph/9508027", {"arxiv_id": "quant-ph/9508027"}),
        ("https://arxiv.org/pdf/2302.02454v3.pdf", {"arxiv_id": "2302.02454"}),
        ("https://arxiv.org/abs/quant-ph/9508027v1", {"arxiv_id": "quant-ph/9508027"}),
        ("cites 10.1234/abc", {"text": "cites 10.1234/abc"}),
        ("https://fake.test/10.1234/a", {"text": "https://fake.test/10.1234/a"}),
    ],
)
def test_identifiers_are_whole_queries(api, query, expected):
    calls = api({"results": []})
    assert api.run([query]) == 0
    assert calls[-1][1:] == ("POST", "/api/search", {**expected, "max_results": 10})
    if "text" not in expected:
        assert calls[0][2:] == ("/api/papers/match", expected)
    else:
        assert len(calls) == 1


def test_qa_identifier_lookup(api, capsys):
    calls = api({"paper_id": ID, "title": "Quantum", "publication_date": "2020-01-05"})
    assert api.run([ID, "--json"]) == 0
    assert calls[0][1:] == ("GET", "/api/papers/" + ID, None)
    assert json.loads(capsys.readouterr().out)["results"][0]["hit"]["year"] == "2020"


def test_search_prioritises_exact_titles_and_collapses_duplicates(api, capsys):
    calls = api(
        {
            "results": [
                {"hit": {"title": "Extending quantum search"}, "paper_id": "other"},
                {"hit": {"title": "Quantum Search!"}, "paper_id": ID},
                {"hit": {"title": "Quantum search"}, "paper_id": ID},
            ]
        }
    )
    assert api.run(["quantum", "search", "--limit", "1", "--json"]) == 0
    assert len(calls) == 1 and calls[0][3]["text"] == "quantum search"
    assert [r["paper_id"] for r in json.loads(capsys.readouterr().out)["results"]] == [ID]


def test_chinese_topics_are_transparent_and_opt_out(api, capsys):
    calls = api({"results": []})
    assert api.run(["量子纠错", "--json"]) == 0
    result = capsys.readouterr()
    assert "quantum error correction" in result.err
    assert json.loads(result.out)["results"] == []
    assert api.run(["量子纠错", "--literal"]) == 0
    assert api.run(["量子纠错 综述"]) == 0
    assert [call[3]["text"] for call in calls] == [
        "quantum error correction",
        "量子纠错",
        "量子纠错 综述",
    ]


def test_sources_preserved_and_agent_is_opt_in(api, capsys):
    calls = api(
        {
            "results": [],
            "candidates": [{"title": "Unregistered", "url": "https://example.test/paper"}],
            "errors": {"arxiv": "timeout"},
        }
    )
    assert api.run(["topic", "--tools", "arxiv, OpenAlex", "--sources", "arxiv", "-n", "4"]) == 0
    out = capsys.readouterr()
    assert "Unregistered" in out.out and "https://example.test/paper" in out.out
    assert "arxiv" in out.err
    assert calls[0][2:] == (
        "/api/search/agentic",
        {
            "text": "topic",
            "sources": ["arxiv", "openalex"],
            "max_results": 4,
            "agent": False,
        },
    )
    assert api.run(["topic", "--agent"]) == 0
    assert calls[-1][3]["agent"] is True


def test_multi_survey_and_ids(api, capsys):
    hit = {"paper_id": ID, "title": "test"}
    calls = api({"results": {"a": [hit], "b": [hit]}})
    assert api.run(["multi", "topic", "--ids"]) == 0
    assert capsys.readouterr().out == ID + "\n"
    assert calls[0][2] == "/api/search/multi" and calls[0][3]["sources"]
    api({"hits": [hit]})
    assert (
        api.run(
            [
                "survey",
                "surface",
                "code",
                "--author",
                "Ada",
                "--year-from",
                "2022",
                "--sort",
                "citations",
            ]
        )
        == 0
    )
    assert calls[-1][2] == "/api/search/survey"
    assert calls[-1][3]["rules"] == {
        "authors": ["Ada"],
        "year_from": 2022,
        "sort": "citations",
    }
    assert calls[-1][3]["agentic"] is False


@pytest.mark.parametrize(
    "args",
    [
        [],
        [" "],
        ["q", "--limit", "0"],
        ["q", "--sources", ","],
        ["q", "--limit", "51"],
        ["q", "--timeout", "nan"],
        ["survey", "q", "--year-from", "2025", "--year-to", "2020"],
    ],
)
def test_usage_errors_do_not_send_requests(api, args):
    calls = api({})
    with pytest.raises(SystemExit, match="2"):
        api.run(args)
    assert not calls


def test_failure_vs_empty(api, capsys):
    api({"results": [], "errors": {"arxiv": "timeout"}})
    assert api.run(["q"]) == 1
    assert "No matches" not in capsys.readouterr().out
    api({"results": []})
    assert api.run(["q"]) == 0
    assert "No matches" in capsys.readouterr().out
    api({"results": [{}]})
    assert api.run(["q"]) == 1


def test_older_exact_title_before_same_named_commentary(api, capsys):
    api(
        {
            "results": [
                {"hit": {"title": "A paper", "year": 2025}, "paper_id": "later"},
                {"hit": {"title": "A paper"}, "paper_id": "missing"},
                {"hit": {"title": "A PAPER", "year": 2017}, "paper_id": ID},
            ]
        }
    )
    assert api.run(["A paper", "--limit", "1", "--ids"]) == 0
    assert capsys.readouterr().out.strip() == ID
