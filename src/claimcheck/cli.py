"""Command line interface: check, bench, index, audit-verify."""

from __future__ import annotations

import argparse
import json
import sys

from . import bench as bench_mod
from .audit import AuditLog, verify_chain
from .corpus import Corpus
from .models import Status
from .report import render_text
from .verify import Verifier


def _read(path: str) -> str:
    if path == "-":
        return sys.stdin.read()
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def cmd_check(args: argparse.Namespace) -> int:
    corpus = Corpus.open(args.corpus)
    if len(corpus) == 0:
        print(f"error: no cases found in {args.corpus}", file=sys.stderr)
        return 2
    audit = AuditLog(args.audit) if args.audit else None
    report = Verifier(corpus, audit=audit).check_text(_read(args.file))
    print(json.dumps(report.to_dict(), indent=2) if args.json else render_text(report))
    return 0 if report.worst is Status.VERIFIED else 1


def cmd_bench(args: argparse.Namespace) -> int:
    corpus = Corpus.open(args.corpus)
    cases = [c for c in bench_mod.load_cases(args.bench) if not args.tag or args.tag in c.get("tags", [])]
    if not cases:
        print(f"error: no benchmark examples tagged {args.tag!r}", file=sys.stderr)
        return 2
    result = bench_mod.run(Verifier(corpus), cases)
    print(json.dumps(result, indent=2) if args.json else bench_mod.render(result))
    return 0


def cmd_index(args: argparse.Namespace) -> int:
    corpus = Corpus.from_dir(args.dir)
    if not len(corpus):
        print(f"error: no cases found in {args.dir}", file=sys.stderr)
        return 2
    corpus.write_db(args.db)
    print(f"{len(corpus)} cases written to {args.db}")
    return 0


def cmd_audit_verify(args: argparse.Namespace) -> int:
    ok, msg = verify_chain(args.path)
    print(("OK: " if ok else "TAMPERED: ") + msg)
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="claimcheck", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("check", help="verify the citations in a text file ('-' for stdin)")
    c.add_argument("file")
    c.add_argument("--corpus", default="data/corpus", help="directory of case JSON files, or a database made by index")
    c.add_argument("--audit", help="append results to this hash-chained audit log")
    c.add_argument("--json", action="store_true")
    c.set_defaults(fn=cmd_check)

    b = sub.add_parser("bench", help="score the verifier on a labelled benchmark")
    b.add_argument("--corpus", default="data/corpus")
    b.add_argument("--bench", default="data/bench")
    b.add_argument("--tag", help="only examples with this tag, for example dev or test")
    b.add_argument("--json", action="store_true")
    b.set_defaults(fn=cmd_bench)

    i = sub.add_parser("index", help="turn a directory of case JSON files into one database, to save memory")
    i.add_argument("dir")
    i.add_argument("db")
    i.set_defaults(fn=cmd_index)

    a = sub.add_parser("audit-verify", help="check an audit log's hash chain")
    a.add_argument("path")
    a.set_defaults(fn=cmd_audit_verify)

    args = p.parse_args(argv)
    try:
        return args.fn(args)
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
