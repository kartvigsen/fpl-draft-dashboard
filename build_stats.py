#!/usr/bin/env python3
"""Turn the raw FPL Draft JSON in data/raw/ into docs/data.js for the dashboard.

Scoring notes (your league is a total-points league, so the API has no match
list; round scores are derived):
  * A manager's round score = live points of their final starting XI
    (positions 1-11, after automatic substitutions).
  * If the API also gives an official round score, that one is used and any
    difference is reported under "checks".
  * Only FINISHED gameweeks count towards records and rounds won.
    The gameweek in progress is shown separately as provisional; running
    totals, charts and bench figures fold it in, labelled "live".
  * A tied top score counts as a round won for every tied manager.
  * Transactions = accepted moves only (result "a"). Denied bids are a
    separate stat.
"""
import json
import re
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw"
DOCS = ROOT / "docs"
POS = {1: "GKP", 2: "DEF", 3: "MID", 4: "FWD"}


SEASON_STAT_KEYS = ("minutes", "starts", "goals_scored", "assists", "clean_sheets",
                    "defensive_contribution", "bonus", "bps", "saves", "yellow_cards", "red_cards")


def _bonus_from_bps(bps_rows):
    """FPL's bonus rule for one match: 3/2/1 to the top three BPS scores.
    Ties share the higher award and push the next player down -- two tied
    first get 3 each and the next gets 1; two tied second get 2 each and
    the next gets nothing; any number tied third get 1 each.
    bps_rows: [(element, bps)]. Returns {element: bonus}."""
    out, placed = {}, 0
    ordered = sorted(bps_rows, key=lambda r: -r[1])
    i = 0
    while i < len(ordered) and placed < 3:
        value = ordered[i][1]
        group = [e for e, v in ordered[i:] if v == value]
        if value <= 0:
            break
        award = 3 - placed
        for e in group:
            out[e] = award
        placed += len(group)
        i += len(group)
    return out


def _provisional_bonus(live):
    """Provisional bonus per match while FPL hasn't confirmed it yet:
    {fixture id: {element: bonus}}, for every match that has kicked off
    but has no official bonus in the feed. Once FPL adds the real bonus to
    a match (usually about an hour after full time) it drops out of here
    and the official figure, already in total_points, takes over."""
    out = {}
    for f in (live or {}).get("fixtures") or []:
        if not f.get("started"):
            continue
        stats = {s.get("s"): s for s in f.get("stats") or []}
        official = stats.get("bonus") or {}
        if (official.get("h") or []) or (official.get("a") or []):
            continue
        bps = stats.get("bps") or {}
        rows = [(it["element"], it.get("value", 0) or 0)
                for side in ("h", "a") for it in (bps.get(side) or []) if it.get("element") is not None]
        awards = _bonus_from_bps(rows)
        if awards:
            out[f.get("id")] = awards
    return out


def _sum_by_element(per_fixture):
    tot = {}
    for awards in per_fixture.values():
        for e, v in awards.items():
            tot[e] = tot.get(e, 0) + v
    return tot


_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
_BACK_RE = re.compile(r"(?:expected back|until)\s+(\d{1,2})\s+([a-z]{3})", re.I)


def return_date(news, news_added=None):
    """The date a player is available again, from FPL's news text:
    "Hamstring injury - Expected back 12 Dec" or "Suspended until 5 Dec"
    give "YYYY-MM-DD" (FPL's date is the first day he can play again).
    The news has no year, so it's the first such date on or after the day
    the news was added (a December note about "1 Feb" means next year).
    None when there's no date ("Unknown return date", a doubt, no news)."""
    m = _BACK_RE.search(news or "")
    if not m or m.group(2).lower() not in _MONTHS:
        return None
    day, month = int(m.group(1)), _MONTHS[m.group(2).lower()]
    try:
        base = datetime.fromisoformat(str(news_added).replace("Z", "+00:00")).date() if news_added else None
    except ValueError:
        base = None
    base = base or datetime.now(timezone.utc).date()
    for year in (base.year, base.year + 1):
        try:
            d = base.replace(year=year, month=month, day=day)
        except ValueError:
            continue
        # a few days' slack: news added on 6 Dec saying "until 5 Dec" is this year
        if (d - base).days >= -7:
            return d.isoformat()
    return None


def _num(v):
    try:
        return round(float(v), 1)
    except (TypeError, ValueError):
        return 0.0


def _load(path, default=None):
    p = Path(path)
    if not p.exists():
        return default
    return json.loads(p.read_text(encoding="utf-8"))


def _rank_desc(values):
    """Competition ranking (1,1,3,4) for {key: value}; higher value = better rank."""
    order = sorted(values.items(), key=lambda kv: -kv[1])
    ranks, prev, prev_rank = {}, None, 0
    for i, (k, v) in enumerate(order, start=1):
        rank = prev_rank if v == prev else i
        ranks[k], prev, prev_rank = rank, v, rank
    return ranks


def build(raw=RAW, now=None):
    raw = Path(raw)
    game = _load(raw / "game.json", {})
    details = _load(raw / "league_details.json", {})
    boot = _load(raw / "bootstrap.json", {})
    tx_raw = _load(raw / "transactions.json", [])
    if isinstance(tx_raw, dict):
        tx_raw = tx_raw.get("transactions", [])
    status_raw = _load(raw / "element_status.json", {})
    status_list = status_raw.get("element_status", []) if isinstance(status_raw, dict) else (status_raw or [])
    draft_raw = _load(raw / "draft_choices.json", {})
    draft_choices = draft_raw.get("choices", []) if isinstance(draft_raw, dict) else (draft_raw or [])
    classic_teams = _load(raw / "classic_teams.json", []) or []
    fixtures_raw = _load(raw / "fixtures.json", []) or []

    cur = int(game.get("current_event") or 0)
    cur_done = bool(game.get("current_event_finished"))
    last_final = cur if cur_done else cur - 1
    # Waivers/free-agent moves for the next gameweek are often processed
    # before the draft API's own "current_event" rolls over to it, so a
    # gameweek can have transactions before it's otherwise visible here.
    max_tx_gw = max((t.get("event") for t in tx_raw if isinstance(t.get("event"), int)), default=0)
    all_gws = list(range(1, max(cur, max_tx_gw) + 1))
    fin_gws = [g for g in all_gws if g <= last_final]
    # Lineups/live points only exist once a gameweek has actually started --
    # unlike all_gws, this stays bounded to cur so a future gameweek that
    # only has early transactions isn't reported as a missing lineup.
    started_gws = list(range(1, cur + 1))

    # ---- managers -------------------------------------------------------
    entries = sorted(details.get("league_entries", []), key=lambda e: e["entry_id"])
    managers = []
    for i, e in enumerate(entries):
        first = (e.get("player_first_name") or "").strip()
        last = (e.get("player_last_name") or "").strip()
        managers.append({
            "entry_id": e["entry_id"],
            "league_entry_id": e.get("id"),
            "team": e.get("entry_name", ""),
            "manager": f"{first} {last}".strip(),
            "first": first or e.get("short_name", ""),
            "color": i,  # fixed slot per manager, never per rank
        })
    eids = [m["entry_id"] for m in managers]

    # ---- players --------------------------------------------------------
    teams = {t["id"]: t.get("short_name") or t.get("name", "") for t in boot.get("teams", [])}
    players = {}
    for p in boot.get("elements", []):
        players[p["id"]] = {
            "name": p.get("web_name") or p.get("second_name") or str(p["id"]),
            "pos": POS.get(p.get("element_type"), "?"),
            "team": teams.get(p.get("team"), ""),
        }

    def pinfo(eid_):
        info = players.get(eid_, {"name": f"Player {eid_}", "pos": "?", "team": ""})
        return {"id": eid_, **info}

    # ---- live points per gameweek --------------------------------------
    elem_team = {p["id"]: p.get("team") for p in boot.get("elements", [])}
    pp = {}      # gw -> {element: points}
    mins = {}    # gw -> {element: minutes played}
    team_fx = {}  # gw -> {team id: [fixtures]}, or None if the live file has no fixtures
    # Provisional bonus (top 3 BPS per match not yet confirmed by FPL) only
    # applies to the gameweek in progress; finished gameweeks are official.
    prov_fx, prov_bonus = {}, {}
    for gw in started_gws:
        live = _load(raw / "live" / f"gw{gw}.json", {}) or {}
        elems = live.get("elements", {}) or {}
        pp[gw] = {int(k): (v.get("stats", {}) or {}).get("total_points", 0) or 0
                  for k, v in elems.items()}
        if gw == cur and not cur_done:
            prov_fx = _provisional_bonus(live)
            prov_bonus = _sum_by_element(prov_fx)
            for e, b in prov_bonus.items():
                pp[gw][e] = pp[gw].get(e, 0) + b
        mins[gw] = {int(k): (v.get("stats", {}) or {}).get("minutes", 0) or 0
                    for k, v in elems.items()}
        if "fixtures" in live:
            by_team = {}
            for f in live.get("fixtures") or []:
                for t in (f.get("team_h"), f.get("team_a")):
                    by_team.setdefault(t, []).append(f)
            team_fx[gw] = by_team
        else:
            team_fx[gw] = None

    def match_over(gw, e):
        fx = team_fx.get(gw)
        if fx is None:
            return True
        return all(f.get("finished") or f.get("finished_provisional")
                   for f in fx.get(elem_team.get(e), []))

    def provisional_subs(xi, bench, gw):
        """The draft API only fills in "subs" once a gameweek is final, so a
        round still in progress needs its own provisional read of the same
        rule: a starting player with 0 minutes is covered by the next bench
        player (in bench order) who actually played -- a keeper only ever
        covers a keeper. This doesn't check formation validity, which the
        real rule does, but matches it for the common case.

        0 minutes only means "didn't play" once the player's match is over,
        so a starter whose match hasn't finished is never subbed out, and a
        bench player whose match hasn't finished blocks the queue (they may
        still come on) rather than being skipped.
        """
        minutes_map = mins.get(gw, {})
        is_gk = lambda e: players.get(e, {}).get("pos") == "GKP"
        played = lambda e: minutes_map.get(e, 0) > 0
        didnt_play = lambda e: not played(e) and match_over(gw, e)

        def next_sub(candidates):
            for e in candidates:
                if played(e):
                    return e
                if not match_over(gw, e):
                    return None
            return None

        gk_out = next((e for e in xi if is_gk(e) and didnt_play(e)), None)
        gk_in = next_sub([e for e in bench if is_gk(e)])
        if gk_out and gk_in:
            xi[xi.index(gk_out)] = gk_in
            bench[bench.index(gk_in)] = gk_out
        bench_outfield = [e for e in bench if not is_gk(e)]
        for out_ in [e for e in xi if not is_gk(e) and didnt_play(e)]:
            in_ = next_sub(bench_outfield)
            if in_ is None:
                continue
            xi[xi.index(out_)] = in_
            bench[bench.index(in_)] = out_
            bench_outfield.remove(in_)
        return xi, bench

    # ---- lineups & round scores ----------------------------------------
    scores = {gw: {} for gw in all_gws}        # gw -> {eid: points or None}
    computed = {gw: {} for gw in all_gws}
    official = {gw: {} for gw in all_gws}
    contrib = {eid: {} for eid in eids}         # eid -> element -> {gw: pts} (in XI)
    bench_pts = {eid: {} for eid in eids}       # eid -> {gw: pts}
    bench_final = {}                            # (eid, gw) -> bench elements after subs
    xi_size = {}
    mismatches = []
    missing = []
    for gw in started_gws:
        for eid in eids:
            data = _load(raw / "entries" / str(eid) / f"gw{gw}.json")
            if not data or not data.get("picks"):
                scores[gw][eid] = None
                missing.append({"gw": gw, "entry_id": eid})
                continue
            picks = sorted(data["picks"], key=lambda p: p.get("position", 99))
            xi = [p["element"] for p in picks if p.get("position", 99) <= 11]
            bench = [p["element"] for p in picks if p.get("position", 99) > 11]
            subs_raw = data.get("subs") or []
            if subs_raw:
                for s in subs_raw:
                    out_, in_ = s.get("element_out"), s.get("element_in")
                    if out_ in xi and in_ in bench:  # ignore if picks are already post-sub
                        xi[xi.index(out_)] = in_
                        bench[bench.index(in_)] = out_
            else:
                xi, bench = provisional_subs(xi, bench, gw)
            pts_map = pp.get(gw, {})
            comp = sum(pts_map.get(e, 0) for e in xi)
            computed[gw][eid] = comp
            eh = data.get("entry_history") or {}
            off = eh.get("points") if isinstance(eh.get("points"), int) else None
            official[gw][eid] = off
            scores[gw][eid] = off if off is not None else comp
            if off is not None and off != comp:
                mismatches.append({"gw": gw, "entry_id": eid, "computed": comp, "official": off})
            for e in xi:
                contrib[eid].setdefault(e, {})[gw] = pts_map.get(e, 0)
            bench_pts[eid][gw] = sum(pts_map.get(e, 0) for e in bench)
            bench_final[(eid, gw)] = bench
            xi_size[(gw, eid)] = len(xi)

    complete = [g for g in fin_gws if all(scores[g].get(e) is not None for e in eids)]
    # Finished rounds plus the gameweek in progress (if any). Bench figures use
    # this so they update live, like the running totals; the live part is
    # provisional (a bench player can still be auto-subbed in) and the
    # frontend labels it "live".
    live_gw = cur if (cur and not cur_done) else None
    with_live = complete + ([live_gw] if live_gw and live_gw not in complete else [])

    # Points scored by a player while sitting on a manager's bench (after automatic
    # substitutions), one row per player per round, the live round included.
    missed = []
    for (eid, gw), bench_list in bench_final.items():
        if gw not in with_live:
            continue
        for el in bench_list:
            pts = pp.get(gw, {}).get(el, 0)
            if pts > 0:
                missed.append({**pinfo(el), "points": pts, "gw": gw, "entry_id": eid})
    missed.sort(key=lambda r: (-r["points"], r["gw"], r["entry_id"], r["id"]))

    # ---- rounds ---------------------------------------------------------
    rounds = []
    for gw in all_gws:
        sc = scores[gw]
        entry = {
            "gw": gw,
            "finished": gw <= last_final,
            "scores": {str(e): sc.get(e) for e in eids},
            "winners": [], "lowest": [], "margin": None,
        }
        vals = [v for v in sc.values() if v is not None]
        if gw in complete and vals:
            hi, lo = max(vals), min(vals)
            entry["winners"] = [e for e in eids if sc[e] == hi]
            entry["lowest"] = [e for e in eids if sc[e] == lo]
            ordered = sorted(vals, reverse=True)
            entry["margin"] = ordered[0] - ordered[1] if len(ordered) > 1 else None
        rounds.append(entry)

    # ---- per-manager stats ---------------------------------------------
    tx_list = []
    for t in tx_raw:
        tx_list.append({
            "id": t.get("id"), "gw": t.get("event"), "entry_id": t.get("entry"),
            "kind": t.get("kind"), "result": t.get("result"), "added": t.get("added"),
            "element_in": t.get("element_in"), "element_out": t.get("element_out"),
        })
    accepted = [t for t in tx_list if t["result"] == "a"]

    # ---- all Premier League players (not just those rostered here) ------
    # "owner" in element_status is a manager's entry_id (the same id used
    # everywhere else in this file), or None for a free agent.
    owner_by_element = {s["element"]: s.get("owner") for s in status_list if s.get("owner") is not None}
    # Unowned players dropped since the last deadline sit on waivers ("w")
    # until waivers are processed; the rest are free agents ("a").
    on_waivers = {s["element"] for s in status_list if s.get("status") == "w" and s.get("owner") is None}
    # Draft choices are numbered per round ("pick": 1..N within the round,
    # resetting each round) and overall ("index": 1, 2, 3... for the whole
    # draft) -- "index" is the draft rank shown in the UI (e.g. "Pick 23").
    draft_pick_by_element = {c["element"]: c["index"] for c in draft_choices
                              if c.get("element") is not None and c.get("index") is not None}
    ever_owned = (set(owner_by_element)
                  | set(draft_pick_by_element)
                  | {t["element_in"] for t in accepted if t["element_in"] is not None}
                  | {t["element_out"] for t in accepted if t["element_out"] is not None})

    def points_per_game(p):
        raw_ppg = p.get("points_per_game")
        try:
            if raw_ppg not in (None, ""):
                return round(float(raw_ppg), 1)
        except (TypeError, ValueError):
            pass
        starts_ct = p.get("starts") or 0
        return round((p.get("total_points", 0) or 0) / starts_ct, 1) if starts_ct else 0.0

    all_players = []
    for p in boot.get("elements", []):
        pid_ = p["id"]
        prov = prov_bonus.get(pid_, 0)
        all_players.append({
            "id": pid_,
            "name": p.get("web_name") or p.get("second_name") or str(pid_),
            "club": teams.get(p.get("team"), ""),
            "team_id": p.get("team"),
            "pos": POS.get(p.get("element_type"), "?"),
            "owner_entry_id": owner_by_element.get(pid_),
            "total_points": (p.get("total_points", 0) or 0) + prov,
            "avg_points": points_per_game(p),
            "draft_pick": draft_pick_by_element.get(pid_),
            "ever_owned": pid_ in ever_owned,
            # Season totals (FPL's own, live round included) for the
            # Fixtures tab's club squad view.
            **{k: p.get(k, 0) or 0 for k in SEASON_STAT_KEYS},
            # Season bonus includes this round's provisional bonus (marked
            # separately so the page can label it as not yet confirmed).
            "bonus_provisional": prov,
            "form": _num(p.get("form")),
            "status": p.get("status") or "a",
            "news": p.get("news") or "",
            "chance": p.get("chance_of_playing_next_round"),
            "back": return_date(p.get("news"), p.get("news_added")),
            "waivers": pid_ in on_waivers,
        })
    all_players.sort(key=lambda r: r["name"])

    # ---- live/current round breakdown (for the Live round tab) ----------
    # Per-player points and a handful of extra stats for the latest
    # gameweek the draft API has started (live if in progress, otherwise
    # the last one played), plus each manager's lineup for it. Unlike
    # "rounds"/records, this isn't finished-only -- the whole point of this
    # tab is the round as it stands right now.
    DETAIL_STAT_KEYS = ("goals_conceded", "saves", "yellow_cards", "red_cards", "own_goals", "penalties_saved",
                        "penalties_missed", "expected_goals", "expected_assists", "expected_goals_conceded",
                        "clearances_blocks_interceptions", "tackles", "recoveries", "influence", "creativity", "threat")
    ROUND_STAT_KEYS = ("minutes", "starts", "goals_scored", "assists", "clean_sheets", "defensive_contribution", "bonus", "bps")
    live_cur_full = (_load(raw / "live" / f"gw{cur}.json", {}) or {}) if cur else {}
    live_cur = live_cur_full.get("elements", {}) or {}

    def round_stats(el):
        s = (live_cur.get(str(el), {}) or {}).get("stats", {}) or {}
        row = {k: s.get(k, 0) or 0 for k in ROUND_STAT_KEYS}
        prov = prov_bonus.get(el, 0)
        row["bonus"] += prov
        row["bonus_provisional"] = prov
        row["breakdown"] = points_breakdown(el, prov)
        # Fuller live stats for the player pop-up's second page; only for
        # players who have played this round, to keep the data small.
        if row["minutes"] > 0:
            row["detail"] = {k: s.get(k, 0) or 0 for k in DETAIL_STAT_KEYS}
        return row

    def points_breakdown(el, prov):
        """Where a player's round points come from, as FPL itself explains
        them: one line per scoring item with its value and points (summed
        over a double gameweek's matches), zero-point items left out. A
        provisional bonus from live BPS is added as its own line, marked
        provisional, so the lines always add up to the shown total."""
        by_stat = {}
        for entries, _fid in (live_cur.get(str(el), {}) or {}).get("explain") or []:
            for e in entries:
                st = e.get("stat")
                row = by_stat.setdefault(st, {"stat": st, "value": 0, "points": 0})
                row["value"] += e.get("value", 0) or 0
                row["points"] += e.get("points", 0) or 0
        lines = [r for r in by_stat.values() if r["points"]]
        if prov:
            lines.append({"stat": "bonus", "value": prov, "points": prov, "provisional": True})
        return lines

    def match_state(el):
        """Where the player's own match stands this gameweek: "over" (all
        of their team's matches finished, or none at all -- a blank),
        "live" (one has kicked off) or "upcoming". Lets the pitch tell a
        player who didn't play (0 minutes, match over) from one who may
        still come on."""
        if match_over(cur, el):
            return "over"
        fx = (team_fx.get(cur) or {}).get(elem_team.get(el), [])
        return "live" if any(f.get("started") for f in fx) else "upcoming"

    def round_player(el):
        return {**pinfo(el), "points": pp.get(cur, {}).get(el, 0),
                "owner_entry_id": owner_by_element.get(el), **round_stats(el),
                "match": match_state(el)}

    current_round = None
    if cur:
        team_lineups = []
        for eid in eids:
            data = _load(raw / "entries" / str(eid) / f"gw{cur}.json")
            picks = sorted((data or {}).get("picks") or [], key=lambda p: p.get("position", 99))
            xi = [p["element"] for p in picks if p.get("position", 99) <= 11]
            bn = [p["element"] for p in picks if p.get("position", 99) > 11]
            subs_raw = (data or {}).get("subs") or []
            if subs_raw:
                for s in subs_raw:
                    out_, in_ = s.get("element_out"), s.get("element_in")
                    if out_ in xi and in_ in bn:
                        xi[xi.index(out_)] = in_
                        bn[bn.index(in_)] = out_
            else:
                xi, bn = provisional_subs(xi, bn, cur)
            # A bench outfielder whose match is over with 0 minutes can no
            # longer come on, so they drop behind everyone who still can.
            # The keeper keeps the first bench slot (they only cover a keeper).
            done_blank = lambda e: not mins.get(cur, {}).get(e, 0) and match_over(cur, e)
            bn_gk = [e for e in bn if players.get(e, {}).get("pos") == "GKP"]
            bn_out = [e for e in bn if e not in bn_gk]
            bn = bn_gk + [e for e in bn_out if not done_blank(e)] + [e for e in bn_out if done_blank(e)]
            flags = {p["element"]: p for p in picks}

            def squad_row(el, flags=flags):
                f = flags.get(el, {})
                return {**round_player(el), "is_captain": bool(f.get("is_captain")),
                        "is_vice_captain": bool(f.get("is_vice_captain"))}

            team_lineups.append({
                "entry_id": eid, "score": scores[cur].get(eid),
                "xi": [squad_row(e) for e in xi], "bench": [squad_row(e) for e in bn],
            })
        current_round = {
            "gw": cur, "finished": cur_done,
            "teams": team_lineups,
            "all_players": sorted((round_player(p["id"]) for p in boot.get("elements", [])),
                                   key=lambda r: (-r["points"], r["name"])),
            "matches": _round_matches(live_cur_full, boot, players, owner_by_element,
                                      _load(raw / "classic_fixtures_current.json", []) or [], classic_teams,
                                      provisional=prov_fx),
        }

    # ---- next 5 fixtures per Premier League team (for the Fixtures tab) --
    # Real-world PL fixtures/team strength, unrelated to this draft league.
    # "Favourite" compares both sides' overall strength for that specific
    # fixture (home team's home-strength vs away team's away-strength, or
    # vice versa) -- not just this team's own 1-5 difficulty rating, which
    # only reflects the opponent's strength from this team's perspective.
    teams_by_id = {t["id"]: t for t in classic_teams if t.get("id") is not None}

    def team_strength(team_id, home):
        t = teams_by_id.get(team_id, {})
        return t.get("strength_overall_home" if home else "strength_overall_away")

    fixtures_by_team = []
    for tid, t in sorted(teams_by_id.items(), key=lambda kv: kv[1].get("name", "")):
        own = [f for f in fixtures_raw if f.get("team_h") == tid or f.get("team_a") == tid]
        own.sort(key=lambda f: (f.get("event") if f.get("event") is not None else 9999, f.get("kickoff_time") or ""))
        rows = []
        for f in own[:5]:
            home = f.get("team_h") == tid
            opp_id = f.get("team_a") if home else f.get("team_h")
            opp = teams_by_id.get(opp_id, {})
            own_str = team_strength(tid, home)
            opp_str = team_strength(opp_id, not home)
            favourite = (None if own_str is None or opp_str is None or own_str == opp_str
                         else own_str > opp_str)
            rows.append({
                "gw": f.get("event"),
                "opponent": opp.get("short_name", "?"),
                "home": home,
                "difficulty": f.get("team_h_difficulty") if home else f.get("team_a_difficulty"),
                "favourite": favourite,
                "kickoff": f.get("kickoff_time"),
            })
        fixtures_by_team.append({
            "id": tid, "name": t.get("name", ""), "short_name": t.get("short_name", ""),
            "fixtures": rows,
        })

    transfer_suggestions = _transfer_suggestions(
        boot, teams, status_list, owner_by_element, eids, classic_teams, fixtures_raw,
        next_gw=cur + 1, points_per_game=points_per_game,
        transaction_mode=(details.get("league") or {}).get("transaction_mode"))

    cum, rank_by_gw = {e: [] for e in eids}, {e: [] for e in eids}
    running = {e: 0 for e in eids}
    for gw in complete:
        for e in eids:
            running[e] += scores[gw][e]
            cum[e].append(running[e])
        for e, r in _rank_desc(running).items():
            rank_by_gw[e].append(r)

    # The gameweek in progress has a live, not-yet-final score per manager
    # (same figure shown on the Rounds tab's "live" heatmap row). It counts
    # towards the running total and standings order below, so the board
    # updates as the round plays out -- but NOT towards "rounds won" or any
    # other record, which stay finished-gameweeks-only (see module docstring).
    live_scores = {e: scores[cur].get(e) for e in eids} if (cur and not cur_done) else {}

    # Provisional bonus inside each manager's live starting XI, so the page
    # can say how much of a live score isn't confirmed yet, and the data
    # checks can compare with a site total that hasn't added it.
    prov_xi = {}
    if live_gw:
        for e in eids:
            xi_now = [el for el, by_gw in contrib[e].items() if live_gw in by_gw]
            prov_xi[e] = sum(prov_bonus.get(el, 0) for el in xi_now)

    per_manager = {}
    for e in eids:
        gs = [(gw, scores[gw][e]) for gw in complete]
        pts = [p for _, p in gs]
        wins = sum(1 for r in rounds if e in r["winners"])
        lows = sum(1 for r in rounds if e in r["lowest"])
        best = max(gs, key=lambda x: (x[1], -x[0])) if gs else None
        worst = min(gs, key=lambda x: (x[1], x[0])) if gs else None
        mine = [t for t in tx_list if t["entry_id"] == e]
        acc = [t for t in mine if t["result"] == "a"]
        live_pts = live_scores.get(e)
        per_manager[str(e)] = {
            "rounds_played": len(pts),
            "live_bonus": prov_xi.get(e, 0) if live_pts is not None else 0,
            "total": sum(pts) + (live_pts or 0),
            "live_points": live_pts,
            "average": round(sum(pts) / len(pts), 1) if pts else None,
            "stdev": round(statistics.pstdev(pts), 1) if len(pts) > 1 else None,
            "wins": wins,
            "lows": lows,
            "best": {"gw": best[0], "points": best[1]} if best else None,
            "worst": {"gw": worst[0], "points": worst[1]} if worst else None,
            "tx_accepted": len(acc),
            "tx_free_agent": sum(1 for t in acc if t["kind"] == "f"),
            "tx_waiver": sum(1 for t in acc if t["kind"] == "w"),
            "tx_denied": sum(1 for t in mine if t["result"] != "a"),
            "bench_points": sum(v for g, v in bench_pts[e].items() if g in with_live),
            "rank": None,
        }
    for e, r in _rank_desc({e: per_manager[str(e)]["total"] for e in eids}).items():
        per_manager[str(e)]["rank"] = r

    # ---- records --------------------------------------------------------
    all_rounds = [(scores[gw][e], gw, e) for gw in complete for e in eids]
    records = {}
    if all_rounds:
        hi = max(all_rounds, key=lambda x: (x[0], -x[1]))
        lo = min(all_rounds, key=lambda x: (x[0], x[1]))
        records["highest_round"] = {"points": hi[0], "gw": hi[1], "entry_id": hi[2]}
        records["lowest_round"] = {"points": lo[0], "gw": lo[1], "entry_id": lo[2]}
        margins = [(r["margin"], r["gw"], r["winners"]) for r in rounds if r["margin"] is not None]
        if margins:
            big = max(margins, key=lambda x: (x[0], -x[1]))
            small = min(margins, key=lambda x: (x[0], x[1]))
            records["biggest_win"] = {"margin": big[0], "gw": big[1], "entry_ids": big[2]}
            records["closest_round"] = {"margin": small[0], "gw": small[1], "entry_ids": small[2]}
        best_streak = {"length": 0, "entry_id": None, "from": None, "to": None}
        for e in eids:
            run, start = 0, None
            for r in rounds:
                if r["gw"] in complete and e in r["winners"]:
                    run = run + 1 if run else 1
                    start = start if run > 1 else r["gw"]
                    if run > best_streak["length"]:
                        best_streak = {"length": run, "entry_id": e, "from": start, "to": r["gw"]}
                else:
                    run, start = 0, None
        records["longest_win_streak"] = best_streak
        records["ties_for_win"] = sum(1 for r in rounds if len(r["winners"]) > 1)

    # ---- transactions ---------------------------------------------------
    tx_matrix = {str(e): {str(gw): 0 for gw in all_gws} for e in eids}
    for t in accepted:
        g = str(t["gw"])
        if str(t["entry_id"]) in tx_matrix and g in tx_matrix[str(t["entry_id"])]:
            tx_matrix[str(t["entry_id"])][g] += 1

    def since(element, from_gw):
        return sum(pp[g].get(element, 0) for g in fin_gws if g >= (from_gw or 0))

    moves = []
    for t in sorted(tx_list, key=lambda x: x.get("added") or "", reverse=True):
        row = {**t,
               "in": pinfo(t["element_in"]) if t["element_in"] is not None else None,
               "out": pinfo(t["element_out"]) if t["element_out"] is not None else None}
        if t["result"] == "a" and t["element_in"] is not None:
            row["in_points"] = since(t["element_in"], t["gw"])
            row["out_points"] = since(t["element_out"], t["gw"]) if t["element_out"] is not None else 0
            row["delta"] = row["in_points"] - row["out_points"]
            row["in_started_points"] = sum(
                v for g, v in contrib.get(t["entry_id"], {}).get(t["element_in"], {}).items()
                if g >= (t["gw"] or 0) and g in complete)
        moves.append(row)

    # ---- player insights ------------------------------------------------
    # Every player who scored a positive total while in a manager's starting
    # XI, one list per manager. The same real player can appear under more
    # than one manager if they were traded mid-season.
    # Starts/points fold in the live round's score (like the Standings
    # total), so they update as the round plays out. best_rounds also
    # includes the live round's performances (frontend labels that entry
    # "live"), same treatment as the Rounds tab's points-per-round chart --
    # it just isn't eligible to be *the* season-high until the round ends.
    scorers_by_manager, best_rounds = {}, []
    for e in eids:
        rows = []
        for el, by_gw in contrib[e].items():
            fin = {g: v for g, v in by_gw.items() if g in complete}
            live_pts = by_gw.get(cur) if (cur and not cur_done and cur in by_gw) else None
            if not fin and live_pts is None:
                continue
            for g, v in fin.items():
                best_rounds.append({**pinfo(el), "points": v, "gw": g, "entry_id": e})
            if live_pts is not None:
                best_rounds.append({**pinfo(el), "points": live_pts, "gw": cur, "entry_id": e})
            pts = sum(fin.values()) + (live_pts or 0)
            if pts > 0:
                rows.append({**pinfo(el), "points": pts, "starts": len(fin) + (1 if live_pts is not None else 0),
                             "live_points": live_pts, "on_squad": owner_by_element.get(el) == e})
        scorers_by_manager[str(e)] = sorted(rows, key=lambda r: (-r["points"], r["name"]))
    best_rounds.sort(key=lambda r: (-r["points"], r["gw"]))

    bench = {}
    for e in eids:
        per_gw = {g: v for g, v in bench_pts[e].items() if g in with_live}
        worst = max(per_gw.items(), key=lambda kv: (kv[1], -kv[0])) if per_gw else None
        bench[str(e)] = {"total": sum(per_gw.values()),
                         "live_points": per_gw.get(live_gw) if live_gw else None,
                         "worst_gw": {"gw": worst[0], "points": worst[1]} if worst else None,
                         "by_gw": {str(g): v for g, v in per_gw.items()}}

    # ---- provisional round ---------------------------------------------
    live_round = None
    if cur and not cur_done:
        live_round = {"gw": cur, "scores": {str(e): scores[cur].get(e) for e in eids}}

    # ---- checks ---------------------------------------------------------
    standings = {s.get("league_entry"): s for s in details.get("standings", [])}
    standing_checks = []
    for m in managers:
        s = standings.get(m["league_entry_id"])
        if not s:
            continue
        through_cur = sum(scores[g].get(m["entry_id"]) or 0 for g in all_gws)
        through_fin = sum(scores[g].get(m["entry_id"]) or 0 for g in fin_gws)
        ev_total = s.get("event_total")
        # While a round is live, our own total already applies a provisional
        # substitution the site hasn't computed yet (see collect/build notes
        # on automatic subs), so it can legitimately differ from the site's
        # own live total. That's not a real mismatch: it still agrees once
        # you swap in the site's own (unsubbed) live figure for that round.
        live_unsubbed_total = through_fin + (ev_total or 0) if (cur and not cur_done) else None
        prov_m = prov_xi.get(m["entry_id"], 0)
        matches = ("through_current" if through_cur == s.get("total")
                   else "through_current_before_provisional_bonus"
                   if prov_m and through_cur - prov_m == s.get("total")
                   else "through_finished" if through_fin == s.get("total")
                   else "through_finished_plus_live_unsubbed"
                   if live_unsubbed_total is not None and live_unsubbed_total == s.get("total")
                   else "through_finished_plus_live_unsubbed"
                   if live_unsubbed_total is not None and prov_m and live_unsubbed_total + prov_m == s.get("total")
                   else None)
        standing_checks.append({
            "entry_id": m["entry_id"], "site_total": s.get("total"),
            "computed_through_current": through_cur,
            "computed_through_finished": through_fin,
            "matches": matches,
            "site_event_total": ev_total,
            "computed_current_gw": scores[cur].get(m["entry_id"]) if cur else None,
            "provisional_bonus": prov_m,
        })
    checks = {
        "lineup_vs_official_mismatches": mismatches,
        "missing_lineups": missing,
        "standings": standing_checks,
        "all_ok": (not mismatches and not missing
                   and all(c["matches"] for c in standing_checks)),
    }

    league = details.get("league", {})
    return {
        "meta": {
            "league_id": league.get("id"),
            "league_name": league.get("name", "FPL Draft league"),
            "current_gw": cur,
            "current_gw_finished": cur_done,
            "last_finished_gw": last_final if last_final > 0 else 0,
            "generated_at": (now or datetime.now(timezone.utc)).isoformat(timespec="seconds"),
            "demo": False,
        },
        "managers": managers,
        "rounds": rounds,
        "live_round": live_round,
        "per_manager": per_manager,
        "trends": {"gws": complete,
                   "cumulative": {str(e): cum[e] for e in eids},
                   "rank": {str(e): rank_by_gw[e] for e in eids}},
        "records": records,
        "transactions": {"matrix": tx_matrix, "moves": moves},
        "players": {"scorers_by_manager": scorers_by_manager,
                    "best_rounds": best_rounds[:10],
                    "bench": bench, "missed": missed[:10]},
        "all_players": all_players,
        "player_history": _player_history(raw, started_gws, teams, prov_fx if (cur and not cur_done) else {}, cur),
        "current_round": current_round,
        "fixtures_by_team": fixtures_by_team,
        "transfer_suggestions": transfer_suggestions,
        "checks": checks,
    }


# One row per player per match played (minutes > 0), for the All players
# tab's season history pop-up: [fixture id, minutes, goals, assists,
# clean sheets, defensive contributions, bonus, BPS, points, provisional
# bonus, saves]. Kept as compact lists -- ~300 players play each gameweek.
HISTORY_FIELDS = ("fixture", "minutes", "goals_scored", "assists", "clean_sheets",
                  "defensive_contribution", "bonus", "bps", "points", "bonus_provisional", "saves")


def _player_history(raw, gws, team_short, provisional, cur):
    """Every started match of the season (score, teams, status) and each
    player's line for every match they played in. A single-match gameweek
    uses the player's own gameweek stats; in a double gameweek the stats
    are split per match from each fixture's stat lists and "explain"
    (minutes, clean sheet, points). The live gameweek's provisional bonus
    (see _provisional_bonus) is added to that match's bonus and points."""
    fixtures, rows = {}, {}
    per_fx_keys = ("goals_scored", "assists", "defensive_contribution", "bonus", "bps", "saves")
    for gw in gws:
        live = _load(Path(raw) / "live" / f"gw{gw}.json", {}) or {}
        fx_stats = {}
        for f in live.get("fixtures") or []:
            if not f.get("started"):
                continue
            fid = f.get("id")
            fixtures[str(fid)] = {
                "gw": gw, "kickoff": f.get("kickoff_time"),
                "h": f.get("team_h"), "a": f.get("team_a"),
                "hs": f.get("team_h_score"), "as": f.get("team_a_score"),
                "status": "ft" if (f.get("finished") or f.get("finished_provisional")) else "live",
            }
            for st in f.get("stats") or []:
                if st.get("s") in per_fx_keys:
                    for side in ("h", "a"):
                        for it in st.get(side) or []:
                            fx_stats.setdefault(fid, {}).setdefault(it.get("element"), {})[st["s"]] = it.get("value", 0) or 0
        for el, v in (live.get("elements") or {}).items():
            el = int(el)
            explain = [(entries, fid) for entries, fid in (v or {}).get("explain") or [] if str(fid) in fixtures]
            stats = (v or {}).get("stats") or {}
            for entries, fid in explain:
                ex = {e.get("stat"): e for e in entries}
                minutes = (ex.get("minutes") or {}).get("value", 0) or 0
                if minutes <= 0:
                    continue
                if len(explain) == 1:
                    vals = {k: stats.get(k, 0) or 0 for k in per_fx_keys}
                    vals["clean_sheets"] = stats.get("clean_sheets", 0) or 0
                    pts = stats.get("total_points", 0) or 0
                else:
                    vals = {k: fx_stats.get(fid, {}).get(el, {}).get(k, 0) for k in per_fx_keys}
                    vals["clean_sheets"] = (ex.get("clean_sheets") or {}).get("value", 0) or 0
                    pts = sum(e.get("points", 0) or 0 for e in entries)
                prov = (provisional.get(fid) or {}).get(el, 0) if gw == cur else 0
                rows.setdefault(str(el), []).append([
                    fid, minutes, vals["goals_scored"], vals["assists"], vals["clean_sheets"],
                    vals["defensive_contribution"], vals["bonus"] + prov, vals["bps"], pts + prov, prov, vals["saves"]])
    return {"fields": list(HISTORY_FIELDS), "teams": {str(k): v for k, v in team_short.items()},
            "fixtures": fixtures, "rows": rows}


MATCH_STATS = ("goals_scored", "assists", "own_goals", "yellow_cards", "red_cards",
               "saves", "bonus", "bps", "defensive_contribution")


def _round_matches(live, boot, players, owner_by_element, clock_fixtures=(), classic_teams=(), provisional=None):
    """Every Premier League match in the live gameweek, livescore-style,
    with each side's players who got minutes in *that* match. Per-match
    stats come from the fixture's own stat lists (goals, cards, bonus,
    DEFCON...) and each player's per-fixture "explain" entry (minutes,
    clean sheet, points), so a double gameweek splits correctly.

    The draft feed's match clock is always 0, so "minutes" comes from the
    classic feed's copy of the same match (paired by match code, or by
    kick-off time and team names); None when that feed has no clock.

    provisional: {fixture id: {element: bonus}} from _provisional_bonus --
    added to that match's bonus and points, flagged per player as
    "bonus_provisional", until FPL confirms the real bonus.
    """
    provisional = provisional or {}
    teams = {t["id"]: t for t in boot.get("teams", [])}
    classic_short = {t.get("id"): t.get("short_name") for t in classic_teams}
    clock_by_code = {c.get("code"): c.get("minutes") for c in clock_fixtures if c.get("code") is not None}
    clock_by_kickoff = {(c.get("kickoff_time"), classic_short.get(c.get("team_h")), classic_short.get(c.get("team_a"))):
                        c.get("minutes") for c in clock_fixtures}
    elem_team = {p["id"]: p.get("team") for p in boot.get("elements", [])}
    per_fixture = {}  # fixture id -> {element: {"minutes", "clean_sheets", "points"}}
    for el, v in (live.get("elements") or {}).items():
        for entries, fid in (v or {}).get("explain") or []:
            row = per_fixture.setdefault(fid, {}).setdefault(int(el), {"minutes": 0, "clean_sheets": 0, "points": 0})
            for e in entries:
                row["points"] += e.get("points", 0) or 0
                if e.get("stat") in ("minutes", "clean_sheets"):
                    row[e["stat"]] += e.get("value", 0) or 0

    matches = []
    for f in sorted(live.get("fixtures") or [], key=lambda f: (f.get("kickoff_time") or "", f.get("id") or 0)):
        fid = f.get("id")
        stat_by_el = {}
        for s in f.get("stats") or []:
            if s.get("s") in MATCH_STATS:
                for side in ("h", "a"):
                    for item in s.get(side) or []:
                        stat_by_el.setdefault(item["element"], {})[s["s"]] = item.get("value", 0) or 0
        if f.get("finished") or f.get("finished_provisional"):
            status = "ft"
        elif f.get("started"):
            status = "live"
        else:
            status = "upcoming"

        prov = provisional.get(fid) or {}

        def side(team_id, score):
            rows = []
            for el, base in (per_fixture.get(fid) or {}).items():
                if base["minutes"] <= 0 or elem_team.get(el) != team_id:
                    continue
                info = players.get(el, {})
                row = {"id": el, "name": info.get("name", f"Player {el}"), "pos": info.get("pos", "?"),
                       "owner_entry_id": owner_by_element.get(el), **base,
                       **{k: stat_by_el.get(el, {}).get(k, 0) for k in MATCH_STATS}}
                b = prov.get(el, 0)
                row["bonus"] += b
                row["points"] += b
                row["bonus_provisional"] = b
                rows.append(row)
            rows.sort(key=lambda r: (-r["points"], -r["minutes"], r["name"]))
            t = teams.get(team_id, {})
            return {"short": t.get("short_name", "?"), "name": t.get("name", "?"),
                    "score": score if status != "upcoming" else None, "players": rows}

        home_short = teams.get(f.get("team_h"), {}).get("short_name")
        away_short = teams.get(f.get("team_a"), {}).get("short_name")
        clock = clock_by_code.get(f.get("code"))
        if clock is None:
            clock = clock_by_kickoff.get((f.get("kickoff_time"), home_short, away_short))
        matches.append({"id": fid, "kickoff": f.get("kickoff_time"), "status": status,
                        "minutes": clock if status == "live" and clock else None,
                        "bonus_provisional": bool(prov),
                        "home": side(f.get("team_h"), f.get("team_h_score")),
                        "away": side(f.get("team_a"), f.get("team_a_score"))})
    return matches


SUGGEST_UNAVAILABLE = {"i", "s", "u"}   # injured, suspended, unavailable (e.g. left the league)
SUGGEST_MIN_MINUTES = 180               # filters out one-off cameos with an inflated form
SUGGEST_MIN_GAIN = 1.0
SUGGEST_MAX_PER_ENTRY = 6


def _float(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def _transfer_suggestions(boot, teams, status_list, owner_by_element, eids, classic_teams,
                          fixtures_raw, next_gw, points_per_game, transaction_mode):
    """Like-for-like swaps (a draft squad keeps its 2/5/5/3 shape): each
    manager's weakest players against the best available free agents in the
    same position. "Outlook" is FPL form, plus one point per step the next
    five fixtures (from the next gameweek on, when a move takes effect) are
    easier than an average difficulty of 3, minus one per step harder. An
    unavailable player's outlook is 0, so they come up first as a drop.
    """
    classic_id_by_short = {t.get("short_name"): t["id"] for t in classic_teams if t.get("id") is not None}
    classic_short = {t["id"]: t.get("short_name", "?") for t in classic_teams if t.get("id") is not None}

    def next_fixtures(draft_team_id):
        cid = classic_id_by_short.get(teams.get(draft_team_id))
        if cid is None:
            return []
        own = sorted((f for f in fixtures_raw
                      if (f.get("event") or 0) >= next_gw and cid in (f.get("team_h"), f.get("team_a"))),
                     key=lambda f: (f.get("event"), f.get("kickoff_time") or ""))[:5]
        rows = []
        for f in own:
            home = f.get("team_h") == cid
            rows.append({"gw": f.get("event"), "home": home, "kickoff": f.get("kickoff_time"),
                         "opponent": classic_short.get(f.get("team_a") if home else f.get("team_h"), "?"),
                         "difficulty": f.get("team_h_difficulty") if home else f.get("team_a_difficulty")})
        return rows

    fx_cache = {}
    rows = {}
    for p in boot.get("elements", []):
        tid = p.get("team")
        if tid not in fx_cache:
            fx_cache[tid] = next_fixtures(tid)
        fx = fx_cache[tid]
        diffs = [r["difficulty"] for r in fx if isinstance(r["difficulty"], (int, float))]
        avg_fdr = round(sum(diffs) / len(diffs), 1) if diffs else None
        status = p.get("status") or "a"
        form = round(_float(p.get("form")), 1)
        outlook = 0.0 if status in SUGGEST_UNAVAILABLE else form + (3 - avg_fdr if avg_fdr is not None else 0)
        rows[p["id"]] = {
            "id": p["id"],
            "name": p.get("web_name") or p.get("second_name") or str(p["id"]),
            "club": teams.get(tid, ""),
            "pos": POS.get(p.get("element_type"), "?"),
            "form": form,
            "ppg": points_per_game(p),
            "minutes": p.get("minutes", 0) or 0,
            "status": status,
            "chance": p.get("chance_of_playing_next_round"),
            "news": p.get("news") or "",
            "back": return_date(p.get("news"), p.get("news_added")),
            "avg_fdr": avg_fdr,
            "fixtures": fx,
            "outlook": round(outlook, 1),
        }

    in_trade = {s["element"] for s in status_list if s.get("in_accepted_trade")}
    free_agents = [r for el, r in rows.items()
                   if el not in owner_by_element and el not in in_trade
                   and r["status"] not in SUGGEST_UNAVAILABLE and r["minutes"] >= SUGGEST_MIN_MINUTES]
    best_by_pos = {}
    for r in sorted(free_agents, key=lambda r: (-r["outlook"], -r["form"], r["name"])):
        best_by_pos.setdefault(r["pos"], []).append(r)

    by_entry = {}
    for eid in eids:
        squad = [rows[el] for el, owner in owner_by_element.items() if owner == eid and el in rows]
        found = []
        for pos in POS.values():
            weakest = sorted((r for r in squad if r["pos"] == pos), key=lambda r: (r["outlook"], r["form"], r["name"]))
            for drop, add in zip(weakest, best_by_pos.get(pos, [])):
                gain = round(add["outlook"] - drop["outlook"], 1)
                if gain < SUGGEST_MIN_GAIN:
                    break  # weakest go up and best go down, so no later pair can do better
                found.append({"pos": pos, "add": add, "drop": drop, "gain": gain})
        found.sort(key=lambda s: (-s["gain"], s["add"]["name"]))
        by_entry[str(eid)] = found[:SUGGEST_MAX_PER_ENTRY]

    return {"next_gw": next_gw, "transaction_mode": transaction_mode,
            "min_gain": SUGGEST_MIN_GAIN, "by_entry": by_entry}


def write(data, docs=DOCS):
    docs = Path(docs)
    docs.mkdir(parents=True, exist_ok=True)
    js = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    (docs / "data.js").write_text(f"window.FPL_DATA={js};\n", encoding="utf-8")
    (docs / "data.json").write_text(js, encoding="utf-8")
    # A tiny file the open page polls to notice new data without
    # downloading the whole data.js (see "keep the page fresh" in index.html).
    (docs / "version.json").write_text(json.dumps({"generated_at": data["meta"]["generated_at"]}), encoding="utf-8")


def summary(data, log=print):
    m = {x["entry_id"]: x for x in data["managers"]}
    pm = data["per_manager"]
    log(f"Built stats for {data['meta']['league_name']} - finished gameweeks: {data['trends']['gws']}")
    for e in sorted(m, key=lambda k: pm[str(k)]["rank"] or 99):
        s = pm[str(e)]
        log(f"  {s['rank']}. {m[e]['team']:<24} {s['total']:>4} pts  wins {s['wins']}  "
            f"moves {s['tx_accepted']}")
    c = data["checks"]
    if c["all_ok"]:
        log("Checks: OK (round scores agree with the site's standings)")
    else:
        log("Checks: PLEASE REVIEW")
        for x in c["standings"]:
            if not x["matches"]:
                log(f"  entry {x['entry_id']}: site total {x['site_total']} vs computed "
                    f"{x['computed_through_current']} (incl. current GW) / "
                    f"{x['computed_through_finished']} (finished GWs only)")
        for x in c["lineup_vs_official_mismatches"]:
            log(f"  GW{x['gw']} entry {x['entry_id']}: computed {x['computed']} vs official {x['official']}")
        for x in c["missing_lineups"]:
            log(f"  missing lineup GW{x['gw']} entry {x['entry_id']}")


if __name__ == "__main__":
    out = build()
    write(out)
    summary(out)
    sys.exit(0)
