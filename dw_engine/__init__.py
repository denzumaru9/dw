"""DW deterministic engineering runtime foundation."""
from .contracts import Task,TaskStatus,ValidationResult,ReviewResult
from .runtime import Runtime,RuntimeConfig
from .execution import execute_task_patches,ExecutionDenied
from .patches import FilePatch,PatchError
from .quality import run_quality_gate,QualityGateError
__all__=["Task","TaskStatus","ValidationResult","ReviewResult","Runtime","RuntimeConfig","execute_task_patches","ExecutionDenied","FilePatch","PatchError","run_quality_gate","QualityGateError","EngineeringPipeline","PipelineResult"]

from .pipeline import EngineeringPipeline,PipelineResult
