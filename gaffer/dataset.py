"""Synthetic fabrication jobs. Everything here is made up: no real firm, customer or job.

How a job's actual hours come about (the hidden truth the estimator never sees):
  actual = standard hours x (1 + sum of the effects that apply) x small random noise
Three kinds of cause sit behind overruns, and only the first should change a new quote:
  recurring  the same conditions will cost hours again (tight access, occupied building...)
  one_off    bad luck that says nothing about the next job (illness, a broken van)
  fixed      used to cost hours until the shop fixed it on FIXED_ON (an old saw)
The hours table shows THAT a job overran. Only the shop-floor notes say WHY.
"""
import json, random, sys
from datetime import date, timedelta
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
FIXED_ON = date(2026, 6, 1)
TYPES = {  # hours = fixed + per_unit x size
    "staircase": (14, 2.1, "treads", (8, 22)),
    "balustrade": (6, 1.6, "metres", (6, 40)),
    "mezzanine": (30, 0.9, "square metres", (25, 110)),
    "gates": (10, 3.5, "metres", (3, 9)),
    "canopy": (16, 1.4, "square metres", (8, 45)),
}
# kind, effect, how an ENQUIRY describes the condition, how the shop NOTES describe the cause.
# The two sides deliberately share few words, because real ones don't match either.
CAUSES = {
    "access": ("recurring", .32,
        ["Entry to the rear is down a ginnel about 900mm wide.", "The only way in is through the shop next door.",
         "Third floor, the lift is passenger size only.", "Terraced property, no vehicle access to the back."],
        ["Couldn't get the hiab anywhere near, carried every section round by hand.",
         "Had to cut it into short lengths to get it through and splice it on site.",
         "Four of us manhandling steel up the stairwell all day. Never again at that price."]),
    "occupied": ("recurring", .26,
        ["The school will be open throughout.", "Restaurant trades seven days, 11 till late.",
         "Residents will remain in the building.", "Ward next door stays in use during the works."],
        ["Only let us drill between 6 and 8 in the morning, so half days all week.",
         "Kept getting stopped for noise, then sheeting down and clearing up every night.",
         "Fitters stood about waiting for people to clear out before they could start."]),
    "dims": ("recurring", .22,
        ["Please work from the attached architect's drawing.", "Builder has sent sizes over so no visit needed.",
         "Dimensions are as per the tender pack."],
        ["Nothing fitted. Openings were 40mm out from what we were given, remade two panels.",
         "We never went and measured it ourselves and paid for it. Rework on every bracket."]),
    "galv": ("recurring", .18,
        ["Hot dip finish, long slender infill bars.", "To be galvanised, 12mm uprights at full height."],
        ["Came back from the dippers like a banana, two days straightening.",
         "Thin stuff moved in the zinc bath, had to press it all flat again."]),
    "sick": ("one_off", .28, [],
        ["Dave was off with his back so the lad did the welding, took far longer.",
         "Two off with flu that week, everything dragged."]),
    "van": ("one_off", .20, [],
        ["Van died on the M1, lost a day and a half waiting on recovery.",
         "Wrong steel turned up from the stockholder, stood idle until Thursday."]),
    "saw": ("fixed", .24,
        ["Main members in heavy box section.", "Frame in 200 x 200 hollow section."],
        ["Old saw wandering on the big box, every cut needed dressing by hand.",
         "Saw won't hold square on heavy section, grinding ends all day."]),
}
SAW_FIX = "New bandsaw commissioned today. Cuts the heavy box dead square, no more dressing ends."
CHATTER = ["Primer running low, ordered more.", "Customer happy, signed off.", "Drawings approved.",
    "Load strapped and ready for the morning.", "Galv collected by the usual lot.", "Photos sent to the office.",
    "Went together nicely.", "Powder coat colour confirmed as RAL 7016.", "RAMS sent over.", "Snag list clear."]
PLACES = ["Dronfield", "Bolsover", "Matlock", "Worksop", "Clay Cross", "Hathersage", "Alfreton", "Bakewell"]


def standard_hours(kind, size):
    fixed, per, _, _ = TYPES[kind]
    return round(fixed + per * size, 1)


def make_job(rng, n, day, causes):
    kind = rng.choice(list(TYPES))
    size = rng.randint(*TYPES[kind][3])
    std = standard_hours(kind, size)
    effect = sum(CAUSES[c][1] for c in causes if not (c == "saw" and day >= FIXED_ON))
    actual = round(std * (1 + effect) * rng.gauss(1, .04), 1)
    cues = [rng.choice(CAUSES[c][2]) for c in causes if CAUSES[c][2]]
    lead = f"Quote please for a {kind}, {size} {TYPES[kind][2]}, site in {rng.choice(PLACES)}."
    job = dict(id=f"J{n:04d}", date=day.isoformat(), type=kind, size=size,
               enquiry=" ".join([lead] + cues), quoted_hours=std, actual_hours=actual)
    notes = [rng.choice(CHATTER) for _ in range(rng.randint(1, 3))]
    notes += [rng.choice(CAUSES[c][3]) for c in causes if not (c == "saw" and day >= FIXED_ON)]
    rng.shuffle(notes)
    who = ["fitter", "welder", "workshop lead", "site lead"]
    return job, [dict(job_id=job["id"], date=job["date"], by=rng.choice(who), text=t) for t in notes]


def build(seed=7, history=160, heldout=40):
    rng = random.Random(seed)
    jobs, notes, tests = [], [], []
    start = date(2025, 1, 6)
    recurring = ["access", "occupied", "dims", "galv"]
    for i in range(history):
        day = start + timedelta(days=int(i * 660 / history))  # to late Oct 2026
        r = rng.random()
        if r < .38: c = [rng.choice(recurring)]
        elif r < .44: c = rng.sample(recurring, 2)
        elif r < .58: c = [rng.choice(["sick", "van"])]
        elif r < .70: c = ["saw"]
        else: c = []
        j, n = make_job(rng, i + 1, day, c)
        jobs.append(j); notes += n
    notes.append(dict(job_id=None, date=FIXED_ON.isoformat(), by="workshop lead", text=SAW_FIX))
    notes.sort(key=lambda x: x["date"])
    plan = ([[c] for c in recurring for _ in range(5)] + [["access", "occupied"], ["dims", "galv"]] * 2
            + [["saw"]] * 6 + [[]] * 10)
    assert len(plan) == heldout
    rng.shuffle(plan)
    for i, c in enumerate(plan):
        j, _ = make_job(rng, 900 + i, date(2026, 11, 2) + timedelta(days=i), c)
        group = "trap" if c == ["saw"] else "clean" if not c else "repeat"
        tests.append(dict(id=j["id"], date=j["date"], type=j["type"], size=j["size"], enquiry=j["enquiry"],
                          standard_hours=j["quoted_hours"],
                          answer=dict(actual_hours=j["actual_hours"], group=group, causes=c)))
    return jobs, notes, tests


def write(seed=7):
    DATA.mkdir(exist_ok=True)
    for name, rows in zip(("jobs", "notes", "heldout"), build(seed)):
        (DATA / f"{name}.json").write_text(json.dumps(rows, indent=1))
        print(f"{name}: {len(rows)}")


def load():
    return [json.loads((DATA / f"{n}.json").read_text()) for n in ("jobs", "notes", "heldout")]


if __name__ == "__main__":
    write(int(sys.argv[1]) if len(sys.argv) > 1 else 7)
