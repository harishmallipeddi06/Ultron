#!/usr/bin/env python3
"""
Ultron Health Monitor — Continuous monitoring with alerts.
Run: python health_monitor.py [--interval 60] [--webhook URL]
"""

import requests
import time
import json
import sys
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List
import threading
import argparse

OPENJARVIS_DIR = Path.home() / ".openjarviss"
LOG_FILE = OPENJARVIS_DIR / "health_monitor.log"

CHECKS = {
    "OmniRoute": {
        "url": "http://localhost:20128/v1/models",
        "timeout": 5,
        "critical": True
    },
    "Ultron API": {
        "url": "http://127.0.0.1:8000/health",
        "timeout": 5,
        "critical": True
    },
    "Ultron HUD": {
        "url": "http://127.0.0.1:5173/ultron",
        "timeout": 5,
        "critical": False
    },
    "Ollama": {
        "url": "http://127.0.0.1:11434/api/tags",
        "timeout": 5,
        "critical": True
    },
}

class HealthMonitor:
    def __init__(self, interval: int = 60, webhook: str = None):
        self.interval = interval
        self.webhook = webhook
        self.running = False
        self.history: List[Dict] = []
        self.max_history = 100

    def log(self, msg: str, level: str = "INFO"):
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"[{timestamp}] [{level}] {msg}"
        print(line)
        with open(LOG_FILE, "a") as f:
            f.write(line + "\n")

    def check_service(self, name: str, config: Dict) -> Dict:
        result = {
            "name": name,
            "timestamp": datetime.now().isoformat(),
            "healthy": False,
            "response_time_ms": None,
            "error": None
        }

        start = time.time()
        try:
            resp = requests.get(config["url"], timeout=config["timeout"])
            result["response_time_ms"] = round((time.time() - start) * 1000, 2)
            result["healthy"] = resp.status_code == 200
            if not result["healthy"]:
                result["error"] = f"HTTP {resp.status_code}"
        except requests.exceptions.Timeout:
            result["error"] = "Timeout"
        except requests.exceptions.ConnectionError:
            result["error"] = "Connection refused"
        except Exception as e:
            result["error"] = str(e)

        return result

    def run_checks(self) -> Dict:
        results = {}
        all_healthy = True
        critical_failed = []

        for name, config in CHECKS.items():
            result = self.check_service(name, config)
            results[name] = result

            status = "🟢" if result["healthy"] else "🔴"
            rt = f"{result['response_time_ms']}ms" if result["response_time_ms"] else "N/A"
            err = f" — {result['error']}" if result['error'] else ""

            self.log(f"{status} {name}: {rt}{err}", "ERROR" if not result["healthy"] else "INFO")

            if not result["healthy"]:
                all_healthy = False
                if config["critical"]:
                    critical_failed.append(name)

        # Overall status
        overall = "HEALTHY" if all_healthy else "DEGRADED" if not critical_failed else "CRITICAL"
        self.log(f"Overall: {overall}", "WARN" if not all_healthy else "INFO")

        # Send webhook if configured and issues
        if self.webhook and not all_healthy:
            self.send_alert(results, overall)

        # Save history
        self.history.append({
            "timestamp": datetime.now().isoformat(),
            "overall": overall,
            "checks": results
        })
        if len(self.history) > self.max_history:
            self.history = self.history[-self.max_history:]

        return {"overall": overall, "checks": results}

    def send_alert(self, results: Dict, overall: str):
        try:
            payload = {
                "text": f"🚨 Ultron Health Alert: {overall}",
                "blocks": [
                    {"type": "section", "text": {"type": "mrkdwn", "text": f"*Ultron Health Monitor*\nStatus: {overall}"}}
                ]
            }
            for name, result in results.items():
                if not result["healthy"]:
                    payload["blocks"].append({
                        "type": "section",
                        "text": {"type": "mrkdwn", "text": f"❌ *{name}*: {result['error']}"}
                    })
            requests.post(self.webhook, json=payload, timeout=5)
        except:
            pass

    def start(self):
        self.running = True
        self.log(f"Health monitor started (interval: {self.interval}s)")

        while self.running:
            self.run_checks()
            time.sleep(self.interval)

    def stop(self):
        self.running = False
        self.log("Health monitor stopped")

    def get_status(self) -> Dict:
        if not self.history:
            return {"overall": "UNKNOWN", "checks": {}}
        return self.history[-1]

def main():
    parser = argparse.ArgumentParser(description="Ultron Health Monitor")
    parser.add_argument("--interval", type=int, default=60, help="Check interval in seconds")
    parser.add_argument("--webhook", type=str, help="Webhook URL for alerts (Slack/Discord)")
    parser.add_argument("--once", action="store_true", help="Run once and exit")
    parser.add_argument("--status", action="store_true", help="Print current status and exit")
    args = parser.parse_args()

    monitor = HealthMonitor(interval=args.interval, webhook=args.webhook)

    if args.status:
        # Load last status from log
        if LOG_FILE.exists():
            with open(LOG_FILE) as f:
                lines = f.readlines()[-20:]
                for line in lines:
                    print(line.rstrip())
        return

    if args.once:
        result = monitor.run_checks()
        print(json.dumps(result, indent=2))
        return

    try:
        monitor.start()
    except KeyboardInterrupt:
        monitor.stop()

if __name__ == "__main__":
    main()