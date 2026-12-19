"""Offline F1C-1 CLI. No live fetch, review approval, corpus export or deployment."""
import argparse
import json
import sqlite3
import sys
from pathlib import Path

from . import state, checkpoints, pilot_import, runner


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command",required=True)
    p = sub.add_parser("import-pilot")
    p.add_argument("archive",type=Path)
    p.add_argument("ledger",type=Path)
    p.add_argument("database",type=Path)
    p.add_argument("--archive-sha256",required=True)
    p.add_argument("--ledger-sha256",required=True)
    p = sub.add_parser("init-demo")
    p.add_argument("database",type=Path)
    p.add_argument("--count",type=int,default=10)
    p = sub.add_parser("run-demo")
    p.add_argument("database",type=Path)
    p.add_argument("--limit",type=int,required=True)
    p = sub.add_parser("recover-demo")
    p.add_argument("database",type=Path)
    p.add_argument("--previous-writer-stopped",action="store_true",required=True)
    p = sub.add_parser("status")
    p.add_argument("database",type=Path)
    p = sub.add_parser("checkpoint")
    p.add_argument("database",type=Path)
    p.add_argument("archive",type=Path)
    p.add_argument("--parent-sha256")
    p = sub.add_parser("restore")
    p.add_argument("archive",type=Path)
    p.add_argument("database",type=Path)
    p.add_argument("--expected-sha256",required=True)
    p.add_argument("--expected-run-id")
    p.add_argument("--expected-parent-sha256")
    args = parser.parse_args(argv)
    try:
        if args.command=="import-pilot":
            result = pilot_import.import_pilot(args.archive,args.ledger,args.database,
                       archive_sha256=args.archive_sha256,ledger_sha256=args.ledger_sha256)
        elif args.command=="init-demo":
            runner.init_demo(args.database,args.count)
            with state.database(args.database,readonly=True) as db:
                result=state.summary(db)
        elif args.command=="run-demo":
            result=runner.run_mock_batch(args.database,args.limit)
        elif args.command=="recover-demo":
            result={"recovered_reservations":runner.recover_interrupted(args.database)}
        elif args.command=="status":
            with state.database(args.database,readonly=True) as db:
                state.validate(db)
                result=state.summary(db)
        elif args.command=="checkpoint":
            result=checkpoints.checkpoint(args.database,args.archive,parent_sha256=args.parent_sha256)
        else:
            result=checkpoints.restore(args.archive,args.database,expected_sha256=args.expected_sha256,
                        expected_run_id=args.expected_run_id,expected_parent_sha256=args.expected_parent_sha256)
        print(json.dumps(result,indent=2,sort_keys=True))
        return 0
    except state.StateError as exc:
        print(f"FAIL: {exc}",file=sys.stderr)
        return 1
    except (OSError,sqlite3.DatabaseError):
        print("FAIL: filesystem_or_database_error",file=sys.stderr)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
