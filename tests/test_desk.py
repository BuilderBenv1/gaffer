import json, threading, unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from gaffer import dataset, desk
from gaffer.db import Jobs
from gaffer.meko import Meko
from gaffer.score import score
from tests import fake_meko

LEARNED = json.loads((Path(__file__).resolve().parent.parent / "results" / "round-3.json").read_text())["debriefs"]


def group(prompt, system):  # one group per shop note
    n = len(prompt.splitlines())
    return dict(groups=[dict(name=f"trouble {i}", notes=[i], warning_sign="w.", other_wording="o.", what_happens="h.") for i in range(1, n + 1)]), {}


class Model:
    """Stands in for Claude. send_back decides whether the checker is happy."""
    def __init__(self, send_back): self.send_back, self.prompts = send_back, []
    def __call__(self, prompt, system=None):
        self.prompts.append(prompt); u = dict(input=100, output=10)
        if system == desk.CHECK: return dict(details=[], send_back=self.send_back, points=["look at the stile"] if self.send_back else [], verdict="v"), u
        return dict(hours=60.0 if "CHECKER'S POINTS" in prompt else 50.0, reasons=[]), u


class DeskTest(unittest.TestCase):
    @classmethod
    def setUpClass(c):
        fake_meko.S = fake_meko.State()
        c.srv = ThreadingHTTPServer(("127.0.0.1", 0), fake_meko.FakeMeko); threading.Thread(target=c.srv.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{c.srv.server_port}/mcp"
        c.jobs, c.notes = dataset.build_decade(); c.tests = dataset.load("desk")[2]
        pack = Meko(url, "good", agent="debrief"); pack.new_datapack("gaffer-desk")
        c.desk, c.record = Meko(url, "good", pack.datapack), Meko(url, "good", "record")
        c.lessons, _ = desk.suggest(LEARNED, c.jobs, group)
        ids = [pack.remember(desk.decided_text(x, "Ben", i > 0), "c", {})["results"][0]["id"] for i, x in enumerate(c.lessons)]
        pack.call("memory_promote", memory_ids=ids, conversation_id="c", agent_id="debrief")
        assert desk.rules_state(c.desk, desk.upload_rules(c.desk))["state"] == "completed"
    @classmethod
    def tearDownClass(c): c.srv.shutdown(); c.srv.server_close()
    def go(self, t, model): return desk.advance(t, Jobs(self.jobs), self.desk, self.record, model)

    def test_a_stopped_quote_carries_on_from_meko_alone(self):
        t, m = self.tests[0], Model(True)
        self.assertEqual(self.go(t, m)["did"], "look up"); self.assertEqual(m.prompts, [])
        m = Model(True)  # a fresh process: nothing carried over but the quote itself
        did = []
        while not did or not r["done"]: r = self.go(t, m); did.append(r["did"])
        self.assertEqual(did, ["price", "check", "second look"]); self.assertEqual(len(m.prompts), 3)
        self.assertTrue(self.go(t, m)["done"]); self.assertEqual(len(m.prompts), 3)  # finished, so nothing is done twice
        a = desk.audit(t, self.record)
        self.assertEqual([s["step"] for s in a["steps"]], ["look up", "price", "check", "second look"])
        self.assertEqual((desk.as_quote(a, first=True)["hours"], desk.as_quote(a)["hours"]), (50.0, 60.0))
        self.assertEqual(desk.as_quote(a)["usage"]["input"], 300)
    def test_a_happy_checker_ends_it(self):
        t, m = self.tests[1], Model(False)
        for _ in range(3): r = self.go(t, m)
        self.assertTrue(r["done"]); self.assertEqual(r["steps"], 3)
    def test_the_same_step_is_only_stored_once(self):
        for _ in range(2): desk.write(self.record, "cx", "J1", dict(n=1, step="price", agent="estimator"), "a", "b", "c")
        self.assertEqual(len(fake_meko.S.turns["cx"]), 1)
    def test_prompts_hold_lessons_and_rules_but_never_the_answer(self):
        t, m = self.tests[2], Model(False); self.go(t, m); self.go(t, m)
        self.assertIn("House rules", m.prompts[0]); self.assertIn("NO LONGER TRUE: trouble 1.", m.prompts[0]); self.assertIn("LESSON: trouble 2.", m.prompts[0])
        self.assertNotIn("answer", m.prompts[0]); self.assertEqual(m.prompts[0].count(t["id"]), 1)
    def test_every_shop_note_must_land_in_one_group(self):
        with self.assertRaises(ValueError): desk.suggest(LEARNED, self.jobs, lambda p, s: ({"groups": []}, {}))
    def test_lessons_can_be_scored(self):
        t = next(t for t in self.tests if t["answer"]["causes"] == ["access"])
        x = next(x for x in self.lessons if "hiab" in x["text"]); job = x["notes"][0]["jobs"][0]
        rows = [dict(id=u["id"], hours=u["standard_hours"], arm="desk", reasons=[dict(extra_hours=1, job_ids=[job])] if u is t else [],
                     evidence=[dict(text=x["text"])], usage=dict(input=1)) for u in self.tests]
        self.assertEqual(score(rows, self.tests, self.notes)["explained"], "1/28")
    def test_history_is_ten_years_and_repeatable(self):
        self.assertEqual((len(self.jobs), len({j["id"] for j in self.jobs})), (900, 900)); self.assertEqual(dataset.build_decade()[1], self.notes)
        self.assertLess(max(j["date"] for j in self.jobs), min(t["date"] for t in self.tests))


if __name__ == "__main__": unittest.main()
