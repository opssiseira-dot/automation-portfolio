"""Alerts: sent on status transitions only, with a cooldown per source."""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request

log = logging.getLogger("pipeline.notify")

ALERT_ON = {("ok", "failed"), (None, "failed"), ("failed", "ok")}


class ConsoleNotifier:
    """Prints the alert. Used by tests and by --dry-run, never silently swallows."""

    def __init__(self) -> None:
        self.sent: list[str] = []

    def send(self, text: str) -> bool:
        self.sent.append(text)
        log.warning("alert: %s", text)
        return True


class WebhookNotifier:
    """POSTs JSON to a webhook (Slack, Discord, n8n, your own endpoint)."""

    def __init__(self, url: str, timeout: float = 10.0) -> None:
        self.url = url
        self.timeout = timeout
        self.sent: list[str] = []

    def send(self, text: str) -> bool:
        body = json.dumps({"text": text}).encode("utf-8")
        request = urllib.request.Request(
            self.url, data=body, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                ok = 200 <= response.status < 300
        except (urllib.error.URLError, OSError) as exc:
            log.error("alert delivery failed: %s", exc)
            return False
        if ok:
            self.sent.append(text)
        else:
            log.error("alert endpoint returned %s", response.status)
        return ok


def should_alert(previous: str | None, current: str) -> bool:
    """A run that fails again is not news; only a change of state is."""
    return (previous, current) in ALERT_ON


def alert_text(source: str, status: str, detail: str, failures: int) -> str:
    if status == "ok":
        return f"RECOVERED {source}: run succeeded after {failures} failed run(s)"
    return f"FAILED {source}: {detail} (consecutive failures: {failures})"
