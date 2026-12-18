#!/usr/bin/env python3
"""
ESPN Fantasy Football league history -> interactive dashboard.

(Sleeper and Yahoo leagues: use sleeper_ff.py or yahoo_ff.py instead. They
reuse the stats and dashboard code in this file, so keep it in the folder.)

Pulls every season of a (private) ESPN fantasy football league using your
espn_s2 and SWID cookies, caches the raw data locally, computes league
history stats, and writes a single self-contained dashboard.html you can
share with your league. The dashboard contains NO cookies.

Uses only the Python standard library (Python 3.8+). No installs needed.

Usage:
    python espn_ff.py --league 123456 --espn-s2 "AE..." --swid "{XXXX-...}"
    python espn_ff.py                      # if values are in config.json
    python espn_ff.py --refresh            # re-download cached seasons too
    python espn_ff.py --offline            # rebuild dashboard from cache only
"""
import argparse
import html as htmlmod
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = ("https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/"
        "{year}/segments/0/leagues/{league}")
POS = {1: "QB", 2: "RB", 3: "WR", 4: "TE", 5: "K", 16: "D/ST"}
BENCH_SLOTS = {20, 21}  # 20 = bench, 21 = IR
MIN_YEAR = 2018


# --------------------------------------------------------------------------
# Fetching
# --------------------------------------------------------------------------
class Espn:
    def __init__(self, league, espn_s2, swid, cache_dir, refresh=False,
                 offline=False, delay=0.35):
        self.league = str(league)
        self.cookie = ""
        if espn_s2 and swid:
            self.cookie = "espn_s2={}; SWID={}".format(espn_s2, swid)
        self.cache_dir = cache_dir
        self.refresh = refresh
        self.offline = offline
        self.delay = delay

    def _cache_path(self, year, key):
        d = os.path.join(self.cache_dir, self.league, str(year))
        os.makedirs(d, exist_ok=True)
        return os.path.join(d, key + ".json")

    def get(self, year, key, params, filt=None, use_cache=True):
        path = self._cache_path(year, key)
        if use_cache and os.path.exists(path) and (not self.refresh or self.offline):
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        if self.offline:
            return None
        url = BASE.format(year=year, league=self.league)
        url += "?" + urllib.parse.urlencode(params, doseq=True)
        headers = {
            "User-Agent": "Mozilla/5.0 (league-history-dashboard)",
            "Accept": "application/json",
        }
        if self.cookie:
            headers["Cookie"] = self.cookie
        if filt is not None:
            headers["x-fantasy-filter"] = json.dumps(filt)
        last_err = None
        for attempt in range(4):
            try:
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=30) as r:
                    data = json.loads(r.read().decode("utf-8"))
                time.sleep(self.delay)
                if isinstance(data, list):  # some endpoints wrap in a list
                    data = data[0] if data else {}
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(data, f)
                return data
            except urllib.error.HTTPError as e:
                if e.code in (401, 403):
                    sys.exit(
                        "\nESPN refused access ({}) for season {}. Your espn_s2 / SWID "
                        "cookies are missing, expired, or for a different account.\n"
                        "Grab fresh ones (see README) and try again.".format(e.code, year))
                if e.code == 404:
                    return None
                last_err = e
            except Exception as e:  # network hiccup
                last_err = e
            time.sleep(1.5 * (attempt + 1))
        print("  ! giving up on {} {}: {}".format(year, key, last_err))
        return None


def discover_seasons(api, start=None, end=None):
    now = datetime.now()
    guess = now.year if now.month >= 8 else now.year - 1
    years = set()
    status = api.get(guess, "status", {"view": ["mStatus", "mSettings"]},
                     use_cache=False) if not api.offline else None
    if status:
        years.add(guess)
        for y in (status.get("status") or {}).get("previousSeasons") or []:
            years.add(int(y))
    if api.offline:
        d = os.path.join(api.cache_dir, api.league)
        if os.path.isdir(d):
            years |= {int(x) for x in os.listdir(d) if x.isdigit()}
    if not years:
        years = set(range(start or MIN_YEAR, (end or guess) + 1))
    years = {y for y in years if y >= max(MIN_YEAR, start or MIN_YEAR)}
    if end:
        years = {y for y in years if y <= end}
    return sorted(years)


def fetch_season(api, year, current_season):
    """Download everything for one season. Completed seasons come from cache."""
    # In-progress seasons always refresh; finished ones are cached forever.
    live = (year == current_season)
    saved = api.refresh
    if live:
        api.refresh = True
    try:
        core = api.get(year, "core", {"view": [
            "mTeam", "mSettings", "mStatus", "mMatchupScore", "mDraftDetail"]})
        if not core:
            return None
        settings = core.get("settings") or {}
        status = core.get("status") or {}
        sched = settings.get("scheduleSettings") or {}
        mp_map = {int(k): v for k, v in (sched.get("matchupPeriods") or {}).items()}
        cur_mp = status.get("currentMatchupPeriod") or max(mp_map or [0])
        final_sp = status.get("finalScoringPeriod") or 17
        latest_sp = status.get("latestScoringPeriod") or final_sp

        boxes = {}
        for mp in sorted(mp_map):
            if mp > cur_mp:
                break
            for sp in mp_map[mp]:
                if sp > latest_sp:
                    continue
                print("    box scores week {}".format(sp), end="\r")
                boxes[sp] = api.get(
                    year, "box_{}".format(sp),
                    {"view": ["mMatchupScore", "mScoreboard"], "scoringPeriodId": sp},
                    {"schedule": {"filterMatchupPeriodIds": {"value": [mp]}}})
        txns = {}
        for sp in range(0, min(final_sp, latest_sp) + 1):
            print("    transactions period {}   ".format(sp), end="\r")
            txns[sp] = api.get(
                year, "txn_{}".format(sp),
                {"view": "mTransactions2", "scoringPeriodId": sp},
                {"transactions": {"filterType": {"value": [
                    "FREEAGENT", "WAIVER", "TRADE_ACCEPT"]}}})
        print(" " * 40, end="\r")

        # Season totals for every drafted / transacted player (league scoring).
        ids = set()
        for p in (core.get("draftDetail") or {}).get("picks") or []:
            if p.get("playerId"):
                ids.add(p["playerId"])
        for t in txns.values():
            for tx in (t or {}).get("transactions") or []:
                for it in tx.get("items") or []:
                    if it.get("playerId"):
                        ids.add(it["playerId"])
        ids = sorted(ids)
        players = []
        for i in range(0, len(ids), 50):
            chunk = ids[i:i + 50]
            data = api.get(
                year, "players_{}".format(i // 50),
                {"view": "kona_playercard"},
                {"players": {"filterIds": {"value": chunk},
                             "filterStatsForTopScoringPeriodIds": {
                                 "value": 17,
                                 "additionalValue": ["00{}".format(year), "10{}".format(year)]}}})
            players.extend((data or {}).get("players") or [])
        return {"core": core, "boxes": boxes, "txns": txns, "players": players}
    finally:
        api.refresh = saved


# --------------------------------------------------------------------------
# Normalising raw ESPN data
# --------------------------------------------------------------------------
def member_name(m):
    first = (m.get("firstName") or "").strip()
    last = (m.get("lastName") or "").strip()
    full = (first + " " + last).strip()
    return full or m.get("displayName") or m.get("id") or "Unknown"


def team_name(t):
    if t.get("name"):
        return t["name"].strip()
    return "{} {}".format(t.get("location", ""), t.get("nickname", "")).strip() or \
        "Team {}".format(t.get("id"))


def player_season_points(p, year):
    pl = p.get("player") or p
    for s in pl.get("stats") or []:
        if (s.get("seasonId") == year and s.get("statSourceId") == 0
                and s.get("statSplitTypeId") == 0 and s.get("scoringPeriodId", 0) == 0):
            return s.get("appliedTotal")
    return None


def normalise(year, raw, managers, is_current=False):
    core = raw["core"]
    settings = core.get("settings") or {}
    status = core.get("status") or {}
    sched = settings.get("scheduleSettings") or {}
    mp_map = {int(k): v for k, v in (sched.get("matchupPeriods") or {}).items()}
    reg_weeks = sched.get("matchupPeriodCount") or 0
    playoff_teams = sched.get("playoffTeamCount") or 0

    for m in core.get("members") or []:
        managers.setdefault(m["id"], {})
        managers[m["id"]]["name"] = member_name(m)  # later seasons overwrite

    team_mgr = {}
    teams = []
    for t in core.get("teams") or []:
        owners = t.get("owners") or ([t["primaryOwner"]] if t.get("primaryOwner") else [])
        primary = t.get("primaryOwner") or (owners[0] if owners else "team-{}".format(t["id"]))
        managers.setdefault(primary, {}).setdefault("name", "Team {}".format(t["id"]))
        team_mgr[t["id"]] = primary
        rec = ((t.get("record") or {}).get("overall")) or {}
        tc = t.get("transactionCounter") or {}
        teams.append({
            "teamId": t["id"], "name": team_name(t), "abbrev": t.get("abbrev", ""),
            "manager": primary, "coOwners": [o for o in owners if o != primary],
            "wins": rec.get("wins", 0), "losses": rec.get("losses", 0),
            "ties": rec.get("ties", 0),
            "pf": round(rec.get("pointsFor", 0) or 0, 2),
            "pa": round(rec.get("pointsAgainst", 0) or 0, 2),
            "seed": t.get("playoffSeed"),
            "finalRank": t.get("rankCalculatedFinal") or None,
            "projRank": t.get("draftDayProjectedRank") or None,
            "acquisitions": tc.get("acquisitions", 0), "drops": tc.get("drops", 0),
            "trades": tc.get("trades", 0),
        })

    # ---- matchups
    matchups = []
    for g in core.get("schedule") or []:
        if not g.get("away"):  # bye
            continue
        mp = g.get("matchupPeriodId")
        hp = g["home"].get("totalPoints") or 0
        ap = g["away"].get("totalPoints") or 0
        winner = g.get("winner", "UNDECIDED")
        if winner == "UNDECIDED":
            continue
        tier = g.get("playoffTierType") or "NONE"
        matchups.append({
            "week": mp, "home": g["home"]["teamId"], "away": g["away"]["teamId"],
            "homePts": round(hp, 2), "awayPts": round(ap, 2),
            "winner": {"HOME": "home", "AWAY": "away"}.get(winner, "tie"),
            "playoff": tier != "NONE" or (reg_weeks and mp > reg_weeks),
            "tier": tier,
            "multiWeek": len(mp_map.get(mp, [mp])) > 1,
        })

    # ---- season complete & champion
    final_mp = max(mp_map) if mp_map else 0
    finals_played = any(m["week"] == final_mp and m["tier"] == "WINNERS_BRACKET" for m in matchups)
    complete = bool(not is_current or finals_played)
    champ = None
    ranked = [t for t in teams if t["finalRank"] == 1]
    if ranked and complete:
        champ = ranked[0]["teamId"]
    elif complete:
        finals = [m for m in matchups if m["week"] == final_mp and m["tier"] == "WINNERS_BRACKET"]
        if len(finals) == 1:
            f = finals[0]
            champ = f["home"] if f["winner"] == "home" else f["away"]

    # ---- players: names, positions, season totals
    pinfo = {}
    for p in raw.get("players") or []:
        pl = p.get("player") or {}
        pid = p.get("id") or pl.get("id")
        pinfo[pid] = {"name": pl.get("fullName", "Player {}".format(pid)),
                      "pos": POS.get(pl.get("defaultPositionId"), "?"),
                      "pts": player_season_points(p, year)}

    # ---- box scores: individual player weeks and bench points
    player_games, bench, box_pts = [], [], defaultdict(float)
    for sp, data in sorted(raw.get("boxes", {}).items(), key=lambda kv: int(kv[0])):
        sp = int(sp)
        for g in (data or {}).get("schedule") or []:
            for side in ("home", "away"):
                s = g.get(side)
                if not s:
                    continue
                roster = (s.get("rosterForCurrentScoringPeriod") or {}).get("entries") or []
                bench_pts = 0.0
                for e in roster:
                    ppe = e.get("playerPoolEntry") or {}
                    pl = ppe.get("player") or {}
                    pts = ppe.get("appliedStatTotal")
                    if pts is None:
                        continue
                    pid = pl.get("id") or e.get("playerId")
                    name = pl.get("fullName", "Player {}".format(pid))
                    pos = POS.get(pl.get("defaultPositionId"), "?")
                    pinfo.setdefault(pid, {"name": name, "pos": pos, "pts": None})
                    starter = e.get("lineupSlotId") not in BENCH_SLOTS
                    if starter:
                        player_games.append({"week": sp, "teamId": s["teamId"], "playerId": pid,
                                             "player": name, "pos": pos, "pts": round(pts, 2)})
                        box_pts[pid] += pts
                    elif e.get("lineupSlotId") == 20:
                        bench_pts += pts
                        box_pts[pid] += pts
                if roster:
                    bench.append({"week": sp, "teamId": s["teamId"], "pts": round(bench_pts, 2)})

    for pid, info in pinfo.items():
        if info["pts"] is None and pid in box_pts:
            info["pts"] = round(box_pts[pid], 2)

    # ---- draft
    picks = []
    for p in sorted((core.get("draftDetail") or {}).get("picks") or [],
                    key=lambda x: x.get("overallPickNumber", 0)):
        pid = p.get("playerId")
        info = pinfo.get(pid, {"name": "Player {}".format(pid), "pos": "?", "pts": None})
        picks.append({"pick": p.get("overallPickNumber"), "round": p.get("roundId"),
                      "roundPick": p.get("roundPickNumber"), "teamId": p.get("teamId"),
                      "playerId": pid, "player": info["name"], "pos": info["pos"],
                      "keeper": bool(p.get("keeper")), "pts": info["pts"]})
    grade_draft(picks, teams)

    # ---- transactions
    txns = []
    seen = set()
    for sp, data in sorted(raw.get("txns", {}).items(), key=lambda kv: int(kv[0])):
        for tx in (data or {}).get("transactions") or []:
            if tx.get("status") != "EXECUTED" or tx.get("id") in seen:
                continue
            seen.add(tx.get("id"))
            items = []
            for it in tx.get("items") or []:
                pid = it.get("playerId")
                info = pinfo.get(pid, {"name": "Player {}".format(pid), "pos": "?"})
                items.append({"type": it.get("type"), "player": info["name"], "pos": info["pos"],
                              "from": it.get("fromTeamId"), "to": it.get("toTeamId")})
            ts = tx.get("processDate") or tx.get("proposedDate")
            txns.append({
                "date": datetime.fromtimestamp(ts / 1000, tz=timezone.utc).strftime("%Y-%m-%d") if ts else "",
                "week": int(sp), "type": tx.get("type"), "teamId": tx.get("teamId"),
                "bid": tx.get("bidAmount") or 0, "items": items})

    return {
        "year": year, "name": settings.get("name", ""), "complete": complete,
        "regWeeks": reg_weeks, "playoffTeams": playoff_teams, "finalWeek": final_mp,
        "champion": champ, "teams": teams, "matchups": matchups, "draft": picks,
        "transactions": txns, "playerGames": player_games, "bench": bench,
    }


def grade_draft(picks, teams):
    """Value each pick vs. what that draft slot usually returns."""
    scored = [p for p in picks if p["pts"] is not None]
    if not scored:
        return
    by_pts = sorted(scored, key=lambda p: -p["pts"])
    for i, p in enumerate(by_pts, 1):
        p["ptsRank"] = i
        p["value"] = p["pick"] - i  # positive = player outperformed slot
    n = max(len(teams), 1)
    pts_by_pick = {p["pick"]: p["pts"] for p in scored}
    for p in scored:  # expected = average of picks within +/- one round
        window = [v for k, v in pts_by_pick.items() if abs(k - p["pick"]) <= n]
        p["exp"] = round(sum(window) / len(window), 2)
        p["poe"] = round(p["pts"] - p["exp"], 2)
    tot = defaultdict(float)
    poe = defaultdict(float)
    for p in scored:
        tot[p["teamId"]] += p["pts"]
        poe[p["teamId"]] += p["poe"]
    vals = [poe[t["teamId"]] for t in teams]
    mean = sum(vals) / len(vals)
    sd = (sum((v - mean) ** 2 for v in vals) / len(vals)) ** 0.5 or 1
    order = sorted(teams, key=lambda t: -poe[t["teamId"]])
    for rank, t in enumerate(order, 1):
        z = (poe[t["teamId"]] - mean) / sd
        t["draftPts"] = round(tot[t["teamId"]], 2)
        t["draftPOE"] = round(poe[t["teamId"]], 2)
        t["draftRank"] = rank
        t["draftGrade"] = ("A+" if z > 1.5 else "A" if z > 1 else "B+" if z > .5 else
                           "B" if z > 0 else "C+" if z > -.5 else "C" if z > -1 else
                           "D" if z > -1.5 else "F")


# --------------------------------------------------------------------------
# League-history analytics
# --------------------------------------------------------------------------
def analyse(seasons, managers):
    mname = lambda mid: managers.get(mid, {}).get("name", "Unknown")
    out = {"records": {}, "alltime": [], "h2h": {}, "champions": [],
           "finishes": {}, "weeklyRanks": {}}
    games, team_rows = [], []
    for s in seasons:
        tm = {t["teamId"]: t for t in s["teams"]}
        for t in s["teams"]:
            team_rows.append(dict(t, year=s["year"], managerName=mname(t["manager"]),
                                  complete=s["complete"], champion=(s["champion"] == t["teamId"])))
        for m in s["matchups"]:
            h, a = tm.get(m["home"]), tm.get(m["away"])
            if not h or not a:
                continue
            games.append(dict(m, year=s["year"], hm=h["manager"], am=a["manager"],
                              hName=mname(h["manager"]), aName=mname(a["manager"]),
                              hTeam=h["name"], aTeam=a["name"]))

    def side_rows():
        for g in games:
            for me, opp in (("home", "away"), ("away", "home")):
                yield {"year": g["year"], "week": g["week"], "playoff": g["playoff"],
                       "tier": g["tier"], "multiWeek": g["multiWeek"],
                       "mgr": g["hm"] if me == "home" else g["am"],
                       "opp": g["am"] if me == "home" else g["hm"],
                       "pts": g[me + "Pts"], "oppPts": g[opp + "Pts"],
                       "team": g["hTeam"] if me == "home" else g["aTeam"],
                       "result": "T" if g["winner"] == "tie" else ("W" if g["winner"] == me else "L")}
    sides = list(side_rows())
    single = [x for x in sides if not x["multiWeek"] and x["tier"] in ("NONE", "WINNERS_BRACKET")]
    gsingle = [g for g in games if not g["multiWeek"] and g["tier"] in ("NONE", "WINNERS_BRACKET")]

    def team_score(x):
        return {"year": x["year"], "week": x["week"], "manager": mname(x["mgr"]), "team": x["team"],
                "pts": x["pts"], "vs": mname(x["opp"]), "oppPts": x["oppPts"],
                "result": x["result"], "playoff": x["playoff"]}

    def game(g):
        return {"year": g["year"], "week": g["week"], "playoff": g["playoff"],
                "home": g["hName"], "away": g["aName"], "homePts": g["homePts"],
                "awayPts": g["awayPts"], "total": round(g["homePts"] + g["awayPts"], 2),
                "margin": round(abs(g["homePts"] - g["awayPts"]), 2)}
    G = [game(g) for g in gsingle]
    R = out["records"]
    R["highScore"] = [team_score(x) for x in sorted(single, key=lambda x: -x["pts"])[:10]]
    R["lowScore"] = [team_score(x) for x in sorted(single, key=lambda x: x["pts"])[:10]]
    R["highLoss"] = [team_score(x) for x in sorted([x for x in single if x["result"] == "L"],
                                                   key=lambda x: -x["pts"])[:10]]
    R["lowWin"] = [team_score(x) for x in sorted([x for x in single if x["result"] == "W"],
                                                 key=lambda x: x["pts"])[:10]]
    R["highCombined"] = sorted(G, key=lambda g: -g["total"])[:10]
    R["lowCombined"] = sorted(G, key=lambda g: g["total"])[:10]
    R["blowouts"] = sorted(G, key=lambda g: -g["margin"])[:10]
    R["closest"] = sorted([g for g in G if g["margin"] > 0], key=lambda g: g["margin"])[:10]

    srows = [r for r in team_rows]
    def season_row(t):
        return {"year": t["year"], "manager": t["managerName"], "team": t["name"],
                "record": "{}-{}{}".format(t["wins"], t["losses"], "-{}".format(t["ties"]) if t["ties"] else ""),
                "pf": t["pf"], "pa": t["pa"], "finalRank": t["finalRank"], "complete": t["complete"]}
    R["bestSeason"] = [season_row(t) for t in sorted(srows, key=lambda t: (-t["wins"], -t["pf"]))[:10]]
    R["worstSeason"] = [season_row(t) for t in sorted(srows, key=lambda t: (t["wins"], t["pf"]))[:10]]
    R["mostPF"] = [season_row(t) for t in sorted(srows, key=lambda t: -t["pf"])[:10]]
    R["mostPA"] = [season_row(t) for t in sorted(srows, key=lambda t: -t["pa"])[:10]]

    # player weeks & bench
    pg, bn = [], []
    for s in seasons:
        tm = {t["teamId"]: t for t in s["teams"]}
        for p in s["playerGames"]:
            t = tm.get(p["teamId"])
            if t:
                pg.append(dict(p, year=s["year"], manager=mname(t["manager"])))
        for b in s["bench"]:
            t = tm.get(b["teamId"])
            if t:
                bn.append(dict(b, year=s["year"], manager=mname(t["manager"])))
    R["playerWeeks"] = sorted(pg, key=lambda p: -p["pts"])[:25]
    R["benchWeeks"] = sorted(bn, key=lambda b: -b["pts"])[:10]

    # streaks (regular season, chronological, across seasons)
    streaks = []
    for mid in managers:
        seq = sorted([x for x in sides if x["mgr"] == mid and not x["playoff"]],
                     key=lambda x: (x["year"], x["week"]))
        for kind in ("W", "L"):
            best, cur, start = 0, 0, None
            bstart = bend = None
            for x in seq:
                if x["result"] == kind:
                    cur += 1
                    if cur == 1:
                        start = x
                    if cur > best:
                        best, bstart, bend = cur, start, x
                else:
                    cur = 0
            if best:
                streaks.append({"manager": mname(mid), "kind": kind, "len": best,
                                "from": "{} wk {}".format(bstart["year"], bstart["week"]),
                                "to": "{} wk {}".format(bend["year"], bend["week"])})
    R["winStreaks"] = sorted([s for s in streaks if s["kind"] == "W"], key=lambda s: -s["len"])[:10]
    R["loseStreaks"] = sorted([s for s in streaks if s["kind"] == "L"], key=lambda s: -s["len"])[:10]

    # all-play record (every team vs every other team, each regular-season week)
    allplay = defaultdict(lambda: [0, 0, 0])
    weekly = defaultdict(list)
    for x in sides:
        if not x["playoff"]:
            weekly[(x["year"], x["week"])].append(x)
    for wk in weekly.values():
        for a in wk:
            for b in wk:
                if a is b:
                    continue
                r = allplay[(a["year"], a["mgr"])]
                r[0 if a["pts"] > b["pts"] else 1 if a["pts"] < b["pts"] else 2] += 1

    # all-time manager table
    agg = defaultdict(lambda: defaultdict(float))
    for x in sides:
        a = agg[x["mgr"]]
        key = "p" if x["playoff"] else "r"
        if x["tier"] in ("NONE", "WINNERS_BRACKET"):
            a[key + x["result"]] += 1
        if not x["playoff"]:
            a["pf"] += x["pts"]
            a["pa"] += x["oppPts"]
            a["games"] += 1
    for t in team_rows:
        a = agg[t["manager"]]
        a["seasons"] += 1
        if t["complete"]:
            a["doneSeasons"] += 1
            a["finishSum"] += t["finalRank"] or 0
        a["titles"] += 1 if t["champion"] else 0
        if t["finalRank"] == 2 and t["complete"]:
            a["runnerUp"] += 1
        a["playoffs"] += 1 if (t["seed"] and t["seed"] <= next(
            s["playoffTeams"] for s in seasons if s["year"] == t["year"])) else 0
        apr = allplay[(t["year"], t["manager"])]
        a["apW"] += apr[0]; a["apL"] += apr[1]; a["apT"] += apr[2]
        a["acq"] += t["acquisitions"]; a["trades"] += t["trades"]
    for mid, a in agg.items():
        rg = a["rW"] + a["rL"] + a["rT"]
        apg = a["apW"] + a["apL"] + a["apT"]
        exp_w = (a["apW"] + 0.5 * a["apT"]) / apg * rg if apg else 0
        out["alltime"].append({
            "manager": mname(mid), "id": mid, "seasons": int(a["seasons"]),
            "W": int(a["rW"]), "L": int(a["rL"]), "T": int(a["rT"]),
            "winPct": round((a["rW"] + .5 * a["rT"]) / rg, 3) if rg else 0,
            "pW": int(a["pW"]), "pL": int(a["pL"]),
            "titles": int(a["titles"]), "runnerUp": int(a["runnerUp"]),
            "playoffs": int(a["playoffs"]),
            "avgFinish": round(a["finishSum"] / a["doneSeasons"], 2) if a["doneSeasons"] else None,
            "ppg": round(a["pf"] / a["games"], 2) if a["games"] else 0,
            "papg": round(a["pa"] / a["games"], 2) if a["games"] else 0,
            "pf": round(a["pf"], 2),
            "allPlayPct": round((a["apW"] + .5 * a["apT"]) / apg, 3) if apg else 0,
            "luck": round(a["rW"] + .5 * a["rT"] - exp_w, 1),
            "acq": int(a["acq"]), "trades": int(a["trades"]),
        })
    out["alltime"].sort(key=lambda r: (-r["titles"], -r["winPct"]))

    # head to head (all games, incl. playoffs)
    h2h = defaultdict(lambda: [0, 0, 0])
    for x in sides:
        if x["tier"] in ("NONE", "WINNERS_BRACKET"):
            h2h[(x["mgr"], x["opp"])]["WLT".index(x["result"])] += 1
    out["h2h"] = {"managers": [r["manager"] for r in out["alltime"]],
                  "ids": [r["id"] for r in out["alltime"]],
                  "cells": {"{}|{}".format(a, b): v for (a, b), v in h2h.items()}}

    # champions with draft info
    for s in seasons:
        for t in s["teams"]:
            out["finishes"].setdefault(mname(t["manager"]), {})[s["year"]] = \
                t["finalRank"] if s["complete"] else None
            if s["champion"] == t["teamId"]:
                ap = allplay[(s["year"], t["manager"])]
                out["champions"].append({
                    "year": s["year"], "manager": mname(t["manager"]), "team": t["name"],
                    "record": "{}-{}".format(t["wins"], t["losses"]), "seed": t["seed"],
                    "pf": t["pf"], "projRank": t["projRank"], "teams": len(s["teams"]),
                    "draftRank": t.get("draftRank"), "draftGrade": t.get("draftGrade"),
                    "draftPOE": t.get("draftPOE"),
                    "allPlay": "{}-{}".format(ap[0], ap[1])})

    # week-by-week regular season standings per season
    for s in seasons:
        tm = {t["teamId"]: t for t in s["teams"]}
        w = defaultdict(float); pf = defaultdict(float)
        series = defaultdict(list)
        weeks = sorted({m["week"] for m in s["matchups"] if not m["playoff"]})
        for wk in weeks:
            for m in s["matchups"]:
                if m["week"] != wk or m["playoff"]:
                    continue
                for side in ("home", "away"):
                    tid = m[side]
                    pf[tid] += m[side + "Pts"]
                    w[tid] += 1 if m["winner"] == side else .5 if m["winner"] == "tie" else 0
            order = sorted(tm, key=lambda t: (-w[t], -pf[t]))
            for r, tid in enumerate(order, 1):
                series[mname(tm[tid]["manager"])].append(r)
        out["weeklyRanks"][s["year"]] = {"weeks": weeks, "series": series}
    out.update(fun_stats(seasons, mname, sides, allplay, {r["id"]: r for r in out["alltime"]}))
    return out


def fun_stats(seasons, mname, sides, allplay, career):
    """Trophy Room, Hall of Shame and Luck (whole history, everyone).

    Mirrors buildTrophies/buildShame/buildLuck in dashboard_template.html, which
    recompute the same lists in the browser when viewers change the filters.
    """
    good = ("NONE", "WINNERS_BRACKET")
    single = [x for x in sides if not x["multiWeek"] and x["tier"] in good]
    team = {(s["year"], t["teamId"]): t for s in seasons for t in s["teams"]}
    by_year = {s["year"]: s for s in seasons}

    # weekly ranks (regular season)
    weeks = defaultdict(list)
    for x in sides:
        if not x["playoff"] and not x["multiWeek"]:
            weeks[(x["year"], x["week"])].append(x)
    rank = {}
    for w in weeks.values():
        order = sorted(w, key=lambda y: -y["pts"])
        low = order[-1]["pts"]
        for x in w:
            rank[id(x)] = {"rank": order.index(x) + 1, "of": len(w),
                           "beat": sum(1 for y in w if y is not x and x["pts"] > y["pts"]),
                           "lowest": x["pts"] == low}

    # ---- Trophy Room
    plaques, cab = [], defaultdict(lambda: defaultdict(int))
    for s in reversed(seasons):
        rows = s["teams"]
        by_rank = {t.get("finalRank"): t for t in rows}
        done = s["complete"]
        champ = next((t for t in rows if t["teamId"] == s["champion"]), None) if done else None
        runner = by_rank.get(2) if done else None
        max_rank = max([t.get("finalRank") or 0 for t in rows] or [0])
        toilet = by_rank.get(max_rank) if done and max_rank else None
        pts_king = max(rows, key=lambda t: t["pf"]) if rows else None
        seed1 = next((t for t in rows if t.get("seed") == 1), None)
        hi = max((x for x in single if x["year"] == s["year"]), key=lambda x: x["pts"], default=None)
        rec = lambda t: "{}-{}".format(t["wins"], t["losses"])
        item = lambda label, mid, sub: {"award": label, "manager": mname(mid) if mid else None, "detail": sub}
        plaques.append({"year": s["year"], "complete": done, "awards": [
            item("Champion", champ and champ["manager"], champ and rec(champ)),
            item("Runner-up", runner and runner["manager"], runner and rec(runner)),
            item("Regular-season #1 seed", seed1 and seed1["manager"], seed1 and rec(seed1)),
            item("Most points", pts_king and pts_king["manager"], pts_king and "{:.2f} pts".format(pts_king["pf"])),
            item("Highest single week", hi and hi["mgr"], hi and "{:.2f} · Wk {}".format(hi["pts"], hi["week"])),
            item("Toilet Bowl (last place)", toilet and toilet["manager"], toilet and rec(toilet))]})
        if champ: cab[champ["manager"]]["champ"] += 1
        if runner: cab[runner["manager"]]["runner"] += 1
        if pts_king and done: cab[pts_king["manager"]]["pts"] += 1
        if seed1 and done: cab[seed1["manager"]]["seed1"] += 1
        if hi: cab[hi["mgr"]]["high"] += 1
        if toilet: cab[toilet["manager"]]["toilet"] += 1
    cabinet = [dict({"champ": 0, "runner": 0, "pts": 0, "seed1": 0, "high": 0, "toilet": 0},
                    manager=mname(mid), id=mid, **c) for mid, c in cab.items()]
    cabinet.sort(key=lambda r: (-r["champ"], -r["runner"], -r["pts"]))

    # ---- Hall of Shame
    bench = {(s["year"], b["week"], team[(s["year"], b["teamId"])]["manager"]): b["pts"]
             for s in seasons for b in s.get("bench") or [] if (s["year"], b["teamId"]) in team}
    coulda = []
    for x in single:
        bp = bench.get((x["year"], x["week"], x["mgr"]))
        margin = round(x["oppPts"] - x["pts"], 2)
        if x["result"] == "L" and bp is not None and margin <= 10 and bp >= 40:
            coulda.append({"year": x["year"], "week": x["week"], "manager": mname(x["mgr"]), "mid": x["mgr"],
                           "pts": x["pts"], "vs": mname(x["opp"]), "margin": margin, "bench": bp})
    coulda.sort(key=lambda r: (r["margin"], -r["bench"]))
    eggs = []
    for s in seasons:
        for p in s.get("playerGames") or []:
            t = team.get((s["year"], p["teamId"]))
            if t and (p["pts"] <= -5 if p.get("pos") == "D/ST" else p["pts"] <= 0):
                eggs.append({"year": s["year"], "week": p["week"], "manager": mname(t["manager"]),
                             "mid": t["manager"], "player": p["player"], "pos": p.get("pos"), "pts": p["pts"]})
    eggs.sort(key=lambda r: (r["pts"], -r["year"]))
    turds = [{"year": x["year"], "week": x["week"], "manager": mname(x["mgr"]), "mid": x["mgr"],
              "pts": x["pts"], "result": x["result"]}
             for x in sides if id(x) in rank and rank[id(x)]["lowest"]]
    turds.sort(key=lambda r: r["pts"])
    busts = []
    for s in seasons:
        for d in s.get("draft") or []:
            t = team.get((s["year"], d["teamId"]))
            if t and s["complete"] and d.get("round", 99) <= 3 and d.get("poe") is not None:
                busts.append({"year": s["year"], "pick": d["pick"], "round": d["round"], "player": d["player"],
                              "pos": d.get("pos"), "manager": mname(t["manager"]), "mid": t["manager"],
                              "pts": d.get("pts"), "poe": d["poe"]})
    busts.sort(key=lambda r: r["poe"])
    last_place = []
    for s in seasons:
        mx = max([t.get("finalRank") or 0 for t in s["teams"]] or [0])
        for t in s["teams"]:
            if s["complete"] and mx and t.get("finalRank") == mx:
                last_place.append({"year": s["year"], "manager": mname(t["manager"]), "mid": t["manager"],
                                   "team": t["name"], "record": "{}-{}".format(t["wins"], t["losses"]), "pf": t["pf"]})
    board = defaultdict(lambda: defaultdict(int))
    for k, rows in (("turds", turds), ("coulda", coulda), ("eggs", eggs), ("last", last_place),
                    ("busts", [b for b in busts if b["poe"] < 0][:15])):
        for r in rows:
            board[r["mid"]][k] += 1
    shame_board = []
    for mid, b in board.items():
        row = dict({"turds": 0, "coulda": 0, "eggs": 0, "busts": 0, "last": 0}, manager=mname(mid), id=mid, **b)
        row["score"] = 2 * row["turds"] + 2 * row["coulda"] + row["eggs"] + 2 * row["busts"] + 5 * row["last"]
        shame_board.append(row)
    shame_board.sort(key=lambda r: -r["score"])

    # ---- Luck
    reg_sides = [x for x in sides if not x["playoff"]]
    lg_avg = sum(x["pts"] for x in reg_sides) / len(reg_sides) if reg_sides else 0
    season_luck = []
    for s in seasons:
        for t in s["teams"]:
            reg = [x for x in reg_sides if x["year"] == s["year"] and x["mgr"] == t["manager"] and x["tier"] in good]
            if not reg:
                continue
            ap = allplay[(s["year"], t["manager"])]
            apg = sum(ap)
            w = sum(1 for x in reg if x["result"] == "W") + .5 * sum(1 for x in reg if x["result"] == "T")
            exp = (ap[0] + .5 * ap[2]) / apg * len(reg) if apg else 0
            season_luck.append({"year": s["year"], "manager": mname(t["manager"]), "team": t["name"],
                                "wins": w, "exp": round(exp, 1), "luck": round(w - exp, 1),
                                "finalRank": t.get("finalRank"), "complete": s["complete"]})
    season_luck.sort(key=lambda r: -r["luck"])
    career_luck = [{"manager": r["manager"], "id": r["id"], "luck": r["luck"], "winPct": r["winPct"],
                    "allPlayPct": r["allPlayPct"], "papg": r["papg"], "sched": round(r["papg"] - lg_avg, 2)}
                   for r in career.values()]
    career_luck.sort(key=lambda r: -r["luck"])
    robbed, stolen = [], []
    for x in reg_sides:
        r = rank.get(id(x))
        if not r:
            continue
        row = {"year": x["year"], "week": x["week"], "manager": mname(x["mgr"]), "pts": x["pts"],
               "vs": mname(x["opp"]), "oppPts": x["oppPts"], "rank": r["rank"], "of": r["of"]}
        if x["result"] == "L" and r["rank"] <= 3:
            robbed.append(dict(row, beat=r["beat"]))
        if x["result"] == "W" and r["rank"] >= r["of"] - 2:
            stolen.append(dict(row, lostTo=r["of"] - 1 - r["beat"]))
    robbed.sort(key=lambda r: (-r["beat"], -r["pts"]))
    stolen.sort(key=lambda r: (-r["lostTo"], r["pts"]))

    return {"trophies": {"plaques": plaques, "cabinet": cabinet},
            "shame": {"board": shame_board, "coulda": coulda[:25], "turds": turds[:25], "eggs": eggs[:25],
                      "busts": busts[:25], "lastPlace": last_place},
            "luck": {"career": career_luck, "seasons": season_luck, "robbed": robbed[:25], "stolen": stolen[:25]}}


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------
def load_config():
    path = os.path.join(HERE, "config.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {}


def main():
    cfg = load_config()
    ap = argparse.ArgumentParser(description="ESPN fantasy football league history dashboard")
    ap.add_argument("--league", default=cfg.get("league_id") or os.environ.get("ESPN_LEAGUE_ID"))
    ap.add_argument("--espn-s2", default=cfg.get("espn_s2") or os.environ.get("ESPN_S2"))
    ap.add_argument("--swid", default=cfg.get("swid") or os.environ.get("ESPN_SWID"))
    ap.add_argument("--start", type=int, help="first season (default: league's first, 2018+)")
    ap.add_argument("--end", type=int, help="last season (default: current)")
    ap.add_argument("--out", default=os.path.join(HERE, "dashboard.html"))
    ap.add_argument("--cache", default=os.path.join(HERE, "espn_cache"))
    ap.add_argument("--refresh", action="store_true", help="re-download finished seasons too")
    ap.add_argument("--offline", action="store_true", help="build from cache, no network")
    args = ap.parse_args()

    if not args.league:
        sys.exit("Need a league ID: --league 123456 (or put it in config.json)")
    if not args.offline and not (args.espn_s2 and args.swid):
        print("Warning: no espn_s2/SWID cookies given; this only works for public leagues.")

    api = Espn(args.league, args.espn_s2, args.swid, args.cache, args.refresh, args.offline)
    years = discover_seasons(api, args.start, args.end)
    if not years:
        sys.exit("No seasons found for league {}.".format(args.league))
    print("Seasons: {}".format(", ".join(map(str, years))))
    current = max(years)

    managers, seasons = {}, []
    for y in years:
        print("Fetching {} ...".format(y))
        raw = fetch_season(api, y, current)
        if not raw:
            print("  (no data for {}, skipped)".format(y))
            continue
        seasons.append(normalise(y, raw, managers, is_current=(y == current)))

    if not seasons:
        sys.exit("Nothing downloaded.")
    write_dashboard(seasons, managers, args.league, "ESPN", args.out)


def fix_shared_managers(seasons, managers):
    """Make sure no person is listed as the manager of two teams in one season.

    ESPN sometimes lists one account (often the commissioner) as primary owner
    of a second team, e.g. a team they set up for someone else or ran while it
    was empty. Left alone, that person plays themselves and gets an extra
    season in their career numbers. For each extra team we:
      1. use a co-owner of that team who doesn't run another team that season;
      2. otherwise track the team as its own manager, named after the team.
    The team the person runs most often in other seasons stays theirs.
    """
    usual = defaultdict(lambda: defaultdict(int))  # manager -> teamId -> seasons
    for s in seasons:
        for t in s["teams"]:
            usual[t["manager"]][t["teamId"]] += 1
    for s in seasons:
        by_mgr = defaultdict(list)
        for t in s["teams"]:
            by_mgr[t["manager"]].append(t)
        taken = set(by_mgr)
        for mid, teams in by_mgr.items():
            if len(teams) < 2:
                continue
            keep = max(teams, key=lambda t: (usual[mid][t["teamId"]], not t.get("coOwners"), -t["teamId"]))
            for t in teams:
                if t is keep:
                    continue
                alt = next((o for o in t.get("coOwners") or [] if o not in taken), None)
                if alt:
                    new = alt
                else:
                    new = "team-{}".format(t["teamId"])
                    managers.setdefault(new, {})["name"] = t["name"]
                managers.setdefault(new, {}).setdefault("name", "Team {}".format(t["teamId"]))
                taken.add(new)
                t["coOwners"] = [o for o in (t.get("coOwners") or []) if o != new]
                t["manager"] = new
                print("Note: {} was listed as manager of two teams in {}. '{}' {}.".format(
                    managers.get(mid, {}).get("name", mid), s["year"], t["name"],
                    "is now credited to co-owner " + managers[new]["name"] if alt
                    else "is now listed under its team name"))


def load_podcasts(path=None):
    """Read the optional podcasts.json (league podcast episodes for the Podcast tab).

    The file is optional: if it's missing, the dashboard just has no Podcast tab.
    Only titles, dates, notes and http(s) links are kept; nothing else is copied.
    """
    path = path or os.path.join(HERE, "podcasts.json")
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8-sig") as f:
            raw = json.load(f)
    except (OSError, ValueError) as e:
        print("Note: couldn't read podcasts.json ({}). Skipping the Podcast tab.".format(e))
        print("      Tip: look for a missing comma or quote near the line it names.")
        return None
    if isinstance(raw, list):
        raw = {"episodes": raw}
    if not isinstance(raw, dict):
        print("Note: podcasts.json isn't in the expected format. Skipping the Podcast tab.")
        return None

    def text(v, limit=500):
        return str(v).strip()[:limit] if v not in (None, "") else ""

    def link(v):
        v = text(v, 2000)
        return v if v.lower().startswith(("https://", "http://")) else ""

    episodes, skipped = [], 0
    for e in raw.get("episodes") or []:
        if not isinstance(e, dict):
            skipped += 1
            continue
        ep = {"title": text(e.get("title"), 200), "date": text(e.get("date"), 40),
              "season": text(e.get("season"), 20), "notes": text(e.get("notes")),
              "soundcloud": link(e.get("soundcloud")), "drive": link(e.get("drive")),
              "audio": link(e.get("audio")), "video": bool(e.get("video"))}
        if not (ep["soundcloud"] or ep["drive"] or ep["audio"]):
            skipped += 1
            continue
        episodes.append(ep)
    out = {"title": text(raw.get("title"), 100) or "League Podcast",
           "about": text(raw.get("about")), "show": link(raw.get("show")), "episodes": episodes}
    if not episodes and not out["show"]:
        print("Note: podcasts.json has no episodes with a link. Skipping the Podcast tab.")
        return None
    print("Podcast: {} episode(s) added{}.".format(
        len(episodes), ", {} skipped (no link)".format(skipped) if skipped else ""))
    return out


def load_logo():
    """Optional league logo: logo.svg (header) and logo-icon.svg (browser tab) next to the script.

    Returns (header_html, favicon_html); both empty if there's no logo, so the
    dashboard looks the same as before. If only logo.svg exists, the tab uses it too.
    """
    import base64
    import re

    def read(name):
        path = os.path.join(HERE, name)
        if not os.path.exists(path):
            return ""
        try:
            with open(path, encoding="utf-8-sig") as f:
                svg = f.read()
        except OSError as e:
            print("Note: couldn't read {} ({}). Skipping it.".format(name, e))
            return ""
        svg = re.sub(r"<\?xml[^>]*>|<!DOCTYPE[^>]*>", "", svg).strip()
        if "<svg" not in svg or re.search(r"<script|\bon\w+\s*=", svg, re.I):
            print("Note: {} doesn't look like a plain SVG image. Skipping it.".format(name))
            return ""
        return svg

    logo, icon = read("logo.svg"), read("logo-icon.svg")
    icon = icon or logo
    header = '<div class="logo">{}</div>'.format(logo) if logo else ""
    fav = ('<link rel="icon" type="image/svg+xml" href="data:image/svg+xml;base64,{}">'.format(
        base64.b64encode(icon.encode("utf-8")).decode("ascii")) if icon else "")
    if logo:
        print("Logo: added.")
    return header, fav


def write_dashboard(seasons, managers, league_id, platform, out_path,
                    attribution_html="", save_json=True, private=False):
    """Compute stats and write dashboard.html (+ dashboard_data.json if save_json).

    Shared by espn_ff.py, sleeper_ff.py and yahoo_ff.py: each one turns its
    site's data into the same season shape (see normalise()) and calls this.
    Nothing passed in here may contain cookies or tokens.
    attribution_html: credit line a data provider requires, shown in the footer.
    private: mark the page "noindex" so search engines skip it if it ever gets online.
    """
    fix_shared_managers(seasons, managers)
    stats = analyse(seasons, managers)
    league_name = next((s["name"] for s in reversed(seasons) if s["name"]), "My League")
    model = {
        "league": {"name": league_name, "id": str(league_id), "platform": platform,
                   "generated": datetime.now().strftime("%Y-%m-%d %H:%M")},
        "managers": {k: v.get("name") for k, v in managers.items()},
        "seasons": seasons, "stats": stats,
        "podcast": load_podcasts(),
    }
    with open(os.path.join(HERE, "dashboard_template.html"), encoding="utf-8") as f:
        html = f.read()
    blob = json.dumps(model, separators=(",", ":")).replace("</", "<\\/")
    logo_html, favicon_html = load_logo()
    # Optional looping video behind the header: banner.mp4 next to the script. It isn't
    # embedded (too big); dashboard.html points at banner.mp4 in the same folder/repo.
    banner = ""
    if os.path.exists(os.path.join(HERE, "banner.mp4")):
        import hashlib
        with open(os.path.join(HERE, "banner.mp4"), "rb") as f:
            ver = hashlib.md5(f.read()).hexdigest()[:8]   # new clip = new address, so browsers don't reuse an old copy
        banner = ('<video class="hero-vid" src="banner.mp4?v={}" autoplay muted loop playsinline '
                  'preload="auto" aria-hidden="true"></video>').format(ver)
        html = html.replace("<header>", '<header class="hero">', 1)
        print("Banner video: added (upload banner.mp4 next to dashboard.html).")
    html = html.replace("<!--__BANNER__-->", banner)
    html = html.replace("<!--__LOGO__-->", logo_html).replace("<!--__FAVICON__-->", favicon_html)
    html = html.replace("<!--__ATTRIBUTION__-->", attribution_html)
    if private:
        html = html.replace('<meta charset="utf-8">',
                            '<meta charset="utf-8">\n<meta name="robots" content="noindex,nofollow">', 1)
    html = html.replace("/*__DATA__*/null", blob).replace("__LEAGUE_NAME__", htmlmod.escape(league_name))
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)
    if save_json:
        with open(os.path.splitext(out_path)[0] + "_data.json", "w", encoding="utf-8") as f:
            json.dump(model, f, indent=1)
    print("\nDone. Open {} in your browser.".format(out_path))

if __name__ == "__main__":
    main()
