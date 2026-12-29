#!/usr/bin/env python3
"""Collects everything and writes the files both apps read.

    python3 build.py [--out ../site/data] [--cache cache] [--offline]
"""
import argparse, datetime as dt, glob, gzip, json, os, re, shutil, sys, unicodedata
from collections import defaultdict
import fetch, model, startlists, times
from model import key, ordinal, v

HERE = os.path.dirname(os.path.abspath(__file__))
VERSION = 4          # raise this when the model changes, so it learns afresh
with open(os.path.join(HERE, "programmes.json")) as f_:
    PROGRAMMES = json.load(f_)["riders"]
STOP = set("the of de du des la le les van von der den and in men elite race classic tour gp grand prix cycliste uci cyclo cross world cup telenet "
           "superprestige x2o badkamers trofee cyclocross cyclo-cross championships national championship road junior juniors women a to from".split())


def plain(s):
    s = unicodedata.normalize("NFKD", s.replace("ø", "o").replace("Ø", "O").replace("ł", "l").replace("æ", "ae").replace("ß", "ss"))
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in s if not unicodedata.combining(c)).lower()).strip()


def tokens(s):
    t = {w for w in plain(s).split() if not re.fullmatch(r"\d+", w)}
    return (t - STOP) or t


def alike(a, b):
    x, y = tokens(a), tokens(b)
    return len(x & y) / max(1, min(len(x), len(y))) * (.7 + .3 * len(x & y) / max(1, len(x | y)))


def pretty(n):
    n = re.sub(r"\s+", " ", n).strip()
    n = re.sub(r"^\d{4}-\d{4} UCI Cyclo-cross World Cup #?\d*,?\s*", "World Cup ", n)
    n = re.sub(r"^\d{4} (?=.*Championship)", "", n)
    n = re.sub(r"\s*[-–]\s*Men( Elite)?$", "", n)
    n = re.sub(r"\s*\(Men & Women Junior\)", "", n)
    n = re.sub(r"^(Telenet|X[2²]O Badkamers) (Superprestige|Trofee)", r"\2", n)
    n = re.sub(r"\b(\d+)(Ste|De|E|Th)\b", lambda m: m[1] + m[2].lower(), n)
    n = n.replace("Rabobank ", "").replace("UCI Cycling World Championships - Road", "Road World Championships").replace("UCI Cyclo-cross World Championships", "Cyclo-cross World Championships")
    return n


def season(disc, iso):
    y, m = int(iso[:4]), int(iso[5:7])
    if disc == "road":
        return str(y)
    a = y if m >= 7 else y - 1
    return "%d-%02d" % (a, (a + 1) % 100)


def clock(s):
    s = int(round(s))
    return "%d:%02d" % (s // 60, s % 60) if s >= 60 else "%d s" % s


def how_won(kind, disc, rows, stage_race=False):
    """How it ended, read from the time gaps."""
    done = [r for r in rows if r[0]]
    if len(done) < 2:
        return None
    win, gap = done[0][1], done[1][4]
    if gap is None:
        return None
    if stage_race:
        return "%s won overall by %s" % (win, clock(gap)) if gap >= 1 else "%s won overall on the same time" % win
    if kind == "tt":
        return "%s was fastest by %s" % (win, clock(gap)) if gap >= 1 else "%s won by less than a second" % win
    if disc == "cx":
        return "%s finished alone, %s ahead" % (win, clock(gap)) if gap >= 4 else "%s won a close finish" % win
    if gap >= 5:
        return "%s finished alone, %s ahead" % (win, clock(gap))
    if gap >= 1:
        return "%s won by %s" % (win, clock(gap))
    n = sum(1 for r in done if r[4] is not None and r[4] < 1)
    kind = "a two-man sprint" if n == 2 else "a sprint of %d" % n if n < 12 else "a reduced bunch sprint (%d riders)" % n if n < 40 else "a bunch sprint"
    return "%s won %s" % (win, kind)


def link_editions(races, same):
    """For every race, last season's edition of it."""
    alias = {}
    for group in same:
        for n in group:
            alias[plain(n)] = group[0]
    name = lambda r: alias.get(plain(pretty(r["name"])), pretty(r["name"]))
    pools = defaultdict(list)
    for r in races:
        if r.get("rows") or r.get("stages"):
            pools[(r["disc"], r["cat"])].append(r)
    prev = {}
    for r in races:
        d, best, top = ordinal(r["start"]), None, 0
        for q in pools[(r["disc"], r["cat"])]:
            gap = d - ordinal(q["start"])
            if not 300 <= gap <= 430 or q["kind"] != r["kind"]:
                continue
            if r["cls"] in ("CM", "CC", "CN"):
                if q["cls"] != r["cls"] or (r["cls"] != "CM" and q["country"] != r["country"] and r["cls"] == "CN"):
                    continue
                s = 1 if r["cls"] != "CC" else alike(r["name"], q["name"])
            else:
                if q["country"] != r["country"] or q["cls"] in ("CM", "CC", "CN"):
                    continue
                s = max(alike(name(r), name(q)), alike(pretty(r["name"]), pretty(q["name"])))
            s -= abs(gap - 364) / 400
            if s > max(top, .42):
                best, top = q, s
        if best:
            prev[r["id"]] = best
    return prev


def earlier_editions(races, pool, prev, same):
    """For every race its earlier editions, newest first: {id: [(years ago, race)]}."""
    alias = {plain(n): group[0] for group in same for n in group}
    memo = {}

    def name(r):
        if r["name"] not in memo:
            memo[r["name"]] = alias.get(plain(pretty(r["name"])), pretty(r["name"]))
        return memo[r["name"]]
    groups, out = defaultdict(list), {}
    for q in pool:
        if q.get("rows"):
            groups[(q["disc"], q["cat"], q["kind"])].append((ordinal(q["start"]), q))
    for r in races:
        d, best, p, n = ordinal(r["start"]), {}, prev.get(r["id"]), 1
        while p and p.get("rows") and n < 5:       # the editions already linked one by one
            best[n], p, n = (9, p), prev.get(p["id"]), n + 1
        if r["cat"] == "ME" and r["cls"] not in ("CN", "CC"):
            for day, q in groups[(r["disc"], r["cat"], r["kind"])]:
                gap = d - day
                years = int(season(r["disc"], r["start"])[:4]) - int(season(q["disc"], q["start"])[:4])
                if years < 1 or (r["cls"] == "CM") != (q["cls"] == "CM") or q["cls"] in ("CN", "CC") or best.get(years, (0,))[0] == 9:
                    continue
                if r["cls"] != "CM" and q["country"] != r["country"]:
                    continue
                s = 1 if r["cls"] == "CM" else alike(name(r), name(q))
                s -= abs(gap - years * 365.25) / 400 * (.3 if q["start"][:4] in ("2020", "2021") else 1)      # many spring races moved to autumn
                if s > .5 and s > best.get(years, (0,))[0]:
                    best[years] = (s, q)
        out[r["id"]] = [(y, best[y][1]) for y in sorted(best)]
    return out


CATS = {"ME": "Elite", "MU": "U23", "MJ": "Juniors", "U17": "U17"}
LEVELS = {"1.UWT": "WorldTour", "2.UWT": "WorldTour", "1.Pro": "ProSeries", "2.Pro": "ProSeries", "CDM": "World Cup", "CM": "World championship",
          "CC": "Continental championship", "CN": "National championship", "1.Ncup": "Nations Cup", "2.Ncup": "Nations Cup"}


def tag(race):
    """The small text under a result: which category it was ridden in, and the level of the race."""
    c = race["cls"] or ""
    level = LEVELS.get(c) or (c if re.fullmatch(r"C[12]|[12]\.\d\w?", c) else "")
    if level.lower() in pretty(race["name"]).lower():      # "World Cup Tábor" already says it
        level = ""
    return " · ".join(x for x in (CATS[race["cat"]], level) if x)


class Form:
    def __init__(self, hist, disc):
        self.h, self.disc = hist, disc
        self.memo = {}

    def card(self, k, today):
        if k in self.memo:
            return self.memo[k]
        runs = [(d, n, x) for d, n, _, x in self.h.by.get(k, ()) if d <= today and self.h.events[n]["label"] != "GC"]
        by = defaultdict(list)
        for run in runs:
            by[season(self.disc, self.h.events[run[1]]["date"])].append(run)
        years = sorted(by)
        if not years:
            return None
        use = years[-1] if len(by[years[-1]]) >= 2 or len(years) == 1 else years[-2]
        gcs = [(d, n, x) for d, n, _, x in self.h.by[k] if d <= today and self.h.events[n]["label"] == "GC" and season(self.disc, self.h.events[n]["date"]) == use]
        ranks = [x[0] for _, _, x in by[use] + gcs if x[0]]

        def line(run):
            e = self.h.events[run[1]]
            lab = e["label"]
            return [e["date"], pretty(e["race"]["name"]) + (" · overall" if lab == "GC" else " · " + lab if lab else ""), run[2][0] or run[2][5] or "–", tag(e["race"])]
        worth = lambda run: -model.CLASS.get(self.h.events[run[1]]["race"]["cls"], .1) * v(run[2][0]) * (.5 if self.h.events[run[1]]["label"] not in ("", "GC") else 1)
        best = [r for r in sorted(by[use] + gcs, key=worth) if r[2][0] and r[2][0] <= 20][:4]
        last = runs[-1][2]
        # At championships riders wear their country's jersey; show the team they normally ride for.
        trade = next((x[3] for _, n, x in reversed(runs) if x[3] and self.h.events[n]["race"]["cls"] not in ("CM", "CC", "CN", "1.Ncup", "2.Ncup")), "")
        won = defaultdict(int)
        for _, n, x in by[use] + gcs:
            if x[0] == 1:
                won[self.h.events[n]["race"]["cat"]] += 1
        out = {"won": dict(won), "season": use, "days": len(by[use]), "wins": ranks.count(1), "podiums": sum(r <= 3 for r in ranks), "top10": sum(r <= 10 for r in ranks),
               "best": [line(r) for r in best], "last": [line(r) for r in runs[-5:]][::-1], "team": trade, "nat": last[2], "lastDay": runs[-1][0]}
        self.memo[k] = out
        return out


def eligible(cat, disc, born, date, nat, race):
    if race["cls"] == "CN" and nat != race["country"]:
        return False
    if born and cat != "ME":
        y = int(date[:4]) + (1 if disc == "cx" and int(date[5:7]) >= 7 else 0)
        age = y - born
        return 17 <= age <= 18 if cat == "MJ" else 19 <= age <= 22
    return cat == "ME"


def start_rates(hist, races, prev_of, past_of):
    """How often riders really turn up, from last season: by 'rode it last year' (2), 'rode it in the three years
    before' (1) or neither (0), and by 'raced in the last two weeks'."""
    n, hit = defaultdict(int), defaultdict(int)
    for r in races:
        p = prev_of.get(r["id"])
        if not p:
            continue
        day, there, before = ordinal(r["start"]), {key(x) for x in r["rows"]}, {key(x) for x in p["rows"]}
        earlier = {key(x) for y, q in past_of[r["id"]] if y <= 4 for x in q["rows"]}
        for k, runs in hist.by.items():
            past = [d for d, *_ in runs if day - 200 < d < day]
            if not past or sum(q for d, _, q, _ in runs if d < day) < .25:
                continue
            c = (2 if k in before else int(k in earlier), day - past[-1] <= 14)
            n[c] += 1
            hit[c] += k in there
    rate = lambda cs: (sum(hit[c] for c in cs) + 1) / (sum(n[c] for c in cs) + 4)
    out = {(a, b): rate([(a, b)]) for a in (0, 1, 2) for b in (True, False)}
    out.update({(a, None): rate([(a, True), (a, False)]) for a in (0, 1, 2)})
    return out


def attach_lists(coming, crosses, lists):
    """Gives every coming race its official start list, if there is one."""
    for r in coming:
        r.pop("list", None)
        if r["id"] in crosses:
            r["list"] = crosses[r["id"]]
            continue
        for l in lists:
            if not r["start"] <= l["date"] <= r["end"] or r["country"] != "BEL":
                continue
            if r["disc"] == "cx" and r["cls"] == "CN":
                text = startlists.championship(l["text"], l["date"]).get((l["date"], r["cat"]))
                if text:
                    r["list"] = {"text": text, "url": l.get("url")}
            elif r["disc"] == "road" and r["cat"] == "ME" and l["date"] == r["start"] and alike(l["name"], r["name"]) > .6:
                r["list"] = {"text": l["text"], "url": l.get("url")}


def starters(race, known):
    """The riders on the official start list, or None when there is no list yet."""
    if not race.get("list"):
        return None
    if "who" not in race["list"]:
        text, got = " %s " % plain(race["list"]["text"]), set()
        for k in known:
            w = plain(k[0]).split()      # lists write the family name first
            if any(" %s " % " ".join(w[i:] + w[:i]) in text for i in range(1, len(w))):
                got.add(k)
        race["list"]["who"] = got if len(got) >= (8 if race["disc"] == "cx" else 20) else None
    return race["list"]["who"]


def announced(name, race):
    """True or False when the rider has said they will or will not start, else None."""
    for p in PROGRAMMES:
        if p["name"] == name and p["disc"] == race["disc"] and p["from"] <= race["start"] <= p["to"] and race["cat"] == "ME":
            if race["start"] in p["yes"]:
                return True
            if p["only"] and race["start"] not in p["maybe"]:
                return False
    return None


def predict(race, prev, like, hist, form, w, rates, today, retired, past=()):
    # A new venue has no last edition; the newest race of the same rank then stands in for it.
    model_race = prev if prev and prev.get("rows") else like
    near = ordinal(race["start"]) - today <= 14
    day = min(ordinal(race["start"]), today + 1)
    listed = starters(race, hist.by)
    near = near or listed is not None
    before = {key(x) for x in model_race["rows"]} if model_race else set()
    earlier = {key(x) for y, q in past if y <= 4 for x in q["rows"]}
    chance, elite = {}, race["cat"] == "ME"
    for k, runs in hist.by.items():
        if k[0] in retired or (listed is not None and k not in listed):
            continue
        last = runs[-1]
        if not eligible(race["cat"], race["disc"], k[1], race["start"], last[3][2], race):
            continue
        if today - last[0] > (75 if race["disc"] == "cx" and today - ordinal("%d-11-15" % dt.date.fromordinal(today).year) > 0 else 240):
            continue
        if elite and k not in before and not any(hist.events[n]["race"]["cat"] == "ME" for _, n, _, _ in runs[-12:]):
            continue
        said = announced(k[0], race) if listed is None else None
        if said is False:
            continue
        if said:
            chance[k] = .97
        elif listed is None and race["cls"] in ("CN", "CM", "CC"):
            chance[k] = .9 if k in before else .6
        else:
            chance[k] = 1.0 if listed is not None else rates[(2 if k in before else int(k in earlier), today - last[0] <= 14 if near else None)]
    if len(chance) < 5:
        return None
    if len(chance) > 350:      # riders with next to no results cannot reach the list anyway
        level = lambda k: sum(model.strength(hist, k, day)[1:])
        top = set(sorted(chance, key=level, reverse=True)[:350])
        chance = {k: c for k, c in chance.items() if k in top or k in before}
    f = model.features(hist, chance, day, model_race["rows"] if model_race else None,
                       [(y, q["rows"]) for y, q in past] or ([(1, model_race["rows"])] if model_race else []))
    ks = sorted(f, key=lambda k: -(f[k][1] + f[k][3] + f[k][4] + 2 * f[k][6]))[:150]
    w = w[0] if near else w[1]
    u = [model.dot(w, f[k]) + model.math.log(chance[k]) for k in ks]
    p = model.softmax(u)
    ranked = sorted(zip(p, ks), reverse=True)
    prev_rank = {key(x): x[0] for x in prev["rows"]} if prev and prev.get("rows") else {}
    here = defaultdict(list)       # every start in this race: [year, rank or status]
    for _, q in past:
        for x in q["rows"]:
            if x[5] != "DNS":
                here[key(x)].append([int(q["start"][:4]), x[0] or x[5] or "–"])

    def person(q, k):
        c = dict(form.card(k, today))
        c.pop("lastDay")
        won = c.pop("won")
        if set(won) - {race["cat"]}:      # wins against riders of another category: say so
            c["winsIn"] = split(won)
        age = int(race["start"][:4]) - k[1] if k[1] else None
        return {"name": k[0], "age": age, "pct": round(100 * q, 1), "prev": prev_rank.get(k), "here": here.get(k, []), **c}
    small = lambda x: CATS[x] if CATS[x][0] == "U" else CATS[x].lower()
    split = lambda won: "all " + small(next(iter(won))) if len(won) == 1 else ", ".join("%d %s" % (won[x], small(x)) for x in CATS if won.get(x))
    favs = [person(q, k) for q, k in ranked[:10]]
    # To watch: outside the first five, with a reason that comes straight from the results.
    watch, used = [], {f_["name"] for f_ in favs[:5]}

    def pick(why, score, pool, floor):
        for s, q, k in sorted(((score(k), q, k) for q, k in pool if k[0] not in used), key=lambda t: -t[0])[:1]:
            if s > floor:
                used.add(k[0])
                watch.append({**person(q, k), "why": why(k)})
    recent = lambda k, a, b: sum(x for d, _, x, _ in hist.by[k] if hist.by[k][-1][0] - b < d <= hist.by[k][-1][0] - a)
    pool = [(q, k) for q, k in ranked[5:26] if q >= max(.003, ranked[0][0] / 60)]
    suits = sorted(f[k][3] for _, k in ranked[:26])[len(ranked[:26]) // 2]
    fits = [(q, k) for q, k in pool if f[k][3] >= suits]
    racing = near and today - max(hist.by[k][-1][0] for _, k in ranked[:20]) < 21
    s_of = lambda k: form.card(k, today)
    pick(lambda k: "Finished %s here last time" % ordinal_word(prev_rank[k]), lambda k: 30 - prev_rank.get(k, 99) if prev_rank.get(k) else -1, pool, 19)
    if racing:       # out of season, "lately" says nothing
        pick(lambda k: "Getting better: stronger results in the last six weeks than the six before", lambda k: recent(k, 0, 42) - 1.3 * recent(k, 42, 84), pool, .15)
    if elite:
        limit = int(race["start"][:4]) - 22
        pick(lambda k: "Only %d and already in the mix" % (int(race["start"][:4]) - k[1]), lambda k: f[k][1] if k[1] and k[1] >= limit else -99, fits, -2.6)
    pick(lambda k: "Does well in races like this one", lambda k: f[k][3], pool, -2.5)
    pick(lambda k: "%d wins in %s" % (s_of(k)["wins"], s_of(k)["season"]) + (" (%s)" % split(s_of(k)["won"]) if set(s_of(k)["won"]) - {race["cat"]} else ""), lambda k: s_of(k)["wins"], fits, 2)
    return {"favs": favs, "watch": watch[:5], "basis": "startlist" if listed is not None else "expected", "early": not near}


def ordinal_word(n):
    return "%d%s" % (n, "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th"))


def series_keys(races, prev, same):
    """A name for a race that stays the same every year, so a starred race stays starred."""
    alias = {plain(n): group[0] for group in same for n in group}
    memo = {}

    def look(r):
        if r["id"] not in memo:
            p = prev.get(r["id"])
            if p:
                memo[r["id"]] = look(p)
            else:
                n = pretty(r["name"])
                n = r["cls"] if r["cls"] in ("CN", "CM") else plain(alias.get(plain(n), n)).replace(" ", "-")
                memo[r["id"]] = "%s.%s.%s.%s.%s" % (r["disc"], r["cat"], r["kind"], "" if r["cls"] == "CM" else r["country"], n)
        return memo[r["id"]]
    return {r["id"]: look(r) for r in races}


def rider_races(index, everything, prev, done, hist, retired, today):
    """Which riders are in which race: the finishers of past races, the expected starters of coming ones."""
    where = {e["id"]: i for i, e in enumerate(index)}
    people = {}

    def person(x):
        return people.setdefault(x[1] + "|" + x[2], {"team": ["", ""], "done": [], "up": []})
    for r in everything:
        i = where.get(r["id"])
        if i is None or r["cat"] == "U17":      # riders this young are not tracked
            continue
        if not index[i]["up"]:
            seen = set()
            for x in r["rows"] + [x for s in r.get("stages") or [] for x in s["rows"]]:
                if x[1] + x[2] in seen:
                    continue
                seen.add(x[1] + x[2])
                who = person(x)
                final = x if x in r["rows"] else None
                who["done"].append([i, (final[0] or final[5] or "–") if final else "–"])
                if x[3] and r["cls"] not in ("CM", "CC", "CN", "1.Ncup", "2.Ncup") and r["start"] >= who["team"][0]:
                    who["team"] = [r["start"], x[3]]
            continue
        listed = starters(r, hist[r["disc"]].by)
        if listed:
            for k in listed:
                person(hist[r["disc"]].by[k][-1][3])["up"].append([i, 1])
            continue
        p = prev.get(r["id"])
        if not p and r["disc"] == "cx" and r["cls"] != "CN":
            p = max((q for q in done if q["disc"] == "cx" and q["cat"] == r["cat"] and q["cls"] == r["cls"] and q["rows"]), key=lambda q: q["start"], default=None)
        rows = [x for x in (p or {}).get("rows", []) if x[1] not in retired and announced(x[1], r) is not False]
        for x in rows:
            person(x)["up"].append([i, 0])
        for who in {q["name"] for q in PROGRAMMES} - {x[1] for x in rows}:
            if announced(who, r):
                person(next(runs[-1][3] for k, runs in hist[r["disc"]].by.items() if k[0] == who))["up"].append([i, 0])
    out = []
    for k, w in people.items():
        ranks = [d[1] for d in w["done"] if isinstance(d[1], int)]
        if ranks and min(ranks) <= 30:
            name, nat = k.split("|")
            out.append([name, nat, w["team"][1], w["done"], sorted(w["up"]), sum(model.v(x) for x in ranks)])
    out.sort(key=lambda x: -x[5])
    return [x[:5] for x in out]


def slim(rows, n=50):
    return [[r[0] or r[5] or "–", r[1], r[2], r[3], r[4]] for r in rows if r[0]][:n]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(HERE, "..", "site", "data"))
    ap.add_argument("--cache", default=os.path.join(HERE, "cache"))
    ap.add_argument("--offline", action="store_true", help="use only what was downloaded before")
    ap.add_argument("--no-u17", action="store_true", help="leave out the U17 (nieuwelingen) races completely; used for the public site")
    a = ap.parse_args()
    os.makedirs(a.cache, exist_ok=True)
    log = lambda s: print(s, flush=True)
    today = dt.date.today()
    snap = os.path.join(a.cache, "coming.json.gz")
    notes, starts = [], {}
    if a.offline:
        done, older = [], []
        for p in glob.glob(os.path.join(a.cache, "older-*.gz")):
            with gzip.open(p, "rt") as f:
                older += [r for k, rs in json.load(f).items() if k != "complete" for r in rs]
        for p in glob.glob(os.path.join(a.cache, "road-*.gz")) + glob.glob(os.path.join(a.cache, "cx-*.gz")):
            with gzip.open(p, "rt") as f:
                done += [r for rs in json.load(f).values() for r in rs]
        with gzip.open(snap, "rt") as f:
            coming, youth, lists, *more = json.load(f)
        crosses = more[0] if more else {}
    else:
        done = fetch.finished(a.cache, today, log)
        older = fetch.older_editions(a.cache, today, log)
        coming = fetch.upcoming(a.cache, today, log)
        try:
            youth, lists = fetch.belgian(a.cache, today, log, not a.no_u17)
        except Exception as e:
            log("Belgian Cycling did not answer: %s" % e)
            notes.append("Belgian Cycling could not be reached, so Belgian youth races may be out of date.")
            youth, lists = [], []
            if os.path.exists(snap):
                with gzip.open(snap, "rt") as f:
                    _, youth, lists, *_ = json.load(f)
        crosses = startlists.collect(coming, today, plain, log)
        fetch.write_gz(snap, [coming, youth, lists, crosses])
        try:
            starts = times.collect(coming, youth, today, plain, alike, log)
        except Exception as e:
            log("No new start times: %s" % e)
    if a.no_u17:
        youth = [r for r in youth if r["cat"] != "U17"]
    times.apply(coming + youth, times.keep(a.cache, starts, today))
    attach_lists(coming, crosses, lists)
    make(done, coming, youth, today, a.out, a.cache, notes, log, not a.no_u17, older)


def learned(cache, today):
    """Learning takes a minute, so it is redone once a week and kept in between."""
    try:
        with open(os.path.join(cache, "weights.json")) as f:
            w = json.load(f)
        if w["version"] == VERSION and (today - dt.date.fromisoformat(w["day"])).days < 7:
            return w
    except (OSError, ValueError, KeyError):
        pass
    return None


def make(done, coming, youth, today, out, cache, notes, log, u17=True, older=()):
    with open(os.path.join(HERE, "overrides.json")) as f:
        over = json.load(f)
    with open(os.path.join(HERE, "moments.json")) as f:
        moments = json.load(f)
    iso, tday = today.isoformat(), today.toordinal()
    done = [r for r in done if r.get("rows") or r.get("stages")]
    known = over["names"]
    def names(rows):
        for x in rows:
            x[1] = known.get(x[1], x[1])
            if x[2] == "BEL":
                x[1] = re.sub(r" de ", " De ", x[1])
    for r in youth:
        names(r["rows"])
    older = [r for r in older if r.get("rows")]
    for r in done + older:
        r.setdefault("rows", [])
        for part in [r, *r.get("stages", [])]:
            names(part["rows"])
    byday = defaultdict(list)
    for r in done:
        byday[(r["start"], r["cat"], r["disc"])].append(r)
    same = lambda r: any(alike(q["name"], r["name"]) > .6 for q in byday[(r["start"], r["cat"], r["disc"])])
    youth = [r for r in youth if not same(r)]
    coming = [r for r in coming if r["end"] >= iso and not same(r)]
    ydone, yup = [r for r in youth if r["start"] < iso], [r for r in youth if r["start"] >= iso]
    upday = {(r["start"], r["cat"]) for r in coming if r["country"] == "BEL"}
    yup = [r for r in yup if (r["start"], r["cat"]) not in upday]
    everything = done + coming + youth
    prev_of = link_editions(everything, over["same_race"])
    keys = series_keys(everything, prev_of, over["same_race"])
    past_of = earlier_editions(everything, done + older, prev_of, over["same_race"])
    log("Last year's edition found for %d of %d coming races" % (sum(r["id"] in prev_of for r in coming), len(coming)))

    W, rates, hist, form, score = {}, {}, {}, {}, {}
    saved = learned(cache, today)
    for disc in ("road", "cx"):
        hist[disc] = model.History([r for r in done if r["disc"] == disc])
        hist[disc].career = model.History([r for r in done + older if r["disc"] == disc])
    hist["cx"].other = hist["road"]
    for disc in ("road", "cx"):
        mine = [r for r in done if r["disc"] == disc]
        form[disc] = Form(hist[disc], disc)
        # Learn from every race with two months of results before it.
        start = (dt.date.fromisoformat(min(r["start"] for r in mine)) + dt.timedelta(days=59)).isoformat()
        fits = {"day": lambda r: r["kind"] == "day" and r["cat"] == "ME" and r["cls"] in ("1.UWT", "1.Pro", "1.1", "CDM", "C1", "CM"),
                "stage": lambda r: r["kind"] == "stage" and r["cat"] == "ME" and r["cls"] in ("2.UWT", "2.Pro", "2.1"),
                "young": lambda r: r["kind"] == "day" and r["cat"] in ("MJ", "MU") and r["cls"] != "CN"}
        for name, ok in fits.items():
            cross = disc == "cx" and name == "day"      # few races a winter, so learn from two of them
            races = [r for r in mine if ok(r) and (r["start"] >= (today - dt.timedelta(days=780)).isoformat() if cross else r["start"] >= start and past_of[r["id"]])]
            races.sort(key=lambda r: (r["start"], r["id"]))
            if len(races) < 12:
                continue
            tag = disc + " " + name
            if saved and tag in saved["w"]:
                W[disc, name], W[disc, name + " early"] = saved["w"][tag]
                score[tag] = saved["score"][tag]
                rates[disc, name] = {(a, None if b == "any" else b): x for a, b, x in saved["rates"][tag]}
                continue
            cols = model.CROSS if cross else model.YOUNG if name == "young" else model.USUAL
            W[disc, name], score[disc + " " + name] = model.train(hist[disc], races, prev_of, cols=cols, past_of=past_of)
            W[disc, name + " early"], early = model.train(hist[disc], races, prev_of, lead=100, cols=cols, past_of=past_of)
            log("  100 days ahead: %s" % early)
            rates[disc, name] = start_rates(hist[disc], races[-60:], prev_of, past_of)
            log("Win model %s/%s: %s" % (disc, name, score[disc + " " + name]))

    if not saved:
        with open(os.path.join(cache, "weights.json"), "w") as f:
            json.dump({"version": VERSION, "day": iso, "score": score, "w": {d + " " + n: [W[d, n], W[d, n + " early"]] for d, n in W if "early" not in n},
                       "rates": {d + " " + n: [[a, "any" if b is None else b, x] for (a, b), x in q.items()] for (d, n), q in rates.items()}}, f)

    def moment(r):
        if r["cat"] != "ME":
            return None
        for m in moments:
            if abs(ordinal(m["date"]) - ordinal(r["start"])) <= 1 and plain(m["match"]) in plain(r["name"]) + " " + ("world championships" if r["cls"] == "CM" else "") and r["kind"] == "day":
                return {k: m[k] for k in ("km", "where", "text", "source", "url")}

    def result(r):
        lim = 10 if r["cat"] == "U17" else 50
        o = {"name": pretty(r["name"]), "date": r["end"], "how": how_won(r["kind"], r["disc"], r["rows"], r["kind"] == "stage"), "moment": moment(r),
             "rows": slim(r["rows"], lim), "finishers": sum(1 for x in r["rows"] if x[0]), "starters": len(r["rows"])}
        if r.get("sheet"):
            o["sheet"] = r["sheet"]
        if r.get("stages"):
            o["stages"] = [{"label": s["label"], "date": s["date"], "how": how_won("tt" if s["type"] in ("ITT", "TTT") else "day", r["disc"], s["rows"]), "rows": slim(s["rows"], 10)} for s in r["stages"]]
        return o

    tmp = out.rstrip("/") + ".new"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(os.path.join(tmp, "race"))
    index, cut = [], (today - dt.timedelta(days=400)).isoformat()
    retired = set(over["retired"])
    for r in sorted(everything, key=lambda r: (r["start"], r.get("clock") or "99", r["id"])):
        up = r in coming or r in yup if r["end"] >= iso else False
        if r["end"] < cut or (r["cat"] == "U17" and not up and not r.get("rows") and not r.get("sheet")):
            continue
        p = prev_of.get(r["id"])
        e = {"id": r["id"], "key": keys[r["id"]], "name": pretty(r["name"]), "disc": r["disc"], "cat": r["cat"], "cls": r["cls"], "country": r["country"],
             "start": r["start"], "end": r["end"], "kind": r["kind"], "up": up,
             "big": r["cls"] in ("1.UWT", "2.UWT", "1.Pro", "2.Pro", "CM", "CC", "CDM", "C1", "1.Ncup", "2.Ncup") or r["cat"] == "U17" or bool(r.get("series"))
                    or (r["cls"] == "CN" and r["country"] in ("BEL", "NED", "FRA", "ITA", "ESP", "GBR", "GER", "DEN"))}
        full = {**e, "series": r.get("series") or "", "venue": r.get("venue") or ""}
        if up and r.get("clock"):
            e["time"] = full["time"] = r["clock"]
            full["timeUrl"] = r["timeUrl"]
        if r.get("url"):
            full["link"] = "https://www.uci.org" + r["url"]
        if up:
            kind = "young" if r["cat"] in ("MJ", "MU") else "stage" if r["kind"] == "stage" else "day"
            like = max((q for q in done if q["disc"] == "cx" and r["disc"] == "cx" and q["cat"] == r["cat"] and q["cls"] == r["cls"] and q["cls"] != "CN" and q["rows"]),
                       key=lambda q: q["start"], default=None)
            if r["cat"] != "U17" and r["kind"] != "tt" and (r["disc"], kind) in W:
                g = predict(r, p, like, hist[r["disc"]], form[r["disc"]], (W[r["disc"], kind], W[r["disc"], kind + " early"]), rates[r["disc"], kind], tday, retired, past_of[r["id"]])
                if g:
                    full.update(g)
                    e["fav"] = [g["favs"][0]["name"], g["favs"][0]["pct"]]
                    if g["basis"] == "startlist":
                        e["list"] = True
                        full["listUrl"], full["listed"] = r["list"]["url"], len(starters(r, hist[r["disc"]].by))
        else:
            full["result"] = result(r)
            w = full["result"]["rows"]
            if w:
                e["win"], e["nat"] = w[0][1], w[0][2]
            if full["result"]["moment"]:
                e["moment"] = True
        if p:
            full["last"] = result(p)
        index.append(e)
        with open(os.path.join(tmp, "race", r["id"] + ".json"), "w") as f:
            json.dump(full, f, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(tmp, "riders.json"), "w") as f:
        json.dump(rider_races(index, everything, prev_of, done, hist, retired, tday), f, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(tmp, "index.json"), "w") as f:
        json.dump({"made": dt.datetime.now().astimezone().isoformat(timespec="minutes"), "score": score, "u17": u17, "notes": notes, "races": index}, f, ensure_ascii=False, separators=(",", ":"))
    if os.path.isdir(out) and os.listdir(out) and not os.path.exists(os.path.join(out, "index.json")):
        raise SystemExit("%s holds other files; not replacing it" % out)
    old = out.rstrip("/") + ".old"
    shutil.rmtree(old, ignore_errors=True)
    if os.path.exists(out):
        os.rename(out, old)
    os.rename(tmp, out)
    shutil.rmtree(old, ignore_errors=True)
    log("Done: %d races, %d still to come" % (len(index), sum(e["up"] for e in index)))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("Update failed: %s" % e, file=sys.stderr)
        raise
