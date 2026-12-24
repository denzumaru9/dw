"""SQLite engineering-memory restore/checkpoint commands for ephemeral CI runners."""
from __future__ import annotations
from contextlib import closing
import argparse,json,sqlite3
from pathlib import Path
from .memory import EngineeringMemory,migrate_legacy_json

def restore(db_path:Path,legacy_json:Path,run_id:str="",commit_sha:str="")->dict:
    memory=EngineeringMemory(db_path)
    migrated={"migrated":False,"reason":"legacy_file_missing"}
    if legacy_json.is_file(): migrated=migrate_legacy_json(memory,legacy_json)
    memory.verify()
    if run_id: memory.append("workflow_run_started",{"run_id":run_id,"commit_sha":commit_sha})
    return {"integrity":"ok","events":memory.verify(),"legacy_migration":migrated}

def checkpoint(db_path:Path)->dict:
    memory=EngineeringMemory(db_path); count=memory.verify()
    with closing(sqlite3.connect(db_path,timeout=10)) as db: db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    return {"integrity":"ok","events":count,"database":str(db_path)}

def main(argv=None):
    parser=argparse.ArgumentParser(prog="dw-memory"); sub=parser.add_subparsers(dest="command",required=True)
    for name in ("restore","checkpoint"):
        cmd=sub.add_parser(name); cmd.add_argument("--db",type=Path,default=Path(".dw/engineering-memory.sqlite"))
    r=sub.choices["restore"]; r.add_argument("--legacy-json",type=Path,default=Path("engineering-memory.json")); r.add_argument("--run-id",default=""); r.add_argument("--commit-sha",default="")
    args=parser.parse_args(argv)
    result=restore(args.db,args.legacy_json,args.run_id,args.commit_sha) if args.command=="restore" else checkpoint(args.db)
    print(json.dumps(result,sort_keys=True)); return 0
if __name__=="__main__": raise SystemExit(main())
