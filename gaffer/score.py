from statistics import mean

def score(rows, tests):
    """rows: [{id, hours}]. Error is a share of the hours the job really took."""
    truth = {t["id"]: t for t in tests}
    assert {r["id"] for r in rows} == set(truth), "every held-out job needs exactly one quote"
    err = {r["id"]: (r["hours"] - truth[r["id"]]["answer"]["actual_hours"]) / truth[r["id"]]["answer"]["actual_hours"] for r in rows}
    g = lambda name: [e for i, e in err.items() if truth[i]["answer"]["group"] == name]
    return dict(avg_error_pct=round(100 * mean(map(abs, err.values())), 1),
        loss_makers=f"{sum(e < -.1 for e in err.values())}/{len(err)}",
        repeat_problem_error_pct=round(100 * mean(map(abs, g("repeat"))), 1),
        overpriced_clean=f"{sum(e > .1 for e in g('clean'))}/{len(g('clean'))}",
        fell_for_fixed_problem=f"{sum(e > .1 for e in g('trap'))}/{len(g('trap'))}",
        tokens_in=round(mean(r["usage"]["input"] for r in rows)) if rows[0].get("usage") else None)
