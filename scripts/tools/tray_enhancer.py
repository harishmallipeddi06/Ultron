#!/usr/bin/env python3
"""
Ultron System Tray Enhancer — Rich tray menu with status, quick actions.
Run: python tray_enhancer.py
"""

import sys
import os
import threading
import time
import requests
import subprocess
import webbrowser
from pathlib import Path
from datetime import datetime

try:
    import pystray
    from PIL import Image, ImageDraw
except ImportError:
    print("Installing pystray and pillow...")
    subprocess.run([sys.executable, "-m", "pip", "install", "pystray", "pillow"], check=True)
    import pystray
    from PIL import Image, ImageDraw


ROOT = Path(__file__).parent
OPENJARVIS_DIR = Path.home() / ".openjarvis"

# =============================================================================
# ICON GENERATION
# =============================================================================

def create_icon(state: str = "idle") -> Image.Image:
    """Generate tray icon based on state."""
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    colors = {
        "idle": (255, 26, 26),           # Ultron Red
        "listening": (0, 255, 136),      # Green
        "thinking": (255, 170, 0),       # Gold
        "speaking": (255, 26, 26),       # Red
        "offline": (128, 128, 128),      # Gray
        "error": (255, 0, 0),            # Bright Red
    }

    color = colors.get(state, colors["idle"])
    glow = tuple(min(255, c + 50) for c in color)

    # Outer glow
    for r in range(32, 20, -2):
        alpha = int(100 * (32 - r) / 12)
        draw.ellipse([r, r, size-r, size-r], fill=(*glow, alpha))

    # Main orb
    draw.ellipse([16, 16, 48, 48], fill=color)

    # Inner highlight
    draw.ellipse([20, 20, 36, 36], fill=(*glow, 100))

    # State indicator
    if state == "listening":
        # Microphone icon
        draw.rectangle([28, 20, 36, 32], fill=(255, 255, 255))
        draw.ellipse([26, 32, 38, 38], fill=(255, 255, 255))
    elif state == "thinking":
        # Gear/processing
        draw.ellipse([26, 26, 38, 38], outline=(255, 255, 255), width=2)
    elif state == "speaking":
        # Sound waves
        for i, r in enumerate([22, 26, 30]):
            draw.arc([32-r, 32-r, 32+r, 32+r], -45, 45, fill=(255, 255, 255), width=2)

    return img


# =============================================================================
# STATUS CHECKERS
# =============================================================================

def check_services() -> Dict[str, bool]:
    """Check all service statuses."""
    status = {}
    checks = {
        "OmniRoute": "http://localhost:20128/v1/models",
        "Ultron API": "http://127.0.0.1:8000/health",
        "Ultron HUD": "http://127.0.0.1:5173/ultron",
        "Ollama": "http://127.0.0.1:11434/api/tags",
    }
    for name, url in checks.items():
        try:
            r = requests.get(url, timeout=2)
            status[name] = r.status_code == 200
        except:
            status[name] = False
    return status


def get_desktop_app_pid() -> int:
    """Find Ultron desktop app process."""
    try:
        result = subprocess.run(
            ["wmic", "process", "where", "name='python.exe'", "get", "ProcessId,CommandLine"],
            capture_output=True, text=True
        )
        for line in result.stdout.splitlines():
            if "ultron_desktop" in line:
                parts = line.strip().split()
                if parts:
                    return int(parts[0])
    except:
        pass
    return None


# =============================================================================
# TRAY APPLICATION
# =============================================================================

class UltronTray:
    def __init__(self):
        self.icon = None
        self.current_state = "idle"
        self.running = True
        self.update_thread = None

    def build_menu(self):
        """Build dynamic tray menu."""
        status = check_services()
        desktop_running = get_desktop_app_pid() is not None

        # Service status items
        menu_items = [
            pystray.MenuItem("🟢 Ultron Assistant", None, enabled=False),
            pystray.Menu.SEPARATOR,
        ]

        for name, healthy in status.items():
            icon = "🟢" if healthy else "🔴"
            menu_items.append(
                pystray.MenuItem(f"{icon} {name}", None, enabled=False)
            )

        menu_items.append(pystray.Menu.SEPARATOR)

        # Quick actions
        menu_items.extend([
            pystray.MenuItem("🌐 Open HUD", self.open_hud),
            pystray.MenuItem("⚙️  OmniRoute Dashboard", self.open_omniroute),
            pystray.MenuItem("📊 System Status", self.show_status),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "🎤 Microphone",
                pystray.Menu(
                    pystray.MenuItem("Mute", lambda: self.toggle_mic(True)),
                    pystray.MenuItem("Unmute", lambda: self.toggle_mic(False)),
                )
            ),
            pystray.MenuItem(
                "🔧 Mode",
                pystray.Menu(
                    pystray.MenuItem("🌐 Online (Cloud)", lambda: self.set_mode("online")),
                    pystray.MenuItem("🏠 Offline (Local Only)", lambda: self.set_mode("offline")),
                    pystray.MenuItem("🤖 Humanoid HUD", lambda: self.set_mode("humanoid")),
                    pystray.MenuItem("🔴 Orb HUD", lambda: self.set_mode("orb")),
                )
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "🚀 Launch",
                pystray.Menu(
                    pystray.MenuItem("Start Desktop App", self.start_desktop),
                    pystray.MenuItem("Start All Services", self.start_all),
                    pystray.MenuItem("Restart All", self.restart_all),
                )
            ),
            pystray.MenuItem(
                "🛑 Stop",
                pystray.Menu(
                    pystray.MenuItem("Stop Desktop App", self.stop_desktop),
                    pystray.MenuItem("Stop All Services", self.stop_all),
                )
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("📝 View Logs", self.view_logs),
            pystray.MenuItem("💾 Backup Config", self.backup_config),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("❌ Exit Tray", self.quit),
        ])

        return pystray.Menu(*menu_items)

    def run(self):
        """Run the tray application."""
        self.icon = pystray.Icon(
            "Ultron",
            create_icon("idle"),
            "Ultron Assistant",
            self.build_menu()
        )

        # Start status update thread
        self.update_thread = threading.Thread(target=self.update_loop, daemon=True)
        self.update_thread.start()

        print("🎯 Ultron Tray started. Right-click tray icon for menu.")
        self.icon.run()

    def update_loop(self):
        """Periodically update icon and menu."""
        while self.running:
            time.sleep(10)
            if self.icon:
                # Update icon based on desktop app state
                desktop_pid = get_desktop_app_pid()
                if desktop_pid:
                    # Could check actual state via IPC
                    self.icon.icon = create_icon("idle")
                else:
                    self.icon.icon = create_icon("offline")

                # Rebuild menu with fresh status
                self.icon.menu = self.build_menu()

    # =========================================================================
    # MENU ACTIONS
    # =========================================================================

    def open_hud(self):
        webbrowser.open("http://127.0.0.1:5173/ultron")

    def open_omniroute(self):
        webbrowser.open("http://localhost:20128")

    def show_status(self):
        status = check_services()
        lines = ["Ultron System Status", "=" * 30]
        for name, healthy in status.items():
            lines.append(f"  {'✅' if healthy else '❌'} {name}")
        lines.append(f"\nDesktop App: {'Running' if get_desktop_app_pid() else 'Stopped'}")
        lines.append(f"Time: {datetime.now().strftime('%H:%M:%S')}")

        # Show as notification
        self.notify("Ultron Status", "\n".join(lines))

    def toggle_mic(self, mute: bool):
        # Would need IPC to desktop app
        action = "Muted" if mute else "Unmuted"
        self.notify("Microphone", f"{action}")
        # TODO: Send to desktop app via socket/IPC

    def set_mode(self, mode: str):
        modes = {
            "online": "Cloud models enabled",
            "offline": "Local-only mode (Ollama)",
            "humanoid": "HUD: Sentinel face",
            "orb": "HUD: Neural orb",
        }
        self.notify("Mode Changed", modes.get(mode, mode))

    def start_desktop(self):
        subprocess.Popen(
            [str(ROOT / ".venv" / "Scripts" / "pythonw.exe"), "-m", "ultron.ultron_desktop", "--open"],
            cwd=str(ROOT)
        )
        self.notify("Ultron", "Desktop app starting...")

    def start_all(self):
        subprocess.Popen(["cmd", "/c", "start_ultron.bat"], cwd=str(ROOT), shell=True)
        self.notify("Ultron", "All services starting...")

    def restart_all(self):
        self.stop_all()
        time.sleep(2)
        self.start_all()

    def stop_desktop(self):
        pid = get_desktop_app_pid()
        if pid:
            subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True)
            self.notify("Ultron", "Desktop app stopped")
        else:
            self.notify("Ultron", "Desktop app not running")

    def stop_all(self):
        for port in [20128, 8000, 5173]:
            try:
                result = subprocess.run(["netstat", "-ano"], capture_output=True, text=True)
                for line in result.stdout.splitlines():
                    if f":{port} " in line and "LISTENING" in line:
                        pid = int(line.split()[-1])
                        subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True)
            except:
                pass
        self.stop_desktop()
        self.notify("Ultron", "All services stopped")

    def view_logs(self):
        log_file = OPENJARVIS_DIR / "desktop.log"
        if log_file.exists():
            os.startfile(str(log_file))
        else:
            self.notify("Logs", "No desktop.log found")

    def backup_config(self):
        subprocess.run([sys.executable, "backup_config.py", "backup", "tray"], cwd=str(ROOT))
        self.notify("Ultron", "Config backed up")

    def quit(self):
        self.running = False
        if self.icon:
            self.icon.stop()

    def notify(self, title: str, message: str):
        """Show Windows toast notification."""
        try:
            ps_script = f'''
            [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
            $template = [Windows.UI.Notifications.ToastTemplateType]::ToastText02
            $xml = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent($template)
            $text = $xml.GetElementsByTagName("text")
            $text[0].AppendChild($xml.CreateTextNode("{title}")) | Out-Null
            $text[1].AppendChild($xml.CreateTextNode("{message}")) | Out-Null
            $toast = [Windows.UI.Notifications.ToastNotification]::new($xml)
            [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("Ultron Tray").Show($toast)
            '''
            subprocess.run(["powershell", "-Command", ps_script], capture_output=True)
        except:
            print(f"📢 {title}: {message}")


def main():
    tray = UltronTray()
    tray.run()


if __name__ == "__main__":
    main()