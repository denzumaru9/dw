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
    def execute(self,task:Task,patches:list[FilePatch]):
        paths=execute_task_patches(self.config.repository,task,patches)
        self.memory.append("task_execution",{"task_id":task.id,"changed_paths":paths,"risk":task.risk})
        return paths
    def quality(self,changed_paths:list[str]):
        result=run_quality_gate(self.config.repository,changed_paths)
        self.memory.append("quality_gate",result)
        return result
    def transition(self,state:str,evidence:GateEvidence,*,risk:str="normal"):
        result=next_state(state,evidence,risk=risk); self.memory.append("state_transition",{"from":state,"to":result,"risk":risk}); return result
