#!/usr/bin/env python3
"""Writes the files that docs/tools/compile-check/tests/ModelTest.kt checks the app's Kotlin learner against: python3 scripts/make_parity.py <folder>"""
import os, sys, json, random
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import spoiler_model as sm

CASES = [
    ("Thor dies in Doomsday and the mask scene is wild", "FEED", "com.instagram.android", "Marvel Fan", "avengers-doomsday", (True, False, True, True, 2)),
    ("Robert Downey Jr. age and birthday, how old is he", "VIDEO", "com.google.android.youtube", None, "avengers-doomsday", (False, True, False, False, 1)),
    ("5 b!tches and the 3rd act... Doctor Doom's plan #Doomsday", "TEXT", "com.facebook.katana", "Daily Film", "avengers-doomsday", None),
    ("Grand Theft Auto VI ending explained, the final mission", "REEL", "com.zhiliaoapp.musically", "gamer_x", "grand-theft-auto-vi", (True, False, True, True, 3)),
    ("S01E04 recap: nothing to see here", "COMMENT", "com.instagram.android", None, None, None),
    ("a b c d e", "FEED", "pkg", None, None, (False, False, False, False, 0)),
]

def main(out):
    os.makedirs(out, exist_ok=True)
    rng = random.Random(3)
    # a toy prior with some weights on the features of the cases and some elsewhere
    m = sm.Model()
    pos = ["thor dies", "mask scene", "ending explained", "final mission", "doom plan"]
    for _ in range(80):
        f = sm.features(rng.choice(pos) + " doomsday", "NEWS", "news", None, "avengers-doomsday", None); m.train(f, 1)
        f = sm.features(rng.choice(["age birthday", "red carpet", "interview tour"]) + " doomsday", "NEWS", "news", None, "avengers-doomsday", None); m.train(f, 0)
    prior = m.export_prior(); prior["bias"] = 0.0
    with open(os.path.join(out, "prior.tsv"), "w") as f:
        f.write("bias\t0\n")
        for i, v in prior["w"].items(): f.write("w\t%s\t%.9g\n" % (i, v))
    with open(os.path.join(out, "cases.tsv"), "w") as f:
        for text, typ, pkg, acct, tkey, ev in CASES:
            idx, vals = sm.features(text, typ, pkg, acct, tkey, ev)
            z = sum(prior["w"].get(str(i), 0.0) * 0.6 * v for i, v in zip(idx, vals))
            p = 1.0 / (1.0 + __import__("math").exp(-max(-30, min(30, z))))
            f.write("\t".join([text, typ, pkg, acct or "-", tkey or "-", ",".join(str(int(x)) for x in ev) if ev else "-", ",".join(map(str, idx)), ",".join("%.9g" % v for v in vals), "%.9g" % p]) + "\n")
    print("wrote", out, len(CASES), "cases,", len(prior["w"]), "prior weights")

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/parity")
