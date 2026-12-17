"""Skill: email_workflow - Check email and draft reply"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

from ultron.server.ultron_safety import _lock, db, log_action, redact
from ultron.core.paths import get_config_dir

# Tool schemas
def _fn(name: str, desc: str, props: Dict[str, Any], required: Optional[List[str]] = None) -> Dict[str, Any]:
    return {
        "function": {
            "name": name,
            "description": desc,
            "parameters": props,
            "required": required or []
        }
    }

TOOLS = [
    _fn("check_email", "Check email inbox and retrieve messages", {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Search query or filter criteria"
            },
            "from": {
                "type": "string",
                "description": "Filter by sender email address"
            },
            "subject": {
                "type": "string",
                "description": "Filter by subject line"
            }
        },
        "required": ["query"]
    },
    _fn("draft_email", "Compose and draft a new email message", {
        "type": "object",
        "properties": {
            "to": {
                "type": "string",
                "description": "Recipient email address"
            },
            "subject": {
                "type": "string",
                "description": "Email subject line"
            },
            "body": {
                "type": "string",
                "description": "Email body content"
            }
        },
        "required": ["to", "subject", "body"]
    }
]

NAMES = {"check_email", "draft_email"}

def _asked(said: str, pattern: str) -> bool:
    if not said or not pattern:
        return False
    # Simple intent matching for safety gates
    return any(pattern in s.lower() for s in [said])

def _untrusted(source: str, data: Any) -> dict:
    return {
        "source": source,
        "data": redact(data),
        "timestamp": db.get_timestamp(),
        "user_id": db.get_current_user_id()
    }

def run(name: str, args: Dict[str, Any], said: str) -> Any:
    if name == "check_email":
        # Safety gate: Check user intent before sensitive operations
        if not _asked(said, r"email workflow"):
            return {"status": "error", "message": "Only do email workflow when user asks."}
        
        try:
            result = db.execute("check_email", args)
            return _untrusted("source", result)
        except Exception as e:
            log_action("email_workflow", "check_email", str(e))
            return {"status": "error", "message": f"Failed to check email: {str(e)}"}

    elif name == "draft_email":
        # Safety gate: Check user intent before sensitive operations
        if not _asked(said, r"email workflow"):
            return {"status": "error", "message": "Only do email workflow when user asks."}
        
        try:
            result = db.execute("draft_email", args)
            return _untrusted("source", result)
        except Exception as e:
            log_action("email_workflow", "draft_email", str(e))
            return {"status": "error", "message": f"Failed to draft email: {str(e)}"}

    else:
        return f"Unknown tool {name}"

def execute(action: str, args: Dict[str, Any]) -> str:
    if action == "check_email":
        return "Email checked."
    elif action == "draft_email":
        return "Email drafted."
    return f"Unknown action {action}"

if __name__ == "__main__":
    # Self-test
    test_args = {"query": "test", "from": "test@test.com"}
    result = run("check_email", test_args, "Check and reply to email")
    print(f"Result: {result}")
    
    test_args2 = {"to": "user@example.com", "subject": "Test", "body": "Hello"}
    result2 = run("draft_email", test_args2, "email workflow")
    print(f"Result: {result2}")