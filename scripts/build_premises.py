#!/usr/bin/env python3
"""
The premise bank: a short, spoiler-free "what is it about" sentence or two for every film, series, game and anime that matters.

Why it exists: encyclopedia leads are production history ("development began in March, X attached as director", "stars A as B in an ensemble cast"), so no
filter can turn them into a premise. This job gathers the real source text of each title (encyclopedia intro and opening of the story section, the official
synopsis from TVMaze, AniList or Steam) and has a language model rewrite it as a premise, in the style of the Avengers: Doomsday line, then checks the result
with hard rules before it is saved. A title whose sources do not say what the story is about gets no premise at all (never a guess).

Models, tried in this order, the first that answers is used for the rest of the run:
  1. GitHub Models  - needs no key: the workflow's own GITHUB_TOKEN (permission "models: read")
  2. Google Gemini  - only when the repository secret GEMINI_API_KEY exists
With neither, the job saves nothing new and the app keeps using the premises it already has.

Output: premises/<xx>.json (xx = first two hex digits of sha1(key)), each {key: {"p": premise, "t": title, "y": year, "k": kind, "d": date}}.
The app computes the same key and shard. Keys: slug(title)-year, and slug(title) when free. Existing premises are never rewritten.
"""
import os, re, sys, json, time, hashlib, shutil, subprocess, tempfile, urllib.request, urllib.parse, urllib.error
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import build_knowledge as bk          # get / jget / slug / discovery readers (same folder)

PREM = os.path.join(ROOT, "premises")
TRIED = os.path.join(ROOT, "premises-tried.json")      # when a title was last tried: a title the model could not answer is not tried again for two weeks
WP = "https://en.wikipedia.org/w/api.php"
BATCH = int(os.environ.get("PREMISE_BATCH", "6"))                 # titles per model call
MAX_CALLS = int(os.environ.get("PREMISE_MAX_CALLS", "110"))      # model calls per run (about 650 titles a day)
PAUSE = float(os.environ.get("PREMISE_PAUSE", "4.5"))            # seconds between calls (free tiers allow about 15 a minute)
YEARS = [datetime.now(timezone.utc).year + d for d in (1, 0, -1)]

# ------------------------------------------------------------------ rules a premise must satisfy
BANNED = re.compile(r"(?i)\b(directed|director|producer|produced|screenplay|screenwriter|written by|starring|starred|cast of|casting|ensemble|actor|actress|portray|portrays|"
                    r"played by|studio|production company|development of the|developed by|published by|publisher|release date|released (?:in|on)|premiered|premieres (?:in|on)|"
                    r"box office|budget|trailer|franchise|cinematic universe|sequel|prequel|spin-?off|remake|reboot|installment|instalment|chapter|saga|trilogy|"
                    r"part of the|follow-up|third|fourth|fifth|sixth|upcoming|forthcoming|critics?|reviews?|episodes?|netflix|hbo|disney\+?|amazon|apple tv|"
                    r"dies|die|died|death|dead|killed|kills|murdered|reveals?|revealed|twist|ending|finale|betray|betrays|betrayed|sacrifice|sacrifices)\b")
BAD_START = re.compile(r"(?i)^(the|this|a new)\s+(film|movie|series|show|game|anime|story|season|picture|adaptation|documentary)\b|^(it|he|she|they)\s+follows?\b|^follows?\b")


def valid(p, title=""):
    if not isinstance(p, str):
        return False
    p = p.strip()
    if not (45 <= len(p) <= 260) or p[-1] not in ".!?":
        return False
    if len(re.findall(r"[.!?](?:\s|$)", p)) > 2:
        return False
    if BANNED.search(p) or BAD_START.search(p):
        return False
    if re.search(r"[A-Z][a-z]+(?:, [A-Z][a-z]+){2,}", p):            # a list of names
        return False
    if p.lower().startswith(title.lower() + " is ") or "http" in p or "\n" in p:
        return False
    return True


# ------------------------------------------------------------------ the bank on disk
def shard(key):
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:2]


def load_bank():
    bank = {}
    if os.path.isdir(PREM):
        for f in os.listdir(PREM):
            if f.endswith(".json"):
                try:
                    bank.update(json.load(open(os.path.join(PREM, f), encoding="utf-8")))
                except Exception:
                    print("  ! unreadable", f)
    return bank


def save_bank(bank, dirty):
    os.makedirs(PREM, exist_ok=True)
    by = {}
    for k, v in bank.items():
        by.setdefault(shard(k), {})[k] = v
    for s in dirty:
        with open(os.path.join(PREM, s + ".json"), "w", encoding="utf-8") as f:
            json.dump(dict(sorted(by.get(s, {}).items())), f, ensure_ascii=False, separators=(",", ":"))


def keys_for(title, year):
    base = bk.slug(clean_name(title))
    return ([base + "-" + year] if year else []) + [base]


def clean_name(t):
    return re.sub(r"\s*\((?:\d{4} )?(?:[a-z ]*film|[a-z ]*series|[a-z ]*video game|[a-z ]*game|anime|tv series|miniseries)\)$", "", t, flags=re.I).strip()


# ------------------------------------------------------------------ candidates
def candidates():
    out, seen = [], set()

    def add(title, kind, year):
        title = clean_name(title)
        k = bk.slug(title) + "-" + (year or "")
        if title and k not in seen:
            seen.add(k)
            out.append({"title": title, "kind": kind, "year": (year or "")[:4]})

    for e in bk.load(os.path.join(HERE, "titles.json"), []):
        add(e["title"], e.get("kind", "movie"), "")
    for kind in ("movie", "series", "game", "anime"):
        for e in bk.load(os.path.join(ROOT, "discovery", kind + ".json"), []):
            add(e.get("n", ""), kind, e.get("y", ""))
    for kind in ("movie", "game"):
        try:
            for e in bk.discover_wikidata(kind):
                add(e["n"], kind, e["y"])
        except Exception as ex:
            print("  ! wikidata", type(ex).__name__)
    try:
        for e in bk.discover_tvmaze():
            add(e["n"], "series", e["y"])
    except Exception as ex:
        print("  ! tvmaze", type(ex).__name__)
    try:
        for e in bk.discover_anilist():
            add(e["n"], "anime", e["y"])
    except Exception as ex:
        print("  ! anilist", type(ex).__name__, getattr(ex, "code", ""))
    # the most linked articles of each recent year
    for kind, cat in (("movie", "%d films"), ("game", "%d video games")):
        for y in YEARS:
            for off in (0, 50, 100):
                u = WP + "?action=query&format=json&list=search&srlimit=50&srsort=incoming_links_desc&sroffset=%d&srsearch=%s" % (off, urllib.parse.quote('incategory:"%s"' % (cat % y)))
                d = bk.jget(u)
                for r in ((d or {}).get("query", {}).get("search", [])):
                    if not re.match(r"(?i)^(list of|category:|\d{4} in )", r["title"]):
                        add(r["title"], kind, str(y))
    return out


# ------------------------------------------------------------------ source text
def strip_html(s):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or "")).strip()


def wp_find(title, kind, year):
    suffix = {"movie": " film", "series": " television series", "game": " video game", "anime": " anime"}[kind]
    d = bk.jget(WP + "?action=query&format=json&list=search&srlimit=3&srsearch=" + urllib.parse.quote(title + suffix + (" " + year if year else "")))
    want = set(re.findall(r"[a-z0-9]+", title.lower()))
    for r in ((d or {}).get("query", {}).get("search", [])):
        got = set(re.findall(r"[a-z0-9]+", r["title"].lower())) - {"film", "series", "video", "game", "anime", "television"}
        if want and want <= got | {"the", "a", "an"} and len(got - want) <= 4:
            return r["title"]
    return None


def wp_text(page):
    """(intro, story-section opening) of an article."""
    d = bk.jget(WP + "?action=query&format=json&prop=extracts&explaintext=1&exsectionformat=wiki&redirects=1&titles=" + urllib.parse.quote(page), timeout=40)
    txt = ""
    for p in ((d or {}).get("query", {}).get("pages", {})).values():
        txt = p.get("extract", "") or ""
    intro = re.split(r"\n== ", txt, 1)[0].strip()
    story = ""
    for name in ("Premise", "Synopsis", "Plot", "Setting", "Story", "Gameplay"):
        m = re.search(r"\n== %s ==\n(.*?)(?=\n== |\Z)" % name, txt, re.S)
        if m:
            story = m.group(1).strip()
            break
    return intro[:1400], story[:900]


def official(title, kind, year):
    try:
        if kind == "series":
            d = bk.jget("https://api.tvmaze.com/singlesearch/shows?q=" + urllib.parse.quote(title))
            if d and bk.slug(d.get("name", "")) == bk.slug(title):
                return strip_html(d.get("summary"))
        if kind == "anime":
            q = "query($s:String){Media(search:$s,type:ANIME){title{english romaji} description(asHtml:false)}}"
            req = urllib.request.Request("https://graphql.anilist.co", data=json.dumps({"query": q, "variables": {"s": title}}).encode(), headers={"Content-Type": "application/json", "User-Agent": bk.UA})
            m = json.loads(urllib.request.urlopen(req, timeout=25).read())["data"]["Media"]
            names = [bk.slug(m["title"].get("english") or ""), bk.slug(m["title"].get("romaji") or "")]
            if bk.slug(title) in names:
                return strip_html(m.get("description"))
        if kind == "game":
            d = bk.jget("https://store.steampowered.com/api/storesearch/?l=english&cc=us&term=" + urllib.parse.quote(title))
            for it in ((d or {}).get("items", []))[:3]:
                if bk.slug(it.get("name", "")) == bk.slug(title):
                    a = bk.jget("https://store.steampowered.com/api/appdetails?l=english&appids=%s" % it["id"])
                    return strip_html(((a or {}).get(str(it["id"]), {}).get("data") or {}).get("short_description"))
    except Exception as ex:
        print("  ! official", title[:30], type(ex).__name__)
    return ""


def source_for(c):
    parts = []
    off = official(c["title"], c["kind"], c["year"])
    if off:
        parts.append("Official synopsis: " + off[:900])
    page = wp_find(c["title"], c["kind"], c["year"])
    if page:
        intro, story = wp_text(page)
        if intro:
            parts.append("Encyclopedia intro: " + intro)
        if story:
            parts.append("Opening of the story section (setup only): " + story)
    return "\n".join(parts)[:3000]


# ------------------------------------------------------------------ the language model
SYSTEM = (
    "You write the premise of a film, series, game or anime for a spoiler-free app. One or two sentences, at most 230 characters in all, present tense. "
    "Example of the style: \"Earth's mightiest heroes, joined by the Fantastic Four and other teams, face a threat that reaches across the multiverse and is tied to Doctor Doom.\" "
    "It says what the story is about and what is at stake, and makes a person want to watch or play it. "
    "Never mention actors, cast, director, writer, studio, production, development, release dates, box office, reviews, awards, sequels, prequels, franchise or saga positioning "
    "('third film', 'chapter'), and never start with 'The film', 'The movie', 'The series', 'The game', 'This', 'It follows' or 'Follows'. "
    "No spoilers: only the opening situation, never a death, twist, betrayal, reveal or ending. Use only facts found in the given source text; if the source text does not say "
    "what the story is about, answer null for that item. Reply with JSON only: {\"items\":[{\"i\":<number>,\"premise\":<string or null>}]}.")

DEAD = set()
FAILS = {}                 # model name -> how many times it failed to answer in this run (three and it is left alone)
LAST_OK = [None]           # the model that answered last: it is asked first
GH_OK = [None]             # the way of asking GitHub Models that worked


class ApiError(Exception):
    def __init__(self, code, body):
        Exception.__init__(self, "HTTP %s" % code)
        self.code, self.body = code, body


def decode(text, code=200):
    """The answer of a model service as a Python object, whatever form it came in: plain JSON, with a byte-order mark, with text around it, or as server-sent events."""
    t = (text or "").lstrip("\ufeff").strip()
    if not t.startswith("data:"):
        try:
            return json.loads(t)
        except ValueError:
            pass
        i = t.find("{")
        if i >= 0:
            try:
                return json.JSONDecoder().raw_decode(t[i:])[0]
            except ValueError:
                pass
    else:
        parts = []
        for line in t.splitlines():
            if line.startswith("data:") and "[DONE]" not in line:
                try:
                    d = json.loads(line[5:].strip())
                    parts.append(((d.get("choices") or [{}])[0].get("delta") or {}).get("content") or "")
                except ValueError:
                    pass
        if parts:
            return {"choices": [{"message": {"content": "".join(parts)}}]}
    print("  ! unreadable body (HTTP %s): %r" % (code, t[:300]))
    raise ValueError("unreadable body")


def post(url, headers, body, timeout=90):
    """POST a JSON body. Uses curl when it exists (follows redirects, handles compression, exactly like the services' own documentation), else urllib."""
    payload = json.dumps(body)
    hdrs = {"Content-Type": "application/json", "User-Agent": bk.UA, "Accept-Encoding": "identity"}
    hdrs.update(headers)
    curl = shutil.which("curl")
    if curl:
        fd, path = tempfile.mkstemp(); os.close(fd); os.chmod(path, 0o600)
        try:
            with open(path, "w") as f:
                f.write("\n".join("%s: %s" % (k, v) for k, v in hdrs.items()) + "\n")       # headers in a file: the keys never appear in a command line
            r = subprocess.run([curl, "-sS", "-L", "--compressed", "-m", str(timeout), "-X", "POST", "-H", "@" + path, "--data-binary", "@-", "-w", "\n__STATUS__%{http_code}", url],
                               input=payload.encode("utf-8"), capture_output=True, timeout=timeout + 30)
        finally:
            try: os.remove(path)
            except OSError: pass
        out = r.stdout.decode("utf-8", "replace")
        if "\n__STATUS__" not in out:
            raise OSError("curl failed: " + r.stderr.decode("utf-8", "replace")[:200])
        text, code = out.rsplit("\n__STATUS__", 1)
        code = int(code.strip() or 0)
    else:
        req = urllib.request.Request(url, data=payload.encode("utf-8"), headers=hdrs)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                code, text = resp.status, resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            code, text = e.code, e.read().decode("utf-8", "replace")
    if code >= 400 or code == 0:
        raise ApiError(code, text)
    return decode(text, code)


def http_get_json(url, headers):
    req = urllib.request.Request(url, headers=dict({"User-Agent": bk.UA}, **headers))
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace"))


_GM = None


def gemini_models():
    """The flash models this key can really use today (asked from the service, because model names are retired over time), newest first; the 'latest' alias as the last resort."""
    global _GM
    if _GM is not None:
        return _GM
    env = os.environ.get("GEMINI_MODELS")
    if env:
        _GM = [m.strip() for m in env.split(",") if m.strip()]
        return _GM
    found = []
    try:
        d = http_get_json("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200", {"x-goog-api-key": os.environ["GEMINI_API_KEY"]})
        skip = ("preview", "exp", "image", "tts", "live", "audio", "thinking", "robotics", "computer", "embedding", "vision", "native")
        for m in d.get("models", []):
            n = m.get("name", "").replace("models/", "")
            if n.startswith("gemini-") and "flash" in n and "generateContent" in m.get("supportedGenerationMethods", []) and not any(w in n for w in skip):
                v = re.search(r"gemini-(\d+(?:\.\d+)?)", n)
                found.append((-(float(v.group(1)) if v else 0.0), "lite" in n, n))
    except Exception as ex:
        print("  ! gemini model list", type(ex).__name__, getattr(ex, "code", ""))
    names = [n for _, _, n in sorted(found)][:3]
    if "gemini-flash-latest" not in names:
        names.append("gemini-flash-latest")
    _GM = names
    print("gemini models:", _GM)
    return _GM


def providers():
    p = _providers()
    ok = LAST_OK[0]
    return sorted(p, key=lambda x: 0 if x[0] == ok else 1)       # the model that answered last goes first (the sort keeps the rest in order)


def _providers():
    p = []
    if os.environ.get("GITHUB_TOKEN"):
        for m in os.environ.get("PREMISE_MODELS", "openai/gpt-4.1-mini,openai/gpt-4o-mini").split(","):
            p.append(("github:" + m, "github", m.strip()))
    if os.environ.get("GEMINI_API_KEY"):
        for m in gemini_models():
            p.append(("gemini:" + m, "gemini", m))
    return p


def gh_chat(model, user_text):
    """GitHub Models, asked in the ways its documentation and its older address allow; the first way that returns a readable answer is kept for the rest of the run."""
    auth = {"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"]}
    body = {"model": model, "temperature": 0.4, "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user_text}]}
    variants = [
        ("https://models.github.ai/inference/chat/completions", dict(auth, **{"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"})),
        ("https://models.github.ai/inference/chat/completions", dict(auth, **{"Accept": "application/json"})),
        ("https://models.inference.ai.azure.com/chat/completions", dict(auth, **{"Accept": "application/json"})),
    ]
    order = ([variants[GH_OK[0]]] if GH_OK[0] is not None else []) + [v for i, v in enumerate(variants) if i != GH_OK[0]]
    last = None
    for url, headers in order:
        try:
            d = post(url, headers, body)
            GH_OK[0] = variants.index((url, headers)) if (url, headers) in variants else None
            return d["choices"][0]["message"]["content"]
        except ApiError as e:
            if e.code in (429, 500, 502, 503, 504):
                raise                                                    # busy: the caller waits and asks again
            print("  ! github way %s: HTTP %s %s" % (url.split("/")[2], e.code, (e.body or "")[:120].replace("\n", " ")))
            last = e
        except (ValueError, KeyError, IndexError, TypeError) as ex:
            print("  ! github way %s: unreadable (%s)" % (url.split("/")[2], type(ex).__name__))
            last = ex
    raise last if last else ValueError("no way worked")


def ask_model(user_text):
    """Returns the model's raw text, or None when every provider is out of reach right now."""
    for name, kind, model in providers():
        if name in DEAD:
            continue
        for attempt in range(3):
            try:
                if kind == "github":
                    out = gh_chat(model, user_text); LAST_OK[0] = name; return out
                d = post("https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % model, {"x-goog-api-key": os.environ["GEMINI_API_KEY"]},
                         {"systemInstruction": {"parts": [{"text": SYSTEM}]}, "contents": [{"role": "user", "parts": [{"text": user_text}]}],
                          "generationConfig": {"temperature": 0.4, "responseMimeType": "application/json"}})
                out = d["candidates"][0]["content"]["parts"][0]["text"]; LAST_OK[0] = name
                return out
            except ApiError as e:
                print("  ! %s HTTP %s %s" % (name, e.code, (e.body or "")[:200].replace("\n", " ")))
                if e.code == 429:
                    time.sleep(30 * (attempt + 1)); continue
                if e.code in (500, 502, 503, 504):
                    time.sleep(10 * (attempt + 1)); continue            # the service is busy: wait and ask again
                if e.code in (401, 403):
                    DEAD.update(n for n, k, _ in providers() if k == kind)          # no access with this credential: skip every model of it
                else:
                    DEAD.add(name)                                                    # unknown model or bad request: next model
                break
            except (KeyError, IndexError, TypeError, ValueError) as ex:
                # an answer that cannot be read is not going to be readable on the next try: GitHub Models (every way was tried) is left alone, a Gemini model too
                print("  ! %s unexpected answer (%s)" % (name, type(ex).__name__))
                if kind == "github":
                    DEAD.update(n for n, k, _ in providers() if k == "github")
                else:
                    DEAD.add(name)
                break
            except Exception as ex:
                print("  ! %s %s" % (name, type(ex).__name__))
                time.sleep(10 * (attempt + 1))
        else:
            FAILS[name] = FAILS.get(name, 0) + 1                     # three failed rounds in a run and the model is left alone
            if FAILS[name] >= 3:
                DEAD.add(name)
    return None


def write_premises(items):
    """items: list of dicts with title, kind, year, source. Returns {index: premise} for the ones that passed every rule."""
    payload = [{"i": i, "title": c["title"], "kind": c["kind"], "year": c["year"], "source": c["source"]} for i, c in enumerate(items)]
    raw = ask_model("Write the premise for each item.\n\n" + json.dumps(payload, ensure_ascii=False))
    out = {}
    if not raw:
        return out
    try:
        arr = json.loads(re.search(r"\{.*\}", raw, re.S).group(0))["items"]
    except Exception:
        print("  ! unreadable answer")
        return out
    for a in arr:
        try:
            i = int(a["i"]); p = a.get("premise")
        except Exception:
            continue
        if 0 <= i < len(items) and valid(p, items[i]["title"]):
            out[i] = p.strip()
        elif p:
            print("  - rejected:", str(p)[:90])
    return out


def main():
    if not providers():
        print("No model available (no GITHUB_TOKEN and no GEMINI_API_KEY): the premise bank stays as it is.")
        return
    bank = load_bank()
    print("bank has", len(bank), "premises; models:", [n for n, _, _ in providers()])
    tried = bk.load(TRIED, {})
    today = datetime.now(timezone.utc)

    def recently(c, days):
        t = tried.get(keys_for(c["title"], c["year"])[0])
        try:
            return t is not None and (today - datetime.strptime(t, "%Y-%m-%d").replace(tzinfo=timezone.utc)).days < days
        except Exception:
            return False

    todo = [c for c in candidates() if not any(k in bank for k in keys_for(c["title"], c["year"])[:1]) and not recently(c, 14)]
    print(len(todo), "titles without a premise; budget", MAX_CALLS * BATCH)
    dirty, calls, added, skipped = set(), 0, 0, 0

    def flush(batch):
        nonlocal calls, added
        got = write_premises(batch); calls += 1
        if got or providers():
            for c2 in batch:
                tried[keys_for(c2["title"], c2["year"])[0]] = today.strftime("%Y-%m-%d")
        for i, p in got.items():
            c2 = batch[i]
            for j, k in enumerate(keys_for(c2["title"], c2["year"])):
                if j == 0 or k not in bank:
                    bank[k] = {"p": p, "t": c2["title"], "y": c2["year"], "k": c2["kind"], "d": datetime.now(timezone.utc).strftime("%Y-%m-%d")}
                    dirty.add(shard(k))
            added += 1

    ready = []
    for c in todo:
        if calls >= MAX_CALLS or all(n in DEAD for n, _, _ in providers()):
            break
        c["source"] = source_for(c)
        if len(c["source"]) < 120:
            skipped += 1                       # the sources say nothing about the story: no premise, never a guess
            tried[keys_for(c["title"], c["year"])[0]] = today.strftime("%Y-%m-%d")
            continue
        ready.append(c)
        if len(ready) < BATCH:
            continue
        flush(ready); ready = []
        time.sleep(PAUSE)
    if ready and calls < MAX_CALLS and not all(n in DEAD for n, _, _ in providers()):
        flush(ready)
    save_bank(bank, dirty)
    with open(TRIED, "w", encoding="utf-8") as f:
        json.dump(dict(sorted(tried.items())[-6000:]), f, separators=(",", ":"))
    print("added", added, "premises in", calls, "calls; skipped (no usable source):", skipped)


if __name__ == "__main__":
    main()
