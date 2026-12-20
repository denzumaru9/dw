"""Lossless deterministic chunking for large unified diffs."""
from __future__ import annotations
import hashlib
from dataclasses import asdict,dataclass

@dataclass(frozen=True)
class DiffChunk:
    index:int
    start_line:int
    end_line:int
    content:str
    sha256:str
    def to_dict(self): return asdict(self)

def chunk_diff(diff:str,*,max_chars:int=12000)->tuple[DiffChunk,...]:
    """Split on line boundaries; concatenating chunks reproduces the diff exactly."""
    if not isinstance(diff,str): raise TypeError("Diff must be text.")
    if max_chars<256: raise ValueError("Chunk size must be at least 256 characters.")
    if not diff: return ()
    lines=diff.splitlines(keepends=True); chunks=[]; current=[]; size=0; start=1; line_no=0
    for line in lines:
        line_no+=1
        if current and size+len(line)>max_chars:
            content="".join(current)
            chunks.append(DiffChunk(len(chunks),start,line_no-1,content,hashlib.sha256(content.encode()).hexdigest()))
            current=[]; size=0; start=line_no
        current.append(line); size+=len(line)
    if current:
        content="".join(current)
        chunks.append(DiffChunk(len(chunks),start,line_no,content,hashlib.sha256(content.encode()).hexdigest()))
    if "".join(x.content for x in chunks)!=diff: raise AssertionError("Diff chunking lost or reordered evidence.")
    return tuple(chunks)
