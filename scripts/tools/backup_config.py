#!/usr/bin/env python3
"""
Ultron Config Backup/Restore — Versioned config management.
Run: python backup_config.py [backup|restore|list|diff]
"""

import json
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List

OPENJARVIS_DIR = Path.home() / ".openjarvis"
BACKUP_DIR = OPENJARVIS_DIR / "backups"
BACKUP_DIR.mkdir(exist_ok=True)

CONFIG_FILES = [
    "config.toml",
    "cloud-keys.env",
    "aliases.txt",
    "briefing_template.md",
]

def list_backups() -> List[Dict]:
    backups = []
    for f in sorted(BACKUP_DIR.glob("backup_*.json"), reverse=True):
        try:
            with open(f) as fp:
                data = json.load(fp)
            backups.append({
                "file": f.name,
                "timestamp": data.get("timestamp"),
                "version": data.get("version", "1.0"),
                "files": list(data.get("configs", {}).keys())
            })
        except:
            pass
    return backups

def create_backup(name: str = None) -> Path:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_name = name or f"backup_{timestamp}"
    backup_file = BACKUP_DIR / f"{backup_name}.json"

    configs = {}
    for fname in CONFIG_FILES:
        src = OPENJARVIS_DIR / fname
        if src.exists():
            with open(src, "r", encoding="utf-8") as f:
                configs[fname] = f.read()

    data = {
        "version": "1.0",
        "timestamp": datetime.now().isoformat(),
        "name": backup_name,
        "configs": configs
    }

    with open(backup_file, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)

    print(f"✓ Backup created: {backup_file}")
    return backup_file

def restore_backup(backup_name: str) -> bool:
    backup_file = BACKUP_DIR / backup_name
    if not backup_file.exists():
        # Try with prefix
        matches = list(BACKUP_DIR.glob(f"*{backup_name}*.json"))
        if matches:
            backup_file = matches[0]
        else:
            print(f"✗ Backup not found: {backup_name}")
            return False

    with open(backup_file) as f:
        data = json.load(f)

    print(f"Restoring from: {backup_file.name} ({data['timestamp']})")

    for fname, content in data.get("configs", {}).items():
        dst = OPENJARVIS_DIR / fname
        # Backup current first
        if dst.exists():
            current_backup = BACKUP_DIR / f"pre_restore_{fname}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            shutil.copy2(dst, current_backup)
        with open(dst, "w", encoding="utf-8") as f:
            f.write(content)
        print(f"  ✓ Restored: {fname}")

    print("✓ Restore complete")
    return True

def diff_backups(backup1: str, backup2: str = None):
    """Diff two backups or backup vs current."""
    import difflib

    def load_configs(name):
        if name == "current":
            configs = {}
            for fname in CONFIG_FILES:
                src = OPENJARVIS_DIR / fname
                if src.exists():
                    with open(src) as f:
                        configs[fname] = f.readlines()
            return configs

        backup_file = BACKUP_DIR / name
        if not backup_file.exists():
            matches = list(BACKUP_DIR.glob(f"*{name}*.json"))
            if matches:
                backup_file = matches[0]
        with open(backup_file) as f:
            data = json.load(f)
        return {k: v.splitlines(keepends=True) for k, v in data.get("configs", {}).items()}

    c1 = load_configs(backup1)
    c2 = load_configs(backup2 or "current")

    all_files = set(c1.keys()) | set(c2.keys())

    for fname in sorted(all_files):
        f1 = c1.get(fname, [])
        f2 = c2.get(fname, [])

        if f1 == f2:
            continue

        print(f"\n{'='*60}")
        print(f"--- {fname} ---")
        print(f"{'='*60}")

        diff = list(difflib.unified_diff(f1, f2, lineterm=""))
        for line in diff:
            if line.startswith("+"):
                print(f"\033[92m{line}\033[0m")
            elif line.startswith("-"):
                print(f"\033[91m{line}\033[0m")
            elif line.startswith("@@"):
                print(f"\033[96m{line}\033[0m")
            else:
                print(line)

def auto_backup():
    """Create automatic backup if configs changed."""
    import hashlib

    state_file = BACKUP_DIR / ".last_state.json"
    current_hash = {}

    for fname in CONFIG_FILES:
        src = OPENJARVIS_DIR / fname
        if src.exists():
            with open(src, "rb") as f:
                current_hash[fname] = hashlib.md5(f.read()).hexdigest()

    if state_file.exists():
        with open(state_file) as f:
            last_hash = json.load(f)
        if current_hash != last_hash:
            create_backup(f"auto_{datetime.now().strftime('%Y%m%d_%H%M%S')}")
            with open(state_file, "w") as f:
                json.dump(current_hash, f)
    else:
        with open(state_file, "w") as f:
            json.dump(current_hash, f)

def main():
    if len(sys.argv) < 2:
        print("Usage: python backup_config.py [backup|restore|list|diff|auto] [name]")
        return

    cmd = sys.argv[1].lower()

    if cmd == "backup":
        name = sys.argv[2] if len(sys.argv) > 2 else None
        create_backup(name)
    elif cmd == "restore":
        if len(sys.argv) < 3:
            print("Usage: python backup_config.py restore <backup_name>")
            return
        restore_backup(sys.argv[2])
    elif cmd == "list":
        backups = list_backups()
        if not backups:
            print("No backups found")
            return
        print(f"{'Name':<40} {'Timestamp':<25} Files")
        print("-" * 90)
        for b in backups:
            print(f"{b['file']:<40} {b['timestamp']:<25} {', '.join(b['files'])}")
    elif cmd == "diff":
        if len(sys.argv) < 3:
            print("Usage: python backup_config.py diff <backup1> [backup2]")
            return
        diff_backups(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
    elif cmd == "auto":
        auto_backup()
    else:
        print(f"Unknown command: {cmd}")

if __name__ == "__main__":
    main()