"""Dependency-aware deterministic task planner."""
from .contracts import Task
class PlanningError(ValueError): pass
def plan_tasks(tasks:list[Task],completed:set[str]|None=None)->list[Task]:
    completed=set(completed or ()); by_id={t.id:t for t in tasks}
    if len(by_id)!=len(tasks): raise PlanningError("Task identifiers must be unique.")
    for task in tasks:
        missing=set(task.depends_on)-(set(by_id)|completed)
        if missing: raise PlanningError(f"Unknown dependencies for {task.id}: {sorted(missing)}")
    pending={k:v for k,v in by_id.items() if k not in completed}; result=[]
    while pending:
        ready=sorted((t for t in pending.values() if set(t.depends_on)<=completed),key=lambda t:t.id)
        if not ready: raise PlanningError("Dependency cycle detected.")
        for task in ready: result.append(task); completed.add(task.id); pending.pop(task.id)
    return result
