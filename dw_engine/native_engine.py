"""DW-native engineering primitives: conservative task specs, planning, bounded AST synthesis and objective scoring.

This module is deterministic. It does not call generative models, access the network,
or execute generated code. Its Python synthesizer consumes a typed IR, not raw natural language.
"""
from __future__ import annotations
import ast, hashlib, json, keyword, os, re
from dataclasses import asdict, dataclass
from typing import Any
from .intent import classify_task_intent

_PATH = re.compile(r"(?<![\w.-])(?:[\w.-]+/)*[\w.-]+\.(?:py|js|ts|cpp|cc|c|h|hpp|html|css|sql|json|md|yml|yaml|toml)(?![\w.-])", re.I)
_NEGATED = re.compile(r"\b(?:do not|don't|never|jangan|tidak perlu|tidak usah)\s+(?:to\s+)?(?:implement|write|create|build|generate|implementasikan|buatkan|buat|tulis|bangun)\b", re.I)
_NEGATIVE = (
    ("no_test_edits", re.compile(r"\b(?:do not|don't|never|jangan|tidak boleh)\s+(?:modify|change|edit|touch|ubah|mengubah)\s+(?:the\s+)?(?:tests?|test files?|pengujian|file test)\b", re.I)),
    ("offline_only", re.compile(r"\b(?:offline only|no network|without network|no internet|tanpa internet|tanpa jaringan|jangan gunakan internet)\b", re.I)),
    ("no_new_dependencies", re.compile(r"\b(?:no new dependencies|without adding dependencies|jangan tambah dependensi|tanpa dependensi baru)\b", re.I)),
    ("no_deployment", re.compile(r"\b(?:do not deploy|don't deploy|no deployment|jangan deploy|jangan lakukan deployment)\b", re.I)),
)
_LANG = (("python", r"\b(?:python|py)\b"), ("javascript", r"\b(?:javascript|js|node)\b"), ("typescript", r"\b(?:typescript|ts)\b"), ("cpp", r"\b(?:c\+\+|cpp)\b"), ("html", r"\bhtml\b"), ("css", r"\bcss\b"), ("sql", r"\bsql\b"))

@dataclass(frozen=True)
class TaskSpec:
    schema_version: int
    request: str
    intent: str
    language: str | None
    target_paths: tuple[str, ...]
    hard_constraints: tuple[str, ...]
    acceptance_criteria: tuple[str, ...]
    write_permission: bool
    model_calls_allowed: bool = False
    network_allowed: bool = False
    def to_dict(self):
        result = asdict(self)
        for key in ("target_paths", "hard_constraints", "acceptance_criteria"): result[key] = list(result[key])
        return result

def parse_task_spec(request: str) -> TaskSpec:
    if not isinstance(request, str): raise TypeError("request must be a string")
    text = " ".join(request.strip().split())
    if not text: raise ValueError("request must not be empty")
    intent = classify_task_intent(text).get("intent", "ambiguous")
    if _NEGATED.search(text): intent = "ambiguous"
    paths = tuple(dict.fromkeys(m.group(0).replace("\\", "/") for m in _PATH.finditer(text)))
    unsafe = (
        any(p.startswith("/") or ".." in p.split("/") or "\\" in p for p in paths)
        or bool(re.search(r"(?<![A-Za-z0-9_.-])/(?:[A-Za-z0-9_.-]+/)*[A-Za-z0-9_.-]+\.[A-Za-z0-9]+", text))
        or bool(re.search(r"\b[A-Za-z]:[\\/]", text))
    )
    if unsafe: paths = (); intent = "ambiguous"
    write = intent == "code"
    lang = next((name for name, pattern in _LANG if re.search(pattern, text, re.I)), None)
    if lang is None and paths:
        lang = {"py":"python","js":"javascript","ts":"typescript","cpp":"cpp","cc":"cpp","c":"c","h":"c","hpp":"cpp","html":"html","css":"css","sql":"sql"}.get(paths[0].rsplit(".",1)[-1].lower())
    constraints = [name for name, pattern in _NEGATIVE if pattern.search(text)]
    if unsafe: constraints.append("unsafe_target_rejected")
    if _NEGATED.search(text): constraints.append("negated_implementation_request")
    if intent != "code": constraints.append("no_write_without_explicit_implementation_request")
    criteria = tuple(dict.fromkeys(part.strip(" .;") for part in re.split(r"[\n;]+", text) if re.search(r"\b(?:must|should|ensure|acceptance criteria|harus|pastikan|wajib)\b", part, re.I)))
    return TaskSpec(1,text,intent,lang,paths,tuple(constraints),criteria,write,False,False)

class NativeModeError(RuntimeError): pass
def enforce_native_mode(*, model_call: bool = False, network_access: bool = False) -> dict[str,bool]:
    if model_call: raise NativeModeError("DW-native mode forbids generative model calls.")
    if network_access: raise NativeModeError("DW-native mode forbids network access and external fallbacks.")
    if os.getenv("DW_NATIVE_ALLOW_MODEL","").lower() in {"1","true","yes"}: raise NativeModeError("Unsafe model override is forbidden.")
    if os.getenv("DW_NATIVE_ALLOW_NETWORK","").lower() in {"1","true","yes"}: raise NativeModeError("Unsafe network override is forbidden.")
    return {"model_calls_allowed":False,"network_allowed":False}

@dataclass(frozen=True)
class PlanStep:
    id: str
    action: str
    depends_on: tuple[str,...] = ()
    target_paths: tuple[str,...] = ()
    expected_result: str = ""
    invariants: tuple[str,...] = ()
@dataclass(frozen=True)
class EngineeringPlan:
    goal: str
    steps: tuple[PlanStep,...]
    verified_facts: tuple[str,...] = ()
    assumptions: tuple[str,...] = ()
    unknowns: tuple[str,...] = ()
    acceptance_criteria: tuple[str,...] = ()
    def validate(self) -> list[str]:
        if not self.goal.strip() or not self.steps or not self.acceptance_criteria: raise ValueError("plan requires a goal, steps and acceptance criteria")
        by_id = {}
        for step in self.steps:
            if not step.id.strip() or step.id in by_id or not step.action.strip() or not step.expected_result.strip(): raise ValueError("plan steps require unique IDs, actions and expected results")
            by_id[step.id] = step
        for step in self.steps:
            missing = set(step.depends_on) - set(by_id)
            if missing: raise ValueError(f"unknown dependencies for {step.id}: {sorted(missing)}")
        pending, done, order = dict(by_id), set(), []
        while pending:
            ready = sorted(k for k,v in pending.items() if set(v.depends_on) <= done)
            if not ready: raise ValueError("plan dependency cycle detected")
            for key in ready: order.append(key); done.add(key); pending.pop(key)
        return order

class SynthesisError(ValueError): pass
_BIN = {"add":ast.Add,"sub":ast.Sub,"mul":ast.Mult,"div":ast.Div,"floordiv":ast.FloorDiv,"mod":ast.Mod}
_CMP = {"eq":ast.Eq,"ne":ast.NotEq,"lt":ast.Lt,"lte":ast.LtE,"gt":ast.Gt,"gte":ast.GtE}
_BUILTINS = {"len","sum","min","max","sorted","set","enumerate","range","abs","all","any","zip","list","tuple","int","str","bool"}
def _id(value):
    if not isinstance(value,str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}",value) or keyword.iskeyword(value) or "__" in value: raise SynthesisError(f"invalid identifier: {value!r}")
    return value
def _expr(spec):
    if not isinstance(spec,dict) or len(spec)!=1: raise SynthesisError("expression must be a one-key IR object")
    kind,value=next(iter(spec.items()))
    if kind=="const":
        if value is not None and not isinstance(value,(bool,int,float,str)): raise SynthesisError("only scalar constants are supported")
        return ast.Constant(value=value)
    if kind=="name": return ast.Name(id=_id(value),ctx=ast.Load())
    if kind=="binop":
        if not isinstance(value,dict) or value.get("op") not in _BIN: raise SynthesisError("unsupported binary operator")
        return ast.BinOp(left=_expr(value.get("left")),op=_BIN[value["op"]](),right=_expr(value.get("right")))
    if kind=="compare":
        if not isinstance(value,dict) or value.get("op") not in _CMP: raise SynthesisError("unsupported comparison operator")
        return ast.Compare(left=_expr(value.get("left")),ops=[_CMP[value["op"]]()],comparators=[_expr(value.get("right"))])
    if kind=="call":
        if not isinstance(value,dict) or not isinstance(value.get("function"),str) or value["function"] not in _BUILTINS: raise SynthesisError("call is not in the allowlisted builtins")
        args=value.get("args",[])
        if not isinstance(args,list): raise SynthesisError("call args must be a list")
        return ast.Call(func=ast.Name(id=value["function"],ctx=ast.Load()),args=[_expr(x) for x in args],keywords=[])
    if kind in {"generator","list_comp"}:
        if not isinstance(value,dict) or not isinstance(value.get("ifs",[]),list): raise SynthesisError("invalid comprehension IR")
        gen=ast.comprehension(target=ast.Name(id=_id(value.get("target")),ctx=ast.Store()),iter=_expr(value.get("iter")),ifs=[_expr(x) for x in value.get("ifs",[])],is_async=0)
        return (ast.GeneratorExp if kind=="generator" else ast.ListComp)(elt=_expr(value.get("elt")),generators=[gen])
    raise SynthesisError(f"unsupported expression kind: {kind}")
def _body(items):
    if not isinstance(items,list) or not items: raise SynthesisError("statement body must be a non-empty list")
    out=[]
    for item in items:
        if not isinstance(item,dict) or len(item)!=1: raise SynthesisError("statement must be a one-key IR object")
        kind,value=next(iter(item.items()))
        if kind=="return": out.append(ast.Return(value=_expr(value)))
        elif kind=="assign":
            if not isinstance(value,dict) or set(value)!={"target","value"}: raise SynthesisError("assign requires target and value")
            out.append(ast.Assign(targets=[ast.Name(id=_id(value["target"]),ctx=ast.Store())],value=_expr(value["value"])))
        elif kind=="if":
            if not isinstance(value,dict): raise SynthesisError("if must be an object")
            out.append(ast.If(test=_expr(value.get("test")),body=_body(value.get("body")),orelse=_body(value["else"]) if value.get("else") else []))
        else: raise SynthesisError(f"unsupported statement kind: {kind}")
    return out
def synthesize_python_function(ir: dict[str,Any]) -> str:
    if not isinstance(ir,dict) or set(ir)!={"name","args","body"}: raise SynthesisError("function IR requires exactly name, args and body")
    name=_id(ir["name"]); args=ir["args"]
    if not isinstance(args,list): raise SynthesisError("args must be a list")
    args=[_id(x) for x in args]
    if len(args)!=len(set(args)): raise SynthesisError("function arguments must be unique")
    node=ast.FunctionDef(name=name,args=ast.arguments(posonlyargs=[],args=[ast.arg(arg=x) for x in args],vararg=None,kwonlyargs=[],kw_defaults=[],kwarg=None,defaults=[]),body=_body(ir["body"]),decorator_list=[],returns=None,type_comment=None)
    module=ast.fix_missing_locations(ast.Module(body=[node],type_ignores=[]))
    try: compile(module,"<dw-native-ir>","exec")
    except (SyntaxError,ValueError,TypeError) as exc: raise SynthesisError(f"generated AST failed compilation: {exc}") from exc
    return ast.unparse(module)+"\n"

@dataclass(frozen=True)
class BenchmarkSuite:
    suite_id: str
    task_categories: dict[str,str]
    suite_sha256: str
    @classmethod
    def from_dict(cls,payload):
        if not isinstance(payload,dict) or not isinstance(payload.get("suite_id"),str) or not payload["suite_id"].strip(): raise ValueError("suite requires suite_id")
        tasks=payload.get("tasks")
        if not isinstance(tasks,list) or not tasks: raise ValueError("suite requires tasks")
        result={}
        for task in tasks:
            if not isinstance(task,dict) or not isinstance(task.get("id"),str) or not task["id"].strip() or not isinstance(task.get("category"),str) or not task["category"].strip(): raise ValueError("each task requires id and category")
            if task["id"] in result: raise ValueError(f"duplicate task ID: {task['id']}")
            result[task["id"]]=task["category"]
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        return cls(payload["suite_id"], result, hashlib.sha256(canonical).hexdigest())
def score_results(suite,track,results):
    if track not in {"qwen_only","dw_native","hybrid"}: raise ValueError("invalid track")
    observed={}
    for row in results:
        if not isinstance(row,dict) or not isinstance(row.get("task_id"),str): raise ValueError("each result requires task_id")
        key=row["task_id"]
        if key not in suite.task_categories or key in observed or not isinstance(row.get("passed"),bool): raise ValueError(f"invalid, duplicate or malformed result: {key}")
        observed[key]=row["passed"]
    if set(observed)!=set(suite.task_categories): raise ValueError("results must cover the exact frozen suite")
    categories={}; passed=sum(observed.values())
    for key,category in suite.task_categories.items():
        bucket=categories.setdefault(category,{"attempted":0,"passed":0,"pass_rate":0.0}); bucket["attempted"]+=1; bucket["passed"]+=int(observed[key])
    for bucket in categories.values(): bucket["pass_rate"]=round(bucket["passed"]/bucket["attempted"],6)
    return {"suite_id":suite.suite_id,"track":track,"attempted":len(observed),"passed":passed,"failed":len(observed)-passed,"pass_rate":round(passed/len(observed),6),"by_category":categories}
def score_run_bundle(suite,bundle):
    if not isinstance(bundle,dict) or bundle.get("suite_id")!=suite.suite_id: raise ValueError("run bundle suite mismatch")
    track=bundle.get("track")
    if track not in {"qwen_only","dw_native","hybrid"} or bundle.get("status")!="completed": raise ValueError("only completed runs on a valid track can be scored")
    if not isinstance(bundle.get("commit_sha"),str) or not re.fullmatch(r"[0-9a-f]{40}",bundle["commit_sha"]): raise ValueError("full commit SHA required")
    if bundle.get("suite_sha256") != suite.suite_sha256: raise ValueError("run bundle suite hash does not match the frozen suite")
    if not isinstance(bundle.get("config"),dict) or not isinstance(bundle.get("environment"),dict): raise ValueError("config and environment metadata required")
    if not isinstance(bundle.get("network_access"),bool): raise ValueError("run bundle must record network_access as a boolean")
    if track=="dw_native" and (bundle.get("model_calls") is not False or bundle.get("network_access") is not False): raise ValueError("DW-native run must prove model_calls=false and network_access=false")
    if track in {"qwen_only", "hybrid"} and (bundle.get("model_calls") is not True or not isinstance(bundle["config"].get("model_id"),str) or not bundle["config"]["model_id"].strip()): raise ValueError("model-backed tracks must record model_calls=true and a model_id")
    results=bundle.get("results")
    if not isinstance(results,list) or any(not isinstance(r,dict) or not isinstance(r.get("evidence"),str) or not r["evidence"].strip() for r in results): raise ValueError("every result requires an evidence reference")
    return score_results(suite,track,results)
def compare_paired(suite,left,right):
    def index(rows):
        result={}
        for row in rows:
            if not isinstance(row,dict) or row.get("task_id") not in suite.task_categories or row["task_id"] in result or not isinstance(row.get("passed"),bool):
                raise ValueError("paired results contain an unknown, duplicate or malformed task")
            result[row["task_id"]]=row["passed"]
        if set(result)!=set(suite.task_categories): raise ValueError("paired runs must cover the exact frozen suite")
        return result
    a=index(left); b=index(right)
    wins=ties=losses=0; cats={}
    for key,cat in suite.task_categories.items():
        bucket=cats.setdefault(cat,{"left_wins":0,"ties":0,"right_wins":0})
        if a[key] and not b[key]: wins+=1; bucket["left_wins"]+=1
        elif b[key] and not a[key]: losses+=1; bucket["right_wins"]+=1
        else: ties+=1; bucket["ties"]+=1
    return {"suite_id":suite.suite_id,"left_wins":wins,"ties":ties,"right_wins":losses,"paired_difference":round((wins-losses)/len(a),6),"by_category":cats}


@dataclass(frozen=True)
class KnowledgeContext:
    query: str
    text: str
    character_count: int
    provenance_status: str
    source_ids: tuple[str,...] = ()
    limitation: str = ""

def retrieve_knowledge_context(task: str, *, db_path=None, limit: int = 5, max_chars: int = 5000) -> KnowledgeContext:
    """Read through DW's existing knowledge index without inventing item-level provenance."""
    if not isinstance(task,str) or not task.strip(): raise ValueError("task must be a non-empty string")
    from .knowledge_retrieval import retrieve_technical_knowledge
    text = retrieve_technical_knowledge(task, db_path=db_path, limit=limit, max_chars=max_chars)
    return KnowledgeContext(task,text,len(text),"aggregate_only" if text else "no_match",(),
        "Current retriever returns combined text, not per-record IDs or source versions; item-level provenance is unavailable." if text else "")

@dataclass(frozen=True)
class DebugHypothesis:
    id: str
    statement: str
    evidence: tuple[str,...]
    experiment: str
    conclusion: str = "untested"

@dataclass(frozen=True)
class DebuggingCase:
    failure_code: str
    evidence: str
    repair_guidance: str
    hypotheses: tuple[DebugHypothesis,...] = ()
    root_cause_confirmed: bool = False
    def validate(self) -> None:
        if not self.evidence.strip(): raise ValueError("debugging case requires concrete evidence")
        if self.root_cause_confirmed and not any(h.conclusion=="confirmed" and h.evidence and h.experiment for h in self.hypotheses):
            raise ValueError("root cause requires an evidence-backed tested hypothesis")
        ids=[h.id for h in self.hypotheses]
        if len(ids)!=len(set(ids)): raise ValueError("hypothesis IDs must be unique")
        for h in self.hypotheses:
            if not h.statement.strip() or not h.experiment.strip() or h.conclusion not in {"untested","confirmed","rejected","inconclusive"}:
                raise ValueError("each hypothesis requires a statement, experiment and valid conclusion")

def open_debugging_case(feedback: str) -> DebuggingCase:
    evidence=str(feedback or "").strip()
    from .reasoning import diagnose_validation_failure
    diagnosis=diagnose_validation_failure(evidence)
    return DebuggingCase(str(diagnosis.get("code","NO_EVIDENCE")),evidence[:12000],
        str(diagnosis.get("repair","Obtain concrete validator evidence before proposing a repair.")))


@dataclass(frozen=True)
class NativeEngineeringDraft:
    """Review-only output of the composed DW-native preparation path."""
    status: str
    task_spec: dict[str, Any]
    plan_order: tuple[str, ...]
    knowledge_context: KnowledgeContext | None
    target_path: str | None
    generated_source: str | None
    reason: str


def infer_python_ir(request: str) -> dict[str, Any] | None:
    """Translate a deliberately small, explicit bilingual request grammar into typed IR.

    Unsupported wording returns None; this is not a general natural-language parser.
    """
    text = " ".join(str(request or "").lower().split())
    explicit_name = re.search(r"\b(?:function|fungsi)\s+(?:named|bernama)\s+([a-z][a-z0-9_]*)\b", text)
    def make(name, args, body):
        return {"name": explicit_name.group(1) if explicit_name else name, "args": args, "body": body}
    left, right = {"name": "a"}, {"name": "b"}
    if re.search(r"\b(?:add|adds|adding|sum|sums|summed|jumlahkan|menjumlahkan|tambahkan|menambahkan)\b", text) and re.search(r"\b(?:two|2|dua)\s+(?:numbers?|angka|bilangan)\b", text):
        return make("add_numbers", ["a", "b"], [{"return": {"binop": {"op": "add", "left": left, "right": right}}}])
    if re.search(r"\b(?:subtract|subtracts|subtracting|kurangkan|mengurangi)\b", text) and re.search(r"\b(?:two|2|dua)\s+(?:numbers?|angka|bilangan)\b", text):
        return make("subtract_numbers", ["a", "b"], [{"return": {"binop": {"op": "sub", "left": left, "right": right}}}])
    if re.search(r"\b(?:multiply|multiplies|multiplying|kalikan|mengalikan)\b", text) and re.search(r"\b(?:two|2|dua)\s+(?:numbers?|angka|bilangan)\b", text):
        return make("multiply_numbers", ["a", "b"], [{"return": {"binop": {"op": "mul", "left": left, "right": right}}}])
    if re.search(r"\b(?:even|genap)\b", text) and re.search(r"\b(?:check|test|determine|cek|periksa|tentukan|whether|bilangan|number|integer)\b", text):
        return make("is_even", ["value"], [{"return": {"compare": {
            "op": "eq",
            "left": {"binop": {"op": "mod", "left": {"name": "value"}, "right": {"const": 2}}},
            "right": {"const": 0},
        }}}])
    if re.search(r"\b(?:odd|ganjil)\b", text) and re.search(r"\b(?:check|test|determine|cek|periksa|tentukan|whether|bilangan|number|integer)\b", text):
        return make("is_odd", ["value"], [{"return": {"compare": {
            "op": "ne",
            "left": {"binop": {"op": "mod", "left": {"name": "value"}, "right": {"const": 2}}},
            "right": {"const": 0},
        }}}])
    if re.search(r"\b(?:maximum|max|terbesar|tertinggi)\b", text) and re.search(r"\b(?:two|2|dua)\s+(?:numbers?|angka|bilangan)\b", text):
        return make("max_of_two", ["a", "b"], [{"return": {"call": {"function": "max", "args": [left, right]}}}])
    if re.search(r"\b(?:minimum|min|terkecil|terendah)\b", text) and re.search(r"\b(?:two|2|dua)\s+(?:numbers?|angka|bilangan)\b", text):
        return make("min_of_two", ["a", "b"], [{"return": {"call": {"function": "min", "args": [left, right]}}}])
    if re.search(r"\b(?:absolute|absolute value|nilai mutlak|nilai absolut)\b", text):
        return make("absolute_value", ["value"], [{"return": {"call": {"function": "abs", "args": [{"name": "value"}]}}}])
    if re.search(r"\b(?:sum|total|jumlah)\b", text) and re.search(r"\b(?:list|array|daftar)\b", text):
        return make("sum_values", ["values"], [{"return": {"call": {"function": "sum", "args": [{"name": "values"}]}}}])
    if re.search(r"\b(?:length|size|panjang|jumlah elemen)\b", text) and re.search(r"\b(?:list|array|daftar)\b", text):
        return make("count_items", ["values"], [{"return": {"call": {"function": "len", "args": [{"name": "values"}]}}}])
    if re.search(r"\b(?:increment|increments|increase|increases|naikkan|menaikkan|meningkatkan|tambahkan|menambahkan|tambah)\b", text):
        return make("increment", ["value"], [{"return": {"binop": {
            "op": "add", "left": {"name": "value"}, "right": {"const": 1},
        }}}])
    if re.search(r"\b(?:square|kuadrat|pangkat dua)\b", text):
        return make("square", ["value"], [{"return": {"binop": {
            "op": "mul", "left": {"name": "value"}, "right": {"name": "value"},
        }}}])
    return None


def prepare_native_engineering_draft(
    request: str,
    *,
    plan: EngineeringPlan | None = None,
    ir: dict[str, Any] | None = None,
    db_path=None,
    max_knowledge_chars: int = 5000,
) -> NativeEngineeringDraft:
    """Compose DW-native understanding → retrieval → planning → Python synthesis.

    This prepares a reviewable draft only. It never writes files, executes generated
    code, calls a model, or accesses the network. A narrow bilingual grammar can
    infer typed IR and a bounded default plan; unsupported wording is rejected.
    """
    enforce_native_mode()
    spec = parse_task_spec(request)
    if not spec.write_permission:
        return NativeEngineeringDraft(
            "blocked", spec.to_dict(), (), None, None, None,
            "No explicit implementation permission was detected.",
        )
    if spec.language != "python":
        return NativeEngineeringDraft(
            "unsupported", spec.to_dict(), (), None, None, None,
            "The current native synthesizer supports Python only.",
        )
    if len(spec.target_paths) != 1 or not spec.target_paths[0].lower().endswith(".py"):
        return NativeEngineeringDraft(
            "blocked", spec.to_dict(), (), None, None, None,
            "Exactly one repository-relative Python target path is required.",
        )
    requested_path = spec.target_paths[0]
    typed_ir = ir if ir is not None else infer_python_ir(request)
    if typed_ir is None:
        return NativeEngineeringDraft(
            "unsupported", spec.to_dict(), (), None, requested_path, None,
            "No deterministic natural-language-to-IR rule matched this request.",
        )
    if plan is None:
        plan = EngineeringPlan(
            request,
            (
                PlanStep("knowledge", "Retrieve bounded relevant knowledge",
                         expected_result="Relevant knowledge context is available."),
                PlanStep("synthesis", "Synthesize Python source",
                         depends_on=("knowledge",), target_paths=(requested_path,),
                         expected_result="Typed IR is compiled into Python source."),
                PlanStep("review", "Return source for human review",
                         depends_on=("synthesis",), target_paths=(requested_path,),
                         expected_result="A review-only source draft is returned."),
            ),
            acceptance_criteria=(
                "Generated Python source compiles.",
                "No repository file is modified by draft preparation.",
            ),
        )
    if not isinstance(plan, EngineeringPlan):
        raise TypeError("plan must be an EngineeringPlan")
    order = tuple(plan.validate())
    for step in plan.steps:
        if any(path != requested_path for path in step.target_paths):
            return NativeEngineeringDraft(
                "blocked", spec.to_dict(), order, None, requested_path, None,
                "The plan contains a target outside the user's explicitly named path.",
            )
    context = retrieve_knowledge_context(
        request, db_path=db_path, max_chars=max_knowledge_chars,
    )
    try:
        source = synthesize_python_function(typed_ir)
    except SynthesisError as exc:
        return NativeEngineeringDraft(
            "unsupported", spec.to_dict(), order, context, requested_path, None,
            f"The supplied typed IR is outside the supported synthesis subset: {exc}",
        )
    return NativeEngineeringDraft(
        "ready_for_review", spec.to_dict(), order, context, requested_path, source,
        "Generated source is a review-only draft; no file was changed and no code was executed.",
    )
