"""Avoid duplicate scheduled publications and skip off-season UTC backup ticks."""

import json
import os
from datetime import datetime, timedelta, timezone

from operational import OPERATIONAL, parse, slot_for


AVAILABLE = ("snow", "precipitation", "hsaf_h28", "ifs", "thermal")


def should_run(now: datetime, event: str, status: dict) -> tuple[bool, str]:
    if event != "schedule":
        return True, "manual run"
    slot = slot_for(now)
    if now - slot.astimezone(timezone.utc) > timedelta(hours=2):
        return False, "outside the active Riga slot window"
    if status.get("slot_local") != slot.isoformat(timespec="minutes"):
        return True, "slot not published"
    try:
        validated = parse(status["validated_at_utc"])
        complete = all(status["datasets"][name]["ok"] is True and
                       status["datasets"][name]["fresh"] is True for name in AVAILABLE)
    except (KeyError, TypeError, ValueError):
        return True, "previous status is incomplete"
    if validated >= slot.astimezone(timezone.utc) and complete:
        return False, "slot already validated and published"
    return True, "retrying incomplete slot"


def main() -> None:
    path = OPERATIONAL / "status.json"
    status = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    proceed, reason = should_run(datetime.now(timezone.utc), os.getenv("GITHUB_EVENT_NAME", "workflow_dispatch"), status)
    output = os.getenv("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as stream:
            stream.write(f"proceed={str(proceed).lower()}\n")
    print(json.dumps({"event": "slot_gate", "proceed": proceed, "reason": reason}))


if __name__ == "__main__":
    main()
