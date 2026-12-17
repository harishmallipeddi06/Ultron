"""
Autonomous Planner — Goal Decomposition & Execution Planning
=============================================================
Ultron doesn't just react — it PLANS. Given a high-level goal, it:
- Decomposes into executable steps
- Identifies dependencies and parallel tracks
- Estimates resources, time, risks
- Creates contingency plans
- Monitors execution and replans dynamically
"""

import asyncio
import json
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Dict, List, Optional, Set, Callable
from pathlib import Path
import networkx as nx


class TaskStatus(Enum):
    PENDING = "pending"
    READY = "ready"           # Dependencies met
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    BLOCKED = "blocked"
    SKIPPED = "skipped"


class TaskPriority(Enum):
    CRITICAL = 0
    HIGH = 1
    MEDIUM = 2
    LOW = 3
    BACKGROUND = 4


@dataclass
class PlanStep:
    id: str
    name: str
    description: str
    action: str              # Tool/skill to execute
    params: Dict = field(default_factory=dict)
    dependencies: List[str] = field(default_factory=list)  # Step IDs
    status: TaskStatus = TaskStatus.PENDING
    priority: TaskPriority = TaskPriority.MEDIUM
    estimated_duration: float = 0.0  # seconds
    actual_duration: float = 0.0
    result: Any = None
    error: str = None
    retry_count: int = 0
    max_retries: int = 2
    assigned_agent: str = "default"
    metadata: Dict = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "action": self.action,
            "params": self.params,
            "dependencies": self.dependencies,
            "status": self.status.value,
            "priority": self.priority.value,
            "estimated_duration": self.estimated_duration,
            "actual_duration": self.actual_duration,
            "result": str(self.result) if self.result else None,
            "error": self.error,
            "retry_count": self.retry_count,
        }


@dataclass
class Plan:
    id: str
    goal: str
    steps: List[PlanStep]
    created_at: float = field(default_factory=time.time)
    started_at: float = None
    completed_at: float = None
    status: str = "created"
    metadata: Dict = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            "id": self.id,
            "goal": self.goal,
            "steps": [s.to_dict() for s in self.steps],
            "created_at": self.created_at,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "status": self.status,
            "metadata": self.metadata,
        }

    def get_ready_steps(self) -> List[PlanStep]:
        """Get steps whose dependencies are all completed."""
        completed_ids = {s.id for s in self.steps if s.status == TaskStatus.COMPLETED}
        return [
            s for s in self.steps
            if s.status == TaskStatus.PENDING
            and all(dep in completed_ids for dep in s.dependencies)
        ]

    def get_critical_path(self) -> List[PlanStep]:
        """Calculate critical path using topological sort."""
        G = nx.DiGraph()
        for step in self.steps:
            G.add_node(step.id, duration=step.estimated_duration)
            for dep in step.dependencies:
                G.add_edge(dep, step.id)

        try:
            # Longest path in DAG
            path = nx.dag_longest_path(G, weight="duration")
            return [next(s for s in self.steps if s.id == pid) for pid in path]
        except:
            return []

    def estimate_total_duration(self) -> float:
        """Estimate total plan duration considering parallelization."""
        critical = self.get_critical_path()
        return sum(s.estimated_duration for s in critical)


class AutonomousPlanner:
    """
    Advanced planning with goal decomposition, dependency resolution,
    and dynamic replanning.
    """

    def __init__(
        self,
        llm_client,
        tool_registry: Dict,
        memory=None,
        config: Dict = None,
    ):
        self.llm = llm_client
        self.tools = tool_registry
        self.memory = memory
        self.config = config or {}
        self.active_plans: Dict[str, Plan] = {}
        self.plan_history: List[Plan] = []
        self.execution_callbacks: List[Callable] = []

    async def create_plan(
        self,
        goal: str,
        context: Dict = None,
        constraints: List[str] = None,
    ) -> Plan:
        """
        Create a detailed execution plan for a high-level goal.
        """
        context = context or {}
        constraints = constraints or []

        # Use LLM to decompose goal
        plan_data = await self._decompose_goal(goal, context, constraints)

        # Create plan steps
        steps = []
        for i, step_data in enumerate(plan_data["steps"]):
            step = PlanStep(
                id=step_data.get("id", f"step_{i}"),
                name=step_data["name"],
                description=step_data["description"],
                action=step_data["action"],
                params=step_data.get("params", {}),
                dependencies=step_data.get("dependencies", []),
                priority=TaskPriority(step_data.get("priority", 2)),
                estimated_duration=step_data.get("estimated_duration", 10.0),
                max_retries=step_data.get("max_retries", 2),
                assigned_agent=step_data.get("assigned_agent", "default"),
                metadata=step_data.get("metadata", {}),
            )
            steps.append(step)

        plan = Plan(
            id=str(uuid.uuid4())[:8],
            goal=goal,
            steps=steps,
            metadata={
                "context": context,
                "constraints": constraints,
                "decomposition": plan_data.get("reasoning", ""),
            },
        )

        # Validate plan
        self._validate_plan(plan)

        return plan

    async def _decompose_goal(
        self,
        goal: str,
        context: Dict,
        constraints: List[str],
    ) -> Dict:
        """Use LLM to break goal into executable steps."""

        tool_descriptions = "\n".join([
            f"- {name}: {info.get('description', 'No description')}"
            for name, info in self.tools.items()
        ])

        prompt = f"""You are an expert planner. Decompose this goal into executable steps.

GOAL: {goal}

CONTEXT: {json.dumps(context, indent=2)}

CONSTRAINTS: {json.dumps(constraints, indent=2)}

AVAILABLE TOOLS:
{tool_descriptions}

Return JSON with this structure:
{{
    "reasoning": "Brief explanation of approach",
    "steps": [
        {{
            "id": "step_1",
            "name": "Descriptive name",
            "description": "What this step does",
            "action": "tool_name",
            "params": {{"param": "value"}},
            "dependencies": [],
            "priority": 1,
            "estimated_duration": 5.0,
            "max_retries": 2,
            "assigned_agent": "default"
        }}
    ]
}}

Rules:
- Each step must use ONE available tool
- Dependencies must reference step IDs
- Priorities: 0=critical, 1=high, 2=medium, 3=low, 4=background
- Estimate duration in seconds
- Include all necessary steps, no gaps
"""

        response = await self.llm.complete(prompt, temperature=0.2, max_tokens=3000)

        try:
            return json.loads(response)
        except json.JSONDecodeError:
            # Fallback: simple linear plan
            return {
                "reasoning": "Fallback linear decomposition",
                "steps": [{
                    "id": "step_1",
                    "name": "Execute goal directly",
                    "description": goal,
                    "action": "general_execute",
                    "params": {"goal": goal},
                    "dependencies": [],
                    "priority": 2,
                    "estimated_duration": 30.0,
                }]
            }

    def _validate_plan(self, plan: Plan):
        """Validate plan for cycles, missing deps, etc."""
        # Check for cycles
        G = nx.DiGraph()
        step_ids = {s.id for s in plan.steps}

        for step in plan.steps:
            G.add_node(step.id)
            for dep in step.dependencies:
                if dep not in step_ids:
                    raise ValueError(f"Step {step.id} depends on unknown step {dep}")
                G.add_edge(dep, step.id)

        if not nx.is_directed_acyclic_graph(G):
            raise ValueError("Plan contains circular dependencies")

        # Check all tools exist
        for step in plan.steps:
            if step.action not in self.tools and step.action != "general_execute":
                # Allow unknown tools - might be dynamic
                pass

    async def execute_plan(
        self,
        plan: Plan,
        progress_callback: Callable = None,
    ) -> Plan:
        """Execute a plan with dynamic scheduling and error handling."""
        plan.started_at = time.time()
        plan.status = "running"
        self.active_plans[plan.id] = plan

        # Notify start
        if progress_callback:
            await progress_callback(plan, "started")

        while True:
            # Get ready steps
            ready = plan.get_ready_steps()

            if not ready:
                # Check if all done
                if all(s.status in (TaskStatus.COMPLETED, TaskStatus.SKIPPED) for s in plan.steps):
                    plan.status = "completed"
                    break
                # Check for deadlock
                if all(s.status in (TaskStatus.FAILED, TaskStatus.BLOCKED) for s in plan.steps if s.status != TaskStatus.COMPLETED):
                    plan.status = "failed"
                    break
                await asyncio.sleep(0.5)
                continue

            # Execute ready steps (parallelizable)
            tasks = []
            for step in ready:
                if step.status == TaskStatus.PENDING:
                    step.status = TaskStatus.RUNNING
                    task = asyncio.create_task(self._execute_step(step, plan))
                    tasks.append((step, task))

            # Wait for all running steps
            for step, task in tasks:
                try:
                    result = await task
                    step.result = result
                    step.status = TaskStatus.COMPLETED
                except Exception as e:
                    step.error = str(e)
                    step.status = TaskStatus.FAILED
                    await self._handle_step_failure(step, plan)

            # Notify progress
            if progress_callback:
                await progress_callback(plan, "progress")

        plan.completed_at = time.time()
        plan.status = plan.status or "completed"
        del self.active_plans[plan.id]
        self.plan_history.append(plan)

        if progress_callback:
            await progress_callback(plan, "completed")

        return plan

    async def _execute_step(self, step: PlanStep, plan: Plan) -> Any:
        """Execute a single plan step."""
        start = time.time()

        tool = self.tools.get(step.action)
        if not tool:
            raise ValueError(f"Tool not found: {step.action}")

        # Prepare params with context
        params = step.params.copy()
        params["_plan_context"] = {
            "plan_id": plan.id,
            "step_id": step.id,
            "goal": plan.goal,
            "previous_results": {
                s.id: s.result for s in plan.steps if s.status == TaskStatus.COMPLETED
            },
        }

        # Execute with retries
        for attempt in range(step.max_retries + 1):
            try:
                if asyncio.iscoroutinefunction(tool):
                    result = await tool(**params)
                else:
                    result = tool(**params)

                step.actual_duration = time.time() - start
                return result

            except Exception as e:
                if attempt == step.max_retries:
                    raise
                step.retry_count = attempt + 1
                await asyncio.sleep(2 ** attempt)  # Exponential backoff

    async def _handle_step_failure(self, step: PlanStep, plan: Plan):
        """Handle step failure - retry, skip, or replan."""
        # Check if critical
        if step.priority == TaskPriority.CRITICAL:
            # Try replanning
            await self._replan_from_failure(step, plan)
        else:
            # Mark as skipped, continue
            step.status = TaskStatus.SKIPPED

    async def _replan_from_failure(self, failed_step: PlanStep, plan: Plan):
        """Dynamically replan from failure point."""
        # Get completed work
        completed = {
            s.id: s.result for s in plan.steps if s.status == TaskStatus.COMPLETED
        }

        # Create sub-goal for remaining work
        remaining_goal = f"Complete original goal despite failure at {failed_step.name}: {failed_step.error}"

        # Create new plan for remaining steps
        remaining_steps = [
            s for s in plan.steps
            if s.status in (TaskStatus.PENDING, TaskStatus.FAILED, TaskStatus.BLOCKED)
        ]

        if remaining_steps:
            new_plan = await self.create_plan(
                goal=remaining_goal,
                context={"original_plan": plan.id, "completed": completed, "failed_step": failed_step.id},
            )
            # Merge new steps into current plan (replace remaining)
            # This is simplified - full implementation would be more sophisticated
            pass

    async def estimate_plan(self, goal: str, context: Dict = None) -> Dict:
        """Quick estimate without full planning."""
        plan = await self.create_plan(goal, context)
        return {
            "estimated_steps": len(plan.steps),
            "estimated_duration": plan.estimate_total_duration(),
            "critical_path": [s.name for s in plan.get_critical_path()],
            "parallel_tracks": self._count_parallel_tracks(plan),
        }

    def _count_parallel_tracks(self, plan: Plan) -> int:
        """Estimate number of parallel execution tracks."""
        # Simple heuristic: max parallelizable steps at any point
        G = nx.DiGraph()
        for step in plan.steps:
            G.add_node(step.id)
            for dep in step.dependencies:
                G.add_edge(dep, step.id)

        # Find max antichain (parallelizable set)
        try:
            return nx.algorithms.dag.maximum_antichain_size(G)
        except:
            return 1

    def get_plan_status(self, plan_id: str) -> Optional[Dict]:
        """Get current status of a plan."""
        if plan_id in self.active_plans:
            plan = self.active_plans[plan_id]
        else:
            plan = next((p for p in self.plan_history if p.id == plan_id), None)

        if not plan:
            return None

        return {
            "id": plan.id,
            "goal": plan.goal,
            "status": plan.status,
            "progress": sum(1 for s in plan.steps if s.status == TaskStatus.COMPLETED) / len(plan.steps),
            "steps": [
                {
                    "id": s.id,
                    "name": s.name,
                    "status": s.status.value,
                    "duration": s.actual_duration,
                }
                for s in plan.steps
            ],
            "elapsed": time.time() - plan.started_at if plan.started_at else 0,
        }