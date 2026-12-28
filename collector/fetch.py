"""Downloads race calendars and results. Standard library only.

Sources: the UCI's public calendar and results pages, and Belgian Cycling's
calendar for the youngest categories. Finished races are cached, so a normal
refresh only asks for what is new.
"""
import concurrent.futures as cf, datetime as dt, gzip, html, json, os, re, shutil, subprocess, tempfile, threading, time
import urllib.error, urllib.parse, urllib.request

UA = "CyclingRaceApp/1.0 (personal hobby project)"
ROAD, CX = 10, 3
CATS = {"Men Elite": "ME", "Men Under 23": "MU", "Men Junior": "MJ", "Men U23": "MU", "Men Juniors": "MJ"}
CAT_IDS = {"ME": 22, "MU": 26, "MJ": 24}
WORKERS = 4          # gentle on the UCI's server
KEEP_RESULTS = 200


def http(url, data=None, tries=3):
    req = urllib.request.Request(url, data, {"User-Agent": UA, "X-Requested-With": "XMLHttpRequest"})
    for i in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 404) or i == tries - 1:
                raise
        except Exception:
            if i == tries - 1:
                raise
        time.sleep(1.5 * (i + 1))


def uci(ep, **d):
    d = {"take": 800, "skip": 0, "page": 1, "pageSize": 800, **d}
    r = json.loads(http("https://dataride.uci.ch/iframe/%s/" % ep, urllib.parse.urlencode(d).encode()))
    return r if isinstance(r, list) else r["data"]


def day(s):
    """'/Date(ms)/' is midnight in Switzerland, so step to midday before taking the date."""
    ms = int(re.search(r"-?\d+", s).group())
    return (dt.datetime(1970, 1, 1) + dt.timedelta(milliseconds=ms, hours=12)).date().isoformat()


def seconds(t):
    t = t.strip().lstrip("+").replace(",", ".")
    if not re.fullmatch(r"[\d:.]+", t):
        return None
    m = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", t)
    if m:      # some federations write 4.08.51 (hours) and others 42.36.124 (minutes)
        hours = int(m[1]) < 10 and len(m[3]) < 3 and int(m[3]) < 60
        t = "%s:%s%s%s" % (m[1], m[2], ":" if hours else ".", m[3])
    try:
        parts = [float(p or 0) for p in t.split(":")]
    except ValueError:
        return None
    s = 0.0
    for p in parts:
        s = s * 60 + p
    return s


def tidy(name):
    """'VAN AERT Wout' -> 'Wout van Aert'."""
    words = name.split()
    last = [w for w in words if w.upper() == w and len(w.strip(".'’-")) > 0]
    first = [w for w in words if w not in last]
    if not first or not last:
        return name.title()
    small = {"VAN", "DE", "DER", "DEN", "DI", "DA", "DEL", "DELLA", "DU", "VON", "TER", "TEN", "LA", "LE", "DOS", "'T"}
    out = []
    for i, w in enumerate(last):
        if w in small and i < len(last) - 1:
            out.append(w.lower())
        else:
            c = re.sub(r"(^|[-'’])(\w)", lambda m: m[1] + m[2].upper(), w.lower())
            out.append(re.sub(r"^Mc(\w)", lambda m: "Mc" + m[1].upper(), c))
    return " ".join(first + out)


def rows(results):
    """Compact rows: [rank|None, name, nation, team, gap seconds|None, status, birth year]."""
    out, win = [], None
    for r in results[:KEEP_RESULTS]:
        name = r.get("DisplayName") or ""
        if not name:
            continue
        rank = int(r["Rank"]) if str(r.get("Rank") or "").isdigit() else None
        val, gap = r.get("ResultValue") or "", None
        sec = seconds(val) if val else None
        if sec is not None:
            if rank == 1 and win is None:
                win, gap = sec, 0
            elif val.strip().startswith("+") or win is None or sec < win * 0.5:
                gap = sec
            else:
                gap = sec - win
        born = None
        if r.get("BirthDate"):
            y = int(day(r["BirthDate"])[:4])
            born = y if 1960 < y < 2016 else None
        out.append([rank, tidy(name), (r.get("NationName") or "").strip(), (r.get("TeamName") or "").strip(),
                    None if gap is None else round(gap, 1), r.get("Irm") or "", born])
    return out, win


def competition(disc, c, only=None, overall=False):
    """One finished UCI competition -> list of races we follow. `overall` skips the stages."""
    base = {"comp": c["CompetitionId"], "disc": "road" if disc == ROAD else "cx", "name": c["CompetitionName"].strip(),
            "cls": c["ClassCode"], "country": c["CountryIsoCode3"]}
    races = uci("Races", disciplineId=disc, competitionId=c["CompetitionId"])
    out, stage_races = [], {}
    is_stage = c["ClassCode"].startswith("2.")
    for r in races:
        cat = CATS.get(r["CategoryCode"])
        if not cat or r["RaceTypeCode"] in ("TTM", "CRO-TR") or (only and cat != only):
            continue
        if overall and is_stage and "final" not in r["RaceName"].lower():
            continue
        ev = uci("Events", disciplineId=disc, raceId=r["Id"])
        ev = [e for e in ev if not e["IsTeamEvent"]]
        final = "final" in r["RaceName"].lower()
        want = [e for e in ev if ("General" in e["EventName"] if (final or not is_stage) else e["EventName"].startswith("Stage Classification"))]
        if not want and (not is_stage) and ev:
            want = ev[:1]
        if not want:
            continue
        res, win = rows(uci("Results", disciplineId=disc, eventId=want[0]["EventId"]))
        if not res:
            continue
        item = {"label": r["RaceName"].strip(), "date": day(r["StartDate"]), "type": r["RaceTypeCode"], "time": win, "rows": res}
        if is_stage:
            s = stage_races.setdefault(cat, {**base, "id": "%s-%s" % (c["CompetitionId"], cat), "cat": cat, "kind": "stage",
                                             "start": day(c["StartDate"]), "end": day(c["EndDate"]), "stages": []})
            if final:
                s["rows"], s["time"] = res, win
            else:
                s["stages"].append(item)
        else:
            out.append({**base, "id": "%s-%s" % (c["CompetitionId"], r["Id"]), "cat": cat,
                        "kind": "tt" if r["RaceTypeCode"] in ("ITT", "TTT") else "day",
                        "start": item["date"], "end": item["date"], "time": win, "rows": res})
    for s in stage_races.values():
        s["stages"].sort(key=lambda x: (x["date"], x["label"]))
        out.append(s)
    return out


def season_races(cache, disc, year, sid, today, log):
    path = os.path.join(cache, "%s-%s.json.gz" % ("road" if disc == ROAD else "cx", year))
    old = {}
    if os.path.exists(path):
        with gzip.open(path, "rt") as f:
            old = json.load(f)
    comps = {}
    for cat in CAT_IDS.values():
        f = {}
        for i, (k, v) in enumerate((("RaceTypeId", 0), ("CategoryId", cat), ("SeasonId", sid))):
            f["filter[filters][%d][field]" % i], f["filter[filters][%d][value]" % i] = k, v
        for c in uci("Competitions", disciplineId=disc, **{"sort[0][field]": "StartDate", "sort[0][dir]": "desc"}, **f):
            comps[c["CompetitionId"]] = c
    fresh = (today - dt.timedelta(days=10)).isoformat()
    todo = [c for c in comps.values()
            if day(c["StartDate"]) <= today.isoformat() and (str(c["CompetitionId"]) not in old or day(c["EndDate"]) >= fresh)]
    log("%s %s: %d competitions, %d to fetch" % ("Road" if disc == ROAD else "Cyclo-cross", year, len(comps), len(todo)))
    failed = 0
    with cf.ThreadPoolExecutor(WORKERS) as pool:
        jobs = {pool.submit(competition, disc, c): c for c in todo}
        for j in cf.as_completed(jobs):
            try:
                old[str(jobs[j]["CompetitionId"])] = j.result()
            except Exception as e:
                failed += 1
                log("  skipped %s: %s" % (jobs[j]["CompetitionName"], e))
    if todo:
        write_gz(path, old)
    if todo and failed == len(todo):
        raise RuntimeError("the UCI results service did not answer")
    return [r for rs in old.values() for r in rs]


OLDER = 6            # seasons before the ones we have in full
OLD_CLASSES = {ROAD: ("1.UWT", "2.UWT", "1.Pro", "2.Pro", "CM"), CX: ("CDM", "C1", "CM")}


def older_editions(cache, today, log):
    """Elite results of the bigger races in earlier seasons, to know who does well in a race year after year.
    These never change, so each season is fetched once."""
    out = []
    for disc in (ROAD, CX):
        seasons = json.loads(http("https://dataride.uci.ch/iframe/GetDisciplineSeasons/?disciplineId=%d" % disc))
        for s in seasons[3:3 + OLDER]:
            path = os.path.join(cache, "older-%s-%s.json.gz" % ("road" if disc == ROAD else "cx", s["Year"]))
            old = {}
            if os.path.exists(path):
                with gzip.open(path, "rt") as f:
                    old = json.load(f)
            if not old.get("complete"):
                f = {}
                for i, (k, v) in enumerate((("RaceTypeId", 0), ("CategoryId", CAT_IDS["ME"]), ("SeasonId", s["Id"]))):
                    f["filter[filters][%d][field]" % i], f["filter[filters][%d][value]" % i] = k, v
                comps = [c for c in uci("Competitions", disciplineId=disc, **{"sort[0][field]": "StartDate", "sort[0][dir]": "desc"}, **f) if c["ClassCode"] in OLD_CLASSES[disc] and str(c["CompetitionId"]) not in old]
                failed = 0
                with cf.ThreadPoolExecutor(WORKERS) as pool:
                    jobs = {pool.submit(competition, disc, c, "ME", True): c for c in comps}
                    for j in cf.as_completed(jobs):
                        try:
                            old[str(jobs[j]["CompetitionId"])] = j.result()
                        except Exception as e:
                            failed += 1
                            log("  skipped %s: %s" % (jobs[j]["CompetitionName"], e))
                log("Earlier editions %s %s: %d fetched, %d failed" % ("road" if disc == ROAD else "cyclo-cross", s["Year"], len(comps) - failed, failed))
                if not failed:
                    old["complete"] = True
                write_gz(path, old)
            out += [r for k, rs in old.items() if k != "complete" for r in rs]
    return out


def write_gz(path, obj):
    tmp = path + ".tmp"
    with gzip.open(tmp, "wt") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


def finished(cache, today, log):
    out = []
    for disc in (ROAD, CX):
        seasons = json.loads(http("https://dataride.uci.ch/iframe/GetDisciplineSeasons/?disciplineId=%d" % disc))
        for s in seasons[:3]:
            out += season_races(cache, disc, s["Year"], s["Id"], today, log)
    return out


# ---- what is still to come ----

ROAD_CLASSES = ["1.UWT", "2.UWT", "1.Pro", "2.Pro", "1.1", "2.1", "1.2", "2.2", "1.2U", "2.2U", "1.Ncup", "2.Ncup", "CM", "CC", "CN"]
CX_CLASSES = ["CDM", "C1", "C2", "CM", "CC", "CN"]
MONTHS = {m: i + 1 for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split())}


def span(text):
    """'11 Dec - 20 Dec 2026', '29 Dec 2026 - 02 Jan 2027' or '12 Apr 2026' -> two ISO dates."""
    p = re.findall(r"(\d{1,2}) (\w{3})\w*(?: (\d{4}))?", text)
    y = int(p[-1][2])
    end = dt.date(y, MONTHS[p[-1][1]], int(p[-1][0]))
    a = p[0]
    sy = int(a[2]) if a[2] else (y - 1 if MONTHS[a[1]] > end.month else y)
    return dt.date(sy, MONTHS[a[1]], int(a[0])).isoformat(), end.isoformat()


def details(url):
    page = http("https://www.uci.org" + url).decode()
    for m in re.finditer(r'data-props="([^"]*competitionDetails[^"]*)"', page):
        return json.loads(html.unescape(m.group(1)))
    return {}


def upcoming(cache, today, log):
    path = os.path.join(cache, "details.json.gz")
    known = {}
    if os.path.exists(path):
        with gzip.open(path, "rt") as f:
            known = json.load(f)
    jobs = [(d, cat, cls) for d, classes in (("ROA", ROAD_CLASSES), ("CRO", CX_CLASSES)) for cat in CAT_IDS for cls in classes]

    def ask(j):
        q = urllib.parse.urlencode({"discipline": j[0], "raceCategory": j[1], "raceClass": j[2]})
        d = json.loads(http("https://www.uci.org/api/calendar/upcoming?" + q))
        return j, {i["detailsLink"]["url"]: i for m in d["items"] for x in m["items"] for i in x["items"]}

    found = {}
    with cf.ThreadPoolExecutor(WORKERS) as pool:
        for (d, cat, cls), items in pool.map(ask, jobs):
            for url, i in items.items():
                start, end = span(i["dates"])
                if end < today.isoformat():
                    continue
                found[(url, cat)] = {"id": "u%s-%s" % (url.split("/")[-1], cat), "disc": "road" if d == "ROA" else "cx", "cat": cat,
                                     "cls": cls, "name": i["name"].strip(), "country": i["country"], "venue": i.get("venue") or "",
                                     "start": start, "end": end, "url": url}
        # Championships hold several races; their own page says which one is on which day.
        champs = sorted({u for (u, _), r in found.items() if r["cls"] in ("CM", "CC", "CN")})
        stale = [u for u in champs if known.get(u, {}).get("at", "") < (today - dt.timedelta(days=7)).isoformat()]

        def look(u):
            try:
                return u, details(u)
            except Exception:
                return u, None
        for u, d in pool.map(look, stale):
            if d is not None:
                known[u] = {"at": today.isoformat(), "races": [
                    [span(x["date"])[0], r.get("raceType") or "", CATS[r["category"]]]
                    for x in (d.get("schedule") or {}).get("items", []) for r in x["races"] if r.get("category") in CATS]}
    write_gz(path, known)
    out = []
    for (url, cat), r in found.items():
        r["kind"] = "stage" if r["cls"].startswith("2.") else "day"
        sched = [s for s in known.get(url, {}).get("races", []) if s[2] == cat] if r["cls"] in ("CM", "CC", "CN") else []
        if not sched:
            out.append(r)
        for n, (date, typ, _) in enumerate(sched):
            if date < today.isoformat() or "relay" in typ.lower() or "Team" in typ:
                continue
            out.append({**r, "id": "%s-%d" % (r["id"], n), "start": date, "end": date, "kind": "tt" if "Time Trial" in typ else "day"})
    log("Coming up: %d races" % len(out))
    return out


# ---- Belgian youth ----

BC = "https://results.belgiancycling.be/wp-content/themes/SideKick/fullevents.php?lang=nl"
WOMEN = re.compile(r"women|girls|dames|meisjes|gilrs|ladies|vrouwen(?!/mannen)", re.I)


def pdf_text(data):
    tool = shutil.which("pdftotext") or next((p for p in ("/opt/homebrew/bin/pdftotext", "/usr/local/bin/pdftotext") if os.path.exists(p)), None)
    if not tool or not data.startswith(b"%PDF"):
        return ""
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(data)
        f.flush()
        return subprocess.run([tool, "-layout", f.name, "-"], capture_output=True, text=True, timeout=40).stdout


RESULT_LINE = re.compile(r"^\s*(\d{1,3})\s+\d{1,3}\s+([A-Z]{3})[\d ]{9,16}\s+(.+?)\s{2,}(.+?)\s{2,}(\d+:\d\d:\d\d|\d+:\d\d)?\s*$")


def youth_rows(text):
    out = []
    for line in text.splitlines():
        m = RESULT_LINE.match(line)
        if m:
            t = seconds(m[5]) if m[5] else None
            rank = int(m[1])
            if rank != len(out) + 1:      # a second category on the same sheet starts again at 1
                break
            out.append([rank, tidy(m[3]), m[2], m[4].strip(), 0 if rank == 1 else t, "", None])
    return out


def belgian(cache, today, log, u17=True):
    events = json.loads(http(BC))
    path = os.path.join(cache, "belgian.json.gz")
    sheets = {}
    if os.path.exists(path):
        with gzip.open(path, "rt") as f:
            sheets = json.load(f)
    since = "%d-01-01" % (today.year - 1)
    youth, pro = [], []
    for e in events:
        e = {k: v or "" for k, v in e.items()}
        text = e["title"] + " " + e["category"]
        if not since <= e["start"] <= "2100" or WOMEN.search(e["title"]) or "Girls" in e["category"] or "Women" in e["category"]:
            continue
        combined = re.search(r"Elite/U23/U17", text)
        cat = "U17" if re.search(r"U17|ieuweling|1\.17", text) else "MJ" if re.search(r"junior", text, re.I) else None
        if re.search(r"U15", text) or (cat == "U17" and not combined and not u17):
            continue
        if combined and re.search("veldrijden", text, re.I):
            pro.append(e)          # its list also holds the elite and U23 championship
        elif cat and not combined:
            youth.append((cat, e))
        elif not cat:
            pro.append(e)

    def sheet(job):
        kind, e = job
        url = e["uitslag"] if kind == "U" else e["deelnemers"]
        try:
            return job, pdf_text(http(url))
        except Exception:
            return job, ""
    want = [("U", e) for _, e in youth if e["start"] <= today.isoformat() and e["uitslag"] and e["ID"] + "U" not in sheets]
    # Start lists appear a few days before the race.
    soon = (today + dt.timedelta(days=8)).isoformat()
    want += [("D", e) for e in [x for _, x in youth] + pro if today.isoformat() <= e["start"] <= soon and e["deelnemers"]]
    with cf.ThreadPoolExecutor(WORKERS) as pool:
        for (kind, e), text in pool.map(sheet, want):
            if text:
                sheets[e["ID"] + kind] = youth_rows(text) if kind == "U" else text
    write_gz(path, sheets)
    seen, out = set(), []
    for cat, e in youth:
        title = re.sub(r"\s+", " ", e["title"]).strip()
        if (title, e["start"]) in seen:
            continue
        seen.add((title, e["start"]))
        done = e["start"] < today.isoformat()
        both = re.search("vrouwen/mannen", title, re.I)   # one sheet for women and men: the UCI has the men apart
        r = {"id": "b" + e["ID"], "disc": "cx" if re.search("veldrijden|cross", title, re.I) else "road", "cat": cat, "cls": "BEL",
             "name": title.title() if title.upper() == title else title, "country": "BEL", "series": e["category"], "start": e["start"], "end": e["start"],
             "kind": "day", "sheet": e["uitslag"] if done else e["deelnemers"], "rows": [] if both else sheets.get(e["ID"] + "U") or []}
        r["name"] = re.sub(r"\bU(\d\d)\b", r"U\1", r["name"].replace("Bk ", "BK "))
        out.append(r)
    lists = [{"date": e["start"], "name": e["title"], "text": sheets.get(e["ID"] + "D", ""), "url": e["deelnemers"]} for e in pro if sheets.get(e["ID"] + "D")]
    log("Belgian youth: %d races, %d with results" % (len(out), sum(1 for r in out if r["rows"])))
    return out, lists
