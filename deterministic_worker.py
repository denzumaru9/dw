#!/usr/bin/env python3
"""Compatibility entrypoint; deterministic tasks are executed by dw_engine Runtime."""
from dw_engine.worker import main

if __name__ == "__main__":
    raise SystemExit(main())
