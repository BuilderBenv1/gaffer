"""Turns a round four results file into the audit trail the website shows. Every step comes from what Meko gave back.

python -m gaffer.decisions results/round-4.json
"""
import json, sys
from pathlib import Path
from . import dataset

OUT = Path(__file__).resolve().parent.parent / "public" / "data" / "decisions.json"


def build(path):
    s, truth = json.loads(Path(path).read_text()), {t["id"]: t for t in dataset.load("desk")[2]}
    past = {j["id"]: j for j in dataset.build_decade()[0]}
    lessons = [dict(name=x["name"], keep=k, jobs=len(x["jobs"]), last=x["last"], over=x["over_pct"], what=x["what_happens"], notes=[n["quote"] for n in x["notes"]])
               for x, k in zip(s["lessons"], s["decided"]["keep"])]
    out = []
    for i, a in sorted(s["audits"].items()):
        steps, cited = [], set()
        for x in a["steps"]:
            y = {k: x[k] for k in ("step", "agent", "said", "why", "at", "hours", "send_back", "points", "verdict", "details", "message_id") if k in x}
            y["at"] = (x["at"] or "").replace(" ", "T")[:23] + "Z"  # Meko gives UTC with a space, which some phones can't read
            if "reasons" in x: y["reasons"] = x["reasons"]; cited |= {j for r in x["reasons"] for j in r["job_ids"]}
            if x["step"] == "look up": y["changes"] = x["changes"][:6]
            if x.get("usage"): y["tokens"] = x["usage"]["input"] + x["usage"]["output"]
            steps.append(y)
        final = [x for x in a["steps"] if "hours" in x][-1]["hours"]
        out.append(dict(id=i, conversation=a["conversation"], enquiry=a["enquiry"], standard=a["standard"], hours=final, actual=truth[i]["answer"]["actual_hours"],
                        steps=steps, jobs={j: [past[j]["type"], past[j]["quoted_hours"], past[j]["actual_hours"]] for j in cited if j in past}))
    return dict(model=s["model"], by=s["decided"]["by"], decided=s["decided"]["at"], lessons=lessons, stopped=s["stopped"], scores=s["scores"], decisions=out,
                history=dict(jobs=len(past), notes=len(dataset.build_decade()[1])))


if __name__ == "__main__":
    OUT.write_text(json.dumps(build(sys.argv[1]), ensure_ascii=False)); print(OUT, OUT.stat().st_size)
    story = OUT.with_name("story.json"); d = json.loads(story.read_text()); d["decisions"] = True  # tells the site to show them
    story.write_text(json.dumps(d, ensure_ascii=False))
