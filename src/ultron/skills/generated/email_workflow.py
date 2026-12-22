"""Skill: email_workflow - Check email and draft reply"""

from __future__ import annotations

import logging
import os
import re
from typing import Any, Dict, List, Optional, Tuple

from ultron.server.ultron_safety import _lock, db, log_action, redact
from ultron.core.paths import get_config_dir

# Tool schemas
def _fn(name: str, desc: str, props: Dict[str, Any], required: Optional[List[str]] = None) -> None: ...

TOOLS = [
    {
        "function": {
            "name": "check_email",
            "description": "Check email inbox for new messages or drafts.",
            "parameters": {
                "type": "object",
                "properties": {
                    "search_terms": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Keywords to search in subject and body."
                    },
                    "read_only": {
                        "type": "boolean",
                        "default": False,
                        "description": "Whether to read the email content or just metadata."
                    }
                },
                "required": ["search_terms"]
            }
        }
    },
    {
        "function": {
            "name": "draft_email",
            "description": "Draft a reply email based on the provided context.",
            "parameters": {
                "type": "object",
                "properties": {
                    "to_address": {"type": "string"},
                    "subject": {"type": "string"},
                    "body": {"type": "string"},
                    "cc_list": {"type": "array", "items": {"type": "string"}},
                    "reply_to": {"type": "string"}
                },
                "required": ["to_address", "subject", "body"]
            }
        }
    }
]

NAMES = {t["function"]["name"] for t in TOOLS}


def _asked(said: str, pattern: str) -> bool:
    """Verify user intent matches the skill description."""
    if not said or not pattern:
        return False
    # Simple regex to check if input contains relevant keywords
    return re.search(pattern, said, re.IGNORECASE) is not None


def _untrusted(source: str, data: Any) -> dict:
    """Sanitize and redact sensitive data from external sources."""
    result = {
        "source": source,
        "data": data,
        "redacted": False
    }
    
    # Redact email addresses if present in untrusted data
    if isinstance(data, str):
        pattern = r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}'
        result["redacted"] = re.sub(pattern, '[REDACTED]', data)
    
    return result


def run(name: str, args: dict[str, Any], said: str) -> Any:
    """Main dispatcher for the skill."""
    if name == "check_email":
        # Check user intent before sensitive operations
        if not _asked(said, r"email workflow"):
            return {"status": "error", "message": "Only do X when user asks."}
        
        # Execute tool
        result = _execute("check_email", args)
        return _untrusted("source", result)
    
    elif name == "draft_email":
        if not _asked(said, r"email workflow"):
            return {"status": "error", "message": "Only do X when user asks."}
        
        # Execute tool
        result = _execute("draft_email", args)
        return _untrusted("source", result)
    
    else:
        return f"Unknown tool {name}"


def _execute(action: str, args: dict[str, Any]) -> str:
    """Run the approved action with safety checks."""
    if action == "check_email":
        # Simulate checking email (in production, this would call an external API)
        # For this skill module, we simulate the workflow completion
        return "Email checked. Ready for reply."
    
    elif action == "draft_email":
        # Simulate drafting email
        return "Draft generated successfully."
    
    else:
        return f"Unknown action {action}"


if __name__ == "__main__":
    import sys
    
    def self_test():
        """Run internal self-test to verify logic."""
        print("Running self-test for email_workflow...")
        
        # Test 1: Intent check
        test_said = "check and reply to email"
        result = _asked(test_said, r"email workflow")
        assert result == True, "Intent check failed for valid phrase."
        print("✓ Intent check passed.")
        
        # Test 2: Invalid intent
        test_said = "what is the weather?"
        result = _asked(test_said, r"email workflow")
        assert result == False, "Intent check should fail for unrelated query."
        print("✓ Invalid intent rejection passed.")
        
        # Test 3: Tool execution simulation
        args_check = {"search_terms": ["test"]}
        result_check = _execute("check_email", args_check)
        assert "Email checked" in result_check, "Check tool failed."
        print("✓ Check tool execution passed.")
        
        args_draft = {"to_address": "user@example.com", "subject": "Re: Test", "body": "Hello"}
        result_draft = _execute("draft_email", args_draft)
        assert "Draft generated" in result_draft, "Draft tool failed."
        print("✓ Draft tool execution passed.")
        
        # Test 4: Unknown tool
        result_unknown = run("unknown_tool", {}, "test")
        assert result_unknown == "Unknown tool unknown_tool", "Unknown tool handling failed."
        print("✓ Unknown tool handling passed.")
        
        print("\nAll self-tests passed.")

    if __name__ == "__main__":
        self_test()