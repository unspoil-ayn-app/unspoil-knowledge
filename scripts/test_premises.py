#!/usr/bin/env python3
"""Offline tests of the premise rules and of the job (no network, no model): python3 scripts/test_premises.py"""
import os, sys, json, tempfile, importlib.util
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import build_premises as bp
REAL_ASK = bp.ask_model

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

# ---- the model services: every shape of answer, errors, retries (a local server stands in for the real ones)
import threading, http.server, shutil
class H(http.server.BaseHTTPRequestHandler):
    mode = "json"
    def log_message(self, *a): pass
    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0)); self.rfile.read(n)
        m = H.mode
        body, code = {"json": ('{"choices":[{"message":{"content":"ok"}}]}', 200), "bom": ('\ufeff{"choices":[{"message":{"content":"bom"}}]}', 200),
                      "text": ('Here you go: {"choices":[{"message":{"content":"text"}}]} thanks', 200),
                      "sse": ('data: {"choices":[{"delta":{"content":"he"}}]}\n\ndata: {"choices":[{"delta":{"content":"llo"}}]}\n\ndata: [DONE]\n', 200),
                      "403": ('{"error":"no access"}', 403), "503": ('{"error":"busy"}', 503), "garbage": ("<html>nope</html>", 200)}[m]
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(body.encode("utf-8"))
srv = http.server.HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
url = "http://127.0.0.1:%d/x" % srv.server_address[1]
def content(d): return d["choices"][0]["message"]["content"]
for use_curl in (True, False):
    real_which = shutil.which
    if not use_curl: bp.shutil.which = lambda name: None
    tag = "curl" if use_curl else "urllib"
    for mode, want in (("json", "ok"), ("bom", "bom"), ("text", "text"), ("sse", "hello")):
        H.mode = mode
        try: got = content(bp.post(url, {"Authorization": "Bearer x"}, {"a": 1}))
        except Exception as e: got = "EXC %s" % type(e).__name__
        if got != want: print("FAIL post %s %s: %s" % (tag, mode, got)); fails += 1
    for mode, code in (("403", 403), ("503", 503)):
        H.mode = mode
        try: bp.post(url, {}, {}); print("FAIL post %s %s: no error" % (tag, mode)); fails += 1
        except bp.ApiError as e:
            if e.code != code: print("FAIL post %s %s: code %s" % (tag, mode, e.code)); fails += 1
    H.mode = "garbage"
    try: bp.post(url, {}, {}); print("FAIL garbage accepted"); fails += 1
    except ValueError: pass
    bp.shutil.which = real_which

# ask_model: a busy service is asked again, no access kills the provider, an unknown model goes to the next one, an unexpected shape never crashes
import time as _t
_sleep = _t.sleep; _t.sleep = lambda s: None
os.environ["GITHUB_TOKEN"] = "x"; os.environ.pop("GEMINI_API_KEY", None); bp.DEAD.clear()
calls = []
seq = [bp.ApiError(503, "busy"), bp.ApiError(503, "busy"), {"choices": [{"message": {"content": "answer"}}]}]
def fake_post(url, headers, body, timeout=120):
    calls.append(body.get("model")); x = seq.pop(0)
    if isinstance(x, Exception): raise x
    return x
bp.post = fake_post
if REAL_ASK("q") != "answer" or len(calls) != 3: print("FAIL retry on 503", calls); fails += 1
bp.DEAD.clear(); calls.clear(); seq = [bp.ApiError(404, "no such model"), {"choices": [{"message": {"content": "second"}}]}]
# a 404 is first met with the other ways of asking, then the next model: the answer of the second try is what counts
if REAL_ASK("q") != "second": print("FAIL answer after a 404", calls); fails += 1
bp.DEAD.clear(); calls.clear(); bp.GH_OK[0] = None; seq = [bp.ApiError(404, "x"), bp.ApiError(404, "x"), bp.ApiError(404, "x"), {"choices": [{"message": {"content": "next model"}}]}]
if REAL_ASK("q") != "next model" or calls[0] == calls[3]: print("FAIL next model after three 404", calls); fails += 1
bp.DEAD.clear(); calls.clear(); seq = [bp.ApiError(403, "no access")]
if REAL_ASK("q") is not None or len([n for n, _, _ in bp.providers() if n not in bp.DEAD]) != 0: print("FAIL 403 must stop the provider"); fails += 1
bp.DEAD.clear(); seq = [{"unexpected": 1}, {"unexpected": 1}]
if REAL_ASK("q") is not None: print("FAIL odd shape"); fails += 1

# GitHub Models: the ways of asking are tried in turn, the one that works is kept, an unreadable answer everywhere leaves GitHub alone
bp.DEAD.clear(); bp.GH_OK[0] = None; bp.FAILS.clear(); bp.LAST_OK[0] = None
urls = []
def fake_gh(url, headers, body, timeout=90):
    urls.append(url)
    if "azure" in url: return {"choices": [{"message": {"content": "azure ok"}}]}
    raise ValueError("unreadable body")
bp.post = fake_gh
if REAL_ASK("q") != "azure ok" or bp.GH_OK[0] != 2: print("FAIL third way", bp.GH_OK, urls); fails += 1
urls.clear()
if REAL_ASK("q") != "azure ok" or "azure" not in urls[0]: print("FAIL the working way must be asked first", urls); fails += 1
bp.DEAD.clear(); bp.GH_OK[0] = None
def fake_none(url, headers, body, timeout=90): raise ValueError("unreadable body")
bp.post = fake_none
if REAL_ASK("q") is not None or [n for n, k, _ in bp.providers() if k == "github" and n not in bp.DEAD]: print("FAIL unreadable everywhere must stop GitHub"); fails += 1
# the model that answered last is asked first; a model that fails three rounds is left alone
os.environ["GEMINI_API_KEY"] = "k"; bp._GM = ["g-one", "g-two"]; bp.DEAD.clear(); bp.LAST_OK[0] = "gemini:g-two"
if bp.providers()[0][0] != "gemini:g-two": print("FAIL last good model first"); fails += 1
bp.LAST_OK[0] = None; bp.FAILS.clear(); bp.DEAD.clear(); os.environ.pop("GITHUB_TOKEN", None)
def fake_busy(url, headers, body, timeout=90): raise bp.ApiError(503, "busy")
bp.post = fake_busy
for _ in range(3): REAL_ASK("q")
if "gemini:g-one" not in bp.DEAD: print("FAIL three failed rounds must leave a model alone", bp.FAILS, bp.DEAD); fails += 1
os.environ.pop("GEMINI_API_KEY", None)
_t.sleep = _sleep
print("premise tests:", "all passed" if not fails else "%d FAILED" % fails)
sys.exit(1 if fails else 0)
