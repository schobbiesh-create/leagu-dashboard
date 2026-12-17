# Fantasy Football League History Dashboard (ESPN, Sleeper, Yahoo)

This free tool pulls every season of your fantasy football league and builds one interactive `dashboard.html` file, like the paid tools do. It works with **ESPN**, **Sleeper** and **Yahoo** leagues. It needs only Python, with nothing else to install.

Pick the section for your site, do its one-time setup, then run its script. Every site produces the same dashboard.

| Site | Script | What you need |
|---|---|---|
| ESPN | `espn_ff.py` | League ID, plus two login cookies if the league is private |
| Sleeper | `sleeper_ff.py` | Just your league ID (Sleeper's data is public, no login) |
| Yahoo | `yahoo_ff.py` | League ID, a free Yahoo developer app, Yahoo's API approval, and a one-time sign-in. **Personal use only** (see 2c) |

## 1. Install Python (all sites)

Install **Python 3.8 or newer**. To check whether you have it, open a terminal (Windows: click the folder's address bar in File Explorer, type `cmd`, press Enter) and run `python --version` (Mac: `python3 --version`).

- **Windows:** python.org now gives you the **Python Install Manager**. It has no "Add to PATH" checkbox. Run it, click **Install Python**, and answer `y` to the questions it asks in the black window. Then open a **new** Command Prompt. A work computer may block this because it needs admin rights. A personal computer is easier.
- **Mac:** install from python.org and use `python3` wherever this guide says `python`.

Always run the script by typing `python <script>.py` in the Command Prompt. Typing just the file name opens it in a window that closes as soon as it finishes, so you'd miss any error.

## 2a. ESPN setup

1. **Find your league ID.** Open your league on ESPN and look at the URL, for example `...fantasy.espn.com/football/league?leagueId=123456`. The number is your league ID.
2. **Get your two ESPN cookies.** These let the script see your private league as you.
   - Log in at espn.com in Chrome, Edge or Firefox and open your league.
   - Press **F12** to open Developer Tools.
   - Chrome or Edge: go to **Application → Cookies → https://fantasy.espn.com**. Firefox: go to **Storage → Cookies**.
   - Copy the value of **`espn_s2`**, a long string.
   - Copy the value of **`SWID`**, which looks like `{ABCD1234-....}`. Keep the curly braces.
3. Copy `config.example.json` to **`config.json`** and paste in your league ID and both cookie values.
4. Run `python espn_ff.py`.

> ⚠️ `config.json` holds your ESPN login cookies. **Never share it**, paste it in a chat, or upload it to GitHub. The cookies stay valid for about a year. If the script says access was refused, grab fresh ones.

ESPN history starts at 2018, because ESPN's older seasons use a different system.

## 2b. Sleeper setup

1. **Find your league ID.** On sleeper.com, open your league and look at the URL: `sleeper.com/leagues/1048572840239847424/...`. The long number is the league ID. In the phone app it's under the league's **Settings → General → League ID**. Use this season's league. The script follows Sleeper's links back to every earlier season.
2. Copy `config.sleeper.example.json` to **`config.json`** and paste in the league ID.
3. Run `python sleeper_ff.py`.

There are no cookies or passwords. Sleeper's data is public and read-only.

## 2c. Yahoo setup

1. **Find your league ID.** Open your league on Yahoo and look at the URL: `football.fantasysports.yahoo.com/f1/123456`. The number is the league ID. Use this season's league. Earlier seasons are found automatically.
2. **Create a free Yahoo developer app** (one time):
   - Go to **developer.yahoo.com/apps/create** and sign in with the Yahoo account you use for fantasy.
   - Application name: anything, such as `League Dashboard`. Application type: **Installed Application** if offered, otherwise **Web Application**.
   - Redirect URI: `https://localhost:8080`.
   - Under API Permissions, check **Fantasy Sports** and choose **Read**.
   - Create the app, then copy the **Client ID** and **Client Secret**.
3. Copy `config.yahoo.example.json` to **`config.json`** and paste in the league ID, Client ID and Client Secret. If you entered a different redirect URI in the form, put the same one in `redirect_uri`.
4. Run `python yahoo_ff.py`. The first time, a browser opens and asks you to allow access. After you click **Agree**, the browser goes to a `localhost` page that won't load. That's expected. Copy the **whole address** from the address bar and paste it into the Command Prompt window. The script saves your sign-in in `yahoo_token.json` and won't ask again.
5. If Yahoo refuses access even though you're in the league, Yahoo may want you to request API access at **sports.yahoo.com/developer/access**. Say it's for personal, single-league use. After it's approved, run `python yahoo_ff.py --signin`.

> ⚠️ `config.json` (your Client Secret) and `yahoo_token.json` (your sign-in) are private. **Never share them**, paste them in a chat, or upload them to GitHub. If one leaks, reset the Client Secret at developer.yahoo.com, delete `yahoo_token.json`, and check whether your agreement with Yahoo says you must tell them (one version requires notice within 48 hours).

**Yahoo's rules.** Yahoo approves API access with an agreement. Read your own copy, because the terms can differ. A personal-use agreement typically means:
- **Only your own leagues, and only for you.** The Yahoo dashboard is not shareable: don't email it, post it in a group chat, upload it to GitHub Pages, or paste its data into an AI chat. Ask Yahoo in writing first if you want to share it.
- **No saved copies of Yahoo's data.** The script keeps nothing in a cache folder (it deletes the old `yahoo_cache` folder if it finds one), so every run downloads again. It also skips `dashboard_data.json` for Yahoo.
- **A credit line.** The dashboard's footer shows the Yahoo Fantasy logo and "Fantasy data provided by Yahoo Fantasy" with a link to Yahoo Fantasy. Leave it in.
- **No commercial use**, read-only access, and no extra developer accounts.
- **If the agreement ends**, delete everything within 10 business days: run `python yahoo_ff.py --delete-yahoo-data`, then delete `config.json` and any copies of the dashboard.

## 3. Running it

The first run downloads every season, which takes a few minutes (Yahoo can take 10 or more, because it fetches each team's lineup every week). For ESPN and Sleeper, downloads are saved in a cache folder, so later runs only re-download the current season. Yahoo downloads everything each run, because Yahoo's terms don't allow saving its data.

When it's done, open **`dashboard.html`** in your browser (Yahoo: **`yahoo_dashboard.html`**).

Useful options (ESPN and Sleeper; Yahoo supports `--start`, `--end`, `--signin` and `--delete-yahoo-data`):

| Command | What it does |
|---|---|
| `python espn_ff.py --start 2020` | Only include 2020 and later |
| `python espn_ff.py --refresh` | Re-download finished seasons too |
| `python espn_ff.py --offline` | Rebuild the dashboard from saved data, with no internet needed |
| `python yahoo_ff.py --signin` | Yahoo only: forget the saved sign-in and sign in again |
| `python yahoo_ff.py --delete-yahoo-data` | Yahoo only: delete the saved sign-in, the Yahoo dashboard and any old cache |

## 4. Share with your league (ESPN and Sleeper)

> **Yahoo leagues:** skip this section. Yahoo's personal-use terms don't allow sharing the dashboard. Keep `yahoo_dashboard.html` on your own computer.

`dashboard.html` is one self-contained file with **no cookies, tokens or login info** in it, so you can safely:
- email it or drop it in a group chat or Google Drive, or
- host it for free on GitHub Pages to get a link (see below).

**GitHub Pages, step by step:**
1. Sign up at github.com. Your username will be part of the link.
2. Click **+** (top right) → **New repository**. Name it, for example `league-dashboard`, choose **Public** (free Pages needs a public repository), check **Add a README file**, and click **Create repository**.
3. On the repository page, click the **+** button next to the green **Code** button → **Upload files**. Drag in **only `dashboard.html`**, then click **Commit changes**.
4. Go to **Settings → Pages**. Set Source to **Deploy from a branch**, Branch to **main** and **/ (root)**, then **Save**.
5. After a minute or two, your dashboard is at `https://<username>.github.io/<repository>/dashboard.html`. The link without `dashboard.html` shows the README, not the dashboard.

To update it, re-run the script and upload the new `dashboard.html` the same way. It replaces the old one.

### Optional: update automatically every Tuesday (ESPN and Sleeper)

GitHub Actions can run the script for you for free, every Tuesday at 8 AM Eastern from September through January, so your computer doesn't need to be on. Yahoo stays manual because it needs a browser sign-in.

1. Upload `espn_ff.py` and `dashboard_template.html` to the same repository as `dashboard.html`. For Sleeper, also upload `sleeper_ff.py`. Never upload `config.json` or a cache folder.
2. In the repository, go to **Settings → Secrets and variables → Actions → New repository secret** and add:
   - ESPN: `ESPN_LEAGUE_ID`, `ESPN_S2` and `ESPN_SWID` (the values from config.json, without the quote marks)
   - Sleeper: `SLEEPER_LEAGUE_ID`
3. Click **+ → Create new file**, name it `.github/workflows/update-dashboard.yml`, paste in the contents of `github_actions_espn.yml` or `github_actions_sleeper.yml`, and commit.
4. Go to **Actions → Update dashboard → Run workflow** to test it. A green check means it worked.

When your ESPN cookies expire, the run fails and GitHub emails you. Update the two cookie Secrets when that happens. GitHub pauses schedules after 60 days without repository activity, so each September you may need to click **Enable workflow** under Actions.

### Optional: add your league podcast

If your league has a podcast, the dashboard can show a **Podcast** tab with a built-in player, so people can listen without leaving the page. Episodes can be on SoundCloud, Google Drive, or any direct `.mp3` link, and Google Drive videos work too.

1. Copy `podcasts.example.json` to `podcasts.json` in the same folder as the script, and fill in one entry per episode. Each episode needs a `title` and at least one link: `soundcloud` (the episode's page link from the address bar), `drive` (the Google Drive **Share** link), or `audio` (a direct audio file link). `date`, `season` and `notes` are optional. For a video (say, a Cameo), add `"video": true` and the player shows it full width. Leave a field as `""` if you don't have it.
2. Google Drive files must be shared as **Anyone with the link → Viewer**, or listeners will see a sign-in screen. SoundCloud tracks must be public, or use the track's private share link.
3. Optional: set `"show"` to your SoundCloud profile or playlist link. It adds an "Open the show" button, and the player shows the whole playlist until someone picks an episode.
4. Re-run the script. It prints `Podcast: N episode(s) added.` If `podcasts.json` is missing, there's simply no Podcast tab. If it has a typo, the script says so and builds the rest of the dashboard anyway.
5. If you use the GitHub auto-update, upload `podcasts.json` to the repository too (it holds only titles and public links, nothing secret). Then click **Actions → Update dashboard → Run workflow**, or wait for the next Tuesday run.

### Optional: looping video banner

Put a short, silent clip named `banner.mp4` (5–10 seconds, ideally under 5 MB) next to the script and re-run it. It plays on a loop behind the league name, dimmed so the text stays readable. Upload `banner.mp4` to the GitHub repository too, next to `dashboard.html`. Viewers who turn on "reduce motion" in their system settings see the plain header.

### Optional: add a league logo

Put a `logo.svg` file next to the script and re-run it. The logo shows in the header next to the league name, as the browser-tab icon, and (on computers) as a small logo in the tab bar once you scroll down. Click that small logo to jump back to the top. To use a different image for the tab, add `logo-icon.svg` too. With no logo file, the dashboard looks the same as before. If you use the GitHub auto-update, upload `logo.svg` to the repository too.

## What's in the dashboard

### Filters (anyone viewing the dashboard can use these)

A filter bar sits under the tabs and applies across the dashboard:

- **Seasons:** pick a range, such as 2021 to 2024, or a single season.
- **Games:** all games, regular season only, or playoffs only. With "Playoffs only", win % and PPG are playoff numbers, and season totals and streaks (which are regular-season stats) are hidden.
- **Managers:** everyone who has ever played, or only people in the league this season.
- **Reset** clears the filters. **Copy link to this view** copies a link that opens the same tab with the same filters, which is handy for settling arguments in the group chat.

Each tab also has its own filters:

- **Records:** pick one manager to see their personal records, filter the best player weeks by position (QB, RB, WR, TE, K, D/ST), and show the top 10, 25 or 50.
- **Head-to-Head:** pick any two managers for their rivalry log, average score and biggest win.
- **Seasons:** pick a season, then filter its matchups by week or manager.
- **Drafts:** pick one season or "All seasons shown" for a career draft report card and every pick ranked by value, then filter by manager and position.
- **Transactions:** pick one season or all of them, then filter by manager and type, or search by player or manager. The activity table adds up FAAB spent.

The season range and "current members only" filters apply to the Drafts and Transactions tabs too. The game type filter doesn't, since drafts and transactions aren't games.

Everything runs inside the one HTML file, so filters work the same when the file is emailed, opened locally, or hosted on GitHub Pages.

### Scores and news banner

A strip across the very top of the page scrolls live scores and the latest headlines. It shows NFL by default, and viewers can switch it to college football, NBA, college basketball, NHL or MLB (their pick is remembered on their device). Live games show in red and refresh every 30 seconds. Hover over the banner, or tap the pause button, to stop it scrolling, and click any score or headline to open it on ESPN.

The banner loads in each viewer's browser from ESPN's public scoreboard and news feeds, which need no sign-in. Nothing from your league, config or cookies is sent. If those feeds can't be reached, the banner simply hides and the rest of the dashboard works as normal. There's nothing to set up.

### Tabs

- **Overview:** champions, all-time standings, and headline records.
- **Records:** highest and lowest scores, highest-scoring matchups, blowouts, closest games, most points in a loss, best and worst seasons, win and losing streaks, top individual player weeks, and most points left on the bench.
- **Champions vs. pre-draft projection:** where ESPN projected each champion after the draft, and how their draft graded out.
- **Managers:** a final-finish-by-season chart (rankings over time) and career stats. Career stats include all-play win % and "luck" (actual wins vs. what your weekly scores deserved).
- **Head-to-Head:** an all-time matrix plus a rivalry game log for any two managers.
- **Seasons:** standings, a week-by-week standings chart, and every matchup.
- **Drafts:** a draft report card for each season or across all seasons, plus the full board with each pick's value vs. its slot.
- **Transactions:** every waiver, free-agent move and trade, searchable, for one season or all of them.
- **Podcast** (only if you add `podcasts.json`): every league podcast episode with a built-in player, filterable by season and searchable.

## How the numbers work

- Managers are tracked by their account on the site (ESPN member ID, Sleeper user ID or Yahoo manager ID), so a manager who renames their team every year still shows up as one person.
- **Draft grade** compares each drafted player's season points (using your league's scoring) to the average for players picked within about one round of that slot, totaled by team.
- Single-game records include regular-season and championship-bracket games. They skip consolation games and any playoff round that spans two weeks.
- ESPN's API is unofficial and can change. If something breaks after an ESPN update, the parsing code in `espn_ff.py` is commented and easy to adjust.

### Sleeper and Yahoo differences

- **No pre-draft projection.** Neither Sleeper nor Yahoo shares a draft-day projected finish, so the projection columns and the "Champions vs. pre-draft projection" table only appear for ESPN leagues. Draft grades work on all three.
- **Sleeper seeds and final places** are worked out from the standings and the playoff bracket, because Sleeper doesn't publish them. Leagues with custom seeding may see small differences.
- **Sleeper draft points** use Sleeper's season stats with your league's scoring settings. If Sleeper doesn't return those stats, the script falls back to the points a player scored while on a roster in your league.
- **Sleeper and Yahoo support is new** and has only been tested against sample data, not a real league yet. If you hit an error, save the terminal output and ask for a fix.

## Files

- `espn_ff.py`: ESPN downloader, plus the stats and dashboard code that all three scripts share
- `sleeper_ff.py`: Sleeper downloader (needs `espn_ff.py` in the same folder)
- `yahoo_ff.py`: Yahoo downloader (needs `espn_ff.py` in the same folder)
- `dashboard_template.html`: the dashboard design (the script fills in your data)
- `config.example.json`, `config.sleeper.example.json`, `config.yahoo.example.json`: copy the one for your site to `config.json` and fill it in
- `logo.svg` (optional): your league logo for the header and browser tab
- `podcasts.example.json`: copy to `podcasts.json` to add the optional Podcast tab (see above)
- `github_actions_espn.yml`, `github_actions_sleeper.yml`: optional weekly auto-update for GitHub (see above)
- `.gitignore`: keeps `config.json`, `yahoo_token.json`, the Yahoo dashboard and the download folders out of GitHub if you use git
- Created when you run it: `dashboard.html` (share this), `dashboard_data.json` (all computed data) and a `..._cache/` folder (saved downloads). Yahoo instead creates only `yahoo_dashboard.html` (for you only, don't share it) and `yahoo_token.json` (your saved sign-in, keep it private)
