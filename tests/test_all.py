import json, threading, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from gaffer import dataset
from gaffer.cli import refs
from gaffer.db import Jobs
from gaffer.estimator import base_prompt, quote
from gaffer.meko import Meko, MekoError
from gaffer.score import score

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
                "context_search": {"results": {"memory": [{"id": "m1", "memory": "J0001 carried by hand", "score": .9}],
                                   "knowledge_base": None, "conversation": None}},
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
        r = quote("meko", self.tests[0], Jobs(self.jobs), meko=m, llm=lambda p: ({"hours": 50, "reasons": [{"why": "access", "extra_hours": 9, "job_ids": ["J0001"]}]}, {"input": 1, "output": 1}))
        names = [c["name"] for c in CALLS]
        for n in ("conversation_create", "context_search", "conversation_add_message", "artifact_put"): self.assertIn(n, names)
        self.assertTrue(all(c["arguments"]["datapack_id"] == "dp1" for c in CALLS)); self.assertEqual(r["evidence"][0]["id"], "m1")
    def test_new_datapack(self): self.assertEqual(Meko(self.url, "good").new_datapack("gaffer-1"), "dp1")
    def test_errors_are_raised(self):
        with self.assertRaises(MekoError): Meko(self.url, "wrong")
        with self.assertRaises(MekoError): Meko(self.url, "good", "dp1").remember("bad", "c1", {})
    def test_score_needs_every_job(self):
        with self.assertRaises(AssertionError): score([], self.tests)

if __name__ == "__main__": unittest.main()
