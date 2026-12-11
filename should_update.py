"""Decide whether a scheduled workflow run should do a real update.

The workflow is started every few minutes (see README); this keeps the
real work to when it matters, so the dashboard follows live matches (any
day of the week) and picks up squad changes as soon as a transaction
deadline passes, without rebuilding all night. Prints "run=true" or "run=false" for
$GITHUB_OUTPUT, and the reason on stderr.
"""
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MATCH_WINDOW = timedelta(hours=2, minutes=30)  # kickoff to final whistle, plus time for final points
STALE_AFTER = timedelta(hours=3)               # injuries, news, waivers and free agents still change on blank days
IN_PROGRESS_CAP = timedelta(hours=6)           # an abandoned match can stay "started, not finished" for a long time
DATA_COMMITS = ("Update data", "Record digest")
# FPL Draft's three deadlines per gameweek (bootstrap.json "events"):
# trades go through at trades_time, waiver claims are processed at
# waivers_time (free agency opens once they are), and squads lock at
# deadline_time, when the new gameweek's lineups appear.
DEADLINES = (("trades_time", "trade"), ("waivers_time", "waiver"), ("deadline_time", "gameweek"))
DEADLINE_WINDOW = timedelta(minutes=30)        # update on every check for this long after each deadline
WAIVER_PROCESSING_CAP = timedelta(hours=3)     # ...and after the waiver deadline until the game says they're done
FREE_AGENCY_STALE_AFTER = timedelta(minutes=30)  # free-agent signings are instant, from the waiver deadline to first kickoff
FIRST_KICKOFF_WITHIN = timedelta(hours=12)       # a kickoff later than this after the deadline belongs to another round


def _parse(ts):
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None


def deadline_times(events):
    """(label, time) for every transaction deadline in bootstrap.json's events."""
    out = []
    for ev in events or []:
        for key, label in DEADLINES:
            t = _parse(ev.get(key))
            if t:
                out.append((label, t))
    return out


def free_agency_windows(events, fixtures=()):
    """(start, end) per gameweek: from the waiver deadline to the round's
    first kickoff (the gameweek deadline if no kickoff is known)."""
    kickoffs = sorted(k for k in (_parse(f.get("kickoff_time")) for f in fixtures or []) if k)
    out = []
    for ev in events or []:
        start, deadline = _parse(ev.get("waivers_time")), _parse(ev.get("deadline_time"))
        if not (start and deadline and start < deadline):
            continue
        first = next((k for k in kickoffs if deadline <= k <= deadline + FIRST_KICKOFF_WITHIN), None)
        out.append((start, first or deadline))
    return out


def decide(now, fixtures, generated_at, head_time, head_subject, deadlines=(), waivers_processed=None,
           free_agency=()):
    for label, t in deadlines:
        if t <= now <= t + DEADLINE_WINDOW:
            return True, f"the {label} deadline passed at {t:%H:%M} UTC"
        # The game sets waivers_processed once the claims have gone through
        # (usually minutes, sometimes longer). It is read from the last
        # download, so keep updating until a download shows it done.
        if label == "waiver" and waivers_processed is False and t <= now <= t + WAIVER_PROCESSING_CAP:
            return True, f"waivers from the {t:%H:%M} UTC deadline are still being processed"
    for f in fixtures:
        kickoff = _parse(f.get("kickoff_time"))
        if kickoff and kickoff <= now <= kickoff + MATCH_WINDOW:
            return True, f"a match kicked off at {kickoff:%H:%M} UTC"
        in_progress = f.get("started") and not (f.get("finished") or f.get("finished_provisional"))
        if in_progress and kickoff and now - kickoff <= IN_PROGRESS_CAP:
            return True, f"the {kickoff:%H:%M} UTC match is still in progress"
    built = _parse(generated_at)
    if built is None:
        return True, "no previous build found"
    if any(start <= now < end for start, end in free_agency) and now - built > FREE_AGENCY_STALE_AFTER:
        return True, f"free agency is open and the data is from {built:%H:%M} UTC, more than 30 minutes ago"
    if now - built > STALE_AFTER:
        return True, f"the data is from {built:%d %b %H:%M} UTC, more than 3 hours ago"
    if head_time and head_time > built and not head_subject.startswith(DATA_COMMITS):
        return True, "code changed since the last build"
    return False, "no match on and the data is recent"


def _load(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def main(root=ROOT, now=None):
    raw = Path(root) / "data" / "raw"
    game = _load(raw / "game.json", {}) or {}
    cur = game.get("current_event")
    fixtures = list(_load(raw / "fixtures.json", []) or [])
    if cur:
        fixtures += (_load(raw / "live" / f"gw{cur}.json", {}) or {}).get("fixtures") or []
    generated_at = ((_load(Path(root) / "docs" / "data.json", {}) or {}).get("meta") or {}).get("generated_at")
    try:
        ts, subject = subprocess.run(["git", "log", "-1", "--format=%ct %s"], cwd=root, capture_output=True,
                                     text=True, check=True).stdout.strip().split(" ", 1)
        head_time = datetime.fromtimestamp(int(ts), timezone.utc)
    except (subprocess.CalledProcessError, OSError, ValueError):
        head_time, subject = None, ""
    events = ((_load(raw / "bootstrap.json", {}) or {}).get("events") or {})
    events = events.get("data") if isinstance(events, dict) else events
    run, reason = decide(now or datetime.now(timezone.utc), fixtures, generated_at, head_time, subject,
                         deadlines=deadline_times(events), waivers_processed=game.get("waivers_processed"),
                         free_agency=free_agency_windows(events, fixtures))
    print(f"run={'true' if run else 'false'}")
    print(f"{'Updating' if run else 'Skipping'}: {reason}", file=sys.stderr)


if __name__ == "__main__":
    main()
