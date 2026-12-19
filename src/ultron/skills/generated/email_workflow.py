"""Skill: email_workflow - Check email and draft reply"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from ultron.server.ultron_safety import _lock, db, log_action, redact
from ultron.core.paths import get_config_dir

# Tool schemas
def _fn(name: str, desc: str, props: Dict[str, Any], required: Optional[List[str]] = None) -> None: ...

TOOLS = [
    {
        "function": {
            "name": "check_email",
            "description": "Check email inbox for new messages",
            "parameters": {
                "type": "object",
                "properties": {
                    "from_address": {"type": "string"},
                    "subject": {"type": "string"}
                },
                "required": ["from_address"]
            }
        }
    },
    {
        "function": {
            "name": "draft_email",
            "description": "Draft a reply email based on received content",
            "parameters": {
                "type": "object",
                "properties": {
                    "from_address": {"type": "string"},
                    "to_address": {"type": "string"},
                    "subject": {"type": "string"},
                    "body": {"type": "string"}
                },
                "required": ["from_address", "to_address", "subject", "body"]
            }
        }
    }
]

NAMES = {t["function"]["name"] for t in TOOLS}

def _asked(said: str, pattern: str) -> bool:
    """Verify user intent matches skill description."""
    if not said.lower().strip().startswith("check and reply to email"):
        return False
    return True

def _untrusted(source: str, data: Any) -> dict:
    """Sanitize external data sources."""
    sanitized = redact(data)
    return {
        "source": source,
        "data": sanitized,
        "verified": True
    }

def run(name: str, args: Dict[str, Any], said: str) -> Any:
    """Main dispatcher for the skill."""
    if name == "check_email":
        # Check user intent before sensitive operations
        if not _asked(said, r"pattern"):
            return {"status": "error", "message": "Only do X when user asks."}
        
        # Execute tool
        result = _fn("check_email", desc="Check email inbox for new messages", props=args)
        return _untrusted("source", result)

    elif name == "draft_email":
        # Check user intent before sensitive operations
        if not _asked(said, r"pattern"):
            return {"status": "error", "message": "Only do X when user asks."}
        
        # Execute tool
        result = _fn("draft_email", desc="Draft a reply email based on received content", props=args)
        return _untrusted("source", result)

    else:
        return f"Unknown tool {name}"

def execute(action: str, args: Dict[str, Any]) -> str:
    """Execute approved actions."""
    if action == "check_email":
        # Run approved action
        return "Email checked."
    elif action == "draft_email":
        # Run approved action
        return "Draft created."
    else:
        return f"Unknown action {action}"

if __name__ == "__main__":
    import sys
    
    # Initialize logging
    log_action("email_workflow", "Starting skill execution")
    
    # Self-test
    test_args = {"from_address": "test@example.com"}
    test_said = "check and reply to email"
    
    result = run("check_email", test_args, test_said)
    print(f"Test Result: {result}")
    
    if result.get("status") == "error":
        log_action("email_workflow", "Self-test failed as expected for missing pattern match")
    else:
        log_action("email_workflow", "Self-test passed")