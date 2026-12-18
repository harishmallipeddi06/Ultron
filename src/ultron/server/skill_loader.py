"""Skill Loader — Dynamically loads installed skills as tools."""

from __future__ import annotations

import importlib.util
import logging
import os
import threading
import time
from pathlib import Path
from typing import Any

from ultron.core.paths import get_config_dir

logger = logging.getLogger(__name__)

CONFIG_DIR = get_config_dir()
INSTALLED_SKILLS_DIR = CONFIG_DIR / "skills" / "installed"

_lock = threading.Lock()
_loaded_skills: dict[str, Any] = {}
_watcher_thread: threading.Thread | None = None
_watcher_stop = threading.Event()
_last_scan = 0.0
_SCAN_INTERVAL = 5.0  # seconds


class SkillModule:
    """Wrapper for a loaded skill module to match the module interface."""

    def __init__(self, module: Any, skill_name: str):
        self._module = module
        self._skill_name = skill_name

    @property
    def TOOLS(self) -> list[dict[str, Any]]:
        return getattr(self._module, "TOOLS", [])

    @property
    def NAMES(self) -> set[str]:
        return getattr(self._module, "NAMES", set())

    @property
    def __name__(self) -> str:
        return f"skill.{self._skill_name}"

    def run(self, name: str, args: dict[str, Any], said: str) -> Any:
        return self._module.run(name, args, said)


def _load_skill_module(skill_dir: Path, skill_name: str) -> Any | None:
    """Load a skill module from its directory."""
    skill_file = skill_dir / f"{skill_name}.py"
    if not skill_file.exists():
        return None

    try:
        spec = importlib.util.spec_from_file_location(f"skill.{skill_name}", skill_file)
        if spec is None or spec.loader is None:
            return None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    except Exception as e:
        logger.warning(f"Failed to load skill {skill_name}: {e}")
        return None


def scan_and_load_skills() -> dict[str, Any]:
    """Scan installed skills directory and load all skills."""
    global _loaded_skills, _last_scan

    with _lock:
        _last_scan = time.time()
        if not INSTALLED_SKILLS_DIR.exists():
            return _loaded_skills

        current_skills = set()
        for skill_dir in INSTALLED_SKILLS_DIR.iterdir():
            if not skill_dir.is_dir():
                continue
            skill_name = skill_dir.name
            current_skills.add(skill_name)

            if skill_name not in _loaded_skills:
                module = _load_skill_module(skill_dir, skill_name)
                if module:
                    _loaded_skills[skill_name] = SkillModule(module, skill_name)
                    logger.info(f"Loaded skill: {skill_name} (tools: {_loaded_skills[skill_name].NAMES})")

        # Remove skills that were uninstalled
        for skill_name in list(_loaded_skills.keys()):
            if skill_name not in current_skills:
                del _loaded_skills[skill_name]
                logger.info(f"Unloaded skill: {skill_name}")

        return _loaded_skills


def get_skill_modules() -> list[Any]:
    """Get all loaded skill modules (call this from _modules())."""
    scan_and_load_skills()
    return list(_loaded_skills.values())


def reload_skill(skill_name: str) -> bool:
    """Force reload a specific skill."""
    with _lock:
        skill_dir = INSTALLED_SKILLS_DIR / skill_name
        if not skill_dir.exists():
            if skill_name in _loaded_skills:
                del _loaded_skills[skill_name]
            return False

        module = _load_skill_module(skill_dir, skill_name)
        if module:
            _loaded_skills[skill_name] = SkillModule(module, skill_name)
            logger.info(f"Reloaded skill: {skill_name}")
            return True
        return False


def _watcher_loop() -> None:
    """Watch skills directory for changes."""
    last_mtimes: dict[str, float] = {}

    while not _watcher_stop.is_set():
        try:
            if INSTALLED_SKILLS_DIR.exists():
                for skill_dir in INSTALLED_SKILLS_DIR.iterdir():
                    if not skill_dir.is_dir():
                        continue
                    skill_name = skill_dir.name
                    skill_file = skill_dir / f"{skill_name}.py"
                    spec_file = skill_dir / "spec.json"

                    for f in (skill_file, spec_file):
                        if f.exists():
                            mtime = f.stat().st_mtime
                            if last_mtimes.get(str(f), 0) < mtime:
                                last_mtimes[str(f)] = mtime
                                logger.info(f"Detected change in {skill_name}, reloading...")
                                reload_skill(skill_name)
        except Exception as e:
            logger.warning(f"Skill watcher error: {e}")

        time.sleep(1.0)


def start_watcher() -> None:
    """Start the file watcher thread."""
    global _watcher_thread
    if _watcher_thread is None or not _watcher_thread.is_alive():
        _watcher_stop.clear()
        _watcher_thread = threading.Thread(target=_watcher_loop, daemon=True, name="skill-watcher")
        _watcher_thread.start()
        logger.info("Skill watcher started")


def stop_watcher() -> None:
    """Stop the file watcher thread."""
    global _watcher_thread
    _watcher_stop.set()
    if _watcher_thread:
        _watcher_thread.join(timeout=2.0)
        _watcher_thread = None
        logger.info("Skill watcher stopped")