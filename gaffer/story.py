"""Turns a results file from the test bench into the data the website shows. Nothing here is written by hand.

python -m gaffer.story results/round-1.json
"""
import json, re, sys
from pathlib import Path
from . import dataset
from .estimator import queries
from .score import score

OUT = Path(__file__).resolve().parent.parent / "public" / "data" / "story.json"


def tell(q, t, jobs, notes, others):
    past = {j["id"]: j for j in jobs}
    counted = {i for r in q["reasons"] if float(r["extra_hours"] or 0) > 0 for i in r["job_ids"]}
    found = []
    for h in q["evidence"]:
        for n in notes:
            if n["text"] in h["text"] and (n["job_id"] or "workshop") in h["text"]:
                key = (n["job_id"], n["text"])
                if key not in [f["key"] for f in found]:
                    j = past.get(n["job_id"], {})
                    found.append(dict(key=key, job=n["job_id"], by=n["by"], date=n["date"], text=n["text"], type=j.get("type"),
                                      quoted=j.get("quoted_hours"), took=j.get("actual_hours"), lesson=" lesson. " in h["text"],
                                      counted=n["job_id"] in counted and j.get("actual_hours", 0) > j.get("quoted_hours", 0)))
                break
    noted = {f["job"] for f in found if f["counted"] and f["text"] not in dataset.CHATTER}
    for f in found:
        f["counted"] = f["counted"] and f["text"] not in dataset.CHATTER; f.pop("key")
    ask = t["enquiry"].replace("for a gates", "for gates")
    return dict(id=t["id"], type=t["type"], ask=ask, standard=t["standard_hours"], hours=q["hours"], actual=t["answer"]["actual_hours"],
                group=t["answer"]["group"], asked=queries(dict(t, enquiry=ask)), returned=len(q["evidence"]), found=found,
                reasons=[dict(why=r["why"], extra=r["extra_hours"], jobs=[dict(id=i, type=past[i]["type"], quoted=past[i]["quoted_hours"],
                         took=past[i]["actual_hours"], noted=i in noted) for i in r["job_ids"] if i in past]) for r in q["reasons"]],
                others=others)


def build(path, demo=None):
    """demo: another results file to take the learning demo from, if this one doesn't hold it."""
    s = json.loads(Path(path).read_text())
    v = s.get("v", 1)
    rows, main, test = {1: (s["rows"], "meko", "heldout"), 2: (s["rows"].get("final"), "gaffer", "final"),
                        3: (s["rows"].get("hard"), "lean", "hard")}[v]
    jobs, notes, tests = dataset.load(test)
    lessons = [x for d in s.get("debriefs", {}).values() for x in d["lessons"]]
    scores = {a: score(list(r.values()), tests, notes) for a, r in rows.items()}
    scores["standard"] = score([dict(id=t["id"], hours=t["standard_hours"]) for t in tests], tests, notes)
    quotes = [tell(rows[main][t["id"]], t, jobs, notes, {a: r[t["id"]]["hours"] for a, r in rows.items() if a != main}) for t in tests]
    if main == "lean":  # it skips the general "what went wrong" question
        for q in quotes: q["asked"].pop(-2)
    return dict(round=v, main=main, model=s["model"], jobs=len(jobs), notes=len(notes), scores=scores, quotes=quotes,
        lessons=len(lessons), bad_luck=sum(len(d["bad_luck"]) for d in s.get("debriefs", {}).values()),
        loop=s.get("loop") or (json.loads(Path(demo).read_text())["loop"] if demo else None))


if __name__ == "__main__":
    OUT.write_text(json.dumps(build(*sys.argv[1:3]), ensure_ascii=False)); print(OUT, OUT.stat().st_size)
