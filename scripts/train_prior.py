#!/usr/bin/env python3
"""
Learns, every day, what spoiler talk sounds like this week, and publishes it as models/prior.json for the apps' on-device learner.

Weak supervision from the news: a headline or short text that names a protected title is a positive example when it talks like a spoiler story (spoiler, leak,
revealed, ending, post-credits, who dies, cameo, twist) and a negative example when it is ordinary coverage of the same title. The cue words themselves are then
REMOVED from the text before learning, so the model has to find the OTHER words that go with spoiler stories (characters, places, scenes, "valhalla", "mask")
and can then recognise a post that talks about a scene without ever using a cue word or the title.
The prior is only published when it predicts a held-out part of the examples well enough; otherwise the previous one stays. The apps add it to their own
learning with a fixed small scale and their own examples override it.
"""
import os, re, sys, json, random
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import build_knowledge as bk
import spoiler_model as sm

OUT = os.path.join(ROOT, "models", "prior.json")
CUES = bk.SPOILER_CUES            # the same cue words the leak harvester uses


def examples():
    items = [(src, t + ". " + d) for src, t, d in bk.news()]
    titles = []
    for e in bk.load(os.path.join(HERE, "titles.json"), []):
        titles.append(e["title"])
    for kind in ("movie", "series", "game", "anime"):
        for e in bk.load(os.path.join(ROOT, "discovery", kind + ".json"), [])[:12]:
            if e.get("n"):
                titles.append(e["n"])
    out, seen = [], set()
    for title in dict.fromkeys(titles):
        key = re.sub(r"[^a-z0-9 ]", "", title.lower()).split(":")[0].strip()
        tail = re.sub(r"[^a-z0-9 ]", "", title.split(":")[-1].lower()).strip()
        tk = sm.title_key(title)
        blobs = items + (bk.gdelt_items(title) if os.environ.get("TRAIN_GDELT", "1") == "1" else [])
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
            out.append((sm.features(masked, "NEWS", "news", None, tk, None), label))
    return out


def run(data, rng=None, epochs=6):
    rng = rng or random.Random(7)
    rng.shuffle(data)
    cut = max(1, int(len(data) * 0.15))
    hold, train = data[:cut], data[cut:]
    pos = sum(1 for _, y in train if y == 1); neg = len(train) - pos
    if pos < 15 or neg < 15:
        return None, None
    wp, wn = len(train) / (2.0 * pos), len(train) / (2.0 * neg)       # both kinds count equally
    m = sm.Model()
    for _ in range(epochs):
        rng.shuffle(train)
        for f, y in train:
            m.train(f, y, wp if y == 1 else wn)
    acc = sum(1 for f, y in hold if (m.predict(f) >= 0.5) == (y == 1)) / len(hold)
    return m, acc


def main():
    data = examples()
    print("examples:", len(data), "positives:", sum(y for _, y in data))
    m, acc = run(data)
    if m is None:
        print("too few examples of one kind: the previous prior stays")
        return
    print("held-out accuracy: %.3f" % acc)
    if acc < 0.70:
        print("not good enough to publish: the previous prior stays")
        return
    prior = m.export_prior()
    prior["bias"] = 0.0                       # the share of spoiler stories in the news is not the share on a phone
    prior["acc"] = round(acc, 3); prior["n"] = len(data)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(prior, f, separators=(",", ":"))
    print("wrote", OUT, "with", len(prior["w"]), "weights")


if __name__ == "__main__":
    main()
