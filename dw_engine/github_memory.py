"""Optional durable SQLite snapshot transport; intentionally disabled for public repositories."""
from __future__ import annotations
from contextlib import closing
import argparse,base64,gzip,json,os,sqlite3,tempfile,io
from pathlib import Path
from urllib.error import HTTPError,URLError
from urllib.request import Request,urlopen
from .memory import EngineeringMemory

MEMORY_BRANCH="dw-memory"
MEMORY_PATH=".dw/engineering-memory.sqlite.gz"
MAX_DATABASE_BYTES=20_000_000
MAX_COMPRESSED_BYTES=10_000_000

class DurableMemoryError(RuntimeError): pass

def _request(method:str,url:str,token:str,payload:dict|None=None):
    data=json.dumps(payload).encode() if payload is not None else None
    request=Request(url,data=data,method=method,headers={
        "Authorization":"Bearer "+token,"Accept":"application/vnd.github+json",
        "X-GitHub-Api-Version":"2022-11-28","Content-Type":"application/json",
        "User-Agent":"DW-Engineering-Memory",
    })
    try:
        with urlopen(request,timeout=30) as response:
            raw=response.read(15_000_000)
            return response.status,json.loads(raw.decode("utf-8")) if raw else {}
    except HTTPError as exc:
        if exc.code==404: return 404,{}
        detail=exc.read(2000).decode("utf-8","replace")
        raise DurableMemoryError(f"GitHub memory API returned HTTP {exc.code}: {detail[:500]}") from exc
    except (URLError,TimeoutError,ValueError) as exc:
        raise DurableMemoryError(f"GitHub memory API request failed: {type(exc).__name__}") from exc

def _context():
    repo=os.getenv("GITHUB_REPOSITORY","")
    token=os.getenv("GH_TOKEN") or os.getenv("GITHUB_TOKEN","")
    api=os.getenv("GITHUB_API_URL","https://api.github.com").rstrip("/")
    if not repo or "/" not in repo or not token: raise DurableMemoryError("Workflow repository and scoped token are required.")
    return repo,token,api

def _require_private_repository(repo,token,api):
    """Never restore or publish memory snapshots through a public repository."""
    status,metadata=_request("GET",f"{api}/repos/{repo}",token)
    if status!=200 or metadata.get("private") is not True:
        raise DurableMemoryError(
            "Durable memory is disabled unless the GitHub repository is private; "
            "public branches and artifacts must never contain SQLite memory."
        )

def _checkpoint(path:Path):
    EngineeringMemory(path).verify()
    with closing(sqlite3.connect(path,timeout=10)) as db: db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    raw=path.read_bytes()
    if len(raw)>MAX_DATABASE_BYTES: raise DurableMemoryError("SQLite journal exceeds the 20 MB persistence limit.")
    packed=gzip.compress(raw,mtime=0)
    if len(packed)>MAX_COMPRESSED_BYTES: raise DurableMemoryError("Compressed SQLite journal exceeds the 10 MB API limit.")
    return packed

def restore(path:Path)->dict:
    repo,token,api=_context()
    _require_private_repository(repo,token,api)
    url=f"{api}/repos/{repo}/contents/{MEMORY_PATH}?ref={MEMORY_BRANCH}"
    status,data=_request("GET",url,token)
    if status==404: return {"restored":False,"reason":"durable_branch_or_file_missing"}
    try:
        compressed=base64.b64decode(data["content"],validate=True)
        if len(compressed)>MAX_COMPRESSED_BYTES:
            raise DurableMemoryError("Compressed SQLite snapshot exceeds the configured limit.")
        chunks=[]; total=0
        with gzip.GzipFile(fileobj=io.BytesIO(compressed),mode="rb") as stream:
            while True:
                chunk=stream.read(min(1024*1024,MAX_DATABASE_BYTES-total+1))
                if not chunk: break
                total+=len(chunk)
                if total>MAX_DATABASE_BYTES:
                    raise DurableMemoryError("Restored SQLite snapshot exceeds the 20 MB uncompressed limit.")
                chunks.append(chunk)
        raw=b"".join(chunks)
    except DurableMemoryError:
        raise
    except (KeyError,ValueError,OSError,EOFError) as exc:
        raise DurableMemoryError("Durable SQLite snapshot is malformed.") from exc
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,temp_name=tempfile.mkstemp(prefix=".dw-memory-restore-",suffix=".sqlite",dir=str(path.parent))
    os.close(fd); temp_path=Path(temp_name)
    try:
        temp_path.write_bytes(raw)
        with closing(sqlite3.connect(temp_path,timeout=10)) as check:
            result=check.execute("PRAGMA integrity_check").fetchone()
            if not result or result[0]!="ok":
                raise DurableMemoryError("Restored SQLite database failed PRAGMA integrity_check.")
        count=EngineeringMemory(temp_path).verify()
        os.replace(temp_path,path)
    finally:
        try: temp_path.unlink(missing_ok=True)
        except OSError: pass
    return {"restored":True,"events":count,"blob_sha":data.get("sha")}

def save(path:Path)->dict:
    repo,token,api=_context()
    _require_private_repository(repo,token,api)
    packed=_checkpoint(path)
    branch_url=f"{api}/repos/{repo}/git/ref/heads/{MEMORY_BRANCH}"
    status,branch=_request("GET",branch_url,token)
    if status==404:
        base=os.getenv("GITHUB_SHA","")
        if len(base)!=40: raise DurableMemoryError("Cannot initialize durable memory branch without a full workflow commit SHA.")
        _request("POST",f"{api}/repos/{repo}/git/refs",token,{"ref":"refs/heads/"+MEMORY_BRANCH,"sha":base})
    content_url=f"{api}/repos/{repo}/contents/{MEMORY_PATH}"
    status,current=_request("GET",content_url+"?ref="+MEMORY_BRANCH,token)
    payload={"message":"chore(dw): persist engineering memory snapshot","branch":MEMORY_BRANCH,
             "content":base64.b64encode(packed).decode("ascii")}
    if status==200: payload["sha"]=current["sha"]
    _,result=_request("PUT",content_url,token,payload)
    commit=result.get("commit",{})
    content=result.get("content",{})
    return {"saved":True,"branch":MEMORY_BRANCH,"blob_sha":content.get("sha"),"commit_sha":commit.get("sha"),
            "compressed_bytes":len(packed)}

def main(argv=None):
    parser=argparse.ArgumentParser(prog="dw-durable-memory"); sub=parser.add_subparsers(dest="command",required=True)
    for name in ("restore","save"):
        cmd=sub.add_parser(name); cmd.add_argument("--db",type=Path,default=Path(".dw/engineering-memory.sqlite"))
    args=parser.parse_args(argv)
    result=restore(args.db) if args.command=="restore" else save(args.db)
    print(json.dumps(result,sort_keys=True)); return 0
if __name__=="__main__": raise SystemExit(main())
