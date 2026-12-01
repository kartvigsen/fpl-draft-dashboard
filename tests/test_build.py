"""Checks the stats builder against hand-worked expectations.

Run:  python3 -m unittest discover -s tests -v
"""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import build_stats  # noqa: E402
import mock  # noqa: E402


def _dump(root, rel, obj):
    p = Path(root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj), encoding="utf-8")


def write_scorers_fixture(root):
    """Two managers, 5 finished gameweeks, hand-picked players so the merged
    "scorers by team" list can be checked exactly, including a player (Ann)
    who moves from team 201 to team 202 partway through the season.

    Team 201: Cid 20+20=40 pts (2 starts), Ann 5+5=10 pts (2 starts, then
    transferred away), Ben 1x5=5 pts (5 starts), F 1x5=5 pts, G 1x5=5 pts,
    H 1 pt (1 start) -- six scorers, proving the list isn't capped at 5.
    Dan starts every round but always scores 0, so he must NOT appear.

    Team 202: Eve 2x5=10 pts (5 starts), Ann (after the move) 3x3=9 pts
    (3 starts) -- Ann appearing here too is the multi-team case.
    """
    _dump(root, "game.json", {"current_event": 5, "current_event_finished": True})
    _dump(root, "bootstrap.json", {
        "elements": [
            {"id": 1001, "web_name": "Ann", "element_type": 1, "team": 1},
            {"id": 1002, "web_name": "Ben", "element_type": 1, "team": 1},
            {"id": 1003, "web_name": "Cid", "element_type": 1, "team": 1},
            {"id": 1005, "web_name": "Eve", "element_type": 1, "team": 1},
            {"id": 1006, "web_name": "Dan", "element_type": 1, "team": 1},
            {"id": 1007, "web_name": "Fay", "element_type": 1, "team": 1},
            {"id": 1008, "web_name": "Gus", "element_type": 1, "team": 1},
            {"id": 1009, "web_name": "Hal", "element_type": 1, "team": 1},
        ],
        "teams": [{"id": 1, "short_name": "ARS"}],
    })
    _dump(root, "transactions.json", [])
    _dump(root, "league_details.json", {
        "league": {"id": 1, "name": "Two-team League"},
        "league_entries": [
            {"entry_id": 201, "id": 9001, "entry_name": "Solo Team",
             "player_first_name": "Sam", "player_last_name": "Solo", "short_name": "SOL"},
            {"entry_id": 202, "id": 9002, "entry_name": "Second Team",
             "player_first_name": "Robin", "player_last_name": "Second", "short_name": "SEC"},
        ],
        "standings": [{"league_entry": 9001, "total": 0}, {"league_entry": 9002, "total": 0}],
    })
    live_by_gw = {
        1: {1001: 5, 1002: 1, 1003: 20, 1005: 2, 1006: 0, 1007: 1, 1008: 1, 1009: 1},
        2: {1001: 5, 1002: 1, 1003: 20, 1005: 2, 1006: 0, 1007: 1, 1008: 1},
        3: {1001: 3, 1002: 1, 1005: 2, 1006: 0, 1007: 1, 1008: 1},
        4: {1001: 3, 1002: 1, 1005: 2, 1006: 0, 1007: 1, 1008: 1},
        5: {1001: 3, 1002: 1, 1005: 2, 1006: 0, 1007: 1, 1008: 1},
    }
    picks_201_by_gw = {
        1: [(1001, 1), (1002, 2), (1003, 3), (1006, 4), (1007, 5), (1008, 6), (1009, 7)],
        2: [(1001, 1), (1002, 2), (1003, 3), (1006, 4), (1007, 5), (1008, 6)],
        3: [(1002, 2), (1006, 4), (1007, 5), (1008, 6)],
        4: [(1002, 2), (1006, 4), (1007, 5), (1008, 6)],
        5: [(1002, 2), (1006, 4), (1007, 5), (1008, 6)],
    }
    picks_202_by_gw = {
        1: [(1005, 1)],
        2: [(1005, 1)],
        3: [(1001, 1), (1005, 2)],
        4: [(1001, 1), (1005, 2)],
        5: [(1001, 1), (1005, 2)],
    }
    for gw in range(1, 6):
        _dump(root, f"live/gw{gw}.json",
              {"elements": {str(e): {"stats": {"total_points": v}} for e, v in live_by_gw[gw].items()}})
        for eid, picks_by_gw in ((201, picks_201_by_gw), (202, picks_202_by_gw)):
            picks = [{"element": el, "position": pos} for el, pos in picks_by_gw[gw]]
            _dump(root, f"entries/{eid}/gw{gw}.json", {"picks": picks, "subs": [], "entry_history": {}})

# Four managers, gameweeks 1-4 finished, gameweek 5 in progress.
SCORES = [
    [50, 60, 40, 55],   # GW1: manager B wins by 5, C last
    [54, 70, 44, 50],   # GW2: B wins by 16, A includes a subbed-in bench player (9 pts)
    [65, 65, 30, 52],   # GW3: A and B tie for the win, C last
    [72, 48, 61, 55],   # GW4: A wins by 11, B last
    [20, 33, 10, 15],   # GW5: in progress, must not count towards records
]
TXS = [
    mock.tx(1, 2, 0, "f", "a", 100, 5),    # A: free agent, in-player scores 12 over GW2-4
    mock.tx(2, 1, 1, "w", "a", 101, 20),   # B: accepted waiver
    mock.tx(3, 3, 1, "w", "do", 102, 21),  # B: denied waiver
    mock.tx(4, 4, 3, "f", "a", 103, 50),   # D: free agent
    mock.tx(5, 4, 3, "f", "a", 104, 51),   # D: free agent
]
FA_POINTS = {(2, 0): 3, (3, 0): 8, (4, 0): 1}  # element 100 by gameweek


class BuildTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        mock.write_raw(self.tmp, SCORES, subs={(2, 0): (5, 12)},
                       bench={**{(g, 3): 2 for g in range(1, 5)}, (2, 1): 14, (5, 0): 30},
                       transactions=TXS, free_agent_points=FA_POINTS,
                       official={(1, 0): 50})
        self.d = build_stats.build(self.tmp)
        self.m = {m["first"]: str(m["entry_id"]) for m in self.d["managers"]}

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def pm(self, name):
        return self.d["per_manager"][self.m[name]]

    def test_only_finished_rounds_count(self):
        self.assertEqual(self.d["trends"]["gws"], [1, 2, 3, 4])
        self.assertEqual(self.d["meta"]["last_finished_gw"], 4)
        self.assertEqual(self.d["live_round"]["gw"], 5)

    def test_totals_and_ranks(self):
        # GW1-4 finished (241/243/175/212) plus GW5's live score
        # (20/33/10/15) -- the running total and standings order update
        # while a round is still in progress.
        self.assertEqual([self.pm(n)["total"] for n in ("Alex", "Bo", "Cleo", "Dan")],
                         [261, 276, 185, 227])
        self.assertEqual([self.pm(n)["rank"] for n in ("Alex", "Bo", "Cleo", "Dan")], [2, 1, 4, 3])

    def test_live_round_points_are_exposed_separately_from_total(self):
        self.assertEqual([self.pm(n)["live_points"] for n in ("Alex", "Bo", "Cleo", "Dan")],
                         [20, 33, 10, 15])

    def test_live_round_does_not_affect_finished_only_records(self):
        # Rounds won, best/worst round and the GW count stay finished-only;
        # only the running total/standings pick up the live score.
        self.assertEqual([self.pm(n)["rounds_played"] for n in ("Alex", "Bo", "Cleo", "Dan")],
                         [4, 4, 4, 4])
        self.assertEqual([self.pm(n)["wins"] for n in ("Alex", "Bo", "Cleo", "Dan")], [2, 3, 0, 0])

    def test_rounds_won_with_tie_shared(self):
        self.assertEqual([self.pm(n)["wins"] for n in ("Alex", "Bo", "Cleo", "Dan")], [2, 3, 0, 0])
        self.assertEqual([self.pm(n)["lows"] for n in ("Alex", "Bo", "Cleo", "Dan")], [0, 1, 3, 0])
        self.assertEqual(self.d["records"]["ties_for_win"], 1)

    def test_substitution_is_applied(self):
        gw2 = next(r for r in self.d["rounds"] if r["gw"] == 2)
        self.assertEqual(gw2["scores"][self.m["Alex"]], 54)

    def test_records(self):
        r = self.d["records"]
        self.assertEqual((r["highest_round"]["points"], r["highest_round"]["gw"]), (72, 4))
        self.assertEqual((r["lowest_round"]["points"], r["lowest_round"]["gw"]), (30, 3))
        self.assertEqual((r["biggest_win"]["margin"], r["biggest_win"]["gw"]), (16, 2))
        self.assertEqual((r["closest_round"]["margin"], r["closest_round"]["gw"]), (0, 3))
        self.assertEqual(r["longest_win_streak"]["length"], 3)
        self.assertEqual(str(r["longest_win_streak"]["entry_id"]), self.m["Bo"])

    def test_cumulative_and_rank_trend(self):
        self.assertEqual(self.d["trends"]["cumulative"][self.m["Bo"]], [60, 130, 195, 243])
        self.assertEqual(self.d["trends"]["rank"][self.m["Bo"]], [1, 1, 1, 1])
        self.assertEqual(self.d["trends"]["cumulative"][self.m["Alex"]], [50, 104, 169, 241])
        # Running totals A/B/C/D: GW1 50/60/40/55, GW2 104/130/84/105,
        # GW3 169/195/114/157, GW4 241/243/175/212.
        self.assertEqual(self.d["trends"]["rank"][self.m["Alex"]], [3, 3, 2, 2])
        self.assertEqual(self.d["trends"]["rank"][self.m["Dan"]], [2, 2, 3, 3])

    def test_transactions_count_accepted_only(self):
        self.assertEqual([self.pm(n)["tx_accepted"] for n in ("Alex", "Bo", "Cleo", "Dan")], [1, 1, 0, 2])
        self.assertEqual(self.pm("Bo")["tx_denied"], 1)
        self.assertEqual(self.pm("Dan")["tx_free_agent"], 2)
        self.assertEqual(self.pm("Bo")["tx_waiver"], 1)

    def test_transaction_value(self):
        move = next(x for x in self.d["transactions"]["moves"] if x["id"] == 1)
        self.assertEqual(move["in_points"], 12)
        self.assertEqual(move["out_points"], 0)
        self.assertEqual(move["delta"], 12)
        denied = next(x for x in self.d["transactions"]["moves"] if x["id"] == 3)
        self.assertNotIn("delta", denied)

    def test_bench_points(self):
        self.assertEqual(self.d["players"]["bench"][self.m["Dan"]]["total"], 8)
        self.assertIsNone(self.d["players"]["bench"][self.m["Dan"]]["live_points"] or None)
        # The live GW5 counts (provisionally): 30 pts on Alex's bench.
        alex = self.d["players"]["bench"][self.m["Alex"]]
        self.assertEqual((alex["total"], alex["live_points"]), (30, 30))
        self.assertEqual(alex["worst_gw"], {"gw": 5, "points": 30})
        self.assertEqual(alex["by_gw"]["5"], 30)
        self.assertEqual(self.pm("Alex")["bench_points"], 30)
        self.assertEqual(self.pm("Dan")["bench_points"], 8)

    def test_live_round_folds_into_scorer_table_starts_and_points(self):
        # Alex's primary scorer (element 1) started every gameweek including
        # the live GW5 -- the live score folds into both starts and points,
        # same as the Standings total.
        rows = {r["id"]: r for r in self.d["players"]["scorers_by_manager"][self.m["Alex"]]}
        self.assertEqual(rows[1]["starts"], 5)
        self.assertEqual(rows[1]["live_points"], 20)
        self.assertEqual(rows[1]["points"], 232 + 20)

    def test_biggest_bench_misses(self):
        missed = self.d["players"]["missed"]
        # 14 pts for Bo in GW2 is the biggest; Dan's four 2-pt benchings follow.
        # The live GW5 counts too: 30 pts on Alex's bench tops the list
        # (the frontend labels it "live"). Bo's 14 in GW2 follows, then
        # Dan's four 2-pt benchings.
        self.assertEqual((missed[0]["points"], missed[0]["gw"], str(missed[0]["entry_id"])),
                         (30, 5, self.m["Alex"]))
        self.assertEqual((missed[1]["points"], missed[1]["gw"], str(missed[1]["entry_id"])),
                         (14, 2, self.m["Bo"]))
        self.assertEqual([r["points"] for r in missed], [30, 14, 2, 2, 2, 2])
        # Alex's subbed-in bench player (9 pts, GW2) started, so he is not a "miss".
        self.assertEqual([r for r in missed if r["entry_id"] == 101 and r["gw"] == 2], [])
        # Bench totals and the ranked list agree.
        self.assertEqual(self.d["players"]["bench"][self.m["Bo"]]["total"], 14)

    def test_checks_pass_and_official_agrees(self):
        c = self.d["checks"]
        self.assertTrue(c["all_ok"], c)
        self.assertEqual(c["lineup_vs_official_mismatches"], [])
        self.assertTrue(all(x["matches"] for x in c["standings"]))

    def test_mismatch_is_reported(self):
        p = self.tmp / "entries" / "101" / "gw1.json"
        body = json.loads(p.read_text())
        body["entry_history"] = {"points": 99}
        p.write_text(json.dumps(body))
        d = build_stats.build(self.tmp)
        self.assertFalse(d["checks"]["all_ok"])
        self.assertEqual(d["checks"]["lineup_vs_official_mismatches"][0]["official"], 99)

    def test_bad_standings_are_flagged(self):
        d2 = tempfile.mkdtemp()
        try:
            mock.write_raw(d2, SCORES, standings_ok=False)
            out = build_stats.build(d2)
            self.assertFalse(out["checks"]["all_ok"])
        finally:
            shutil.rmtree(d2, ignore_errors=True)

    def test_scorer_rows_flag_whether_the_player_is_still_on_the_squad(self):
        d2 = tempfile.mkdtemp()
        try:
            # One finished gameweek, two managers; a GW1 substitution gives
            # manager 0 (Alex, element 1 is their main scorer) a second
            # scorer, element 12 -- still owned per element_status, element
            # 12 has since been dropped (a free agent now).
            mock.write_raw(d2, [[50, 40]], current_finished=True,
                           subs={(1, 0): (2, 12)},
                           element_status=[
                               {"element": 1, "owner": 101, "status": "o"},
                               {"element": 12, "owner": None, "status": "a"},
                           ])
            out = build_stats.build(d2)
            rows = {r["id"]: r for r in out["players"]["scorers_by_manager"]["101"]}
            self.assertTrue(rows[1]["on_squad"])
            self.assertFalse(rows[12]["on_squad"])
        finally:
            shutil.rmtree(d2, ignore_errors=True)

    def test_finished_current_gameweek_counts(self):
        d2 = tempfile.mkdtemp()
        try:
            mock.write_raw(d2, SCORES, current_finished=True)
            out = build_stats.build(d2)
            self.assertEqual(out["trends"]["gws"], [1, 2, 3, 4, 5])
            self.assertIsNone(out["live_round"])
            # No live round once GW5 is finished -- it's already folded into
            # the finished total like any other round, not tracked separately.
            self.assertTrue(all(pm["live_points"] is None for pm in out["per_manager"].values()))
        finally:
            shutil.rmtree(d2, ignore_errors=True)


class EarlyTransactionGameweekTest(unittest.TestCase):
    """Waivers/free-agent moves for the next gameweek are often accepted
    before the draft API's own "current_event" rolls over to it (e.g. GW5 is
    the last one finished, but GW6's waivers already ran) -- that gameweek
    must still show up for filtering/display, without being flagged as a
    missing lineup, since no one has lineups for a gameweek that hasn't
    started yet."""
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        txs = TXS + [mock.tx(6, 6, 0, "w", "a", 105, 52)]  # GW6: manager A, accepted waiver
        mock.write_raw(self.tmp, SCORES, current_finished=False, transactions=txs)
        self.d = build_stats.build(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_the_early_gameweek_appears_as_an_unfinished_round(self):
        self.assertEqual(self.d["meta"]["current_gw"], 5)
        gws = [r["gw"] for r in self.d["rounds"]]
        self.assertIn(6, gws)
        gw6 = next(r for r in self.d["rounds"] if r["gw"] == 6)
        self.assertFalse(gw6["finished"])
        self.assertTrue(all(v is None for v in gw6["scores"].values()))

    def test_it_is_not_reported_as_a_missing_lineup(self):
        self.assertEqual(self.d["checks"]["missing_lineups"], [])
        self.assertTrue(self.d["checks"]["all_ok"])

    def test_its_accepted_move_is_counted_in_the_transactions_matrix(self):
        entry_id = str(self.d["managers"][0]["entry_id"])
        self.assertEqual(self.d["transactions"]["matrix"][entry_id]["6"], 1)


def write_live_round_fixture(root):
    """Two managers plus a free agent, for the Live round tab:

    Manager 201's squad: 1001 (GK, captain, in the XI), 1002 (DEF, vice
    captain, in the XI), 1003 (MID, on the bench).
    Manager 202's squad: 1004 (FWD, captain, in the XI) -- and NO gw3 picks
    file at all, to check a manager with no lineup yet doesn't crash the
    build.
    1005 is a free agent (never owned), to check it still appears in the
    round's "all_players" list with no owner.
    """
    _dump(root, "game.json", {"current_event": 3, "current_event_finished": False})
    _dump(root, "bootstrap.json", {
        "elements": [
            {"id": 1001, "web_name": "Gio", "element_type": 1, "team": 1},
            {"id": 1002, "web_name": "Dex", "element_type": 2, "team": 1},
            {"id": 1003, "web_name": "Milo", "element_type": 3, "team": 1},
            {"id": 1004, "web_name": "Fox", "element_type": 4, "team": 2},
            {"id": 1005, "web_name": "Ray", "element_type": 4, "team": 2},
        ],
        "teams": [{"id": 1, "short_name": "ARS"}, {"id": 2, "short_name": "AVL"}],
    })
    _dump(root, "live/gw3.json", {"elements": {
        "1001": {"stats": {"total_points": 10, "minutes": 90, "goals_scored": 0, "assists": 1,
                            "clean_sheets": 1, "defensive_contribution": 2, "bonus": 3}},
        "1002": {"stats": {"total_points": 5, "minutes": 90, "goals_scored": 1, "assists": 0,
                            "clean_sheets": 0, "defensive_contribution": 0}},
        "1003": {"stats": {"total_points": 2, "minutes": 10, "goals_scored": 0, "assists": 0,
                            "clean_sheets": 0, "defensive_contribution": 0}},
        "1004": {"stats": {"total_points": 8, "minutes": 90, "goals_scored": 1, "assists": 0,
                            "clean_sheets": 0, "defensive_contribution": 0}},
        "1005": {"stats": {"total_points": 3, "minutes": 45, "goals_scored": 0, "assists": 0,
                            "clean_sheets": 0, "defensive_contribution": 1}},
    }})
    _dump(root, "entries/201/gw3.json", {"picks": [
        {"element": 1001, "position": 1, "multiplier": 2, "is_captain": True, "is_vice_captain": False},
        {"element": 1002, "position": 2, "multiplier": 1, "is_captain": False, "is_vice_captain": True},
        {"element": 1003, "position": 12, "multiplier": 1, "is_captain": False, "is_vice_captain": False},
    ], "subs": [], "entry_history": {}})
    # No entries/202/gw3.json at all -- manager 202's lineup isn't in yet.
    _dump(root, "element_status.json", {"element_status": [
        {"element": 1001, "owner": 201, "status": "o"},
        {"element": 1002, "owner": 201, "status": "o"},
        {"element": 1003, "owner": 201, "status": "o"},
        {"element": 1004, "owner": 202, "status": "o"},
        {"element": 1005, "owner": None, "status": "a"},
    ]})
    _dump(root, "transactions.json", [])
    _dump(root, "draft_choices.json", [])
    _dump(root, "league_details.json", {
        "league": {"id": 1, "name": "Live Round League"},
        "league_entries": [
            {"entry_id": 201, "id": 9001, "entry_name": "Solo Team",
             "player_first_name": "Sam", "player_last_name": "Solo", "short_name": "SOL"},
            {"entry_id": 202, "id": 9002, "entry_name": "Second Team",
             "player_first_name": "Robin", "player_last_name": "Second", "short_name": "SEC"},
        ],
        "standings": [{"league_entry": 9001, "total": 0}, {"league_entry": 9002, "total": 0}],
    })


def write_auto_sub_fixture(root, keeper_minutes=90, bench_keeper_minutes=90):
    """One manager, one gameweek still in progress (the draft API hasn't
    filled in "subs" yet): two starting midfielders didn't play (0
    minutes), and so did the first two bench outfielders -- only the
    last bench slot (a defender who played) is a usable substitute.
    Mirrors a real case reported against the live dashboard (multiple
    blanks in the XI, with the bench itself mostly blank too)."""
    _dump(root, "game.json", {"current_event": 1, "current_event_finished": False})
    _dump(root, "bootstrap.json", {
        "elements": [
            {"id": 1, "web_name": "Keeper", "element_type": 1, "team": 1},
            {"id": 2, "web_name": "Defender", "element_type": 2, "team": 1},
            {"id": 3, "web_name": "BlankMidA", "element_type": 3, "team": 1},
            {"id": 4, "web_name": "BlankMidB", "element_type": 3, "team": 1},
            {"id": 5, "web_name": "Striker", "element_type": 4, "team": 1},
            {"id": 12, "web_name": "BenchKeeper", "element_type": 1, "team": 1},
            {"id": 13, "web_name": "BlankSubA", "element_type": 2, "team": 1},
            {"id": 14, "web_name": "BlankSubB", "element_type": 3, "team": 1},
            {"id": 15, "web_name": "UsableSub", "element_type": 2, "team": 1},
        ],
        "teams": [{"id": 1, "short_name": "ARS"}],
    })
    _dump(root, "live/gw1.json", {"elements": {
        "1": {"stats": {"total_points": 2 if keeper_minutes else 0, "minutes": keeper_minutes}},
        "2": {"stats": {"total_points": 6, "minutes": 90}},
        "3": {"stats": {"total_points": 0, "minutes": 0}},
        "4": {"stats": {"total_points": 0, "minutes": 0}},
        "5": {"stats": {"total_points": 4, "minutes": 90}},
        "12": {"stats": {"total_points": 2 if bench_keeper_minutes else 0, "minutes": bench_keeper_minutes}},
        "13": {"stats": {"total_points": 0, "minutes": 0}},
        "14": {"stats": {"total_points": 0, "minutes": 0}},
        "15": {"stats": {"total_points": 9, "minutes": 90}},
    }})
    _dump(root, "entries/201/gw1.json", {"picks": [
        {"element": 1, "position": 1, "multiplier": 1, "is_captain": False, "is_vice_captain": False},
        {"element": 2, "position": 2, "multiplier": 1, "is_captain": False, "is_vice_captain": False},
        {"element": 3, "position": 6, "multiplier": 1, "is_captain": False, "is_vice_captain": False},
        {"element": 4, "position": 8, "multiplier": 1, "is_captain": False, "is_vice_captain": False},
        {"element": 5, "position": 10, "multiplier": 1, "is_captain": False, "is_vice_captain": False},
        {"element": 12, "position": 12, "multiplier": 1, "is_captain": False, "is_vice_captain": False},
        {"element": 13, "position": 13, "multiplier": 1, "is_captain": False, "is_vice_captain": False},
        {"element": 14, "position": 14, "multiplier": 1, "is_captain": False, "is_vice_captain": False},
        {"element": 15, "position": 15, "multiplier": 1, "is_captain": False, "is_vice_captain": False},
    ], "subs": [], "entry_history": {}})
    _dump(root, "transactions.json", [])
    _dump(root, "element_status.json", {"element_status": []})
    _dump(root, "draft_choices.json", [])
    _dump(root, "league_details.json", {
        "league": {"id": 1, "name": "Sub League"},
        "league_entries": [{"entry_id": 201, "id": 9001, "entry_name": "Solo Team",
                            "player_first_name": "Sam", "player_last_name": "Solo", "short_name": "SOL"}],
        "standings": [{"league_entry": 9001, "total": 0}],
    })


class ProvisionalAutoSubTest(unittest.TestCase):
    """When a gameweek is still in progress, the draft API's own "subs"
    list is empty -- build_stats must apply the same automatic
    substitution rule itself, rather than just summing blanks as 0."""
    def score(self, **kwargs):
        tmp = Path(tempfile.mkdtemp())
        try:
            write_auto_sub_fixture(tmp, **kwargs)
            d = build_stats.build(tmp)
            return d["rounds"][0]["scores"]["201"]
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_cascades_past_blank_bench_players_to_the_first_one_who_played(self):
        # Raw XI (no subs) would be 2+6+0+0+4 = 12. Both bench outfielders
        # ahead of the usable one are themselves blank, so only one swap
        # actually happens -- the usable sub's 9 points come in once,
        # covering one of the two blank midfielders; the other stays blank.
        self.assertEqual(self.score(), 12 + 9)

    def test_the_live_round_tab_lineup_reflects_the_same_substitution(self):
        # The pitch view in the Live round tab has its own, separate read
        # of the lineup -- it must show the same substitution (the usable
        # sub actually in the XI, not the blank they replaced), so what's
        # displayed always adds up to the same total shown alongside it.
        tmp = Path(tempfile.mkdtemp())
        try:
            write_auto_sub_fixture(tmp)
            d = build_stats.build(tmp)
            team = d["current_round"]["teams"][0]
            xi_names = {p["name"] for p in team["xi"]}
            bench_names = {p["name"] for p in team["bench"]}
            self.assertIn("UsableSub", xi_names)
            self.assertIn("BlankSubA", bench_names)
            self.assertIn("BlankSubB", bench_names)
            self.assertEqual(sum(p["points"] for p in team["xi"]), team["score"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_a_bench_player_who_also_has_0_minutes_is_not_a_valid_substitute(self):
        # If the single usable bench player is removed (also blanked),
        # neither blank midfielder can be covered, so the score is just
        # the raw sum with both blanks still at 0.
        tmp = Path(tempfile.mkdtemp())
        try:
            write_auto_sub_fixture(tmp)
            live_path = tmp / "live" / "gw1.json"
            live = json.loads(live_path.read_text())
            live["elements"]["15"]["stats"]["minutes"] = 0
            live_path.write_text(json.dumps(live))
            d = build_stats.build(tmp)
            self.assertEqual(d["rounds"][0]["scores"]["201"], 12)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_blank_keeper_is_only_ever_covered_by_the_bench_keeper(self):
        # Starting keeper blanks (0 pts); the bench keeper played and
        # scored 2, so their points replace the keeper's -- on top of
        # the outfield sub (Defender 6 + UsableSub 9 + Striker 4).
        self.assertEqual(self.score(keeper_minutes=0), 2 + 6 + 9 + 4)

    def test_a_bench_keeper_who_also_blanked_cannot_cover_the_keeper(self):
        # Neither keeper played, so no swap happens and the keeper slot
        # stays at 0 -- only the outfield sub still applies.
        self.assertEqual(self.score(keeper_minutes=0, bench_keeper_minutes=0), 0 + 6 + 9 + 4)

    def lineup_with_fixtures(self, team_of, fixtures):
        tmp = Path(tempfile.mkdtemp())
        try:
            write_auto_sub_fixture(tmp)
            boot_path = tmp / "bootstrap.json"
            boot = json.loads(boot_path.read_text())
            for el in boot["elements"]:
                el["team"] = team_of.get(el["id"], 1)
            boot["teams"] += [{"id": t, "short_name": f"T{t}"} for t in (2, 3, 4, 5)]
            boot_path.write_text(json.dumps(boot))
            live_path = tmp / "live" / "gw1.json"
            live = json.loads(live_path.read_text())
            live["fixtures"] = fixtures
            live_path.write_text(json.dumps(live))
            d = build_stats.build(tmp)
            team = d["current_round"]["teams"][0]
            return ([p["name"] for p in team["xi"]], [p["name"] for p in team["bench"]],
                    d["rounds"][0]["scores"]["201"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    # Saturday's real matches were finished_provisional (bonus still pending)
    # but not yet "finished" -- that must already count as over.
    TEAM1_DONE = {"team_h": 1, "team_a": 4, "started": True, "finished": False, "finished_provisional": True}
    TEAM2_PENDING = {"team_h": 2, "team_a": 3, "started": False, "finished": False, "finished_provisional": False}

    def test_a_starter_whose_match_has_not_been_played_is_not_subbed_out(self):
        # BlankMidA's team hasn't kicked off yet, so their 0 minutes mean
        # nothing yet; only BlankMidB (match over, 0 minutes) is replaced.
        xi, bench, score = self.lineup_with_fixtures({3: 2}, [self.TEAM1_DONE, self.TEAM2_PENDING])
        self.assertIn("BlankMidA", xi)
        self.assertIn("UsableSub", xi)
        self.assertIn("BlankMidB", bench)
        self.assertEqual(score, 12 + 9)

    def test_a_bench_player_whose_match_is_pending_blocks_the_queue(self):
        # BlankSubA (bench 1) may still come on later, so UsableSub (bench 3)
        # can't be brought on ahead of them yet.
        xi, bench, score = self.lineup_with_fixtures({13: 2}, [self.TEAM1_DONE, self.TEAM2_PENDING])
        self.assertIn("UsableSub", bench)
        self.assertIn("BlankMidA", xi)
        self.assertIn("BlankMidB", xi)
        self.assertEqual(score, 12)

    def test_a_starter_whose_team_has_no_fixture_this_gameweek_is_subbed_out(self):
        # No fixture at all means they certainly won't play.
        xi, bench, score = self.lineup_with_fixtures({3: 5}, [self.TEAM1_DONE])
        self.assertIn("BlankMidA", bench)
        self.assertIn("UsableSub", xi)
        self.assertEqual(score, 12 + 9)

    def test_bench_players_who_can_no_longer_come_on_drop_to_the_back(self):
        # BlankSubA's match is over with 0 minutes, so they can't come on any
        # more; BlankSubB (match pending) and UsableSub keep their order ahead
        # of them. The keeper always keeps the first bench slot.
        xi, bench, _ = self.lineup_with_fixtures({14: 2}, [self.TEAM1_DONE, self.TEAM2_PENDING])
        self.assertEqual(bench, ["BenchKeeper", "BlankSubB", "UsableSub", "BlankSubA"])

    def test_official_subs_from_the_api_are_still_preferred_once_present(self):
        # Once the gameweek is finished, the draft API provides its own
        # authoritative "subs" -- build_stats must use that instead of
        # computing its own, even if it looks different.
        tmp = Path(tempfile.mkdtemp())
        try:
            write_auto_sub_fixture(tmp)
            game_path = tmp / "game.json"
            game_path.write_text(json.dumps({"current_event": 1, "current_event_finished": True}))
            entry_path = tmp / "entries" / "201" / "gw1.json"
            data = json.loads(entry_path.read_text())
            data["subs"] = [{"element_out": 4, "element_in": 12, "event": 1}]
            entry_path.write_text(json.dumps(data))
            d = build_stats.build(tmp)
            # Official subs swap element 4 (blank) for element 12 (2 pts),
            # not element 15 -- a different result than our own rule would
            # give, proving the official data wins.
            self.assertEqual(d["rounds"][0]["scores"]["201"], 12 + 2)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_the_sites_own_unsubbed_live_total_is_not_flagged_as_a_mismatch(self):
        # The site's own "total" reflects the raw (unsubbed) live score
        # (12) -- it hasn't caught up with our own, correctly-subbed one
        # (21) yet. That's expected while the round is live, not a real
        # problem, so "Data checks" should still pass.
        tmp = Path(tempfile.mkdtemp())
        try:
            write_auto_sub_fixture(tmp)
            league_path = tmp / "league_details.json"
            data = json.loads(league_path.read_text())
            data["standings"][0]["total"] = 12
            data["standings"][0]["event_total"] = 12
            league_path.write_text(json.dumps(data))
            d = build_stats.build(tmp)
            check = d["checks"]["standings"][0]
            self.assertEqual(check["matches"], "through_finished_plus_live_unsubbed")
            self.assertTrue(d["checks"]["all_ok"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_a_genuine_standings_mismatch_is_still_flagged(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            write_auto_sub_fixture(tmp)
            league_path = tmp / "league_details.json"
            data = json.loads(league_path.read_text())
            data["standings"][0]["total"] = 999  # agrees with no formula
            data["standings"][0]["event_total"] = 5
            league_path.write_text(json.dumps(data))
            d = build_stats.build(tmp)
            check = d["checks"]["standings"][0]
            self.assertIsNone(check["matches"])
            self.assertFalse(d["checks"]["all_ok"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


def write_best_rounds_fixture(root):
    """One manager, two gameweeks: GW1 finished (a modest score), GW2 live
    (a much bigger one) for the same player -- proves the live round's
    performance isn't just included in "best_rounds" but properly ranked
    against finished rounds, not merely tacked on at the end."""
    _dump(root, "game.json", {"current_event": 2, "current_event_finished": False})
    _dump(root, "bootstrap.json", {
        "elements": [{"id": 1, "web_name": "Star", "element_type": 4, "team": 1}],
        "teams": [{"id": 1, "short_name": "ARS"}],
    })
    _dump(root, "live/gw1.json", {"elements": {"1": {"stats": {"total_points": 10, "minutes": 90}}}})
    _dump(root, "live/gw2.json", {"elements": {"1": {"stats": {"total_points": 25, "minutes": 90}}}})
    picks = [{"element": 1, "position": 1, "multiplier": 1, "is_captain": False, "is_vice_captain": False}]
    _dump(root, "entries/201/gw1.json", {"picks": picks, "subs": [], "entry_history": {}})
    _dump(root, "entries/201/gw2.json", {"picks": picks, "subs": [], "entry_history": {}})
    _dump(root, "transactions.json", [])
    _dump(root, "element_status.json", {"element_status": []})
    _dump(root, "draft_choices.json", [])
    _dump(root, "league_details.json", {
        "league": {"id": 1, "name": "Best Rounds League"},
        "league_entries": [{"entry_id": 201, "id": 9001, "entry_name": "Solo Team",
                            "player_first_name": "Sam", "player_last_name": "Solo", "short_name": "SOL"}],
        "standings": [{"league_entry": 9001, "total": 0}],
    })


class BestRoundsLiveTest(unittest.TestCase):
    def test_the_live_rounds_performance_is_included_and_properly_ranked(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            write_best_rounds_fixture(tmp)
            d = build_stats.build(tmp)
            best = d["players"]["best_rounds"]
            self.assertEqual((best[0]["gw"], best[0]["points"]), (2, 25))
            self.assertEqual((best[1]["gw"], best[1]["points"]), (1, 10))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class RemovedSectionsTest(unittest.TestCase):
    def test_data_for_removed_tabs_is_no_longer_built(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            write_live_round_fixture(tmp)
            d = build_stats.build(tmp)
            for gone in ("weekly_awards", "justice", "streaks", "milestones"):
                self.assertNotIn(gone, d)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class LiveRoundTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        write_live_round_fixture(self.tmp)
        self.d = build_stats.build(self.tmp)
        self.cr = self.d["current_round"]

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def team(self, entry_id):
        return next(t for t in self.cr["teams"] if t["entry_id"] == entry_id)

    def test_gw_and_finished_flag(self):
        self.assertEqual(self.cr["gw"], 3)
        self.assertFalse(self.cr["finished"])

    def test_xi_and_bench_split_by_squad_position(self):
        t = self.team(201)
        self.assertEqual([p["id"] for p in t["xi"]], [1001, 1002])
        self.assertEqual([p["id"] for p in t["bench"]], [1003])

    def test_captain_and_vice_captain_flags(self):
        t = self.team(201)
        gio, dex = t["xi"][0], t["xi"][1]
        self.assertTrue(gio["is_captain"])
        self.assertFalse(gio["is_vice_captain"])
        self.assertTrue(dex["is_vice_captain"])
        self.assertFalse(dex["is_captain"])

    def test_points_and_extra_stats_come_from_the_live_file(self):
        gio = self.team(201)["xi"][0]
        self.assertEqual(gio["points"], 10)
        self.assertEqual(gio["minutes"], 90)
        self.assertEqual(gio["assists"], 1)
        self.assertEqual(gio["clean_sheets"], 1)
        self.assertEqual(gio["defensive_contribution"], 2)
        self.assertEqual(gio["bonus"], 3)

    def test_bonus_defaults_to_zero_when_the_live_file_has_none(self):
        other = self.team(201)["xi"][1]
        self.assertEqual(other["bonus"], 0)

    def test_team_score_is_the_same_as_the_round_score(self):
        self.assertEqual(self.team(201)["score"], self.d["rounds"][-1]["scores"]["201"])

    def test_a_manager_with_no_lineup_yet_has_an_empty_squad_not_a_crash(self):
        t = self.team(202)
        # Manager 202 has no entries/202/gw3.json at all.
        self.assertEqual(t["xi"], [])
        self.assertEqual(t["bench"], [])

    def test_all_players_includes_free_agents_sorted_by_points_desc(self):
        ids = [p["id"] for p in self.cr["all_players"]]
        self.assertEqual(ids, [1001, 1004, 1002, 1005, 1003])
        ray = next(p for p in self.cr["all_players"] if p["id"] == 1005)
        self.assertIsNone(ray["owner_entry_id"])
        self.assertEqual(ray["points"], 3)


def write_all_players_fixture(root):
    """A minimal league (no gameweeks played yet) with four Premier League
    players in different ownership/draft situations, to check the "all
    players" list independently of the scoring logic:

    PlayerA (501): drafted 1st overall, currently owned by entry 101.
        points_per_game present.
    PlayerB (502): drafted 2nd overall, but was dropped by entry 101 later
        (an accepted transaction) -- a free agent now, still "ever owned".
    PlayerC (503): never drafted, never owned, never transacted -- a pure
        free agent. points_per_game is blank, so the average falls back
        to total_points / starts.
    PlayerD (504): drafted in round 2, pick 1 of that round -- but the
        draft API resets "pick" every round, so the real (overall) draft
        rank is "index", not "pick". Never owned or transacted since, so
        "ever_owned" must come from the draft history alone.
    """
    _dump(root, "game.json", {"current_event": 0, "current_event_finished": False})
    _dump(root, "bootstrap.json", {
        "elements": [
            {"id": 501, "web_name": "Ann", "element_type": 1, "team": 1,
             "total_points": 80, "points_per_game": "8.0", "starts": 10,
             "minutes": 900, "goals_scored": 0, "assists": 1, "clean_sheets": 4,
             "defensive_contribution": 12, "bonus": 7, "saves": 30, "form": "6.5",
             "status": "d", "news": "Knock - 75% chance of playing",
             "chance_of_playing_next_round": 75},
            {"id": 502, "web_name": "Ben", "element_type": 2, "team": 2,
             "total_points": 30, "points_per_game": None, "starts": 5},
            {"id": 503, "web_name": "Cid", "element_type": 3, "team": 1,
             "total_points": 10, "points_per_game": "", "starts": 0},
            {"id": 504, "web_name": "Dez", "element_type": 4, "team": 2,
             "total_points": 20, "points_per_game": "4.0", "starts": 5},
        ],
        "teams": [{"id": 1, "short_name": "ARS"}, {"id": 2, "short_name": "AVL"}],
    })
    _dump(root, "element_status.json", {"element_status": [
        {"element": 501, "owner": 101, "status": "o"},
        {"element": 502, "owner": None, "status": "a"},
        {"element": 503, "owner": None, "status": "a"},
        {"element": 504, "owner": None, "status": "a"},
    ]})
    _dump(root, "transactions.json", [
        {"id": 1, "event": 1, "entry": 101, "kind": "f", "result": "a",
         "element_in": 501, "element_out": 502, "added": "2026-08-01T10:00:00Z"},
    ])
    _dump(root, "draft_choices.json", {"choices": [
        {"element": 501, "entry": 101, "round": 1, "pick": 1, "index": 1},
        {"element": 502, "entry": 102, "round": 1, "pick": 2, "index": 2},
        {"element": 504, "entry": 102, "round": 2, "pick": 1, "index": 5},
    ]})
    _dump(root, "league_details.json", {
        "league": {"id": 1, "name": "Solo League"},
        "league_entries": [{"entry_id": 101, "id": 9001, "entry_name": "Solo Team",
                            "player_first_name": "Sam", "player_last_name": "Solo",
                            "short_name": "SOL"}],
        "standings": [{"league_entry": 9001, "total": 0}],
    })


class TransferSuggestionsTest(unittest.TestCase):
    """Like-for-like swaps: a manager's weakest players vs the best free
    agents in the same position, ranked by form adjusted for the next five
    fixtures (from the next gameweek on)."""

    def el(self, id_, pos, team=1, form="0.0", status="a", minutes=900, **extra):
        return {"id": id_, "web_name": f"P{id_}", "element_type": pos, "team": team,
                "form": form, "status": status, "minutes": minutes, "points_per_game": "4.0",
                "chance_of_playing_next_round": extra.get("chance"), "news": extra.get("news", "")}

    def run_suggest(self, elements, owners, fixtures=(), in_trade=(), next_gw=9):
        teams = {1: "AAA", 2: "BBB", 3: "CCC"}
        classic = [{"id": 11, "short_name": "AAA"}, {"id": 12, "short_name": "BBB"}, {"id": 13, "short_name": "CCC"}]
        status_list = [{"element": e["id"], "owner": owners.get(e["id"]), "in_accepted_trade": e["id"] in in_trade}
                       for e in elements]
        return build_stats._transfer_suggestions(
            {"elements": elements}, teams, status_list, dict(owners), [100], classic, list(fixtures),
            next_gw=next_gw, points_per_game=lambda p: float(p["points_per_game"]), transaction_mode="waivers")

    def test_pairs_weakest_with_best_in_the_same_position_only(self):
        els = [self.el(1, 3, form="1.0"), self.el(2, 3, form="4.0"),  # my mids: weakest first
               self.el(3, 2, form="0.5"),                            # my def
               self.el(10, 3, form="6.0"), self.el(11, 3, form="4.5"),  # free-agent mids
               self.el(12, 4, form="9.0")]                           # a great free-agent forward
        s = self.run_suggest(els, {1: 100, 2: 100, 3: 100})["by_entry"]["100"]
        pairs = [(x["add"]["id"], x["drop"]["id"], x["gain"]) for x in s]
        # 6.0 vs 1.0 and nothing else: 4.5 vs 4.0 is under the 1-point bar,
        # and the forward can't replace a midfielder or defender.
        self.assertEqual(pairs, [(10, 1, 5.0)])

    def test_unavailable_or_thin_free_agents_are_never_suggested(self):
        els = [self.el(1, 3, form="1.0"),
               self.el(10, 3, form="9.0", status="i"), self.el(11, 3, form="8.0", status="s"),
               self.el(12, 3, form="8.0", status="u"), self.el(13, 3, form="8.0", minutes=90),
               self.el(14, 3, form="7.0"), self.el(15, 3, form="7.5")]
        owners = {1: 100, 15: 200}  # 15 is someone else's player
        s = self.run_suggest(els, owners, in_trade={14})["by_entry"]["100"]
        self.assertEqual(s, [])

    def test_doubtful_free_agents_are_shown_with_their_chance_and_news(self):
        els = [self.el(1, 3, form="1.0"), self.el(10, 3, form="6.0", status="d", chance=75, news="Knock")]
        add = self.run_suggest(els, {1: 100})["by_entry"]["100"][0]["add"]
        self.assertEqual((add["status"], add["chance"], add["news"]), ("d", 75, "Knock"))

    def test_an_unavailable_squad_player_counts_as_zero_and_goes_first(self):
        els = [self.el(1, 3, form="6.0", status="i", news="Thigh injury"), self.el(2, 3, form="3.0"),
               self.el(10, 3, form="5.0")]
        s = self.run_suggest(els, {1: 100, 2: 100})["by_entry"]["100"]
        # One free agent, so one swap -- and it replaces the injured player
        # (form 6.0, counted as 0), not the fit one on form 3.0.
        self.assertEqual([(x["drop"]["id"], x["drop"]["outlook"]) for x in s], [(1, 0.0)])

    def test_outlook_adds_one_per_step_easier_fixtures_from_next_gameweek(self):
        def fx(gw, h, a, hd, ad):
            return {"event": gw, "team_h": h, "team_a": a, "team_h_difficulty": hd, "team_a_difficulty": ad}
        fixtures = [fx(8, 11, 12, 5, 5),   # this gameweek -- ignored
                    fx(9, 11, 13, 2, 4), fx(10, 13, 11, 4, 2)]  # AAA: 2 and 2 -> avg 2, +1
        els = [self.el(1, 3, team=2, form="1.0"), self.el(10, 3, team=1, form="5.0")]
        s = self.run_suggest(els, {1: 100}, fixtures=fixtures)["by_entry"]["100"][0]
        self.assertEqual(s["add"]["avg_fdr"], 2.0)
        self.assertEqual(s["add"]["outlook"], 6.0)
        self.assertEqual([f["opponent"] for f in s["add"]["fixtures"]], ["CCC", "CCC"])
        self.assertEqual([f["home"] for f in s["add"]["fixtures"]], [True, False])
        self.assertIsNone(s["drop"]["avg_fdr"])  # no upcoming fixtures: no adjustment
        self.assertEqual(s["drop"]["outlook"], 1.0)

    def test_at_most_six_suggestions_best_first(self):
        els = [self.el(i, 2, form="0.0") for i in range(1, 6)] + [self.el(i, 3, form="0.0") for i in range(6, 11)]
        els += [self.el(20 + i, 2, form=str(2 + i)) for i in range(5)] + [self.el(30 + i, 3, form=str(3 + i)) for i in range(5)]
        s = self.run_suggest(els, {i: 100 for i in range(1, 11)})["by_entry"]["100"]
        self.assertEqual(len(s), 6)
        self.assertEqual([x["gain"] for x in s], sorted((x["gain"] for x in s), reverse=True))

    def test_build_includes_suggestions_for_every_manager(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            write_auto_sub_fixture(tmp)
            d = build_stats.build(tmp)
            self.assertEqual(set(d["transfer_suggestions"]["by_entry"]), {"201"})
            self.assertEqual(d["transfer_suggestions"]["next_gw"], 2)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class RoundMatchesTest(unittest.TestCase):
    """The Live round tab's livescore list: every match in the gameweek,
    with each side's players and their stats from *that* match."""

    BOOT = {"teams": [{"id": 1, "short_name": "AAA", "name": "Alpha"},
                      {"id": 2, "short_name": "BBB", "name": "Beta"},
                      {"id": 3, "short_name": "CCC", "name": "Gamma"}],
            "elements": [{"id": 10, "team": 1}, {"id": 11, "team": 1}, {"id": 20, "team": 2},
                         {"id": 21, "team": 2}, {"id": 30, "team": 3}]}
    PLAYERS = {10: {"name": "Striker", "pos": "FWD"}, 11: {"name": "Keeper", "pos": "GKP"},
               20: {"name": "Defender", "pos": "DEF"}, 21: {"name": "Sub", "pos": "MID"},
               30: {"name": "Other", "pos": "MID"}}

    def explain(self, fid, minutes, points, clean=0):
        entries = [{"stat": "minutes", "value": minutes, "points": 2 if minutes >= 60 else (1 if minutes else 0)}]
        if clean:
            entries.append({"stat": "clean_sheets", "value": 1, "points": points - entries[0]["points"]})
        elif points > entries[0]["points"]:
            entries.append({"stat": "goals_scored", "value": 1, "points": points - entries[0]["points"]})
        return [entries, fid]

    def live(self):
        return {
            "fixtures": [
                {"id": 2, "kickoff_time": "2026-11-01T15:00:00Z", "team_h": 3, "team_a": 1, "started": False,
                 "finished": False, "finished_provisional": False, "team_h_score": None, "team_a_score": None, "stats": []},
                {"id": 1, "kickoff_time": "2026-10-31T12:30:00Z", "team_h": 1, "team_a": 2, "started": True,
                 "finished": False, "finished_provisional": True, "team_h_score": 2, "team_a_score": 0, "stats": [
                    {"s": "goals_scored", "h": [{"element": 10, "value": 1}], "a": []},
                    {"s": "own_goals", "h": [], "a": [{"element": 20, "value": 1}]},
                    {"s": "bonus", "h": [{"element": 10, "value": 3}], "a": []},
                    {"s": "defensive_contribution", "h": [], "a": [{"element": 20, "value": 9}]},
                    {"s": "yellow_cards", "h": [], "a": [{"element": 20, "value": 1}]},
                    {"s": "bps", "h": [{"element": 10, "value": 40}], "a": []}]},
                {"id": 3, "kickoff_time": "2026-11-02T20:00:00Z", "team_h": 2, "team_a": 3, "started": True,
                 "finished": False, "finished_provisional": False, "team_h_score": 1, "team_a_score": 0, "stats": [
                    {"s": "goals_scored", "h": [{"element": 20, "value": 1}], "a": []}]},
            ],
            "elements": {
                "10": {"explain": [self.explain(1, 90, 10)]},
                "11": {"explain": [self.explain(1, 90, 6, clean=1)]},
                # A double gameweek: the defender plays fixtures 1 and 3.
                "20": {"explain": [self.explain(1, 90, 2), self.explain(3, 70, 7)]},
                "21": {"explain": [self.explain(1, 0, 0)]},
                "30": {"explain": [self.explain(3, 90, 2)]},
            },
        }

    def matches(self):
        return build_stats._round_matches(self.live(), self.BOOT, self.PLAYERS, {10: 201})

    def test_matches_are_in_kickoff_order_with_status_and_scores(self):
        m = self.matches()
        self.assertEqual([x["id"] for x in m], [1, 2, 3])
        self.assertEqual([x["status"] for x in m], ["ft", "upcoming", "live"])
        self.assertEqual((m[0]["home"]["name"], m[0]["home"]["score"], m[0]["away"]["score"]), ("Alpha", 2, 0))
        self.assertIsNone(m[1]["home"]["score"])  # not kicked off: no score yet
        self.assertEqual(m[1]["home"]["players"], [])

    def test_players_carry_their_own_match_stats_and_owner(self):
        home = {p["name"]: p for p in self.matches()[0]["home"]["players"]}
        striker = home["Striker"]
        self.assertEqual((striker["minutes"], striker["points"], striker["goals_scored"], striker["bonus"]), (90, 10, 1, 3))
        self.assertEqual(striker["owner_entry_id"], 201)
        self.assertEqual(home["Keeper"]["clean_sheets"], 1)
        self.assertEqual(striker["bps"], 40)
        self.assertEqual(striker["bonus_provisional"], 0)  # official bonus already in

    def test_a_live_match_without_official_bonus_gets_provisional_bonus_from_bps(self):
        live = self.live()
        live["fixtures"][2]["stats"].append(
            {"s": "bps", "h": [{"element": 20, "value": 31}], "a": [{"element": 30, "value": 12}]})
        prov = build_stats._provisional_bonus(live)
        self.assertEqual(prov, {3: {20: 3, 30: 2}})  # match 1 has its official bonus, match 2 hasn't started
        m = {x["id"]: x for x in build_stats._round_matches(live, self.BOOT, self.PLAYERS, {}, provisional=prov)}
        d = m[3]["home"]["players"][0]
        self.assertEqual((d["name"], d["bonus"], d["bonus_provisional"], d["points"], d["bps"]), ("Defender", 3, 3, 10, 31))
        self.assertTrue(m[3]["bonus_provisional"])
        self.assertFalse(m[1]["bonus_provisional"])

    def test_players_without_minutes_in_the_match_are_left_out(self):
        away = [p["name"] for p in self.matches()[0]["away"]["players"]]
        self.assertEqual(away, ["Defender"])  # the unused sub isn't listed

    def test_a_double_gameweek_player_is_split_by_match(self):
        m = self.matches()
        first = m[0]["away"]["players"][0]
        second = m[2]["home"]["players"][0]
        self.assertEqual((first["minutes"], first["points"], first["own_goals"], first["defensive_contribution"],
                          first["yellow_cards"], first["goals_scored"]), (90, 2, 1, 9, 1, 0))
        self.assertEqual((second["minutes"], second["points"], second["goals_scored"], second["own_goals"]), (70, 7, 1, 0))

    def test_players_are_sorted_by_points_then_minutes(self):
        home = [p["name"] for p in self.matches()[0]["home"]["players"]]
        self.assertEqual(home, ["Striker", "Keeper"])

    def test_live_minute_comes_from_the_classic_feed_by_match_code(self):
        live = self.live()
        live["fixtures"][2]["code"] = 9003          # the live match
        live["fixtures"][0]["code"] = 9002          # upcoming: no minute even if the feed has one
        clock = [{"code": 9003, "minutes": 63}, {"code": 9002, "minutes": 5}]
        m = {x["id"]: x for x in build_stats._round_matches(live, self.BOOT, self.PLAYERS, {}, clock)}
        self.assertEqual(m[3]["minutes"], 63)
        self.assertIsNone(m[2]["minutes"])
        self.assertIsNone(m[1]["minutes"])        # finished

    def test_live_minute_falls_back_to_kickoff_and_team_names(self):
        clock = [{"code": None, "kickoff_time": "2026-11-02T20:00:00Z", "team_h": 7, "team_a": 8, "minutes": 71}]
        classic_teams = [{"id": 7, "short_name": "BBB"}, {"id": 8, "short_name": "CCC"}]
        m = build_stats._round_matches(self.live(), self.BOOT, self.PLAYERS, {}, clock, classic_teams)
        self.assertEqual([x["minutes"] for x in m], [None, None, 71])

    def test_no_clock_feed_means_no_minute(self):
        self.assertEqual([x["minutes"] for x in self.matches()], [None, None, None])

    def test_build_includes_matches_in_the_current_round(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            write_live_round_fixture(tmp)
            d = build_stats.build(tmp)
            self.assertIn("matches", d["current_round"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class BonusFromBpsTest(unittest.TestCase):
    """FPL's tie rules for 3/2/1 bonus."""

    def bonus(self, *values):
        return build_stats._bonus_from_bps(list(enumerate(values, start=1)))

    def test_top_three_get_three_two_one(self):
        self.assertEqual(self.bonus(40, 30, 20, 10), {1: 3, 2: 2, 3: 1})

    def test_tie_for_first_both_get_three_and_the_next_gets_one(self):
        self.assertEqual(self.bonus(30, 30, 25, 20), {1: 3, 2: 3, 3: 1})

    def test_tie_for_second_both_get_two_and_nobody_gets_one(self):
        self.assertEqual(self.bonus(30, 25, 25, 20), {1: 3, 2: 2, 3: 2})

    def test_tie_for_third_all_get_one(self):
        self.assertEqual(self.bonus(30, 25, 20, 20, 10), {1: 3, 2: 2, 3: 1, 4: 1})

    def test_three_way_tie_for_first(self):
        self.assertEqual(self.bonus(30, 30, 30, 20), {1: 3, 2: 3, 3: 3})

    def test_no_bps_yet_means_no_bonus(self):
        self.assertEqual(self.bonus(0, 0, 0), {})


class ProvisionalBonusBuildTest(unittest.TestCase):
    """The gameweek in progress folds provisional bonus into player points,
    the manager's live score and the standings; finished rounds don't."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        mock.write_raw(self.tmp, [[50, 40], [30, 20]])
        live = json.loads((self.tmp / "live" / "gw2.json").read_text())
        # Manager 0's slot-1 player (element 1) tops BPS in a live match, with
        # a free agent second; element 16 (manager 1, slot 1) third.
        live["fixtures"] = [{"id": 7, "started": True, "finished": False, "finished_provisional": False,
                             "team_h": 1, "team_a": 2, "kickoff_time": "2026-11-01T14:00:00Z", "stats": [
                                 {"s": "bonus", "h": [], "a": []},
                                 {"s": "bps", "h": [{"element": 1, "value": 35}, {"element": 100, "value": 28}],
                                  "a": [{"element": 16, "value": 20}]}]}]
        (self.tmp / "live" / "gw2.json").write_text(json.dumps(live))
        self.d = build_stats.build(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_provisional_bonus_is_added_to_the_live_round_score_and_total(self):
        pm = self.d["per_manager"]
        self.assertEqual((pm["101"]["live_points"], pm["101"]["live_bonus"], pm["101"]["total"]), (33, 3, 83))
        self.assertEqual((pm["102"]["live_points"], pm["102"]["live_bonus"], pm["102"]["total"]), (21, 1, 61))

    def test_live_round_players_show_it_as_provisional(self):
        rows = {p["id"]: p for p in self.d["current_round"]["all_players"]}
        self.assertEqual((rows[1]["bonus"], rows[1]["bonus_provisional"]), (3, 3))
        self.assertEqual((rows[100]["bonus"], rows[100]["bonus_provisional"]), (2, 2))

    def test_season_totals_include_it_and_carry_bps(self):
        ap = {p["id"]: p for p in self.d["all_players"]}
        self.assertEqual(ap[1]["bonus_provisional"], 3)
        self.assertIn("bps", ap[1])

    def test_data_checks_accept_a_site_total_that_has_not_added_it_yet(self):
        by = {c["entry_id"]: c for c in self.d["checks"]["standings"]}
        self.assertEqual(by[101]["matches"], "through_current_before_provisional_bonus")
        self.assertTrue(self.d["checks"]["all_ok"])


class AllPlayersTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        write_all_players_fixture(self.tmp)
        self.d = build_stats.build(self.tmp)
        self.by_id = {p["id"]: p for p in self.d["all_players"]}

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_no_current_round_before_any_gameweek_starts(self):
        self.assertIsNone(self.d["current_round"])

    def test_every_bootstrap_player_is_included(self):
        self.assertEqual(set(self.by_id), {501, 502, 503, 504})

    def test_draft_pick_uses_overall_index_not_the_per_round_pick(self):
        # Player D was pick 1 of round 2, which resets each round -- the
        # real overall draft rank is index 5, not the per-round pick 1.
        self.assertEqual(self.by_id[504]["draft_pick"], 5)
        self.assertEqual(self.by_id[501]["draft_pick"], 1)
        self.assertEqual(self.by_id[502]["draft_pick"], 2)

    def test_season_stats_for_the_club_squad_view(self):
        ann = self.by_id[501]
        self.assertEqual((ann["minutes"], ann["starts"], ann["goals_scored"], ann["assists"],
                          ann["clean_sheets"], ann["defensive_contribution"], ann["bonus"], ann["saves"]),
                         (900, 10, 0, 1, 4, 12, 7, 30))
        self.assertEqual(ann["form"], 6.5)
        self.assertEqual((ann["status"], ann["chance"]), ("d", 75))
        self.assertIn("Knock", ann["news"])
        # Missing fields fall back to zero / available.
        cid = self.by_id[503]
        self.assertEqual((cid["minutes"], cid["defensive_contribution"], cid["form"], cid["status"], cid["chance"]),
                         (0, 0, 0.0, "a", None))

    def test_undrafted_player_has_no_draft_pick(self):
        self.assertIsNone(self.by_id[503]["draft_pick"])

    def test_ever_owned_via_draft_history_alone(self):
        # Player D was drafted but never appears in element_status or a
        # transaction since -- draft history alone must mark it "ever owned".
        self.assertTrue(self.by_id[504]["ever_owned"])
        self.assertIsNone(self.by_id[504]["owner_entry_id"])  # currently a free agent

    def test_owner_is_the_current_owner_not_who_drafted_or_traded_them(self):
        self.assertEqual(self.by_id[501]["owner_entry_id"], 101)
        self.assertIsNone(self.by_id[502]["owner_entry_id"])  # dropped, now a free agent
        self.assertIsNone(self.by_id[503]["owner_entry_id"])

    def test_ever_owned_covers_current_owners_and_past_transactions(self):
        self.assertTrue(self.by_id[501]["ever_owned"])
        self.assertTrue(self.by_id[502]["ever_owned"])   # free agent now, but was traded
        self.assertFalse(self.by_id[503]["ever_owned"])  # untouched all season

    def test_average_uses_points_per_game_when_present(self):
        self.assertEqual(self.by_id[501]["avg_points"], 8.0)

    def test_average_falls_back_to_total_points_over_starts(self):
        self.assertEqual(self.by_id[502]["avg_points"], 6.0)  # 30 / 5

    def test_average_is_zero_not_a_crash_when_starts_is_zero(self):
        self.assertEqual(self.by_id[503]["avg_points"], 0.0)

    def test_name_club_and_position_come_from_bootstrap(self):
        self.assertEqual((self.by_id[501]["name"], self.by_id[501]["club"], self.by_id[501]["pos"]),
                         ("Ann", "ARS", "GKP"))
        self.assertEqual(self.by_id[502]["pos"], "DEF")
        self.assertEqual(self.by_id[503]["pos"], "MID")


class ScorersByTeamTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        write_scorers_fixture(self.tmp)
        self.d = build_stats.build(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_all_scorers_included_not_just_top_5(self):
        team201 = self.d["players"]["scorers_by_manager"]["201"]
        self.assertEqual(len(team201), 6)

    def test_zero_point_players_are_excluded(self):
        team201 = self.d["players"]["scorers_by_manager"]["201"]
        self.assertNotIn("Dan", [p["name"] for p in team201])

    def test_ordered_by_points_desc_then_name(self):
        team201 = self.d["players"]["scorers_by_manager"]["201"]
        self.assertEqual([(p["name"], p["points"], p["starts"]) for p in team201],
                         [("Cid", 40, 2), ("Ann", 10, 2), ("Ben", 5, 5),
                          ("Fay", 5, 5), ("Gus", 5, 5), ("Hal", 1, 1)])

    def test_transferred_player_appears_under_both_teams(self):
        team201 = {p["name"]: p for p in self.d["players"]["scorers_by_manager"]["201"]}
        team202 = {p["name"]: p for p in self.d["players"]["scorers_by_manager"]["202"]}
        self.assertEqual((team201["Ann"]["points"], team201["Ann"]["starts"]), (10, 2))
        self.assertEqual((team202["Ann"]["points"], team202["Ann"]["starts"]), (9, 3))

    def test_no_leftover_low_scorer_fields(self):
        self.assertNotIn("low_by_manager", self.d["players"])
        self.assertNotIn("low_scorers_min_starts", self.d["players"])
        self.assertNotIn("top_by_manager", self.d["players"])


# Four real Premier League teams (distinct from the fantasy ones above), to
# check the "next 5 fixtures" / "favourite" logic in isolation.
# SFC is strong everywhere, WFC is weak everywhere, MFC and EFC are
# identically mid-strength (an exact tie, on purpose).
CLASSIC_TEAMS = [
    {"id": 1, "name": "Strong FC", "short_name": "SFC", "strength_overall_home": 5, "strength_overall_away": 4},
    {"id": 2, "name": "Weak FC", "short_name": "WFC", "strength_overall_home": 2, "strength_overall_away": 1},
    {"id": 3, "name": "Mid FC", "short_name": "MFC", "strength_overall_home": 3, "strength_overall_away": 3},
    {"id": 4, "name": "Even FC", "short_name": "EFC", "strength_overall_home": 3, "strength_overall_away": 3},
]


def _fixture(event, team_h, team_a, kickoff, h_diff=3, a_diff=3):
    return {"event": event, "team_h": team_h, "team_a": team_a, "kickoff_time": kickoff,
            "team_h_difficulty": h_diff, "team_a_difficulty": a_diff, "finished": False}


class FixturesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        fixtures = [
            _fixture(7, 1, 2, "2026-10-17T11:30:00Z", h_diff=1, a_diff=5),   # SFC(H) vs WFC(A)
            _fixture(8, 2, 1, "2026-10-24T11:30:00Z", h_diff=5, a_diff=1),   # WFC(H) vs SFC(A)
            _fixture(9, 3, 1, "2026-10-31T11:30:00Z"),                      # MFC(H) vs SFC(A)
            _fixture(7, 3, 4, "2026-10-17T14:00:00Z"),                      # MFC(H) vs EFC(A) -- a tie
            # SFC's 3rd-6th fixtures, to check the next-5 cap and ordering.
            _fixture(10, 1, 2, "2026-11-07T11:30:00Z"),
            _fixture(11, 1, 2, "2026-11-14T11:30:00Z"),
            _fixture(12, 1, 2, "2026-11-21T11:30:00Z"),
            _fixture(13, 1, 2, "2026-11-28T11:30:00Z"),
        ]
        mock.write_raw(self.tmp, SCORES, classic_teams=CLASSIC_TEAMS, fixtures=fixtures)
        self.d = build_stats.build(self.tmp)
        self.by_short = {t["short_name"]: t for t in self.d["fixtures_by_team"]}

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_every_classic_team_gets_an_entry(self):
        self.assertEqual(set(self.by_short), {"SFC", "WFC", "MFC", "EFC"})

    def test_strong_team_is_favourite_home_and_away(self):
        sfc = self.by_short["SFC"]["fixtures"]
        gw7 = next(f for f in sfc if f["gw"] == 7)  # SFC home vs WFC away: 5 > 1
        self.assertTrue(gw7["favourite"])
        self.assertTrue(gw7["home"])
        self.assertEqual(gw7["opponent"], "WFC")
        gw8 = next(f for f in sfc if f["gw"] == 8)  # SFC away vs WFC home: 4 > 2
        self.assertTrue(gw8["favourite"])
        self.assertFalse(gw8["home"])

    def test_weak_team_is_never_favourite_against_the_strong_team(self):
        wfc = self.by_short["WFC"]["fixtures"]
        gw7 = next(f for f in wfc if f["gw"] == 7)  # WFC away vs SFC home: 1 < 5
        self.assertFalse(gw7["favourite"])
        gw8 = next(f for f in wfc if f["gw"] == 8)  # WFC home vs SFC away: 2 < 4
        self.assertFalse(gw8["favourite"])

    def test_equal_strength_is_no_favourite_for_either_side(self):
        mfc = self.by_short["MFC"]["fixtures"]
        efc = self.by_short["EFC"]["fixtures"]
        self.assertIsNone(next(f for f in mfc if f["opponent"] == "EFC")["favourite"])
        self.assertIsNone(next(f for f in efc if f["opponent"] == "MFC")["favourite"])

    def test_own_difficulty_rating_is_exposed_separately_from_favourite(self):
        sfc = self.by_short["SFC"]["fixtures"]
        gw7 = next(f for f in sfc if f["gw"] == 7)
        self.assertEqual(gw7["difficulty"], 1)  # SFC's own (easy) rating for that fixture

    def test_only_the_next_5_fixtures_are_kept_in_order(self):
        sfc = self.by_short["SFC"]["fixtures"]
        self.assertEqual(len(sfc), 5)
        self.assertEqual([f["gw"] for f in sfc], [7, 8, 9, 10, 11])


if __name__ == "__main__":
    unittest.main()


class PlayerHistoryTest(unittest.TestCase):
    """All players tab: each player's season, match by match."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    @staticmethod
    def fx(fid, h, a, hs, as_, started=True, finished=True, stats=()):
        return {"id": fid, "team_h": h, "team_a": a, "team_h_score": hs, "team_a_score": as_,
                "started": started, "finished": finished, "finished_provisional": finished,
                "kickoff_time": f"2026-08-{fid:02d}T15:00:00Z", "stats": list(stats)}

    def build(self, provisional=None, cur=2):
        # GW1: one match each. GW2: team 1 plays twice (a double gameweek),
        # plus a match that hasn't kicked off.
        _dump(self.tmp, "live/gw1.json", {
            "fixtures": [self.fx(1, 1, 2, 2, 1)],
            "elements": {
                "10": {"explain": [[[{"stat": "minutes", "value": 90, "points": 2},
                                     {"stat": "goals_scored", "value": 1, "points": 4}], 1]],
                       "stats": {"minutes": 90, "goals_scored": 1, "assists": 0, "clean_sheets": 0,
                                 "defensive_contribution": 7, "bonus": 3, "bps": 40, "total_points": 9}},
                "11": {"explain": [[[{"stat": "minutes", "value": 90, "points": 2},
                                     {"stat": "saves", "value": 6, "points": 2}], 1]],
                       "stats": {"minutes": 90, "saves": 6, "total_points": 4}},
                "20": {"explain": [[[{"stat": "minutes", "value": 0, "points": 0}], 1]],
                       "stats": {"minutes": 0, "total_points": 0}},
            }})
        _dump(self.tmp, "live/gw2.json", {
            "fixtures": [
                self.fx(2, 1, 3, 0, 0, stats=[{"s": "defensive_contribution", "h": [{"element": 10, "value": 4}], "a": []},
                                              {"s": "bps", "h": [{"element": 10, "value": 12}], "a": []}]),
                self.fx(3, 4, 1, 1, 3, finished=False,
                        stats=[{"s": "goals_scored", "h": [], "a": [{"element": 10, "value": 2}]},
                               {"s": "bps", "h": [], "a": [{"element": 10, "value": 50}]}]),
                self.fx(4, 2, 3, None, None, started=False, finished=False),
            ],
            "elements": {
                "10": {"explain": [
                    [[{"stat": "minutes", "value": 90, "points": 2}, {"stat": "clean_sheets", "value": 1, "points": 1}], 2],
                    [[{"stat": "minutes", "value": 30, "points": 1}, {"stat": "goals_scored", "value": 2, "points": 8}], 3]],
                    "stats": {"minutes": 120, "goals_scored": 2, "total_points": 12}},
            }})
        return build_stats._player_history(self.tmp, [1, 2], {1: "AAA", 2: "BBB", 3: "CCC", 4: "DDD"},
                                           provisional or {}, cur)

    def rows(self, hist, el):
        F = hist["fields"]
        return {r[0]: dict(zip(F, r)) for r in hist["rows"].get(str(el), [])}

    def test_started_matches_only_with_scores_and_status(self):
        hist = self.build()
        self.assertEqual(set(hist["fixtures"]), {"1", "2", "3"})   # GW2's unstarted match is left out
        self.assertEqual(hist["fixtures"]["1"], {"gw": 1, "kickoff": "2026-08-01T15:00:00Z", "h": 1, "a": 2,
                                                 "hs": 2, "as": 1, "status": "ft"})
        self.assertEqual(hist["fixtures"]["3"]["status"], "live")
        self.assertEqual(hist["teams"]["4"], "DDD")

    def test_single_match_uses_the_players_gameweek_stats(self):
        r = self.rows(self.build(), 10)[1]
        self.assertEqual((r["minutes"], r["goals_scored"], r["assists"], r["clean_sheets"],
                          r["defensive_contribution"], r["bonus"], r["bps"], r["points"]),
                         (90, 1, 0, 0, 7, 3, 40, 9))

    def test_double_gameweek_is_split_per_match(self):
        rows = self.rows(self.build(), 10)
        self.assertEqual((rows[2]["minutes"], rows[2]["clean_sheets"], rows[2]["defensive_contribution"],
                          rows[2]["bps"], rows[2]["points"]), (90, 1, 4, 12, 3))
        self.assertEqual((rows[3]["minutes"], rows[3]["goals_scored"], rows[3]["bps"], rows[3]["points"]),
                         (30, 2, 50, 9))
        self.assertEqual(rows[2]["points"] + rows[3]["points"], 12)

    def test_saves_per_match(self):
        self.assertEqual(self.rows(self.build(), 11)[1]["saves"], 6)
        self.assertEqual(self.rows(self.build(), 10)[1]["saves"], 0)

    def test_zero_minute_appearances_are_left_out(self):
        self.assertEqual(self.rows(self.build(), 20), {})

    def test_live_round_provisional_bonus_is_added_to_that_match(self):
        r = self.rows(self.build(provisional={3: {10: 3}}), 10)[3]
        self.assertEqual((r["bonus"], r["bonus_provisional"], r["points"]), (3, 3, 12))
        # Only the gameweek in progress gets it.
        r = self.rows(self.build(provisional={3: {10: 3}}, cur=5), 10)[3]
        self.assertEqual((r["bonus"], r["points"]), (0, 9))

    def test_build_exposes_history_and_team_ids(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            write_all_players_fixture(tmp)
            d = build_stats.build(tmp)
            self.assertIn("player_history", d)
            self.assertEqual(d["player_history"]["fields"][0], "fixture")
            self.assertEqual({p["id"]: p["team_id"] for p in d["all_players"]}[501], 1)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class VersionFileTest(unittest.TestCase):
    def test_build_writes_a_tiny_version_file_next_to_the_data(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(tmp, ignore_errors=True))
        write_all_players_fixture(tmp)
        d = build_stats.build(tmp)
        build_stats.write(d, tmp / "docs")
        version = json.loads((tmp / "docs" / "version.json").read_text())
        self.assertEqual(version, {"generated_at": d["meta"]["generated_at"]})


class PitchMatchStateTest(unittest.TestCase):
    """Live round pitch colours: each player's real-match state ("over",
    "live", "upcoming") and whether they started it."""

    def build(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(tmp, ignore_errors=True))
        write_auto_sub_fixture(tmp)
        boot_path = tmp / "bootstrap.json"
        boot = json.loads(boot_path.read_text())
        team_of = {3: 2, 5: 5}          # 3 plays a match not yet started, 5 one in progress
        for el in boot["elements"]:
            el["team"] = team_of.get(el["id"], 1)
        boot["teams"] += [{"id": t, "short_name": f"T{t}"} for t in (2, 3, 4, 5, 6)]
        boot_path.write_text(json.dumps(boot))
        live_path = tmp / "live" / "gw1.json"
        live = json.loads(live_path.read_text())
        live["elements"]["2"]["stats"]["starts"] = 0      # 90 minutes... off the bench in this fixture
        live["elements"]["2"]["stats"]["minutes"] = 20
        live["elements"]["5"]["stats"]["starts"] = 1
        live["elements"]["5"]["explain"] = [[[{"stat": "minutes", "value": 90, "points": 2},
                                              {"stat": "goals_conceded", "value": 1, "points": 0},
                                              {"stat": "bonus", "value": 2, "points": 2}], 3]]
        live["fixtures"] = [
            {"team_h": 1, "team_a": 4, "started": True, "finished": False, "finished_provisional": True},
            {"team_h": 2, "team_a": 3, "started": False, "finished": False, "finished_provisional": False},
            {"team_h": 5, "team_a": 6, "started": True, "finished": False, "finished_provisional": False},
        ]
        live_path.write_text(json.dumps(live))
        d = build_stats.build(tmp)
        return {p["id"]: p for t in d["current_round"]["teams"] for p in t["xi"] + t["bench"]}

    def test_match_state_per_player(self):
        players = self.build()
        self.assertEqual(players[1]["match"], "over")       # team 1: finished_provisional
        self.assertEqual(players[3]["match"], "upcoming")   # team 2: not kicked off
        self.assertEqual(players[5]["match"], "live")       # team 5: in progress

    def test_points_breakdown_matches_the_points(self):
        p = self.build()[5]
        self.assertEqual(p["breakdown"], [{"stat": "minutes", "value": 90, "points": 2},
                                          {"stat": "bonus", "value": 2, "points": 2}])   # zero-point items left out
        self.assertEqual(sum(r["points"] for r in p["breakdown"]), p["points"])
        # No FPL breakdown in the feed: an empty list (the pop-up says so).
        self.assertEqual(self.build()[2]["breakdown"], [])

    def test_detailed_live_stats_only_for_players_who_played(self):
        players = self.build()
        self.assertIn("detail", players[5])                 # 90 minutes
        self.assertEqual(players[5]["detail"]["tackles"], 0)
        self.assertIn("expected_goals", players[5]["detail"])
        self.assertNotIn("detail", players[3])              # 0 minutes

    def test_starts_comes_from_the_live_feed(self):
        players = self.build()
        self.assertEqual((players[2]["minutes"], players[2]["starts"]), (20, 0))   # came on from the bench
        self.assertEqual(players[5]["starts"], 1)
        self.assertEqual(players[4]["starts"], 0)                                  # missing -> 0


class ReturnDateTest(unittest.TestCase):
    """The date an injured or suspended player is available again, read
    from FPL's news text (which has no year)."""

    def test_expected_back_and_suspended_until(self):
        self.assertEqual(build_stats.return_date("Thigh injury - Expected back 20 Dec", "2026-10-21T20:30:09Z"), "2026-12-20")
        self.assertEqual(build_stats.return_date("Suspended until 5 Dec", "2026-11-29T16:30:05Z"), "2026-12-05")

    def test_year_rolls_over(self):
        self.assertEqual(build_stats.return_date("Hamstring injury - Expected back 1 Feb", "2026-12-01T10:00:00Z"), "2027-02-01")

    def test_news_added_just_after_the_date_stays_this_year(self):
        self.assertEqual(build_stats.return_date("Suspended until 5 Dec", "2026-12-06T09:00:00Z"), "2026-12-05")

    def test_no_date(self):
        for news in ("Calf injury - Unknown return date", "Illness - 75% chance of playing", "Has joined Juventus on loan", "", None):
            self.assertIsNone(build_stats.return_date(news, "2026-12-01T10:00:00Z"))

    def test_bad_day_or_month(self):
        self.assertIsNone(build_stats.return_date("Expected back 31 Foo", "2026-12-01T10:00:00Z"))
        self.assertIsNone(build_stats.return_date("Expected back 31 Feb", "2026-12-01T10:00:00Z"))


class ReturnDateInDataTest(unittest.TestCase):
    def test_all_players_and_suggestions_carry_back(self):
        src = (Path(build_stats.__file__)).read_text(encoding="utf-8")
        self.assertIn('"back": return_date(p.get("news"), p.get("news_added")),', src)
        self.assertEqual(src.count('"back": return_date('), 2)
        self.assertIn('"kickoff": f.get("kickoff_time"),', src)


class WaiversFlagTest(unittest.TestCase):
    def test_all_players_flag_unowned_players_on_waivers(self):
        src = Path(build_stats.__file__).read_text(encoding="utf-8")
        self.assertIn('on_waivers = {s["element"] for s in status_list if s.get("status") == "w" and s.get("owner") is None}', src)
        self.assertIn('"waivers": pid_ in on_waivers,', src)
