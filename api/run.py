"""The live test, run from Vercel. The browser asks for small steps, so nothing hits the time limit.

Keys stay on the server. Every action needs RUN_PASSWORD, because each one spends API credit.
"""
import hmac, json, os, sys, time, traceback
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gaffer import dataset, debrief, desk, estimator, loop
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
    if a.startswith("desk_"): return desk_act(a[5:], b)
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


RECORD = "13f89adb-7a85-44c7-8be2-f963b5fe35e3"  # quote records from round three. Nothing searches it, so new ones join it.
DESK = "gaffer-desk"


def desk_act(a, b):
    """Round four: the quoting desk, on ten years of jobs."""
    jobs, notes = dataset.build_decade()
    tests = dataset.load("desk")[2]
    test = lambda: next(t for t in tests if t["id"] == b["id"])
    pack = lambda agent="estimator": Meko(datapack=b["desk"], agent=agent)
    record = lambda: Meko(datapack=RECORD, agent="estimator")
    if a == "check":
        return dict(anthropic=bool(os.environ.get("ANTHROPIC_API_KEY")), meko=bool(os.environ.get("MEKO_TOKEN")), model=estimator.MODEL,
                    jobs=len(jobs), notes=len(notes), quotes=[t["id"] for t in tests])
    if a == "pack":  # the free plan allows ten for life, so never make a second one by accident
        m = Meko()
        mine = m.call("datapack_list", conversation_id=m.conversation("Looking for the desk"), limit=100)
        mine = mine if isinstance(mine, list) else mine.get("datapacks") or mine.get("result") or []
        found = next((d.get("datapack_id") or d.get("id") for d in mine if d.get("datapack_name", d.get("name")) == DESK), None)
        return dict(desk=found or m.new_datapack(DESK), found=bool(found))
    if a == "rules": return dict(key=desk.upload_rules(pack()))
    if a == "rules_state": return desk.rules_state(pack(), b["key"])
    if a == "load":
        start = int(b["start"]); todo = notes[start:start + 40]
        def save(part):  # returns how many of its share were saved before anything went wrong
            m, convs = pack(), {}
            for i, n in enumerate(part):
                who = n["by"].replace(" ", "-")
                try:
                    if who not in convs:
                        convs[who] = m.call("conversation_create", title=f"Notes from the {n['by']}", agent_id=who, session_id=f"{b['desk'][:8]}-{who}")["id"]
                    m.remember(estimator.note_line(n), convs[who], dict(job_id=n["job_id"], date=n["date"], by=n["by"]), who)
                except Exception as e: return i, f"{type(e).__name__}: {str(e)[:300]}"
            return len(part), None
        parts = [todo[i:i + 10] for i in range(0, len(todo), 10)]
        with ThreadPoolExecutor(4) as pool: got = list(pool.map(save, parts))
        done = 0
        for (n, _), part in zip(got, parts):  # carry on from the first gap; a note saved twice does no harm
            done += n
            if n < len(part): break
        return dict(next=start + done, error=next((e for _, e in got if e), None))
    if a == "suggest":
        learned = json.loads((Path(__file__).resolve().parent.parent / "results" / "round-3.json").read_text())["debriefs"]
        lessons, usage = desk.suggest(learned, jobs)
        return dict(lessons=lessons, usage=usage, debriefs=len(learned))
    if a == "decide":  # a person has read every lesson and said which still hold
        by, m = b["by"].strip()[:40], pack("debrief")
        if not by: raise ValueError("Put your name in first.")
        conv = m.conversation(f"{by} went through the lessons")
        shared = m.call("memory_get_all", conversation_id=conv, agent_id=m.agent, promoted=True, page_size=100)
        if shared.get("promoted_memories"): return dict(shared=len(shared["promoted_memories"]), already=True)
        texts = [desk.decided_text(x, by, x["keep"]) for x in b["lessons"]]
        ids = {}
        for t in texts:
            r = (m.remember(t, conv, dict(kind="lesson", by=by)).get("results") or [{}])[0]
            if r.get("id"): ids[t] = r["id"]
        if len(ids) < len(texts):  # this server didn't hand the IDs back, so look them up
            time.sleep(3)
            for x in m.call("memory_get_all", conversation_id=conv, agent_id=m.agent, page_size=100).get("memories", []):
                if (x.get("data") or x.get("memory")) in texts: ids[x.get("data") or x.get("memory")] = x["id"]
        if len(ids) < len(texts): raise RuntimeError(f"Saved {len(texts)} lessons but could only find {len(ids)} of them.")
        out = m.call("memory_promote", memory_ids=list(ids.values()), conversation_id=conv, agent_id=m.agent)
        return dict(shared=len(ids), reply=out)
    if a == "step":
        r = desk.advance(test(), Jobs(jobs), pack(), record())
        if b.get("stop") and r.get("did") == "look up": raise RuntimeError("Stopped on purpose, straight after the lookup was saved.")
        return r
    if a == "audit":
        r = desk.audit(test(), record(), int(b.get("expect") or 0))
        m = record(); m.file(f"{r['id']}-audit.json", r, r["conversation"])
        return r
    if a == "table": return estimator.quote("table", test(), Jobs(jobs))
    if a == "paste": return desk.paste_all(test(), jobs, notes, estimator.ask)
    if a == "score":
        rows = [desk.as_quote(x, first=bool(b.get("first"))) for x in b["audits"]] if b.get("audits") else b["rows"]
        return score(rows, tests, notes)
    raise ValueError("unknown action")


class handler(BaseHTTPRequestHandler):
    def reply(self, code, data):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json"); self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

    def do_POST(self):
        want = os.environ.get("RUN_PASSWORD", "")
        if len(want) < 16:  # the site is public and every run costs money, so a short password switches the live runs off
            return self.reply(503, dict(error="Live runs are switched off. To turn them on, set RUN_PASSWORD in Vercel to at least 16 characters and redeploy."))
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
