#!/usr/bin/env python3
"""
UnSpoil daily knowledge job. Python 3 standard library only, no keys needed.

What it does, every day:
  1. Finds the titles that matter: the ones already in knowledge/, plus what is trending or coming soon
     (Wikidata for films and games, TVMaze for series, AniList for anime).
  2. For each, reads the title's open article (Wikipedia, Wikidata) for names, characters and earlier parts of its franchise.
  3. Reads the public RSS feeds of entertainment news for casting and cameo news about that title, and keeps names that
     appear next to words like cameo / return / cast / credits in at least two different feeds.
  4. Optionally asks Gemini (only if the GEMINI_API_KEY secret exists) to pick likely names out of those snippets. Anything it
     returns is accepted only if it also appears in the snippets, so it cannot invent names.
  4b. Collects circulating spoilers: a character or cast name followed by an outcome verb ("thor dies", "steve rogers returns") that at least two
     different sources use in spoiler or leak stories (feeds above and GDELT headlines of the last three days). They go into "leaks" and are matched
     by the app in posts that never name the title. Existing leaks are never removed, so a hand-researched phrase stays.
  5. Writes knowledge/<slug>.json for each title and discovery/<kind>.json (lists of new and hyped titles with posters).
Curated names already in a file are never removed: the job only adds.
Everything fails softly: if a source is down the others still run, and yesterday's files stay.
"""
import json, os, re, time, urllib.parse, urllib.request, xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = "UnSpoilKnowledgeBot/1.0 (https://github.com/unspoil-ayn-app/unspoil-knowledge; open public sources, once a day)"
NOW = datetime.now(timezone.utc)
FEEDS = [
    "https://variety.com/v/film/feed/", "https://deadline.com/category/film/feed/", "https://www.hollywoodreporter.com/c/movies/feed/",
    "https://collider.com/feed/", "https://screenrant.com/feed/", "https://www.polygon.com/rss/index.xml", "https://www.ign.com/feed.xml",
    "https://www.gamespot.com/feeds/news/", "https://www.animenewsnetwork.com/all/rss.xml",
]
CUES = re.compile(r"\b(cameo|cameos|return|returns|returning|appear|appears|joins|joined|cast|casting|spotted|rumou?r|rumou?red|expected to|set to|post-?credit|mid-?credit|credits? scene|reportedly|confirmed)\b", re.I)
NAME = re.compile(r"\b([A-Z][a-z]{2,}(?:\s+[A-Z][a-zA-Z'’-]{2,}){0,2})\b")
STOP = set("The This That These Those Marvel Studios Disney Netflix Warner Universal Sony Paramount Lionsgate Variety Deadline Collider Hollywood Reporter Screen Rant Polygon Reddit Twitter Instagram Facebook YouTube Trailer Teaser Video Movie Film Series Season Episode Game Games Release Date Cast News Report Exclusive Rumor".split())


def get(url, accept="application/json", timeout=25, data=None):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, "Accept": accept})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except Exception:
            if attempt == 2:
                raise
            time.sleep(1.5 * (attempt + 1))


def jget(url, **kw):
    try:
        return json.loads(get(url, **kw))
    except Exception as e:
        print("  ! failed", url[:90], type(e).__name__)
        return None


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:80]


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


# ------------------------------------------------------------------ Wikipedia / Wikidata
def wiki_article(name, kind):
    word = {"game": " video game", "series": " television series", "anime": " anime"}.get(kind, " film")
    u = ("https://en.wikipedia.org/w/api.php?action=query&format=json&generator=search&gsrnamespace=0&gsrlimit=1&gsrsearch=" + urllib.parse.quote(name + word) +
         "&prop=extracts|pageprops&explaintext=1&exsectionformat=wiki&exlimit=1&ppprop=wikibase_item&redirects=1")
    d = jget(u)
    for p in ((d or {}).get("query", {}).get("pages", {})).values():
        return p.get("title", ""), p.get("pageprops", {}).get("wikibase_item"), p.get("extract", "")
    return None, None, ""


def section(text, heads):
    out, inside, level = [], False, 0
    for raw in text.split("\n"):
        ln = raw.strip()
        m = re.match(r"^(={2,6})\s*(.+?)\s*\1$", ln)
        if m:
            lv, nm = len(m.group(1)), m.group(2).lower()
            if any(nm == h or nm.startswith(h) for h in heads):
                inside, level = True, lv
            elif inside and lv <= level:
                inside = False
            continue
        if inside and ln:
            out.append(ln)
    return out


UNSAFE = ("dies", "death", "dead", "killed", "kills", "ending", "twist", "betray", "reveal", "turns out", "sacrifice", "murder", "finale", "ultimately", "in the end", "cameo", "traitor")


def premise_of(name, kind):
    """One or two plain sentences from the article's Premise (or Synopsis / Setting) section: the setup only, never the plot, never a twist."""
    try:
        _, _, text = wiki_article(name, kind)
        lines = section(text or "", ["premise", "synopsis", "setting"])
        body = " ".join(lines)
        sents = [x.strip() for x in re.split(r"(?<=[.!?])\s+(?=[A-Z])", re.sub(r"\[[^\]]*\]", "", body)) if 25 <= len(x.strip()) <= 320]
        good = [x for x in sents if not any(w in x.lower() for w in UNSAFE)]
        if not good:
            return ""
        out = good[0] + ((" " + good[1]) if len(good[0]) < 90 and len(good) > 1 else "")
        return out[:300]
    except Exception:
        return ""


def clean(s):
    return re.sub(r"\(.*?\)|\[.*?\]", "", s).strip(" ,;:-–—")


def good(n, words):
    return 2 <= len(n) <= 44 and n[:1].isupper() and len(n.split()) <= words and "(" not in n


def parse_cast(lines):
    people, chars = [], []
    for l in lines:
        m = re.match(r"^(.{3,44}?)\s+(?:as|–|—|-)\s+(.+)$", l)
        if not m:
            continue
        who = clean(m.group(1))
        if good(who, 4) and who not in people:
            people.append(who)
        first = re.split(r"[,;(]|\s+[–—-]\s+|\.\s", m.group(2))[0]
        for c in re.split(r"[/&]", first):
            c = clean(re.sub(r"^(the|a|an)\s+", "", c, flags=re.I))
            if good(c, 5) and c not in chars:
                chars.append(c)
    return people, chars


def parse_characters(lines):
    out = []
    for l in lines:
        m = re.match(r"^([A-Z][^:–—]{1,40}?)\s*(?::|–|—|\sis\s|\sare\s|,\s)", l)
        if m:
            n = clean(m.group(1))
            if good(n, 4) and n not in out:
                out.append(n)
    return out


def predecessors(qid, depth=4):
    out, cur = [], qid
    for _ in range(depth):
        if not cur:
            break
        d = jget("https://www.wikidata.org/w/api.php?action=wbgetentities&format=json&props=claims&ids=" + cur)
        try:
            prev = d["entities"][cur]["claims"]["P155"][0]["mainsnak"]["datavalue"]["value"]["id"]
        except Exception:
            break
        s = jget("https://www.wikidata.org/w/api.php?action=wbgetentities&format=json&props=sitelinks&sitefilter=enwiki&ids=" + prev)
        try:
            out.append(s["entities"][prev]["sitelinks"]["enwiki"]["title"])
        except Exception:
            break
        cur = prev
    return out


def research(name, kind):
    title, qid, text = wiki_article(name, kind)
    if not text:
        return {}
    people, chars = parse_cast(section(text, ["cast", "voice cast", "casting"]))
    for c in parse_characters(section(text, ["characters", "main characters", "plot and characters", "setting and characters"])):
        if c not in chars:
            chars.append(c)
    hidden = []
    for t in predecessors(qid):
        d = jget("https://en.wikipedia.org/w/api.php?action=query&format=json&titles=%s&prop=extracts&explaintext=1&exsectionformat=wiki&exlimit=1&redirects=1" % urllib.parse.quote(t))
        for p in ((d or {}).get("query", {}).get("pages", {})).values():
            ex = p.get("extract", "")
            for c in parse_cast(section(ex, ["cast", "voice cast"]))[1] + parse_characters(section(ex, ["characters", "main characters"])):
                if c not in hidden and c not in chars:
                    hidden.append(c)
    # games and anime do not list actors at all
    return {"cast": people[:40] if kind in ("movie", "series") else [], "characters": chars[:40], "hidden": hidden[:60]}


# ------------------------------------------------------------------ news
_news = None


def news():
    global _news
    if _news is not None:
        return _news
    items = []
    for f in FEEDS:
        try:
            root = ET.fromstring(get(f, accept="application/rss+xml, application/xml, text/xml"))
            for it in list(root.iter("item"))[:60]:
                t = it.findtext("title") or ""
                d = re.sub(r"<[^>]+>", " ", it.findtext("description") or "")
                items.append((f, t, d))
        except Exception as e:
            print("  ! feed", f[:60], type(e).__name__)
    _news = items
    return items


def news_names(title, known):
    key = re.sub(r"[^a-z0-9 ]", "", title.lower()).split(":")[0].strip()
    tail = re.sub(r"[^a-z0-9 ]", "", title.split(":")[-1].lower()).strip()
    seen, snippets = {}, []
    for src, t, d in news():
        blob = t + ". " + d
        low = blob.lower()
        if key not in low and tail not in low:
            continue
        snippets.append(blob)
        for sent in re.split(r"(?<=[.!?])\s+", blob):
            if not CUES.search(sent):
                continue
            for m in NAME.finditer(sent):
                n = m.group(1).strip()
                if n.split()[0] in STOP or n.lower() in known or len(n) < 4:
                    continue
                seen.setdefault(n, set()).add(src)
    return [n for n, s in seen.items() if len(s) >= 2][:40], snippets[:30]


# ------------------------------------------------------------------ circulating spoilers
LEAK_VERBS = (r"dies|died|dead|killed|kills|survives|survived|returns|returned|is back|appears|appeared|cameos|betrays|betrayed|sacrifices|sacrificed|"
              r"revealed|is alive|is dead|wins|loses|turns out|joins|forges|lands|arrives|snaps|absorbs")
SPOILER_CUES = re.compile(r"\b(spoilers?|leak(?:s|ed)?|revealed|ending|post-?credits?|mid-?credits?|credits? scene|who dies|cameos?|twist)\b", re.I)


_GD = {"last": 0.0, "fails": 0}


def gdelt_items(title):
    """Headlines of the last days that talk about spoilers or leaks of this title (GDELT, open, no key). Returns [(source, headline)].
    GDELT answers one request per five seconds, and its query language refuses titles in other scripts, so: a pause between requests, one patient retry,
    only Latin titles, and after three failures in a row it is left alone for the rest of the run."""
    if _GD["fails"] >= 3 or not re.match(r"^[\x20-\x7e]+$", title):
        return []
    q = urllib.parse.quote('"%s" (spoilers OR leak OR leaked OR ending OR "post-credits")' % title.replace('"', ""))
    url = "https://api.gdeltproject.org/api/v2/doc/doc?query=%s&mode=artlist&format=json&maxrecords=60&timespan=3d" % q
    d = None
    for attempt in range(2):
        wait = 5.6 - (time.time() - _GD["last"])
        if wait > 0:
            time.sleep(wait)
        _GD["last"] = time.time()
        d = jget(url)
        if d is not None:
            break
        time.sleep(12)
    _GD["fails"] = 0 if d is not None else _GD["fails"] + 1
    out = []
    for a in (d or {}).get("articles", []):
        if a.get("title") and a.get("domain"):
            out.append((a["domain"], a["title"]))
    return out


def leak_phrases(title, known_names):
    """
    Short phrases like "thor dies" or "steve rogers returns" that two or more different sources use about this title in spoiler or leak stories.
    A phrase is a known character or cast name followed within one word by an outcome verb. Nothing else is ever kept, so the list can only hold things
    that are really being said, and the app can match them in posts that never name the title.
    """
    key = re.sub(r"[^a-z0-9 ]", "", title.lower()).split(":")[0].strip()
    tail = re.sub(r"[^a-z0-9 ]", "", title.split(":")[-1].lower()).strip()
    sources = [(src, t + ". " + d) for src, t, d in news()] + gdelt_items(title)
    names = sorted({n for n in known_names if len(n) >= 4 and n.lower() not in ("the", "movie", "film")}, key=len, reverse=True)
    if not names:
        return []
    name_rx = re.compile(r"\b(" + "|".join(re.escape(n) for n in names[:150]) + r")(?:'s)?\s+(?:\w+\s+)?(" + LEAK_VERBS + r")\b", re.I)
    seen = {}
    for src, blob in sources:
        low = blob.lower()
        if (key not in low and tail not in low) or not SPOILER_CUES.search(blob):
            continue
        for m in name_rx.finditer(blob):
            ph = re.sub(r"[^a-z0-9 ]", "", (m.group(1) + " " + m.group(2)).lower()).strip()
            if len(ph.split()) >= 2:
                seen.setdefault(ph, set()).add(src)
    return sorted(p for p, s in seen.items() if len(s) >= 2)[:60]


def gemini_pick(title, snippets):
    key = os.environ.get("GEMINI_API_KEY")
    if not key or not snippets:
        return []
    prompt = ("From these news snippets about '%s', list the names of characters or actors who may appear, return, or make a cameo but are not yet "
              "officially announced. Reply with a JSON array of strings only.\n\n%s" % (title, "\n".join(snippets)[:12000]))
    body = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode()
    try:
        d = json.loads(get("https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key=" + key, data=body))
        txt = d["candidates"][0]["content"]["parts"][0]["text"]
        arr = json.loads(re.search(r"\[.*\]", txt, re.S).group(0))
        blob = " ".join(snippets).lower()
        return [a for a in arr if isinstance(a, str) and a.lower() in blob][:30]   # accepted only if the sources really say it
    except Exception as e:
        print("  ! gemini", type(e).__name__)
        return []


# ------------------------------------------------------------------ discovery (with posters)
def imdb_poster(name, kind):
    key = re.sub(r"\s+", "_", re.sub(r"[^a-z0-9 ]", " ", name.lower()).strip())[:60]
    if not key:
        return None
    d = jget("https://v2.sg.media-imdb.com/suggestion/%s/%s.json" % (key[0], key))
    want = {"movie": ("movie", "tvMovie"), "series": ("tvSeries", "tvMiniSeries"), "game": ("videoGame",), "anime": ("tvSeries",)}[kind]
    for e in (d or {}).get("d", []):
        if e.get("qid") in want and e.get("l", "").lower() == name.lower():
            img = (e.get("i") or {}).get("imageUrl")
            if img:
                return re.sub(r"\._V1_[^/]*\.jpg$", "._V1_UX420_.jpg", img)
    return None


def discover_wikidata(kind):
    cls = "wd:Q11424" if kind == "movie" else "wd:Q7889"
    lo = (NOW - timedelta(days=60)).strftime("%Y-%m-%dT00:00:00Z")
    hi = (NOW + timedelta(days=240)).strftime("%Y-%m-%dT00:00:00Z")
    q = ("SELECT ?i ?l ?d ?s WHERE { ?i wdt:P31/wdt:P279* %s; wdt:P577 ?d. FILTER(?d >= '%s'^^xsd:dateTime && ?d <= '%s'^^xsd:dateTime) "
         "?i wikibase:sitelinks ?s. FILTER(?s > 25) ?i rdfs:label ?l. FILTER(LANG(?l)='en') } ORDER BY DESC(?s) LIMIT 40") % (cls, lo, hi)
    d = jget("https://query.wikidata.org/sparql?format=json&query=" + urllib.parse.quote(q), timeout=60)
    out = []
    for b in ((d or {}).get("results", {}).get("bindings", [])):
        ms = int(datetime.fromisoformat(b["d"]["value"].replace("Z", "+00:00")).timestamp() * 1000)
        out.append({"s": "wikidata", "i": b["i"]["value"].rsplit("/", 1)[-1], "n": b["l"]["value"], "y": b["d"]["value"][:4], "t": kind.upper(),
                    "u": ms > NOW.timestamp() * 1000, "c": 0, "h": 0, "im": "", "bd": "", "ms": ms})
    return out


def discover_tvmaze():
    out, seen = [], set()
    for i in range(0, 6):
        day = (NOW + timedelta(days=i * 3 - 3)).strftime("%Y-%m-%d")
        for e in (jget("https://api.tvmaze.com/schedule/web?date=" + day) or []):
            sh = (e.get("_embedded") or {}).get("show") or e.get("show") or {}
            if not sh or sh.get("id") in seen or (sh.get("type") or "") not in ("Scripted", "Animation"):
                continue
            seen.add(sh["id"])
            img = (sh.get("image") or {}).get("original") or ""
            out.append({"s": "tvmaze", "i": str(sh["id"]), "n": sh.get("name", ""), "y": (sh.get("premiered") or "")[:4], "t": "SERIES", "u": False,
                        "c": 0, "h": 0, "im": img.replace("http://", "https://"), "bd": "", "ms": 0})
        time.sleep(0.6)
    return out[:30]


def discover_anilist():
    q = "query{Page(perPage:30){media(type:ANIME,sort:TRENDING_DESC,status_in:[RELEASING,NOT_YET_RELEASED]){id title{english romaji} seasonYear coverImage{extraLarge} bannerImage}}}"
    try:
        d = json.loads(get("https://graphql.anilist.co", data=json.dumps({"query": q}).encode()))
    except Exception as e:
        print("  ! anilist", type(e).__name__)
        return []
    out = []
    for m in d["data"]["Page"]["media"]:
        t = m["title"]["english"] or m["title"]["romaji"]
        out.append({"s": "anilist", "i": str(m["id"]), "n": t, "y": str(m.get("seasonYear") or ""), "t": "ANIME", "u": False, "c": 0, "h": 0,
                    "im": (m.get("coverImage") or {}).get("extraLarge") or "", "bd": m.get("bannerImage") or "", "ms": 0})
    return out


# ------------------------------------------------------------------ main
def main():
    tracked = {}
    kdir = os.path.join(ROOT, "knowledge")
    for f in os.listdir(kdir):
        if f.endswith(".json"):
            k = load(os.path.join(kdir, f), {})
            if k.get("title"):
                k.setdefault("kind", "game" if "grand-theft" in f else "movie")
                tracked[f[:-5]] = k
    for s in load(os.path.join(ROOT, "scripts", "titles.json"), []):
        tracked.setdefault(slug(s["title"]), {"title": s["title"], "kind": s.get("kind", "movie")})

    disc = {"movie": discover_wikidata("movie"), "game": discover_wikidata("game"), "series": discover_tvmaze(), "anime": discover_anilist()}
    soon = NOW.timestamp() * 1000
    for kind, lst in disc.items():
        for r in lst[:14]:
            if kind in ("movie", "game", "series"):
                p = imdb_poster(r["n"], kind)
                if p:
                    r["im"] = p
            if kind in ("movie", "game") and r["ms"] and abs(r["ms"] - soon) < 40 * 86400000:
                tracked.setdefault(slug(r["n"]), {"title": r["n"], "kind": kind})
        keep = [r for r in lst[:20] if r["im"]]
        if len(keep) >= 4:                       # never replace a good list with an empty one
            save(os.path.join(ROOT, "discovery", kind + ".json"), keep)

    for sl, k in list(tracked.items())[:60]:
        title = k["title"]
        kind = k.get("kind", "movie")
        print("title:", title)
        try:
            r = research(title, kind)
            have = set(x.lower() for key in ("names", "cast", "characters", "hidden") for x in k.get(key, []))
            cands, snippets = news_names(title, have)
            cands += gemini_pick(title, snippets)

            def merge(key, extra):
                cur = list(k.get(key, []))
                low = set(x.lower() for x in cur)
                for x in extra:
                    if x.lower() not in low:
                        cur.append(x)
                        low.add(x.lower())
                k[key] = cur

            merge("cast", r.get("cast", []))
            merge("characters", r.get("characters", []))
            merge("hidden", r.get("hidden", []) + cands)
            names_for_leaks = list(k.get("characters", [])) + list(k.get("cast", [])) + list(k.get("names", []))
            merge("leaks", leak_phrases(title, names_for_leaks))
            if not k.get("premise"):
                pr = premise_of(title, kind)
                if pr:
                    k["premise"] = pr
            k["v"] = int(NOW.strftime("%Y%m%d"))
            save(os.path.join(kdir, sl + ".json"), k)
        except Exception as e:
            print("  ! skipped", title, type(e).__name__)
        time.sleep(1.0)
    print("done")


if __name__ == "__main__":
    main()
