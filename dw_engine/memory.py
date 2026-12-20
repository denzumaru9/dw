"""Append-only hash-chained SQLite engineering journal."""
from __future__ import annotations
import hashlib,json,sqlite3,time
from pathlib import Path
class MemoryIntegrityError(RuntimeError): pass
class EngineeringMemory:
    def __init__(self,path:Path):
        self.path=Path(path); self.path.parent.mkdir(parents=True,exist_ok=True)
        with self._connect() as db: db.execute("CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT,ts REAL NOT NULL,kind TEXT NOT NULL,payload TEXT NOT NULL,previous_hash TEXT NOT NULL,event_hash TEXT NOT NULL UNIQUE)")
    def _connect(self):
        db=sqlite3.connect(self.path,timeout=10); db.execute("PRAGMA journal_mode=WAL"); db.execute("PRAGMA synchronous=FULL"); return db
    def append(self,kind:str,payload:dict)->str:
        if not kind or not isinstance(payload,dict): raise ValueError("Event requires kind and object payload.")
        with self._connect() as db:
            row=db.execute("SELECT event_hash FROM events ORDER BY seq DESC LIMIT 1").fetchone(); previous=row[0] if row else "0"*64
            ts=time.time(); body=json.dumps(payload,sort_keys=True,separators=(",",":"),ensure_ascii=False)
            digest=hashlib.sha256(f"{previous}\n{ts:.6f}\n{kind}\n{body}".encode()).hexdigest()
            db.execute("INSERT INTO events(ts,kind,payload,previous_hash,event_hash) VALUES(?,?,?,?,?)",(ts,kind,body,previous,digest)); return digest
    def verify(self)->int:
        with self._connect() as db: rows=db.execute("SELECT ts,kind,payload,previous_hash,event_hash FROM events ORDER BY seq").fetchall()
        previous="0"*64
        for ts,kind,payload,prev,digest in rows:
            expected=hashlib.sha256(f"{previous}\n{ts:.6f}\n{kind}\n{payload}".encode()).hexdigest()
            if prev!=previous or digest!=expected: raise MemoryIntegrityError("Memory hash-chain integrity check failed.")
            previous=digest
        return len(rows)
    def events(self,limit:int=100)->list[dict]:
        if not 1<=limit<=1000: raise ValueError("Limit must be 1..1000.")
        with self._connect() as db: rows=db.execute("SELECT seq,ts,kind,payload,event_hash FROM events ORDER BY seq DESC LIMIT ?",(limit,)).fetchall()
        return [{"seq":r[0],"timestamp":r[1],"kind":r[2],"payload":json.loads(r[3]),"hash":r[4]} for r in reversed(rows)]


def migrate_legacy_json(memory: EngineeringMemory, source_path: Path) -> dict:
    """Import legacy JSON memory once, preserving its source digest and phase/task metadata."""
    raw = Path(source_path).read_bytes()
    if len(raw) > 2_000_000:
        raise ValueError("Legacy memory exceeds the 2 MB migration limit.")
    digest = hashlib.sha256(raw).hexdigest()
    existing = [event for event in memory.events(1000) if event["kind"] == "legacy_json_migration" and event["payload"].get("source_sha256") == digest]
    if existing:
        return {"migrated": False, "reason": "already_migrated", "source_sha256": digest}
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict) or data.get("schema") != 1:
        raise ValueError("Legacy memory must be a schema-1 JSON object.")
    records = data.get("records", [])
    accepted = data.get("accepted_phases", [])
    blocked = data.get("blocked_task_ids", [])
    if not isinstance(records, list) or not isinstance(accepted, list) or not isinstance(blocked, list):
        raise ValueError("Legacy memory collections have invalid types.")
    payload = {"source_sha256": digest, "records": [x for x in records if isinstance(x, dict)][-100:], "accepted_phases": [x for x in accepted if isinstance(x, int) and 0 <= x <= 30], "blocked_task_ids": [x for x in blocked if isinstance(x, str)][:500]}
    memory.append("legacy_json_migration", payload)
    return {"migrated": True, "source_sha256": digest, "records_imported": len(payload["records"])}
