"""The live test, run from Vercel. The browser asks for small steps, so nothing hits the time limit.

Keys stay on the server. Every action needs RUN_PASSWORD, because each one spends API credit.
"""
import hmac, json, os, sys, time, traceback
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gaffer import dataset, estimator
from gaffer.db import Jobs
from gaffer.meko import Meko
from gaffer.score import score

ARMS = ("none", "table", "all_notes", "meko")
BATCH = 15


def act(b):
    jobs, notes, tests = dataset.load()
    a = b.get("action")
    if a == "check":
        return dict(anthropic=bool(os.environ.get("ANTHROPIC_API_KEY")), meko=bool(os.environ.get("MEKO_TOKEN")),
                    model=estimator.MODEL, notes=len(notes), tests=[t["id"] for t in tests])
    if a == "new_datapack":
        return dict(datapack=Meko(agent="shop-floor").new_datapack(f"gaffer-{int(time.time())}"))
    if a == "load":
        start, done, m, convs = int(b["start"]), 0, Meko(datapack=b["datapack"], agent="shop-floor"), {}
        try:
            for n in notes[start:start + BATCH]:
                who = n["by"].replace(" ", "-")
                if who not in convs: convs[who] = m.conversation(f"Notes from the {n['by']}", who)
                m.remember(estimator.note_line(n), convs[who], dict(job_id=n["job_id"], date=n["date"], by=n["by"]), who)
                done += 1
        except Exception as e:  # say how far we got, so a retry doesn't save the same notes twice
            return dict(next=start + done, error=str(e)[:400])
        return dict(next=start + done)
    if a == "quote":
        arm, t = b["arm"], next(t for t in tests if t["id"] == b["id"])
        if arm not in ARMS: raise ValueError("unknown version")
        return estimator.quote(arm, t, Jobs(jobs), notes, Meko(datapack=b["datapack"]) if arm == "meko" else None)
    if a == "score":
        return score(b["rows"], tests)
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
