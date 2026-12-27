#!/usr/bin/env python3
"""
Learns, every day, what spoiler talk sounds like for the titles that matter now, and publishes it as models/prior.json for the apps' on-device learner.

Two sources of weak supervision, both about named titles:
  1. The plot section of a title's encyclopedia article is spoiler text (it tells what happens); the production, release and reception sections of the same
     article are ordinary coverage. Both are plentiful and reliable for every title that is already out.
  2. The news: a headline that names the title and talks like a spoiler story (spoiler, leak, revealed, ending, post-credits, who dies, cameo, twist) is a
     positive, other coverage of the same title a negative. The cue words are removed first, so the model has to find the OTHER words of spoiler stories.
Only features that belong to one title are learned (its characters, scenes, places: "t:<title>:<word>"), never the style of the writing: news and encyclopedia
prose do not sound like posts, and the style must not leak into the apps. The prior is published only when five-fold cross-validation shows a balanced accuracy
of at least 0.70 (the mean of the recall on both kinds, so that a model which says "no spoiler" to everything cannot pass); otherwise the previous prior stays.
"""
import os, re, sys, json, random
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import build_knowledge as bk
import build_premises as bpm
import spoiler_model as sm

OUT = os.path.join(ROOT, "models", "prior.json")
CUES = bk.SPOILER_CUES
PLOT = ("plot", "plot summary", "synopsis", "story", "storyline", "plot synopsis")
COVERAGE = ("production", "development", "release", "reception", "critical response", "marketing", "box office", "casting", "music", "soundtrack", "accolades", "filming")
PER_TITLE = 14                      # sentences of each kind per title, so that no single title dominates


def title_list():
    out = []
    for e in bk.load(os.path.join(HERE, "titles.json"), []):
        out.append((e["title"], e.get("kind", "movie"), ""))
    for kind in ("movie", "series", "game", "anime"):
        for e in bk.load(os.path.join(ROOT, "discovery", kind + ".json"), [])[:20]:
            if e.get("n"):
                out.append((e["n"], kind, e.get("y", "")))
    seen, res = set(), []
    for t in out:
        if t[0] not in seen:
            seen.add(t[0]); res.append(t)
    return res


def sections(page):
    """{lowercase section name: text} of an encyclopedia article."""
    d = bk.jget(bpm.WP + "?action=query&format=json&prop=extracts&explaintext=1&exsectionformat=wiki&redirects=1&titles=" + bpm.urllib.parse.quote(page), timeout=40)
    txt = ""
    for p in ((d or {}).get("query", {}).get("pages", {})).values():
        txt = p.get("extract", "") or ""
    out = {}
    for m in re.finditer(r"\n== (.+?) ==\n(.*?)(?=\n== |\Z)", "\n" + txt, re.S):
        out[m.group(1).strip().lower()] = m.group(2)
    return out


def sentences(text, n):
    out = []
    for s in re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", text)):
        if 6 <= len(s.split()) <= 60:
            out.append(s.strip())
    return out[:n]


def wiki_examples(titles, limit=60):
    out = []
    for title, kind, year in titles[:limit]:
        try:
            page = bpm.wp_find(title, kind, year)
            if not page:
                continue
            secs = sections(page)
        except Exception as ex:
            print("  ! wiki", title[:30], type(ex).__name__); continue
        plot = next((secs[k] for k in PLOT if k in secs), "")
        cover = " ".join(secs[k] for k in COVERAGE if k in secs)
        if not plot or not cover:
            continue                                    # not out yet, or no coverage sections: nothing to compare
        tk = sm.title_key(title)
        for s in sentences(plot, PER_TITLE):
            out.append((sm.features(s, "WIKI", "wiki", None, tk, None, title_only=True), 1))
        for s in sentences(cover, PER_TITLE):
            out.append((sm.features(s, "WIKI", "wiki", None, tk, None, title_only=True), 0))
    return out


def news_examples(titles, limit=20):
    items = [(src, t + ". " + d) for src, t, d in bk.news()]
    out, seen = [], set()
    for i, (title, kind, year) in enumerate(titles):
        key = re.sub(r"[^a-z0-9 ]", "", title.lower()).split(":")[0].strip()
        tail = re.sub(r"[^a-z0-9 ]", "", title.split(":")[-1].lower()).strip()
        tk = sm.title_key(title)
        blobs = list(items)
        if i < limit and os.environ.get("TRAIN_GDELT", "1") == "1":
            blobs += bk.gdelt_items(title)
        for src, blob in blobs:
            low = blob.lower()
            if (key and key not in low) and (tail and tail not in low):
                continue
            label = 1 if CUES.search(blob) else 0
            masked = CUES.sub(" ", blob)
            sig = (tk, masked[:80])
            if sig in seen:
                continue
            seen.add(sig)
            out.append((sm.features(masked, "NEWS", "news", None, tk, None, title_only=True), label))
    return out


def fit(train, epochs=6, rng=None):
    rng = rng or random.Random(7)
    pos = sum(1 for _, y in train if y == 1); neg = len(train) - pos
    wp, wn = len(train) / (2.0 * max(1, pos)), len(train) / (2.0 * max(1, neg))        # both kinds count equally
    m = sm.Model()
    train = list(train)
    for _ in range(epochs):
        rng.shuffle(train)
        for f, y in train:
            m.train(f, y, wp if y == 1 else wn)
    return m


def balanced_accuracy(m, data):
    tp = sum(1 for f, y in data if y == 1 and m.predict(f) >= 0.5); np_ = sum(1 for _, y in data if y == 1)
    tn = sum(1 for f, y in data if y == 0 and m.predict(f) < 0.5); nn = sum(1 for _, y in data if y == 0)
    rec = [tp / np_ if np_ else None, tn / nn if nn else None]
    rec = [r for r in rec if r is not None]
    return sum(rec) / len(rec) if rec else 0.0


def cross_validate(data, folds=5, seed=7):
    rng = random.Random(seed)
    pos = [d for d in data if d[1] == 1]; neg = [d for d in data if d[1] == 0]
    rng.shuffle(pos); rng.shuffle(neg)
    scores = []
    for k in range(folds):
        test = pos[k::folds] + neg[k::folds]
        train = [d for i, d in enumerate(pos) if i % folds != k] + [d for i, d in enumerate(neg) if i % folds != k]
        if not test or not train:
            continue
        scores.append(balanced_accuracy(fit(train, rng=random.Random(seed + k)), test))
    return sum(scores) / len(scores) if scores else 0.0


def run(data):
    """(model, cross-validated balanced accuracy), or (None, None) when there are too few examples of one kind."""
    pos = sum(1 for _, y in data if y == 1); neg = len(data) - pos
    if pos < 20 or neg < 20:
        return None, None
    return fit(data), cross_validate(data)


def main():
    titles = title_list()
    wiki = wiki_examples(titles)
    news = news_examples(titles)
    data = wiki + news
    print("titles:", len(titles), "| encyclopedia examples:", len(wiki), "| news examples:", len(news), "| positives:", sum(y for _, y in data), "of", len(data))
    m, acc = run(data)
    if m is None:
        print("too few examples of one kind: the previous prior stays")
        return
    print("cross-validated balanced accuracy: %.3f" % acc)
    if acc < 0.70:
        print("not good enough to publish: the previous prior stays")
        return
    prior = m.export_prior()
    prior["bias"] = 0.0                       # the share of spoiler text in the training data is not the share on a phone
    prior["acc"] = round(acc, 3); prior["n"] = len(data)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(prior, f, separators=(",", ":"))
    print("wrote", OUT, "with", len(prior["w"]), "weights")


if __name__ == "__main__":
    main()
