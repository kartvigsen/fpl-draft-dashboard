# FPL Draft dashboard

A small dashboard for a friends' FPL Draft league. After each gameweek you run one command; it downloads the league's data and rebuilds a static web page with standings, trends, rounds won, records, transactions and player insights.

Your league is set in `config.json` (`league_id`: 7281).

## What you need

Python 3.8 or newer. Nothing to install, and no login: it only reads public, read-only endpoints on `draft.premierleague.com`. Never put your Premier League password in this project.

## Update after each gameweek

```
python3 update.py
```

Then open `docs/index.html` in a browser. That is the whole routine.

The dashboard has seven tabs: Overview, Live round, Rounds, Team info, Transactions, Fixtures and All players. You can link straight to one, for example `index.html#rounds`.

- Run it any time, including while a gameweek is still in progress — standings and each manager's total points update live. Records and "rounds won" still only count once a gameweek finishes, since bonus points and other adjustments aren't final until then.
- Finished gameweeks are cached in `data/raw/`, so later runs only download the newest gameweek.
- `python3 update.py --no-fetch` rebuilds from what is already downloaded. `--force` re-downloads everything.

## First run: check the numbers

Your league scores on total points, so the API has no per-round scores. The dashboard adds up each manager's starting XI (after automatic substitutions) from the official live player points.

Tap **ⓘ** at the top of the page and look under **Data checks** ("Show the comparison" opens the table). It compares the calculated totals with the site's own standings. The first time you run it, check that:

1. The Data checks say all passed. The script also prints this in the terminal.
2. A round score you remember from the site (for example a gameweek you won) matches.

If anything differs, the page shows a warning banner. Send me the terminal output and I'll fix the calculation.

## Publishing for your friends

The `docs/` folder is a complete static site (`index.html` and `data.js`). Options:

- **GitHub Pages:** put this project in a GitHub repository and serve the `docs/` folder. Note that a Pages site is public to anyone with the link, and it contains your friends' names and team names.
- **Just send it:** zip `docs/` and share it, or drop it on any file host.

If you use the included `.github/workflows/update.yml`, the dashboard follows matches as they happen. The workflow wakes every 10 minutes, and `should_update.py` decides whether that run does a real update:

- a Premier League match kicked off in the last 2.5 hours, or is still in progress (weekend or midweek, it goes by real kickoff times);
- a transaction deadline passed in the last 30 minutes: the trade deadline, the waiver deadline or the gameweek deadline (FPL Draft's own times for each gameweek). After the waiver deadline it keeps updating until the game reports the waivers as processed, for up to 3 hours. This way squads, the transaction list and the next gameweek's lineups change straight away;
- between the waiver deadline and the round's first kickoff (when free agents can be signed at any moment), the data is more than 30 minutes old;
- or the data is more than 3 hours old, so injuries, news, waivers and free agents stay fresh on days without games;
- or code changed on `main` since the last build.

Otherwise the run stops after a few seconds. It also rebuilds whenever `docs/index.html`, a top-level `.py` file, `config.json` or the workflow file changes on `main`. GitHub's schedule is best-effort: in practice it fires this workflow only every few hours, not every 10 minutes. For updates during matches, add the external scheduler below. You can still trigger an update manually from the Actions tab ("Run workflow"), which always updates.

### Reliable match-day updates (external scheduler)

A free scheduler outside GitHub asks GitHub to start the workflow every 10 minutes, with `check` set to `true`. GitHub starts requested runs straight away, and each one goes through the same `should_update.py` check as the built-in timer: a real update while a match is on or just finished, otherwise a quick skip. GitHub's own timer stays as a fallback.

When both fire at once, two runs can download the same data. Each run starts from the newest saved version, and if another run saved first, the push is refused. The run then fetches the newest version, downloads and rebuilds again, and saves on top, up to three tries. It never tries to merge two copies of the generated files, which is what caused a failed run and email on 1 Nov 2026.

One-time setup:

1. **Create a token that can only start this repo's workflows.** In GitHub: Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token.
   - Repository access: *Only select repositories* → `fpl-draft-dashboard`.
   - Permissions → Repository permissions → **Actions: Read and write**. Leave everything else at *No access*.
   - Set an expiry (e.g. one year) and a reminder to renew it.
   - Copy the token once and paste it only into the scheduler in step 2. Never put it in this repository (it's public) or in a chat.
2. **Create the scheduled job** on a free scheduler such as [cron-job.org](https://cron-job.org):
   - URL: `https://api.github.com/repos/kartvigsen/fpl-draft-dashboard/actions/workflows/update.yml/dispatches`
   - Schedule: every 10 minutes.
   - Request method: `POST`.
   - Headers:
     - `Accept: application/vnd.github+json`
     - `Authorization: Bearer <your token>`
     - `X-GitHub-Api-Version: 2022-11-28`
     - `Content-Type: application/json`
   - Request body: `{"ref":"main","inputs":{"check":"true"}}`
3. **Check it works.** Run the job once from the scheduler. A success response is `204` (or `200`). In GitHub's Actions tab, a new "Update dashboard" run appears, started by *workflow_dispatch*. Its "Decide whether to update" step logs either `Updating: …` or `Skipping: …` with the reason.

To stop it, disable the job in the scheduler, or delete the token in GitHub; a deleted token stops working immediately. Each 10-minute run shows up in the Actions tab, and quick skips take a few seconds. The repository is public, so these runs cost nothing.

**Add to Home Screen:** the site is installable as an app icon on phones (`docs/manifest.json`, `docs/icons/`, `docs/sw.js`). On iOS, open the site in Safari and use Share → "Add to Home Screen"; on Android/Chrome, use the browser menu's "Install app" / "Add to Home screen". It opens without browser chrome and uses the site's blue bar-chart icon.

**Compact layout:** the page keeps explanatory text to a minimum: charts and tables carry no subtitles, line charts name the teams inside the chart instead of in a separate legend, and "How the numbers work" sits in the About pop-up (ⓘ in the header) instead of a footer on every page. The All players table also shows the top 20 first, with "Show all" to expand.

## Rules used

- **Standings and total points:** update live while a gameweek is in progress, using that round's provisional score. The Standings table's round column (e.g. "GW13") shows each team's live points, including provisional bonus, and "● GW13 live" sits above the table while a round is in progress. The "Gap to the leader" chart extends one point further to show the live round too, labelled "GW_ live".
- **Automatic substitutions, live:** the official site only fills in a round's real substitutions once it's finished, so a provisional score (while a round is still live) applies the same rule itself: a starting player with 0 minutes is covered by the next bench player (in bench order) who actually played — a goalkeeper only ever by the bench goalkeeper — as long as the lineup stays a valid formation (3–5 defenders, 2–5 midfielders, 1–3 forwards, from the game's settings). A bench player who would break it is skipped, so with exactly three defenders, a defender who didn't play can only be covered by a bench defender. A player only counts as "didn't play" once their team's match is over, so a starter whose match hasn't kicked off yet stays in the XI, and a bench player whose match is still to come holds their place in the queue rather than being skipped. Once the round finishes, the official substitutions are used instead. Until then, this can make the live total differ from the one shown on the official site — "Data checks" recognizes this specific, expected gap (the site's own live figure not being subbed yet) and doesn't flag it as a mismatch; a row still shows it, labelled "site's live round isn't subbed yet", for transparency.
- **Provisional bonus (live):** FPL only adds a match's bonus points about an hour after full time. Until then, the top three BPS (bonus point system) scores in every match that has kicked off get provisional bonus, using FPL's own rule: 3, 2 and 1, where ties share the higher award and push the next player down (two tied first both get 3 and the next gets 1; two tied second both get 2 and nobody gets 1; everyone tied third gets 1). It counts straight away in player points, lineups, managers' live round scores, standings and bench figures, and in the All players season totals. It's shown striped in the bonus boxes, and as "prov. bonus" in the Standings live note. Once FPL confirms a match's bonus, the official figure replaces it. "Data checks" accepts a site total that hasn't added the provisional bonus yet.
- **Rounds won:** the top score among all managers in a gameweek. A tie counts as a win for each tied manager. Only finished gameweeks are eligible — a live round can't be "won" until bonus points and the rest are final.
- **Transactions:** accepted moves only. Denied bids are shown separately.
- **Highest and lowest round:** finished gameweeks only.

## Rounds tab

- **Points per round** extends one point further than the last finished gameweek while a round is live, labelled "GW_ live" — the highest/lowest round labels on the chart still only ever point at a finished round, same as the Records table.
- **Every round** shades each score from red through orange and yellow to green, on the same scale across every round and manager (not reset per row), so a shade means the same thing anywhere in the table — on top of the existing ▲/▼ markers for the top and lowest score of each round.
- The **Records** table no longer shows "Closest round" (everything else — highest/lowest round, biggest winning margin, longest winning streak — is unchanged).
- **Biggest single-player rounds** sits under "Rounds won and records", and **The bench** (Points left on the bench, Biggest bench misses) has its own heading below it. They used to be on the Squads page; they're season records, so they live here with the other records, and Squads keeps only the squad views.

## Transactions tab


- **All moves** can be filtered by team, type (free agent/waiver), result (accepted/denied, shown in green/red), gameweek and player name (matches either the player brought in or let go). It shows 12 rows at a time with a "Show all" button; changing a filter goes back to 12 rows of the new, filtered list. There's no Net/points column here — see the Players tab for scoring.
- **Moves per gameweek** (the heat map) lists teams by current league standing, not by the order they were added to the league.

## Live round tab

The page keeps itself fresh: each update also writes a tiny `version.json`, which the page checks every minute and whenever it comes back to the screen. Opening or returning to the app reloads it if newer data exists. While you're looking at it, a "New data · Tap to refresh" button appears instead, so nothing reloads under your finger. Without this, an installed app on a phone can resume from the background showing data hours old.

Everyone's lineup for the current (or just-finished) gameweek, without needing to open the official app. Move between managers with the ‹ › arrows around the manager's name (shown with their live score; a long name shrinks to fit on one line, and only on the narrowest phones splits in two where a new word starts, never mid-word), a swipe left or right on the pitch, or the dots below, to see a visual pitch view of their squad — starting XI grouped by position (keeper at the top, then defenders, midfielders and forwards), bench below — with each player's points for the round and a badge for the captain (C) and vice-captain (V). Players who haven't played this round yet (0 minutes) are faded, so the ones who have stand out. The pitch's top-left corner shows the round score and the top-right corner how many of the starting XI have played so far (e.g. "7/11"). On the bench, the keeper stays first, and anyone whose match is over with 0 minutes moves to the back, since they can no longer come on as a substitute. A line never splits across rows, even a back five or a five-man midfield. Tap a player to see where their points come from: FPL's own breakdown as a receipt, one line per scoring item (e.g. Minutes played 66' +2, Clean sheet +4, Defensive contribution 10 +2, Yellow card −1) and a total, with a provisional bonus from live BPS on its own line marked "provisional". The lines always add up to the points shown; the player's BPS is underneath. Swipe left (or tap **Live stats**) for a second page with the match score and clock, the player's BPS and where it ranks in his match (the top three get bonus), his DEFCON progress towards 10 (defenders) or 12 (midfielders and forwards) with its parts, and a grid of minutes, goals, assists, xG, xA, clean sheet, goals conceded, xGC, saves and any cards. The fuller stats are only included for players who have played in the round.

**Matches** lists every Premier League match in the gameweek, grouped by day, in the style of a livescore app. Each row shows the status (FT, the match minute with a blinking tick such as 59', or the kick-off time), the score and the goal scorers; an own goal appears under the team it counted for, marked "(OG)". Tap a match to see each side's players who got minutes in it: minutes, goals, assists, clean sheet, DEFCON, bonus (the coloured boxes) and points, with yellow and red cards beside the name. A coloured dot shows which manager in the league owns the player. Stats are per match, so a double gameweek shows each match separately. The live minute comes from the classic FPL feed (the draft feed's match clock is always 0). It's a snapshot from the last update, so the page counts it on by itself, holding at 45+ until the next update confirms the second half and at 90+ after that. If the feed has no clock, it's estimated from the kick-off time.

Each match pop-up also shows every player's **BPS** for that match, and the bonus column (provisional ones striped) can be sorted like the rest.

Every Premier League player's points and extra stats (minutes, goals, assists, clean sheets, defensive contribution, BPS, bonus) for the round are under **Players → This round** (next to the season list, so the Live page stays to lineups and matches), highest first — filter by owner (including "Free agent"), club or position, or click a column to sort. Shows the top 20 by default; "Show all" expands to every player, and changing a filter collapses it back to 20.

On the pitch and bench, each player card shows how their real match went: **white** started it, **yellow** came on as a substitute (with the minute he came on, e.g. "↑ 70'", worked out from his minutes since FPL doesn't publish substitution times, so stoppage time can make it a minute or two off), **red** didn't play (0 minutes and their match is over), and **faded** still to play (the match hasn't started, or it's on and he hasn't come on yet; FPL doesn't say who is on the real bench). A player whose match is on right now has a green **● 58'** pill on its own line at the bottom of the card, with the match clock (blinking dot; "LIVE" until the clock starts), whether or not he has come on yet. His stats or, for a substitute, the minute he came on go on the line below, so nothing is cut off (his card is a line taller while the match is on). It sits clear of his name and goes at full time (FPL marks a match finished a few minutes after the whistle). A small legend sits under the bench (the live pill is listed simply as "Live").

Under the name, each card shows the club's fixture for the round, written the football way with the home team first and the player's own club in bold: "BRE v **ARS**" means Arsenal are away at Brentford, "**LIV** v SUN" means Liverpool are at home. A double gameweek lists both fixtures; a club with no match this round just shows its name.

An owned player has an **On pitch** or **Bench** label next to their name, from the manager's lineup after automatic substitutions. A bench player's points are greyed out, since they don't count towards the manager's score. Free agents have no label. A "Pitch and bench" filter narrows the table to either group.
In a match pop-up, an owned player who is on their manager's bench gets a small **Bench** label under their name.

This updates whenever `update.py` runs (a few times a day on the included schedule), not in real time.

## Team info tab (Squads)

**Squad fixtures** comes first. A small table compares how many of each manager's 15 players have an easy fixture (FPL difficulty 1–2) in each of the next five gameweeks; more is better, and darker green means more. Tap a team in that table, or use the ‹ › arrows or a swipe, to see its squad below. Players are grouped by position, each with five small squares for his next opponents, coloured like the Fixtures tab, with H/A and ★ when his club is the stronger side. Each name also shows his club and average difficulty ("avg 3.2", lower is easier) and any injury, doubt or suspension. The chosen team is remembered on your device.

Move between managers with the ‹ › arrows around the name, a swipe on the table, or the dots below, to see their table of every player who scored a positive total while in that manager's starting XI, with columns for starts, points and average points per start — click a column header to sort by it (click again to reverse). Starts and points include the live gameweek while a round is in progress, same as the Standings total. Sorted by points by default; the top 5 show directly and the rest show under "Show N more players". A player who was traded mid-season appears under both teams, with the points they scored for each. A green "Squad" label next to a name means that player is still on the manager's squad, including the bench — not just the ones who started the round they scored in.

(On the Table › Rounds page.) **Biggest bench misses** and **Biggest single-player rounds** are each one row per player (name, club/manager, gameweek, points) — scrolls sideways rather than wrapping a long name onto a second line. **Biggest single-player rounds** also includes the live round in progress (labelled "GW_ live"), ranked alongside finished rounds, not just appended at the end — it just isn't eligible to be the season's single best round until the round finishes, same as every other finished-rounds-only record. **Points left on the bench**, **Biggest bench misses** and the Standings' "Bench pts" column count the live round too (provisionally, since a bench player whose match is still to come can yet be auto-subbed in), labelled "live"; a live bench score shows as "+N live" under a team's bar.

## All players tab

**Tap a player's name** (marked ›) to see their season match by match, newest first: gameweek, opponent (H/A), the result from their club's point of view (W/D/L with the score; "Live" for a match in progress), minutes, goals, assists, clean sheet, defensive contributions (DEFCON), bonus and points. Matches they didn't get on the pitch for show "Didn't play". Season totals sit at the top, with the owner (or "Free agent") and any injury news. Per-match figures come from each gameweek's live data, so they add up to FPL's season total; a double gameweek is split into its two matches. Goalkeepers get a Saves column in place of DEFCON (keepers don't earn defensive-contribution points).

The same pop-up opens from any player name with a dotted underline, anywhere on the site: the Live round tables and match pop-ups, Team info, Transactions (moves) and the Fixtures club squads. On the Live round pitch, tap a player and then "Season match by match ›". Opened from inside another pop-up, it has a "‹ Back" button that returns to where you were.

**Squad by overall rank bracket** is a pivot table above the main list: how many players on each manager's current squad (15 players, including the bench) rank in each bracket of the *entire* Premier League player pool, sorted by season total points (1st–10th highest scorer, 11th–20th, ... down to the bottom of the list). Darker cells mean more players. A bracket like "1–10" is the 10 highest scorers across all players, not players who scored 1 to 10 points — sort the table below by Total points to see the full ranking and check who's in which bracket. On a computer, hover over a number to see which players those are (with their overall rank and points); on a phone, tap it (or click it on a computer) for a pop-up listing them, where each name opens that player's season.

Every Premier League player, not just the ones on a roster in this league — filter by owner (including "Free agent"), position or club, or search by name, and click a column header to sort (click again to reverse). Columns:

- **Draft rank** — the pick number from this league's original season draft (e.g. "Pick 23"). A player never drafted (picked up later, or never owned at all) shows "–".
- **Owner** — whoever currently holds the player, which can differ from who drafted them if they moved by waiver or trade. Unowned players are shown as a green "Free agent" pill.
- **Total points** / **Avg points** — the player's actual Premier League season total and per-game average, regardless of whether their fantasy owner ever started them.
- **BPS** — the player's season total in FPL's bonus point system (the score each match's 3/2/1 bonus is decided by).
- **Bonus** — season bonus points earned. While a round is live it includes provisional bonus, marked "(+N live)".

The table shows the full Premier League player pool by default — untick "Include players never owned this season" (under Filters) to narrow it to players who are or have been owned in this league this season (drafted, waivered or traded at some point).

## Fixtures tab

Every Premier League team's next five fixtures (real match fixtures, nothing to do with this draft league), coloured by that team's own FPL difficulty rating (FDR): 1 (easiest, dark green) through 5 (hardest, dark red). A ★ marks a fixture where the team is the stronger side, comparing both teams' home/away strength ratings for that specific match — not just this team's own difficulty colour, which only reflects the opponent's strength from this team's point of view. Columns are named after their gameweek (GW13, GW14, …), and each fixture shows its date and kick-off time in your own time zone, e.g. "Wed 2 Dec · 20:30". A column that mixes gameweeks, in a double or blank week, stays "Fixture N". Hover a fixture for the venue and difficulty too.

Teams are ranked by **Avg FDR**, the average difficulty of their next fixtures, easiest first — click "Avg FDR" or "Team" to re-sort. Untick one of the five "Fixture" checkboxes to leave that round out of the ranking (and the table); at least one must stay ticked. The dropdown above narrows the table to just the 5 teams with the easiest or hardest run of fixtures.

**Tap a team** to see its whole squad in a pop-up, sorted by season points: position, who owns each player in the league (a coloured dot, or "FA" for a free agent), points, minutes, goals, assists, clean sheets, defensive contributions (DEFCON), bonus and FPL form, plus an injury/doubt pill with the FPL news on hover. The team's next five fixtures sit at the top, the position buttons (All / GKP / DEF / MID / FWD) filter the list (GKP adds a Saves column), and any column header re-sorts it. Players who haven't played a minute this season are hidden behind a "Show N players with 0 minutes" button. Totals are FPL's own season figures, so they include the live round.

This data comes from the classic (non-draft) FPL API, fetched best-effort: if it's briefly unreachable on an update run, the tab just keeps showing whatever was cached last time rather than breaking the rest of the update.

## Weekly digest email

`send_digest.py` can email the league a recap after each gameweek finishes — top scorer, wooden spoon, biggest bench blunder, climber/faller of the week, the "Table of Justice" (standings re-ranked as if bench points counted), and the current standings. The wording is picked each week from a bank of hand-written variants in a deliberately salty British/Scandinavian tone, so it doesn't read identically every time.

It's off by default. To turn it on:

1. Preview it first: `python3 send_digest.py --dry-run` renders the current gameweek to `digest_preview.html` without sending anything or touching any state — open it in a browser and check the tone lands before anyone else sees it.
2. Generate a Gmail "app password": Google Account → Security → App passwords (needs 2-Step Verification turned on). This is not your normal Gmail password.
3. In the repo's Settings → Secrets and variables → Actions, add three repository secrets: `GMAIL_USER` (the sending Gmail address), `GMAIL_APP_PASSWORD` (the app password from step 2), and `DIGEST_RECIPIENTS` (a comma-separated list of every recipient's email address). Keep these as secrets, never in a committed file — this repository is public.
4. Set `"digest_enabled": true` in `config.json` and push.

From then on, the scheduled workflow sends the digest automatically the first time it sees a finished gameweek it hasn't sent yet (tracked in `.digest_state.json`), so a gameweek is only emailed once no matter how many times the workflow runs that day.

## Match notifications

Banter push notifications to everyone who turns them on, during each gameweek. They cover:

- a goal or an assist by any player owned in the league; a goal from a manager's bench gets a crueller line
- a red card for an owned player
- a manager "on fire" (+15 points within about half an hour)
- a new leader in the live round
- confirmed bonus points in a finished match
- the final scores once the gameweek is over

The lines are cheeky and picked from a bank of variants, like the digest email. `notify.py` runs after each rebuild on `main`. It compares the new data with what it saw last time (`data/notify_state.json`, committed with the data) and sends through [OneSignal](https://onesignal.com). Busy moments are capped at 5 notifications per update, and the rest are rolled into one. Notifications arrive within one update cycle of FPL's own data (roughly 5–8 minutes), not instantly.

To receive them, tap the 🔔 next to "Light / dark". On iPhone/iPad this only works in the installed app (Share → Add to Home Screen, iOS 16.4 or later); Safari in a tab explains that. The bell only appears once notifications are switched on.

**One-time setup:**
1. Create a free OneSignal account and a **Web** app for `https://kartvigsen.github.io`. Use the custom code / typical site setup; the page already has the code.
2. Put the **App ID** in `config.json` as `"onesignal_app_id"` and set `"notifications_enabled": true`. The App ID is public by design.
3. Add the **REST API key** as a repository secret named `ONESIGNAL_API_KEY` (Settings → Secrets and variables → Actions). Never put it in this repository.
4. Check it: Actions → Update dashboard → Run workflow, with "Also send one test push notification" ticked.

Until then the bell is hidden, and the notifier only records what it has seen, so switching on never replays old news. `python3 notify.py --dry-run` prints what it would send without changing anything.

## New season

Draft leagues get a new ID each season. Change `league_id` in `config.json` and run `python3 update.py`. The next update automatically detects that the league changed (or that the cache predates this check) and re-downloads everything, so last season's cached "finished" gameweeks can't leak into the new season's numbers. You can still move or delete `data/raw/` yourself if you want to keep the old season's raw files elsewhere.

## Page layout

Every page is made of sections, each with a heading and a small blue bar beside it (for example Live: Team lineups, Matches; Players → This round: Every player, GW15; Transactions: Moves). A section with a single card puts its name in the heading only; a section with several cards (Round scores, Rounds won and records, The bench, Moves) keeps a title on each card. Headings never just repeat the name of the tab they're on.

## Navigation

On a phone the page itself never scrolls: the content scrolls inside the app, under the bar. In an iPhone home-screen app, scrolling the whole page could leave the bar stuck partway up the screen until the app was restarted. The home-screen app always fills the whole screen, but iOS sometimes lays the page out shorter (by the status bar's height) and corrects it later without telling the page, so the app sizes itself to the screen's own height and places the bar and pop-ups from the top edge rather than from a bottom that can move. The About pop-up (ⓘ) ends with a small "Screen:" line with the sizes behind this, for when a phone lays the app out differently. The one thing given up is tapping the iPhone's status bar to jump to the top; tapping the section you're in does that instead. On a phone the page has a bar at the bottom with five sections, within thumb reach: **Table** (Standings and Rounds), **Live** (Live round), **Squads** (Team info and Transactions), **Fixtures** and **Players** (Season: All players; This round: every player's score in the current round). A section with two pages switches between them with a two-way control at the top. On a computer or tablet (720px and wider) the five sections are tabs in a bar along the top instead, right under the header, and it stays in view as you scroll. Every page keeps its own link (`#overview`, `#rounds`, `#players`, `#transactions`, `#liveround`, `#fixtures`, `#allplayers`, `#roundplayers`), so old links and bookmarks still work. The page opens on Table.

**Table** leads with the league table, sized to fit a phone: rank, team and manager, this round's points, total points and the gap to the leader. Tap a team for the rest of its season (average, rounds won, best and worst round, moves, bench points). Under the table are the two highlights "Most rounds won" and "Highest round"; the full records are under Rounds. The header is a slim banner with the league name, the update time and a light/dark button.

## Look

The page uses a "Matchday" look inspired by the official FPL app's colours: a gradient header banner, a deep purple tab bar with a bright green underline, rounded cards, the league leader's row highlighted, and a striped pitch with name plates. It works in light and dark mode (the ◐ button). The Outfit font is self-hosted in `docs/fonts/` (SIL Open Font License, see `OFL.txt`), so no outside font service is contacted. No Premier League logos, kits or branding are used. The styles sit at the end of the `<style>` block in `docs/index.html`, under `data-skin="matchday"`, layered over the base styles.

## Player pop-up: next matches

Every player's pop-up (tap his name anywhere) starts with **Next matches**: his club's next five games, each with the gameweek, the opponent and H/A coloured by FPL difficulty (★ when his club is the stronger side), and the day and kick-off time. Games he'll miss through injury or suspension are marked as on Squad fixtures. Below it come his season totals and every match so far.

## Injuries and suspensions

FPL's news often gives a return date ("Hamstring injury - Expected back 20 Dec", "Suspended until 5 Dec"). The dashboard reads it (the year is worked out from when the news was posted, so a December note saying "1 Feb" means next February) and marks the fixtures a player will miss on **Squad fixtures** and in the player pop-up: the square turns grey with stripes, the opponent is crossed out and a red "OUT" (or ✕) replaces H/A. FPL's date is the first day he can play again, so a match on that day isn't marked. With no date ("Unknown return date") his next fixture is marked out and the later ones get a "?"; a doubtful player's next fixture gets an amber outline. Tap the player's name for the details: his pop-up opens with a box giving the reason and return date ("Injured · back 20 Dec", "Injured · return date unknown" or "75% chance of playing") and FPL's news; the "Next matches" strip below it marks the ones he'll miss. Hover or long-press a square for the news too.

## Finished matches and who can be signed

In the Live round's **Matches** list, a finished match has a purple "FT" badge and a purple score box, with the winner in bold and the loser in grey, so the three states read at a glance: grey dash for upcoming, green for live, purple for done.

In **All players**, a player nobody owns gets a tag after his name: green **Free** for a free agent you can pick up straight away, amber **Waivers** for one dropped since the last deadline, who can only be claimed through waivers until they're processed (from FPL Draft's own player status). On a computer the Owner column says "Free agent" or "On waivers".

## Charts

On the Table page, **Gap to the leader** shows how many points each team was behind first place after every round (the leader sits on the 0 line at the top), which shows the race far more clearly than four nearly parallel running totals; the exact totals are under "View as table". (A "Position in the league" chart used to sit beside it; its crossing lines were hard to read on a phone, and this chart already shows who leads and the order.) Each line is labelled where it ends with the team's short name (LOS, FCB, SZO, KAR; hover for the full name), spaced apart with a thin connecting line when lines finish close together, so there's no legend to match colours against. Tap a team's short name to pick out its line (the others fade, and the other teams' record labels hide); tap it again to show all.

At the bottom of Table → Standings, **Points by position** is one table for the whole league with each team's season points from players in its starting XI, split into goalkeepers (GK), defenders (DEF), midfielders (MID) and forwards (FWD), plus the total. The live round is included, and the four add up to the team's points in the standings (bench points don't count). Under each number is its share of the team's total. Each position column is shaded by how the teams compare: the stronger the green, the more points that team has from that position, and the best in each column is in bold.

## Phones

On a phone (600px wide or less) every table fits the screen: each keeps its most important columns and folds the rest into a small grey line under the name. For example, All players shows Player, Pts, BPS and Avg with club, position and owner underneath (BPS sits next to the points on every screen: a high BPS with modest points hints at a player doing more than his points show), and the live round table shows Player, Pts, Min and BPS with club, owner, goals, assists, clean sheet, DEFCON and bonus underneath. Tables with hidden columns get a "Sort" menu so you can still sort by any column. Columns named after managers show the coloured dot and a short name (e.g. LOS); the full name shows on hover. Fixtures puts the date in the column header and shows each match's day and kick-off time above the opponent. Moves per gameweek grows a column every round, so on a phone it scrolls sideways with the team column pinned, opening on the latest rounds. Filters, buttons and checkbox rows are at least 44px tall, filter text is 16px (so iPhones don't zoom in), and text is at least 11px. On a computer the tables show every column as before.

In "Every player" for the current round (Players → This round), players owned by a manager in the league have a green row.

## App icon

The home-screen icon is a bright green trophy on dark purple, matching the app's colours; the name under it is "FPL Draft". The source is `docs/icons/icon.svg`; the PNG sizes (192, 512, their maskable versions for Android's round icons, the 180px Apple touch icon) and `favicon.ico` (16, 32, 48 px) are rendered from it. It's drawn from scratch, with no Premier League logos. An icon already on a home screen may not change by itself: on iPhone, remove the app from the home screen and add it again from Safari; on Android it usually updates within a day.

## About

The **ⓘ** button in the header, next to light/dark, opens an About pop-up: when the data was last updated and how often it updates, where it comes from (the unofficial FPL Draft API), the **Data checks** (a green "✓ All passed" or red "Please review", with the full comparison under "Show the comparison"), and **How the numbers work** (provisional bonus, round scores, what counts for records). It replaces the footer that used to sit at the bottom of every page.

## No zoom

Zooming is switched off on every page: the layout is built for the screen, and accidental zooms were confusing. The viewport tag blocks pinch and double-tap zoom on Android; iPhones ignore that tag for pinches, so the page also cancels iOS pinch gestures and two-finger moves (double-tap zoom is stopped by the page's touch settings, so quick repeated taps on buttons still work). Search boxes and dropdowns use 16px text so an iPhone never zooms in when you tap one. (This goes against the usual accessibility advice to allow pinch-zoom; it was a deliberate choice for this app.)

## Filters

Tables you can filter (Every player under Players → This round, All moves on Transactions, Every Premier League player, Next fixtures) have one row above them: a search box where it makes sense, and a **Filters** button. Tap Filters to open a panel with the dropdowns (Owner, Club, Position, ...), "Sort by" and any options such as "Include players never owned this season" or the rounds included in the Fixtures ranking; tap it again to close it. Each active filter shows below the row as a chip ("Free agent ✕"); tap one to remove that filter, or "Clear all". The button shows how many filters are on (Filters ②), so a filtered list is never mistaken for the full one.

## Switching between managers

Wherever you see one manager at a time (Live round lineups, Squad fixtures, Scorers by team), the manager's name sits as a header between ‹ and › arrows, with a coloured dot per manager below it. Tap an arrow, swipe left or right on the view below, or use the arrow keys to go to the next or previous manager (it wraps round from the last to the first); tap a dot to jump straight to that manager. On Live round the header also shows the manager's live score. Squad fixtures remembers your last choice.

## Sorting

Every table on the page can be sorted: click (or tap) any column header to sort by it, and click again to reverse. Numbers sort high-to-low first and text A–Z first, and empty cells ("–") always go last. Lists with filters or a "Show all" limit (All moves, All players, the live round's players, Team info, Fixtures, a club's squad) sort the whole list, not just the rows on screen. In Fixtures, each "Fixture N" column sorts by that fixture's difficulty.

## Limits

- The FPL Draft API is unofficial and can change without notice. Raw downloads are kept in `data/raw/` so nothing is lost if it does. The Fixtures tab also depends on the classic (non-draft) FPL API for real-world fixtures and team strength — same caveat, and it's fetched best-effort so a hiccup there won't break the rest of an update.
- Trades between managers are not included yet.
- Demo data is in `docs/data.js` until you run the first update. Regenerate it with `python3 tests/make_demo.py`.

## Tests

```
python3 -m unittest discover -s tests -v
```

The tests use invented data and check the scoring, records and caching logic. They do not call the real API. `test_frontend.py` and `test_workflow.py` are string-level smoke checks on `docs/index.html` and the GitHub Actions workflow (no JS runner or YAML parser is used, to keep this a stdlib-only project) — they guard the markup and schedule described above, and are not a substitute for opening the page in a browser.
