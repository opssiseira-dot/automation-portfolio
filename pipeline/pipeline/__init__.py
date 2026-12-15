"""Resumable multi-source pipeline with per-source state and transition alerts."""

from __future__ import annotations

from .notify import ConsoleNotifier, WebhookNotifier, alert_text, should_alert
from .runner import RunReport, Runner, Source, SourceResult
from .state import SourceState

__all__ = ["ConsoleNotifier", "RunReport", "Runner", "Source", "SourceResult", "SourceState",
           "WebhookNotifier", "alert_text", "should_alert"]
__version__ = "1.0.0"
