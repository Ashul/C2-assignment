"""Command line: ingest | seed-keys | ask."""
import argparse
import sys
from collections import Counter

from app.config import get_settings


def cmd_ingest(args) -> int:
    from app.ingest.indexer import build_index
    chunks = build_index(force=args.force, dry_run=args.dry_run)
    counts = Counter((c.doc_id, c.version, c.team, c.superseded) for c in chunks)
    print(f"{'doc_id':32} {'ver':5} {'team':8} {'superseded':10} chunks")
    for (doc_id, ver, team, sup), n in sorted(counts.items()):
        print(f"{doc_id:32} {ver:5} {team:8} {str(sup):10} {n}")
    print(f"documents: {len(counts)}  total chunks: {len(chunks)}" + ("  (dry run)" if args.dry_run else ""))
    return 0


def cmd_seed_keys(args) -> int:
    from app.auth.keystore import seed_keystore
    n = seed_keystore()
    print(f"keystore ready at {get_settings().keystore_path} ({n} keys)")
    return 0


def cmd_ask(args) -> int:
    from app.agent.graph import run_agent
    from app.auth.resolver import AuthError, resolve_team
    try:
        principal = resolve_team(args.key)
    except AuthError:
        print("401 Unauthorized")
        return 1
    res = run_agent(args.question, principal)
    print(res["answer"])
    for c in res["citations"]:
        print(" -", c["label"])
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="app.cli")
    sub = p.add_subparsers(dest="cmd", required=True)
    pi = sub.add_parser("ingest")
    pi.add_argument("--dry-run", action="store_true")
    pi.add_argument("--force", action="store_true")
    pi.set_defaults(fn=cmd_ingest)
    ps = sub.add_parser("seed-keys")
    ps.set_defaults(fn=cmd_seed_keys)
    pa = sub.add_parser("ask")
    pa.add_argument("--key", required=True)
    pa.add_argument("question")
    pa.set_defaults(fn=cmd_ask)
    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
