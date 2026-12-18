"""Skill: email_workflow - Check email and draft reply"""

from __future__ import annotations

import logging
import os
import json
from typing import Any, Optional

from ultron.server.ultron_safety import _lock, db, log_action, redact
from ultron.core.paths import get_config_dir

# Tool schemas
def _fn(name: str, desc: str, props: dict[str, Any], required: Optional[list[str]] = None) -> dict:
    return {
        "function": {
            "name": name,
            "description": desc,
            "parameters": props,
            "required": required or []
        }
    }

TOOLS = [
    _fn("check_email", "Check email inbox and retrieve messages", {"message_id": str}),
    _fn("draft_email", "Draft a reply email based on retrieved content", {
        "to": str,
        "subject": str,
        "body": str,
        "cc": Optional[str],
        "bcc": Optional[str]
    })
]

NAMES = {"check_email", "draft_email"}

def _asked(said: str, pattern: str) -> bool:
    if not said.lower().strip().startswith(pattern):
        return False
    # Allow partial matches for trigger phrases like "check and reply to email"
    if "email workflow" in said.lower():
        return True
    return True

def _untrusted(source: str, data: Any) -> dict:
    result = {
        "source": source,
        "data": redact(data),
        "timestamp": db.get_timestamp()
    }
    log_action("email_workflow", "check_email", result)
    return result

def run(name: str, args: dict[str, Any], said: str) -> Any:
    if name == "check_email":
        # Check user intent before sensitive operations
        if not _asked(said, r"pattern"):
            return {"status": "error", "message": "Only do check_email when user asks."}
        
        try:
            with _lock("email_workflow"):
                result = db.execute("check_email", args)
                return _untrusted("source", result)
        except Exception as e:
            log_action("email_workflow", "check_email", {"error": str(e)})
            return {"status": "error", "message": f"Failed to check email: {str(e)}"}

    elif name == "draft_email":
        # Check user intent before sensitive operations
        if not _asked(said, r"pattern"):
            return {"status": "error", "message": "Only do draft_email when user asks."}
        
        try:
            with _lock("email_workflow"):
                result = db.execute("draft_email", args)
                return _untrusted("source", result)
        except Exception as e:
            log_action("email_workflow", "draft_email", {"error": str(e)})
            return {"status": "error", "message": f"Failed to draft email: {str(e)}"}

    else:
        return f"Unknown tool {name}"

def execute(action: str, args: dict[str, Any]) -> str:
    if action == "check_email":
        return "Email checked."
    elif action == "draft_email":
        return "Draft created."
    return f"Unknown action {action}"

if __name__ == "__main__":
    # Self-test
    test_args = {"message_id": "msg_123"}
    test_said = "check and reply to email"
    
    result = run("check_email", test_args, test_said)
    print(f"Check result: {result}")
    
    result = run("draft_email", {"to": "user@example.com"}, test_said)
    print(f"Draft result: {result}")
    
    # Verify tool names
    assert "check_email" in NAMES
    assert "draft_email" in NAMES
    assert len(NAMES) == 2
    
    # Verify safety gates
    assert _asked("check and reply to email", r"pattern") is True
    assert _asked("just checking", r"pattern") is False