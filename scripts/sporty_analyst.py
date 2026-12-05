#!/usr/bin/env python3
"""
Sporty Analyst — SportyBet best-bet analyser with HARD ANALYSIS baked in.

Discipline (runs BEFORE any pick is surfaced):
  1. EXCLUDE CUP TIES by default. Cup football (Cup/Pokal/Copa/Coppa/EFL Cup/
     etc.) carries rotation + giant-killing variance a market read can't see,
     and a 90-min result loses on a draw that goes to extra time. Cups are
     dropped unless --include-cups, and even then only as double-chance/over.
  2. CROSS-CHECK COVERED LEAGUES against an independent Poisson model built
     from football-data.co.uk history. If the model strongly DISAGREES with
     the market on a pick, the pick is DROPPED (not surfaced). Agreement is
     tagged. Uncovered leagues are market-only and tagged as such.
  3. SANITY-CHECK every price (de-vigged prob must be coherent with its odds);
     drop anomalies (guards against parsing/label bugs).
  4. DIVERSIFY markets (cap per type) so it's a genuine best-bet-per-game mix.
  5. TIER confidence and show the work — how many legs were cup-excluded,
     model-confirmed, model-dropped, or market-only.

Probabilities are the de-vigged MARKET (sharpest estimate, no edge over the
book); the model is a cross-check, not a crystal ball. The tool selects the
soundest bets and refuses the unsound ones — it does not promise winners.

Sports: football, basketball and tennis (all three by default; --sports to narrow).
Basketball and tennis have no independent model yet, so their legs are market-only (✓).
Cup and model filters apply to football only; tennis doubles and simulated/e-sports are dropped.

Pure standard library. USAGE:
  python sporty_analyst.py --board --date 2026-09-03
  python sporty_analyst.py --board --date 2026-09-03 --daily --save    # safe + ~100 + ~1,000 slips
  python sporty_analyst.py --board --date 2026-09-03 --sports football,tennis
  python sporty_analyst.py --board --date 2026-09-03 --include-cups
  python sporty_analyst.py --code STC93G
  python sporty_analyst.py --grade
"""
from __future__ import annotations
import argparse, csv, io, json, math, sys, time, urllib.request, warnings
warnings.filterwarnings("ignore")
import datetime as dt
from collections import Counter, defaultdict

API = "https://www.sportybet.com/api/{c}/factsCenter/{ep}"
SHARE = "https://www.sportybet.com/api/{c}/orders/share/{code}"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
      "Accept": "application/json, text/plain, */*", "Accept-Language": "en-US,en;q=0.9",
      "Referer": "https://www.sportybet.com/ng/", "Origin": "https://www.sportybet.com"}
SENSIBLE_TOTALS = {"total=1.5", "total=2.5", "total=3.5"}
ODDS_LO, ODDS_HI = 1.20, 1.75
CUP_WORDS = ("cup", "pokal", "copa", "coppa", "taca", "taça", "beker", "cupen",
             "cupa", "kupa", " kup", "coupe", "trophy", "carabao", "shield",
             "supercup", "super cup", "pokalen", "playoff", "play-off", "friendl")

# sport -> (SportyBet sportId, main winner market id listed on the board)
SPORTS = {"football": ("sr:sport:1", "1"), "basketball": ("sr:sport:2", "219"), "tennis": ("sr:sport:5", "186")}
SPORT_TAG = {"football": "FB", "basketball": "BB", "tennis": "TN"}
# Daily slips: (label, target odds, odds band per leg, minimum leg probability). Safe is built first,
# then each bigger slip from games not already used, so the three slips don't share games.
DAILY_SLIPS = (("SAFE", 2.0, (1.20, 2.10), 0.60),
               ("100-ODDS", 100.0, (1.45, 2.10), 0.50),
               ("1,000-ODDS", 1000.0, (1.45, 2.10), 0.50))

# (country, competition-substring) -> (football-data code, is_new_leagues_file)
LEAGUE_MAP = {
    ("england", "premier league"): ("E0", 0), ("england", "championship"): ("E1", 0),
    ("england", "league one"): ("E2", 0), ("england", "league two"): ("E3", 0),
    ("scotland", "premiership"): ("SC0", 0), ("germany", "bundesliga"): ("D1", 0),
    ("germany", "2. bundesliga"): ("D2", 0), ("italy", "serie a"): ("I1", 0),
    ("italy", "serie b"): ("I2", 0), ("spain", "laliga"): ("SP1", 0),
    ("spain", "laliga2"): ("SP2", 0), ("france", "ligue 1"): ("F1", 0),
    ("france", "ligue 2"): ("F2", 0), ("netherlands", "eredivisie"): ("N1", 0),
    ("belgium", "pro league"): ("B1", 0), ("portugal", "liga portugal"): ("P1", 0),
    ("turkey", "super lig"): ("T1", 0), ("greece", "super league"): ("G1", 0),
    ("brazil", "serie a"): ("BRA", 1), ("sweden", "allsvenskan"): ("SWE", 1),
    ("norway", "eliteserien"): ("NOR", 1), ("denmark", "superliga"): ("DNK", 1),
    ("finland", "veikkausliiga"): ("FIN", 1), ("poland", "ekstraklasa"): ("POL", 1),
    ("romania", "liga 1"): ("ROU", 1), ("russia", "premier league"): ("RUS", 1),
    ("switzerland", "super league"): ("SWZ", 1), ("austria", "bundesliga"): ("AUT", 1),
    ("usa", "mls"): ("USA", 1),
}


RATE_LIMIT_CODE = 19411      # SportyBet: "Rate limit exceeded" (returned with HTTP 200 and no data)
PACE_S = [0.35]              # pause between SportyBet calls; widened for the rest of the run after a limit hit
_last_call = [0.0]


def _get(url, tries=3):
    """GET JSON. SportyBet calls are paced, and a rate-limit reply backs off and retries instead of
    being read as 'no markets' (which silently dropped most of a big board)."""
    sporty = "sportybet.com" in url
    backoff = 20
    for i in range(tries + 4):
        if sporty:
            wait = PACE_S[0] - (time.time() - _last_call[0])
            if wait > 0:
                time.sleep(wait)
            _last_call[0] = time.time()
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=25) as r:
                data = json.loads(r.read().decode("utf-8", "replace"))
        except Exception:
            if i >= tries - 1:
                raise
            time.sleep(0.6)
            continue
        if sporty and isinstance(data, dict) and data.get("bizCode") == RATE_LIMIT_CODE:
            if i == tries + 3:
                raise RuntimeError("SportyBet rate limit persisted after backing off")
            PACE_S[0] = min(max(PACE_S[0] * 2, 1.0), 4.0)   # stay slower for the rest of the run
            print(f"  (SportyBet rate limit: waiting {backoff}s, pace now {PACE_S[0]:.1f}s)", file=sys.stderr)
            time.sleep(backoff); backoff = min(backoff * 2, 120)
            continue
        return data


SIM_WORDS = ("simulated", "srl", "esoccer", "e-soccer", "virtual", "ebattle",
             "ebasketball", "e-basketball", "cyber", "nba 2k", "2k2", "etennis")


def is_cup(competition):
    c = (competition or "").lower()
    return any(w in c for w in CUP_WORDS)


def is_simulated(competition, country=""):
    c = f"{competition} {country}".lower()
    return any(w in c for w in SIM_WORDS)


def devig(odds):
    imp = [1.0 / o for o in odds if o and o > 1]
    if len(imp) < 2:
        return None
    lo, hi = 0.5, 12.0
    for _ in range(60):
        k = (lo + hi) / 2
        if sum(p ** k for p in imp) > 1:
            lo = k
        else:
            hi = k
    k = (lo + hi) / 2
    fair = [p ** k for p in imp]
    tot = sum(fair)
    return [f / tot for f in fair]


# ---------------- independent Poisson model (cross-check) ----------------
_FD_CACHE = {}


def _norm(name):
    s = "".join(ch if ch.isalnum() or ch == " " else " " for ch in str(name).lower())
    drop = {"fc", "sc", "cf", "afc", "ac", "club", "sk", "if", "fk", "cd", "ca",
            "us", "as", "rc", "ec", "bk", "sv", "the", "1911", "1899", "1900",
            "calcio", "srl", "u21", "u23", "ii", "b", "de", "of"}
    toks = [t for t in s.split() if t and t not in drop]
    return toks


def _match(name, keys):
    """Return the football-data key best matching a SportyBet name, or None."""
    nt = set(_norm(name))
    if not nt:
        return None
    best, score = None, 0
    for k in keys:
        kt = set(_norm(k))
        if not kt:
            continue
        inter = len(nt & kt)
        if inter and (inter == len(kt) or inter == len(nt) or (nt & kt) and min(len(nt), len(kt)) == 1):
            if inter > score:
                best, score = k, inter
    return best


def _parse_date(txt):
    for fmt in ("%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(txt.strip(), fmt)
        except (ValueError, AttributeError):
            continue
    return None


HALF_LIFE_DAYS = 150     # a result from 5 months ago counts half as much as one from today
MAX_AGE_DAYS = 600       # ignore anything older than ~20 months


def _load_fd(code, is_new):
    """Team strengths from football-data.co.uk, CURRENT season included and recency-weighted.
    (Previous version used only 2024-25/2025-26 and, for 'new' leagues, every season back to
    ~2012 unweighted — so the cross-check could not see this season at all.)"""
    if code in _FD_CACHE:
        return _FD_CACHE[code]
    rows = []
    urls = ([f"https://football-data.co.uk/new/{code}.csv"] if is_new
            else [f"https://football-data.co.uk/mmz4281/{s}/{code}.csv" for s in ("2526", "2627")])
    for u in urls:
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}),
                                        timeout=25) as r:
                raw = r.read().decode("utf-8-sig", "replace")
            for d in csv.DictReader(io.StringIO(raw)):
                h = d.get("HomeTeam") or d.get("Home"); a = d.get("AwayTeam") or d.get("Away")
                hg = d.get("FTHG") or d.get("HG"); ag = d.get("FTAG") or d.get("AG")
                when = _parse_date(d.get("Date", ""))
                try:
                    rows.append((h, a, int(hg), int(ag), when))
                except (TypeError, ValueError):
                    continue
        except Exception:
            continue
    dated = [r for r in rows if r[4]]
    ref = max((r[4] for r in dated), default=None)
    wrows = []
    for h, a, hg, ag, when in rows:
        if ref and when:
            age = (ref - when).days
            if age > MAX_AGE_DAYS:
                continue
            w = 0.5 ** (age / HALF_LIFE_DAYS)
        else:
            w = 1.0
        wrows.append((h, a, hg, ag, w))
    strengths = None
    if len(wrows) >= 60:
        W = sum(r[4] for r in wrows)
        lgh = sum(r[2] * r[4] for r in wrows) / W; lga = sum(r[3] * r[4] for r in wrows) / W
        agg = defaultdict(lambda: [0.0] * 6)   # home: scored, conceded, weight | away: scored, conceded, weight
        for h, a, hg, ag, w in wrows:
            agg[h][0] += hg * w; agg[h][1] += ag * w; agg[h][2] += w
            agg[a][3] += ag * w; agg[a][4] += hg * w; agg[a][5] += w
        strengths = {"__lgh": max(lgh, 0.1), "__lga": max(lga, 0.1), "__asof": ref.strftime("%Y-%m-%d") if ref else "?"}
        K = 2.0   # shrink thin samples toward league average
        for t, v in agg.items():
            if v[2] >= 1.5 and v[5] >= 1.5:
                def r_(num, den, base):
                    return ((num + K * base) / (den + K)) / max(base, .1)
                strengths[t] = {
                    "ha": r_(v[0], v[2], lgh), "hd": r_(v[1], v[2], lga),
                    "aa": r_(v[3], v[5], lga), "ad": r_(v[4], v[5], lgh)}
    _FD_CACHE[code] = strengths
    return strengths


def _pois(k, lam):
    return math.exp(-lam) * lam ** k / math.factorial(k)


def model_market_probs(strengths, home, away):
    hk = _match(home, [k for k in strengths if not k.startswith("__")])
    ak = _match(away, [k for k in strengths if not k.startswith("__")])
    if not hk or not ak or hk == ak:
        return None
    H, A = strengths[hk], strengths[ak]
    lh = max(H["ha"] * A["ad"] * strengths["__lgh"], 1e-3)
    la = max(A["aa"] * H["hd"] * strengths["__lga"], 1e-3)
    ph = [_pois(i, lh) for i in range(11)]; pa = [_pois(j, la) for j in range(11)]
    m = {}
    ph_tot = sum(ph); pa_tot = sum(pa)
    ph = [x / ph_tot for x in ph]; pa = [x / pa_tot for x in pa]
    hw = dw = aw = over15 = over25 = over35 = btts = 0.0
    for i in range(11):
        for j in range(11):
            p = ph[i] * pa[j]
            if i > j: hw += p
            elif i == j: dw += p
            else: aw += p
            if i + j >= 2: over15 += p
            if i + j >= 3: over25 += p
            if i + j >= 4: over35 += p
            if i >= 1 and j >= 1: btts += p
    return {"H": hw, "D": dw, "A": aw, "o15": over15, "o25": over25, "o35": over35, "btts": btts}


def _model_prob_for(mp, label):
    if label == "Home win": return mp["H"]
    if label == "Away win": return mp["A"]
    if label == "Home or Draw": return mp["H"] + mp["D"]
    if label == "Draw or Away": return mp["D"] + mp["A"]
    if label == "Home or Away": return mp["H"] + mp["A"]
    if label == "Over 1.5": return mp["o15"]
    if label == "Over 2.5": return mp["o25"]
    if label == "Over 3.5": return mp["o35"]
    if label == "Under 1.5": return 1 - mp["o15"]
    if label == "Under 2.5": return 1 - mp["o25"]
    if label == "Under 3.5": return 1 - mp["o35"]
    if label == "BTTS Yes": return mp["btts"]
    if label == "BTTS No": return 1 - mp["btts"]
    return None


# ---------------- per-game candidate generation ----------------
def _category(label):
    if label in ("Home win", "Away win"): return "win"
    if label.startswith("Over"): return "over"
    if label.startswith("Under"): return "under"
    if label.startswith("BTTS"): return "btts"
    return "dc"


def _prematch(markets):
    """SportyBet sends most markets twice: product 3 (pre-match, the price on a pre-match slip) and
    product 1 (live feed). Keep product 3 where both exist, so prices aren't mixed or duplicated
    (Chelsea v Liverpool: Over 2.5 was 1.52 pre-match and 1.40 live, and both became candidates)."""
    pre = {(str(m.get("id")), m.get("specifier", "")) for m in markets if m.get("product") == 3}
    return [m for m in markets
            if m.get("product") == 3 or (str(m.get("id")), m.get("specifier", "")) not in pre]


def game_candidates(event_id, country):
    d = _get(API.format(c=country, ep=f"event?eventId={event_id}")).get("data") or {}
    markets = _prematch(d.get("markets", []))
    cands = []
    o = None
    for m in markets:
        if str(m.get("id")) == "1":
            oc = {x.get("desc"): float(x["odds"]) for x in m.get("outcomes", [])
                  if x.get("odds") and float(x.get("odds", 0)) > 1}
            if {"Home", "Draw", "Away"} <= set(oc):
                o = oc; break
    if o:
        fair = devig([o["Home"], o["Draw"], o["Away"]])
        if fair:
            H, D, A = fair
            fav = max(H, A)
            dc = lambda a, b: 1.0 / (1.0 / a + 1.0 / b)
            for lab, p, od in [("Home win", H, o["Home"]), ("Away win", A, o["Away"]),
                               ("Home or Draw", H + D, dc(o["Home"], o["Draw"])),
                               ("Draw or Away", D + A, dc(o["Draw"], o["Away"])),
                               ("Home or Away", H + A, dc(o["Home"], o["Away"]))]:
                if lab == "Home or Away" and fav < 0.55:
                    continue   # LESSON (Bengaluru 2-2): "no draw" in an even game is a coin-flip on the draw
                if ODDS_LO <= od <= ODDS_HI and 0.05 < p < 0.97:
                    cands.append({"prob": p, "odds": round(od, 2), "pick": lab, "cat": _category(lab),
                                  "eff": p * od})
    for m in markets:
        mid = str(m.get("id")); spec = m.get("specifier", "")
        if (mid == "18" and spec in SENSIBLE_TOTALS) or mid == "29":
            oc = [(x.get("desc"), float(x["odds"])) for x in m.get("outcomes", [])
                  if x.get("odds") and float(x.get("odds", 0)) > 1]
            if len(oc) != 2:
                continue
            fair = devig([od for _, od in oc])
            if not fair:
                continue
            for (desc, od), p in zip(oc, fair):
                if not (ODDS_LO <= od <= ODDS_HI and 0.05 < p < 0.97):
                    continue
                lab = f"BTTS {desc}" if mid == "29" else desc
                # SANITY GUARD: de-vigged prob must be coherent with odds (implied within a band)
                if abs(p - 1.0 / od) > 0.35:
                    continue
                cands.append({"prob": p, "odds": od, "pick": lab, "cat": _category(lab), "eff": p * od})
    # Keep every in-band candidate: the slip builders pick the best one per game for their own band
    # (the old one-per-category cut kept only the shortest price, starving big-odds slips).
    for c in cands:
        c["sport"] = "football"
    cands.sort(key=lambda x: -x["prob"])
    return cands


def _two_way(m):
    """[(desc, odds, fair_prob), ...] for a clean two-outcome market, else []."""
    oc = [(x.get("desc", ""), float(x["odds"])) for x in m.get("outcomes", [])
          if x.get("odds") and float(x.get("odds", 0)) > 1]
    if len(oc) != 2:
        return []
    fair = devig([od for _, od in oc])
    return [(d, od, p) for (d, od), p in zip(oc, fair)] if fair else []


def _spec_val(spec, key):
    for part in (spec or "").split("|"):
        if part.startswith(key + "="):
            try:
                return float(part.split("=", 1)[1])
            except ValueError:
                return None
    return None


def _half_line(x):
    return x is not None and abs(abs(x) % 1 - 0.5) < 1e-9   # .5 lines only: no pushes/voids


def _keep(cands, sport, lab, cat, od, p):
    if ODDS_LO <= od <= ODDS_HI and 0.05 < p < 0.97 and abs(p - 1.0 / od) <= 0.35:
        cands.append({"prob": p, "odds": round(od, 2), "pick": lab, "cat": cat, "eff": p * od, "sport": sport})


def _side(desc):
    return "Home" if desc.lower().startswith("home") else "Away" if desc.lower().startswith("away") else None


def bb_candidates(event_id, country):
    """Basketball, full game incl. overtime: winner (219), handicap (223), total points (225)."""
    d = _get(API.format(c=country, ep=f"event?eventId={event_id}")).get("data") or {}
    cands = []
    for m in _prematch(d.get("markets", [])):
        mid = str(m.get("id")); spec = m.get("specifier", "")
        if mid == "219":
            for desc, od, p in _two_way(m):
                if _side(desc):
                    _keep(cands, "basketball", f"{_side(desc)} win", "win", od, p)
        elif mid == "223":
            h = _spec_val(spec, "hcp")
            if not _half_line(h):
                continue
            for desc, od, p in _two_way(m):
                s = _side(desc)
                if s:
                    line = h if s == "Home" else -h
                    _keep(cands, "basketball", f"{s} {line:+g} pts", "hcp", od, p)
        elif mid == "225":
            t = _spec_val(spec, "total")
            if not _half_line(t):
                continue
            for desc, od, p in _two_way(m):
                if desc.startswith(("Over", "Under")):
                    _keep(cands, "basketball", f"{desc.split()[0]} {t:g} pts", desc.split()[0].lower(), od, p)
    cands.sort(key=lambda x: -x["prob"])
    return cands


def tn_candidates(event_id, country):
    """Tennis: winner (186), set handicap (188), game handicap (187), total games (189)."""
    d = _get(API.format(c=country, ep=f"event?eventId={event_id}")).get("data") or {}
    cands = []
    for m in _prematch(d.get("markets", [])):
        mid = str(m.get("id")); spec = m.get("specifier", "")
        if mid == "186":
            for desc, od, p in _two_way(m):
                if _side(desc):
                    _keep(cands, "tennis", f"{_side(desc)} win", "win", od, p)
        elif mid in ("187", "188"):
            h = _spec_val(spec, "hcp")
            if not _half_line(h):
                continue
            unit, cat = ("sets", "sets") if mid == "188" else ("games", "hcp")
            for desc, od, p in _two_way(m):
                s = _side(desc)
                if s:
                    line = h if s == "Home" else -h
                    _keep(cands, "tennis", f"{s} {line:+g} {unit}", cat, od, p)
        elif mid == "189":
            t = _spec_val(spec, "total")
            if not _half_line(t):
                continue
            for desc, od, p in _two_way(m):
                if desc.startswith(("Over", "Under")):
                    _keep(cands, "tennis", f"{desc.split()[0]} {t:g} games", desc.split()[0].lower(), od, p)
    cands.sort(key=lambda x: -x["prob"])
    return cands


MIN_LEAD_MIN = 45   # skip games kicking off sooner than this (or already started)


EXCLUDE = []


def _utc_day(ms):
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).strftime("%Y-%m-%d")


def _fetch_events(country, sport):
    """Every upcoming event on the board for one sport: (ko_ms, eventId, home, away, comp, country, odds, sport)."""
    sid, mid = SPORTS[sport]
    need = 3 if sport == "football" else 2
    out = []
    for page in range(1, 15):
        d = _get(API.format(c=country, ep=f"pcUpcomingEvents?sportId={sid}&marketId={mid}&pageSize=100&pageNum={page}")).get("data")
        if not d or not d.get("tournaments"):
            break
        for t in d["tournaments"]:
            comp = t.get("name", ""); cty = (t.get("categoryName") or "").lower()
            for ev in t.get("events", []):
                for mk in ev.get("markets", []):
                    if str(mk.get("id")) == mid:
                        oo = {x["desc"]: float(x["odds"]) for x in mk.get("outcomes", [])
                              if x.get("odds") and float(x.get("odds", 0)) > 1}
                        if len(oo) == need:
                            out.append((ev.get("estimateStartTime", 0), ev["eventId"], ev["homeTeamName"],
                                        ev["awayTeamName"], comp, cty, oo, sport))
        if page * 100 >= int(d.get("totalNum") or 0):
            break
    return out


def _fav_prob(e):
    o, sport = e[6], e[7]
    if sport == "football":
        f = devig([o.get("Home", 0), o.get("Draw", 0), o.get("Away", 0)])
        return max(f[0], f[2]) if f else 0
    f = devig(list(o.values()))
    return max(f) if f else 0


def _football_game(e, country, include_cups, stats):
    ko, eid, h, a, comp, cty, _o, _sport = e
    cup = is_cup(comp)
    if cup and not include_cups:
        stats["cup_excluded"] += 1
        return None
    cs = game_candidates(eid, country)
    if not cs:
        return None
    if cty.startswith("international") and "club" not in cty:
        cs = [c for c in cs if c["cat"] in ("win", "dc")]
        if not cs:
            stats["intl_totals_dropped"] += 1
            return None
    if cup:  # if cups included, never a straight 90-min win — safer markets only
        cs = [c for c in cs if c["cat"] != "win"]
        if not cs:
            return None
    # model cross-check where the league is covered
    mp = None
    key = next((v for (k1, k2), v in LEAGUE_MAP.items() if k1 == cty and k2 in comp.lower()), None)
    if key:
        st = _load_fd(*key)
        if st:
            mp = model_market_probs(st, h, a)
    conflict = False
    if mp is not None:
        f = devig([_o["Home"], _o["Draw"], _o["Away"]])
        if f:
            mkt_fav, mod_fav = (f[0], mp["H"]) if f[0] >= f[2] else (f[2], mp["A"])
            # LESSON (Union v Leipzig, 21 Nov): model had the wrong favourite (stale strengths), yet
            # "confirmed" an Under. If the model misreads who wins, distrust it on every market here.
            if mod_fav < mkt_fav - 0.20:
                conflict = True
                stats["model_conflict"] += 1
        if conflict:
            mp = None
    kept = []
    for c in cs:
        tag = "market(model conflict)" if conflict else "market"
        if mp is not None:
            pm = _model_prob_for(mp, c["pick"])
            if pm is not None:
                if pm < c["prob"] - 0.12:      # model strongly disagrees -> DROP
                    stats["model_dropped"] += 1
                    continue
                tag = "model+market" if pm >= c["prob"] - 0.06 else "market(model soft)"
                c = dict(c); c["model_p"] = pm
        c = dict(c); c["tag"] = tag; kept.append(c)
    return (kept, conflict, cup) if kept else None


def scan_board(country, date_str, max_games, include_cups, sports=("football",)):
    """max_games applies per sport (strongest favourites first)."""
    stats = Counter()
    events = []
    for sp in sports:
        try:
            got = _fetch_events(country, sp)
            stats[f"board_{sp}"] = len(got)
            events += got
        except Exception as ex:
            print(f"  (could not load the {sp} board: {ex})", file=sys.stderr)
    if not events:
        return None, [], stats
    events.sort()
    bydate = Counter(_utc_day(e[0]) for e in events)
    day = date_str or min(bydate)
    games = []
    now_ms = dt.datetime.now(dt.timezone.utc).timestamp() * 1000
    for sp in sports:
        slate = [e for e in events if e[7] == sp and _utc_day(e[0]) == day]
        stats[f"slate_{sp}"] = len(slate)
        for e in sorted(slate, key=lambda e: -_fav_prob(e))[:max_games]:
            ko, eid, h, a, comp, cty, _o, _sport = e
            if any(x.lower() in f"{h} vs {a}".lower() for x in EXCLUDE):
                stats["excluded_by_user"] += 1
                continue
            if ko - now_ms < MIN_LEAD_MIN * 60000:
                stats["too_soon"] += 1
                continue
            if is_simulated(comp, cty):
                stats["sim_excluded"] += 1
                continue
            conflict, cup = False, False
            try:
                if sp == "football":
                    r = _football_game(e, country, include_cups, stats)
                    if not r:
                        continue
                    kept, conflict, cup = r
                elif sp == "basketball":
                    kept = [dict(c, tag="market") for c in bb_candidates(eid, country)]
                else:
                    if "/" in f"{h}{a}" or "doubles" in comp.lower():
                        stats["doubles_excluded"] += 1   # thin research coverage, partner noise
                        continue
                    kept = [dict(c, tag="market") for c in tn_candidates(eid, country)]
            except Exception:
                stats["load_failed"] += 1
                continue
            if not kept:
                continue
            ko_s = dt.datetime.fromtimestamp(ko / 1000, dt.timezone.utc).strftime("%H:%M")
            games.append({"conflict": conflict, "match": f"{h} vs {a}", "home": h, "away": a, "eid": eid,
                          "ko_ms": ko, "comp": comp, "ko": ko_s, "cup": cup, "sport": sp, "cands": kept})
            stats[f"passed_{sp}"] += 1
            time.sleep(0.05)
    games.sort(key=lambda g: -g["cands"][0]["prob"])
    return day, games, stats


MIN_PROB = 0.65   # weak-link floor: no leg below this goes on a slip
MIN_PROB_BIG = 0.50   # no sub-coin-flip legs
BIG_MODE = False


def _cost(c):
    """Probability given up per unit of log-odds: ln(p)/ln(odds). Fair leg = -1.0; closer to -1 is better.
    For a fixed slip target T, all-land ~= T ** mean(cost), so this is the quantity to maximise.
    (Replaces p*odds, which rated a 1.20 leg about equal to a 1.46 leg; for a 100-odds slip the
    1.20 type lands ~1 in 280 vs ~1 in 157.)"""
    return math.log(c["prob"]) / math.log(c["odds"]) + (0.02 if c.get("tag") == "model+market" else 0.0)


LEG_KEYS = ("match", "home", "away", "eid", "ko_ms", "comp", "ko", "sport")


def _leg(g, c):
    leg = dict(c)
    for k in LEG_KEYS:
        leg[k] = g.get(k)
    return leg


def _ckey(L):
    """Market caps are per sport AND market type, so e.g. NBA totals and football overs are separate."""
    return f"{L.get('sport', 'football')}:{L['cat']}"


def _band_ok(c, band, min_prob):
    return band[0] <= c["odds"] <= band[1] and c["prob"] >= min_prob


def assemble_efficient(games, target_odds, max_per_cat, min_prob, band=None, skip=()):
    """Per game take the in-band pick with the lowest probability cost per unit of odds,
    then stack the cheapest legs first. `skip` = event ids already used on another slip."""
    band = band or (ODDS_LO, ODDS_HI)
    pool = []
    for g in games:
        if g.get("conflict") or g["eid"] in skip:
            continue   # model and market disagree on the winner: not verifiable, keep it off big slips
        ok = [c for c in g["cands"] if _band_ok(c, band, min_prob)]
        if ok:
            pool.append(_leg(g, max(ok, key=_cost)))
    pool.sort(key=lambda L: -_cost(L))
    counts, slip, o = Counter(), [], 1.0
    for i, L in enumerate(pool):
        if o >= target_odds:
            break
        if counts[_ckey(L)] >= max_per_cat:
            continue
        if o * L["odds"] >= target_odds:
            # closing leg: of the remaining legs that reach the target, take the most likely one
            rest = [x for x in pool[i:] if x not in slip and o * x["odds"] >= target_odds
                    and counts[_ckey(x)] < max_per_cat]
            L = max(rest, key=lambda x: x["prob"]) if rest else L
        slip.append(L); counts[_ckey(L)] += 1; o *= L["odds"]
    return slip, counts


def assemble(games, target_odds, max_per_cat, band=None, skip=()):
    band = band or (ODDS_LO, ODDS_HI)
    counts, slip, o = Counter(), [], 1.0
    for g in games:
        if o >= target_odds:
            break
        if g.get("conflict") or g["eid"] in skip:
            continue
        for c in g["cands"]:
            if not _band_ok(c, band, MIN_PROB):
                continue
            if counts[_ckey(c)] < max_per_cat:
                slip.append(_leg(g, c)); counts[_ckey(c)] += 1; o *= c["odds"]
                break
    return slip, counts


def _all_land(legs):
    return math.prod(L["prob"] for L in legs) if legs else 0.0


def _show(title, legs):
    o = math.prod(L["odds"] for L in legs) if legs else 1.0
    p = _all_land(legs)
    pct = f"{p*100:.0f}%" if p >= 0.05 else f"{p*100:.2f}% (1 in {1/p:,.0f})" if p > 0 else "n/a"
    print(f"\n{title}: {len(legs)} legs | odds {o:,.2f} | all-land ~{pct}")
    for L in sorted(legs, key=lambda L: L.get("ko_ms") or 0):
        tag = L.get("tag", "")
        mark = "✓✓" if tag == "model+market" else ("⚠" if "conflict" in tag else ("✓" if tag.startswith("market") else ""))
        sp = SPORT_TAG.get(L.get("sport", "football"), "??")
        print(f"  {sp} {L['prob']*100:3.0f}% @{L['odds']:<4} {L.get('ko','')}UTC {L['match'][:38]:38s} -> "
              f"{L['pick']:16s} {mark:2s} [{L.get('comp','')[:26]}]")


def _log_lines(stats):
    print("\n" + "-" * 64)
    for sp in SPORTS:
        if f"board_{sp}" in stats:
            print(f"{sp:10s}: {stats.get(f'slate_{sp}', 0)} games on the day, {stats.get(f'passed_{sp}', 0)} passed the filters")
    print(f"Excluded: {stats['cup_excluded']} cup ties, {stats['sim_excluded']} simulated/e-sports, "
          f"{stats['doubles_excluded']} tennis doubles, {stats['too_soon']} kicking off within {MIN_LEAD_MIN} min, "
          f"{stats['intl_totals_dropped']} national-team games with only goal markets.")
    print(f"Football model: {stats['model_dropped']} legs dropped (model 12+ pts below market), "
          f"{stats['model_conflict']} games voided (model and market disagree on the favourite).")
    print("✓✓ = model-confirmed, ✓ = market-only (all basketball and tennis legs). Probabilities are de-vigged market.")


def build(games, target_odds, max_per_cat, stats):
    if not games:
        print("No qualifying picks after hard-analysis filters."); return
    if BIG_MODE:
        slip, counts = assemble_efficient(games, target_odds, max_per_cat, MIN_PROB_BIG)
    else:
        slip, counts = assemble(games, target_odds, max_per_cat)
    _show("BEST-BET ~%.0f-ODDS SLIP" % target_odds, slip)
    reached = math.prod(L["odds"] for L in slip) if slip else 1.0
    if reached < target_odds * 0.95:
        print(f"   WARNING: only {reached:.1f} odds reachable from legs that passed the filters "
              f"(target {target_odds:.0f}). Raise --max-games or accept the shorter slip; do NOT pad with weak legs.")
    print("   market mix:", ", ".join(f"{k}:{v}" for k, v in counts.items()))
    h = len(slip) // 2
    if h >= 2:
        _show("  split A (stake each half)", slip[:h]); _show("  split B", slip[h:])
    _log_lines(stats)
    return slip


def build_daily(games, max_per_cat, stats):
    """The three daily slips (see DAILY_SLIPS), each from games not used by an earlier one."""
    if not games:
        print("No qualifying picks after hard-analysis filters."); return []
    used, out = set(), []
    for label, target, band, min_prob in DAILY_SLIPS:
        slip, counts = assemble_efficient(games, target, max_per_cat, min_prob, band=band, skip=used)
        _show(f"{label} SLIP (target ~{target:,.0f})", slip)
        reached = math.prod(L["odds"] for L in slip) if slip else 1.0
        if reached < target * 0.95:
            print(f"   WARNING: only {reached:,.1f} odds reachable from unused legs that passed the filters.")
        print("   mix:", ", ".join(f"{k}:{v}" for k, v in sorted(counts.items())))
        used |= {L["eid"] for L in slip}
        out.append((label, target, slip))
    _log_lines(stats)
    return out


def load_code(code, country):
    data = _get(SHARE.format(c=country, code=code.strip().upper()))
    if data.get("bizCode") != 10000:
        return None, data.get("message", "invalid code")
    d = data["data"]; ev = {o["eventId"]: o for o in d.get("outcomes", [])}
    legs = []
    for s in d["ticket"]["selections"]:
        e = ev.get(s["eventId"], {}); mkt = s.get("marketId"); pick = s.get("outcomeId"); odds = None
        for m in e.get("markets", []):
            if str(m.get("id")) == str(s["marketId"]) and m.get("specifier", "") == s.get("specifier", ""):
                mkt = m.get("desc", mkt)
                for oc in m.get("outcomes", []):
                    if str(oc.get("id")) == str(s["outcomeId"]):
                        pick, odds = oc.get("desc", pick), float(oc.get("odds", 0)); break
        legs.append({"match": f'{e.get("homeTeamName","?")} vs {e.get("awayTeamName","?")}', "pick": pick, "odds": odds})
    return d["ticket"].get("displayTotalOdds"), legs


# ---------------- ledger + auto-grading (learn from results, don't guess) ----------------
import os, unicodedata
DEFAULT_LEDGER = os.path.expanduser("~/.sporty_ledger.jsonl")
ESPN = "https://site.api.espn.com/apis/site/v2/sports/{path}/scoreboard?dates={d}{extra}"
ESPN_PATHS = {
    "football": [("soccer/all", "")],
    "basketball": [("basketball/nba", ""), ("basketball/wnba", ""),
                   ("basketball/mens-college-basketball", "&groups=50&limit=500"),
                   ("basketball/womens-college-basketball", "&groups=50&limit=500")],
    "tennis": [("tennis/atp", ""), ("tennis/wta", "")],
}
SETTLE_AFTER_H = {"football": 2.5, "basketball": 3.0, "tennis": 5.0}   # hours after kickoff before grading
_GRADE_DROP = {"fc", "sc", "cf", "afc", "ac", "club", "sk", "if", "fk", "cd", "ca", "us", "as", "rc", "ec",
               "bk", "sv", "the", "fb", "de", "da", "do", "of", "w", "women", "u21", "u23", "united", "city",
               "rj", "sp", "ba", "rs", "mg", "pr", "pe", "ce", "go", "fr", "real", "sporting", "atletico"}


_TRANSLIT = str.maketrans({"ø": "oe", "Ø": "oe", "æ": "ae", "Æ": "ae", "å": "aa", "Å": "aa", "ß": "ss",
                           "ö": "oe", "Ö": "oe", "ü": "ue", "Ü": "ue", "ä": "ae", "Ä": "ae", "ı": "i", "ł": "l"})


def _toks(name):
    base = str(name).translate(_TRANSLIT)
    s = unicodedata.normalize("NFKD", base).encode("ascii", "ignore").decode().lower()
    s = "".join(ch if ch.isalnum() else " " for ch in s)
    t = {w for w in s.split() if len(w) >= 3 and w not in _GRADE_DROP}
    return t or {w for w in s.split() if w}


def _name_score(a, b):
    A, B = _toks(a), _toks(b)
    hit = len(A & B)
    if not hit:   # tolerate oe/o and ue/u spelling variants ("Koege" vs "Koge", "Muenchen" vs "Munchen")
        f = lambda T: {w.replace("oe", "o").replace("ue", "u").replace("ae", "a") for w in T}
        hit = len(f(A) & f(B))
    return hit / max(1, min(len(A), len(B)))


def settle(pick, hg, ag):
    tot = hg + ag
    if pick == "Home win": return hg > ag
    if pick == "Away win": return ag > hg
    if pick == "Home or Draw": return hg >= ag
    if pick == "Draw or Away": return ag >= hg
    if pick == "Home or Away": return hg != ag
    if pick.startswith("Over"): return tot > float(pick.split()[-1])
    if pick.startswith("Under"): return tot < float(pick.split()[-1])
    if pick == "BTTS Yes": return hg > 0 and ag > 0
    if pick == "BTTS No": return not (hg > 0 and ag > 0)
    return None


_ESPN_CACHE = {}


def _espn_events(path, extra, d):
    k = (path, d)
    if k not in _ESPN_CACHE:
        try:
            with urllib.request.urlopen(urllib.request.Request(ESPN.format(path=path, d=d, extra=extra),
                                        headers={"User-Agent": "Mozilla/5.0"}), timeout=25) as r:
                _ESPN_CACHE[k] = json.loads(r.read()).get("events", [])
        except Exception:
            _ESPN_CACHE[k] = []
    return _ESPN_CACHE[k]


def _days_around(ko):
    return {(ko - dt.timedelta(days=1)).strftime("%Y%m%d"), ko.strftime("%Y%m%d"),
            (ko + dt.timedelta(days=1)).strftime("%Y%m%d")}


def find_result(home, away, ko_ms, sport="football"):
    """Final score (incl. overtime) from ESPN for football/basketball, matched on both names and
    kickoff within 3h. Returns (home_score, away_score, completed, detail) or None."""
    ko = dt.datetime.fromtimestamp(ko_ms / 1000, dt.timezone.utc)
    best, bs = None, 0
    for path, extra in ESPN_PATHS[sport]:
        for day in _days_around(ko):
            for ev in _espn_events(path, extra, day):
                try:
                    c = ev["competitions"][0]
                    h = next(x for x in c["competitors"] if x["homeAway"] == "home")
                    a = next(x for x in c["competitors"] if x["homeAway"] == "away")
                    when = dt.datetime.fromisoformat(ev["date"].replace("Z", "+00:00"))
                except Exception:
                    continue
                if abs((when - ko).total_seconds()) > 3 * 3600:
                    continue
                sh = _name_score(home, h["team"]["displayName"]); sa = _name_score(away, a["team"]["displayName"])
                sc = min(sh, sa)
                if sc < 0.5 and max(sh, sa) >= 0.99 and abs((when - ko).total_seconds()) <= 15 * 60:
                    sc = 0.5   # one name is an alias ("HamKam" = "Hamarkameratene"): exact other name + same kickoff
                if sc >= 0.5 and sc > bs:
                    st = c["status"]["type"]
                    best = (int(h["score"]), int(a["score"]), st.get("completed", False), st.get("shortDetail", ""))
                    bs = sc
    return best


def find_result_tennis(home, away, ko_ms):
    """Set-by-set games from ESPN ATP/WTA singles, matched on both player names (either order) and
    start within 12h. Returns (home_games_per_set, away_games_per_set, completed, retired_or_walkover)."""
    ko = dt.datetime.fromtimestamp(ko_ms / 1000, dt.timezone.utc)
    best, bs = None, 0
    for path, extra in ESPN_PATHS["tennis"]:
        for day in _days_around(ko):
            for ev in _espn_events(path, extra, day):
                for grp in ev.get("groupings", []):
                    if "singles" not in str(grp.get("grouping", {}).get("displayName", "")).lower():
                        continue
                    for c in grp.get("competitions", []):
                        try:
                            when = dt.datetime.fromisoformat(c["date"].replace("Z", "+00:00"))
                            p0, p1 = c["competitors"][:2]
                            n0, n1 = p0["athlete"]["displayName"], p1["athlete"]["displayName"]
                        except Exception:
                            continue
                        if abs((when - ko).total_seconds()) > 12 * 3600:
                            continue
                        for hp, ap, hn, an in ((p0, p1, n0, n1), (p1, p0, n1, n0)):
                            sc = min(_name_score(home, hn), _name_score(away, an))
                            if sc >= 0.5 and sc > bs:
                                hg = [int(x.get("value") or 0) for x in hp.get("linescores", [])]
                                ag = [int(x.get("value") or 0) for x in ap.get("linescores", [])]
                                st = c.get("status", {})
                                txt = json.dumps(st).lower()
                                ret = any(w in txt for w in ("retire", "walkover", "w/o", "abandon", "default"))
                                best = (hg, ag, st.get("type", {}).get("completed", False), ret)
                                bs = sc
    return best


def settle_leg(L, r):
    """True/False for a basketball/tennis leg given its ESPN result; football uses settle()."""
    sport, pick = L.get("sport") or "football", L["pick"]
    if sport == "football":
        return settle(pick, r[0], r[1])
    if sport == "basketball":
        h, a = r[0], r[1]
    else:
        hg, ag = r[0], r[1]
        if pick.endswith("sets") or pick.endswith("win"):
            h = sum(1 for x, y in zip(hg, ag) if x > y); a = sum(1 for x, y in zip(hg, ag) if y > x)
        else:
            h, a = sum(hg), sum(ag)
    t = pick.split()
    if pick == "Home win": return h > a
    if pick == "Away win": return a > h
    if t[0] == "Over": return h + a > float(t[1])
    if t[0] == "Under": return h + a < float(t[1])
    if t[0] == "Home": return h + float(t[1]) > a
    if t[0] == "Away": return a + float(t[1]) > h
    return None


def grade_leg(L):
    """Fills L['score'] and returns True/False, 'void' (tennis retirement/walkover) or None (not found yet)."""
    sport = L.get("sport") or "football"
    if sport == "tennis":
        r = find_result_tennis(L["home"], L["away"], L["ko_ms"])
        if not r or not r[2]:
            return None
        L["score"] = " ".join(f"{x}-{y}" for x, y in zip(r[0], r[1]))
        return "void" if r[3] else settle_leg(L, r)
    r = find_result(L["home"], L["away"], L["ko_ms"], sport)
    if not r or not r[2]:
        return None
    L["score"] = f"{r[0]}-{r[1]}"
    return settle_leg(L, r)


def save_slip(legs, target, path, label=None):
    entry = {"saved": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "target": target,
             "label": label or f"~{target:,.0f}", "all_land": _all_land(legs),
             "legs": [{k: L.get(k) for k in ("home", "away", "match", "pick", "prob", "odds", "ko_ms", "comp",
                                             "cat", "tag", "sport")} for L in legs]}
    with open(path, "a") as f:
        f.write(json.dumps(entry) + "\n")
    print(f"Saved {entry['label']} slip ({len(legs)} legs) to ledger: {path}")


def grade_ledger(path, manual=None):
    """manual: {match substring: (home_score, away_score)} for football/basketball games ESPN doesn't cover."""
    if not os.path.exists(path):
        sys.exit(f"No ledger at {path} yet. Run with --save first.")
    entries = [json.loads(l) for l in open(path) if l.strip()]
    now_ms = dt.datetime.now(dt.timezone.utc).timestamp() * 1000
    graded, by_cat, buckets = [], defaultdict(lambda: [0, 0, 0.0]), defaultdict(lambda: [0, 0, 0.0])
    by_slip = defaultdict(lambda: [0, 0, 0.0])   # label -> settled slips, landed, expected landings
    seen = set()   # a leg shared by two slips counts once in the leg statistics
    changed = False
    for e in entries:
        pending, lost, voided = 0, 0, 0
        label = e.get("label") or f"~{e['target']:,.0f}"
        print(f"\n{label} slip saved {e['saved']} (target ~{e['target']:,.0f})")
        for L in e["legs"]:
            sport = L.get("sport") or "football"
            if L.get("result") is None and sport != "tennis":
                for key, (hs, as_) in (manual or {}).items():
                    if key.lower() in L["match"].lower():
                        L["score"] = f"{hs}-{as_}"; L["result"] = settle_leg(L, (hs, as_))
                        L["settled"] = "manual"; changed = True
            due = L.get("ko_ms") and now_ms > L["ko_ms"] + SETTLE_AFTER_H.get(sport, 3) * 3600 * 1000
            if L.get("result") is None and due:
                res = grade_leg(L)
                if res is not None:
                    L["result"] = res; changed = True
            res = L.get("result")
            mark = "WON " if res is True else "LOST" if res is False else "VOID" if res == "void" else "??  "
            how = " (by hand)" if L.get("settled") == "manual" else ""
            print(f"  {mark} {SPORT_TAG.get(sport, '??')} {L['prob']*100:3.0f}% @{L['odds']:<5} "
                  f"{L['match'][:38]:38s} {L['pick']:16s} {L.get('score', '')}{how}")
            if res == "void":
                voided += 1
                continue
            if res is None:
                pending += 1
                continue
            if not res:
                lost += 1
            key = (L["match"], L["pick"], L.get("ko_ms"))
            if key in seen:
                continue
            seen.add(key)
            graded.append(L)
            k = f"{sport}:{L['cat']}"
            by_cat[k][0] += 1; by_cat[k][1] += int(res); by_cat[k][2] += L["prob"]
            b = f"{int(L['prob'] * 10) * 10}-{int(L['prob'] * 10) * 10 + 9}%"
            buckets[b][0] += 1; buckets[b][1] += int(res); buckets[b][2] += L["prob"]
        status = "LOST" if lost else ("PENDING/UNKNOWN" if pending else "WON")
        print(f"  -> slip {status} ({lost} losing legs, {pending} ungraded, {voided} void)")
        if status != "PENDING/UNKNOWN":
            # expected landing = product of the non-void legs' stated probabilities
            p = math.prod(L["prob"] for L in e["legs"] if L.get("result") != "void")
            by_slip[label][0] += 1; by_slip[label][1] += int(status == "WON"); by_slip[label][2] += p
    if changed:
        with open(path, "w") as f:
            for e in entries:
                f.write(json.dumps(e) + "\n")
    n = len(graded)
    if not n:
        print("\nNothing gradeable yet."); return
    hits = sum(int(L["result"]) for L in graded); exp = sum(L["prob"] for L in graded)
    brier = sum((L["prob"] - int(L["result"])) ** 2 for L in graded) / n
    logloss = -sum(math.log(L["prob"] if L["result"] else 1 - L["prob"]) for L in graded) / n
    print("\n" + "=" * 64)
    print(f"SLIPS (compute vs luck): " + "  ".join(
        f"{k} {v[1]}/{v[0]} landed (luck-expected {v[2]:.2f})" for k, v in sorted(by_slip.items())))
    print(f"LEGS: {hits}/{n} won ({hits/n*100:.0f}%) vs {exp:.1f} expected ({exp/n*100:.0f}%)"
          f" | Brier {brier:.3f}  log loss {logloss:.3f} (lower is better)")
    print("  by sport:market:  " + "  ".join(f"{k} {v[1]}/{v[0]} (exp {v[2]:.1f})" for k, v in sorted(by_cat.items())))
    print("  by stated probability:  " + "  ".join(f"{k}: {v[1]}/{v[0]}" for k, v in sorted(buckets.items())))
    if n < 50:
        print(f"  NOTE: {n} legs is too few to change the system on. Treat as a sanity check until ~100+.")


def main():
    ap = argparse.ArgumentParser(description="SportyBet best-bet analyser (hard analysis)")
    ap.add_argument("--board", action="store_true")
    ap.add_argument("--code")
    ap.add_argument("--date")
    ap.add_argument("--target-odds", type=float, default=20.0)
    ap.add_argument("--max-per-market", type=int, default=3)
    ap.add_argument("--max-games", type=int, default=90)
    ap.add_argument("--include-cups", action="store_true", help="include cup ties (safer markets only)")
    ap.add_argument("--country", default="ng")
    ap.add_argument("--save", nargs="?", const=DEFAULT_LEDGER, help="append the slip to a ledger file")
    ap.add_argument("--grade", nargs="?", const=DEFAULT_LEDGER, help="settle logged slips vs ESPN results")
    ap.add_argument("--min-lead", type=int, default=45, help="skip games kicking off within N minutes")
    ap.add_argument("--exclude", action="append", default=[], metavar="TEXT",
                    help="drop any game whose name contains TEXT (repeatable) - use after a verification check")
    ap.add_argument("--leg-band", nargs=2, type=float, metavar=("LO", "HI"),
                    help="odds band per leg (default 1.20-1.75; 1.45-2.10 when target >= 50)")
    ap.add_argument("--sports", default="football,basketball,tennis",
                    help="comma list from: football, basketball, tennis (default: all three)")
    ap.add_argument("--settle", action="append", default=[], metavar='"MATCH=H-A"',
                    help='with --grade: settle a football/basketball game by hand, e.g. "Hungary vs Slovenia=76-88"')
    ap.add_argument("--daily", action="store_true",
                    help="build the three daily slips (safe ~2, ~100, ~1,000) from separate games")
    a = ap.parse_args()
    sports = tuple(s.strip().lower() for s in a.sports.split(",") if s.strip())
    bad = [s for s in sports if s not in SPORTS]
    if bad:
        ap.error(f"unknown sport(s): {', '.join(bad)}")
    global ODDS_LO, ODDS_HI, BIG_MODE, MIN_LEAD_MIN
    MIN_LEAD_MIN = a.min_lead
    EXCLUDE[:] = a.exclude
    if a.grade:
        manual = {}
        for s in a.settle:
            try:
                k, sc = s.rsplit("=", 1); hs, as_ = (int(x) for x in sc.split("-"))
                manual[k.strip()] = (hs, as_)
            except ValueError:
                ap.error(f'--settle wants "Match text=H-A", got {s!r}')
        grade_ledger(a.grade, manual); return
    if a.target_odds >= 50:
        BIG_MODE = True
        ODDS_LO, ODDS_HI = 1.45, 2.10
        a.max_per_market = max(a.max_per_market, 4)
    if a.leg_band:
        ODDS_LO, ODDS_HI = a.leg_band
    if a.code:
        tot, legs = load_code(a.code, a.country)
        if legs is None:
            sys.exit(f"Code load failed: {tot}")
        print(f"Code {a.code.upper()}: {len(legs)} legs | slip odds {tot}")
        for L in legs:
            print(f"  @{L['odds']!s:<5} {L['match'][:44]:44s} -> {L['pick']}")
        return
    if not a.board:
        ap.error("give --board or --code <CODE>")
    if a.daily:
        # scan once across the widest band any daily slip uses; each slip then filters to its own band
        ODDS_LO = min(s[2][0] for s in DAILY_SLIPS); ODDS_HI = max(s[2][1] for s in DAILY_SLIPS)
        a.max_per_market = max(a.max_per_market, 4)
    day, games, stats = scan_board(a.country, a.date, a.max_games, a.include_cups, sports)
    if not games:
        sys.exit("No games found for that day.")
    print(f"Slate: {day} (UTC) — {len(games)} games passed hard-analysis filters ({', '.join(sports)})")
    if a.daily:
        slips = build_daily(games, a.max_per_market, stats)
        if a.save:
            print()
            for label, target, slip in slips:
                if slip:
                    save_slip(slip, target, a.save, label)
        return
    slip = build(games, a.target_odds, a.max_per_market, stats)
    if a.save and slip:
        save_slip(slip, a.target_odds, a.save)


if __name__ == "__main__":
    main()
