"""should_update.py: when a scheduled run does real work."""
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import should_update  # noqa: E402

NOW = datetime(2026, 10, 28, 20, 0, tzinfo=timezone.utc)  # a Wednesday evening
RECENT = (NOW - timedelta(hours=1)).isoformat()


def fixture(kickoff, started=False, finished=False, provisional=False):
    return {"kickoff_time": kickoff.strftime("%Y-%m-%dT%H:%M:%SZ"), "started": started,
            "finished": finished, "finished_provisional": provisional}


class DecideTest(unittest.TestCase):
    def decide(self, fixtures=(), generated_at=RECENT, head_time=None, head_subject="Update data 2026-10-28"):
        return should_update.decide(NOW, list(fixtures), generated_at, head_time, head_subject)[0]

    def test_a_midweek_match_in_its_window_triggers_an_update(self):
        self.assertTrue(self.decide([fixture(NOW - timedelta(minutes=45))]))

    def test_the_window_runs_until_two_and_a_half_hours_after_kickoff(self):
        self.assertTrue(self.decide([fixture(NOW - timedelta(hours=2, minutes=29))]))
        self.assertFalse(self.decide([fixture(NOW - timedelta(hours=2, minutes=31), started=True, provisional=True)]))

    def test_a_match_that_has_not_kicked_off_yet_does_not(self):
        self.assertFalse(self.decide([fixture(NOW + timedelta(minutes=5))]))

    def test_a_long_running_match_still_counts_while_not_finished(self):
        self.assertTrue(self.decide([fixture(NOW - timedelta(hours=3), started=True)]))

    def test_an_abandoned_match_stops_counting_after_six_hours(self):
        self.assertFalse(self.decide([fixture(NOW - timedelta(hours=7), started=True)]))

    def test_data_older_than_three_hours_triggers_an_update_on_a_blank_day(self):
        self.assertTrue(self.decide(generated_at=(NOW - timedelta(hours=3, minutes=1)).isoformat()))
        self.assertFalse(self.decide(generated_at=(NOW - timedelta(hours=2, minutes=59)).isoformat()))

    def test_no_previous_build_triggers_an_update(self):
        self.assertTrue(self.decide(generated_at=None))

    def test_a_code_commit_newer_than_the_build_triggers_an_update(self):
        # Heals a push-triggered run that GitHub cancelled in favour of a
        # newer queued scheduled run.
        later = NOW - timedelta(minutes=30)
        self.assertTrue(self.decide(head_time=later, head_subject="Live round: something new (#40)"))

    def test_the_data_commit_itself_does_not(self):
        later = NOW - timedelta(minutes=30)
        self.assertFalse(self.decide(head_time=later, head_subject="Update data 2026-10-28"))
        self.assertFalse(self.decide(head_time=later, head_subject="Record digest sent for this gameweek"))


class DeadlineTest(unittest.TestCase):
    """Squads and the transaction list change at FPL Draft's deadlines, so
    an update runs straight after each one, not up to 3 hours later."""

    def event(self, trades=None, waivers=None, deadline=None):
        fmt = lambda t: t.strftime("%Y-%m-%dT%H:%M:%SZ") if t else None
        return {"id": 15, "trades_time": fmt(trades), "waivers_time": fmt(waivers), "deadline_time": fmt(deadline)}

    def decide(self, event, waivers_processed=True):
        return should_update.decide(NOW, [], RECENT, None, "Update data 2026-10-28",
                                    deadlines=should_update.deadline_times([event]),
                                    waivers_processed=waivers_processed)

    def test_each_deadline_triggers_updates_for_thirty_minutes(self):
        for kind in ("trades", "waivers", "deadline"):
            with self.subTest(kind):
                self.assertTrue(self.decide(self.event(**{kind: NOW - timedelta(minutes=1)}))[0])
                run, reason = self.decide(self.event(**{kind: NOW - timedelta(minutes=29)}))
                self.assertTrue(run)
                self.assertIn("19:31 UTC", reason)
                self.assertFalse(self.decide(self.event(**{kind: NOW - timedelta(minutes=31)}))[0])

    def test_a_deadline_still_to_come_does_not(self):
        self.assertFalse(self.decide(self.event(NOW + timedelta(minutes=5), NOW + timedelta(days=1),
                                                NOW + timedelta(days=2)))[0])

    def test_updates_continue_until_the_game_says_waivers_are_processed(self):
        ev = self.event(waivers=NOW - timedelta(hours=1))
        run, reason = self.decide(ev, waivers_processed=False)
        self.assertTrue(run)
        self.assertIn("still being processed", reason)
        self.assertFalse(self.decide(ev, waivers_processed=True)[0])

    def test_but_not_for_more_than_three_hours(self):
        self.assertFalse(self.decide(self.event(waivers=NOW - timedelta(hours=3, minutes=1)), waivers_processed=False)[0])

    def test_the_processing_flag_does_not_extend_the_other_deadlines(self):
        self.assertFalse(self.decide(self.event(trades=NOW - timedelta(hours=1)), waivers_processed=False)[0])
        self.assertFalse(self.decide(self.event(deadline=NOW - timedelta(hours=1)), waivers_processed=False)[0])

    def test_missing_or_bad_times_are_ignored(self):
        self.assertEqual(should_update.deadline_times([{"id": 1, "waivers_time": "soon"}, {}]), [])
        self.assertEqual(should_update.deadline_times(None), [])


class FreeAgencyTest(unittest.TestCase):
    """Free-agent signings happen any time after the waiver deadline, so the
    data is refreshed every 30 minutes from then until the first kickoff."""

    def decide(self, built_ago, waivers, deadline, kickoffs=()):
        ev = {"waivers_time": waivers.strftime("%Y-%m-%dT%H:%M:%SZ"),
              "deadline_time": deadline.strftime("%Y-%m-%dT%H:%M:%SZ")}
        fx = [fixture(k) for k in kickoffs]
        return should_update.decide(NOW, [], (NOW - built_ago).isoformat(), None, "Update data",
                                    free_agency=should_update.free_agency_windows([ev], fx))

    def test_the_window_runs_until_the_first_kickoff_after_the_deadline(self):
        w, d = NOW - timedelta(days=1), NOW - timedelta(minutes=45)   # deadline passed 45 min ago
        run, reason = self.decide(timedelta(minutes=31), w, d, [NOW + timedelta(minutes=45), NOW + timedelta(hours=3)])
        self.assertTrue(run)
        self.assertIn("free agency", reason)
        # once the first match has kicked off, the match window takes over
        self.assertFalse(self.decide(timedelta(minutes=31), w, NOW - timedelta(hours=4),
                                     [NOW - timedelta(hours=3)])[0])

    def test_a_kickoff_from_a_later_round_does_not_stretch_the_window(self):
        w, d = NOW - timedelta(days=1), NOW - timedelta(minutes=45)
        self.assertFalse(self.decide(timedelta(minutes=31), w, d, [NOW + timedelta(days=3)])[0])

    def test_inside_the_window_data_older_than_thirty_minutes_triggers_an_update(self):
        w, d = NOW - timedelta(hours=5), NOW + timedelta(hours=19)
        run, reason = self.decide(timedelta(minutes=31), w, d)
        self.assertTrue(run)
        self.assertIn("free agency", reason)
        self.assertFalse(self.decide(timedelta(minutes=29), w, d)[0])

    def test_outside_the_window_the_three_hour_rule_applies(self):
        before = (NOW + timedelta(hours=1), NOW + timedelta(days=1))
        after = (NOW - timedelta(days=1), NOW - timedelta(minutes=1))
        for w, d in (before, after):
            self.assertFalse(self.decide(timedelta(hours=1), w, d)[0])

    def test_kickoffs_before_the_deadline_are_ignored(self):
        ev = {"waivers_time": "2026-12-11T13:30:00Z", "deadline_time": "2026-12-12T13:30:00Z"}
        fx = [{"kickoff_time": "2026-12-08T20:00:00Z"}, {"kickoff_time": "2026-12-12T15:00:00Z"}, {}]
        start, end = should_update.free_agency_windows([ev], fx)[0]
        self.assertEqual(end.isoformat(), "2026-12-12T15:00:00+00:00")

    def test_events_without_both_times_have_no_window(self):
        self.assertEqual(should_update.free_agency_windows([{"waivers_time": "2026-12-11T13:30:00Z"}, {}]), [])


class MainTest(unittest.TestCase):
    """Reads the fixtures saved by the last update (upcoming ones from
    fixtures.json, plus the live gameweek's, which still lists a match
    already under way) and prints a $GITHUB_OUTPUT line."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        (self.tmp / "data" / "raw" / "live").mkdir(parents=True)
        (self.tmp / "docs").mkdir()
        self.write("data/raw/game.json", {"current_event": 9})
        self.write("data/raw/fixtures.json", [])
        self.write("data/raw/live/gw9.json", {"fixtures": []})
        self.write("docs/data.json", {"meta": {"generated_at": RECENT}})

    def write(self, rel, obj):
        (self.tmp / rel).write_text(json.dumps(obj))

    def run_main(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            should_update.main(self.tmp, now=NOW)
        return out.getvalue().strip(), err.getvalue()

    def test_quiet_period_prints_run_false(self):
        self.assertEqual(self.run_main()[0], "run=false")

    def test_a_match_under_way_is_found_in_the_live_gameweek_file(self):
        self.write("data/raw/live/gw9.json", {"fixtures": [fixture(NOW - timedelta(minutes=50), started=True)]})
        out, err = self.run_main()
        self.assertEqual(out, "run=true")
        self.assertIn("19:10 UTC", err)

    def test_an_upcoming_match_is_found_in_fixtures_json(self):
        self.write("data/raw/fixtures.json", [fixture(NOW - timedelta(minutes=5))])
        self.assertEqual(self.run_main()[0], "run=true")

    def test_deadlines_are_read_from_bootstrap_and_the_flag_from_game_json(self):
        waivers = (NOW - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.write("data/raw/bootstrap.json", {"events": {"current": 9, "data": [{"id": 10, "waivers_time": waivers}]}})
        self.write("data/raw/game.json", {"current_event": 9, "waivers_processed": False})
        out, err = self.run_main()
        self.assertEqual(out, "run=true")
        self.assertIn("19:00 UTC", err)
        self.write("data/raw/game.json", {"current_event": 9, "waivers_processed": True})
        self.assertEqual(self.run_main()[0], "run=false")

    def test_missing_files_mean_update(self):
        shutil.rmtree(self.tmp / "data")
        (self.tmp / "docs" / "data.json").unlink()
        self.assertEqual(self.run_main()[0], "run=true")

    def test_reads_the_head_commit_from_git(self):
        subprocess.run(["git", "init", "-q"], cwd=self.tmp, check=True)
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty",
                        "-m", "Fixtures: new feature (#41)"], cwd=self.tmp, check=True)
        # The commit is "now" in real time, later than a build dated NOW-1h
        # in 2026 only if the clock says so -- so date the build far back.
        self.write("docs/data.json", {"meta": {"generated_at": "2020-01-01T00:00:00+00:00"}})
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            should_update.main(self.tmp, now=datetime(2020, 1, 1, 1, 0, tzinfo=timezone.utc))
        self.assertEqual(out.getvalue().strip(), "run=true")
        self.assertIn("code changed", err.getvalue())


if __name__ == "__main__":
    unittest.main()
