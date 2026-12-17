#!/usr/bin/env python3
"""
Ultron Installation Verification — Comprehensive health check.
Run: python verify_installation.py
"""

import sys
import os
import json
import subprocess
import requests
import time
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Tuple

ROOT = Path(__file__).parent
OPENJARVIS_DIR = Path.home() / ".openjarvis"
VENV_PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"

class Colors:
    HEADER = '\033[95m'
    CYAN = '\033[96m'
    BLUE = '\033[94m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    BOLD = '\033[1m'
    UNDERLINE = '\033[4m'
    END = '\033[0m'

def print_header(text: str):
    print(f"\n{Colors.HEADER}{Colors.BOLD}{'='*60}{Colors.END}")
    print(f"{Colors.HEADER}{Colors.BOLD}  {text}{Colors.END}")
    print(f"{Colors.HEADER}{Colors.BOLD}{'='*60}{Colors.END}\n")

def print_section(text: str):
    print(f"\n{Colors.CYAN}{Colors.BOLD}▶ {text}{Colors.END}")

def print_check(name: str, passed: bool, details: str = ""):
    status = f"{Colors.GREEN}✓ PASS{Colors.END}" if passed else f"{Colors.RED}✗ FAIL{Colors.END}"
    print(f"  {status}  {name}")
    if details:
        color = Colors.GREEN if passed else Colors.RED
        print(f"    {color}→ {details}{Colors.END}")

def run_cmd(cmd: List[str], cwd: Path = None, timeout: int = 30, shell: bool = False) -> Tuple[bool, str]:
    try:
        result = subprocess.run(cmd, cwd=str(cwd or ROOT), capture_output=True, text=True, timeout=timeout, shell=shell)
        return result.returncode == 0, result.stdout.strip()
    except subprocess.TimeoutExpired:
        return False, "Timeout"
    except Exception as e:
        return False, str(e)

class Verifier:
    def __init__(self):
        self.results = {}
        self.total = 0
        self.passed = 0

    def check(self, name: str, passed: bool, details: str = "") -> bool:
        self.total += 1
        if passed:
            self.passed += 1
        self.results[name] = {"passed": passed, "details": details}
        print_check(name, passed, details)
        return passed

    def print_summary(self):
        print_header("VERIFICATION SUMMARY")
        print(f"  Total Checks: {self.total}")
        print(f"  {Colors.GREEN}Passed: {self.passed}{Colors.END}")
        print(f"  {Colors.RED}Failed: {self.total - self.passed}{Colors.END}")
        print(f"  Success Rate: {Colors.BOLD}{self.passed/self.total*100:.0f}%{Colors.END}")

        if self.passed == self.total:
            print(f"\n{Colors.GREEN}{Colors.BOLD}🎉 ALL CHECKS PASSED — Ultron is ready!{Colors.END}")
        else:
            print(f"\n{Colors.YELLOW}{Colors.BOLD}⚠ Some checks failed — review above{Colors.END}")

        return self.passed == self.total

def main():
    v = Verifier()

    print(f"""
{Colors.CYAN}{Colors.BOLD}
   ____                  _ ____              _
  / __ \                (_) __ \            | |
 | |  | |_ __ ___  _ __ _| |__) |___  _   _| |_ ___
 | |  | | '_ ` _ \| '_ \ |  _  // _ \| | | | __/ _ \
 | |__| | | | | | | | | | | | \ \ (_) | |_| | ||  __/
  \____/|_| |_| |_|_| |_|_|_|  \_\___/ \__,_|\__\___|
{Colors.END}
{Colors.BOLD}Ultron Installation Verification{Colors.END}
{Colors.CYAN}Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}{Colors.END}
""")

    # =========================================================================
    # 1. CORE DEPENDENCIES
    # =========================================================================
    print_section("Core Dependencies")

    # Python
    python_ok, py_ver = run_cmd([sys.executable, "--version"])
    v.check("Python", python_ok, f"Version: {py_ver}")

    # uv
    uv_ok, uv_ver = run_cmd(["uv", "--version"])
    v.check("uv package manager", uv_ok, uv_ver)

    # Node.js
    node_ok, node_ver = run_cmd(["node", "--version"])
    v.check("Node.js", node_ok, node_ver)

    # npm
    npm_ok, npm_ver = run_cmd(["npm", "--version"], shell=True)
    v.check("npm", npm_ok, npm_ver)

    # Ollama
    ollama_ok, ollama_ver = run_cmd(["ollama", "--version"], shell=True)
    v.check("Ollama", ollama_ok, ollama_ver)

    # OmniRoute
    omni_ok, omni_ver = run_cmd(["omniroute", "--version"], shell=True)
    v.check("OmniRoute", omni_ok, omni_ver)

    # =========================================================================
    # 2. PYTHON ENVIRONMENT & PACKAGES
    # =========================================================================
    print_section("Python Environment")

    # Venv exists
    venv_exists = VENV_PYTHON.exists()
    v.check("Virtual environment", venv_exists, str(VENV_PYTHON) if venv_exists else "Not found")

    # Key packages
    packages = [
        ("ultron", "Ultron CLI"),
        ("fastapi", "FastAPI"),
        ("uvicorn", "Uvicorn"),
        ("faster_whisper", "faster-whisper"),
        ("edge_tts", "edge-tts"),
        ("openwakeword", "openWakeWord"),
        ("onnxruntime", "ONNX Runtime"),
        ("pystray", "pystray"),
        ("PIL", "Pillow"),
        ("playwright", "Playwright"),
    ]

    for pkg, label in packages:
        ok, _ = run_cmd([str(VENV_PYTHON), "-c", f"import {pkg}"])
        v.check(label, ok)

    # =========================================================================
    # 3. CONFIGURATION FILES
    # =========================================================================
    print_section("Configuration Files")

    config_files = [
        (OPENJARVIS_DIR / "config.toml", "Main config"),
        (OPENJARVIS_DIR / "cloud-keys.env", "API keys"),
        (OPENJARVIS_DIR / "aliases.txt", "Command reference"),
        (OPENJARVIS_DIR / "briefing_template.md", "Briefing template"),
    ]

    for path, label in config_files:
        exists = path.exists()
        v.check(label, exists, str(path) if exists else "Missing")

    # Check config.toml content
    if (OPENJARVIS_DIR / "config.toml").exists():
        content = (OPENJARVIS_DIR / "config.toml").read_text()
        v.check("Config: default_model=ultron-free", "default_model = \"ultron-free\"" in content)
        v.check("Config: security profile", "profile = \"personal\"" in content)
        v.check("Config: voice settings", "[voice]" in content)

    # Check cloud-keys.env content
    if (OPENJARVIS_DIR / "cloud-keys.env").exists():
        content = (OPENJARVIS_DIR / "cloud-keys.env").read_text()
        v.check("Keys: NVIDIA_API_KEY", "NVIDIA_API_KEY=" in content and "nvapi-" in content)
        v.check("Keys: OPENROUTER_API_KEY", "OPENROUTER_API_KEY=" in content and "sk-or-" in content)
        v.check("Keys: GMAIL_ADDRESS", "GMAIL_ADDRESS=" in content and "@" in content)
        v.check("Keys: GMAIL_APP_PASSWORD", "GMAIL_APP_PASSWORD=" in content)

    # =========================================================================
    # 4. OLLAMA MODELS
    # =========================================================================
    print_section("Ollama Models")

    try:
        resp = requests.get("http://127.0.0.1:11434/api/tags", timeout=5)
        if resp.status_code == 200:
            models = [m["name"] for m in resp.json().get("models", [])]
            v.check("Ollama API reachable", True, f"{len(models)} models")
            v.check("Model: qwen3.5:2b", "qwen3.5:2b" in models, f"Available: {', '.join(models)}")
        else:
            v.check("Ollama API reachable", False, f"HTTP {resp.status_code}")
    except Exception as e:
        v.check("Ollama API reachable", False, str(e))

    # =========================================================================
    # 5. SERVICES (if running)
    # =========================================================================
    print_section("Services (Optional — Start First)")

    services = [
        ("OmniRoute", "http://localhost:20128/v1/models"),
        ("Ultron API", "http://127.0.0.1:8000/health"),
        ("Ultron HUD", "http://127.0.0.1:5173/ultron"),
    ]

    for name, url in services:
        try:
            resp = requests.get(url, timeout=3)
            healthy = resp.status_code == 200
            v.check(name, healthy, f"HTTP {resp.status_code}")
        except:
            v.check(name, False, "Not running (start with ultron_launcher.py)")

    # =========================================================================
    # 6. FRONTEND BUILD
    # =========================================================================
    print_section("Frontend")

    node_modules = ROOT / "frontend" / "node_modules"
    v.check("Frontend dependencies", node_modules.exists(), "Run 'npm install' in frontend/ if missing")

    dist = ROOT / "src" / "ultron" / "server" / "static"
    v.check("Frontend built", dist.exists(), "Run 'npm run build' in frontend/ if missing")

    # =========================================================================
    # 7. STARTUP & SHORTCUTS
    # =========================================================================
    print_section("Auto-Start & Shortcuts")

    startup_script = Path.home() / "AppData" / "Roaming" / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "start_ultron.bat"
    v.check("Startup script", startup_script.exists(), str(startup_script))

    desktop_shortcut = Path.home() / "Desktop" / "Ultron.lnk"
    v.check("Desktop shortcut", desktop_shortcut.exists(), str(desktop_shortcut))

    # =========================================================================
    # 8. CUSTOM TOOLS
    # =========================================================================
    print_section("Custom Tools")

    tools = [
        (ROOT / "ultron_launcher.py", "Launcher"),
        (ROOT / "health_monitor.py", "Health Monitor"),
        (ROOT / "backup_config.py", "Backup Config"),
        (ROOT / "tray_enhancer.py", "Tray Enhancer"),
        (ROOT / "test_voice.ps1", "Voice Test (PS)"),
        (ROOT / "skills" / "ultron_personal.py", "Personal Skills"),
        (ROOT / "automation" / "workflows.py", "Workflows"),
        (ROOT / "frontend" / "src" / "themes" / "ultron-custom.css", "Custom Theme"),
    ]

    for path, label in tools:
        v.check(label, path.exists(), str(path.relative_to(ROOT)))

    # =========================================================================
    # 9. ULTRON CLI
    # =========================================================================
    print_section("Ultron CLI")

    ok, out = run_cmd([str(VENV_PYTHON), "-m", "ultron.cli", "--help"])
    v.check("Ultron CLI accessible", ok)

    ok, out = run_cmd([str(VENV_PYTHON), "-m", "ultron.cli", "doctor"], timeout=60)
    v.check("Ultron doctor runs", ok, f"Exit code: 0" if ok else f"Failed: {out[:100]}")

    # =========================================================================
    # FINAL SUMMARY
    # =========================================================================
    all_passed = v.print_summary()

    print(f"\n{Colors.BOLD}Next Steps:{Colors.END}")
    if all_passed:
        print(f"  1. {Colors.CYAN}Start services:{Colors.END} python ultron_launcher.py start")
        print(f"  2. {Colors.CYAN}Open HUD:{Colors.END} http://127.0.0.1:5173/ultron")
        print(f"  3. {Colors.CYAN}Grant mic permission:{Colors.END} Click 🔒 → Allow")
        print(f"  4. {Colors.CYAN}Say 'Ultron'{Colors.END} to the floating orb")
        print(f"  5. {Colors.CYAN}Desktop app:{Colors.END} .venv\\Scripts\\pythonw.exe -m ultron.ultron_desktop --open")
    else:
        print(f"  {Colors.YELLOW}Review failed checks above and resolve{Colors.END}")

    print(f"\n{Colors.CYAN}Docs:{Colors.END} ~/.openjarvis/VOICE_COMMANDS.md")
    print(f"{Colors.CYAN}Logs:{Colors.END} ~/.openjarvis/desktop.log, server.log")

    return 0 if all_passed else 1

if __name__ == "__main__":
    sys.exit(main())