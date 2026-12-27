#!/usr/bin/env python3
"""Stops a bad update from going online:  python3 check.py ../site/data"""
import datetime as dt, json, os, re, sys

d = sys.argv[1]
read = lambda *p: json.load(open(os.path.join(d, *p), encoding="utf-8"))
index, people = read("index.json"), read("riders.json")
races, bad = index["races"], []
done, up = [r for r in races if not r["up"]], [r for r in races if r["up"]]
if len(done) < 800:
    bad.append("only %d finished races" % len(done))
if len(up) < 30:
    bad.append("only %d coming races" % len(up))
if sum("fav" in r for r in up) < 20:
    bad.append("hardly any favourites")
if len(people) < 2000:
    bad.append("only %d riders" % len(people))
for disc in ("road", "cx"):
    if disc + " day" not in index["score"]:
        bad.append("no win model for " + disc)
young = re.compile(r"\bU-?1[0-7]\b|nieuweling|cadet|d[ée]butant", re.I)
for r in races:
    x = read("race", r["id"] + ".json")
    names = [r["name"], x["series"], x.get("last", {}).get("name", "")]
    if r["cat"] == "U17" or any(young.search(n) for n in names):
        bad.append("U17 race: %s (%s)" % (r["name"], r["id"]))
# A World Cup this close without a list means the organiser's page probably changed.
limit = (dt.date.today() + dt.timedelta(days=1)).isoformat()
for r in up:
    if r["cls"] == "CDM" and r["cat"] == "ME" and r["start"] <= limit and not r.get("list"):
        print("::warning::No official start list read for %s on %s" % (r["name"], r["start"]))
print("%d finished, %d coming, %d riders" % (len(done), len(up), len(people)))
if bad:
    sys.exit("Not publishing:\n" + "\n".join(bad[:20]))
print("Fine to publish")
