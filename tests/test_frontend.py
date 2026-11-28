"""Lightweight checks on docs/index.html.

The dashboard is plain HTML/JS with no build step and no dependencies, so
there is no JS test runner in this project. These tests are string-level
smoke checks that guard the markup/script for the behaviour described in
README.md, not a substitute for opening the page in a browser.
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

HTML = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")


class FrontendMarkupTest(unittest.TestCase):
    def test_best_and_worst_moves_section_is_gone(self):
        self.assertNotIn("Best and worst moves", HTML)

    def test_net_column_is_removed_from_all_moves_table(self):
        self.assertIn('"All moves"', HTML)
        self.assertNotIn('"Net"', HTML)

    def test_all_moves_result_is_colour_coded(self):
        self.assertIn('h("span", { class: ok ? "up" : "down", title: ok ? "Accepted" : "Denied" }', HTML)

    def test_standings_total_includes_the_live_round(self):
        self.assertIn("p.live_points != null", HTML)
        self.assertIn("live)`", HTML)

    def test_standings_explains_the_live_score_when_a_round_is_in_progress(self):
        self.assertIn('h("span", { class: "st-live" }, h("i", { class: "live-dot" }), `GW${lr.gw} live`)', HTML)
        self.assertIn('"incl. provisional bonus"', HTML)
        # the round column shows live points (with provisional bonus) while live
        self.assertIn("const gwPts = m => lr ? (PM[m.entry_id].live_points ?? lr.scores[m.entry_id])", HTML)

    def test_bench_views_label_the_live_round(self):
        # Points left on the bench, Biggest bench misses and Biggest
        # single-player rounds all mark the gameweek in progress "live".
        self.assertIn("const liveGw = g => (D.live_round && g === D.live_round.gw ? `${g} live` : `${g}`);", HTML)
        self.assertIn('{ label: "GW", get: p => liveGw(p.gw) },', HTML)
        self.assertEqual(HTML.count("liveGw(p.gw)"), 2)
        self.assertIn("(GW${liveGw(b.worst_gw.gw)})", HTML)
        self.assertIn("`+${b.live_points} live`", HTML)

    def test_header_subtitle_reflects_live_not_excluded(self):
        self.assertIn("`GW${meta.current_gw} live`", HTML)
        self.assertNotIn("in progress (not counted)", HTML)

    def test_footer_rule_text_reflects_live_standings(self):
        self.assertIn("Standings and total points update live while a gameweek is in progress", HTML)
        self.assertNotIn("Only finished gameweeks count.", HTML)

    def test_scrollable_tables_show_an_edge_shadow(self):
        # Wide tables (heatmap, all moves, all players, ...) overflow on
        # narrow screens; a scroll-shadow hints there's more off-screen
        # without needing JS, matched to whatever background the table
        # wrapper sits on (the card surface).
        self.assertIn(".tbl-wrap {", HTML)
        self.assertIn("--tbl-bg: var(--surface);", HTML)
        self.assertIn("no-repeat local", HTML)
        self.assertIn("no-repeat scroll", HTML)


class HomeScreenInstallTest(unittest.TestCase):
    """"Add to Home Screen" support: a web app manifest, icons, and a
    minimal service worker so the dashboard installs like an app."""

    def test_manifest_and_icons_are_linked_in_the_head(self):
        self.assertIn('<link rel="manifest" href="manifest.json">', HTML)
        self.assertIn('<link rel="apple-touch-icon" href="icons/apple-touch-icon.png">', HTML)
        self.assertIn('<link rel="icon" href="icons/favicon.ico" sizes="any">', HTML)
        self.assertIn('<meta name="theme-color" content="#37003c">', HTML)
        self.assertIn('<meta name="apple-mobile-web-app-capable" content="yes">', HTML)

    def test_service_worker_is_registered(self):
        self.assertIn('navigator.serviceWorker.register("sw.js")', HTML)

    def test_manifest_json_is_valid_and_matches_the_linked_icons(self):
        import json
        manifest = json.loads((ROOT / "docs" / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["display"], "standalone")
        icon_srcs = {icon["src"] for icon in manifest["icons"]}
        self.assertEqual(icon_srcs, {
            "icons/icon-192.png", "icons/icon-512.png",
            "icons/icon-192-maskable.png", "icons/icon-512-maskable.png",
        })
        for src in icon_srcs:
            self.assertTrue((ROOT / "docs" / src).exists(), f"missing {src}")

    def test_favicon_and_apple_touch_icon_files_exist(self):
        self.assertTrue((ROOT / "docs" / "icons" / "favicon.ico").exists())
        self.assertTrue((ROOT / "docs" / "icons" / "apple-touch-icon.png").exists())

    def test_service_worker_file_exists_and_handles_fetch(self):
        sw = (ROOT / "docs" / "sw.js").read_text(encoding="utf-8")
        self.assertIn('addEventListener("fetch"', sw)

    def test_all_moves_has_filters_for_team_type_result_gw_and_name(self):
        self.assertIn('"Filter by team"', HTML)
        self.assertIn('"Filter by type"', HTML)
        self.assertIn('"Filter by result"', HTML)
        self.assertIn('"Filter by gameweek"', HTML)
        self.assertIn('"Filter by player name"', HTML)

    def test_all_moves_defaults_to_12_rows_with_show_all(self):
        self.assertIn("const LIM = 12;", HTML)
        self.assertIn("Show all", HTML)
        # A filter change must reset back to the 12-row view.
        self.assertIn("function applyFilters() { showAll = false; paint(); }", HTML)

    def test_heat_map_rows_are_sorted_by_standing_not_signup_order(self):
        self.assertIn("const heatRows = ranked.map(m =>", HTML)

    def test_scorers_merged_into_one_foldable_list_per_team(self):
        self.assertIn("scorers_by_manager", HTML)
        self.assertNotIn("low_by_manager", HTML)
        self.assertNotIn("low_scorers_min_starts", HTML)
        self.assertNotIn("top_by_manager", HTML)
        self.assertIn('h("details"', HTML)
        self.assertIn("more player", HTML)

    def test_team_info_tab_switches_between_teams_instead_of_a_grid_of_cards(self):
        self.assertNotIn("grid-2col", HTML)
        section = HTML[HTML.index('pg.append(section("Scorers by team"))'):HTML.index("const benchRows")]
        self.assertIn("const scPicker = managerPicker({ active: activeEntryId, swipe: teamHost, onPick: id => { activeEntryId = id; paintTeam(); } });", section)
        self.assertIn("pg.append(scPicker, teamHost);", section)

    def test_biggest_bench_misses_and_single_player_rounds_are_one_row_tables(self):
        # These used to be <ul class="plist"> lists that wrapped onto two
        # lines once a name was long enough -- now a table, which never
        # wraps a cell (it scrolls sideways on overflow instead).
        self.assertIn("function rankedList(rows, cols)", HTML)
        section = HTML[HTML.index("const benchRows ="):HTML.index('card("Biggest single-player rounds"') + 500]
        self.assertIn("rankedList(P.missed", section)
        self.assertIn("rankedList(P.best_rounds", section)
        self.assertNotIn('class: "plist"', section)

    def test_biggest_single_player_rounds_labels_the_live_round(self):
        self.assertIn("rankedList(P.best_rounds", HTML)
        self.assertIn("D.live_round && g === D.live_round.gw ? `${g} live`", HTML)

    def test_scorer_table_is_a_single_table_so_expanded_rows_stay_aligned(self):
        # Splitting the visible/expanded rows into two separate <table>
        # elements let each size its columns independently, so the "show
        # more" rows didn't line up with the header above. One table/tbody,
        # with extra rows just not rendered until "Show more" is clicked,
        # keeps every row's columns aligned with the shared header.
        section = HTML[HTML.index("function scorerTable("):HTML.index("pg.append(section(\"Scorers by team\"))")]
        self.assertNotIn("headBody", section)
        self.assertNotIn("restBody", section)
        self.assertIn("h(\"table\", {}, thead, body)", section)
        self.assertIn("showAll ? sorted : sorted.slice(0, 5)", section)

    def test_scorer_table_shows_live_points_and_still_on_squad(self):
        self.assertIn("p.live_points != null", HTML)
        self.assertIn('p.on_squad ? h("span", { class: "tag-squad"', HTML)
        # The name itself stays plain text; only the pill is coloured.
        self.assertNotIn('class: p.on_squad ? "up" : ""', HTML)

    def test_squad_pill_reuses_the_free_agent_pill_styling(self):
        self.assertIn(".tag-free, .tag-squad {", HTML)

    def test_rank_bracket_pivot_lives_on_all_players_above_the_main_table(self):
        # Brackets are by overall rank in the full player pool (1st-10th
        # highest scorer, 11th-20th, ...), not by points value -- a
        # "1-10" bucket is the 10 highest scorers across all players, so
        # ranking by points descending and slicing is the right approach,
        # not filtering by a total_points range.
        self.assertIn("Squad by overall rank bracket", HTML)
        self.assertIn('"1–10"', HTML)
        self.assertIn("byRank.slice(lo - 1, hi)", HTML)
        self.assertIn("[...AP].sort((a, b) => b.total_points - a.total_points)", HTML)
        section_order = HTML.index('pg = panels.allplayers;')
        pivot_idx = HTML.index("Squad by overall rank bracket")
        table_idx = HTML.index('pg.append(section("Every Premier League player")')
        self.assertTrue(section_order < pivot_idx < table_idx)
        self.assertIn("Each squad by season-points rank", HTML)
        players_section = HTML[HTML.index('pg = panels.players;'):HTML.index('/* all players */')]
        self.assertNotIn("Squad by overall rank bracket", players_section)

    def test_fixtures_tab_shows_next_five_with_fdr_colours_and_favourite_marker(self):
        self.assertIn('"fixtures", "Fixtures"', HTML)
        self.assertIn("D.fixtures_by_team", HTML)
        self.assertIn("--fdr-1", HTML)
        self.assertIn("--fdr-5", HTML)
        self.assertIn('f.favourite === true ? h("span", { class: "fav" }, "★") : null', HTML)
        self.assertIn('`Fixture ${i + 1}`', HTML)

    def test_fixtures_tab_has_an_fdr_legend(self):
        self.assertIn('h("ul", { class: "legend" }, [1, 2, 3, 4, 5].map(', HTML)
        self.assertIn('"Easy"', HTML)
        self.assertIn('"Hard"', HTML)

    def test_fixtures_tab_handles_no_fixture_data(self):
        self.assertIn("isn't available yet", HTML)

    def test_fixtures_tab_ranks_by_average_difficulty(self):
        self.assertIn('{ key: "avg", label: "Avg FDR"', HTML)
        self.assertIn('makeSortHeader(COLS, "avg", 1)', HTML)
        self.assertIn("function avgFdr(t)", HTML)

    def test_fixtures_tab_has_round_toggles_and_easiest_hardest_filter(self):
        self.assertIn('"5 easiest schedules"', HTML)
        self.assertIn('"5 hardest schedules"', HTML)
        self.assertIn("Rounds in the ranking", HTML)
        self.assertIn("included.filter(Boolean).length <= 1", HTML)

    def test_fixtures_team_opens_its_squad_sorted_by_points(self):
        panel = HTML[HTML.index("/* fixtures */"):HTML.index("/* about */")]
        self.assertIn('class: "club-btn", onclick: () => openClub(t)', panel)
        self.assertIn("p.club === t.short_name", panel)
        self.assertIn('let cols = SQUAD_COLS, sorter = makeSortHeader(cols, "pts", -1);', panel)
        for key in ("p.total_points", "p.minutes", "p.goals_scored", "p.assists", "p.clean_sheets",
                    "p.defensive_contribution", "p.bonus", "p.form"):
            self.assertIn(key, panel)
        self.assertIn('["", "GKP", "DEF", "MID", "FWD"]', panel)   # position filter
        self.assertIn('"FA"', panel)                                # free agents marked
        self.assertIn("sg-flag", panel)                             # injury/doubt pill

    def test_club_squad_has_keeper_saves_and_hides_zero_minute_players(self):
        panel = HTML[HTML.index("/* fixtures */"):HTML.index("/* about */")]
        self.assertIn('const SAVES_COL = { key: "sv", label: "Saves"', panel)
        self.assertIn('pos === "GKP" ? [...SQUAD_COLS, SAVES_COL] : SQUAD_COLS', panel)
        # Changing the column set keeps the current sort unless its column is gone.
        self.assertIn("next.some(c => c.key === sorter.key)", panel)
        self.assertIn("get key() { return sortKey; }", HTML)
        # 0-minute players are hidden behind a toggle.
        self.assertIn("let pos = \"\", showZero = false;", panel)
        self.assertIn("showZero ? inPos : inPos.filter(p => p.minutes)", panel)
        self.assertIn("with 0 minutes`", panel)

    def test_all_players_name_opens_the_season_match_by_match(self):
        panel = HTML[HTML.index("pg = panels.allplayers;"):HTML.index("/* fixtures */")]
        self.assertIn("onclick: () => openPlayerHistory(p)", panel)
        fn = HTML[HTML.index("function openPlayerHistory(pOrId)"):HTML.index("/* sections:")]
        for col in ('"Match"', '"Result"', '"Min"', '"G"', '"A"', '"CS"', '"DC"', '"B"', '"Pts"'):
            self.assertIn(col, fn)
        self.assertIn("Didn't play", fn)
        self.assertIn('gf > ga ? "W" : gf < ga ? "L" : "D"', HTML)
        self.assertIn("ph-res", fn)
        # Newest gameweek first.
        self.assertIn("sort((a, b) => b.f.gw - a.f.gw", HTML)
        # Native append would print "null" for a missing news line.
        self.assertNotIn('p.news) : null', fn)

    def test_keepers_get_saves_instead_of_defcon(self):
        fn = HTML[HTML.index("function openPlayerHistory(pOrId)"):HTML.index("/* sections:")]
        self.assertIn('const gk = p.pos === "GKP";', fn)
        self.assertIn('gk ? "Sv" : "DC"', fn)
        self.assertIn("blank(gk ? s.saves : s.defensive_contribution)", fn)
        self.assertIn('gk ? tile("Saves", fmt(p.saves))', fn)

    def test_player_names_everywhere_open_the_season_history(self):
        self.assertIn("function playerLink(p, label = p.name)", HTML)
        # moves in/out, scorers, bench misses, best rounds, match pop-up,
        # live round table, club squad
        self.assertGreaterEqual(HTML.count("playerLink("), 9)
        for snippet in ("playerLink(x.in)", "playerLink(x.out)",
                        'h("span", { class: "mx-nm" }, playerLink(p))', 'h("span", { class: "sq-nm" }, playerLink(p))'):
            self.assertIn(snippet, HTML)
        # A lineup chip's round pop-up links on to the season.
        self.assertIn('"Season match by match ›"', HTML)

    def test_history_opened_from_another_popup_can_go_back(self):
        fn = HTML[HTML.index("function openPlayerHistory(pOrId)"):HTML.index("/* sections:")]
        self.assertIn("const prev = modalBackdrop.hidden ? null : { nodes: [...modalCard.childNodes], cls: modalCard.className };", fn)
        self.assertIn('"‹ Back"', fn)
        self.assertIn("modalCard.replaceChildren(...prev.nodes)", fn)

    def test_bonus_box_is_shared_by_every_tab(self):
        self.assertEqual(HTML.count("const bonusBox = (n, extra"), 1)
        self.assertLess(HTML.index("const bonusBox = (n, extra"), HTML.index("/* sections:"))

    def test_modal_is_shared_and_lives_outside_the_tab_panels(self):
        # A modal inside a hidden panel can't show, so it's appended to the
        # page itself and reused by the Live round and Fixtures tabs.
        self.assertIn("document.body.append(modalBackdrop);", HTML)
        self.assertEqual(HTML.count('const modalBackdrop = h("div"'), 1)
        self.assertLess(HTML.index('const modalBackdrop = h("div"'), HTML.index("const GROUPS ="))

    def test_live_round_tab_shows_a_pitch_with_captain_and_vice_captain_badges(self):
        self.assertIn('["liveround", "Live round"]', HTML)
        self.assertIn("D.current_round", HTML)
        self.assertIn('class: "badge c", title: "Captain"', HTML)
        self.assertIn('class: "badge vc", title: "Vice-captain"', HTML)
        self.assertIn('class: "pitch"', HTML)

    def test_live_round_pitch_is_ordered_keeper_first_and_rows_never_wrap(self):
        self.assertIn('const POS_ORDER = ["GKP", "DEF", "MID", "FWD"];', HTML)
        self.assertIn(".pitch-row { display: flex; justify-content: center; align-items: flex-start; gap: 4px; flex-wrap: nowrap; }", HTML)
        self.assertIn("flex: 0 1 19%", HTML)

    def test_live_round_player_chip_opens_a_modal_with_full_stats(self):
        self.assertIn('onclick: () => openPlayerModal(p)', HTML)
        self.assertIn("function openPlayerModal(p)", HTML)
        self.assertIn('class: "modal-backdrop"', HTML)
        # The pop-up explains the points: FPL's breakdown as a receipt.
        self.assertIn("pointsReceipt(p)", HTML)
        self.assertIn('p.points ? "Breakdown not available yet." : "No points yet this round."', HTML)
        self.assertIn('ev.key === "Escape"', HTML)

    def test_player_popup_shows_where_the_points_come_from(self):
        fn = HTML[HTML.index("function pointsReceipt(p)"):HTML.index("function openPlayerModal(p)")]
        # One line per scoring item (label, detail, signed points), then a total.
        self.assertIn('h("span", { class: "bd-pts" }, signed(r.points))', fn)
        self.assertIn('r.points < 0 ? " neg" : ""', fn)
        self.assertIn('"Total"), h("span", { class: "bd-pts" }, `${fmt(p.points)} pts`)', fn)
        self.assertIn('const signed = n => (n > 0 ? `+${n}` : `−${Math.abs(n)}`);', HTML)
        self.assertIn('minutes: "Minutes played"', HTML)
        self.assertIn('defensive_contribution: "Defensive contribution"', HTML)
        # Only the chosen layout ships.
        for gone in ("PTS_STYLE", "pointsBar", "statsWithPoints", "bdbar", "bd-pill"):
            self.assertNotIn(gone, HTML)

    def test_player_popup_swipes_to_a_live_stats_page(self):
        fn = HTML[HTML.index("function liveStatsPage(p)"):HTML.index("// A chip's state from the player's real match")]
        # Two pages in a horizontal scroll-snap strip, with a switch that follows the swipe.
        self.assertIn('["Points", "Live stats"]', fn)
        self.assertIn("pages.scrollTo({ left: i * pages.clientWidth", fn)
        self.assertIn(".pp-pages { display: flex;", HTML)
        self.assertIn("scroll-snap-type: x mandatory", HTML)
        # Live stats: match line, BPS rank in the match, DEFCON progress, stat grid.
        self.assertIn('rank <= 3 ? `${rank}${["st", "nd", "rd"][rank - 1]} in the match: in the bonus`', fn)
        self.assertIn('const need = p.pos === "DEF" ? 10 : 12', fn)
        self.assertIn('cell("xG", x2(d.expected_goals)', fn)
        self.assertIn('He hasn\'t played this round.', fn)

    def test_page_keeps_itself_fresh(self):
        fn = HTML[HTML.index("(function keepFresh() {"):HTML.index("})();", HTML.index("(function keepFresh() {"))]
        self.assertIn('fetch("version.json", { cache: "no-cache" })', fn)
        self.assertIn('fetch("data.js", { cache: "reload" })', fn)
        # Reload on open/resume, once per version (no loop); a button while open.
        self.assertIn("if (resumed && triedFor() !== v) return reloadFor(v);", fn)
        self.assertIn('"New data · Tap to refresh"', fn)
        self.assertIn('document.addEventListener("visibilitychange"', fn)
        self.assertIn("setInterval(() => check(false), 60000);", fn)

    def test_fixture_columns_are_gameweeks_and_cards_show_date_and_time(self):
        self.assertIn('return gws.length === 1 && gws[0] != null ? `GW${gws[0]}` : `Fixture ${i + 1}`;', HTML)
        self.assertIn('const fxWhen = f => (f.kickoff ? `${fxDay(f.kickoff)} · ${fxTime(f.kickoff)}` : "TBC");', HTML)
        self.assertIn('h("span", { class: "gw" }, h("span", { class: "ph-hide" }, fxWhen(f))', HTML)
        self.assertNotIn("FXD", HTML)

    def test_team_info_has_squad_fixtures(self):
        block = HTML[HTML.index("/* squad fixtures:"):HTML.index("if (gws.length) {", HTML.index("/* squad fixtures:"))]
        # Every owned player's next five opponents, from his club's fixtures.
        self.assertIn("const fxByClub = Object.fromEntries(FTB.map(t => [t.short_name, t.fixtures]));", block)
        self.assertIn("(D.all_players || []).filter(p => p.owner_entry_id === eid)", block)
        self.assertIn('for (const pos of ["GKP", "DEF", "MID", "FWD"])', block)
        self.assertIn("avg ${p.avg == null ? \"–\" : p.avg.toFixed(1)}", block)
        # Team comparison: easy (difficulty 1-2) fixtures per gameweek, tap to pick.
        self.assertIn("p.fx[i] && p.fx[i].difficulty <= 2", block)
        self.assertIn('"Easy fixtures per gameweek (more is better)"', block)
        self.assertIn('localStorage.setItem("squad-fixtures-team"', block)
        self.assertNotIn("?sq=", HTML)
        self.assertNotIn("gridA", HTML)

    def test_notification_bell_only_when_switched_on(self):
        self.assertIn("const PUSH_APP_ID = meta.push_app_id || null;", HTML)
        self.assertIn("if (!PUSH_APP_ID) return null;", HTML)
        # iPhone needs the installed app; the worker has its own scope in push/.
        self.assertIn("if (isIOS && !isInstalled) {", HTML)
        self.assertIn("serviceWorkerParam: { scope: `${base}push/` }", HTML)
        self.assertIn("await OneSignal.Notifications.requestPermission();", HTML)
        self.assertIn("OneSignal.User.PushSubscription.optOut()", HTML)
        # OneSignal's script loads only where push can work.
        self.assertIn("if (pushSupported && (isInstalled || !isIOS)) {", HTML)
        worker = (ROOT / "docs" / "push" / "OneSignalSDKWorker.js").read_text()
        self.assertIn('importScripts("https://cdn.onesignal.com/sdks/web/v16/OneSignalSDK.sw.js");', worker)

    def test_live_round_highlights_players_who_have_played(self):
        self.assertIn('class: `player-chip ${st}${p.minutes > 0 ? " played" : ""}', HTML)
        # On a green pitch, a green "played" tint is hard to see, so players
        # still to play are faded; started players stay plain white.
        self.assertIn(".player-chip.pending { opacity: .5; box-shadow: inset 0 0 0 1px rgba(0,0,0,.18); }", HTML)
        self.assertNotIn(".player-chip.played {", HTML)
        self.assertNotIn(".player-chip.started {", HTML)

    def test_pitch_tags_players_whose_match_is_live(self):
        # The live marker sits at the bottom of the card (clear of the name):
        # a green pill with the match clock on its own line, then his stats
        # or sub minute below it, so nothing is cut off.
        self.assertIn('if (p.match !== "live") return h("div", { class: "st" }, st === "subbed" ? subLine(p) : statLine(p));', HTML)
        self.assertIn('h("i", { class: "live-dot" }), clk || "LIVE")', HTML)
        self.assertIn('const rest = st === "subbed" ? subLine(p) : statLine({ ...p, minutes: 0 });', HTML)
        self.assertIn(".live-pill { display: inline-flex;", HTML)
        self.assertIn('h("div", { class: "st live-st" }, livePill(p), rest === "–" ? null : h("div", { class: "live-rest" }, rest))', HTML)
        self.assertIn(".player-chip .live-st { white-space: normal;", HTML)
        self.assertIn(".player-chip .live-st .live-pill { display: flex; width: max-content;", HTML)
        self.assertIn('h("li", {}, h("span", { class: "live-pill" }, h("i", { class: "live-dot" })), "Live")', HTML)
        # Only the chosen style ships: no corner badge, mock-up switch or variants.
        for needle in ("LIVE_STYLE", "live-band", "live-badge", "liveMark", "data-live"):
            self.assertNotIn(needle, HTML)
        self.assertNotIn("live-glow", HTML)

    def test_pitch_marks_real_subs_yellow_and_did_not_play_red(self):
        # Came on from the real bench: played, but didn't start. Didn't play:
        # 0 minutes once the match is over. Live with 0 minutes stays faded
        # (FPL doesn't say whether he's on the bench or not in the squad).
        self.assertIn('p.minutes > 0 ? (p.starts === 0 ? "subbed" : "started")', HTML)
        self.assertIn(': p.match === "over" ? "dnp" : "pending";', HTML)
        self.assertIn(".player-chip.subbed { background: #fff3c4;", HTML)
        self.assertIn(".player-chip.dnp { background: #fbd9d6;", HTML)
        # A sub's stat line says "Sub"; a red card speaks for itself (no
        # "Didn't play" text on the card), and the legend explains both.
        self.assertIn('st === "subbed" ? subLine(p) : statLine(p)', HTML)
        # A sub shows the minute he came on (↑ 70'), not how long he played.
        self.assertIn('const clock = !m ? null : m.status === "ft" ? 90 : m.minutes;', HTML)
        self.assertIn("Math.min(clock, Math.max(1, clock - p.minutes))", HTML)
        self.assertIn("on ? `↑ ${on}'` : \"↑ Sub\"", HTML)
        self.assertNotIn('st === "dnp" ? "Didn\'t play"', HTML)
        self.assertIn('["subbed", "Came on as sub"], ["dnp", "Didn\'t play"]', HTML)

    def test_live_round_pitch_has_score_and_played_count_corner_boxes(self):
        self.assertIn('class: "pitch-box l", title: "Round score"', HTML)
        self.assertIn("const playedCount = t.xi.filter(p => p.minutes > 0).length;", HTML)
        self.assertIn("`${playedCount}/${t.xi.length}`", HTML)
        self.assertNotIn("Round score: ${", HTML)

    def test_fdr_colour_helpers_are_shared_not_redeclared(self):
        self.assertEqual(HTML.count("const fdrColor = d =>"), 1)
        self.assertEqual(HTML.count("const fdrInk = d =>"), 1)

    def test_live_round_shows_bonus_as_a_colour_coded_box(self):
        # 3 green, 2 blue, 1 purple -- a double gameweek can exceed 3 (green).
        self.assertIn("bonus-box b${Math.min(n, 3)}", HTML)
        self.assertIn(".bonus-box.b3 { background: #1f9d55; }", HTML)
        self.assertIn(".bonus-box.b2 { background: #2a78d6; }", HTML)
        self.assertIn(".bonus-box.b1 { background: #8b5cf6; }", HTML)
        # On the card corner, next to the pop-up's points, and in the table.
        self.assertIn('bonusBox(p.bonus, "corner", p.bonus_provisional)', HTML)
        self.assertIn('`${fmt(p.points)} pts`, bonusBox(p.bonus, "lg", p.bonus_provisional)', HTML)
        self.assertIn('bonusBox(p.bonus, "", p.bonus_provisional) || fmt(p.bonus)', HTML)
        self.assertIn('"provisional")', HTML)   # a provisional bonus line in the receipt
        self.assertIn('{ key: "bonus", label: "Bonus", num: true, get: p => p.bonus, phone: false }', HTML)
        # The box replaces the old text versions, so bonus isn't shown twice.
        self.assertNotIn("`${p.bonus}B`", HTML)
        self.assertNotIn("bonus`) : null", HTML)

    def test_live_round_has_a_livescore_match_list_between_lineups_and_all_players(self):
        start = HTML.index("/* live round */") if "/* live round */" in HTML else 0
        lineups = HTML.index('section("Team lineups")', start)
        matches = HTML.index('section("Matches")', start)
        every = HTML.index("const LIM = 20;", lineups)
        self.assertLess(lineups, matches)
        self.assertLess(matches, every)
        self.assertIn("const MX = CR.matches || [];", HTML)
        self.assertIn('m.status === "live" ? h("span", { class: "mx-status live", title: "Live" }, clockEl(m))', HTML)
        self.assertIn('${p.name} (OG)', HTML)  # own goals count for the other side

    def test_tapping_a_match_opens_a_player_overview(self):
        self.assertIn("function openMatch(m)", HTML)
        self.assertIn('modalCard.className = "modal-card wide";', HTML)
        self.assertIn('["Min", "G", "A", "CS", "DC", "BPS", "B", "Pts"]', HTML)
        self.assertIn('bonusBox(p.bonus, "", p.bonus_provisional)', HTML)
        self.assertIn('title: `Owned by ${nameOf(byId[p.owner_entry_id])}`', HTML)
        # The player pop-up goes back to its normal width after a match pop-up.
        self.assertIn('function openPlayerModal(p) {\n      modalCard.className = "modal-card";', HTML)

    def test_live_matches_show_a_counting_minute_with_a_blinking_tick(self):
        self.assertIn("function liveMinute(m, now = Date.now())", HTML)
        # Snapshot minute counts on in the browser, capped per half.
        self.assertIn("const cap = m.minutes <= 45 ? 45 : 90;", HTML)
        self.assertIn("setInterval(() => liveClocks.forEach(p => p()), 20000);", HTML)
        self.assertIn(".mx-tick { animation: mx-blink 1s step-end infinite; }", HTML)
        self.assertIn("@media (prefers-reduced-motion: reduce) { .mx-tick { animation: none; } }", HTML)
        self.assertIn('["Live · ", h("span", { class: "mx-status live" }, clockEl(m))]', HTML)

    def test_live_match_rows_are_tinted_green_including_teams(self):
        self.assertIn(".mx-row.live { background: color-mix(in oklab, var(--good) 12%, transparent); }", HTML)
        self.assertIn(".mx-row.live .mx-team, .mx-row.live .mx-score { color: var(--good); }", HTML)
        self.assertIn(".mx-status.live { color: var(--good); }", HTML)
        self.assertNotIn(".mx-row.live .mx-score { color: var(--bad); }", HTML)

    def test_match_rows_never_cut_off_team_names(self):
        self.assertIn(".mx-team { font-size: 14px; font-weight: 600; line-height: 1.2; }", HTML)
        self.assertIn("@media (max-width: 380px) { .mx-team { font-size: 12.5px; }", HTML)

    def test_live_round_tab_has_a_team_switcher(self):
        self.assertIn("const picker = managerPicker({ active: activeEntryId, score: liveScore, swipe: pitchHost, onPick: id => { activeEntryId = id; paintPitch(); } });", HTML)

    def test_live_round_tab_table_is_sortable_and_filterable_by_club_and_position(self):
        self.assertIn('makeSortHeader(COLS, "points", -1)', HTML)
        self.assertIn('{ key: "defensive_contribution", label: "DEFCON"', HTML)
        self.assertIn('"aria-label": "Filter by club"', HTML)
        self.assertIn('"aria-label": "Filter by position"', HTML)

    def test_live_round_tab_table_is_also_filterable_by_owner(self):
        self.assertIn('filterBar({ selects: [ownerSel, roleSel, clubSel, posSel], sort: liveSort })', HTML)

    def test_live_round_table_shows_whether_an_owned_player_is_on_the_pitch_or_bench(self):
        # From the managers' lineups after automatic substitutions.
        self.assertIn('for (const x of t.xi) roleById[x.id] = "pitch";', HTML)
        self.assertIn('for (const x of t.bench) roleById[x.id] = "bench";', HTML)
        self.assertIn('r === "pitch" ? "On pitch" : "Bench"', HTML)
        # Free agents get no tag; bench points are muted, not hidden.
        self.assertIn("p.owner_entry_id == null ? null : roleById[p.id] || null", HTML)
        self.assertIn('bench ? "num win bench-pts" : "num win"', HTML)
        # The tag sits next to the player's name, so it stays visible on a
        # phone where the table scrolls sideways.
        self.assertIn('h("span", { class: "owner-role" }, playerLink(p), roleTag(p))', HTML)
        self.assertIn('h("option", { value: "bench" }, "Bench only")', HTML)
        self.assertIn("if (role && roleOf(p) !== role) return false;", HTML)

    def test_match_popup_marks_bench_players_on_a_second_line(self):
        self.assertIn('roleOf(p) === "bench" ? h("span", { class: "mx-bench" }', HTML)
        # Defined before the match pop-up code that uses it.
        self.assertLess(HTML.index("const roleById = {};"), HTML.index("const sideTable ="))

    def test_live_round_tab_table_shows_top_20_with_a_show_all_toggle(self):
        self.assertIn("const LIM = 20;", HTML)
        self.assertIn("showAll = !showAll; render();", HTML)
        self.assertIn('`Show all ${sorted.length}`', HTML)
        self.assertIn('"Show fewer"', HTML)

    def test_live_round_tab_handles_no_round_yet(self):
        self.assertIn("Appears once the first gameweek has started.", HTML)

    def test_scorer_table_is_sortable_by_name_starts_points_and_avg(self):
        self.assertIn('key: "name"', HTML)
        self.assertIn('key: "starts"', HTML)
        self.assertIn('key: "points"', HTML)
        self.assertIn('key: "avg"', HTML)
        self.assertIn("Avg/start", HTML)
        self.assertIn("p.points / p.starts", HTML)
        self.assertIn('role: "button"', HTML)

    def test_closest_round_removed_from_records(self):
        self.assertNotIn("Closest round", HTML)

    def test_every_round_table_uses_a_muted_red_to_green_scale(self):
        self.assertIn("function roundColor", HTML)
        self.assertIn("--rs-lo", HTML)
        self.assertIn("--rs-hi", HTML)
        self.assertIn("color-mix(in oklab,", HTML)

    def test_every_round_gradient_is_scaled_across_all_rounds(self):
        # The color scale must be computed once from every finished round's
        # scores, not reset per row, so shades are comparable table-wide.
        self.assertIn("allRoundVals", HTML)
        self.assertIn("const allLo = Math.min(...allRoundVals), allHi = Math.max(...allRoundVals);", HTML)

    def test_points_per_round_chart_extends_to_the_live_round(self):
        self.assertIn("const chartGws = D.live_round ? [...gws, D.live_round.gw] : gws;", HTML)
        self.assertIn("D.live_round.scores[s.m.entry_id] ?? 0", HTML)
        self.assertIn("xs: chartGws, series: chartSeries", HTML)

    def test_removed_tabs_are_gone(self):
        for gone in ('"awards"', '"h2h"', "Weekly awards", "Head-to-head", "panels.awards", "panels.h2h", ".award {",
                     '"justice"', '"streaks"', "Table of justice", "Streaks & badges", "panels.justice", "panels.streaks",
                     "D.justice", "D.streaks", "D.milestones"):
            self.assertNotIn(gone, HTML)

    def test_slim_layout_drops_headings_that_repeat_the_tab_name(self):
        for gone in ('section("Round by round")', 'section("Live round")', 'section("All players")', 'section("Fixtures")',
                     "updates a few times a day, not in real time"):
            self.assertNotIn(gone, HTML)

    def test_slim_layout_keeps_explanations_behind_a_tap(self):
        self.assertIn('h("li", {}, "★ stronger side")', HTML)
        self.assertIn('"▲ top score · ▼ lowest score"', HTML)

    def test_line_charts_draw_team_names_inside_and_tiles_are_compact_on_phones(self):
        # Each line is labelled at its end with the team's short name; no legend.
        self.assertIn("const endLabels = !!cfg.names;", HTML)
        self.assertEqual(HTML.count("names: true"), 2)  # Gap to the leader + Points per round
        self.assertNotIn("legend(M)", HTML)
        self.assertNotIn("function legend(", HTML)
        self.assertNotIn("nameRows", HTML)
        # Labels are nudged apart so they never overlap, with a thin leader to a moved one.
        self.assertIn("for (let k = 1; k < ends.length; k++) ends[k].y = Math.max(ends[k].y, ends[k - 1].y + GAP);", HTML)
        # Names are text-coloured (the dot at the line end carries the colour), never coloured text.
        self.assertIn('fill: "var(--ink-2)", "font-size": 11, "font-weight": 750 }, mgrShort(s.m), sv("title", {}, nameOf(s.m))', HTML)
        self.assertIn(".tiles { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; margin-top: 14px; }", HTML)

    def test_all_players_shows_the_top_20_first(self):
        panel = HTML[HTML.index("pg = panels.allplayers;"):HTML.index("/* fixtures */") if "/* fixtures */" in HTML else None]
        self.assertIn("const LIM = 20;", panel)
        self.assertIn("(showAll ? sorted : sorted.slice(0, LIM)).map(row)", panel)
        self.assertIn("more.textContent = showAll ? \"Show fewer\" : `Show all ${fmt(sorted.length)}`;", panel)
        self.assertIn('onchange: () => { showAll = false; render(); }', panel)  # filters collapse back to 20

    def test_all_players_table_has_the_required_columns(self):
        for key in ("name", "club", "pos", "draft_pick", "owner", "total_points", "avg_points"):
            self.assertIn(f'key: "{key}"', HTML)
        self.assertIn("Draft rank", HTML)

    def test_all_players_undrafted_shown_as_dash_not_zero(self):
        self.assertIn('p.draft_pick == null ? "–"', HTML)
        self.assertNotIn('`Pick ${p.draft_pick || 0}`', HTML)

    def test_all_players_free_agent_label(self):
        self.assertIn('"Free agent"', HTML)

    def test_all_players_filters_present(self):
        self.assertIn('"Filter by owner"', HTML)
        self.assertIn('"Filter by position"', HTML)
        self.assertIn('"Filter by club"', HTML)
        self.assertIn('"Filter by player name"', HTML)

    def test_all_players_defaults_to_showing_everyone_with_a_toggle_to_narrow_it(self):
        self.assertIn("let showEveryone = true;", HTML)
        self.assertIn("everyoneToggle.checked = true;", HTML)
        self.assertIn("p.ever_owned", HTML)
        self.assertIn("Include players never owned this season", HTML)

    def test_all_players_free_agent_shown_as_a_green_pill(self):
        self.assertIn('class: "tag-free"', HTML)
        self.assertIn(".tag-free, .tag-squad {", HTML)
        self.assertIn("border-radius: 999px", HTML)

    def test_all_players_columns_are_sortable(self):
        header = HTML[HTML.index("/* all players */"):HTML.index("/* about */")]
        self.assertIn("makeSortHeader(COLS", header)
        self.assertIn("sorter.row(render)", header)

    def test_players_and_all_players_tables_share_one_sort_helper(self):
        # Both tables should reuse the same helper rather than each
        # hand-rolling their own click-to-sort/aria-sort/keyboard logic.
        self.assertEqual(HTML.count("function makeSortHeader("), 1)
        self.assertIn("makeSortHeader(SCORER_COLS", HTML)
        self.assertIn("makeSortHeader(COLS", HTML)

    def test_provisional_bonus_is_striped_and_explained(self):
        self.assertIn(".bonus-box.prov {", HTML)
        self.assertIn('prov ? "prov" : ""', HTML)
        self.assertIn("provisional, from live BPS", HTML)
        self.assertIn("incl. provisional bonus", HTML)  # standings live note
        self.assertIn("through_current_before_provisional_bonus", HTML)

    def test_bps_is_shown_in_live_tables_match_view_and_player_modal(self):
        self.assertIn('{ key: "bps", label: "BPS", num: true, get: p => p.bps ?? 0 },', HTML)
        self.assertIn('h("p", { class: "sub bd-foot" }, `BPS ${fmt(p.bps)}`)', HTML)

    def test_all_players_has_sortable_season_bps_and_bonus_columns(self):
        block = HTML[HTML.index("/* all players */"):HTML.index("/* fixtures */")]
        self.assertIn('{ key: "bps", label: "BPS", num: true', block)
        self.assertIn('{ key: "bonus", label: "Bonus", num: true', block)

    def test_every_other_table_is_sortable_by_any_column(self):
        self.assertIn("function autoSortTable(table)", HTML)
        self.assertIn("new MutationObserver(", HTML)   # modals and switchers too
        self.assertIn("autoSortAll(document);", HTML)
        # Tables already sorted on their data (with row limits) are skipped.
        self.assertIn("""tr.querySelector('th[role="button"]')""", HTML)

    def test_all_moves_and_fixture_columns_sort_on_the_data(self):
        self.assertIn('makeSortHeader(MOVE_COLS, "time", -1)', HTML)
        self.assertIn("label: colLabel(i), phoneLabel: colLabel(i).replace(\"Fixture \", \"F\"), sub: colDate(i), num: true, fx: i", HTML)

    def test_records_table_has_a_header_so_it_can_be_sorted(self):
        self.assertIn('h("th", { class: "l" }, "Record")', HTML)

    def test_feedback_is_removed(self):
        for needle in ("Feedback", "feedback", "openFeedbackIssue", "activeTabLabel"):
            self.assertNotIn(needle, HTML)

    def test_header_has_the_about_and_theme_buttons(self):
        header = re.search(r'app\.append\(h\("header".*?\)\)\);', HTML, re.S).group(0)
        self.assertIn("toggleTheme", header)
        self.assertIn("openAbout()", header)
        self.assertEqual(header.count('h("button"'), 2)

    def test_trends_charts_extend_to_the_live_round(self):
        self.assertIn("const trendGws = D.live_round ? [...gws, D.live_round.gw] : gws;", HTML)
        self.assertIn("PM[m.entry_id].total", HTML)
        self.assertIn("`GW${g} live`", HTML)

    def test_data_checks_explains_an_unsubbed_live_total_instead_of_flagging_it(self):
        self.assertIn('"through_finished_plus_live_unsubbed"', HTML)
        self.assertIn("site's live round isn't subbed yet", HTML)

if __name__ == "__main__":
    unittest.main()


class MatchdayLookTest(unittest.TestCase):
    """The FPL-app inspired "Matchday" look is on by default, self-hosts its
    font, and keeps the light/dark toggle working."""

    def test_matchday_is_the_default_and_the_preview_switch_is_gone(self):
        self.assertIn('<html lang="en" data-skin="matchday">', HTML)
        self.assertNotIn("?skin=", HTML)
        self.assertNotIn("floodlights", HTML)
        self.assertNotIn("MOCK-UP", HTML)

    def test_matchday_has_light_and_dark_colours(self):
        self.assertIn(':root[data-skin="matchday"] {', HTML)
        self.assertIn('@media (prefers-color-scheme: dark) { :root[data-skin="matchday"]:not([data-theme="light"]) {', HTML)
        self.assertIn(':root[data-skin="matchday"][data-theme="dark"] {', HTML)

    def test_font_is_self_hosted_with_its_licence(self):
        self.assertIn("url(fonts/outfit-latin.woff2)", HTML)
        self.assertIn("url(fonts/outfit-latin-ext.woff2)", HTML)
        self.assertNotIn("fonts.googleapis.com", HTML)
        for name in ("outfit-latin.woff2", "outfit-latin-ext.woff2", "OFL.txt"):
            self.assertTrue((ROOT / "docs" / "fonts" / name).is_file(), name)

    def test_standings_have_style_hooks_for_the_leader_row(self):
        self.assertIn('h("table", { class: "standings compact" }', HTML)
        self.assertIn('class: (p.rank === 1 ? "lead " : "") + "tap"', HTML)

    def test_pitch_corner_boxes_stay_above_the_markings(self):
        self.assertIn(':root[data-skin] .pitch > .pitch-row { position: relative; z-index: 1; }', HTML)
        self.assertIn(':root[data-skin] .pitch > .pitch-box { z-index: 2; }', HTML)


class LiveFixtureLineTest(unittest.TestCase):
    """Pitch cards show this round's fixture, home team first, with the
    player's own club in bold, so home/away is clear without extra text."""

    def test_fixture_line_replaces_the_bare_club(self):
        self.assertIn('h("div", { class: "cl" }, clubLine(p))', HTML)
        self.assertIn("const fixturesOf = p => (CR.matches || []).filter(m => m.home.short === p.team || m.away.short === p.team);", HTML)

    def test_home_team_first_and_own_club_bold(self):
        self.assertIn('(m.home.short === p.team ? [h("b", {}, p.team), " v ", m.away.short] : [m.home.short, " v ", h("b", {}, p.team)])', HTML)

    def test_blank_gameweek_falls_back_to_the_club(self):
        self.assertIn("if (!ms.length) return p.team;", HTML)

    def test_fixture_line_stays_on_one_line(self):
        self.assertIn(".player-chip .fx { display: block; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;", HTML)

    def test_no_mock_up_switch_left(self):
        self.assertNotIn("OPP_STYLE", HTML)


class SectionNavTest(unittest.TestCase):
    """Five sections in a bottom bar instead of seven scrolling tabs, a
    compact header, and a front page that leads with the standings."""

    def test_five_sections_in_this_order_with_their_pages(self):
        groups = HTML[HTML.index("const GROUPS = ["):HTML.index("];", HTML.index("const GROUPS = ["))]
        self.assertEqual(re.findall(r'\{ id: "(\w+)"', groups), ["table", "live", "squads", "fixtures", "players"])
        self.assertIn('parts: [["overview", "Standings"], ["rounds", "Rounds"]]', groups)
        self.assertIn('parts: [["players", "Squads"], ["transactions", "Transactions"]]', groups)

    def test_table_is_the_start_page_and_old_links_still_work(self):
        self.assertIn('select(location.hash.slice(1) || "overview", false, false);', HTML)
        self.assertIn('if (!panels[id]) id = "overview";', HTML)
        self.assertIn('window.addEventListener("hashchange", () => select(location.hash.slice(1), false));', HTML)

    def test_bar_is_fixed_to_the_bottom_with_safe_area_and_marks_the_current_section(self):
        self.assertIn(".section-nav { position: fixed; left: 0; right: 0; bottom: 0;", HTML)
        self.assertIn("env(safe-area-inset-bottom)", HTML)
        self.assertIn('viewport-fit=cover', HTML)
        self.assertIn('setAttribute("aria-current", x === g ? "page" : "false")', HTML)
        self.assertIn(".nav-btn { display: flex; flex-direction: column; align-items: center; gap: 3px; min-height: 58px;", HTML)

    def test_two_way_switch_for_sections_with_two_pages(self):
        self.assertIn('h("div", { class: "seg", role: "group", "aria-label": g.label }', HTML)
        self.assertIn('"aria-pressed": pid === id ? "true" : "false"', HTML)

    def test_content_and_refresh_pill_clear_the_bar(self):
        self.assertIn("padding: 20px 16px calc(96px + env(safe-area-inset-bottom));", HTML)
        self.assertIn(".fresh-pill { position: fixed; left: 50%; bottom: calc(76px + env(safe-area-inset-bottom));", HTML)

    def test_header_has_a_compact_theme_icon_button(self):
        self.assertIn('"aria-label": "Switch light/dark"', HTML)
        self.assertIn('header.top .icon-btn { width: 44px; height: 44px;', HTML)

    def test_standings_fit_a_phone_and_open_the_team_season(self):
        self.assertIn('h("th", {}, "#"), h("th", { class: "l" }, "Team"), h("th", {}, gwLabel), h("th", {}, "Pts"), h("th", { title: "Points behind the leader" }, "Gap")', HTML)
        self.assertIn("onclick: () => teamSheet(m)", HTML)
        self.assertIn('t("Rounds won", p.wins)', HTML)
        self.assertLess(HTML.index('class: "card st-card"'), HTML.index("pg.append(tiles);"))

    def test_no_preview_switch_or_old_tab_bar_left(self):
        for needle in ("data-nav", "MOCK-UP", "const TABS", "tabBtns", 'class: "tabs"'):
            self.assertNotIn(needle, HTML)


class ManagerPickerTest(unittest.TestCase):
    """Every "pick a manager" view uses one shared picker: the chosen
    manager's name as a header (plus the live score on Live) between ‹ ›
    arrows, a dot per manager, and a sideways swipe on the view below."""

    def fn(self):
        start = HTML.index("function managerPicker(")
        return HTML[start:HTML.index("\n}\n", start)]

    def test_long_names_shrink_to_fit_one_line(self):
        # e.g. "Szoboszlai4aWhiteGuy" used to break mid-word ("...WhiteG / uy")
        fn = self.fn()
        self.assertIn('while (n.scrollWidth > n.clientWidth + 0.5 && size > 14) { size -= 0.5; n.style.fontSize = `${size}px`; }', fn)
        self.assertIn('{ n.classList.add("name-wrap"); n.replaceChildren(...nameParts(name)); }', fn)
        self.assertIn("name.split(/(?<=[a-z0-9])(?=[A-Z])/)", fn)
        self.assertIn("new ResizeObserver(", fn)
        self.assertIn(".pk-name .sb-name { min-width: 0; white-space: nowrap; }", HTML)
        self.assertIn(".pk-name .sb-name.name-wrap { white-space: normal; text-wrap: balance; }", HTML)
        self.assertNotIn("overflow-wrap: anywhere; }", HTML[HTML.index(".pk-name .sb-name"):HTML.index(".pk-name .sb-score")])
        # ".wrap" is the page container's class; the name must not reuse it
        self.assertNotIn('classList.add("wrap")', HTML)

    def test_name_header_between_arrows_with_dots(self):
        fn = self.fn()
        self.assertIn('h("div", { class: "pk-bar" }, arrow(-1, "‹", "Previous manager"), nameEl, arrow(1, "›", "Next manager"))', fn)
        self.assertIn('const nameEl = h("div", { class: "pk-name", "aria-live": "polite" });', fn)
        self.assertIn('score ? h("b", { class: "sb-score", title: "Live score" }, score(m)) : null', fn)
        # native replaceChildren would print "null" for a missing score
        self.assertIn("score(m)) : null].filter(Boolean));", fn)
        self.assertIn('dots.forEach((d, i) => d.setAttribute("aria-current", String(ids[i] === cur)));', fn)

    def test_arrows_wrap_round_and_keys_and_swipe_move(self):
        fn = self.fn()
        self.assertIn("const step = d => go(ids[(ids.indexOf(cur) + d + ids.length) % ids.length], d);", fn)
        self.assertIn('if (ev.key === "ArrowLeft" || ev.key === "ArrowRight")', fn)
        self.assertIn("if (Math.abs(dx) > 50 && Math.abs(dx) > 1.5 * Math.abs(dy)) step(dx < 0 ? 1 : -1);", fn)
        self.assertIn('matchMedia("(prefers-reduced-motion: reduce)")', fn)

    def test_no_dropdown_left(self):
        for needle in ("pk-btn", "pk-list", "aria-haspopup", "closePicker"):
            self.assertNotIn(needle, HTML)
        self.assertIn(".pk-arrow { width: 44px; height: 44px;", HTML)

    def test_used_everywhere_a_manager_is_picked(self):
        self.assertEqual(HTML.count("managerPicker({"), 4)  # definition + 3 uses (Live, Squad fixtures, Scorers)
        self.assertIn("const liveScore = m => (teamsById[m.entry_id] || {}).score ?? 0;", HTML)
        self.assertIn("const sqPicker = managerPicker({ active: teamId, swipe: host,", HTML)
        self.assertIn('localStorage.setItem("squad-fixtures-team", String(teamId))', HTML)  # still remembered
        # tapping a team row in the "Easy fixtures" table keeps the picker in step
        self.assertIn("el.setActive = id => { cur = id; sync(); };", HTML)
        self.assertIn("teamId = m.entry_id; sqPicker.setActive(teamId);", HTML)

    def test_no_old_button_rows_left(self):
        for needle in ('class: "teamtabs"', 'class: "teamtab", "aria-selected"', "tabBtnByEntry", "sgTabs", "PICKER"):
            self.assertNotIn(needle, HTML)


class ReadabilityOnPhonesTest(unittest.TestCase):
    """Phones: tables keep their key columns and fold the rest into a small
    second line, so none scrolls sideways; hidden columns stay sortable via
    a Sort menu; text is at least 11px and controls 44px tall."""

    def test_phone_only_and_hidden_columns(self):
        self.assertIn("@media (max-width: 600px) {\n  .ph-hide { display: none !important; }", HTML)
        self.assertIn(".ph-only { display: none !important; }", HTML)
        self.assertIn('class: (c.num ? "" : "l") + (c.phone === false ? " ph-hide" : "")', HTML)

    def test_manager_columns_use_dot_and_short_name(self):
        self.assertIn('const mgrShort = m => (nameOf(m).replace(/[^A-Za-z0-9]/g, "").slice(0, 3) || "?").toUpperCase();', HTML)
        self.assertEqual(HTML.count('tableView(["GW", ...M.map(mgrHead)]'), 2)

    def test_hidden_columns_stay_sortable(self):
        self.assertIn("function sortMenu(sorter, cols, onChange) {", HTML)
        self.assertIn("set(key, dir) { sortKey = key; sortDir = dir; },", HTML)
        self.assertIn("filterBar({ selects: [ownerSel, roleSel, clubSel, posSel], sort: liveSort })", HTML)
        self.assertIn("filterBar({ search: nameInput, selects: [ownerSel, posSel, clubSel], sort: apSort,", HTML)

    def test_controls_are_big_enough_and_dont_zoom_on_iphone(self):
        self.assertIn(".filters select, .filters input { min-height: 44px; font-size: 16px;", HTML)
        self.assertIn("button.ghost { min-height: 44px;", HTML)
        self.assertIn(".check-row { display: flex; align-items: center; gap: 8px; margin: 2px 0 12px; font-size: 13px; color: var(--ink-2); min-height: 44px;", HTML)

    def test_moves_per_gameweek_scrolls_with_pinned_team_column(self):
        self.assertIn('const mvWrap = h("div", { class: "tbl-wrap mv-wrap" }', HTML)
        self.assertIn("mvWrap.scrollLeft = mvWrap.scrollWidth;", HTML)

    def test_owned_players_are_green_in_the_live_table(self):
        self.assertIn('return h("tr", { class: p.owner_entry_id != null ? "owned" : null },', HTML)
        self.assertIn("tr.owned td { background: color-mix(in oklab, var(--good) 14%, transparent); }", HTML)


class ChartsAndContrastTest(unittest.TestCase):
    """Overview's Total points chart is now Gap to the leader; any line
    chart picks out one team when its name is tapped; the light-mode grey
    for small labels passes the 4.5:1 contrast minimum."""

    def test_gap_to_the_leader_replaces_total_points(self):
        self.assertIn('pg.append(section("Gap to the leader"));', HTML)
        self.assertIn("pg.append(card(null, null, cumHost,", HTML)
        self.assertIn("const topAt = i => Math.max(...M.map(m => cumByEntry[m.entry_id][i]));", HTML)
        self.assertIn("lineChart(cumHost, { xs: trendGws, gap: true,", HTML)
        self.assertIn('const fmtV = v => cfg.gap ? (v ? `−${fmt(v)}` : "Leader") : fmt(v);', HTML)

    def test_position_in_the_league_chart_is_gone(self):
        # Its four crossing lines were hard to read on a phone; Gap to the
        # leader already shows who leads and the order.
        for gone in ("Position in the league", "rankHost", "rankByEntry", "cfg.rank", 'section("Trends")'):
            self.assertNotIn(gone, HTML)
        # exact totals are still one tap away
        self.assertIn("...M.map(m => cumByEntry[m.entry_id][i])", HTML)

    def test_tap_a_team_name_to_pick_out_its_line(self):
        self.assertIn('const hl = host._hl ?? null, faded = s => hl != null && s.m.entry_id !== hl;', HTML)
        self.assertIn('const toggle = () => { host._hl = hl === s.m.entry_id ? null : s.m.entry_id; render(); };', HTML)
        self.assertIn('"aria-pressed": String(hl === s.m.entry_id)', HTML)
        # the tooltip overlay no longer covers the names
        self.assertIn('const overlay = sv("rect", { x: m.l, y: m.t - 6, width: iw, height: H - m.t + 6, fill: "transparent" });', HTML)

    def test_light_mode_muted_grey_passes_contrast(self):
        self.assertIn("--ink: #2a0a3a; --ink-2: #5d5270; --muted: #6e6584;", HTML)
        self.assertNotIn("OLD_CHARTS", HTML)


class MissedFixturesTest(unittest.TestCase):
    """Fixtures an injured or suspended player will miss, from the return
    date in FPL's news, marked on Squad fixtures and in the player pop-up."""

    def test_shared_availability_rules(self):
        self.assertIn("function fixtureAvail(p, f, i) {", HTML)
        self.assertIn('if (p.back) return f.kickoff && f.kickoff.slice(0, 10) < p.back ? "out" : null;', HTML)
        self.assertIn('if (["i", "s", "n"].includes(p.status)) return i === 0 ? "out" : "unknown";', HTML)
        self.assertIn('if (p.status === "d" && p.chance != null && i === 0) return "doubt";', HTML)

    def test_squad_fixtures_and_pop_up_mark_them(self):
        self.assertIn('const av = fixtureAvail(p, f, i), why = av ? availNote(p, av) : "";', HTML)
        self.assertIn('av === "out" ? "OUT" :', HTML)
        self.assertIn("Array.from({ length: nCols }, (_, i) => chip(p.fx[i], p, i))", HTML)

    def test_no_label_after_names_details_in_the_player_pop_up(self):
        # Squad fixtures and Transfer suggestions only mark the fixtures; the
        # reason, return date and FPL news live in the player pop-up.
        self.assertNotIn("statusFlag", HTML)
        self.assertNotIn("p.news ? ` · ${p.news}` : null", HTML)
        self.assertIn("function availabilityBox(p) {", HTML)
        self.assertIn('h("p", { class: "sub ph-meta" }, `${p.club} · ${p.pos} · `, owner),\n    availabilityBox(p),', HTML)
        self.assertIn('p.back ? `${AV_STATUS[p.status] || "Out"} · back ${backText(p)}`', HTML)
        self.assertIn('`${AV_STATUS[p.status]} · return date unknown`', HTML)
        self.assertNotIn("OUT_STYLE", HTML)


class FinishedMatchesAndFreeAgentsTest(unittest.TestCase):
    def test_finished_matches_are_purple_with_the_winner_bold(self):
        self.assertIn(".mx-row.ft .mx-score { background: var(--done); color: #fff; }", HTML)
        self.assertIn(".mx-status.ft { background: var(--done); color: #fff;", HTML)
        self.assertIn('const side = (m, s) => m.status !== "ft" || m.home.score === m.away.score ? "" : (s === "h") === (m.home.score > m.away.score) ? " win" : " lose";', HTML)
        self.assertIn(".mx-row.ft .mx-team.win { font-weight: 800; }", HTML)
        self.assertNotIn("FT_STYLE", HTML)

    def test_all_players_tags_free_agents_and_waivers(self):
        self.assertIn('h("span", { class: "tag-waiver sm avail-tag", title: "On waivers: claim through waivers before the next deadline" }, "Waivers")', HTML)
        self.assertIn('h("span", { class: "tag-free sm avail-tag", title: "Free agent: can be picked up straight away" }, "Free")', HTML)
        self.assertIn('p.waivers ? "On waivers" : "Free agent"', HTML)
        self.assertNotIn("FREE_STYLE", HTML)


class RecordsOnRoundsTest(unittest.TestCase):
    """Squads keeps only the squad views; the bench and single-player
    records sit on Table › Rounds with the other records."""

    def test_records_and_bench_go_to_rounds(self):
        self.assertIn("const recPg = panels.rounds;", HTML)
        self.assertIn('recPg.append(card("Biggest single-player rounds", null,', HTML)
        self.assertIn('recPg.append(section("The bench"), benchCards);', HTML)
        self.assertNotIn("const MOVE =", HTML)


class RoundPlayersUnderPlayersTest(unittest.TestCase):
    """Every player's score this round sits under Players ("This round"),
    next to the season list, not at the bottom of the Live page."""

    def test_players_has_season_and_this_round(self):
        self.assertIn('{ id: "players", label: "Players", parts: [["allplayers", "Season"], ["roundplayers", "This round"]] },', HTML)
        self.assertIn('panels.roundplayers.append(section(`Every player, GW${CR.gw}`), card(null, null,', HTML)

    def test_live_no_longer_has_the_list(self):
        self.assertNotIn('section("Every player, this round")', HTML)

    def test_empty_before_the_season_starts(self):
        self.assertIn('panels.roundplayers.append(emptyMsg("Appears once the first gameweek has started."));', HTML)


class PointsByPositionTest(unittest.TestCase):
    """Table > Standings: each team's starting-XI season points by position (GK, DEF,
    MID, FWD) with the share of its total, each column shaded by how the
    teams compare in that position."""

    def test_section_sits_at_the_bottom_of_table_standings(self):
        # Under Gap to the leader on Table > Standings (not on Squads).
        pos = HTML.index('panels.overview.append(section("Points by position"), card(null, null,')
        self.assertLess(HTML.index('pg.append(section("Gap to the leader"));'), pos)
        self.assertLess(pos, HTML.index("/* rounds won + records */"))
        self.assertNotIn('pg.append(section("Points by position")', HTML)

    def test_uses_the_build_totals_and_shades_each_column(self):
        self.assertIn("const byPos = m => PM[m.entry_id].points_by_pos;", HTML)
        self.assertIn('style: `--pos-a:${Math.round(8 + 42 * (hi > lo ? (v - lo) / (hi - lo) : 1))}%`', HTML)
        self.assertIn(".pos-tbl td.pos-cell { background: color-mix(in oklab, var(--good) var(--pos-a), transparent); }", HTML)
        self.assertIn('const share = tot > 0 ? `${Math.round((100 * v) / tot)}%` : "–";', HTML)
        self.assertIn('h("td", { class: "l" }, mgrHead(m))', HTML)


class PhoneScrollFrameTest(unittest.TestCase):
    """On phones the page itself never scrolls: the content scrolls inside
    #app, so iOS home-screen apps can't leave the bottom bar stuck partway
    up the screen while scrolling."""

    def test_phones_scroll_inside_app(self):
        self.assertIn("@media (max-width: 719.98px) {\n  html, body { height: 100%; overflow: hidden; overscroll-behavior: none; }", HTML)
        self.assertIn(".wrap { height: 100%; overflow-y: auto; overscroll-behavior-y: contain; padding-top: 0; }", HTML)
        # -webkit-overflow-scrolling: touch makes iOS pin fixed pop-ups to the
        # scrolled content (stuck half off-screen, no way to close them)
        self.assertNotIn("-webkit-overflow-scrolling", HTML)
        self.assertIn('.wrap::before { content: ""; display: block; height: 20px; }', HTML)

    def test_pop_ups_sit_outside_the_scroll_frame_and_fit_the_screen(self):
        self.assertIn("document.body.append(modalBackdrop);", HTML)
        self.assertNotIn("app.append(modalBackdrop);", HTML)
        self.assertIn(".modal-card.wide { max-width: 600px; max-height: 88vh; max-height: 88dvh; overflow-y: auto; overscroll-behavior: contain; }", HTML)
        self.assertIn("max-height: 88vh; max-height: 88dvh; overflow-y: auto; overscroll-behavior: contain; /* every pop-up fits the screen and scrolls inside */", HTML)

    def test_home_screen_app_is_laid_out_from_the_screen_height(self):
        # iOS sometimes lays a home-screen app out shorter than the screen
        # (812 of 874) and corrects it later without a resize event, so any
        # measured "bottom" went stale (an empty strip, then a bar pushed
        # below the screen). The frame takes the screen's own height and the
        # bar and pop-ups are placed from the top edge.
        self.assertIn('matchMedia("(display-mode: standalone)").matches', HTML)
        self.assertIn("const full = isHomeScreenApp() && Math.abs(innerWidth - s.w) <= 2;", HTML)
        self.assertIn('document.documentElement.classList.toggle("home-app", full);', HTML)
        self.assertIn('if (full) document.documentElement.style.setProperty("--screen-h", `${s.h}px`);', HTML)
        self.assertIn("html.home-app { height: var(--screen-h); }", HTML)
        self.assertIn("html.home-app .section-nav { top: var(--screen-h); bottom: auto; transform: translateY(-100%); }", HTML)
        self.assertIn("html.home-app .modal-backdrop { bottom: auto; height: var(--screen-h); }", HTML)
        for gone in ("--screen-gap", "screenH - innerHeight", "gap = short"):
            self.assertNotIn(gone, HTML)

    def test_about_shows_the_screen_sizes_behind_it(self):
        self.assertIn('h("p", { class: "sub screen-report" }, `Screen: ${screenReport()}`)', HTML)

    def test_section_jumps_scroll_whatever_scrolls(self):
        self.assertIn('const scrollRoot = () => (getComputedStyle(app).overflowY === "auto" ? app : document.scrollingElement);', HTML)
        self.assertNotIn("window.scrollTo(", HTML)
        self.assertNotIn("window.scrollY", HTML)


class SectionHeadingsTest(unittest.TestCase):
    """Every page is made of headed sections (h2 with the blue bar); a
    section's single card has no title of its own."""

    def test_every_page_section_has_a_heading(self):
        for title in ("League table", "Gap to the leader", "Round scores", "Rounds won and records", "The bench", "Team lineups", "Matches",
                      "Squad fixtures", "Points by position", "Scorers by team", "Moves",
                      "Next fixtures", "Squad by overall rank bracket", "Every Premier League player"):
            self.assertIn(f'section("{title}")', HTML)

    def test_single_card_sections_drop_the_card_title(self):
        self.assertIn('title ? h("h3", {}, title) : null', HTML)
        for title in ("Team lineups", "Matches", "Every player, GW", "Next fixtures", "Every Premier League player"):
            self.assertNotIn(f'card("{title}"', HTML)


class TransferSuggestionsRemovedPageTest(unittest.TestCase):
    def test_no_transfer_suggestions_on_the_page(self):
        for gone in ("transfer_suggestions", "Transfer suggestions", "sgPicker", ".sg-chip", ".sg-list"):
            self.assertNotIn(gone, HTML)
        self.assertIn(".sg-flag {", HTML)  # still used by the club squad pop-up


class FilterBarTest(unittest.TestCase):
    """Every filterable table: search + one "Filters" button with a count;
    the dropdowns, sort and options in a panel; chips for active filters."""

    def test_filters_live_in_a_panel_behind_one_button(self):
        self.assertIn('const btn = h("button", { type: "button", class: "fb-btn", "aria-expanded": "false", onclick: () => {', HTML)
        self.assertIn('const panel = h("div", { class: "fb-panel", hidden: true },', HTML)
        self.assertEqual(HTML.count("filterBar({"), 5)  # definition + All moves, Live table, All players, Next fixtures
        self.assertNotIn('h("div", { class: "filters" }', HTML)
        self.assertNotIn("NEW_FILTERS", HTML)

    def test_active_filters_are_chips_you_can_clear(self):
        self.assertIn('class: "fb-chip", "aria-label": `Clear ${labelOf(sel)}: ${sel.options[sel.selectedIndex].text}`', HTML)
        self.assertIn('"Clear all"', HTML)
        self.assertIn('count.textContent = on.length ? String(on.length) : "";', HTML)

    def test_sort_label_is_not_repeated(self):
        self.assertIn('o.textContent = o.textContent.replace(/^Sort: /, "");', HTML)


class NoZoomTest(unittest.TestCase):
    """Zoom is switched off everywhere (the owner's call): viewport tag and
    touch-action for Android, gesture/two-finger/double-tap cancelling for
    iOS, and fields at 16px+ so iOS doesn't zoom in on focus."""

    def test_viewport_blocks_zoom(self):
        self.assertIn('<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no, viewport-fit=cover">', HTML)
        self.assertIn("touch-action: pan-x pan-y;", HTML)

    def test_ios_pinch_and_double_tap_are_cancelled(self):
        self.assertIn('document.addEventListener("gesturestart", ev => ev.preventDefault());', HTML)
        self.assertIn('document.addEventListener("touchmove", ev => { if (ev.touches.length > 1) ev.preventDefault(); }, { passive: false });', HTML)
        # no touchend double-tap hack: it would swallow quick repeated taps (e.g. › ›)
        self.assertNotIn("lastTouchEnd", HTML)

    def test_fields_never_trigger_focus_zoom(self):
        self.assertIn("input, select, textarea { font-size: max(16px, 1em); }", HTML)


class AboutPopUpTest(unittest.TestCase):
    """How it works and the data checks live once in an About pop-up
    behind ⓘ in the header, not in a footer on every page."""

    def test_about_pop_up_has_data_checks_and_how_it_works(self):
        fn = HTML[HTML.index("function openAbout() {"):HTML.index("function openAbout() {") + 1600]
        for needle in ('h("h4", {}, "Data")', 'h("h4", {}, "Data checks")', 'h("h4", {}, "How the numbers work"), howItWorks', '"✓ All passed"'):
            self.assertIn(needle, fn)

    def test_no_footer_any_more(self):
        self.assertNotIn('const foot = h("div", { class: "foot" }', HTML)
        self.assertNotIn("ABOUT", HTML)
        self.assertIn("See “Data checks” under ⓘ at the top.", HTML)


class AppIconTest(unittest.TestCase):
    """Home-screen icon: a green trophy on dark purple, drawn from
    docs/icons/icon.svg (no Premier League marks); the name under it is FPL Draft."""

    def test_icon_source_and_set(self):
        svg = (ROOT / "docs" / "icons" / "icon.svg").read_text(encoding="utf-8")
        self.assertIn('stroke="#00ff87"', svg)
        self.assertIn('stop-color="#4a0a52"', svg)
        import struct
        for name, size in (("icon-512.png", 512), ("icon-192.png", 192), ("icon-512-maskable.png", 512),
                           ("icon-192-maskable.png", 192), ("apple-touch-icon.png", 180)):
            data = (ROOT / "docs" / "icons" / name).read_bytes()
            self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n", name)
            self.assertEqual(struct.unpack(">II", data[16:24]), (size, size), name)
        ico = (ROOT / "docs" / "icons" / "favicon.ico").read_bytes()
        self.assertEqual(struct.unpack("<HHH", ico[:6]), (0, 1, 3))  # 16, 32 and 48 px

    def test_name_unchanged_and_splash_matches_the_icon(self):
        import json
        m = json.loads((ROOT / "docs" / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(m["short_name"], "FPL Draft")
        self.assertIn('<meta name="apple-mobile-web-app-title" content="FPL Draft">', HTML)
        self.assertEqual(m["background_color"], "#26002b")


class TopBarOnComputersTest(unittest.TestCase):
    """Phones keep the bottom bar; from 720px wide the sections are tabs in
    a sticky bar along the top, right under the header."""

    def test_bar_follows_the_header_in_the_page(self):
        self.assertIn("app.append(sectionNav, anchor, segHost, ...PAGES.map(([id]) => panels[id]));", HTML)

    def test_wide_screens_get_a_sticky_top_bar(self):
        css = HTML[HTML.index("@media (min-width: 720px) {\n  .section-nav { position: sticky; top: 0;"):]
        self.assertIn(".nav-btn[aria-current=\"page\"] { border-bottom-color: var(--neon, #00ff87); }", css)
        self.assertIn(".seg-host { top: 59px; }", css)
        self.assertNotIn("translateX(-50%); bottom: 16px; border-radius: 20px", HTML)  # old floating dock
        self.assertNotIn("data-desk", HTML)


class StylesheetBalancedTest(unittest.TestCase):
    def test_style_block_braces_balance(self):
        # a stray "}" silently drops the next CSS rule
        css = HTML[HTML.index("<style>"):HTML.index("</style>")]
        self.assertEqual(css.count("{"), css.count("}"))


class PlayerNextMatchesTest(unittest.TestCase):
    """The player pop-up shows his club's next five matches (GW, opponent,
    H/A, difficulty colour, day and kick-off), with missed ones marked."""

    def test_next_matches_in_the_pop_up(self):
        self.assertIn("function nextMatches(p) {", HTML)
        self.assertIn('return h("div", { class: "ph-next" }, h("h4", {}, "Next matches"),', HTML)
        self.assertIn("availabilityBox(p),\n    nextMatches(p),", HTML)
        fn = HTML[HTML.index("function nextMatches(p) {"):HTML.index("function nextMatches(p) {") + 1800]
        self.assertIn("const av = fixtureAvail(p, f, i);", fn)
        self.assertIn('h("span", { class: "ph-next-when" }, when(f), h("br"), time(f))', fn)

    def test_injury_box_no_longer_repeats_the_fixtures(self):
        fn = HTML[HTML.index("function availabilityBox(p) {"):HTML.index("function nextMatches(p) {")]
        self.assertNotIn("fixtures_by_team", fn)


class RankBracketPlayersTest(unittest.TestCase):
    """Squad by overall rank bracket: hover a number (computer) for the
    players in it; tap or click for a pop-up listing them."""

    def test_hover_card_and_tap_pop_up(self):
        self.assertIn('const inCell = (m, lo, hi) => byRank.slice(lo - 1, hi).filter(p => p.owner_entry_id === m.entry_id);', HTML)
        self.assertIn('const canHover = matchMedia("(hover: hover)").matches;', HTML)
        self.assertIn('cell.addEventListener("pointerenter", () => {', HTML)
        self.assertIn('cell.addEventListener("click", open);', HTML)
        self.assertIn('h("th", {}, "#"), h("th", { class: "l" }, "Player"), h("th", {}, "Pts")', HTML)

    def test_cells_are_keyboard_reachable(self):
        self.assertIn('cell.setAttribute("role", "button"); cell.tabIndex = 0;', HTML)
        self.assertIn('if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); open(); }', HTML)


class AllPlayersBpsTest(unittest.TestCase):
    def test_bps_sits_next_to_total_points_on_every_screen(self):
        a = HTML.index('{ key: "total_points", label: "Total points"')
        b = HTML.index('{ key: "bps", label: "BPS", num: true, get: p => p.bps ?? 0 },', a)
        c = HTML.index('{ key: "avg_points", label: "Avg points"', a)
        self.assertLess(b, c)
        self.assertIn('h("td", { class: "num" }, fmt(p.total_points)), h("td", { class: "num" }, fmt(p.bps ?? 0)),', HTML)
