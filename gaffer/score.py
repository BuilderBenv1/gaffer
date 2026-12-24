from statistics import mean
from .dataset import CAUSES


def explained(rows, tests, notes):
    """Of the known problems in the test, how many did the quote add hours for AND back with a shop note it had read?"""
    cause_of = {text: c for c, v in CAUSES.items() for text in v[3]}
    truth, hit, total = {t["id"]: t["answer"] for t in tests}, 0, 0
    for r in rows:
        if truth[r["id"]]["group"] != "repeat": continue
        seen = ([(n["job_id"], n["text"]) for n in notes] if r.get("arm") == "all_notes" else
                [(n["job_id"], n["text"]) for n in notes
                 if any(n["text"] in h["text"] and str(n["job_id"]) in h["text"] for h in r.get("evidence", []))])
        cited = {j for x in r.get("reasons", []) if float(x.get("extra_hours") or 0) > 0 for j in x.get("job_ids", [])}
        backed = {cause_of[text] for j, text in seen if j in cited and text in cause_of}
        total += len(truth[r["id"]]["causes"]); hit += len(backed & set(truth[r["id"]]["causes"]))
    return f"{hit}/{total}"


def score(rows, tests, notes=None):
    """rows: [{id, hours}]. Error is a share of the hours the job really took."""
    truth = {t["id"]: t for t in tests}
    assert sorted(r["id"] for r in rows) == sorted(truth), "every test job needs exactly one quote"
    err = {r["id"]: (r["hours"] - truth[r["id"]]["answer"]["actual_hours"]) / truth[r["id"]]["answer"]["actual_hours"] for r in rows}
    g = lambda name: [e for i, e in err.items() if truth[i]["answer"]["group"] == name]
    out = dict(avg_error_pct=round(100 * mean(map(abs, err.values())), 1),
        loss_makers=f"{sum(e < -.1 for e in err.values())}/{len(err)}",
        repeat_problem_error_pct=round(100 * mean(map(abs, g("repeat"))), 1),
        overpriced_clean=f"{sum(e > .1 for e in g('clean'))}/{len(g('clean'))}",
        fell_for_fixed_problem=f"{sum(e > .1 for e in g('trap'))}/{len(g('trap'))}",
        tokens_in=round(mean(r["usage"]["input"] for r in rows)) if rows[0].get("usage") else None)
    if notes is not None: out["explained"] = explained(rows, tests, notes)
    return out
