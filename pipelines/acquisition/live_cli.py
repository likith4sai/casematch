"""F1C-2 CLI: live requests require explicit consent and a private contact."""
import argparse
import getpass
import json
from pathlib import Path
import sqlite3
import sys

from . import state, live_state as ledger, live_client as client, live_runner as runner, live_checkpoints as cp


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    p=sub.add_parser("init")
    p.add_argument("database",type=Path)
    p.add_argument("seed",type=Path)
    p.add_argument("--seed-sha256",required=True)
    p.add_argument("--seed-run-id",required=True)
    p.add_argument("--year",type=int,default=2024)
    p.add_argument("--count",type=int,default=10)
    for name in ("discover","fetch"):
        p=sub.add_parser(name)
        p.add_argument("database",type=Path)
        p.add_argument("--allow-network",required=True,action="store_true")
        p.add_argument("--tool",default="casematch_f1_pilot")
        if name=="fetch":
            p.add_argument("--limit",type=int,default=5)
    p=sub.add_parser("recover")
    p.add_argument("database",type=Path)
    p.add_argument("--previous-writer-stopped",required=True,action="store_true")
    p=sub.add_parser("status")
    p.add_argument("database",type=Path)
    p=sub.add_parser("checkpoint")
    p.add_argument("database",type=Path)
    p.add_argument("archive",type=Path)
    p.add_argument("--parent-sha256")
    p=sub.add_parser("restore")
    p.add_argument("archive",type=Path)
    p.add_argument("database",type=Path)
    p.add_argument("--expected-sha256",required=True)
    p.add_argument("--expected-run-id",required=True)
    p.add_argument("--expected-parent-sha256")
    args=parser.parse_args(argv)
    try:
        if args.command=="init":
            result=ledger.initialize(args.database,args.seed,args.seed_sha256,args.seed_run_id,
                                     year=args.year,count=args.count)
        elif args.command in ("discover","fetch"):
            adapter=client.LiveClient(getpass.getpass("NCBI contact email: "),tool=args.tool)
            result=runner.run_once(args.database,"SEARCH" if args.command=="discover" else "FETCH",
                                   adapter,limit=getattr(args,"limit",5))
        elif args.command=="recover":
            result=runner.recover_interrupted(args.database,previous_writer_stopped=True)
        elif args.command=="status":
            with state.database(args.database,readonly=True) as db:
                result=ledger.summary(ledger.validate(db))
        elif args.command=="checkpoint":
            result=cp.checkpoint(args.database,args.archive,parent_sha256=args.parent_sha256)
        else:
            result=cp.restore(args.archive,args.database,expected_sha256=args.expected_sha256,
                              expected_run_id=args.expected_run_id,expected_parent_sha256=args.expected_parent_sha256)
        print(json.dumps(result,sort_keys=True,indent=2))
        # A saved failed request is NOT successful acquisition.
        return 2 if args.command in ("discover","fetch") and result.get("request_made") and (
            result["last_request_outcome"]!="SUCCESS") else 0
    except state.StateError as exc:
        print(f"FAIL: {exc}",file=sys.stderr)
        return 1
    except (OSError,sqlite3.DatabaseError):
        print("FAIL: filesystem_or_database_error",file=sys.stderr)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
