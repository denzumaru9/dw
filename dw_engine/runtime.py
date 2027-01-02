"""Composition root for DW's deterministic subsystems."""
from dataclasses import dataclass
import os
import subprocess
from pathlib import Path
from .autonomy import GateEvidence,next_state
from .contracts import Task
from .execution import execute_task_patches, is_dw_repository, dw_self_modification_paths
from .memory import EngineeringMemory,migrate_legacy_json
from .patches import FilePatch
from .planning import plan_tasks
from .repository import inspect_repository
from .toolchains import toolchains_as_dict
from .quality import run_quality_gate
from .recovery import classify_recovery
from .graph import build_repository_graph
from .identity import get_identity, record_identity
from .search import search_repository
from .media import MediaInput, MediaIntakeResult, MediaProcessingResult, multimodal_runtime_status, process_local_media_bytes, validate_media_input
from .health import build_local_health_report
from llm_provider import local_runtime_status
from .evolution import evaluate_release_gate, record_phase_evidence

@dataclass(frozen=True)
class RuntimeConfig:
    repository:Path
    memory_path:Path
    max_inventory_files:int=20000
    max_graph_files:int=5000

class Runtime:
    def __init__(self,config:RuntimeConfig):
        self.config=config
        self.memory=EngineeringMemory(config.memory_path)
        self.identity_fingerprint=record_identity(self.memory)
        self._brain=None
        self._task_ledger=None
        self._knowledge=None
        self._training=None
    @property
    def brain(self):
        """Lazily expose the Unified Brain as Runtime's control-plane facade."""
        if self._brain is None:
            from .brain import UnifiedBrain
            self._brain=UnifiedBrain(self)
        return self._brain
    def _knowledge_database_path(self) -> Path:
        """Resolve the configured knowledge path without opening or creating it."""
        configured_path = os.getenv("DW_KNOWLEDGE_DB")
        return (
            Path(configured_path).expanduser()
            if configured_path
            else self.config.memory_path.with_name("knowledge.sqlite3")
        )

    @property
    def knowledge(self):
        """Lazily expose owner-consented local knowledge storage."""
        if self._knowledge is None:
            from .knowledge import KnowledgeStore
            self._knowledge=KnowledgeStore(self._knowledge_database_path(),self.memory)
        return self._knowledge
    def remember(self,content:str,*,category:str,provenance:str,tags=(),owner_consented:bool=False,retention_days:int=90,source_id:str|None=None,source_version:str="1",confidence:float=0.5):
        return self.knowledge.remember(content,category=category,provenance=provenance,tags=tags,owner_consented=owner_consented,retention_days=retention_days,source_id=source_id,source_version=source_version,confidence=confidence)
    def recall(self,query:str,*,category:str|None=None,limit:int=10):
        return self.knowledge.search(query,category=category,limit=limit)
    def recall_relevant(self,query:str,*,category:str|None=None,limit:int=10):
        """Return bounded lexical relevance-ranked owner-consented knowledge."""
        return self.knowledge.search_relevant(query,category=category,limit=limit)
    def forget(self,item_id:str):
        """Physically remove an item from the knowledge database and journal metadata only."""
        return self.knowledge.delete(item_id)
    def export_knowledge(self,*,limit:int=1000):
        return self.knowledge.export(limit=limit)
    def prune_knowledge(self):
        return self.knowledge.prune_expired()
    @property
    def training(self):
        """Lazily expose the local-only native training lifecycle."""
        if self._training is None:
            from dw_training import NativeTrainingService
            self._training = NativeTrainingService(self.config.memory_path.with_name("dw-training"))
        return self._training

    @property
    def task_ledger(self):
        """Lazily expose the private durable task lifecycle ledger."""
        if self._task_ledger is None:
            from .task_ledger import TaskLedger
            self._task_ledger=TaskLedger(self.config.memory_path.with_name("task-ledger.sqlite3"))
        return self._task_ledger
    @property
    def identity(self):
        """Return a defensive copy of the canonical identity contract."""
        return get_identity()

    def describe_self(self):
        """Return DW's inspectable identity, architecture, capabilities and limits."""
        from .self_model import build_self_model
        return build_self_model(self, capabilities=self.brain.capabilities)
    def record_development(self,event:str,metadata:dict|None=None):
        """Append a bounded, non-secret development milestone to DW memory."""
        if not isinstance(event,str) or not event.strip() or len(event)>100:
            raise ValueError("Development event must be a non-empty label of at most 100 characters.")
        if metadata is None: metadata={}
        if not isinstance(metadata,dict): raise ValueError("Development metadata must be an object.")
        allowed={"component","summary","commit_sha","files","phase","status","task_id","risk"}
        safe={}
        for key,value in metadata.items():
            if key not in allowed: continue
            if isinstance(value,str): safe[key]=value[:300]
            elif isinstance(value,int) and not isinstance(value,bool): safe[key]=value
            elif isinstance(value,list): safe[key]=[str(item)[:160] for item in value[:30]]
        self.memory.append("dw_development_milestone",{
            "identity_id":self.identity["id"],"event":event.strip(),"metadata":safe
        })
        return {"event":event.strip(),"identity_fingerprint":self.identity_fingerprint}
    def discover(self):
        inv=inspect_repository(self.config.repository,max_files=self.config.max_inventory_files)
        graph=build_repository_graph(self.config.repository,max_files=self.config.max_graph_files)
        toolchains=toolchains_as_dict(self.config.repository)
        graph_data=graph.to_dict()
        self.memory.append("repository_inventory",{
            "file_count":len(inv.files),"languages":inv.languages,
            "truncated":inv.truncated,"toolchains":toolchains,
            "graph_nodes":len(graph.nodes),"graph_edges":len(graph.edges),
            "graph_truncated":graph.truncated,
        })
        return {"inventory":inv,"toolchains":toolchains,"graph":graph_data}
    def record_release_phase_evidence(self, **evidence):
        return record_phase_evidence(self.memory, **evidence)
    def evaluate_release_gate(self, *, expected_commit_sha: str):
        return evaluate_release_gate(self.memory, expected_commit_sha=expected_commit_sha)
    def health_report(self):
        return build_local_health_report(
            self.config.repository,
            self.memory,
            inference_status=local_runtime_status(),
            state_paths=(
                self.config.memory_path,
                self._knowledge_database_path(),
                self.config.memory_path.with_name("task-ledger.sqlite3"),
            ),
            capability_health=self.brain.orchestrator.health_report(),
            task_ledger_path=self.config.memory_path.with_name("task-ledger.sqlite3"),
            media_status=multimodal_runtime_status(),
        )
    def prepare_native_engineering(self, request: str, original_content: str, *, expected_source_commit_sha: str, expected_base_sha256: str, task_id: str | None = None, **options):
        """Prepare a proposal and link its immutable summary to local journal/ledger.

        The ledger remains queued until an independently authorized execution and
        validation lifecycle exists; proposal generation is never marked complete.
        """
        import hashlib
        import json
        from .native_pipeline import prepare_native_engineering_pipeline

        learning_result = self.brain.orchestrator.invoke(
            "engineering_memory", "get_verified_learning_context",
            limit=12, max_chars=3000,
        )
        if not learning_result.success:
            raise RuntimeError("Verified learning context could not be retrieved through Brain.")
        verified_learning_context = str(learning_result.output or "")
        learning_context_sha256 = hashlib.sha256(
            verified_learning_context.encode("utf-8")
        ).hexdigest()
        report = prepare_native_engineering_pipeline(
            request, original_content,
            expected_source_commit_sha=expected_source_commit_sha,
            expected_base_sha256=expected_base_sha256,
            db_path=self._knowledge_database_path(),
            verified_learning_context=verified_learning_context,
            **options,
        )
        payload = report.to_dict()
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        report_sha256 = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        ledger_record = None
        if report.draft.status == "ready_for_review":
            stable_task_id = task_id or "engineering-" + hashlib.sha256(
                (expected_source_commit_sha + "\\n" + request).encode("utf-8")
            ).hexdigest()[:24]
            idempotency_key = hashlib.sha256(
                (stable_task_id + "\\n" + expected_source_commit_sha + "\\n" + expected_base_sha256).encode("utf-8")
            ).hexdigest()
            ledger_record = self.task_ledger.register(
                stable_task_id, idempotency_key, risk="normal",
                approval_required=False, max_attempts=1,
            )
        self.memory.append("native_engineering_pipeline_prepared", {
            "task_id": ledger_record["task_id"] if ledger_record else (task_id or ""),
            "ledger_status": ledger_record["status"] if ledger_record else "not_registered",
            "pipeline_status": report.status,
            "stages": {name: state for name, state in report.stages},
            "source_commit_sha": expected_source_commit_sha,
            "report_sha256": report_sha256,
            "learning_context_sha256": learning_context_sha256,
            "learning_context_records": len([line for line in verified_learning_context.splitlines() if line.strip()]),
            "proposal_only": True,
            "learning_promoted": False,
        })
        payload["continuity"] = {
            "task_ledger": ledger_record,
            "journal_event": "native_engineering_pipeline_prepared",
            "report_sha256": report_sha256,
            "completion_claimed": False,
            "reason": "A proposal is not an executed and validated task.",
        }
        return payload

    def run_native_debug_experiment(self, task_id: str, source_commit_sha: str, command, workspace: Path, evidence_directory: Path, *, limits=None):
        """Run one explicitly requested experiment through the fail-closed OS sandbox."""
        from .native_experiments import run_debug_experiment
        return run_debug_experiment(
            task_id, source_commit_sha, command, workspace, evidence_directory,
            limits=limits,
        )

    def integration_report(self):
        """Audit repository component coverage and actual Unified Brain bindings."""
        from .integration import audit_repository_integration
        brain = self.brain
        return audit_repository_integration(self.config.repository, capability_health=brain.orchestrator.health_report())

    def inspect_codebase(self):
        """Run DW's offline, read-only coding and architecture inspection engines."""
        from dataclasses import asdict
        from local_coding_engine import repository_index, analyze_python
        from .architecture_analysis import analyze_python_architecture
        from .sql_migration_review import review_migration_directory

        root = self.config.repository.resolve(strict=True)
        migrations = root / "services" / "dw-memory-service" / "migrations"
        return {
            "schema": 1,
            "mode": "offline_deterministic",
            "index": repository_index(root),
            "findings": [asdict(item) for item in analyze_python(root)],
            "architecture": analyze_python_architecture(root),
            "postgres_migration_review": (
                review_migration_directory(migrations) if migrations.is_dir() else None
            ),
            "external_network_used": False,
            "source_mutated": False,
        }

    def run_coding_validators(self):
        """Run only the coding engine's fixed, repository-declared validator set."""
        from dataclasses import asdict
        from local_coding_engine import run_validators

        results = run_validators(self.config.repository.resolve(strict=True))
        serialized = [asdict(item) for item in results]
        return {
            "passed": bool(serialized) and all(item["status"] == "PASS" for item in serialized),
            "validators": serialized,
            "commands_caller_supplied": False,
        }

    def validate_media(self,item:MediaInput)->MediaIntakeResult:
        return validate_media_input(item)
    def process_media(self,item:MediaInput,content:bytes)->MediaProcessingResult:
        return process_local_media_bytes(item,content)
    def search_code(self,query:str,*,path_prefix:str|None=None,limit:int=50):
        return search_repository(self.config.repository,query,path_prefix=path_prefix,max_results=limit)

    def read_public_github(self, repository: str, *, path: str | None = None, ref: str = "HEAD"):
        """Read public GitHub repository metadata or one bounded UTF-8 file."""
        from .github_public import read_public_github
        return read_public_github(repository, path=path, ref=ref)

    def search_public_information(self, query: str, *, limit: int = 3):
        """Use only the authenticated DW research gateway; never arbitrary URLs."""
        from .networking import search_public_information
        return search_public_information(query, limit=limit)

    def read_public_source(self, url: str):
        """Read one bounded public source through the authenticated research gateway."""
        from .networking import read_public_source
        return read_public_source(url)

    def networking_status(self):
        from .networking import networking_status
        return networking_status()

    def conversation_feedback_context(self):
        from .networking import conversation_feedback_context
        return conversation_feedback_context()

    def record_conversation_feedback(self, message_id: int, rating: str, response_sha256: str, response_chars: int):
        from .networking import record_conversation_feedback
        return record_conversation_feedback(message_id, rating, response_sha256, response_chars)
    def analyze_problem(self, requirements, *, completed: set[str] | None = None):
        """Run deterministic analysis over explicitly structured requirements."""
        from .problem_analysis import analyze_problem
        return analyze_problem(requirements, completed=completed)

    def analyze_problem_text(self, requirements, statements):
        """Extract only explicitly phrased relations from bounded natural-language statements."""
        from .problem_analysis import analyze_problem_text
        return analyze_problem_text(requirements, statements)

    def plan(self,tasks:list[Task],completed:set[str]|None=None):
        ordered=plan_tasks(tasks,completed)
        self.memory.append("task_plan",{"task_ids":[t.id for t in ordered]})
        return ordered
    def execute(self,task:Task,patches:list[FilePatch],*,high_risk_authorized:bool=False,self_modification_authorized:bool=False,security_scope_authorized:bool=False):
        paths=execute_task_patches(self.config.repository,task,patches,high_risk_authorized=high_risk_authorized,self_modification_authorized=self_modification_authorized,security_scope_authorized=security_scope_authorized)
        self.memory.append("task_execution",{"task_id":task.id,"changed_paths":paths,"risk":task.risk})
        self.record_development("task_execution",{"task_id":task.id,"files":paths,"risk":task.risk,"component":"runtime_executor"})
        return paths
    def quality(self,changed_paths:list[str]):
        result=run_quality_gate(self.config.repository,changed_paths)
        self.memory.append("quality_gate",result)
        return result
    def execute_request(
        self,
        request: str,
        tasks: list[Task],
        patches_by_task: dict[str, list[FilePatch]],
        *,
        completed: set[str] | None = None,
        high_risk_authorized: bool = False,
        self_modification_authorized: bool = False,
        security_scope_authorized: bool = False,
    ) -> dict:
        """Run one bounded request through planning, TaskLedger, executor, validation, and evidence.

        The TaskLedger is authoritative for task lifecycle. Existing running or
        terminal records are never replayed by this method; retries require an
        explicit later lifecycle decision. Existing executor policy remains the
        authority for repository, path, risk, and SHA-256 checks.
        """
        import hashlib
        import json

        if not isinstance(request, str) or not request.strip():
            raise ValueError("Request must be a non-empty string.")
        if not isinstance(patches_by_task, dict):
            raise ValueError("patches_by_task must be a task-ID mapping.")
        if any(not isinstance(task, Task) for task in tasks):
            raise TypeError("Every planned item must be a Task.")

        task_ids = {task.id for task in tasks}
        if len(task_ids) != len(tasks):
            raise ValueError("Task IDs must be unique within a request.")
        unknown_patch_tasks = set(patches_by_task) - task_ids
        if unknown_patch_tasks:
            raise ValueError(
                "Patch mapping contains unknown task IDs: "
                + ", ".join(sorted(str(item) for item in unknown_patch_tasks))
            )
        for task_id, patches in patches_by_task.items():
            if not isinstance(task_id, str) or not isinstance(patches, (list, tuple)):
                raise ValueError("Each task patch entry must be a list or tuple.")
            if any(not isinstance(patch, FilePatch) for patch in patches):
                raise ValueError("Every patch entry must be a FilePatch.")

        request_digest = hashlib.sha256(request.strip().encode("utf-8")).hexdigest()
        self.save_context_checkpoint(
            lifecycle_status="request_dispatched",
            request_sha256=request_digest,
            request_chars=len(request.strip()),
            task_id=tasks[0].id if tasks else None,
            validation={"status": "pending"},
        )
        ordered = self.plan(tasks, completed)
        ledger = self.task_ledger
        execution_nodes = []
        changed_paths = []
        active_tasks = []
        failure = None

        for task in ordered:
            task_patches = list(patches_by_task.get(task.id, ()))
            idempotency_payload = {
                "task_id": task.id,
                "request": request.strip(),
                "risk": task.risk,
                "allowed_paths": list(task.allowed_paths),
                "patches": [
                    {
                        "path": patch.path,
                        "expected_sha256": patch.expected_sha256,
                        "content_sha256": hashlib.sha256(
                            patch.content.encode("utf-8")
                        ).hexdigest(),
                    }
                    for patch in task_patches
                ],
            }
            idempotency_key = hashlib.sha256(
                json.dumps(
                    idempotency_payload, sort_keys=True, separators=(",", ":")
                ).encode("utf-8")
            ).hexdigest()
            record = ledger.register(
                task.id,
                idempotency_key,
                risk=task.risk,
                approval_required=False,
                max_attempts=1,
            )

            if record["status"] == "completed":
                execution_nodes.append({
                    "task_id": task.id,
                    "status": "already_completed",
                    "changed_paths": [],
                    "ledger_status": record["status"],
                    "evidence_ref": record["evidence_ref"],
                })
                continue
            if record["status"] != "queued":
                execution_nodes.append({
                    "task_id": task.id,
                    "status": "not_started",
                    "changed_paths": [],
                    "ledger_status": record["status"],
                    "skip_reason": "task_ledger_not_queued",
                })
                if record["status"] in {"running", "needs_input", "failed", "blocked", "cancelled"}:
                    failure = failure or {
                        "task_id": task.id,
                        "error_kind": record.get("last_error_kind") or record["status"],
                    }
                continue
            if failure is not None:
                execution_nodes.append({
                    "task_id": task.id,
                    "status": "deferred",
                    "changed_paths": [],
                    "ledger_status": "queued",
                    "skip_reason": "prior_task_not_completed",
                })
                continue
            if not task_patches:
                cancelled = ledger.cancel(task.id)
                execution_nodes.append({
                    "task_id": task.id,
                    "status": "skipped",
                    "changed_paths": [],
                    "ledger_status": cancelled["status"],
                    "skip_reason": "no_patches",
                })
                failure = {
                    "task_id": task.id,
                    "error_kind": "no_patches",
                    "ledger_status": cancelled["status"],
                }
                continue

            started = ledger.start(task.id)
            if started["status"] != "running":
                execution_nodes.append({
                    "task_id": task.id,
                    "status": "not_started",
                    "changed_paths": [],
                    "ledger_status": started["status"],
                    "skip_reason": started.get("last_error_kind") or "ledger_start_denied",
                })
                failure = {
                    "task_id": task.id,
                    "error_kind": started.get("last_error_kind") or started["status"],
                }
                self.recover(
                    failure_kind="authorization",
                    attempts=0,
                    risk=task.risk,
                    validation_failed=False,
                )
                continue

            try:
                if is_dw_repository(self.config.repository):
                    owner_paths = dw_self_modification_paths()
                    allowed, reason = self.brain.policy.authorize(
                        "write_worker_repository",
                        target_repository=self.brain.policy.repository_id,
                        target_paths=tuple(owner_paths),
                        risk=task.risk,
                    )
                    if not self_modification_authorized or not allowed:
                        raise PermissionError(
                            reason if not allowed else
                            "DW self-modification flag was not explicitly enabled."
                        )
                paths = self.execute(
                    task,
                    task_patches,
                    high_risk_authorized=high_risk_authorized,
                    self_modification_authorized=self_modification_authorized,
                    security_scope_authorized=security_scope_authorized,
                )
            except Exception as exc:
                error_kind = "execution_error"
                failed = ledger.fail(task.id, error_kind)
                failure = {
                    "task_id": task.id,
                    "error_kind": type(exc).__name__,
                    "ledger_status": failed["status"],
                }
                execution_nodes.append({
                    "task_id": task.id,
                    "status": "failed",
                    "changed_paths": [],
                    "error_kind": type(exc).__name__,
                    "ledger_status": failed["status"],
                })
                self.recover(
                    failure_kind=error_kind,
                    attempts=failed["attempts"],
                    risk=task.risk,
                )
                continue

            for path in paths:
                if path not in changed_paths:
                    changed_paths.append(path)
            active_tasks.append((task, list(paths)))
            execution_nodes.append({
                "task_id": task.id,
                "status": "executed",
                "changed_paths": list(paths),
                "ledger_status": "running",
            })

        if changed_paths:
            try:
                quality = self.quality(changed_paths)
            except Exception as exc:
                quality = {
                    "passed": False,
                    "status": "error",
                    "changed_paths": list(changed_paths),
                    "findings": [{
                        "rule": "quality-gate-execution",
                        "severity": "blocker",
                        "detail": type(exc).__name__,
                    }],
                }
        else:
            quality = {
                "passed": True,
                "status": "no_changes",
                "changed_paths": [],
                "findings": [],
            }
        quality_passed = quality.get("passed") is True

        for task, task_paths in active_tasks:
            task_evidence = {
                "task_id": task.id,
                "request_sha256": hashlib.sha256(
                    request.strip().encode("utf-8")
                ).hexdigest(),
                "changed_paths": task_paths,
                "quality_passed": quality_passed,
                "quality_findings": quality.get("findings", []),
            }
            evidence_hash = self.memory.append(
                "task_execution_evidence", task_evidence
            )
            if quality_passed:
                completed_record = ledger.complete(
                    task.id, "sha256:" + evidence_hash
                )
                next_status = completed_record["status"]
            else:
                failed_record = ledger.fail(task.id, "validation_error")
                next_status = failed_record["status"]
            for node in execution_nodes:
                if node["task_id"] == task.id:
                    node["ledger_status"] = next_status
                    node["evidence_ref"] = "sha256:" + evidence_hash
                    if not quality_passed:
                        node["status"] = "validation_failed"

        if changed_paths and not quality_passed:
            self.recover(
                failure_kind="validation_error",
                attempts=1,
                risk="normal",
                validation_failed=True,
            )
            failure = failure or {
                "error_kind": "validation_error",
                "ledger_status": "blocked",
            }

        brain_observations = []
        for task in ordered:
            authoritative_record = ledger.get(task.id)
            authoritative_status = (
                authoritative_record.get("status")
                if isinstance(authoritative_record, dict) else None
            )
            try:
                brain_result = self.brain.invoke(
                    "task_lifecycle", "get_task", task_id=task.id
                )
                handler_success = bool(getattr(brain_result, "success", False))
                output = getattr(brain_result, "output", None)
                observed_status = (
                    output.get("status")
                    if handler_success and isinstance(output, dict) else None
                )
            except Exception:
                handler_success = False
                observed_status = None
            matches_authoritative = (
                handler_success
                and isinstance(authoritative_status, str)
                and observed_status == authoritative_status
            )
            brain_observations.append({
                "task_id": task.id,
                "handler_success": handler_success,
                "observed_ledger_status": observed_status,
                "authoritative_ledger_status": authoritative_status,
                "matches_authoritative_ledger": matches_authoritative,
            })

        successful_brain_observations = sum(
            1 for item in brain_observations
            if item["handler_success"] and item["matches_authoritative_ledger"]
        )
        if successful_brain_observations != len(ordered) and failure is None:
            failed_observation = next(
                item for item in brain_observations
                if not (item["handler_success"] and item["matches_authoritative_ledger"])
            )
            failure = {
                "task_id": failed_observation["task_id"],
                "error_kind": "brain_observation_failed",
            }

        evidence = {
            "total_changed_paths": len(changed_paths),
            "brain_invocations": len(brain_observations),
            "brain_successful_observations": successful_brain_observations,
            "quality_passed": quality_passed,
            "completed_tasks": sum(
                1 for node in execution_nodes
                if node.get("ledger_status") == "completed"
            ),
            "failed_tasks": sum(
                1 for node in execution_nodes
                if node.get("ledger_status") in {"failed", "blocked"}
            ),
            "deferred_tasks": sum(
                1 for node in execution_nodes
                if node.get("status") == "deferred"
            ),
        }
        execution_graph = {
            "request": request.strip(),
            "planned_task_ids": [task.id for task in ordered],
            "execution_nodes": execution_nodes,
            "brain_observations": brain_observations,
            "quality": quality,
            "evidence": evidence,
            "failure": failure,
        }
        self.memory.append("execution_graph", execution_graph)
        try:
            self.save_context_checkpoint(
                lifecycle_status="request_completed" if failure is None and quality_passed else "request_blocked",
                request_sha256=request_digest,
                request_chars=len(request.strip()),
                task_id=tasks[0].id if tasks else None,
                validation={
                    "status": "passed" if failure is None and quality_passed else "failed",
                    "passed": quality_passed,
                    "quality_passed": quality_passed,
                    "changed_paths": changed_paths,
                    "failure_kind": failure.get("error_kind") if isinstance(failure, dict) else None,
                },
            )
        except Exception as checkpoint_error:
            execution_graph["checkpoint_error"] = type(checkpoint_error).__name__
            self.memory.append("context_checkpoint_write_failed", {
                "lifecycle_status": execution_graph.get("failure") and "request_blocked" or "request_completed",
                "error_kind": type(checkpoint_error).__name__,
            })
        return execution_graph

    def migrate_memory(self,legacy_path:Path):
        result=migrate_legacy_json(self.memory,legacy_path)
        self.memory.append("memory_migration_result",result)
        return result
    def _context_live_repository_state(self):
        """Read only the Git and roadmap facts needed to reconcile a checkpoint."""
        import json

        root = self.config.repository.resolve(strict=True)

        def git_value(*arguments):
            try:
                result = subprocess.run(
                    ["git", *arguments], cwd=root, capture_output=True,
                    text=True, check=False, timeout=5,
                )
            except (OSError, subprocess.SubprocessError):
                return None
            return result.stdout.strip() if result.returncode == 0 else None

        branch = git_value("branch", "--show-current") or None
        commit = git_value("rev-parse", "HEAD")
        status = git_value("status", "--porcelain", "--untracked-files=all")
        clean = (not status) if status is not None else None
        roadmap = {}
        roadmap_path = root / "roadmap_execution.json"
        if roadmap_path.is_file() and not roadmap_path.is_symlink():
            try:
                candidate = json.loads(roadmap_path.read_text(encoding="utf-8"))
                if isinstance(candidate, dict):
                    roadmap = candidate
            except (OSError, ValueError):
                roadmap = {}
        active_phase = roadmap.get("active_phase")
        if isinstance(active_phase, bool) or not isinstance(active_phase, int):
            active_phase = None
        accepted = roadmap.get("accepted_phases", [])
        accepted = sorted({
            item for item in accepted
            if isinstance(item, int) and not isinstance(item, bool) and item >= 0
        }) if isinstance(accepted, list) else []
        return {
            "branch": branch,
            "commit": commit,
            "working_tree_clean": clean,
            "active_phase": active_phase,
            "accepted_phases": accepted,
            "roadmap_status": roadmap.get("roadmap_status") if isinstance(roadmap.get("roadmap_status"), str) else None,
        }

    def recover_context_checkpoint(self):
        """Compare the durable checkpoint with freshly observed Git and roadmap state."""
        from .context_recovery import recover_checkpoint

        live = self._context_live_repository_state()
        try:
            return recover_checkpoint(
                self.config.repository,
                current_git_commit=live["commit"],
                current_active_phase=live["active_phase"],
                current_git_branch=live["branch"],
                current_working_tree_clean=live["working_tree_clean"],
            )
        except FileNotFoundError:
            return None

    def save_context_checkpoint(
        self,
        *,
        lifecycle_status: str,
        request_sha256: str | None = None,
        request_chars: int | None = None,
        task_id: str | None = None,
        validation: dict | None = None,
        unknowns=(),
    ):
        """Persist an evidence-bounded checkpoint without storing raw prompts or credentials."""
        import re
        from .context_recovery import save_checkpoint

        root = self.config.repository.resolve(strict=True)
        live = self._context_live_repository_state()
        records = self.task_ledger.list(limit=500)
        task_summaries = [
            {"task_id": item["task_id"], "status": item["status"]}
            for item in records
        ]
        next_tasks = [
            item for item in task_summaries
            if item["status"] in {"queued", "failed", "blocked", "needs_input", "running"}
        ][:100]
        validation_summary = {"status": "not_run"}
        if isinstance(validation, dict):
            for key in ("status", "passed", "quality_passed", "evidence_ref", "failure_kind"):
                value = validation.get(key)
                if isinstance(value, (str, bool)) and (not isinstance(value, str) or len(value) <= 300):
                    validation_summary[key] = value
            changed_paths = validation.get("changed_paths")
            if isinstance(changed_paths, list):
                validation_summary["changed_paths"] = [
                    item for item in changed_paths[:100]
                    if isinstance(item, str) and len(item) <= 300 and not item.startswith("/")
                    and ".." not in Path(item).parts
                ]
        if request_sha256 is not None and not re.fullmatch(r"[0-9a-f]{64}", request_sha256):
            raise ValueError("request_sha256 must be a lowercase SHA-256 digest.")
        if request_chars is not None and (
            isinstance(request_chars, bool) or not isinstance(request_chars, int)
            or not 0 <= request_chars <= 4000
        ):
            raise ValueError("request_chars must be between 0 and 4000.")
        missing = []
        if live["commit"] is None:
            missing.append("Git HEAD could not be verified.")
        if live["active_phase"] is None:
            missing.append("Active roadmap phase could not be verified.")
        if live["working_tree_clean"] is None:
            missing.append("Git working-tree state could not be verified.")
        if not (root / "roadmap_execution.json").is_file():
            missing.append("roadmap_execution.json is unavailable.")
        missing.extend(str(item)[:300] for item in list(unknowns)[:30] if isinstance(item, str))
        state = {
            "project": {
                "name": root.name,
                "repository_type": "dw" if root.name == "dw" else "local_repository",
            },
            "goal": {
                "request_sha256": request_sha256,
                "request_chars": request_chars,
                "raw_request_stored": False,
            },
            "roadmap": {
                "active_phase": live["active_phase"],
                "accepted_phases": live["accepted_phases"],
                "status": live["roadmap_status"],
                "source": "roadmap_execution.json",
            },
            "implementation": {
                "status": str(lifecycle_status)[:80],
                "task_id": task_id if isinstance(task_id, str) else None,
                "tasks": task_summaries,
            },
            "integration": {
                "checkpoint_writer": "Runtime",
                "recovery_api": "dw_engine.context_recovery",
                "runtime_lifecycle_hook": True,
            },
            "git": {
                "branch": live["branch"],
                "commit": live["commit"],
                "working_tree_clean": live["working_tree_clean"],
            },
            "validation": validation_summary,
            "decisions": [],
            "permissions": {
                "authority": "Existing UnifiedBrain AuthorityPolicy and runtime execution guards.",
                "checkpoint_is_authorization": False,
            },
            "next_tasks": next_tasks,
            "unknowns": list(dict.fromkeys(missing)),
        }
        saved = save_checkpoint(root, state)
        return {
            "path": ".dw/context/checkpoint.json",
            "schema_version": saved["schema_version"],
            "lifecycle_status": str(lifecycle_status)[:80],
            "commit": live["commit"],
            "active_phase": live["active_phase"],
            "archived_previous": (root / ".dw" / "context" / "archive").is_dir(),
        }

    def recover_interrupted_tasks(self, *, stale_after_seconds:int=900):
        """Reconcile checkpoint drift and stale leases; never auto-replay interrupted tasks."""
        checkpoint = self.recover_context_checkpoint()
        mismatches = list(checkpoint.mismatches) if checkpoint is not None else []
        if checkpoint is None:
            unknowns = ["No previous context checkpoint existed; startup state is reconstructed from live repository and ledger."]
        else:
            unknowns = []
        if mismatches:
            self.memory.append("context_recovery_drift_detected", {
                "mismatches": mismatches,
                "safe_to_resume": False,
                "action": "reconcile_from_live_repository_and_task_ledger",
            })
            unknowns.append("Previous checkpoint drift was detected and reconciled from live repository state.")
        recovered = self.task_ledger.recover_stale_running(stale_after_seconds=stale_after_seconds)
        if recovered:
            self.memory.append("interrupted_tasks_recovered", {
                "count":len(recovered),
                "task_ids":[item["task_id"] for item in recovered[:100]],
                "statuses":[item["status"] for item in recovered[:100]],
            })
        self.save_context_checkpoint(
            lifecycle_status="startup_reconciled",
            validation={"status": "not_run"},
            unknowns=unknowns,
        )
        return recovered
    def recover(self,*,failure_kind:str,attempts:int,risk:str,validation_failed:bool=False):
        decision=classify_recovery(failure_kind=failure_kind,attempts=attempts,risk=risk,validation_failed=validation_failed)
        result={"action":decision.action,"reason":decision.reason,"retry_allowed":decision.retry_allowed,"owner_input_required":decision.owner_input_required}
        self.memory.append("recovery_decision",result)
        return result
    def transition(self,state:str,evidence:GateEvidence,*,risk:str="normal"):
        result=next_state(state,evidence,risk=risk)
        self.memory.append("state_transition",{"from":state,"to":result,"risk":risk})
        return result
