"""Read-only paper identity resolution via qatlasd."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Iterable, Iterator
from pathlib import Path

from .api import Client, Connect, RequestError, text

_PATH = "/api/papers/match"
_TYPED = ("qatlas_id", "doi", "arxiv_id", "openalex_id", "url", "title")
_MAX_INPUTS = 50
_MAX_BODY = 65536


def unique(row: dict) -> bool:
    return (
        row.get("matched") is True
        and not row.get("ambiguous")
        and not row.get("truncated")
        and not row.get("candidates")
        and bool(re.fullmatch(r"qa_[a-z0-9]{26}", str(row.get("qatlas_id", ""))))
    )


def _post(client: Client, payload: dict, expected: list[str], timeout: float) -> list[dict]:
    if len(json.dumps(payload)) > _MAX_BODY:
        raise ValueError("match input exceeds 64 KiB")
    data = client.request("POST", _PATH, json=payload, timeout=timeout)
    rows = data.get("results")
    if not isinstance(rows, list) or len(rows) != len(expected):
        raise RequestError("Incomplete match response. No reliable result is available.")
    for value, row in zip(expected, rows):
        if (
            not isinstance(row, dict)
            or row.get("input") != value
            or not isinstance(row.get("matched"), bool)
            or not isinstance(row.get("candidates", []), list)
            or not all(isinstance(item, dict) for item in row.get("candidates", []))
        ):
            raise RequestError("Invalid or out-of-order match response.")
    return rows


def lookup(client: Client, kind: str, value: str, timeout: float) -> dict:
    """One typed identifier for the search fast path; no title lookups here."""
    return _post(client, {kind: value}, [value], timeout)[0]


def _read(inputs: list[str], file: str | None) -> Iterator[str]:
    yield from inputs
    if file == "-":
        yield from sys.stdin
    elif file:
        with Path(file).open(encoding="utf-8-sig") as stream:
            yield from stream


def _batches(values: Iterable[str], hints: dict) -> Iterator[list[str]]:
    # requests uses ASCII escapes by default. Count the encoded body, including
    # commas and spaces. Bound memory even for a stream of duplicate values.
    batch: list[str] = []
    overhead = len(json.dumps({"inputs": [], **hints}))
    size = overhead
    for raw in values:
        value = raw.strip()
        if not value:
            continue
        encoded = len(json.dumps(value))
        if overhead + encoded > _MAX_BODY:
            raise ValueError("a single input exceeds the 64 KiB API limit")
        if len(batch) == _MAX_INPUTS or size + 2 + encoded > _MAX_BODY:
            yield batch
            batch, size = [], overhead
        size += encoded + (2 if batch else 0)
        batch.append(value)
    if batch:
        yield batch


def _results(client: Client, args: argparse.Namespace) -> Iterator[dict]:
    hints = {k: v for k in ("author", "year") if (v := getattr(args, k))}
    for batch in _batches(_read(args.inputs, args.file), hints):
        # qatlasd collapses duplicate free-form inputs. Re-expand in input order.
        keys = list(dict.fromkeys(batch))
        rows = _post(client, {"inputs": keys, **hints}, keys, args.timeout)
        index = dict(zip(keys, rows))
        for item in batch:
            yield index[item]
    typed = {k: getattr(args, k).strip() for k in _TYPED if getattr(args, k)}
    if typed:
        yield from _post(client, {**typed, **hints}, list(typed.values()), args.timeout)


def _describe(paper: dict) -> str:
    authors = paper.get("authors")
    first = text(authors[0]) if isinstance(authors, list) and authors else ""
    return " · ".join(
        filter(
            None,
            (
                text(paper.get("title")),
                first,
                text(paper.get("year")),
                text(paper.get("doi")),
                text(paper.get("arxiv_id")),
                text(paper.get("openalex_id")),
                text(paper.get("status")),
                "Markdown" if paper.get("has_md") else "",
            ),
        )
    )


def _show(row: dict) -> None:
    source = text(row["input"])
    if unique(row):
        print(f"matched: {source} -> {row['qatlas_id']} via {text(row.get('method'))}")
        if isinstance(row.get("paper"), dict):
            print("  " + _describe(row["paper"]))
    elif row.get("ambiguous") or row.get("truncated"):
        label = "truncated" if row.get("truncated") else "ambiguous"
        print(f"{label}: {source} — refine with --author/--year or use an identifier")
        for paper in row.get("candidates", []):
            print(f"  {text(paper.get('paper_id'))}  {_describe(paper)}")
    else:
        print(f"no match: {source} — {text(row.get('reason')) or 'no unique ID'}")


def main(argv: list[str], *, connect: Connect, version: str) -> int:
    p = argparse.ArgumentParser(
        prog="qatlas match",
        description="Check the QuantumAtlas registry only. No external search or registration.",
        epilog='Example: qatlas match --title "Attention Is All You Need" --year 2017 --strict',
    )
    p.add_argument("inputs", nargs="*", metavar="INPUT", help="IDs, URLs or quoted paper titles")
    p.add_argument("--file", metavar="PATH", help="one input per line; - reads stdin")
    for kind in _TYPED:
        flag = {"arxiv_id": "arxiv", "openalex_id": "openalex"}.get(kind, kind.replace("_", "-"))
        p.add_argument("--" + flag, dest=kind, help=f"match explicitly by {kind}")
    p.add_argument("--author", help="first author's surname for title disambiguation")
    p.add_argument("--year", type=int, help="publication year for title disambiguation")
    p.add_argument("--strict", action="store_true", help="require a unique ID for every input")
    out = p.add_mutually_exclusive_group()
    out.add_argument("--json", action="store_true", help="one JSON response with a results array")
    out.add_argument("--jsonl", action="store_true", help="one JSON record per input in order")
    out.add_argument("--ids", action="store_true", help="print only unambiguous paper IDs")
    p.add_argument("--timeout", "--request-timeout", type=float, default=60)
    p.add_argument("--server")
    p.add_argument("--token", help=argparse.SUPPRESS)
    p.add_argument("-V", "--version", action="version", version=version)
    args = p.parse_intermixed_args(argv)
    if not (args.file or args.inputs or any(getattr(args, k) for k in _TYPED)):
        p.error("provide an identifier, title or --file")
    if not 0 < args.timeout <= 600:
        p.error("timeout must be between 0 and 600 seconds")
    if args.year is not None and not 1 <= args.year <= 9999:
        p.error("invalid year")
    client = connect(args, p)
    any_match = False
    all_unique = True
    count = 0
    records = []
    try:
        for row in _results(client, args):
            count += 1
            certain = unique(row)
            any_match |= certain if args.ids else row["matched"]
            all_unique &= certain
            if args.json:
                records.append(row)
            elif args.jsonl:
                print(json.dumps(row, ensure_ascii=False), flush=True)
            elif args.ids:
                if certain:
                    print(row["qatlas_id"])
            else:
                _show(row)
    except RequestError as exc:
        print(f"Match unavailable: {exc}", file=sys.stderr)
        return 3
    except (OSError, ValueError) as exc:
        p.error(str(exc))
    if not count:
        p.error("no nonblank inputs")
    if args.json:
        print(json.dumps({"results": records}, ensure_ascii=False, indent=2))
    return int(not (all_unique if args.strict else any_match))
