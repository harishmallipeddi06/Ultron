"""
Proactive Intelligence — Context-Aware Anticipatory Assistance
================================================================
Ultron doesn't wait to be asked — it ANTICIPATES. Based on context,
patterns, and learned behaviors, it proactively:
- Surfaces relevant information before you need it
- Suggests actions based on situational awareness
- Prepares resources in advance
- Warns about potential issues
- Automates routine workflows
"""

import asyncio
import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Dict, List, Optional, Set, Callable
from pathlib import Path
import threading


class SuggestionType(Enum):
    INFO = "info"                    # FYI information
    ACTION = "action"                # Suggested action
    WARNING = "warning"              # Potential issue
    PREPARATION = "preparation"      # Pre-load resources
    AUTOMATION = "automation"        # Fully automated routine
    INSIGHT = "insight"              # Pattern discovery


class Urgency(Enum):
    LOW = 0
    MEDIUM = 1
    HIGH = 2
    CRITICAL = 3


@dataclass
class ProactiveSuggestion:
    id: str
    type: SuggestionType
    urgency: Urgency
    title: str
    description: str
    context: Dict
    suggested_action: str = None
    action_params: Dict = field(default_factory=dict)
    confidence: float = 0.0
    expires_at: float = None
    metadata: Dict = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)

    def to_dict(self) -> Dict:
        return {
            "id": self.id,
            "type": self.type.value,
            "urgency": self.urgency.value,
            "title": self.title,
            "description": self.description,
            "context": self.context,
            "suggested_action": self.suggested_action,
            "action_params": self.action_params,
            "confidence": self.confidence,
            "expires_at": self.expires_at,
            "created_at": self.created_at,
        }


@dataclass
class ContextSnapshot:
    """Current context state for proactive reasoning."""
    timestamp: float
    active_apps: List[str]
    open_windows: List[str]
    time_of_day: int  # hour 0-23
    day_of_week: int  # 0-6
    recent_commands: List[str]
    calendar_events: List[Dict]
    system_state: Dict  # battery, network, cpu, etc.
    user_location: str = None
    user_activity: str = None  # working, meeting, break, etc.


class ProactiveIntelligence:
    """
    Proactive intelligence engine that anticipates needs.
    Runs continuously in background, analyzing context and patterns.
    """

    def __init__(
        self,
        llm_client,
        memory=None,
        tools: Dict = None,
        config: Dict = None,
    ):
        self.llm = llm_client
        self.memory = memory
        self.tools = tools or {}
        self.config = config or {}

        # State
        self.current_context: ContextSnapshot = None
        self.suggestion_history: List[ProactiveSuggestion] = []
        self.active_suggestions: Dict[str, ProactiveSuggestion] = {}
        self.patterns: Dict = {}  # Learned patterns
        self.user_preferences: Dict = {}

        # Callbacks
        self.suggestion_callbacks: List[Callable] = []

        # Background tasks
        self._running = False
        self._monitor_task = None
        self._analysis_interval = 30  # seconds

        # Pattern detectors
        self.detectors = [
            self._detect_meeting_prep,
            self._detect_focus_time,
            self._detect_break_needed,
            self._detect_context_switch,
            self._detect_recurring_task,
            self._detect_resource_need,
            self._detect_anomaly,
        ]

    async def start(self):
        """Start proactive monitoring."""
        self._running = True
        self._monitor_task = asyncio.create_task(self._monitor_loop())

    async def stop(self):
        """Stop proactive monitoring."""
        self._running = False
        if self._monitor_task:
            self._monitor_task.cancel()
            try:
                await self._monitor_task
            except asyncio.CancelledError:
                pass

    async def _monitor_loop(self):
        """Main monitoring loop."""
        while self._running:
            try:
                await self._update_context()
                await self._analyze_and_suggest()
                await self._cleanup_expired()
            except Exception as e:
                print(f"Proactive monitor error: {e}")

            await asyncio.sleep(self._analysis_interval)

    async def _update_context(self):
        """Gather current context snapshot."""
        # This would integrate with system APIs
        # Simplified for now
        self.current_context = ContextSnapshot(
            timestamp=time.time(),
            active_apps=await self._get_active_apps(),
            open_windows=await self._get_open_windows(),
            time_of_day=datetime.now().hour,
            day_of_week=datetime.now().weekday(),
            recent_commands=await self._get_recent_commands(),
            calendar_events=await self._get_upcoming_events(),
            system_state=await self._get_system_state(),
        )

    async def _get_active_apps(self) -> List[str]:
        # Would use platform-specific APIs
        return []

    async def _get_open_windows(self) -> List[str]:
        return []

    async def _get_recent_commands(self) -> List[str]:
        if self.memory:
            # Retrieve from memory
            pass
        return []

    async def _get_upcoming_events(self) -> List[Dict]:
        # Would integrate with calendar
        return []

    async def _get_system_state(self) -> Dict:
        return {
            "battery": 100,
            "network": "connected",
            "cpu_percent": 10,
            "memory_percent": 30,
        }

    async def _analyze_and_suggest(self):
        """Run all detectors and generate suggestions."""
        if not self.current_context:
            return

        for detector in self.detectors:
            try:
                suggestions = await detector(self.current_context)
                for suggestion in suggestions:
                    await self._emit_suggestion(suggestion)
            except Exception as e:
                print(f"Detector error: {e}")

    async def _emit_suggestion(self, suggestion: ProactiveSuggestion):
        """Emit a suggestion to callbacks and history."""
        # Deduplicate
        for existing in self.active_suggestions.values():
            if (existing.type == suggestion.type and
                existing.suggested_action == suggestion.suggested_action and
                time.time() - existing.created_at < 300):  # 5 min
                return

        self.active_suggestions[suggestion.id] = suggestion
        self.suggestion_history.append(suggestion)

        # Notify callbacks
        for callback in self.suggestion_callbacks:
            try:
                await callback(suggestion)
            except Exception as e:
                print(f"Suggestion callback error: {e}")

    async def _cleanup_expired(self):
        """Remove expired suggestions."""
        now = time.time()
        expired = [
            sid for sid, s in self.active_suggestions.items()
            if s.expires_at and s.expires_at < now
        ]
        for sid in expired:
            del self.active_suggestions[sid]

    # =========================================================================
    # PATTERN DETECTORS
    # =========================================================================

    async def _detect_meeting_prep(self, ctx: ContextSnapshot) -> List[ProactiveSuggestion]:
        """Detect upcoming meetings and suggest preparation."""
        suggestions = []
        now = time.time()

        for event in ctx.calendar_events:
            start_time = event.get("start_time", 0)
            minutes_until = (start_time - now) / 60

            if 0 < minutes_until <= 15:
                # Meeting starting soon
                suggestions.append(ProactiveSuggestion(
                    id=f"meeting_prep_{event.get('id', 'unknown')}",
                    type=SuggestionType.PREPARATION,
                    urgency=Urgency.HIGH,
                    title=f"Meeting in {int(minutes_until)} min: {event.get('title', 'Meeting')}",
                    description=f"Prepare for {event.get('title')}. Attendees: {event.get('attendees', [])}",
                    context={"event": event, "minutes_until": minutes_until},
                    suggested_action="open_meeting_notes",
                    action_params={"event_id": event.get("id")},
                    confidence=0.9,
                    expires_at=start_time + 3600,  # Expire 1 hour after start
                ))
            elif 15 < minutes_until <= 60:
                # Meeting in an hour
                suggestions.append(ProactiveSuggestion(
                    id=f"meeting_reminder_{event.get('id', 'unknown')}",
                    type=SuggestionType.INFO,
                    urgency=Urgency.MEDIUM,
                    title=f"Upcoming: {event.get('title', 'Meeting')} in {int(minutes_until)} min",
                    description="Consider preparing notes or materials",
                    context={"event": event, "minutes_until": minutes_until},
                    confidence=0.7,
                    expires_at=start_time,
                ))

        return suggestions

    async def _detect_focus_time(self, ctx: ContextSnapshot) -> List[ProactiveSuggestion]:
        """Detect optimal focus time windows."""
        suggestions = []
        hour = ctx.time_of_day

        # Morning focus (9-11)
        if 9 <= hour <= 10:
            suggestions.append(ProactiveSuggestion(
                id=f"focus_morning_{datetime.now().date()}",
                type=SuggestionType.ACTION,
                urgency=Urgency.MEDIUM,
                title="Prime focus time detected",
                description="Your most productive hours (9-11 AM). Start deep work now?",
                context={"window": "morning_focus"},
                suggested_action="start_focus_session",
                action_params={"duration": 90},
                confidence=0.8,
                expires_at=time.time() + 7200,
            ))

        # Post-lunch focus (14-16)
        elif 14 <= hour <= 15:
            suggestions.append(ProactiveSuggestion(
                id=f"focus_afternoon_{datetime.now().date()}",
                type=SuggestionType.ACTION,
                urgency=Urgency.LOW,
                title="Afternoon focus window",
                description="Good time for focused work before end of day",
                context={"window": "afternoon_focus"},
                suggested_action="start_focus_session",
                action_params={"duration": 60},
                confidence=0.6,
                expires_at=time.time() + 7200,
            ))

        return suggestions

    async def _detect_break_needed(self, ctx: ContextSnapshot) -> List[ProactiveSuggestion]:
        """Detect when user needs a break."""
        suggestions = []

        # Check recent activity intensity
        recent_cmds = ctx.recent_commands[-20:] if ctx.recent_commands else []
        if len(recent_cmds) > 15:
            # High activity
            suggestions.append(ProactiveSuggestion(
                id=f"break_needed_{int(time.time())}",
                type=SuggestionType.WARNING,
                urgency=Urgency.MEDIUM,
                title="High activity detected - break recommended",
                description="You've been very active. Consider a 5-min break for stretching/hydration.",
                context={"command_count": len(recent_cmds)},
                suggested_action="start_break",
                action_params={"duration": 5},
                confidence=0.7,
                expires_at=time.time() + 1800,
            ))

        return suggestions

    async def _detect_context_switch(self, ctx: ContextSnapshot) -> List[ProactiveSuggestion]:
        """Detect context switches and offer relevant setup."""
        suggestions = []

        active_apps = set(ctx.active_apps)
        if hasattr(self, '_last_apps'):
            new_apps = active_apps - self._last_apps
            if "code" in new_apps or "vscode" in new_apps:
                suggestions.append(ProactiveSuggestion(
                    id=f"dev_setup_{int(time.time())}",
                    type=SuggestionType.PREPARATION,
                    urgency=Urgency.LOW,
                    title="Development environment detected",
                    description="Opening terminal and relevant tools for coding session",
                    context={"new_apps": list(new_apps)},
                    suggested_action="setup_dev_environment",
                    action_params={},
                    confidence=0.7,
                    expires_at=time.time() + 3600,
                ))

        self._last_apps = active_apps
        return suggestions

    async def _detect_recurring_task(self, ctx: ContextSnapshot) -> List[ProactiveSuggestion]:
        """Detect recurring tasks and offer automation."""
        suggestions = []

        # Would analyze command patterns from memory
        if self.memory:
            patterns = await self.memory.retrieve("recurring task pattern", k=10)
            for pattern in patterns:
                if pattern.metadata.get("frequency", 0) > 3:
                    suggestions.append(ProactiveSuggestion(
                        id=f"automate_{pattern.id}",
                        type=SuggestionType.AUTOMATION,
                        urgency=Urgency.LOW,
                        title=f"Automate recurring task: {pattern.metadata.get('task_name')}",
                        description=f"You've done this {pattern.metadata.get('frequency')} times. Create workflow?",
                        context={"pattern": pattern.metadata},
                        suggested_action="create_workflow",
                        action_params={"pattern_id": pattern.id},
                        confidence=0.6,
                        expires_at=time.time() + 86400,
                    ))

        return suggestions

    async def _detect_resource_need(self, ctx: ContextSnapshot) -> List[ProactiveSuggestion]:
        """Detect resource needs (battery, disk, network)."""
        suggestions = []
        sys = ctx.system_state

        if sys.get("battery", 100) < 20:
            suggestions.append(ProactiveSuggestion(
                id=f"battery_low_{int(time.time())}",
                type=SuggestionType.WARNING,
                urgency=Urgency.HIGH,
                title=f"Battery at {sys.get('battery')}%",
                description="Connect charger to avoid interruption",
                context={"battery": sys.get("battery")},
                confidence=0.95,
            ))

        if sys.get("memory_percent", 0) > 85:
            suggestions.append(ProactiveSuggestion(
                id=f"memory_high_{int(time.time())}",
                type=SuggestionType.WARNING,
                urgency=Urgency.MEDIUM,
                title="High memory usage",
                description="Consider closing unused apps",
                context={"memory_percent": sys.get("memory_percent")},
                confidence=0.8,
            ))

        return suggestions

    async def _detect_anomaly(self, ctx: ContextSnapshot) -> List[ProactiveSuggestion]:
        """Detect unusual patterns."""
        suggestions = []

        # Unusual hour activity
        if ctx.time_of_day < 6 or ctx.time_of_day > 23:
            if ctx.active_apps:
                suggestions.append(ProactiveSuggestion(
                    id=f"late_night_{int(time.time())}",
                    type=SuggestionType.INFO,
                    urgency=Urgency.LOW,
                    title="Late night work session",
                    description="Working unusual hours. Enable blue light filter?",
                    context={"hour": ctx.time_of_day},
                    suggested_action="enable_night_mode",
                    action_params={},
                    confidence=0.7,
                ))

        return suggestions

    # =========================================================================
    # PUBLIC API
    # =========================================================================

    def register_callback(self, callback: Callable):
        """Register callback for suggestions."""
        self.suggestion_callbacks.append(callback)

    def get_active_suggestions(self, min_urgency: Urgency = Urgency.LOW) -> List[ProactiveSuggestion]:
        """Get current active suggestions."""
        return [
            s for s in self.active_suggestions.values()
            if s.urgency.value >= min_urgency.value
        ]

    def dismiss_suggestion(self, suggestion_id: str):
        """Dismiss a suggestion."""
        if suggestion_id in self.active_suggestions:
            del self.active_suggestions[suggestion_id]

    async def learn_from_feedback(self, suggestion_id: str, accepted: bool, feedback: str = None):
        """Learn from user feedback on suggestions."""
        suggestion = self.active_suggestions.get(suggestion_id)
        if not suggestion:
            return

        # Update pattern confidence
        pattern_key = f"{suggestion.type.value}:{suggestion.suggested_action}"
        if pattern_key not in self.patterns:
            self.patterns[pattern_key] = {"accepts": 0, "rejects": 0}

        if accepted:
            self.patterns[pattern_key]["accepts"] += 1
        else:
            self.patterns[pattern_key]["rejects"] += 1

        # Store in memory
        if self.memory:
            await self.memory.store(
                content=f"Feedback on {suggestion.type.value}: {'accepted' if accepted else 'rejected'}",
                type=MemoryType.META,
                metadata={
                    "suggestion_type": suggestion.type.value,
                    "action": suggestion.suggested_action,
                    "accepted": accepted,
                    "feedback": feedback,
                },
                tags={"feedback", "proactive"},
            )

    def get_stats(self) -> Dict:
        return {
            "active_suggestions": len(self.active_suggestions),
            "total_generated": len(self.suggestion_history),
            "by_type": self._count_by_type(),
            "by_urgency": self._count_by_urgency(),
            "patterns_learned": len(self.patterns),
        }

    def _count_by_type(self) -> Dict:
        counts = {}
        for s in self.suggestion_history:
            counts[s.type.value] = counts.get(s.type.value, 0) + 1
        return counts

    def _count_by_urgency(self) -> Dict:
        counts = {}
        for s in self.suggestion_history:
            counts[s.urgency.value] = counts.get(s.urgency.value, 0) + 1
        return counts