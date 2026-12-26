"""Deterministic Python dependency and symbol graph for repository intelligence."""
from __future__ import annotations
import ast
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from .repository import IGNORED

@dataclass(frozen=True)
class GraphNode:
    id: str
    kind: str
    path: str
    name: str

@dataclass(frozen=True)
class GraphEdge:
    source: str
    target: str
    kind: str

@dataclass(frozen=True)
class RepositoryGraph:
    nodes: tuple[GraphNode, ...]
    edges: tuple[GraphEdge, ...]
    truncated: bool = False
    def to_dict(self):
        return {"nodes":[asdict(x) for x in self.nodes],"edges":[asdict(x) for x in self.edges],"truncated":self.truncated}

def _module_name(relative):
    parts=list(Path(relative).with_suffix("").parts)
    if parts and parts[-1]=="__init__": parts.pop()
    return ".".join(parts)

def _resolve_import(module, modules):
    while module:
        if module in modules: return modules[module]
        module=module.rpartition(".")[0]
    return None

def build_repository_graph(root:Path,*,max_files:int=5000,max_file_bytes:int=500_000)->RepositoryGraph:
    """Index Python module imports and top-level symbol use without executing code."""
    root=Path(root).resolve(strict=True)
    if max_files<1 or max_file_bytes<1: raise ValueError("Graph limits must be positive.")
    files=[]; truncated=False
    for current,dirs,names in os.walk(root,topdown=True,followlinks=False):
        base=Path(current); dirs[:]=sorted(d for d in dirs if d not in IGNORED and not (base/d).is_symlink())
        for name in sorted(names):
            path=base/name
            if path.is_symlink() or path.suffix!=".py" or not path.is_file(): continue
            if len(files)>=max_files: truncated=True; break
            try:
                if path.stat().st_size>max_file_bytes: continue
                relative=path.relative_to(root).as_posix()
                tree=ast.parse(path.read_text(encoding="utf-8"),filename=relative)
            except (OSError,UnicodeError,SyntaxError,ValueError): continue
            files.append((relative,_module_name(relative),tree))
        if truncated: break
    modules={module:path for path,module,_ in files if module}
    nodes={}; edges=set(); exported={}; imports_by_path={}
    for path,module,tree in files:
        file_id="file:"+path; nodes[file_id]=GraphNode(file_id,"file",path,path)
        for item in tree.body:
            if isinstance(item,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
                sid=f"symbol:{path}:{item.name}"
                nodes[sid]=GraphNode(sid,"symbol",path,item.name)
                edges.add(GraphEdge(file_id,sid,"defines"))
                exported.setdefault(module,[]).append((item.name,sid))
        imports=[]
        for item in ast.walk(tree):
            if isinstance(item,ast.Import):
                for alias in item.names:
                    target_path=_resolve_import(alias.name,modules)
                    if target_path:
                        edges.add(GraphEdge(file_id,"file:"+target_path,"imports"))
                    local_name=alias.asname or alias.name.split(".")[0]
                    target_module=alias.name if alias.asname else alias.name.split(".")[0]
                    imports.append((local_name,None,target_module))
            elif isinstance(item,ast.ImportFrom):
                target_module=item.module or ""
                if item.level:
                    package=(module.split(".") if Path(path).name=="__init__.py"
                             else module.split(".")[:-1])
                    if item.level>1: package=package[:max(0,len(package)-item.level+1)]
                    target_module=".".join(package+([target_module] if target_module else []))
                target_path=_resolve_import(target_module,modules)
                if target_path and target_path != path:
                    edges.add(GraphEdge(file_id,"file:"+target_path,"imports"))
                for alias in item.names:
                    if alias.name=="*":
                        continue
                    imported_module=f"{target_module}.{alias.name}" if target_module else alias.name
                    submodule_path=_resolve_import(imported_module,modules)
                    if submodule_path:
                        edges.add(GraphEdge(file_id,"file:"+submodule_path,"imports"))
                        imports.append((alias.asname or alias.name,None,imported_module))
                    else:
                        imports.append((alias.asname or alias.name,alias.name,target_module))
        imports_by_path[path]=imports
    for path,_,tree in files:
        used={n.id for n in ast.walk(tree) if isinstance(n,ast.Name) and isinstance(n.ctx,ast.Load)}
        attribute_uses={}
        for node in ast.walk(tree):
            if isinstance(node,ast.Attribute) and isinstance(node.value,ast.Name):
                attribute_uses.setdefault(node.value.id,set()).add(node.attr)
        for local_name,imported_name,target_module in imports_by_path.get(path,[]):
            if not target_module:
                continue
            if imported_name is None:
                symbol_names=attribute_uses.get(local_name,set())
            else:
                if local_name not in used:
                    continue
                symbol_names={imported_name}
            for name,sid in exported.get(target_module,[]):
                if name in symbol_names:
                    edges.add(GraphEdge("file:"+path,sid,"uses_symbol"))
    return RepositoryGraph(tuple(sorted(nodes.values(),key=lambda x:x.id)),tuple(sorted(edges,key=lambda x:(x.source,x.kind,x.target))),truncated)
