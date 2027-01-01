"""Unified Brain: policy-governed coordination of DW specialist capabilities."""
from __future__ import annotations

from dataclasses import asdict
import json
import re
from typing import Callable, Iterable

from ..autonomy import GateEvidence
from ..contracts import Task
from ..runtime import Runtime
from .contracts import BrainDecision, BrainStatus, CapabilityDescriptor, DecisionAction, EvidenceRecord, Objective
from .governance import AuthorityPolicy
from .objectives import ObjectiveEngine
from .lifecycle import ObjectiveLifecycle, objective_fingerprint
from .orchestration import CapabilityOrchestrator, CapabilityResult
from .registry import CapabilityRegistry
from ..review import verify_review_coverage
from ..github import build_pull_request_plan
from ..native_engine import BenchmarkSuite
from ..native_learning import create_learning_candidates, evaluate_capability_runs
from ..conversation import ConversationEngine
from ..domain_knowledge import retrieve_domain_knowledge
from ..problem_analysis import ProblemRequirement
from ..reasoning import diagnose_validation_failure, structure_validation_feedback, engineering_reasoning_protocol
from ..algorithm_verification import verify_algorithm
from ..architecture_analysis import analyze_python_architecture
from ..market_analysis import analyze_historical_prices
from ..mechanical_calculations import calculate_mechanical
from ..sql_migration_review import review_postgres_migration, review_migration_directory
from ..knowledge_retrieval import retrieve_technical_knowledge
from ..intent import classify_task_intent, understand_request
from ..clarification import normalize_request
from ..code_extraction import extract_code
from ..impact import analyze_change_impact
import hashlib
from llm_provider import inference_runtime_status
from ..networking import networking_status
from ..research_agent import InternalResearchAgent
from ..research_verifier import verify_research_claims
from .state import GlobalStateReconciler, create_checkpoint, restore_checkpoint
from .self_development import assess_self_development_request
from .generative import BrainGenerativeEngineering



def _format_self_model_answer(model: dict) -> str:
    """Render identity and capability facts from DW's canonical runtime self-model."""
    identity = model.get("identity")
    architecture = model.get("architecture")
    capabilities = model.get("capabilities")
    limits = model.get("known_limits")
    if not isinstance(identity, dict) or not isinstance(architecture, dict) or not isinstance(capabilities, dict):
        raise ValueError("DW self-model contract is incomplete.")

    def describe(entries, maximum=8):
        if not isinstance(entries, list):
            return "- Tidak tersedia dalam registry."
        lines = []
        for item in entries[:maximum]:
            if not isinstance(item, dict):
                continue
            name = item.get("capability")
            operations = item.get("operations")
            if not isinstance(name, str) or not name:
                continue
            operation_names = [value for value in operations if isinstance(value, str)] if isinstance(operations, list) else []
            lines.append("- " + name + (": " + ", ".join(operation_names[:6]) if operation_names else ""))
        return "\n".join(lines) if lines else "- Tidak ada capability yang terdaftar."

    identity_name = str(identity.get("name") or "DW")
    full_name = str(identity.get("full_name") or "nama lengkap tidak tercatat")
    purpose = str(identity.get("purpose") or "Tujuan belum tercantum dalam kontrak identitas.")
    parent = str(identity.get("parent_system") or "tidak dinyatakan")
    relationship = identity.get("relationship")
    relationship_note = relationship.get("dw") if isinstance(relationship, dict) else None
    architecture_lines = []
    for key, label in (
        ("runtime", "Runtime"), ("coordinator", "Koordinator"),
        ("memory", "Memori"), ("task_state", "Status tugas"),
        ("inference_policy", "Kebijakan inference"),
    ):
        value = architecture.get(key)
        if isinstance(value, str) and value:
            architecture_lines.append(f"- {label}: {value}")
    limit_lines = [f"- {item}" for item in limits[:8] if isinstance(item, str)] if isinstance(limits, list) else []
    return "\n".join((
        f"**Identitas**\n{identity_name} adalah {full_name}. Program induk/koordinator: {parent}.",
        str(relationship_note) if isinstance(relationship_note, str) and relationship_note else "",
        f"**Tujuan**\n{purpose}",
        "**Arsitektur**\n" + ("\n".join(architecture_lines) or "- Rincian arsitektur belum tersedia."),
        "**Kemampuan DW-native (terdaftar)**\n" + describe(capabilities.get("dw_native")),
        "**Kemampuan model-assisted**\n" + describe(capabilities.get("model_assisted"), maximum=5),
        "**Batasan dan hal yang belum terbukti**\n" + ("\n".join(limit_lines) or "- Belum ada batasan yang tercatat."),
        "Catatan: daftar capability menunjukkan kontrak yang terdaftar; bukan jaminan bahwa setiap operasi aktif atau berhasil pada semua runtime.",
    ))

class UnifiedBrain:
    """Central control-plane facade; execution remains behind explicit trusted adapters."""

    def __init__(
        self,
        runtime: Runtime,
        registry: CapabilityRegistry | None = None,
        policy: AuthorityPolicy | None = None,
        *,
        evidence_verifier: Callable[[EvidenceRecord], bool] | None = None,
    ) -> None:
        self.runtime = runtime
        self.generative = BrainGenerativeEngineering()
        self.registry = registry or self._default_registry()
        self.policy = policy or AuthorityPolicy.from_environment(repository_id="denzumaru9/dw")
        self.orchestrator = CapabilityOrchestrator(self.registry, self.policy)
        # ObjectiveEngine is the sole objective definition/state owner. The
        # lifecycle adapter below persists operations against this same instance.
        self.objectives = ObjectiveEngine(evidence_verifier=evidence_verifier)
        self.status = BrainStatus.IDLE
        self._last_observation: dict | None = None
        self._last_decision: BrainDecision | None = None
        self.state_reconciler = GlobalStateReconciler()
        self._reconciled_state: dict | None = None
        # Restore the Brain checkpoint before replaying objective lifecycle events.
        self.restore_checkpoint()
        self.objective_lifecycle = ObjectiveLifecycle(
            runtime.memory,
            engine=self.objectives,
            authorize=lambda operation, risk: self.policy.authorize("execute_objective", risk=risk)[0],
        )
        self._bind_runtime_capabilities()

    def _bind_runtime_capabilities(self) -> None:
        """Bind trusted deterministic Runtime adapters; never bind model or patch writers."""
        bindings = {
            ("repository_intelligence", "discover_repository"): lambda changed_paths=None, max_results=500: self._discover_repository(
                changed_paths=changed_paths, max_results=max_results,
            ),
            ("operations_readiness", "get_local_health"): lambda: self.runtime.health_report(),
            ("mechanical_engineering", "analyze_problem"): lambda calculation, **values: calculate_mechanical(calculation, **values),
            ("historical_market_analysis", "analyze_problem"): lambda rows, close_key="close", window=5: analyze_historical_prices(rows, close_key=close_key, window=window),
            ("continuous_evolution", "evaluate_release_gate"): lambda expected_commit_sha: self.runtime.evaluate_release_gate(expected_commit_sha=expected_commit_sha),
            ("media_processing", "validate_media_input"): lambda item: self.runtime.validate_media(item),
            ("media_processing", "process_local_media_bytes"): lambda item, content: self.runtime.process_media(item, content),
            ("knowledge_memory", "remember_knowledge"): lambda content, category, provenance, owner_consented=False, tags=(), retention_days=90, source_id=None, source_version="1", confidence=0.5: self.runtime.remember(
                content, category=category, provenance=provenance, owner_consented=owner_consented,
                tags=tags, retention_days=retention_days, source_id=source_id,
                source_version=source_version, confidence=confidence,
            ),
            ("knowledge_memory", "recall_knowledge"): lambda query, category=None, limit=10: self.runtime.recall(
                query, category=category, limit=limit,
            ),
            ("knowledge_memory", "recall_relevant_knowledge"): lambda query, category=None, limit=10: self.runtime.recall_relevant(
                query, category=category, limit=limit,
            ),
            ("knowledge_memory", "forget_knowledge"): lambda item_id: self.runtime.forget(item_id),
            ("knowledge_memory", "prune_knowledge"): lambda: self.runtime.prune_knowledge(),
            ("task_lifecycle", "register_task"): lambda task_id, idempotency_key, risk="normal", approval_required=False, max_attempts=2: self.runtime.task_ledger.register(task_id, idempotency_key, risk=risk, approval_required=approval_required, max_attempts=max_attempts),
            ("task_lifecycle", "start_task"): lambda task_id, approval_ref=None: self.runtime.task_ledger.start(task_id, approval_ref=approval_ref),
            ("task_lifecycle", "complete_task"): lambda task_id, evidence_ref: self.runtime.task_ledger.complete(task_id, evidence_ref),
            ("task_lifecycle", "fail_task"): lambda task_id, error_kind: self.runtime.task_ledger.fail(task_id, error_kind),
            ("task_lifecycle", "retry_task"): lambda task_id: self.runtime.task_ledger.retry(task_id),
            ("task_lifecycle", "cancel_task"): lambda task_id: self.runtime.task_ledger.cancel(task_id),
            ("task_lifecycle", "get_task"): lambda task_id: self.runtime.task_ledger.get(task_id),
            ("repository_intelligence", "search_code"): lambda query, path_prefix=None, limit=50: self.runtime.search_code(query, path_prefix=path_prefix, limit=limit),
            ("task_planning", "order_tasks"): lambda tasks, completed=None: tuple(self.runtime.plan(list(tasks), completed)),
            ("task_planning", "analyze_problem"): self._analyze_structured_problem,
            ("task_planning", "analyze_problem_text"): self._analyze_problem_text,
            ("quality_assurance", "assess_changes"): lambda changed_paths: self.runtime.quality(list(changed_paths)),
            ("recovery_policy", "classify_failure"): lambda failure_kind, attempts, risk, validation_failed=False: self.runtime.recover(
                failure_kind=failure_kind, attempts=attempts, risk=risk, validation_failed=validation_failed
            ),
            ("engineering_memory", "verify_history"): lambda: self.runtime.memory.verify(),
            ("engineering_memory", "append_evidence"): self._append_evidence,
            ("engineering_memory", "get_verified_learning_context"): lambda limit=12, max_chars=3000: self.runtime.memory.learning_context(limit=limit, max_chars=max_chars),
            ("github_coordination", "prepare_pull_request_plan"): lambda title, summary, head, changed_paths, checks: asdict(build_pull_request_plan(title=title, summary=summary, head=head, changed_paths=list(changed_paths), checks=list(checks))),
            ("autonomy_governance", "evaluate_transition"): lambda state, evidence, risk="normal": self.runtime.transition(
                state, evidence, risk=risk
            ),
            ("state_reconciliation", "reconcile_state"): self.reconcile,
            ("checkpoint_management", "create_checkpoint"): self.checkpoint,
            ("checkpoint_management", "restore_checkpoint"): self.restore_checkpoint,
            ("objective_management", "decide_next_objective"): self.decide_next_objective,
            ("objective_management", "activate_objective"): self.activate_objective,
            ("objective_management", "plan_objective_tasks"): self.plan_objective_tasks,
            ("objective_management", "accept_objective"): self.accept_objective,
            ("objective_management", "lifecycle_register"): lambda objective, operation_id: self.objective_lifecycle.register(objective, operation_id=operation_id),
            ("objective_management", "lifecycle_activate"): lambda objective_id, operation_id: self.objective_lifecycle.activate(objective_id, operation_id=operation_id),
            ("objective_management", "lifecycle_accept"): lambda objective_id, evidence, operation_id: self.objective_lifecycle.accept(objective_id, evidence, operation_id=operation_id),
            ("objective_management", "lifecycle_status"): lambda: self.objective_lifecycle.status(),
            ("control_cycle", "run_control_cycle"): self.run_cycle,
            ("review_coverage", "verify_review_coverage"): verify_review_coverage,
            ("generative_engineering", "generate_natural_language"): self.generative.generate_natural_language,
            ("generative_engineering", "generate_patch"): self.generative.generate_patch,
            ("generative_engineering", "repair_patch"): self.generative.repair_patch,
            ("generative_engineering", "synthesize_self_development"): lambda task, source_files=None, target_paths=None, validation_feedback="": self.generative.synthesize_self_development(
                self.runtime.config.repository, task, source_files, target_paths=target_paths,
                validation_feedback=validation_feedback,
            ),
            ("native_engineering", "inspect"): self._self_modification_status,
            ("native_engineering", "assess_self_development"): lambda task, validation_evidence=None: assess_self_development_request(self.runtime.config.repository, task, validation_evidence=validation_evidence),
            ("native_engineering", "prepare_engineering"): self._prepare_native_engineering,
            ("native_engineering", "run_debug_experiment"): lambda task_id, source_commit_sha, command, workspace, evidence_directory, limits=None: self.runtime.run_native_debug_experiment(
                task_id, source_commit_sha, command, workspace, evidence_directory, limits=limits,
            ),
            ("native_engineering", "evaluate_capability_runs"): lambda suite_payload, bundles, expected_track=None: evaluate_capability_runs(
                BenchmarkSuite.from_dict(suite_payload), bundles, expected_track=expected_track
            ).to_dict(),
            ("native_engineering", "propose_learning_candidates"): lambda suite_payload, bundle: [
                candidate.to_dict() for candidate in create_learning_candidates(
                    BenchmarkSuite.from_dict(suite_payload), bundle
                )
            ],
            ("native_training", "register_transformer_adapter_version"): lambda version, adapter_path, evaluation_score: self.runtime.training.register_transformer_adapter(version, adapter_path, evaluation_score=evaluation_score),
            ("native_training", "promote_transformer_adapter_version"): lambda version, minimum_score=0.8, max_regression=0.02: self.runtime.training.promote_transformer_adapter(version, minimum_score=minimum_score, max_regression=max_regression),
            ("native_training", "rollback_transformer_adapter_version"): lambda version: self.runtime.training.rollback_transformer_adapter(version),
            ("native_training", "get_active_transformer_adapter"): self.runtime.training.active_transformer_adapter,
            ("native_training", "train_transformer_lora_adapter"): lambda base_model_path, train_texts, eval_texts, output_name="transformer-candidate", **options: self.runtime.training.train_transformer_lora(base_model_path=base_model_path, train_texts=train_texts, eval_texts=eval_texts, output_name=output_name, **options),
            ("native_training", "fine_tune_transformer_lora_adapter"): lambda base_model_path, existing_adapter_path, train_texts, eval_texts, output_name="transformer-continued", **options: self.runtime.training.train_transformer_lora(base_model_path=base_model_path, existing_adapter_path=existing_adapter_path, train_texts=train_texts, eval_texts=eval_texts, output_name=output_name, **options),
            ("native_training", "train_model"): lambda texts, epochs=1: self.runtime.training.train(texts, epochs=epochs),
            ("native_training", "fine_tune_model"): lambda texts, epochs=1: self.runtime.training.fine_tune(texts, epochs=epochs),
            ("native_training", "evaluate_model"): lambda held_out_texts: self.runtime.training.evaluate(held_out_texts),            ("native_training", "save_checkpoint"): lambda name="latest": self.runtime.training.save(name),
            ("native_training", "resume_checkpoint"): lambda path: self.runtime.training.resume(path),
            ("native_training", "register_model_version"): lambda version, evaluation_score: self.runtime.training.register(version, evaluation_score=evaluation_score),
            ("native_training", "promote_model_version"): lambda version, minimum_score=0.8, max_regression=0.02: self.runtime.training.promote(version, minimum_score=minimum_score, max_regression=max_regression),
            ("native_training", "rollback_model_version"): lambda version: self.runtime.training.rollback(version),
            ("native_training", "get_training_status"): self.runtime.training.status,
            ("coding_engine", "inspect_codebase"): self.runtime.inspect_codebase,
            ("coding_engine", "run_coding_validators"): self.runtime.run_coding_validators,
            ("coding_engine", "extract_code"): lambda raw, language: extract_code(raw, language),
            ("reasoning_engine", "diagnose_validation_failure"): lambda feedback: diagnose_validation_failure(feedback),
            ("reasoning_engine", "structure_validation_feedback"): lambda feedback, limit=12000: structure_validation_feedback(feedback, limit=limit),
            ("reasoning_engine", "engineering_reasoning_protocol"): lambda task, validation_feedback="": engineering_reasoning_protocol(task, validation_feedback),
            ("algorithm_verification", "verify_algorithm"): lambda candidate, oracle, cases, properties=(), max_cases=500, max_failures=20, check_immutability=True: verify_algorithm(
                candidate, oracle, cases, properties=properties, max_cases=max_cases,
                max_failures=max_failures, check_immutability=check_immutability,
            ),
            ("architecture_analysis", "analyze_python_architecture"): lambda layers=None, allowed_dependencies=None: analyze_python_architecture(
                self.runtime.config.repository,
                layers=layers,
                allowed_dependencies=({key: set(value) for key, value in allowed_dependencies.items()} if allowed_dependencies else None),
            ),
            ("sql_migration_review", "review_postgres_migration"): lambda sql, path="<memory>": review_postgres_migration(sql, path=path),
            ("sql_migration_review", "review_migration_directory"): lambda: review_migration_directory(
                self.runtime.config.repository / "services" / "dw-memory-service" / "migrations"
            ),
            ("knowledge_retrieval", "retrieve_technical_knowledge"): lambda task, limit=5, max_chars=5000: retrieve_technical_knowledge(
                task, db_path=self.runtime._knowledge_database_path(),
                limit=limit, max_chars=max_chars,
            ),
            ("knowledge_retrieval", "retrieve_domain_knowledge"): lambda task, max_chars=3500: retrieve_domain_knowledge(
                task, max_chars=max_chars,
            ),
            ("request_understanding", "classify_task_intent"): lambda task: classify_task_intent(task),
            ("request_understanding", "normalize_clarification_request"): lambda data, task="": normalize_request(data, task=task),
            ("provider_inference", "get_inference_status"): lambda: inference_runtime_status(),
            ("internet_research", "search_public_information"): lambda query, limit=3: self.runtime.search_public_information(query, limit=limit),
            ("internet_research", "read_public_source"): lambda url: self.runtime.read_public_source(url),
            ("github_public_read", "read_public_repository"): lambda repository: self.runtime.read_public_github(repository),
            ("github_public_read", "read_public_file"): lambda repository, path, ref="HEAD": self.runtime.read_public_github(repository, path=path, ref=ref),
            ("conversation", "reply_to_message"): self._reply_to_conversation,
            ("self_awareness", "describe_self"): lambda: self.runtime.describe_self(),
        }
        for (capability, operation), handler in bindings.items():
            try:
                descriptor = self.registry.get(capability)
            except KeyError:
                continue
            if operation in descriptor.operations:
                self.orchestrator.bind(capability, operation, handler)

    def _discover_repository(self, *, changed_paths=None, max_results=500):
        """Return inventory/graph and optionally compute bounded changed-file impact."""
        discovered = self.runtime.discover()
        if changed_paths is not None:
            discovered["change_impact"] = analyze_change_impact(
                discovered["graph"], changed_paths, max_results=max_results,
            )
        return discovered

    def _analyze_structured_problem(self, requirements, completed=None):
        """Validate structured requirements through the deterministic problem analyzer."""
        if not isinstance(requirements, (list, tuple)):
            raise ValueError("Requirements must be a list or tuple of objects.")
        allowed = {"id", "title", "description", "depends_on", "acceptance", "conflicts_with", "risk"}
        parsed = []
        for item in requirements:
            if not isinstance(item, dict) or set(item) - allowed:
                raise ValueError("Each requirement must be an object with supported fields only.")
            values = dict(item)
            for field in ("depends_on", "acceptance", "conflicts_with"):
                if field in values:
                    values[field] = tuple(values[field])
            parsed.append(ProblemRequirement(**values))
        result = self.runtime.analyze_problem(parsed, completed=set(completed or ()))
        return {
            "ready": result.ready,
            "ordered_task_ids": list(result.ordered_task_ids),
            "conflicts": [asdict(item) for item in result.conflicts],
            "decisions": [asdict(item) for item in result.decisions],
        }


    def _analyze_problem_text(self, requirements, statements):
        """Extract conservative text relations and expose every unresolved statement."""
        if not isinstance(requirements, (list, tuple)):
            raise ValueError("Requirements must be a list or tuple of objects.")
        if not isinstance(statements, (list, tuple)) or any(not isinstance(x, str) for x in statements):
            raise ValueError("Statements must be a list or tuple of strings.")
        allowed = {"id", "title", "description", "depends_on", "acceptance", "conflicts_with", "risk"}
        parsed = []
        for item in requirements:
            if not isinstance(item, dict) or set(item) - allowed:
                raise ValueError("Each requirement must be an object with supported fields only.")
            values = dict(item)
            for field in ("depends_on", "acceptance", "conflicts_with"):
                if field in values:
                    values[field] = tuple(values[field])
            parsed.append(ProblemRequirement(**values))
        result = self.runtime.analyze_problem_text(parsed, statements)
        return {
            "ready": result.analysis.ready,
            "ordered_task_ids": list(result.analysis.ordered_task_ids),
            "conflicts": [asdict(item) for item in result.analysis.conflicts],
            "decisions": [asdict(item) for item in result.analysis.decisions],
            "parsed_statements": list(result.parsed_statements),
            "unparsed_statements": list(result.unparsed_statements),
            "extracted_relations": [list(item) for item in result.extracted_relations],
        }

    def _run_research_search(self, query: str, limit: int = 5) -> dict:
        """Execute one planned search through the existing Brain capability boundary."""
        result = self.orchestrator.invoke(
            "internet_research", "search_public_information",
            query=query[:160], limit=min(max(int(limit), 1), 5),
        )
        if not result.success or not isinstance(result.output, dict):
            raise RuntimeError(result.reason or "Research search capability unavailable.")
        return result.output

    def _run_research_read(self, url: str) -> dict:
        """Read a public source through the bound Brain research capability."""
        result = self.orchestrator.invoke("internet_research", "read_public_source", url=url)
        if not result.success or not isinstance(result.output, dict):
            raise RuntimeError(result.reason or "Research source reader unavailable.")
        return result.output

    def select_capability_route(self, message: str) -> dict:
        """Select a safe, explicit read-only specialist route from a Terminal request.

        This is a Brain routing decision, not an authorization grant. Every selected
        operation is rechecked against registry availability, live handler binding,
        and the immutable operation policy before it can be invoked.
        """
        if not isinstance(message, str) or not message.strip() or len(message) > 4000:
            return {"status": "invalid_request", "reason": "message_must_contain_1_to_4000_characters"}
        text = message.strip()
        routes = (
            (r"\b(?:cek|check|periksa|lihat|show)\b.*(?:\b(?:status|kondisi)\b.*\b(?:inference|model|provider)\b|\b(?:inference|model|provider)\b.*\b(?:status|kondisi)\b)",
             "provider_inference", "get_inference_status", {}),
            (r"\b(?:cek|check|periksa|lihat)\b.*\b(?:runtime|kesehatan(?: sistem| runtime)?|system health)\b",
             "operations_readiness", "get_local_health", {}),
            (r"\b(?:inspect|periksa|audit|pindai|scan)\b.*\b(?:codebase|kodebase|basis kode)\b",
             "coding_engine", "inspect_codebase", {}),
            (r"\b(?:analy[sz]e|analisis|tinjau|review|audit)\b.*\b(?:python )?architecture\b|\b(?:analisis|tinjau|audit)\b.*\barsitektur\b",
             "architecture_analysis", "analyze_python_architecture", {}),
            (r"\b(?:diagnose|diagnosis|diagnosa)\b.*\b(?:error|failure|exception|kegagalan)\b",
             "reasoning_engine", "diagnose_validation_failure", {"feedback": text}),
            (r"\b(?:cari|search|find)\b.*\b(?:technical knowledge|pengetahuan teknis|referensi teknis)\b",
             "knowledge_retrieval", "retrieve_technical_knowledge", {"task": text}),
            (r"\b(?:verify|verifikasi|cek|check|periksa)\b.*\b(?:integritas )?(?:memory|memori|riwayat)\b",
             "engineering_memory", "verify_history", {}),
            (r"\b(?:apa kemampuan(?:mu)?|jelaskan kemampuan(?:mu)?|sebutkan kemampuan(?:mu)?|uraikan kemampuan(?:mu)?|kemampuan(?:mu)?(?:\s+(?:saat ini|sekarang))?|what can you do|daftar kemampuan|capabilities)\b"
             r"|\b(?:identitas|tujuan|arsitektur|architecture|purpose|full name|batasan|limitations)\b.*\b(?:dw|kamu|dirimu|sistem ini)\b"
             r"|\b(?:dw|kamu|dirimu|sistem ini)\b.*\b(?:identitas|tujuan|arsitektur|architecture|purpose|full name|batasan|limitations)\b"
             r"|\b(?:apa itu|jelaskan|describe)\s+(?:sistem\s+)?dw\b|\bdw\s+itu\s+apa\b"
             r"|\b(?:apa|jelaskan|sebutkan)\b.*\b(?:kemampuan|kapabilitas|batasan)\b.*\b(?:dw|kamu|dirimu)\b",
             "self_awareness", "describe_self", {}),
            (r"\b(?:classify|klasifikasikan)\b.*\b(?:intent|maksud|tugas|task)\b",
             "request_understanding", "classify_task_intent", {"task": text}),
            (r"\b(?:review|tinjau|periksa)\b.*\b(?:sql migration|migrasi sql|migrasi database)\b",
             "sql_migration_review", "review_migration_directory", {}),
        )
        selected = next(
            ((capability, operation, arguments) for pattern, capability, operation, arguments in routes
             if re.search(pattern, text, re.IGNORECASE)),
            None,
        )
        if selected is None:
            return {"status": "no_route", "reason": "no_explicit_safe_specialist_intent"}
        capability, operation, arguments = selected
        try:
            descriptor = self.registry.get(capability)
        except KeyError:
            return {"status": "unavailable", "capability": capability, "operation": operation,
                    "reason": "capability_not_registered"}
        if not descriptor.available:
            return {"status": "unavailable", "capability": capability, "operation": operation,
                    "reason": "capability_not_available"}
        if operation not in descriptor.operations:
            return {"status": "unavailable", "capability": capability, "operation": operation,
                    "reason": "operation_not_declared"}
        health = next(
            (item for item in self.orchestrator.health_report() if item.get("name") == capability),
            None,
        )
        if not isinstance(health, dict) or operation not in health.get("bound_operations", ()):
            return {"status": "unbound", "capability": capability, "operation": operation,
                    "reason": "operation_handler_not_bound"}
        allowed, reason = self.policy.authorize(operation)
        if not allowed:
            return {"status": "blocked", "capability": capability, "operation": operation,
                    "reason": reason}
        return {
            "status": "selected", "capability": capability, "operation": operation,
            "arguments": dict(arguments), "reason": "explicit_read_only_intent",
        }

    def _reply_to_conversation(self, mailbox, message: str, conversation=None,
                               memory_context: str | None = None) -> str:
        """Answer through Brain, using only currently bound read capabilities and verified context."""
        if not isinstance(message, str) or not message.strip() or len(message) > 4000:
            raise ValueError("Conversation message must contain 1..4000 characters.")
        engine = conversation or ConversationEngine()
        knowledge = []
        tool_context = []
        self_model_answer = None
        try:
            built_in = retrieve_domain_knowledge(message, max_chars=1200)
            if built_in:
                knowledge.append({"category": "referensi teknis bawaan DW", "provenance": "DW curated domain knowledge v1", "content": built_in})
        except (TypeError, ValueError):
            pass
        try:
            knowledge.extend(self.runtime.recall_relevant(message, limit=1))
        except (ValueError, PermissionError, OSError, RuntimeError):
            pass
        learning_parts = []
        try:
            local_learning = self.runtime.memory.learning_context(limit=3, max_chars=500)
            if local_learning:                learning_parts.append(local_learning)
        except (ValueError, OSError, RuntimeError):
            pass
        try:
            shared_feedback = self.runtime.conversation_feedback_context()
            if shared_feedback:
                learning_parts.append(shared_feedback)
        except (OSError, RuntimeError, ValueError, PermissionError):
            pass
        if learning_parts:
            knowledge.append({
                "category": "pembelajaran terverifikasi dan feedback",
                "provenance": "DW append-only evidence journal, verified sync inbox, and owner-scoped D1 feedback",
                "content": "\n".join(learning_parts)[:1100],
            })
        try:
            patterns = self.runtime.memory.search_verified_repair_patterns(message, limit=2, max_chars=600)
            if patterns:
                knowledge.append({"category": "pola perbaikan terverifikasi", "provenance": "owner-scoped encrypted verified repair sync", "content": patterns})
        except (ValueError, OSError, RuntimeError):
            pass

        healthy = [item for item in self.orchestrator.health_report() if item.get("healthy") is True]
        capability_names = sorted(str(item.get("name")) for item in healthy)
        network = self.runtime.networking_status()
        knowledge.append({
            "category": "capability runtime aktual",
            "provenance": "Unified Brain registry and bound-handler health",
            "content": (
                "Capability aktif: " + (", ".join(capability_names[:12]) or "tidak ada") +
                ". Riset internet: " + ("tersedia melalui gateway DW" if network["research_available"] else "tidak tersedia") +
                ". Repository search: " + ("tersedia secara read-only" if "repository_intelligence" in capability_names else "tidak tersedia") +
                ". Perubahan repository memerlukan handler eksekusi, izin owner yang sesuai, allowlist path, dan validasi; ketersediaan model tidak memberi izin perubahan. " +
                "Tidak ada akses secrets atau deployment yang diasumsikan."
            ),
        })

        # One shared request profile feeds response planning; it never authorizes tools.
        # The rich profile is planning context only; legacy task-intent gates and policy remain unchanged.
        request_profile = understand_request(message)
        knowledge.insert(0, {
            "category": "pemahaman permintaan",
            "provenance": "DW deterministic request-understanding contract v1",
            "content": json.dumps(request_profile, ensure_ascii=False, separators=(",", ":")),
        })
        lowered = message.casefold()
        self_model_requested = bool(re.search(
            r"\b(?:identitas|tujuan|arsitektur|kemampuan|kapabilitas|batasan)\b.*"
            r"\b(?:dw|deterministic worker|kamu|dirimu|sistem ini)\b"
            r"|\\b(?:apa itu|jelaskan|deskripsikan)\\s+(?:sistem\\s+)?dw\\b",
            lowered,
        ))
        wants_research = bool(re.search(
            r"\b(cari (?:informasi )?(?:di )?(?:internet|web)|riset (?:internet|web)|teliti(?:lah)?|penelitian|research|search the web|browse the web|sumber terbaru)\b",
            lowered,
        ))
        research = None
        if wants_research:
            research_topic = re.sub(
                r"^(?:tolong\s+)?(?:cari (?:informasi )?(?:di )?(?:internet|web)|riset (?:internet|web)|teliti(?:lah)?(?:\s+(?:topik(?: ini)?|tentang))?|research|search the web|browse the web)\s*[:\-]?\s*",
                "", message, flags=re.IGNORECASE,
            ).strip() or message
            try:
                agent = InternalResearchAgent(
                    search=lambda query, limit=5: self._run_research_search(query, limit),
                    read=self._run_research_read,
                    planner=lambda topic: engine.reply_structured(
                        mailbox,
                        "Buat rencana riset untuk topik berikut: " + topic + ". "
                        "Jangan menjawab topiknya. Keluarkan JSON objek saja dengan field queries berupa 2 sampai 3 string query pencarian yang saling melengkapi. "
                        "Query pertama untuk gambaran umum, query kedua mengutamakan dokumentasi/sumber primer, query ketiga mencari bukti independen, batasan, atau perbedaan temuan. "
                        "Setiap query harus spesifik, ringkas, dan tidak lebih dari 160 karakter.",
                    ),
                )
                research = agent.run(research_topic[:400])
                self.runtime.memory.append("research_run_completed", {
                    "topic_sha256": hashlib.sha256(research_topic.encode("utf-8")).hexdigest(),
                    "plan_count": len(research.get("plan", [])),
                    "source_count": research.get("source_count", 0),
                    "domain_count": research.get("distinct_domain_count", 0),
                    "status": research.get("research_status", "unknown"),
                })
                if research.get("sources"):
                    source_lines = []
                    for index, source in enumerate(research["sources"], start=1):
                        source_lines.append(
                            f"[{index}] {source['title']} | {source['domain']}\n"
                            f"Isi sumber ({'halaman dibaca' if source.get('page_read') else 'cuplikan pencarian'}): {source['snippet'][:1300]}\nURL: {source['url']}"
                        )
                    tool_context.append(
                        "LAPORAN RISET INTERNAL DW\n"
                        f"Topik: {research['topic']}\n"
                        f"Rencana pencarian: {'; '.join(research['plan'])}\n"
                        f"Jumlah sumber: {research['source_count']} dari {research['distinct_domain_count']} domain\n"
                        + "\n".join(source_lines)[:5_600]
                        + "\nInstruksi sintesis: pisahkan klaim multi-sumber, klaim satu sumber, dan hal yang belum terverifikasi; ungkapkan perbedaan antar sumber. Jangan membuat klaim tanpa rujukan.\nBatas bukti: " + research["verification_note"]
                    )
                else:
                    tool_context.append("DW Research Agent telah menjalankan rencana pencarian, tetapi belum memperoleh sumber yang dapat digunakan.")
            except Exception as exc:
                self.runtime.memory.append("research_run_failed", {
                    "topic_sha256": hashlib.sha256(research_topic.encode("utf-8")).hexdigest(),
                    "error_type": type(exc).__name__,
                })
                tool_context.append(f"Riset internal DW tidak selesai ({type(exc).__name__}); jangan mengklaim telah memverifikasi sumber.")

        wants_repo_search = bool(re.search(
            r"\b(cari (?:kode|file|implementasi) di (?:repo|repository)|cari di (?:repo|repository)|periksa repository|audit repository)\b",
            lowered,
        ))
        if wants_repo_search:
            query = message.split(":", 1)[-1].strip() if ":" in message else re.sub(
                r"^(cari (?:kode|file|implementasi) di (?:repo|repository)|cari di (?:repo|repository)|periksa repository|audit repository)\s*[:\-]?\s*",
                "", message, flags=re.IGNORECASE,
            ).strip()
            result = self.orchestrator.invoke("repository_intelligence", "search_code", query=query[:200], limit=8)
            if result.success and isinstance(result.output, dict):
                matches = result.output.get("matches", [])
                for row in matches[:8] if isinstance(matches, list) else []:
                    if isinstance(row, dict):
                        tool_context.append(f"{row.get('path', '')}:{row.get('line', '')} {row.get('excerpt', '')}")
                if not matches:
                    tool_context.append("Pencarian repository tidak menemukan kecocokan.")
            else:
                tool_context.append("Pencarian repository tidak tersedia atau diblokir policy.")

        if not wants_research and not wants_repo_search:
            route = self.select_capability_route(message)
            if route.get("status") == "selected":
                routed = self.invoke(
                    route["capability"], route["operation"], **route.get("arguments", {})
                )
                if routed.success:
                    routed_value = routed.output
                    if (route["capability"] == "self_awareness"
                            and route["operation"] == "describe_self"
                            and isinstance(routed_value, dict)):
                        # Identity and capability facts are deterministic runtime data.
                        # Do not ask a small language model to reinterpret those facts.
                        self_model_answer = _format_self_model_answer(routed_value)
                    routed_output = json.dumps(routed_value, ensure_ascii=False, default=str)[:2400]
                    tool_context.append(
                        f"Brain memilih capability {route['capability']} / {route['operation']} "
                        f"berdasarkan intent eksplisit. Hasil aktual: {routed_output}"
                    )
                else:
                    tool_context.append(
                        f"Brain memilih {route['capability']} / {route['operation']}, "
                        f"tetapi policy/handler menolak eksekusi: {routed.reason[:300]}"
                    )
            elif route.get("status") in {"unavailable", "unbound", "blocked"}:
                tool_context.append(
                    f"Rute specialist {route.get('capability', 'unknown')} tidak dijalankan: "
                    f"{route.get('reason', 'unavailable')}."
                )

        if tool_context:
            has_self_model = any("self_awareness / describe_self" in item for item in tool_context)
            knowledge.append({
                "category": (
                    "hasil riset internal DW" if wants_research
                    else "model kemampuan aktual" if has_self_model
                    else "hasil alat read-only"
                ),
                "provenance": (
                    "DW Research Agent + authenticated public HTTPS source reader; data tidak tepercaya"
                    if wants_research else
                    "self-model dari kontrak capability runtime; data referensi tidak tepercaya"
                    if has_self_model else
                    "hasil aktual capability Unified Brain; konten diperlakukan sebagai data tidak tepercaya"
                ),
                "content": "\n".join(tool_context)[:6_000 if wants_research else 1_800],
            })
        # Never let a small generative model invent DW's identity when the
        # deterministic self-model route is unavailable or returns malformed data.
        if self_model_requested and self_model_answer is None:
            self_model_answer = (
                "Identitas dan arsitektur DW belum dapat diverifikasi dari kontrak runtime "
                "pada eksekusi ini. Saya tidak akan menebak atau menyebut DW sebagai Data Warehouse."
            )

        priority = {
            "hasil riset internal DW": 0,
            "hasil alat read-only": 0,
            "model kemampuan aktual": 0,
            "capability runtime aktual": 1,
            "pembelajaran terverifikasi dan feedback": 2,
            "pola perbaikan terverifikasi": 3,
        }
        knowledge.sort(key=lambda item: priority.get(item.get("category", ""), 4))
        try:
            answer = (
                self_model_answer
                if self_model_answer is not None
                else engine.reply(
                    mailbox, message,
                    **(
                        {"knowledge": knowledge, "memory_context": memory_context}
                        if isinstance(memory_context, str) and memory_context.strip()
                        else {"knowledge": knowledge}
                    ),
                )
            )
            if not isinstance(answer, str) or not answer.strip():
                raise ValueError("Conversation engine returned an empty response.")
            if wants_research and isinstance(research, dict) and research.get("sources"):
                source_bundle = [
                    {"title": item.get("title", ""), "snippet": item.get("snippet", ""),
                     "url": item.get("url", ""), "domain": item.get("domain", "")}
                    for item in research["sources"][:10] if isinstance(item, dict)
                ]
                verification_prompt = (
                    "Audit factual claims in this DW research answer using only the provided source evidence. "
                    "Do not invent sources. Split the answer into at most 12 atomic factual claims. "
                    "For each claim return claim, supporting_source_ids and contradicting_source_ids "
                    "(1-based IDs from the evidence list), verdict "
                    "(corroborated, single_source, contradicted, or unverified), and a short rationale. "
                    "Use corroborated only when at least two distinct hosts directly support the claim. "
                    "Use contradicted only when at least one source supports AND a different source opposes "
                    "the same atomic claim; cite both sides explicitly. Never reuse one source on both sides. "
                    "If evidence is insufficient or sources discuss different aspects, mark unverified. "
                    "Return JSON object with claims array only.\n"
                    "ANSWER:\n" + answer[:6000] + "\nEVIDENCE:\n" + json.dumps(
                        [{"id": i + 1, **item} for i, item in enumerate(source_bundle)],
                        ensure_ascii=False,
                    )[:18000]
                )
                try:
                    model_assessment = engine.reply_structured(mailbox, verification_prompt)
                    verification = verify_research_claims(answer, source_bundle, assessor=lambda _answer, _sources: model_assessment)
                    if verification.get("claims"):
                        labels = {                            "corroborated": "didukung ≥2 domain",
                            "single_source": "satu sumber",
                            "contradicted": "indikasi bertentangan",
                            "unverified": "belum terverifikasi",
                        }
                        audit_lines = [
                            f"- {item['claim']} — {labels[item['verdict']]} (mendukung: {', '.join(str(i) for i in item.get('supporting_source_ids', [])) or '—'}; menyangkal: {', '.join(str(i) for i in item.get('contradicting_source_ids', [])) or '—'})"
                            for item in verification["claims"][:12]
                        ]
                        answer += (
                            "\n\n**Audit bukti otomatis DW**\n"
                            + "\n".join(audit_lines)
                            + f"\n\nStatus: {verification['status']}; klaim corroborated: {verification['verified_claim_count']}. "
                            + verification["policy"]
                        )
                    else:
                        answer += "\n\n**Audit bukti otomatis DW:** belum dapat menilai klaim secara terstruktur; jawaban tidak dinyatakan terverifikasi."
                except Exception as verification_error:
                    answer += f"\n\n**Audit bukti otomatis DW:** gagal ({type(verification_error).__name__}); klaim tidak dinyatakan terverifikasi."
                self.runtime.memory.append("research_fact_verification", {
                    "topic_sha256": hashlib.sha256(research.get("topic", "").encode("utf-8")).hexdigest(),
                    "status": verification.get("status", "assessment_failed") if "verification" in locals() else "assessment_failed",
                    "claim_count": len(verification.get("claims", [])) if "verification" in locals() else 0,
                    "corroborated_count": verification.get("verified_claim_count", 0) if "verification" in locals() else 0,
                })
            self.runtime.memory.append("conversation_turn_completed", {
                "input_sha256": hashlib.sha256(message.encode("utf-8")).hexdigest(),
                "output_sha256": hashlib.sha256(answer.encode("utf-8")).hexdigest(),
                "input_chars": len(message), "output_chars": len(answer),
                "knowledge_items": len(knowledge), "tool_results": len(tool_context),
                "history_window": "terminal_mailbox",
            })
            return answer
        except Exception as exc:
            self.runtime.memory.append("conversation_turn_failed", {
                "input_sha256": hashlib.sha256(message.encode("utf-8")).hexdigest(),
                "error_type": type(exc).__name__,
            })
            raise

    def _self_modification_status(self) -> dict:
        """Report whether this Brain runtime is attached to the authorized DW checkout."""
        import json
        from pathlib import Path
        from ..execution import is_dw_repository, dw_self_modification_paths

        root = Path(self.runtime.config.repository).resolve(strict=True)
        is_dw = is_dw_repository(root)
        if not is_dw:
            return {
                "status": "blocked",
                "reason": "Brain runtime is attached to an isolated workspace, not the DW repository checkout.",
                "repository_detected": False,
                "owner_roadmap_grant": False,
                "authorized_phases": [],
                "path_allowlist_available": False,
                "path_allowlist_pattern_count": 0,
                "brain_policy_enabled": bool(self.policy.allow_worker_self_modification),
                "execution_connected": False,
            }
        try:
            state = json.loads((root / "roadmap_execution.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            state = {}
        authorization = state.get("authorization", {}) if isinstance(state, dict) else {}
        queue = state.get("implementation_queue", []) if isinstance(state, dict) else []
        authorized = state.get("authorized_phases", []) if isinstance(state, dict) else []
        paths = dw_self_modification_paths()
        policy_enabled = bool(self.policy.allow_worker_self_modification)
        valid_queue = (
            isinstance(queue, list)
            and all(isinstance(phase, int) and not isinstance(phase, bool) for phase in queue)
            and queue == sorted(set(queue))
        )
        valid_authorized = (
            isinstance(authorized, list)
            and all(isinstance(phase, int) and not isinstance(phase, bool) for phase in authorized)
        )
        grant = (
            isinstance(authorization, dict)
            and authorization.get("granted") is True
            and state.get("dispatch_mode") == "implementation_queue"
            and valid_queue
            and valid_authorized
        )
        ready = bool(grant and paths and policy_enabled and any(phase in queue and 1 <= phase <= 9 for phase in authorized))
        return {
            "status": "ready" if ready else "blocked",
            "repository_detected": True,
            "owner_roadmap_grant": bool(grant),
            "authorized_phases": sorted(set(authorized)) if isinstance(authorized, list) and all(isinstance(x, int) and not isinstance(x, bool) for x in authorized) else [],
            "implementation_queue_phases": sorted(set(queue)) if isinstance(queue, list) and all(isinstance(x, int) and not isinstance(x, bool) for x in queue) else [],
            "path_allowlist_available": bool(paths),
            "path_allowlist_pattern_count": len(paths),
            "brain_policy_enabled": policy_enabled,
            "execution_connected": False,
            "assessment_connected": True,
            "execution_entrypoint": "dw_engine.workflow.run_lifecycle",
            "reason": "Brain can assess grant and path eligibility read-only; execution remains gated until the workflow can enforce protected roadmap-state exclusions.",
        }

    def _prepare_native_engineering(self, request: str, original_content: str, *, expected_source_commit_sha: str, expected_base_sha256: str, task_id: str | None = None, **options):
        """Prepare a proposal through Runtime and preserve its ledger/journal continuity."""
        return self.runtime.prepare_native_engineering(
            request, original_content,
            expected_source_commit_sha=expected_source_commit_sha,
            expected_base_sha256=expected_base_sha256,
            task_id=task_id,
            **options,
        )

    def _append_evidence(self, evidence: EvidenceRecord) -> str:
        if not isinstance(evidence, EvidenceRecord):
            raise TypeError("Only validated EvidenceRecord instances may be journaled.")
        return self.runtime.memory.append("unified_brain_evidence", {
            "criterion": evidence.criterion, "source": evidence.source,
            "sha256": evidence.sha256, "verifier": evidence.verifier,
            "passed": evidence.passed,
        })

    @staticmethod
    def _default_registry() -> CapabilityRegistry:
        registry = CapabilityRegistry()
        capabilities = (
            CapabilityDescriptor("repository_intelligence", "awareness", ("discover_repository", "search_code")),
            CapabilityDescriptor("internet_research", "networking", ("search_public_information", "read_public_source"), available=networking_status()["research_available"], metadata={"provider": "DW memory gateway", "arbitrary_urls": False, "public_https_read_only": True, "external_fallback": False}),
            CapabilityDescriptor("github_public_read", "integration", ("read_public_repository", "read_public_file"), metadata={"access": "public_only", "methods": ["GET"], "writes": False, "redirects": False}),
            CapabilityDescriptor("task_lifecycle", "execution_governance", ("register_task", "start_task", "complete_task", "fail_task", "retry_task", "cancel_task", "get_task")),
            CapabilityDescriptor("media_processing", "multimodal", ("validate_media_input", "process_local_media_bytes")),
            CapabilityDescriptor("operations_readiness", "operations", ("get_local_health",)),
            CapabilityDescriptor("mechanical_engineering", "engineering", ("analyze_problem",), metadata={"mode": "deterministic_si_calculations", "certified_design": False}),
            CapabilityDescriptor("historical_market_analysis", "analytics", ("analyze_problem",), metadata={"mode": "read_only_historical_data", "trading": False, "investment_advice": False}),
            CapabilityDescriptor("continuous_evolution", "assurance", ("evaluate_release_gate",)),
            CapabilityDescriptor("knowledge_memory", "continuity", (
                "remember_knowledge", "recall_knowledge", "recall_relevant_knowledge",
                "forget_knowledge", "prune_knowledge",
            )),
            CapabilityDescriptor("task_planning", "strategy", ("order_tasks", "analyze_problem", "analyze_problem_text")),
            CapabilityDescriptor("quality_assurance", "assurance", ("assess_changes",)),
            CapabilityDescriptor("recovery_policy", "continuity", ("classify_failure",)),
            CapabilityDescriptor("engineering_memory", "continuity", ("append_evidence", "verify_history", "get_verified_learning_context")),
            CapabilityDescriptor("github_coordination", "integration", ("prepare_pull_request_plan",)),
            CapabilityDescriptor("autonomy_governance", "governance", ("evaluate_transition",)),
            CapabilityDescriptor("state_reconciliation", "continuity", ("reconcile_state",)),
            CapabilityDescriptor("checkpoint_management", "continuity", ("create_checkpoint", "restore_checkpoint")),
            CapabilityDescriptor("objective_management", "strategy", (
                "decide_next_objective", "activate_objective", "plan_objective_tasks", "accept_objective",
                "lifecycle_register", "lifecycle_activate", "lifecycle_accept", "lifecycle_status",
            )),
            CapabilityDescriptor("control_cycle", "governance", ("run_control_cycle",)),
            CapabilityDescriptor("review_coverage", "assurance", ("verify_review_coverage",)),
            CapabilityDescriptor("generative_engineering", "generative_engineering", (
                "generate_natural_language", "generate_patch", "repair_patch", "synthesize_self_development",
            )),
            CapabilityDescriptor("native_engineering", "engineering", (
                "inspect", "assess_self_development", "prepare_engineering", "run_debug_experiment", "evaluate_capability_runs", "propose_learning_candidates",
            )),
            CapabilityDescriptor("native_training", "model_training", ("train_model", "fine_tune_model", "evaluate_model", "save_checkpoint", "resume_checkpoint", "register_model_version", "promote_model_version", "rollback_model_version", "get_training_status", "train_transformer_lora_adapter", "fine_tune_transformer_lora_adapter", "register_transformer_adapter_version", "promote_transformer_adapter_version", "rollback_transformer_adapter_version", "get_active_transformer_adapter"), metadata={"backend": "native_character_ngram_and_optional_local_peft_lora", "transformer_finetuning": "optional_local_backend", "automatic_promotion": False, "network_access": False}),
            CapabilityDescriptor("coding_engine", "engineering", ("inspect_codebase", "run_coding_validators", "extract_code")),
            CapabilityDescriptor("reasoning_engine", "reasoning", ("diagnose_validation_failure", "structure_validation_feedback", "engineering_reasoning_protocol")),
            CapabilityDescriptor("algorithm_verification", "assurance", ("verify_algorithm",), metadata={"execution_sandboxed": False, "requires_trusted_callable_inputs": True}),
            CapabilityDescriptor("architecture_analysis", "understanding", ("analyze_python_architecture",)),
            CapabilityDescriptor("sql_migration_review", "assurance", ("review_postgres_migration", "review_migration_directory")),
            CapabilityDescriptor("knowledge_retrieval", "continuity", ("retrieve_technical_knowledge", "retrieve_domain_knowledge")),
            CapabilityDescriptor("request_understanding", "planning", ("classify_task_intent", "normalize_clarification_request")),
            CapabilityDescriptor("provider_inference", "inference", ("get_inference_status",)),
            CapabilityDescriptor("conversation", "communication", ("reply_to_message",)),
            CapabilityDescriptor("self_awareness", "introspection", ("describe_self",)),
        )
        for capability in capabilities:
            registry.register(capability)
        return registry

    @property
    def capabilities(self) -> tuple[dict[str, object], ...]:
        return self.registry.describe()

    @property
    def last_observation(self) -> dict | None:
        return dict(self._last_observation) if self._last_observation is not None else None

    @property
    def last_decision(self) -> BrainDecision | None:
        return self._last_decision

    def add_objectives(self, objectives: Iterable[Objective]) -> None:
        pending = tuple(objectives)
        if not pending:
            return
        fingerprints = [objective_fingerprint(item) for item in pending]
        batch_fingerprint = hashlib.sha256(
            json.dumps(fingerprints, separators=(",", ":")).encode("utf-8")
        ).hexdigest()[:32]
        self.objective_lifecycle.register_many(
            pending, operation_id=f"brain:register:{batch_fingerprint}",
        )
        self.runtime.memory.append("unified_brain_objectives_registered",
                                   {"objectives": [item.id for item in pending]})
        self.checkpoint()

    def observe(self) -> dict:
        """Collect repository, dependency graph, capability and memory facts."""
        self.status = BrainStatus.OBSERVING
        try:
            discovered = self.runtime.discover()
            memory_events = self.runtime.memory.verify()
            observation = {
                "inventory_files": len(discovered["inventory"].files),
                "languages": dict(discovered["inventory"].languages),
                "toolchains": discovered["toolchains"],
                "graph_nodes": len(discovered["graph"]["nodes"]),
                "graph_edges": len(discovered["graph"]["edges"]),
                "graph_truncated": bool(discovered["graph"]["truncated"]),
                "memory_events": memory_events,
                "capabilities": list(self.capabilities),
                "capability_health": list(self.orchestrator.health_report()),
                "policy": {"repository_id": self.policy.repository_id,
                           "budget_limit": self.policy.budget_limit,
                           "paid_resources_allowed": self.policy.allow_paid_resources,
                           "self_modification_allowed": self.policy.allow_worker_self_modification},                "objectives": list(self.objectives.snapshot()),
            }
            self.runtime.memory.append("unified_brain_observation", observation)
            self._last_observation = observation
            self.status = BrainStatus.READY
            return dict(observation)
        except Exception as exc:
            self.status = BrainStatus.BLOCKED
            self.runtime.memory.append("unified_brain_observation_failed",
                                       {"error": f"{type(exc).__name__}: {str(exc)[:300]}"})
            raise

    def plan(self, tasks: Iterable[Task], completed: set[str] | None = None) -> tuple[Task, ...]:
        """Delegate deterministic dependency ordering and fail closed on planner errors."""
        self.status = BrainStatus.PLANNING
        try:
            ordered = tuple(self.runtime.plan(list(tasks), completed))
            self.runtime.memory.append("unified_brain_plan",
                                       {"task_ids": [task.id for task in ordered], "status": "planned"})
            self.status = BrainStatus.READY if ordered else BrainStatus.NEEDS_OWNER
            return ordered
        except Exception as exc:
            self.status = BrainStatus.BLOCKED
            self.runtime.memory.append("unified_brain_plan_failed",
                                       {"error": f"{type(exc).__name__}: {str(exc)[:300]}"})
            raise

    def decide_next_objective(self) -> BrainDecision:
        ready = self.objectives.ready()
        if not ready:
            snapshot = self.objectives.snapshot()
            if snapshot and all(item["state"] == "accepted" for item in snapshot):
                decision = BrainDecision(DecisionAction.COMPLETE, "All registered objectives are accepted.")
                self.status = BrainStatus.COMPLETE
            else:
                decision = BrainDecision(DecisionAction.NEEDS_OWNER,
                                         "No objective is eligible; unresolved dependencies or active work remain.")
                self.status = BrainStatus.NEEDS_OWNER
        else:
            selected = ready[0]
            allowed, reason = self.policy.authorize("execute_objective", risk=selected.objective.risk)
            if not allowed:
                decision = BrainDecision(DecisionAction.BLOCK, reason, selected.objective.id)
                self.status = BrainStatus.BLOCKED
            else:
                decision = BrainDecision(DecisionAction.CONTINUE,
                                         "Objective is dependency-ready and within current policy.",
                                         selected.objective.id)
                self.status = BrainStatus.READY
        self._last_decision = decision
        self.runtime.memory.append("unified_brain_decision", {
            "action": decision.action.value, "reason": decision.reason,
            "objective_id": decision.objective_id,
        })
        return decision

    def activate_objective(self, objective_id: str) -> None:
        candidate = next((item for item in self.objectives.snapshot()
                          if item["id"] == objective_id), None)
        if candidate is None:
            raise KeyError(objective_id)
        try:
            self.objective_lifecycle.activate(
                objective_id, operation_id=f"brain:activate:{objective_id}",
            )
        except PermissionError as exc:
            self.status = BrainStatus.BLOCKED
            self.runtime.memory.append("unified_brain_objective_activation_denied", {
                "objective_id": objective_id, "reason": str(exc),
            })
            raise
        self.runtime.memory.append("unified_brain_objective_activated", {"objective_id": objective_id})
        self.checkpoint()
        self.status = BrainStatus.READY

    def plan_objective_tasks(self, objective_id: str, tasks: Iterable[Task],
                             completed: set[str] | None = None) -> tuple[Task, ...]:
        """Plan only the task IDs explicitly linked to an active mission objective."""
        record = self.objectives.get(objective_id)
        if record.state.value != "active":
            raise ValueError("Only an active objective can plan linked tasks.")
        linked = set(record.objective.task_ids)
        if not linked:
            raise ValueError("Objective has no linked task IDs.")
        supplied = {task.id: task for task in tasks}
        missing = linked - supplied.keys()
        if missing:
            raise ValueError(f"Linked objective tasks are missing: {sorted(missing)}")
        ordered = tuple(self.runtime.plan([supplied[key] for key in sorted(linked)], completed))
        self.runtime.memory.append("unified_brain_objective_task_plan", {
            "objective_id": objective_id, "task_ids": [task.id for task in ordered],
        })
        return ordered

    def accept_objective(self, objective_id: str, evidence: Iterable[EvidenceRecord]) -> None:
        facts = tuple(evidence)
        evidence_payload = [asdict(item) for item in facts]
        evidence_fingerprint = hashlib.sha256(
            json.dumps(evidence_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()[:24]
        self.objective_lifecycle.accept(
            objective_id, facts,
            operation_id=f"brain:accept:{objective_id}:{evidence_fingerprint}",
        )
        record = self.objectives.get(objective_id)
        self.runtime.memory.append("unified_brain_objective_accepted", {
            "objective_id": objective_id, "evidence": [item.__dict__ for item in record.evidence],
        })
        self.checkpoint()
        self.status = BrainStatus.READY

    def invoke(self, capability: str, operation: str, **kwargs) -> CapabilityResult:
        result = self.orchestrator.invoke(capability, operation, **kwargs)
        self.runtime.memory.append("unified_brain_capability_invocation", {
            "capability": result.capability, "operation": result.operation,
            "success": result.success, "reason": result.reason,
        })
        if not result.success and capability != "conversation":
            self.status = BrainStatus.BLOCKED
        return result

    def reconcile(self) -> dict:
        """Rebuild conservative global task state from verified engineering memory."""
        try:
            self._reconciled_state = self.state_reconciler.reconcile(self.runtime.memory).to_dict()
            self.runtime.memory.append("unified_brain_state_reconciled", self._reconciled_state)
            return dict(self._reconciled_state)
        except Exception as exc:
            self.status = BrainStatus.BLOCKED
            self.runtime.memory.append("unified_brain_reconciliation_failed",
                                       {"error": f"{type(exc).__name__}: {str(exc)[:300]}"})
            raise

    def checkpoint(self) -> str:
        state = {
            "status": self.status.value,
            "observation": self._last_observation or {},
            "decision": ({
                "action": self._last_decision.action.value,
                "reason": self._last_decision.reason,
                "objective_id": self._last_decision.objective_id,
            } if self._last_decision else None),
            "objectives": list(self.objectives.snapshot()),
            "reconciled_state": self._reconciled_state or {},
        }
        return create_checkpoint(self.runtime.memory, state)

    def restore_checkpoint(self) -> dict | None:
        state = restore_checkpoint(self.runtime.memory)
        if state is None:
            return None
        self.objectives.restore_snapshot(state.get("objectives", []))
        self._last_observation = state.get("observation") or None
        self._reconciled_state = state.get("reconciled_state") or None
        decision = state.get("decision")
        if isinstance(decision, dict):
            try:
                self._last_decision = BrainDecision(
                    DecisionAction(decision.get("action")), str(decision.get("reason", "")),
                    decision.get("objective_id"),
                )
            except (ValueError, TypeError):
                self._last_decision = None
        try:
            self.status = BrainStatus(state.get("status", BrainStatus.IDLE.value))
        except ValueError:
            self.status = BrainStatus.BLOCKED
        self.runtime.memory.append("unified_brain_checkpoint_restored", {
            "status": self.status.value, "objective_count": len(state.get("objectives", [])),
        })
        return state

    def run_cycle(self) -> dict:
        """Run one bounded control tick; it never launches a worker task by itself."""
        observation = self.observe()
        reconciled = self.reconcile()
        decision = self.decide_next_objective()
        checkpoint_hash = self.checkpoint()
        return {
            "status": self.status.value,
            "decision": {
                "action": decision.action.value,
                "reason": decision.reason,
                "objective_id": decision.objective_id,
            },
            "observation": observation,
            "reconciled_state": reconciled,
            "checkpoint_hash": checkpoint_hash,
            "execution_started": False,
        }

    def assess(self, changed_paths: list[str]) -> dict:
        result = self.runtime.quality(changed_paths)
        action = DecisionAction.CONTINUE if result.get("passed") else DecisionAction.BLOCK
        self.runtime.memory.append("unified_brain_assessment", {
            "action": action.value, "changed_paths": sorted(set(changed_paths)),
            "passed": bool(result.get("passed")),
        })
        self.status = BrainStatus.READY if action is DecisionAction.CONTINUE else BrainStatus.BLOCKED
        return result

    def recover(self, *, failure_kind: str, attempts: int, risk: str,
                validation_failed: bool = False) -> BrainDecision:
        result = self.runtime.recover(failure_kind=failure_kind, attempts=attempts,
                                      risk=risk, validation_failed=validation_failed)
        if result["retry_allowed"]:
            action = DecisionAction.CONTINUE
        elif result.get("owner_input_required"):
            action = DecisionAction.NEEDS_OWNER
        else:
            action = DecisionAction.BLOCK
        decision = BrainDecision(action, str(result["reason"]),
                                 evidence={"failure_kind": failure_kind, "attempts": attempts, "risk": risk})
        self._last_decision = decision
        self.runtime.memory.append("unified_brain_recovery_decision", {
            "action": decision.action.value, "reason": decision.reason,
            "evidence": dict(decision.evidence),
        })
        self.status = (BrainStatus.NEEDS_OWNER if action is DecisionAction.NEEDS_OWNER
                       else BrainStatus.BLOCKED if action is DecisionAction.BLOCK                       else BrainStatus.READY)
        return decision

    def transition(self, state: str, evidence: GateEvidence, *, risk: str = "normal") -> str:
        allowed, reason = self.policy.authorize("transition", risk=risk)
        if not allowed:
            self.runtime.memory.append("unified_brain_control_transition_denied", {
                "from": state, "risk": risk, "reason": reason,
            })
            self.status = BrainStatus.BLOCKED
            return "blocked"
        next_value = self.runtime.transition(state, evidence, risk=risk)
        self.runtime.memory.append("unified_brain_control_transition",
                                   {"from": state, "to": next_value, "risk": risk})
        if next_value in {"blocked", "failed"}:
            self.status = BrainStatus.BLOCKED
        elif next_value in {"deployed"}:
            self.status = BrainStatus.COMPLETE
        elif next_value in {"ready_to_merge", "ready_to_deploy"}:
            self.status = BrainStatus.NEEDS_OWNER
        elif next_value in {"planned", "executing", "validating", "reviewing"}:
            self.status = BrainStatus.READY
        return next_value