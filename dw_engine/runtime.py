"""Minimal composition root for DW's deterministic subsystems."""
from dataclasses import dataclass
from pathlib import Path
from .autonomy import GateEvidence,next_state
from .contracts import Task
from .memory import EngineeringMemory
from .planning import plan_tasks
from .repository import inspect_repository
@dataclass(frozen=True)
class RuntimeConfig:
    repository:Path; memory_path:Path; max_inventory_files:int=20000
class Runtime:
    def __init__(self,config:RuntimeConfig): self.config=config; self.memory=EngineeringMemory(config.memory_path)
    def discover(self):
        inv=inspect_repository(self.config.repository,max_files=self.config.max_inventory_files)
        self.memory.append("repository_inventory",{"file_count":len(inv.files),"languages":inv.languages,"truncated":inv.truncated}); return inv
    def plan(self,tasks:list[Task],completed:set[str]|None=None):
        ordered=plan_tasks(tasks,completed); self.memory.append("task_plan",{"task_ids":[t.id for t in ordered]}); return ordered
    def transition(self,state:str,evidence:GateEvidence,*,risk:str="normal"):
        result=next_state(state,evidence,risk=risk); self.memory.append("state_transition",{"from":state,"to":result,"risk":risk}); return result
