"""Minimal operator CLI for discovery and memory integrity inspection."""
from __future__ import annotations
import argparse,json
from pathlib import Path
from .memory import EngineeringMemory
from .repository import inspect_repository
from .toolchains import toolchains_as_dict
from .runtime import Runtime,RuntimeConfig
def main(argv=None):
    parser=argparse.ArgumentParser(prog="dw"); sub=parser.add_subparsers(dest="command",required=True)
    discover=sub.add_parser("discover"); discover.add_argument("--root",type=Path,default=Path.cwd()); discover.add_argument("--max-files",type=int,default=20000)
    verify=sub.add_parser("verify-memory"); verify.add_argument("--db",type=Path,default=Path(".dw/memory.sqlite"))
    identity=sub.add_parser("identity"); identity.add_argument("--root",type=Path,default=Path.cwd()); identity.add_argument("--db",type=Path,default=Path(".dw/engineering-memory.sqlite"))
    args=parser.parse_args(argv)
    if args.command=="identity":
        db_path=args.db if args.db.is_absolute() else args.root/args.db
        runtime=Runtime(RuntimeConfig(args.root.resolve(),db_path))
        print(json.dumps({"identity":runtime.identity,"fingerprint":runtime.identity_fingerprint,"memory_integrity":"ok","memory_events":runtime.memory.verify()},indent=2,ensure_ascii=False)); return 0
    if args.command=="discover":
        inventory=inspect_repository(args.root,max_files=args.max_files)
        print(json.dumps({"inventory":inventory.to_dict(),"toolchains":toolchains_as_dict(args.root)},indent=2,ensure_ascii=False)); return 0
    count=EngineeringMemory(args.db).verify(); print(json.dumps({"integrity":"ok","events":count})); return 0
if __name__=="__main__": raise SystemExit(main())
