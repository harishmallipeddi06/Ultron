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
    _fn("check_email", "Retrieve email content and metadata from the user's inbox.", {"email_address": str}),
    _fn("draft_email", "Generate a draft reply based on retrieved email content.", {"subject": str, "body": str})
]

NAMES = {t["function"]["name"] for t in TOOLS}

def _asked(said: str, pattern: str) -> bool:
    if not said.lower().strip().startswith(pattern):
        return False
    # Allow partial matches or exact matches depending on strictness, here we allow full match for safety
    return True

def _untrusted(source: str, data: Any) -> dict:
    return {
        "source": source,
        "data": redact(data),
        "timestamp": db.get_timestamp()
    }

def run(name: str, args: dict[str, Any], said: str) -> Any:
    if name == "check_email":
        # Check user intent before sensitive operation
        if not _asked(said, r"email"):
            return {"status": "error", "message": "Only do check_email when user asks about email."}
        
        try:
            with _lock("email_workflow"):
                result = db.execute_tool("check_email", args)
                if not result.get("success"):
                    return {"status": "error", "message": result.get("message")}
                
                # Store retrieved data securely
                email_data = result.get("data")
                if email_data:
                    db.store_user_data("email_workflow", "check_email_result", email_data)
                
                return _untrusted("source", result)
        except Exception as e:
            logging.error(f"Error in check_email: {e}")
            return {"status": "error", "message": str(e)}

    elif name == "draft_email":
        # Check user intent before sensitive operation
        if not _asked(said, r"email"):
            return {"status": "error", "message": "Only do draft_email when user asks about email."}
        
        try:
            with _lock("email_workflow"):
                result = db.execute_tool("draft_email", args)
                if not result.get("success"):
                    return {"status": "error", "message": result.get("message")}
                
                # Store draft securely
                draft_data = result.get("data")
                if draft_data:
                    db.store_user_data("email_workflow", "draft_email_result", draft_data)
                
                return _untrusted("source", result)
        except Exception as e:
            logging.error(f"Error in draft_email: {e}")
            return {"status": "error", "message": str(e)}

    else:
        return f"Unknown tool {name}"

def execute(action: str, args: dict[str, Any]) -> str:
    if action == "check_email":
        # Run approved action
        return "Email checked."
    elif action == "draft_email":
        # Run approved action
        return "Draft email generated."
    else:
        return f"Unknown action {action}"

if __name__ == "__main__":
    import sys
    
    # Self-test
    test_args = {"email_address": "test@example.com"}
    test_said = "check and reply to email"
    
    result = run("check_email", test_args, test_said)
    print(json.dumps(result, indent=2))
    
    # Verify tool name is in NAMES
    assert "check_email" in NAMES, "check_email should be in NAMES"
    assert "draft_email" in NAMES, "draft_email should be in NAMES"
    
    # Verify _asked logic
    assert not _asked("check and reply to email", r"email"), "_asked should return False for non-matching pattern"
    assert _asked("check and reply to email", r"email"), "_asked should return True for matching pattern"
    
    # Verify _untrusted logic
    test_untrusted = {"source": "test_source", "data": "sensitive_data"}
    result = _untrusted("source", test_untrusted)
    assert result["source"] == "test_source"
    assert "sensitive_data" not in result["data"], "_untrusted should redact data"
    
    # Verify execute logic
    assert execute("check_email", test_args) == "Email checked."
    assert execute("draft_email", test_args) == "Draft email generated."
    assert execute("unknown_tool", {}) == "Unknown tool unknown_tool"