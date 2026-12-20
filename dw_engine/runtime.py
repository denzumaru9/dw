"""Composition root for DW's deterministic subsystems."""
from dataclasses import dataclass
from pathlib import Path
from .autonomy import GateEvidence,next_state
from .contracts import Task
from .execution import execute_task_patches
from .memory import EngineeringMemory
from .patches import FilePatch
from .planning import plan_tasks
from .repository import inspect_repository
from .toolchains import toolchains_as_dict
from .quality import run_quality_gate
from .recovery import classify_recovery
from .memory import migrate_legacy_json
@dataclass(frozen=True)
class RuntimeConfig:
    repository:Path; memory_path:Path; max_inventory_files:int=20000
class Runtime:
    def __init__(self,config:RuntimeConfig): self.config=config; self.memory=EngineeringMemory(config.memory_path)
    def discover(self):
        inv=inspect_repository(self.config.repository,max_files=self.config.max_inventory_files)
        toolchains=toolchains_as_dict(self.config.repository)
        self.memory.append("repository_inventory",{"file_count":len(inv.files),"languages":inv.languages,"truncated":inv.truncated,"toolchains":toolchains})
        return {"inventory":inv,"toolchains":toolchains}
    def plan(self,tasks:list[Task],completed:set[str]|None=None):
        ordered=plan_tasks(tasks,completed); self.memory.append("task_plan",{"task_ids":[t.id for t in ordered]}); return ordered
    def execute(self,task:Task,patches:list[FilePatch],*,high_risk_authorized:bool=False):
        paths=execute_task_patches(self.config.repository,task,patches,high_risk_authorized=high_risk_authorized)
        self.memory.append("task_execution",{"task_id":task.id,"changed_paths":paths,"risk":task.risk})
        return paths
    def quality(self,changed_paths:list[str]):
        result=run_quality_gate(self.config.repository,changed_paths)
        self.memory.append("quality_gate",result)
        return result
    def migrate_memory(self,legacy_path:Path):
        result=migrate_legacy_json(self.memory,legacy_path)
        self.memory.append("memory_migration_result",result)
        return result
    def recover(self,*,failure_kind:str,attempts:int,risk:str,validation_failed:bool=False):
        decision=classify_recovery(failure_kind=failure_kind,attempts=attempts,risk=risk,validation_failed=validation_failed)
        result={"action":decision.action,"reason":decision.reason,"retry_allowed":decision.retry_allowed}
        self.memory.append("recovery_decision",result)
        return result
    def transition(self,state:str,evidence:GateEvidence,*,risk:str="normal"):
        result=next_state(state,evidence,risk=risk); self.memory.append("state_transition",{"from":state,"to":result,"risk":risk}); return result
