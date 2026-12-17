#!/usr/bin/env python3
"""
Ultron Launcher — Unified start/stop/status for all Ultron components.
Run: python ultron_launcher.py [start|stop|restart|status|logs]
"""

import subprocess
import sys
import os
import time
import signal
import json
import requests
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional
import threading
import webbrowser

ROOT = Path(__file__).parent
VENV_PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
VENV_PYTHONW = ROOT / ".venv" / "Scripts" / "pythonw.exe"
OPENJARVIS_DIR = Path.home() / ".openjarvis"

class Colors:
    CYAN = '\033[96m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    MAGENTA = '\033[95m'
    BLUE = '\033[94m'
    BOLD = '\033[1m'
    END = '\033[0m'

def print_banner():
    print(f"""
{Colors.CYAN}{Colors.BOLD}
   ____                  _ ____              _
  / __ \                (_) __ \            | |
 | |  | |_ __ ___  _ __ _| |__) |___  _   _| |_ ___
 | |  | | '_ ` _ \| '_ \ |  _  // _ \| | | | __/ _ \
 | |__| | | | | | | | | | | | \ \ (_) | |_| | ||  __/
  \____/|_| |_| |_|_| |_|_|_|  \_\___/ \__,_|\__\___|
{Colors.END}
{Colors.MAGENTA}   Ultron Launcher v1.0 — Personal AI Assistant{Colors.END}
""")

def run_cmd(cmd: List[str], cwd: Path = None, background: bool = False) -> subprocess.Popen:
    """Run command, optionally in background."""
    kwargs = {"cwd": str(cwd or ROOT)}
    if background:
        if sys.platform == "win32":
            kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        return subprocess.Popen(cmd, **kwargs)
    else:
        return subprocess.run(cmd, **kwargs, capture_output=True, text=True)

def check_port(port: int) -> bool:
    """Check if port is listening."""
    import socket
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return True
    except:
        return False

def get_pid(port: int) -> Optional[int]:
    """Get PID listening on port (Windows)."""
    try:
        result = subprocess.run(
            ["netstat", "-ano"], capture_output=True, text=True
        )
        for line in result.stdout.splitlines():
            if f":{port} " in line and "LISTENING" in line:
                parts = line.split()
                return int(parts[-1])
    except:
        pass
    return None

def kill_pid(pid: int):
    """Kill process by PID."""
    try:
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True)
        else:
            os.kill(pid, signal.SIGTERM)
    except:
        pass

class Service:
    def __init__(self, name: str, port: int, start_cmd: List[str],
                 health_url: str = None, cwd: Path = None, env: Dict = None):
        self.name = name
        self.port = port
        self.start_cmd = start_cmd
        self.health_url = health_url
        self.cwd = cwd
        self.env = env or {}
        self.process = None

    def is_running(self) -> bool:
        return check_port(self.port)

    def start(self) -> bool:
        if self.is_running():
            print(f"  {Colors.YELLOW}⚠{Colors.END} {self.name} already running on port {self.port}")
            return True

        env = os.environ.copy()
        env.update(self.env)

        print(f"  {Colors.CYAN}▶{Colors.END} Starting {self.name}...")
        self.process = run_cmd(self.start_cmd, cwd=self.cwd, background=True)

        # Wait for port to be ready
        for i in range(30):
            time.sleep(1)
            if self.is_running():
                print(f"  {Colors.GREEN}✓{Colors.END} {self.name} started on port {self.port}")
                return True

        print(f"  {Colors.RED}✗{Colors.END} {self.name} failed to start")
        return False

    def stop(self):
        pid = get_pid(self.port)
        if pid:
            print(f"  {Colors.YELLOW}■{Colors.END} Stopping {self.name} (PID: {pid})...")
            kill_pid(pid)
            time.sleep(1)
            if not self.is_running():
                print(f"  {Colors.GREEN}✓{Colors.END} {self.name} stopped")
            else:
                print(f"  {Colors.RED}✗{Colors.END} {self.name} still running")
        else:
            print(f"  {Colors.YELLOW}⚠{Colors.END} {self.name} not running")

    def health(self) -> Dict:
        status = {
            "name": self.name,
            "port": self.port,
            "running": self.is_running(),
            "healthy": False,
            "details": {}
        }

        if self.health_url and status["running"]:
            try:
                resp = requests.get(self.health_url, timeout=3)
                status["healthy"] = resp.status_code == 200
                status["details"] = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {"status": resp.text}
            except Exception as e:
                status["details"] = {"error": str(e)}

        return status

SERVICES = [
    Service(
        name="OmniRoute",
        port=20128,
        start_cmd=["omniroute", "--no-open"],
        health_url="http://localhost:20128/v1/models",
        env={"OMNIROUTE_SERVER_HOST": "127.0.0.1", "REQUIRE_API_KEY": "false"}
    ),
    Service(
        name="Ultron API",
        port=8000,
        start_cmd=[str(VENV_PYTHON), "-m", "ultron.cli", "serve"],
        health_url="http://127.0.0.1:8000/health",
        cwd=ROOT
    ),
    Service(
        name="Ultron HUD",
        port=5173,
        start_cmd=[str(VENV_PYTHON), "-m", "ultron.cli", "gui"],
        health_url="http://127.0.0.1:5173/ultron",
        cwd=ROOT
    ),
]

class UltronLauncher:
    def __init__(self):
        self.services = SERVICES

    def start_all(self):
        print_banner()
        print(f"{Colors.BOLD}Starting Ultron Stack...{Colors.END}\n")

        for svc in self.services:
            svc.start()
            time.sleep(2)

        print(f"\n{Colors.GREEN}{Colors.BOLD}✓ All services started{Colors.END}")
        self.print_status()
        print(f"\n{Colors.CYAN}HUD:{Colors.END} http://127.0.0.1:5173/ultron")
        print(f"{Colors.CYAN}API:{Colors.END} http://127.0.0.1:8000")
        print(f"{Colors.CYAN}OmniRoute:{Colors.END} http://localhost:20128")

    def stop_all(self):
        print_banner()
        print(f"{Colors.BOLD}Stopping Ultron Stack...{Colors.END}\n")

        for svc in reversed(self.services):
            svc.stop()

        print(f"\n{Colors.GREEN}{Colors.BOLD}✓ All services stopped{Colors.END}")

    def restart_all(self):
        self.stop_all()
        time.sleep(2)
        self.start_all()

    def status(self):
        print_banner()
        print(f"{Colors.BOLD}Ultron Stack Status{Colors.END}\n")
        self.print_status()

    def print_status(self):
        print(f"{'Service':<20} {'Port':<8} {'Running':<10} {'Healthy':<10} Details")
        print("─" * 80)

        for svc in self.services:
            health = svc.health()
            running = "🟢 Yes" if health["running"] else "🔴 No"
            healthy = "🟢 Yes" if health["healthy"] else "🔴 No" if health["running"] else "⚪ N/A"
            details = ""
            if health["details"]:
                if "error" in health["details"]:
                    details = f"Error: {health['details']['error'][:40]}"
                elif "status" in health["details"]:
                    details = health["details"]["status"][:40]
                elif "data" in health["details"]:
                    details = f"{len(health['details']['data'])} models"

            print(f"{health['name']:<20} {health['port']:<8} {running:<10} {healthy:<10} {details}")

        # Check Ollama
        try:
            resp = requests.get("http://127.0.0.1:11434/api/tags", timeout=2)
            models = len(resp.json().get("models", []))
            print(f"{'Ollama':<20} {'11434':<8} {'🟢 Yes':<10} {'🟢 Yes':<10} {models} models")
        except:
            print(f"{'Ollama':<20} {'11434':<8} {'🔴 No':<10} {'⚪ N/A':<10} Not responding")

    def logs(self, service: str = None, lines: int = 50):
        log_dir = OPENJARVIS_DIR
        log_files = {
            "desktop": log_dir / "desktop.log",
            "server": log_dir / "server.log",
        }

        if service and service in log_files:
            self._tail_log(log_files[service], lines)
        else:
            for name, path in log_files.items():
                print(f"\n{Colors.BOLD}=== {name.upper()} LOG ==={Colors.END}")
                self._tail_log(path, lines)

    def _tail_log(self, path: Path, lines: int):
        if not path.exists():
            print(f"  {Colors.YELLOW}No log file: {path}{Colors.END}")
            return
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.readlines()
            for line in content[-lines:]:
                print(f"  {line.rstrip()}")
        except Exception as e:
            print(f"  {Colors.RED}Error reading log: {e}{Colors.END}")

    def open_hud(self):
        webbrowser.open("http://127.0.0.1:5173/ultron")
        print(f"{Colors.GREEN}Opened HUD in browser{Colors.END}")

    def open_omniroute(self):
        webbrowser.open("http://localhost:20128")
        print(f"{Colors.GREEN}Opened OmniRoute dashboard{Colors.END}")

def main():
    launcher = UltronLauncher()

    if len(sys.argv) < 2:
        print("Usage: python ultron_launcher.py [start|stop|restart|status|logs|hud|omniroute]")
        return

    cmd = sys.argv[1].lower()

    if cmd == "start":
        launcher.start_all()
    elif cmd == "stop":
        launcher.stop_all()
    elif cmd == "restart":
        launcher.restart_all()
    elif cmd == "status":
        launcher.status()
    elif cmd == "logs":
        service = sys.argv[2] if len(sys.argv) > 2 else None
        launcher.logs(service)
    elif cmd == "hud":
        launcher.open_hud()
    elif cmd == "omniroute":
        launcher.open_omniroute()
    else:
        print(f"Unknown command: {cmd}")

if __name__ == "__main__":
    main()