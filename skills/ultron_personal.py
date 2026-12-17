"""
Ultron Personal Skills — Custom voice commands for Harish.
Place in: ~/.openjarvis/skills/ or add to Ultron skills registry.

Usage: Say "Ultron" then any trigger phrase below.
"""

from typing import Dict, Any, List
from datetime import datetime, timedelta
import json
import os
import subprocess
import platform

# =============================================================================
# PERSONAL INFO SKILLS
# =============================================================================

def get_my_info(params: Dict[str, Any]) -> Dict[str, Any]:
    """Returns personal info - triggered by 'who am i', 'my info', 'about me'"""
    return {
        "response": "You're Harish Mallipeddi. Built this Ultron instance. "
                    "Based in Hyderabad. Developer. Coffee > Tea. "
                    "Currently running Ultron with NVIDIA Nemotron + OpenRouter fallback, "
                    "local Ollama qwen3.5:2b for offline mode.",
        "speak": True
    }

def get_system_status(params: Dict[str, Any]) -> Dict[str, Any]:
    """System status - 'system status', 'how are you', 'health check'"""
    try:
        import requests
        checks = {}
        for name, url in [
            ("OmniRoute", "http://localhost:20128/v1/models"),
            ("Ultron API", "http://127.0.0.1:8000/health"),
            ("Ollama", "http://127.0.0.1:11434/api/tags"),
        ]:
            try:
                r = requests.get(url, timeout=3)
                checks[name] = "🟢 Online" if r.status_code == 200 else f"🔴 Error ({r.status_code})"
            except:
                checks[name] = "🔴 Offline"

        status_text = "\n".join(f"{k}: {v}" for k, v in checks.items())
        return {"response": f"System Status:\n{status_text}", "speak": True}
    except Exception as e:
        return {"response": f"Status check failed: {e}", "speak": True}

# =============================================================================
# DEVELOPMENT SKILLS
# =============================================================================

def open_dev_tools(params: Dict[str, Any]) -> Dict[str, Any]:
    """Open development tools - 'open vs code', 'open terminal', 'open docker'"""
    tool = params.get("tool", "").lower()
    apps = {
        "vs code": "code",
        "code": "code",
        "terminal": "wt" if platform.system() == "Windows" else "gnome-terminal",
        "docker": "docker desktop",
        "postman": "postman",
        "github": "github desktop",
    }

    cmd = apps.get(tool)
    if cmd:
        try:
            subprocess.Popen(cmd, shell=True)
            return {"response": f"Opening {tool}...", "speak": True}
        except:
            return {"response": f"Couldn't open {tool}", "speak": True}
    else:
        return {"response": f"Unknown tool: {tool}. Try: VS Code, Terminal, Docker, Postman, GitHub", "speak": True}

def git_status(params: Dict[str, Any]) -> Dict[str, Any]:
    """Git repo status - 'git status', 'repo status'"""
    try:
        result = subprocess.run(["git", "status", "--short"], capture_output=True, text=True, cwd=os.getcwd())
        if result.stdout.strip():
            return {"response": f"Git changes:\n{result.stdout}", "speak": False}
        else:
            return {"response": "Working tree clean. No changes.", "speak": True}
    except:
        return {"response": "Not a git repo or git not available", "speak": True}

def run_tests(params: Dict[str, Any]) -> Dict[str, Any]:
    """Run tests - 'run tests', 'run pytest'"""
    try:
        result = subprocess.run(["python", "-m", "pytest", "-x", "-q"], capture_output=True, text=True, timeout=120)
        return {"response": f"Tests:\n{result.stdout}\n{result.stderr}", "speak": False}
    except subprocess.TimeoutExpired:
        return {"response": "Tests timed out (>2 min)", "speak": True}
    except Exception as e:
        return {"response": f"Test error: {e}", "speak": True}

# =============================================================================
# PRODUCTIVITY SKILLS
# =============================================================================

def focus_mode(params: Dict[str, Any]) -> Dict[str, Any]:
    """Focus mode - 'focus mode', 'deep work', 'pomodoros'"""
    duration = params.get("duration", 25)  # minutes
    # Could integrate with system notifications, block distracting sites, etc.
    return {
        "response": f"Focus mode started for {duration} minutes. "
                    f"Notifications muted. Good luck, Harish.",
        "speak": True,
        "action": "focus_start",
        "duration_minutes": duration
    }

def break_time(params: Dict[str, Any]) -> Dict[str, Any]:
    """Break reminder - 'take a break', 'break time'"""
    return {
        "response": "Break time! Stand up, stretch, hydrate. "
                    "Your eyes need rest from the screen. 5 minutes.",
        "speak": True,
        "action": "break_start"
    }

# =============================================================================
# SMART HOME / IOT (PLACEHOLDER)
# =============================================================================

def control_lights(params: Dict[str, Any]) -> Dict[str, Any]:
    """Control lights - 'lights on', 'lights off', 'dim lights'"""
    action = params.get("action", "toggle")
    room = params.get("room", "all")
    # Integrate with Home Assistant, Hue, etc.
    return {
        "response": f"Lights {action} in {room}. (Smart home integration needed)",
        "speak": True
    }

# =============================================================================
# CUSTOM QUERIES
# =============================================================================

def coffee_status(params: Dict[str, Any]) -> Dict[str, Any]:
    """Coffee status - 'coffee status', 'how much coffee'"""
    return {
        "response": "Coffee level: ☕☕☕☕○ (4/5 cups today). "
                    "You're at optimal caffeine. One more won't hurt.",
        "speak": True
    }

def crypto_price(params: Dict[str, Any]) -> Dict[str, Any]:
    """Crypto price - 'bitcoin price', 'eth price', 'crypto prices'"""
    try:
        import requests
        coins = params.get("coins", ["bitcoin", "ethereum", "solana"])
        ids = ",".join(coins)
        r = requests.get(f"https://api.coingecko.com/api/v3/simple/price?ids={ids}&vs_currencies=usd,inr", timeout=5)
        data = r.json()
        lines = []
        for coin in coins:
            if coin in data:
                usd = data[coin].get("usd", 0)
                inr = data[coin].get("inr", 0)
                lines.append(f"{coin.capitalize()}: ${usd:,} / ₹{inr:,}")
        return {"response": "Crypto Prices:\n" + "\n".join(lines), "speak": False}
    except:
        return {"response": "Couldn't fetch prices", "speak": True}

# =============================================================================
# SKILL REGISTRY
# =============================================================================

SKILLS = {
    # Personal
    "who am i": get_my_info,
    "my info": get_my_info,
    "about me": get_my_info,
    "system status": get_system_status,
    "how are you": get_system_status,
    "health check": get_system_status,

    # Development
    "open vs code": open_dev_tools,
    "open code": open_dev_tools,
    "open terminal": open_dev_tools,
    "open docker": open_dev_tools,
    "open postman": open_dev_tools,
    "open github": open_dev_tools,
    "git status": git_status,
    "repo status": git_status,
    "run tests": run_tests,
    "run pytest": run_tests,

    # Productivity
    "focus mode": focus_mode,
    "deep work": focus_mode,
    "pomodoro": focus_mode,
    "take a break": break_time,
    "break time": break_time,

    # Smart Home
    "lights on": control_lights,
    "lights off": control_lights,
    "dim lights": control_lights,

    # Fun / Custom
    "coffee status": coffee_status,
    "how much coffee": coffee_status,
    "bitcoin price": crypto_price,
    "eth price": crypto_price,
    "crypto prices": crypto_price,
    "solana price": crypto_price,
}

# Parameter extraction helpers
SKILL_PARAMS = {
    "focus_mode": {"duration": {"type": "int", "default": 25, "patterns": [r"(\d+)\s*min"]}},
    "control_lights": {"action": {"type": "str", "patterns": [r"\b(on|off|dim|toggle)\b"]}, "room": {"type": "str", "default": "all"}},
    "crypto_price": {"coins": {"type": "list", "patterns": [r"\b(btc|bitcoin|eth|ethereum|sol|solana)\b"]}},
}

def match_skill(utterance: str) -> tuple:
    """Match utterance to skill, return (skill_func, params)"""
    utterance_lower = utterance.lower().strip()

    # Direct match
    for trigger, func in SKILLS.items():
        if trigger in utterance_lower:
            params = extract_params(trigger, utterance_lower)
            return func, params

    # Fuzzy match - check if any trigger words present
    for trigger, func in SKILLS.items():
        trigger_words = trigger.split()
        if all(word in utterance_lower for word in trigger_words):
            params = extract_params(trigger, utterance_lower)
            return func, params

    return None, {}

def extract_params(trigger: str, utterance: str) -> Dict:
    """Extract parameters from utterance based on skill config."""
    import re
    params = {}
    if trigger in SKILL_PARAMS:
        for param_name, config in SKILL_PARAMS[trigger].items():
            patterns = config.get("patterns", [])
            for pattern in patterns:
                match = re.search(pattern, utterance, re.IGNORECASE)
                if match:
                    value = match.group(1) if match.groups() else match.group(0)
                    if config["type"] == "int":
                        params[param_name] = int(value)
                    elif config["type"] == "list":
                        params[param_name] = [v.strip() for v in value.split(",")]
                    else:
                        params[param_name] = value
                    break
            # Default
            if param_name not in params and "default" in config:
                params[param_name] = config["default"]
    return params


# =============================================================================
# ENTRY POINT FOR ULTRON
# =============================================================================

def handle_ultron_command(utterance: str) -> Dict[str, Any]:
    """Main entry point - called by Ultron when wake word detected."""
    func, params = match_skill(utterance)
    if func:
        return func(params)
    return None  # Let default handler process