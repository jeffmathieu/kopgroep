"""Official start lists for cyclo-cross, read from the organisers' own PDFs.

Every list must carry the date of the race and its category in the heading, so a
list from last year that is still online is never used by mistake.
"""
import datetime as dt, html, re
import fetch

# World Cup and Superprestige run on the same website system: calendar -> race page -> PDFs.
CALENDARS = {"world cup": "https://www.ucicyclocrossworldcup.com/en/calendar", "superprestige": "https://www.superprestigecyclocross.be/en/calendar"}
# The crosses of the X2O Trofee each have a site of their own with a page of riders.
OWN_SITES = {"sven nys": "gpsvennys.be", "azencross": "azencross.be", "plage": "plagecross.be", "koppenberg": "koppenbergcross.be", "krawaten": "soudalkrawatencross.be",
             "universities": "universitiescyclocross.be/nl", "herentals": "herentalscrosst.be", "kortrijk": "urbancrosskortrijk.be", "flandrien": "flandriencross.be",
             "hamme zogge": "bollekescrosshammezogge.be", "be mine": "beminecross.be"}
MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
CATEGORY = [(r"\bMEN\s+(UNDER\s*23|U-?23)\b", "MU"), (r"\bMEN\s+JUNIORS?\b", "MJ"), (r"\bMEN\s+ELITE\b", "ME"),
            (r"\bMANNEN\s+(BELOFTEN|U-?23)\b", "MU"), (r"\bMANNEN\s+JUNIOR", "MJ"), (r"\bMANNEN\s+ELITE\b", "ME"),
            (r"(?m)^\s*MJ\s*$", "MJ"), (r"(?m)^\s*MU\s*$", "MU"), (r"(?m)^\s*ME\s*$", "ME")]


def heading(page):
    """Date and category from the top of a list; (None, None) if either is missing."""
    top = "\n".join([l for l in page.splitlines() if l.strip()][:6]).upper()
    date = None
    m = re.search(r"\b(\d{1,2})\s+(%s)[A-Z]*\s+(20\d\d)\b" % "|".join(MONTHS), top)
    if m:
        date = "%s-%02d-%02d" % (m[3], MONTHS.index(m[2]) + 1, int(m[1]))
    m = re.search(r"\b(\d{1,2})/(\d{1,2})/(20\d\d)\b", top)
    if m:
        date = "%s-%02d-%02d" % (m[3], int(m[2]), int(m[1]))
    return date, next((c for pat, c in CATEGORY if re.search(pat, top)), None)


def read(text):
    """A PDF can hold several lists; pages that continue a list repeat its heading."""
    out = {}
    for page in text.split("\f"):
        date, cat = heading(page)
        if date and cat:
            out[date, cat] = out.get((date, cat), "") + "\n" + page
    return out


def championship(text, date):
    """The Belgian championships put all categories side by side, in columns under one heading."""
    lines, cols, out = text.splitlines(), None, {"ME": "", "MU": ""}
    if not re.search(r"\b%d/%02d/%d\b" % (int(date[8:]), int(date[5:7]), int(date[:4])), "\n".join(lines[:6])):
        return {}
    for line in lines:
        if re.search(r"U17.*U23.*Elite", line):
            cols = [("U17", m.start()) for m in re.finditer("U17", line)] + [("MU", line.index("U23")), ("ME", line.index("Elite"))]
            continue
        if not cols:
            continue
        for m in re.finditer(r"\S+(?: \S+)*", line):
            where = min(cols, key=lambda c: abs(c[1] - 6 - m.start()))[0]
            if where in out and re.match(r"\d+ [^\W\d_]", m[0]):
                out[where] += "\n" + re.sub(r"^\d+ ", "", m[0])
    return {(date, c): t for c, t in out.items() if t}


def links(url):
    page = fetch.http(url).decode("utf-8", "replace")
    base = re.match(r"https?://[^/]+", url)[0]
    return [html.unescape(h if h.startswith("http") else base + h) for h in re.findall(r'href="([^"#]+)"', page) if h.startswith(("http", "/"))]


def sources(race, plain, cache):
    """The PDFs that may hold the list of this race."""
    name, found = plain(race["name"] + " " + race.get("venue", "")), []
    for series, url in CALENDARS.items():
        if series not in name and not (series == "world cup" and race["cat"] == "MJ"):
            continue
        for page in sorted({l for l in cache(url) if re.search(r"/calendar/20\d\d-20\d\d/[\w-]+$", l)}):
            slug = plain(re.sub(r"-\d+$", "", page.rsplit("/", 1)[1]))
            if slug and slug in name:
                found += [l for l in cache(page) if "file_participants" in l]
    since = dt.date.fromisoformat(race["start"]) - dt.timedelta(days=45)
    for word, site in OWN_SITES.items():
        if word in name:
            for l in cache("https://%s/renners/" % site):
                up = re.search(r"/(20\d\d)/(\d\d)/[^/]+\.pdf", l)
                if up and dt.date(int(up[1]), int(up[2]), 28) >= since:
                    found.append(l)
    return found


def collect(races, today, plain, log):
    """{race id: {"text", "url"}} for the crosses of the coming ten days."""
    pages, files, out = {}, {}, {}

    def cache(url):
        if url not in pages:
            try:
                pages[url] = links(url)
            except Exception as e:
                log("  no answer from %s: %s" % (url, e))
                pages[url] = []
        return pages[url]

    def pdf(url):
        if url not in files:
            try:
                files[url] = read(fetch.pdf_text(fetch.http(url)))
            except Exception:
                files[url] = {}
        return files[url]
    last = (today + dt.timedelta(days=10)).isoformat()
    soon = [r for r in races if r["disc"] == "cx" and today.isoformat() <= r["start"] <= last and r["cls"] not in ("CN", "CC")]
    for r in soon:
        for url in sources(r, plain, cache):
            text = pdf(url).get((r["start"], r["cat"]))
            if text:
                out[r["id"]] = {"text": text, "url": url}
                break
    log("Cyclo-cross start lists: %d of the %d races in the next ten days" % (len(out), len(soon)))
    return out
