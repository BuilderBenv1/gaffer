"""The live test, run from Vercel. The browser asks for small steps, so nothing hits the time limit.

Keys stay on the server. Every action needs RUN_PASSWORD, because each one spends API credit.
"""
import hmac, json, os, sys, time, traceback
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gaffer import dataset, debrief, estimator, loop
from gaffer.db import Jobs
from gaffer.meko import Meko
from gaffer.score import score

ARMS = ("none", "table", "all_notes", "meko", "gaffer", "lean")
SETS = {"practice": "heldout", "final": "final", "hard": "hard"}
BATCH = 15


def save_lessons(store, job, lessons):
    if not lessons: return
    conv = store.conversation(f"Debrief for {job['id']}")
    for x in lessons:
        store.remember(x["text"], conv, dict(job_id=job["id"], date=job["date"], kind="lesson"))


def last_saved(shop, notes, start):
    """After a dropped connection the last batch may have been saved without the browser hearing. Find where we got to."""
    try:
        conv = shop.conversation("Checking what is loaded")
        got = {m.get("data") or m.get("memory") for m in shop.call("memory_get_all", conversation_id=conv, agent_id=shop.agent)["memories"]}
        while start < len(notes) and estimator.note_line(notes[start]) in got: start += 1  # stop at the first gap
        return start
    except Exception:
        traceback.print_exc()
        return start  # worst case a few notes are saved twice, and search drops repeats


def stores(b, arm="gaffer"):
    p = b["packs"]
    if arm not in ("meko", "gaffer", "lean"): return {}
    out = dict(shop=Meko(datapack=p["shop"]), record=Meko(datapack=p["record"]))
    if arm != "meko": out["lessons"] = Meko(datapack=p["lessons"], agent="debrief")
    return out


def act(b):
    a = b.get("action")
    jobs, notes, tests = dataset.load(SETS[b.get("set", "practice")])
    if a == "check":
        return dict(anthropic=bool(os.environ.get("ANTHROPIC_API_KEY")), meko=bool(os.environ.get("MEKO_TOKEN")),
                    model=estimator.MODEL, notes=len(notes), practice=[t["id"] for t in tests],
                    hard=[t["id"] for t in dataset.load("hard")[2]],
                    debriefs=[j["id"] for j in jobs if j["actual_hours"] > j["quoted_hours"] * (1 + debrief.WORTH_A_LOOK)])
    if a == "postgres":  # which of Meko's own Postgres (AMP) tools does this account have?
        tools = Meko().rpc("tools/list").get("tools", [])
        return dict(total=len(tools), amp=[dict(name=t["name"], description=t.get("description", ""), args=t.get("inputSchema"))
                                           for t in tools if t["name"].startswith("amp")])
    if a == "packs":
        when = time.strftime("%d%b-%H%M")
        return {k: Meko(agent=k).new_datapack(f"gaffer-{k}-{when}") for k in ("shop", "lessons", "record")}
    if a == "load":
        start, done, m, convs = int(b["start"]), 0, Meko(datapack=b["packs"]["shop"], agent="shop-floor"), {}
        if b.get("resumed"): start = last_saved(m, notes, start)
        try:
            for n in notes[start:start + BATCH]:
                who = n["by"].replace(" ", "-")
                if who not in convs: convs[who] = m.conversation(f"Notes from the {n['by']}", who)
                m.remember(estimator.note_line(n), convs[who], dict(job_id=n["job_id"], date=n["date"], by=n["by"]), who)
                done += 1
        except Exception as e:  # say how far we got, so a retry doesn't save the same notes twice
            return dict(next=start + done, error=str(e)[:400])
        return dict(next=start + done)
    if a == "debrief":
        job = next(j for j in jobs if j["id"] == b["id"])
        keep, luck, usage = debrief.debrief(job, notes)
        save_lessons(Meko(datapack=b["packs"]["lessons"], agent="debrief"), job, keep)
        return dict(id=job["id"], lessons=keep, bad_luck=luck, usage=usage)
    if a == "quote":
        arm, t = b["arm"], next(t for t in tests if t["id"] == b["id"])
        if arm not in ARMS: raise ValueError("unknown version")
        return estimator.quote(arm, t, Jobs(jobs), notes, **stores(b, arm))
    if a == "score":
        return score(b["rows"], tests, notes)
    if a == "loop_quote":
        after = bool(b.get("after"))
        s = stores(b); s.pop("record")
        r = estimator.quote("gaffer", loop.NEXT, Jobs(jobs + ([loop.JOB] if after else [])), notes, **s)
        return dict(r, enquiry=loop.NEXT["enquiry"], standard_hours=loop.NEXT["standard_hours"],
                    found=any(loop.JOB["id"] in h["text"] for h in r["evidence"]))
    if a == "loop_debrief":
        keep, luck, usage = debrief.debrief(loop.JOB, [loop.NOTE])
        save_lessons(Meko(datapack=b["packs"]["lessons"], agent="debrief"), loop.JOB, keep)
        return dict(job=loop.JOB, note=loop.NOTE, lessons=keep, bad_luck=luck, usage=usage)
    raise ValueError("unknown action")


class handler(BaseHTTPRequestHandler):
    def reply(self, code, data):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json"); self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

    def do_POST(self):
        want = os.environ.get("RUN_PASSWORD", "")
        if not want: return self.reply(503, dict(error="RUN_PASSWORD isn't set in Vercel yet."))
        if not hmac.compare_digest(self.headers.get("X-Run-Password", "").encode(), want.encode()):
            return self.reply(401, dict(error="Wrong password."))
        try:
            self.reply(200, act(json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))))
        except Exception as e:
            traceback.print_exc()
            detail = ""
            if hasattr(e, "read"):
                try: detail = " " + e.read().decode()[:300]
                except Exception: pass
            self.reply(502, dict(error=f"{type(e).__name__}: {str(e)[:400]}{detail}"))
