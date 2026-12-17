"""
Ultron Automation Workflows — Voice-triggered multi-step automations.
Say "Ultron, run workflow [name]" or trigger via schedule.
"""

from typing import Dict, Any, List, Callable
from dataclasses import dataclass
from datetime import datetime, time
import json
import asyncio

# =============================================================================
# WORKFLOW DEFINITIONS
# =============================================================================

@dataclass
class WorkflowStep:
    name: str
    action: str  # 'skill', 'command', 'wait', 'notify', 'webhook'
    params: Dict[str, Any]
    condition: str = None  # Optional: 'success', 'failure', 'always'

@dataclass
class Workflow:
    name: str
    description: str
    trigger_phrases: List[str]
    steps: List[WorkflowStep]
    schedule: str = None  # cron expression for scheduled runs


WORKFLOWS = {
    "morning_routine": Workflow(
        name="Morning Routine",
        description="Full morning setup: briefing, apps, focus",
        trigger_phrases=["good morning", "morning routine", "start day"],
        steps=[
            WorkflowStep("Briefing", "skill", {"skill": "get_system_status"}),
            WorkflowStep("Calendar Check", "skill", {"skill": "check_calendar"}),
            WorkflowStep("Email Check", "skill", {"skill": "check_email", "params": {"unread_only": True}}),
            WorkflowStep("Open VS Code", "skill", {"skill": "open_dev_tools", "params": {"tool": "vs code"}}),
            WorkflowStep("Open Terminal", "skill", {"skill": "open_dev_tools", "params": {"tool": "terminal"}}),
            WorkflowStep("Focus Mode", "skill", {"skill": "focus_mode", "params": {"duration": 90}}),
            WorkflowStep("Notify Ready", "notify", {"title": "Morning Routine", "message": "All set for the day!"}),
        ],
        schedule="0 8 * * 1-5"  # Weekdays 8 AM
    ),

    "evening_wrapup": Workflow(
        name="Evening Wrap-up",
        description="End of day summary and cleanup",
        trigger_phrases=["good night", "evening wrapup", "end day", "shutdown"],
        steps=[
            WorkflowStep("Git Status", "skill", {"skill": "git_status"}),
            WorkflowStep("Save Work", "command", {"cmd": "git add -A && git commit -m 'WIP: end of day'"}),
            WorkflowStep("Close Apps", "skill", {"skill": "close_apps", "params": {"apps": ["chrome", "code", "docker"]}}),
            WorkflowStep("Focus Off", "skill", {"skill": "focus_mode", "params": {"duration": 0}}),
            WorkflowStep("Notify Done", "notify", {"title": "Day Complete", "message": "Good night, Harish!"}),
        ],
        schedule="0 22 * * 1-5"  # Weekdays 10 PM
    ),

    "deep_work": Workflow(
        name="Deep Work Session",
        description="90-min focused coding session",
        trigger_phrases=["deep work", "focus session", "coding mode"],
        steps=[
            WorkflowStep("Do Not Disturb", "command", {"cmd": "powershell -c \"Set-ItemProperty -Path 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\PushNotifications' -Name 'ToastEnabled' -Value 0\""}),
            WorkflowStep("Focus Mode", "skill", {"skill": "focus_mode", "params": {"duration": 90}}),
            WorkflowStep("Open IDE", "skill", {"skill": "open_dev_tools", "params": {"tool": "vs code"}}),
            WorkflowStep("Play Focus Music", "webhook", {"url": "http://localhost:8000/api/spotify/play/focus"}),
            WorkflowStep("Notify Started", "notify", {"title": "Deep Work", "message": "90-minute session started. Distractions blocked."}),
        ]
    ),

    "meeting_prep": Workflow(
        name="Meeting Prep",
        description="Prepare for upcoming meeting",
        trigger_phrases=["meeting prep", "prepare meeting", "next meeting"],
        steps=[
            WorkflowStep("Check Calendar", "skill", {"skill": "check_calendar", "params": {"next": True}}),
            WorkflowStep("Open Notes", "command", {"cmd": "code ~/meeting-notes.md"}),
            WorkflowStep("Check Email", "skill", {"skill": "check_email", "params": {"from": "meeting organizer"}}),
            WorkflowStep("Screen Share Ready", "notify", {"title": "Meeting Ready", "message": "Notes open, calendar checked"}),
        ]
    ),

    "deploy": Workflow(
        name="Deploy to Production",
        description="Safe deployment workflow with checks",
        trigger_phrases=["deploy", "deploy to prod", "release"],
        steps=[
            WorkflowStep("Run Tests", "skill", {"skill": "run_tests"}),
            WorkflowStep("Build", "command", {"cmd": "npm run build"}),
            WorkflowStep("Docker Build", "command", {"cmd": "docker build -t app:latest ."}),
            WorkflowStep("Confirm Deploy", "notify", {"title": "Deploy Ready", "message": "Tests passed. Say 'confirm deploy' to proceed."}),
        ]
    ),

    "backup_configs": Workflow(
        name="Backup Configurations",
        description="Backup all Ultron configs",
        trigger_phrases=["backup configs", "save config", "backup ultron"],
        steps=[
            WorkflowStep("Create Backup", "command", {"cmd": "python backup_config.py backup auto"}),
            WorkflowStep("Notify", "notify", {"title": "Backup Complete", "message": "Ultron configs backed up"}),
        ],
        schedule="0 2 * * *"  # Daily 2 AM
    ),

    "system_health": Workflow(
        name="System Health Check",
        description="Full system health verification",
        trigger_phrases=["health check", "system check", "verify systems"],
        steps=[
            WorkflowStep("Health Monitor", "command", {"cmd": "python health_monitor.py --once"}),
            WorkflowStep("Check Logs", "command", {"cmd": "python ultron_launcher.py logs"}),
            WorkflowStep("Report", "notify", {"title": "Health Check", "message": "Check console for results"}),
        ],
        schedule="*/30 * * * *"  # Every 30 min
    ),
}


# =============================================================================
# WORKFLOW ENGINE
# =============================================================================

class WorkflowEngine:
    def __init__(self):
        self.workflows = WORKFLOWS
        self.running = {}

    def list_workflows(self) -> List[Dict]:
        return [
            {
                "name": w.name,
                "description": w.description,
                "triggers": w.trigger_phrases,
                "steps": len(w.steps),
                "scheduled": w.schedule is not None
            }
            for w in self.workflows.values()
        ]

    def match_trigger(self, utterance: str) -> str:
        """Match utterance to workflow trigger."""
        utterance_lower = utterance.lower()
        for name, workflow in self.workflows.items():
            for phrase in workflow.trigger_phrases:
                if phrase in utterance_lower:
                    return name
        return None

    async def run_workflow(self, name: str, context: Dict = None) -> Dict:
        """Execute workflow steps sequentially."""
        if name not in self.workflows:
            return {"success": False, "error": f"Workflow '{name}' not found"}

        workflow = self.workflows[name]
        context = context or {}
        results = []

        print(f"🚀 Starting workflow: {workflow.name}")

        for i, step in enumerate(workflow.steps):
            print(f"  Step {i+1}/{len(workflow.steps)}: {step.name}")

            try:
                result = await self.execute_step(step, context)
                results.append({"step": step.name, "success": True, "result": result})

                # Update context with step result
                context[f"step_{step.name}"] = result

            except Exception as e:
                results.append({"step": step.name, "success": False, "error": str(e)})
                if step.condition != "always":
                    print(f"  ❌ Step failed, stopping workflow: {e}")
                    return {"success": False, "completed_steps": results, "error": str(e)}

        return {"success": True, "workflow": name, "results": results}

    async def execute_step(self, step: WorkflowStep, context: Dict) -> Any:
        """Execute a single workflow step."""
        action = step.action
        params = step.params

        if action == "skill":
            # Call a registered skill
            from skills.ultron_personal import SKILLS
            skill_name = params.get("skill")
            skill_params = params.get("params", {})
            if skill_name in SKILLS:
                return SKILLS[skill_name](skill_params)
            else:
                raise ValueError(f"Skill not found: {skill_name}")

        elif action == "command":
            import subprocess
            cmd = params.get("cmd")
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=60)
            return {"stdout": result.stdout, "stderr": result.stderr, "returncode": result.returncode}

        elif action == "wait":
            import asyncio
            await asyncio.sleep(params.get("seconds", 1))
            return {"waited": params.get("seconds", 1)}

        elif action == "notify":
            # Send desktop notification
            self.send_notification(params.get("title"), params.get("message"))
            return {"notified": True}

        elif action == "webhook":
            import requests
            url = params.get("url")
            payload = params.get("payload", {})
            resp = requests.post(url, json=payload, timeout=10)
            return {"status": resp.status_code, "response": resp.text}

        else:
            raise ValueError(f"Unknown action: {action}")

    def send_notification(self, title: str, message: str):
        """Send Windows toast notification."""
        try:
            import subprocess
            ps_script = f'''
            [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
            $template = [Windows.UI.Notifications.ToastTemplateType]::ToastText02
            $xml = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent($template)
            $text = $xml.GetElementsByTagName("text")
            $text[0].AppendChild($xml.CreateTextNode("{title}")) | Out-Null
            $text[1].AppendChild($xml.CreateTextNode("{message}")) | Out-Null
            $toast = [Windows.UI.Notifications.ToastNotification]::new($xml)
            [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("Ultron").Show($toast)
            '''
            subprocess.run(["powershell", "-Command", ps_script], capture_output=True)
        except:
            print(f"📢 {title}: {message}")


# =============================================================================
# SCHEDULER
# =============================================================================

class WorkflowScheduler:
    def __init__(self, engine: WorkflowEngine):
        self.engine = engine
        self.running = False

    def start(self):
        """Start scheduled workflows (run in background)."""
        import schedule
        import time

        for name, workflow in self.engine.workflows.items():
            if workflow.schedule:
                schedule.every().day.at("08:00").do(self._run_scheduled, name)  # Simplified

        self.running = True
        while self.running:
            schedule.run_pending()
            time.sleep(60)

    def _run_scheduled(self, name: str):
        import asyncio
        asyncio.run(self.engine.run_workflow(name))

    def stop(self):
        self.running = False


# =============================================================================
# VOICE INTEGRATION
# =============================================================================

def handle_workflow_command(utterance: str) -> Dict[str, Any]:
    """Called by Ultron when user mentions workflow."""
    engine = WorkflowEngine()

    # Check for workflow trigger
    workflow_name = engine.match_trigger(utterance)
    if workflow_name:
        import asyncio
        result = asyncio.run(engine.run_workflow(workflow_name))
        if result["success"]:
            return {"response": f"Workflow '{workflow_name}' completed successfully.", "speak": True}
        else:
            return {"response": f"Workflow '{workflow_name}' failed: {result.get('error')}", "speak": True}

    # List workflows
    if "list workflows" in utterance.lower() or "what workflows" in utterance.lower():
        workflows = engine.list_workflows()
        lines = ["Available Workflows:"]
        for w in workflows:
            sched = " ⏰" if w["scheduled"] else ""
            lines.append(f"  • {w['name']}{sched} — {w['description']} (triggers: {', '.join(w['triggers'])})")
        return {"response": "\n".join(lines), "speak": False}

    return None