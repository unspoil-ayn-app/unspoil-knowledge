#!/usr/bin/env python3
"""Offline tests of the cloud learner (no network): python3 scripts/test_prior.py"""
import os, sys, random
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import build_knowledge as bk, build_premises as bpm, train_prior as tp, spoiler_model as sm
fails = 0
def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ("  [%s]" % detail if detail else "")); fails += 0 if ok else 1

rng = random.Random(2)
plot_words = "valhalla mask savage hulk dinosaur vision pod cyclops forges battleworld latveria multiverse".split()
cov_words = "interview premiere carpet fans trailer merchandise tickets screening poster press tour budget".split()
para = lambda ws, n=10: " ".join("He %s and the %s in a %s that was %s today again." % tuple(rng.sample(ws, 4)) for _ in range(n))
bpm.wp_find = lambda t, k, y: "Page " + t
tp.sections = lambda page: {"plot": para(plot_words), "production": para(cov_words), "release": para(cov_words, 6)}
titles = [("Doom Movie %d" % i, "movie", "2026") for i in range(6)]
data = tp.wiki_examples(titles)
check("encyclopedia examples of both kinds, per-title cap respected", 60 <= len(data) <= 6 * 28 and 20 <= sum(y for _, y in data) <= 6 * 14, "%d examples" % len(data))
check("only title features are learned (no style features)", all(sm.fnv("u:he") not in f[0] for f, _ in data))
m, acc = tp.run(data)
check("cross-validated balanced accuracy", m is not None and acc >= 0.9, "%.3f" % (acc or 0))
tk = sm.title_key("Doom Movie 1")
p1 = m.predict(sm.features("that valhalla scene with the mask and the pod", "FEED", "com.instagram.android", None, tk, None, title_only=True))
p0 = m.predict(sm.features("press tour interview and red carpet tickets", "FEED", "com.instagram.android", None, tk, None, title_only=True))
check("learned vocabulary separates spoiler talk from coverage", p1 > 0.65 and p0 < 0.3, "%.2f vs %.2f" % (p1, p0))
imb = [(f, 1) for f, y in data if y == 1][:3] + [(f, 0) for f, y in data if y == 0]
check("too few of one kind: nothing is published", tp.run(imb)[0] is None)
# a model that answers "no spoiler" to everything must fail the gate (balanced accuracy)
class Never:
    def predict(self, f): return 0.0
check("say-no-to-everything scores 0.5, not 0.9", abs(tp.balanced_accuracy(Never(), [(None, 1)] * 5 + [(None, 0)] * 95) - 0.5) < 1e-9)
print("prior tests:", "all passed" if not fails else "%d FAILED" % fails)
sys.exit(1 if fails else 0)
