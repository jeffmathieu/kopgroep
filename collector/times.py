"""Start times, read from the organisers' own programmes.

A time is only used when its page or PDF carries the date of the race, so the
programme of last year is never shown by mistake. Times are local to the race.
"""
import concurrent.futures as cf, datetime as dt, html, json, os, re
import fetch
from startlists import CALENDARS

# Crosses with a site of their own. The page with the programme, by a word from the race name.
PROGRAMMES = {"sven nys": "gpsvennys.be/programma/", "azencross": "azencross.be/programma/", "plage": "plagecross.be/programma/",
              "koppenberg": "koppenbergcross.be/programma/", "krawaten": "krawatencross.be/sportief/programma", "universities": "universitiescyclocross.be/nl/programma/",
              "herentals": "herentalscrosst.be/programma/", "kortrijk": "urbancrosskortrijk.be/programma/", "flandrien": "flandriencross.be/programma/",
              "hamme zogge": "bollekescrosshammezogge.be/programma/", "be mine": "beminecross.be/programma/"}
FLANDERS = "https://www.flandersclassics.be/en"
MONTHS = {m: i % 12 + 1 for i, m in enumerate("january february march april may june july august september october november december "
                                             "januari februari maart april mei juni juli augustus september oktober november december".split())}
TIME = re.compile(r"(?<![\d.:/])([01]?\d|2[0-3])\s?[:.uh]\s?([0-5]\d)(?!\.?\d)")
# Countries on Belgian time; elsewhere the app says "local time".
BELGIAN_TIME = set("BEL NED LUX FRA GER ESP ITA SUI AUT DEN NOR SWE POL CZE SVK HUN SLO CRO SRB BIH MNE MKD ALB MON AND SMR LIE MLT".split())


def words(page):
    page = re.sub(r"<(script|style)\b.*?</\1>", " ", page, flags=re.S)
    text = html.unescape(re.sub(r"<[^>]+>", "\n", page)).replace("\xa0", " ").replace("\u200b", "")
    return "\n".join(l.strip() for l in text.splitlines() if l.strip())


def dates(text, written=False):
    """Every full date in a text, as 2027-01-03. With written, only dates like "3 januari 2027"."""
    out = set()
    for d, m, y in re.findall(r"\b(\d{1,2})\s+([A-Za-z]+)\s+(20\d\d)\b", text):
        if m.lower() in MONTHS:
            out.add("%s-%02d-%02d" % (y, MONTHS[m.lower()], int(d)))
    if not written:
        out |= {"%s-%02d-%02d" % (y, int(m), int(d)) for d, m, y in re.findall(r"\b(\d{1,2})[./](\d{1,2})[./](20\d\d)\b", text)}
    return out


def category(label):
    l = label.lower()
    if not re.search(r"\b(men|mannen|heren|hommes)\b", l) or re.search(r"u-?1[57]|nieuweling|masters|training|verkenning", l):
        return None
    if re.search(r"junior|u-?19", l):
        return "MJ"
    return "ME" if "elite" in l else "MU" if re.search(r"u-?23|under 23|beloften", l) else None


def hour(h, m):
    return "%02d:%s" % (int(h), m)


def cup(page):
    """World Cup and Superprestige pages: a title and a time for each race."""
    out = {}
    for label, h, m in re.findall(r'programma-title">\s*([^<]+?)\s*</p>\s*<p>\s*(\d{1,2}):(\d\d)\s*<', page):
        c = category(html.unescape(label))
        if c:
            out.setdefault(c, hour(h, m))
    return out


def programme(text):
    """A page with "12u10: Mannen U23", or first all times and then all races."""
    found, out = list(TIME.finditer(text)), {}
    i = 0
    while i < len(found):
        run = [found[i]]
        while i + 1 < len(found) and not re.sub(r"(?i)uur|\s", "", text[found[i].end():found[i + 1].start()]):
            i += 1
            run.append(found[i])
        after = text[run[-1].end():found[i + 1].start() if i + 1 < len(found) else None]
        if len(run) > 1:
            labels = [l for l in after.splitlines() if l.strip() and l.strip().lower() != "uur"][:len(run)]
        else:
            labels = [after[:70].replace("\n", " ")]
        for t, l in zip(run, labels):
            c = category(l)
            if c:
                out.setdefault(c, hour(*t.groups()))
        i += 1
    return out


def championship(text):
    """The Belgian championships: {category: (date, time)} from the timetable in the technical guide."""
    lines, day, out = [l.strip() for l in text.splitlines() if l.strip()], None, {}
    for i, l in enumerate(lines):
        if re.match(r"(zaterdag|zondag)\b.*//", l, re.I):
            day = next(iter(dates(l)), None)
        m = re.match(r"(\d\d?)\s?u\s?(\d\d)\s+\d\d?\s?u\s?\d\d\b(.*)", l)
        if m and day:
            c = category(m[3]) if m[3].strip() else category(lines[i - 1]) or category(lines[i + 1] if i + 1 < len(lines) else "")
            if c:
                out.setdefault(c, (day, hour(m[1], m[2])))
    return out


def guide(text):
    """The start in the technical guide of a Belgian road race. Two different times means we can't tell."""
    for pattern in (r"startuur", r"offici?euze start|unofficial start|d[ée]part (officieux|fictif)"):
        got = set()
        for l in text.splitlines():
            m = re.search(pattern, l, re.I)
            t = m and TIME.search(l[m.end():])
            if t and 8 <= int(t[1]) <= 20:
                got.add(hour(*t.groups()))
        if got:
            return got.pop() if len(got) == 1 else None
    return None


def collect(coming, youth, today, plain, alike, log):
    """{race id: {"on": date, "time", "url"}} for every one-day race whose programme is out."""
    races, out = [r for r in coming if r["kind"] == "day" and r["start"] >= today.isoformat()], {}

    def page(url):
        try:
            return fetch.http(url).decode("utf-8", "replace")
        except Exception as e:
            log("  no answer from %s: %s" % (url, e))
            return ""

    def pdf(url):
        try:
            return fetch.pdf_text(fetch.http(url))
        except Exception:
            return ""

    def put(r, time, url, on=None):
        out.setdefault(r["id"], {"on": on or r["start"], "time": time, "url": url})
    cross = [r for r in races if r["disc"] == "cx" and r["cls"] not in ("CN", "CC", "CM")]
    label = lambda r: plain(r["name"] + " " + r.get("venue", ""))
    with cf.ThreadPoolExecutor(6) as pool:
        # World Cup and Superprestige
        for url, front in zip(CALENDARS.values(), pool.map(page, CALENDARS.values())):
            pages = sorted({re.match(r"https?://[^/]+", url)[0] + l for l in re.findall(r'href="(?:https?://[^/"]+)?(/en/calendar/20\d\d-20\d\d/[\w-]+)"', front)})
            series = "world cup" if "worldcup" in url else "superprestige"
            near = lambda r, u: plain(re.sub(r"-\d+$", "", u.rsplit("/", 1)[1])) in label(r) and (series in label(r) or series == "world cup" and r["cat"] == "MJ")
            pages = [u for u in pages if any(near(r, u) for r in cross)]
            for u, text in zip(pages, pool.map(page, pages)):
                on, times = dates(words(text)), cup(text)
                for r in cross:
                    if near(r, u) and r["start"] in on and r["cat"] in times:
                        put(r, times[r["cat"]], u)
        # Crosses with their own site
        jobs = [(w, "https://" + u) for w, u in PROGRAMMES.items() if any(w in label(r) for r in cross)]
        for (w, u), text in zip(jobs, pool.map(page, [u for _, u in jobs])):
            text = words(text)
            on, times = dates(text, True), programme(text)      # 14.02.2027 is from the calendar on every page, also above an old programme
            for r in cross:
                # Some programmes carry no date at all; close to the race they are this year's.
                close = not on and dt.date.fromisoformat(r["start"]) <= today + dt.timedelta(days=10)
                if w in label(r) and (r["start"] in on or close) and r["cat"] in times:
                    put(r, times[r["cat"]], u)
        # The road races of Flanders Classics; before the last weeks their pages may still show last year's time
        soon = (today + dt.timedelta(days=21)).isoformat()
        links = {html.unescape(l) for l in re.findall(r'href="(https?://[^"]+/race-info)"', page(FLANDERS)) if not re.search(r"women|youth|u23|junior", l)}
        links = sorted(re.sub(r"^http:", "https:", l) for l in links)
        for u, text in zip(links, pool.map(page, links)):
            title = html.unescape((re.search(r"<title>([^<]*)", text) or ["", ""])[1])
            text = words(text)
            m = re.search(r"\bStart\s*:[^\n]{0,90}?(\d\d?):(\d\d)", text)
            for r in races:
                if m and r["disc"] == "road" and r["cat"] == "ME" and r["country"] == "BEL" and r["start"] <= soon and r["start"] in dates(text) and alike(title, r["name"]) > .5:
                    put(r, hour(*m.groups()), u)
        # Belgian Cycling: the championships and, in the last weeks, the guides of road races
        last = (today + dt.timedelta(days=30)).isoformat()
        try:
            events = [e for e in json.loads(fetch.http(fetch.BC)) if e.get("info") and today.isoformat() <= (e["start"] or "") <= last]
        except Exception as e:
            log("  no start times from Belgian Cycling: %s" % e)
            events = []
        for e, text in zip(events, pool.map(pdf, [e["info"] for e in events])):
            if re.search(r"veldrijden", e["title"], re.I):
                for c, (on, time) in championship(text).items():
                    for r in races:
                        gap = abs((dt.date.fromisoformat(r["start"]) - dt.date.fromisoformat(on)).days)
                        if r["disc"] == "cx" and r["cls"] == "CN" and r["country"] == "BEL" and r["cat"] == c and gap <= 2:
                            put(r, time, e["info"], on)
                continue
            time = guide(text)
            for r in races + youth:
                same = r["id"] == "b" + e["ID"] or (r in races and r["disc"] == "road" and r["country"] == "BEL" and r["start"] == e["start"]
                                                    and not fetch.WOMEN.search(e["title"]) and alike(e["title"], r["name"]) > .6)
                if time and same:
                    put(r, time, e["info"])
    # Written by hand, for races whose own site can't be read.
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "times.json")) as f:
        for x in json.load(f)["times"]:
            for r in races:
                if r["disc"] == x["disc"] and r["cat"] == x["cat"] and r["start"] == x["date"] and plain(x["name"]) in label(r):
                    put(r, x["time"], x["url"])
    log("Start times: %d of the %d coming crosses, %d road races" % (sum(r["id"] in out for r in races if r["disc"] == "cx"), sum(r["disc"] == "cx" for r in races),
                                                                    sum(r["id"] in out for r in races + youth if r["disc"] == "road")))
    return out


def keep(cache, new, today):
    """Remembers earlier times: programmes disappear on race day, and a site can be down."""
    path = os.path.join(cache, "times.json")
    try:
        with open(path) as f:
            old = json.load(f)
    except (OSError, ValueError):
        old = {}
    out = {k: v for k, v in {**old, **new}.items() if v["on"] >= today.isoformat()}
    if new:
        with open(path, "w") as f:
            json.dump(out, f, ensure_ascii=False, indent=1)
    return out


def apply(races, times):
    for r in races:
        t = times.get(r["id"])
        if not t:
            continue
        if r["cls"] == "CN" and r["country"] == "BEL":
            r["start"] = r["end"] = t["on"]      # the UCI puts all categories on the first day
        if r["start"] == t["on"]:
            r["clock"] = t["time"] + ("" if r["country"] in BELGIAN_TIME else " local time")
            r["timeUrl"] = t["url"]
