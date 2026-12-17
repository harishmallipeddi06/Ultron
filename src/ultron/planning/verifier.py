"""Verifier — Adversarial Outcome Verification.

For every action/plan step: predict outcome → act → observe → verify.
Uses a separate "critic" model to adversarially check results.
Catches hallucinations, partial failures, silent errors.
"""

from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from ultron.core.paths import get_config_dir
from ultron.memory.vector_store import search_memories

CONFIG_DIR = get_config_dir()
VERIFIER_DB = CONFIG_DIR / "verifications.db"

LOCAL_URL = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
VERIFIER_MODEL = os.environ.get("ULTRON_VERIFIER_MODEL", "qwen3.5:2b")
# Can use a different, more critical model
CRITIC_MODEL = os.environ.get("ULTRON_CRITIC_MODEL", VERIFIER_MODEL)

_lock = threading.Lock()


@dataclass
class VerificationResult:
    passed: bool
    confidence: float  # 0-1
    issues: list[str]  # What went wrong
    suggestions: list[str]  # How to fix
    evidence: dict[str, Any]  # Supporting data


def _get_db() -> Any:
    import sqlite3
    VERIFIER_DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(VERIFIER_DB, timeout=30)
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript("""
        CREATE TABLE IF NOT EXISTS verifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            action_pattern TEXT NOT NULL,
            predicted_outcome TEXT NOT NULL,
            actual_outcome TEXT NOT NULL,
            passed INTEGER NOT NULL,
            confidence REAL NOT NULL,
            issues TEXT,
            suggestions TEXT,
            ts REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_ver_action ON verifications(action_pattern);
        CREATE INDEX IF NOT EXISTS idx_ver_ts ON verifications(ts);
    """)
    return con


VERIFIER_SYSTEM = """You are Ultron's verification critic. Your job is to ADVERSARIALLY check if an action actually succeeded.

Given:
1. The intended action and its predicted outcome
2. The actual tool result / observation
3. Any verification criteria specified

You must:
- Be SKEPTICAL: Assume failure unless proven otherwise
- Check for: hallucinations, partial results, silent errors, wrong data, incomplete actions
- Look for discrepancies between predicted and actual
- Consider: Did the tool actually do what was asked? Is the result usable? Are there error signs?

Output JSON:
{
  "passed": true/false,
  "confidence": 0.0-1.0,
  "issues": ["specific problem 1", "specific problem 2"],
  "suggestions": ["fix 1", "fix 2"],
  "evidence": {"key": "supporting data"}
}

Be harsh but fair. If uncertain, say so with lower confidence."""


def _llm_verify(predicted: str, actual: str, criteria: str, action_pattern: str) -> VerificationResult:
    """Call critic model to verify outcome."""
    prompt = f"""Action: {action_pattern}
Predicted Outcome: {predicted}
Actual Result: {actual}
Verification Criteria: {criteria}

Verify if the action actually succeeded. Be adversarial."""

    try:
        r = httpx.post(
            f"{LOCAL_URL}/api/chat",
            json={
                "model": CRITIC_MODEL,
                "stream": False,
                "think": False,
                "messages": [
                    {"role": "system", "content": VERIFIER_SYSTEM},
                    {"role": "user", "content": prompt},
                ],
                "options": {"temperature": 0.1, "num_ctx": 8192},
            },
            timeout=30,
        )
        r.raise_for_status()
        content = r.json().get("message", {}).get("content", "").strip()

        import re
        match = re.search(r"\{.*\}", content, re.DOTALL)
        if match:
            data = json.loads(match.group(0))
            return VerificationResult(
                passed=data.get("passed", False),
                confidence=data.get("confidence", 0.5),
                issues=data.get("issues", []),
                suggestions=data.get("suggestions", []),
                evidence=data.get("evidence", {}),
            )
    except Exception as e:
        return VerificationResult(False, 0.0, [f"Verifier error: {e}"], [], {})

    return VerificationResult(False, 0.0, ["Failed to parse verifier output"], [], {})


def verify_action(
    action_pattern: str,
    predicted_outcome: str,
    actual_outcome: str,
    verification_criteria: str = "",
) -> VerificationResult:
    """Verify an action outcome adversarially."""
    # Use LLM critic
    result = _llm_verify(predicted_outcome, actual_outcome, verification_criteria, action_pattern)

    # Log verification
    with _lock, _get_db() as con:
        con.execute(
            """
            INSERT INTO verifications (action_pattern, predicted_outcome, actual_outcome, passed, confidence, issues, suggestions, ts)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                action_pattern,
                predicted_outcome[:1000],
                actual_outcome[:1000],
                1 if result.passed else 0,
                result.confidence,
                json.dumps(result.issues),
                json.dumps(result.suggestions),
                time.time(),
            ),
        )

    return result


def verify_plan_step(
    plan_id: str,
    subgoal_id: str,
    predicted: str,
    actual: str,
    criteria: str,
) -> VerificationResult:
    """Verify a plan subgoal completion."""
    action_pattern = f"plan:{plan_id}:subgoal:{subgoal_id}"
    return verify_action(action_pattern, predicted, actual, criteria)


def get_verification_history(action_pattern: str, limit: int = 50) -> list[dict[str, Any]]:
    """Get recent verifications for an action pattern."""
    with _get_db() as con:
        rows = con.execute(
            "SELECT predicted_outcome, actual_outcome, passed, confidence, issues, suggestions, ts FROM verifications WHERE action_pattern = ? ORDER BY ts DESC LIMIT ?",
            (action_pattern, limit),
        ).fetchall()

    return [
        {
            "predicted": r[0],
            "actual": r[1],
            "passed": bool(r[2]),
            "confidence": r[3],
            "issues": json.loads(r[4] or "[]"),
            "suggestions": json.loads(r[5] or "[]"),
            "ts": r[6],
        }
        for r in rows
    ]


def get_verification_stats(action_pattern: str) -> dict[str, Any]:
    """Get verification statistics for an action pattern."""
    with _get_db() as con:
        row = con.execute(
            "SELECT COUNT(*), SUM(passed), AVG(confidence) FROM verifications WHERE action_pattern = ?",
            (action_pattern,),
        ).fetchone()
        total, passed, avg_conf = row[0] or 0, row[1] or 0, row[2] or 0

        issue_rows = con.execute(
            "SELECT issues FROM verifications WHERE action_pattern = ? AND passed = 0",
            (action_pattern,),
        ).fetchall()

    # Aggregate common issues
    issue_counts = {}
    for (issues_json,) in issue_rows:
        for issue in json.loads(issues_json or "[]"):
            issue_counts[issue] = issue_counts.get(issue, 0) + 1

    return {
        "total_verifications": total,
        "passed": passed,
        "failed": total - passed,
        "pass_rate": passed / total if total > 0 else 0,
        "avg_confidence": avg_conf,
        "common_issues": sorted(issue_counts.items(), key=lambda x: x[1], reverse=True)[:10],
    }


def should_retry(verification: VerificationResult, max_retries: int = 2, attempt: int = 0) -> tuple[bool, str | None]:
    """Decide if a failed verification should trigger retry with suggestion."""
    if verification.passed:
        return False, None

    if attempt >= max_retries:
        return False, None

    # Retry if verifier has specific suggestions and decent confidence
    if verification.suggestions and verification.confidence > 0.4:
        return True, verification.suggestions[0]

    return False, None


class VerificationGate:
    """Context manager that verifies an action and handles retries."""

    def __init__(
        self,
        action_pattern: str,
        predicted_outcome: str,
        verification_criteria: str = "",
        max_retries: int = 2,
        on_fail: str = "escalate",  # escalate, retry, skip
    ):
        self.action_pattern = action_pattern
        self.predicted_outcome = predicted_outcome
        self.verification_criteria = verification_criteria
        self.max_retries = max_retries
        self.on_fail = on_fail
        self.attempt = 0
        self.last_result: VerificationResult | None = None

    def verify(self, actual_outcome: str) -> VerificationResult:
        self.last_result = verify_action(
            self.action_pattern,
            self.predicted_outcome,
            actual_outcome,
            self.verification_criteria,
        )
        return self.last_result

    def should_continue(self) -> tuple[bool, str | None]:
        """Returns (should_retry, suggestion_or_escalation_reason)."""
        if not self.last_result:
            return False, "No verification performed"

        if self.last_result.passed:
            return False, None

        retry, suggestion = should_retry(self.last_result, self.max_retries, self.attempt)
        if retry:
            self.attempt += 1
            return True, suggestion

        # Max retries exceeded or no good suggestion
        if self.on_fail == "escalate":
            return False, f"Escalate: {self.last_result.issues}"
        elif self.on_fail == "skip":
            return False, "Skip (verification failed but configured to skip)"
        return False, "Stop (verification failed)"


def batch_verify(results: list[dict[str, Any]]) -> list[VerificationResult]:
    """Verify multiple action results in batch."""
    return [
        verify_action(
            r.get("action_pattern", "unknown"),
            r.get("predicted", ""),
            r.get("actual", ""),
            r.get("criteria", ""),
        )
        for r in results
    ]


if __name__ == "__main__":
    # Test
    result = verify_action(
        "tool:web_search",
        "Found current bitcoin price: $67,420",
        "Bitcoin price is $67,420 as of 2024-01-15 (source: CoinGecko)",
        "Price should be current, from reliable source, in USD",
    )
    print(f"Passed: {result.passed}, Confidence: {result.confidence}")
    print(f"Issues: {result.issues}")
    print(f"Suggestions: {result.suggestions}")

    # Test failure case
    result2 = verify_action(
        "tool:send_email",
        "Email sent to user@example.com",
        "Tool failed: SMTP authentication error",
        "Email should be delivered",
    )
    print(f"\nPassed: {result2.passed}, Confidence: {result2.confidence}")
    print(f"Issues: {result2.issues}")

    print("\nStats:", get_verification_stats("tool:web_search"))