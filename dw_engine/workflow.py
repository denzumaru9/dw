"""Shared DW workflow preflight backed by the deterministic Runtime."""
from __future__ import annotations
import argparse,json
from pathlib import Path
from .runtime import Runtime,RuntimeConfig

def preflight(root:Path,memory_path:Path)->dict:
    runtime=Runtime(RuntimeConfig(root,memory_path))
    discovered=runtime.discover()
    verified=runtime.memory.verify()
    return {
        "status":"ready",
        "inventory_files":len(discovered["inventory"].files),
        "graph_nodes":len(discovered["graph"]["nodes"]),
        "graph_edges":len(discovered["graph"]["edges"]),
        "graph_truncated":discovered["graph"]["truncated"],
        "toolchains":discovered["toolchains"],
        "memory_events":verified,
    }

def main(argv=None):
    parser=argparse.ArgumentParser(prog="dw-workflow")
    parser.add_argument("command",choices=["preflight"])
    parser.add_argument("--root",type=Path,default=Path.cwd())
    parser.add_argument("--memory",type=Path,default=Path(".dw/engineering-memory.sqlite"))
    args=parser.parse_args(argv)
    result=preflight(args.root,args.memory)
    print(json.dumps(result,sort_keys=True))
    return 0
if __name__=="__main__": raise SystemExit(main())
