import json, threading, unittest
from unittest import mock
from http.server import BaseHTTPRequestHandler, HTTPServer
from gaffer import dataset
from gaffer.cli import refs
from gaffer.db import Jobs
from gaffer.debrief import debrief
from gaffer.estimator import base_prompt, note_line, quote
from gaffer.meko import Meko, MekoError
from gaffer.score import explained, score

CALLS = []

class FakeMeko(BaseHTTPRequestHandler):
    """Speaks the reply shapes in Meko's published docs. Checks our plumbing, says nothing about Meko's search."""
    def log_message(self, *a): pass
    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.headers.get("Authorization") != "Bearer good": self.send_response(401); self.end_headers(); return
        if "id" not in b: self.send_response(202); self.end_headers(); return
        res = {}
        if b["method"] == "tools/call":
            p = b["params"]; CALLS.append(p); n = p["name"]
            out = {"datapack_create": {"datapack_id": "dp1"}, "conversation_create": {"id": "c1"},
                "memory_search": {"results": [{"id": "m1", "memory": "J0001 carried by hand", "score": .9}]},
                "memory_add": {"error": "not_found", "detail": "x"} if p["arguments"].get("text") == "bad" else {"results": []}}.get(n, {"ok": 1})
            if n != "conversation_create" and not p["arguments"].get("conversation_id"):
                out = {"error": "conversation_id_required"}  # as Meko Cloud does
            res = {"content": [{"type": "text", "text": json.dumps(out)}]}
        body = json.dumps({"jsonrpc": "2.0", "id": b["id"], "result": res}).encode()
        sse = b["method"] == "tools/call"
        if sse: body = b"event: message\ndata: " + body + b"\n\n"
        self.send_response(200); self.send_header("Content-Type", "text/event-stream" if sse else "application/json"); self.end_headers(); self.wfile.write(body)

class T(unittest.TestCase):
    @classmethod
    def setUpClass(c):
        c.jobs, c.notes, c.tests = dataset.build()
        c.srv = HTTPServer(("127.0.0.1", 0), FakeMeko); threading.Thread(target=c.srv.serve_forever, daemon=True).start()
        c.url = f"http://127.0.0.1:{c.srv.server_port}/mcp"
    @classmethod
    def tearDownClass(c): c.srv.shutdown(); c.srv.server_close()

    def test_same_seed_same_data(self): self.assertEqual(dataset.build(3), dataset.build(3))
    def test_no_answer_in_prompts(self):
        for arm in ("none", "table", "all_notes"):
            for t in self.tests:
                seen = []
                quote(arm, t, Jobs(self.jobs), self.notes, llm=lambda p: (seen.append(p), ({"hours": 1, "reasons": []}, {}))[1])
                self.assertNotIn("answer", seen[0]); self.assertEqual(seen[0].count(t["id"]), 1)
                self.assertTrue(seen[0].startswith(base_prompt(t)))
    def test_heldout_after_history(self): self.assertLess(max(j["date"] for j in self.jobs), min(t["date"] for t in self.tests))
    def test_there_is_something_to_win(self):
        e = [score(r, self.tests)["avg_error_pct"] for r in refs(self.jobs, self.tests).values()]
        self.assertLess(e[2], min(e[:2]) / 2)
    def test_meko_quote_is_traced(self):
        CALLS.clear(); m = Meko(self.url, "good", "dp1")
        r = quote("meko", self.tests[0], Jobs(self.jobs), shop=m, record=m, llm=lambda p: ({"hours": 50, "reasons": [{"why": "access", "extra_hours": 9, "job_ids": ["J0001"]}]}, {"input": 1, "output": 1}))
        names = [c["name"] for c in CALLS]
        for n in ("conversation_create", "memory_search", "conversation_add_message", "artifact_put"): self.assertIn(n, names)
        self.assertTrue(all(c["arguments"]["datapack_id"] == "dp1" for c in CALLS)); self.assertEqual(r["evidence"][0]["id"], "m1")
    def test_new_datapack(self): self.assertEqual(Meko(self.url, "good").new_datapack("gaffer-1"), "dp1")
    def test_waits_for_a_new_conversation_but_not_forever(self):
        m, tries = Meko(self.url, "good", "dp1"), []
        def once(tool, **k):
            tries.append(tool)
            if len(tries) < 3: raise MekoError('x: {"error": "not_found"}')
            return {"ok": 1}
        m.call_once = once
        with mock.patch("gaffer.meko.time.sleep"):
            self.assertEqual(m.call("conversation_add_message", conversation_id="c"), {"ok": 1}); self.assertEqual(len(tries), 3)
            m.call_once = lambda *a, **k: (_ for _ in ()).throw(MekoError("x: not_found"))
            with self.assertRaises(MekoError): m.call("conversation_add_message", conversation_id="c")
    def test_errors_are_raised(self):
        with self.assertRaises(MekoError): Meko(self.url, "wrong")
        with mock.patch("gaffer.meko.time.sleep"), self.assertRaises(MekoError): Meko(self.url, "good", "dp1").remember("bad", "c1", {})

    def test_debrief_keeps_the_exact_note_and_drops_guesses(self):
        job = next(j for j in self.jobs if j["id"] == "J0021")
        fake = lambda p, s: ({"lessons": [dict(note=i, kind="will happen again", warning_sign="w", other_wording="o", what_happens="h") for i in (1, 99)]}, {})
        keep, luck, _ = debrief(job, self.notes, fake)
        self.assertEqual((len(keep), luck), (1, []))
        self.assertIn(next(n["text"] for n in self.notes if n["job_id"] == "J0021"), keep[0]["text"])
    def test_final_wording_is_new(self):
        old = " ".join(j["enquiry"] for j in self.jobs + self.tests)
        for v in dataset.FRESH.values():
            for line in v: self.assertNotIn(line, old)
        self.assertEqual(len(dataset.build_final()), 40)
    def test_hard_wording_shares_no_words(self):
        import re
        small = set("that this with from have will your what when they them then than only over some very must please quote site".split())
        stems = lambda s: {w[:4] for w in re.findall(r"[a-z]{4,}", s.lower()) if w not in small}
        old = stems(" ".join([n["text"] for n in self.notes] + [j["enquiry"] for j in self.jobs + self.tests]))
        shared = {line: stems(line) & old for v in [*dataset.HARD.values(), dataset.PLAIN, *dataset.DESK.values(), dataset.DESK_PLAIN] for line in v if stems(line) & old}
        self.assertEqual(shared, {})
    def test_reason_without_the_note_does_not_count_as_explained(self):
        t = next(t for t in self.tests if t["answer"]["causes"] == ["galv"]); n = next(n for n in self.notes if n["job_id"] == "J0021" and "zinc" in n["text"])
        r = dict(id=t["id"], reasons=[dict(extra_hours=5, job_ids=["J0021"])], evidence=[])
        self.assertEqual(explained([r], [t], self.notes), "0/1")
        r["evidence"] = [dict(text=note_line(n))]; self.assertEqual(explained([r], [t], self.notes), "1/1")
    def test_tidies_a_pasted_address(self):
        from gaffer.db import tidy
        self.assertEqual(tidy("postgresql://<user>:<password>@h.x.com:5433/yugabyte?ssl=true&sslmode=verify-full&sslrootcert=<path>", "p@ss/1", "admin"),
                         "postgresql://admin:p%40ss%2F1@h.x.com:5433/yugabyte?sslmode=require&connect_timeout=20")
    def test_score_needs_every_job(self):
        with self.assertRaises(AssertionError): score([], self.tests)

if __name__ == "__main__": unittest.main()
