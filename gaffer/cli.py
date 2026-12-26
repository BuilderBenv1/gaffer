"""python -m gaffer.cli refs | postgres | load | run <none|table|all_notes|meko> [--limit N] | report"""
import json, os, sys, time
from pathlib import Path

_env = Path(__file__).resolve().parent.parent / ".env"
if _env.exists():  # must happen before the imports below read their settings
    for _l in _env.read_text(encoding="utf-8-sig").splitlines():
        if "=" in _l and not _l.lstrip().startswith("#"):
            _k, _v = _l.split("=", 1)
            if _v.strip(): os.environ.setdefault(_k.strip(), _v.strip().strip('"'))

from . import dataset
from .db import Jobs, same_answers, tidy
from .estimator import MODEL, note_line, quote
from .meko import Meko
from .score import score

OUT = Path(__file__).resolve().parent.parent / "results"
ARMS = ("none", "table", "all_notes", "meko")


def refs(jobs, tests):
    """Reference lines that need no AI, so we know how much there is to win."""
    ratio = {k: (lambda r: sum(x["actual_hours"] for x in r) / sum(x["quoted_hours"] for x in r))(
        [j for j in jobs if j["type"] == k]) for k in dataset.TYPES}
    true = lambda t: 1 + sum(dataset.CAUSES[c][1] for c in t["answer"]["causes"] if c != "saw")
    return {"standard hours (what the firm does now)": [dict(id=t["id"], hours=t["standard_hours"]) for t in tests],
            "standard x average overrun for that job type": [dict(id=t["id"], hours=t["standard_hours"] * ratio[t["type"]]) for t in tests],
            "perfect knowledge of causes (best possible)": [dict(id=t["id"], hours=t["standard_hours"] * true(t)) for t in tests]}


def main(a):
    jobs, notes, tests = dataset.load()
    if a[:1] == ["refs"]:
        for k, r in refs(jobs, tests).items(): print(k, json.dumps(score(r, tests)), sep="\n  ")
    elif a[:1] == ["postgres"]:
        url = os.environ.get("DATABASE_URL")
        if not url:  # asked for here, used once and never saved
            from getpass import getpass
            address = input("Paste the connection address, then press Enter: ")
            user = input("Database username: ").strip()
            url = tidy(address, getpass("Database password (nothing shows as you type or paste): ").strip(), user)
        print("Loading 900 jobs and checking them. This can take a few minutes.")
        r = same_answers(url)
        OUT.mkdir(exist_ok=True); (OUT / "postgres.json").write_text(json.dumps(dict(r, date=time.strftime("%Y-%m-%d")), indent=1))
        print(f"\nPASSED. {r['jobs']} jobs loaded, {r['lookups']} lookups checked, all the same as SQLite.\n{r['server']}")
    elif a[:1] == ["load"]:
        m = Meko(agent="shop-floor")
        print("datapack", m.new_datapack(f"gaffer-{int(time.time())}"))
        convs = {}
        for i, n in enumerate(notes, 1):  # each role writes as its own agent
            who = n["by"].replace(" ", "-")
            if who not in convs: convs[who] = m.conversation(f"Notes from the {n['by']}", who)
            m.remember(note_line(n), convs[who], dict(job_id=n["job_id"], date=n["date"], by=n["by"]), who)
            if i % 50 == 0: print(i, "/", len(notes))
        print(f"Now put this in .env: MEKO_DATAPACK_ID={m.datapack}")
    elif a[:1] == ["run"] and len(a) > 1 and a[1] in ARMS:
        arm, todo = a[1], tests[:int(a[a.index("--limit") + 1])] if "--limit" in a else tests
        db, m = Jobs(jobs), Meko() if arm == "meko" else None  # needs the notes loaded; the full test runs from /lab.html
        OUT.mkdir(exist_ok=True); f = OUT / f"{arm}.json"
        rows = []
        for t in todo:
            rows.append(quote(arm, t, db, notes, shop=m)); print(t["id"], rows[-1]["hours"])
            f.write_text(json.dumps(dict(model=MODEL, rows=rows), indent=1))
        if len(rows) == len(tests): print(json.dumps(score(rows, tests), indent=1))
    elif a[:1] == ["report"]:
        for arm in ARMS:
            f = OUT / f"{arm}.json"
            d = json.loads(f.read_text()) if f.exists() else None
            done = d and len(d["rows"]) == len(tests)
            print(arm, json.dumps(score(d["rows"], tests)) if done else "not run in full")
    else: print(__doc__)


if __name__ == "__main__": main(sys.argv[1:])
