#!/usr/bin/env python3
"""Offline tests of the premise rules and of the job (no network, no model): python3 scripts/test_premises.py"""
import os, sys, json, tempfile, importlib.util
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import build_premises as bp

GOOD = ["Earth's mightiest heroes, joined by the Fantastic Four and other teams, face a threat that reaches across the multiverse and is tied to Doctor Doom.",
        "A harbor guard in a drowned port town must find out who is stealing the tide charts before the storm season begins.",
        "A teacher wakes alone on a spacecraft with no memory and must work out how to save the Earth from a threat to the sun."]
BAD = ["The film follows a group of friends who travel to the coast.",
       "Development of the film began in March 2022 with Jane Roe attached as writer and director.",
       "Actor Name leads an ensemble cast as Captain Hero in this saga.",
       "A hero must stop a villain, but in the end he dies saving the city and the twist is revealed.",
       "It is the third chapter of a saga set in the far future.",
       "Directed by Jane Roe, the film stars Actor Name as a detective who hunts a killer.",
       "Follows a girl who finds a map and sets out across a desert to find a lost city of glass.",
       "Short."]
fails = 0
for g in GOOD:
    if not bp.valid(g): print("FAIL good rejected:", g); fails += 1
for b in BAD:
    if bp.valid(b): print("FAIL bad accepted:", b); fails += 1
# the seed premises all obey the rules, and the app and the job compute the same shard
spec = importlib.util.spec_from_file_location("sp", os.path.join(HERE, "seed_premises.py")); sp = importlib.util.module_from_spec(spec); spec.loader.exec_module(sp)
for t, k, y, p in sp.SEED:
    if not bp.valid(p, t): print("FAIL seed:", t); fails += 1
if bp.shard("hades-ii-2025") != "82": print("FAIL shard parity"); fails += 1
# a whole run with a fake model: good answers saved, bad ones rejected, nothing tried twice
tmp = tempfile.mkdtemp(); bp.PREM = os.path.join(tmp, "premises"); bp.TRIED = os.path.join(tmp, "tried.json")
os.environ["GITHUB_TOKEN"] = "x"
bp.candidates = lambda: [{"title": "Night Harbor", "kind": "movie", "year": "2026"}, {"title": "No Source", "kind": "game", "year": "2026"}, {"title": "Glass Desert", "kind": "series", "year": "2026"}]
bp.source_for = lambda c: ("Encyclopedia intro: x " * 40) if c["title"] != "No Source" else ""
def fake(user):
    items = json.loads(user.split("\n\n", 1)[1])
    return json.dumps({"items": [{"i": it["i"], "premise": GOOD[1] if it["title"] == "Night Harbor" else BAD[0]} for it in items]})
bp.ask_model = fake; bp.PAUSE = 0
bp.main()
bank = {}
for f in os.listdir(bp.PREM): bank.update(json.load(open(os.path.join(bp.PREM, f))))
if set(bank) != {"night-harbor-2026", "night-harbor"}: print("FAIL bank keys:", set(bank)); fails += 1
bp.main()
print("premise tests:", "all passed" if not fails else "%d FAILED" % fails)
sys.exit(1 if fails else 0)
