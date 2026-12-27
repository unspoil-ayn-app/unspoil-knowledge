"""
The same learner as the app's engine/SpoilerModel.kt, in Python, for the cloud side: it learns the vocabulary of what is being spoiled this week and writes it as a
prior that the apps add to their own, on-device learning. Same hash (FNV-1a, 18 bits), same feature keys, same text normalisation for plain text, same maths.
A parity test (test_parity.py with docs/tools/compile-check/tests/ModelTest.kt) keeps both sides identical.
"""
import re, math, unicodedata

BITS = 18
SIZE = 1 << BITS
LR = 0.35
L2 = 1e-5
CLIP = 8.0


def fnv(key, bits=BITS):
    h = 0x811C9DC5
    for b in key.encode("utf-8"):
        h ^= b
        h = (h * 16777619) & 0xFFFFFFFF
    return h & ((1 << bits) - 1)


_camel = re.compile(r"(?<=[a-z])(?=[A-Z])")
_spaced = re.compile(r"(?<![a-z0-9])(?:[a-z][ .\-_]){3,}[a-z](?![a-z0-9])")
_poss = re.compile(r"['\u2019`]s(?![a-z])")
_inword = re.compile(r"(?<=[a-z])['\u2019`](?=[a-z])")
_notword = re.compile(r"[^a-z0-9]+")
_episode = re.compile(r"^s\d{1,2}e\d{1,3}$")
_repeats = re.compile(r"([a-z])\1{2,}")
_leet = {"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t"}


def normalize(text):
    """The app's Normalizer.normalize for plain Latin text (accents, digits-as-letters, repeated letters, spaced letters). Words joined by single spaces."""
    if not text:
        return " "
    t = _camel.sub(" ", text)
    t = unicodedata.normalize("NFKD", t)
    t = "".join(c for c in t if not unicodedata.category(c).startswith("M"))
    t = t.lower().replace("#", " ")
    t = re.sub(r"(?<=[a-z])@(?=[a-z])", "a", t)
    t = re.sub(r"(?<=[a-z])\$(?=[a-z])", "s", t)
    t = _spaced.sub(lambda m: "".join(c for c in m.group(0) if c.isalpha()), t)
    t = _poss.sub("", t)
    t = _inword.sub("", t)
    t = _notword.sub(" ", t).strip()
    if not t:
        return " "
    out = [" "]
    for w in t.split(" "):
        x = w
        if not _episode.match(x) and any(c.isalpha() for c in x) and any(c.isdigit() for c in x):
            x = "".join(_leet.get(c, c) for c in x)
        x = _repeats.sub(lambda m: m.group(1) * 2, x)
        out.append(x + " ")
    return "".join(out)


def tokens(text):
    return [w for w in normalize(text).split(" ") if len(w) >= 2][:150]


def title_key(name):
    if not name:
        return None
    k = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60]
    return k or None


def keys(text, typ, pkg, account=None, tkey=None, ev=None):
    """ev: None or (spoiler, soft, strong_name, spoiler_word, entities) booleans and an int."""
    toks = tokens(text)
    text_keys = []
    seen = set()

    def add(k):
        if k not in seen:
            seen.add(k)
            text_keys.append(k)
    for t in toks:
        add("u:" + t)
    for i in range(len(toks) - 1):
        add("b:%s %s" % (toks[i], toks[i + 1]))
    if tkey:
        for t in toks[:80]:
            add("t:%s:%s" % (tkey, t))
    ctx = ["type:" + typ, "app:" + pkg]
    if account and account.strip():
        ctx.append("acct:" + normalize(account).strip())
    if tkey:
        ctx.append("title:" + tkey)
    if ev is not None:
        spoiler, soft, strong, word, ents = ev
        if spoiler: ctx.append("ev:spoiler")
        if soft: ctx.append("ev:soft")
        if strong: ctx.append("ev:strong")
        if word: ctx.append("ev:word")
        ctx.append("ev:ents:%d" % min(ents, 3))
    return text_keys, ctx


def features(text, typ, pkg, account=None, tkey=None, ev=None, title_only=False):
    """title_only: only the features that belong to one title (its words and its own marker). The cloud trainer learns from news and encyclopedia text, whose
    style is not the style of posts, so it publishes only what is about a title (a character, a scene, a place), never the style of the writing."""
    tk, ck = keys(text, typ, pkg, account, tkey, ev)
    if title_only:
        tk = [k for k in tk if k.startswith("t:")]
        ck = [k for k in ck if k.startswith("title:")]
    scale = 0.0 if not tk else 1.0 / math.sqrt(len(tk))
    idx = [fnv(k) for k in tk] + [fnv(k) for k in ck]
    vals = [scale] * len(tk) + [1.0] * len(ck)
    return idx, vals


class Model:
    def __init__(self):
        self.w = {}
        self.g = {}
        self.bias = 0.0
        self.gbias = 0.0
        self.n = 0
        self.right = 0.0

    def logit(self, f):
        idx, vals = f
        return self.bias + sum(self.w.get(i, 0.0) * v for i, v in zip(idx, vals))

    def predict(self, f):
        z = max(-30.0, min(30.0, self.logit(f)))
        return 1.0 / (1.0 + math.exp(-z))

    def train(self, f, label, weight=1.0):
        idx, vals = f
        p = self.predict(f)
        self.n += 1
        self.right += 1.0 if (p >= 0.5) == (label == 1) else 0.0
        err = (p - label) * weight
        for i, v in zip(idx, vals):
            w = self.w.get(i, 0.0)
            grad = err * v + L2 * w
            self.g[i] = self.g.get(i, 0.0) + grad * grad
            self.w[i] = max(-CLIP, min(CLIP, w - LR * grad / (math.sqrt(self.g[i]) + 1e-6)))
        self.gbias += err * err
        self.bias = max(-CLIP, min(CLIP, self.bias - LR * err / (math.sqrt(self.gbias) + 1e-6)))

    def export_prior(self, top=6000):
        items = sorted(self.w.items(), key=lambda kv: -abs(kv[1]))[:top]
        return {"v": 1, "bits": BITS, "bias": round(self.bias, 5), "w": {str(i): round(v, 5) for i, v in items if abs(v) > 0.02}}
