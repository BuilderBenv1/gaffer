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


def build(path):
    s = json.loads(Path(path).read_text())
    second = s.get("v") == 2
    rows, main = (s["rows"]["final"], "gaffer") if second else (s["rows"], "meko")
    jobs, notes, tests = dataset.load("final" if second else "heldout")
    lessons = [x for d in s.get("debriefs", {}).values() for x in d["lessons"]]
    return dict(round=2 if second else 1, main=main, model=s["model"], jobs=len(jobs), notes=len(notes),
        scores={a: score(list(r.values()), tests, notes) for a, r in rows.items()},
        quotes=[tell(rows[main][t["id"]], t, jobs, notes, {a: r[t["id"]]["hours"] for a, r in rows.items() if a != main}) for t in tests],
        lessons=len(lessons), bad_luck=sum(len(d["bad_luck"]) for d in s.get("debriefs", {}).values()),
        lesson=next((x for x in lessons if re.search("dippers|zinc", x["quote"])), None), loop=s.get("loop"))


if __name__ == "__main__":
    OUT.write_text(json.dumps(build(sys.argv[1]), ensure_ascii=False)); print(OUT, OUT.stat().st_size)
