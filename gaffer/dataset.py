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
    (DATA / "final.json").write_text(json.dumps(build_final(), indent=1))
    (DATA / "hard.json").write_text(json.dumps(build_hard(), indent=1))
    (DATA / "desk.json").write_text(json.dumps(build_desk(), indent=1))


# The final test. Same trouble, but worded in ways that appear nowhere in the history or the first 40 jobs.
FRESH = {
    "access": ["You will have to come up a spiral stair to reach the flat.", "It is a mid-terrace and everything goes through the hallway.",
               "Nearest you can park is about 200 metres off, then a footpath.", "The basement is reached by a narrow set of steps from the street.",
               "There is a canal between the road and the building, with a footbridge."],
    "occupied": ["We are a dental practice and cannot close.", "The hotel is fully booked while you would be here.",
                 "Our staff will be at their desks underneath.", "The library keeps its normal hours.", "The nursery has children in from 8 until 6."],
    "dims": ["I have measured up myself and put the figures below.", "Sketch enclosed from my joiner, make it to that.",
             "We can send you the CAD file, so just work to it.", "Please price and make from the 2019 survey."],
    "galv": ["It is by the sea so we want it zinc coated, with thin round spindles.", "Needs to go for dipping afterwards. The verticals are skinny.",
             "Zinc finish throughout, 10mm rods top to bottom."],
    "saw": ["The posts are 250mm square tube.", "Chunky SHS columns, the biggest you can get.", "Uprights in thick-walled square tube."],
}
ORDINARY = ["Black powder coat please.", "Hoping to have it in by Easter.", "Two other firms are quoting.",
            "Please include VAT separately.", "Happy to talk it through on the phone.", "A photo of the old one is attached."]


# The hard test. No word here (four letters or more, compared by its first four) appears in the shop notes or the
# old enquiries. tests/test_all.py checks that. An estimator has to understand it, not match it.
HARD = {
    "access": ["We are on an island and the ferry only takes folk on foot.", "Rooftop garden, and a ladder is how you get up there.",
               "The cottage is up a cliff path.", "Our courtyard is enclosed, so you come in via the kitchen.",
               "Bollards block the lane."],
    "occupied": ["The theatre has matinees and evening shows.", "Exams are on in the hall that fortnight.",
                 "We run a call centre and the phones are always live.", "It is a hospice, so calm matters to us.",
                 "Guests will be asleep upstairs."],
    "dims": ["My brother-in-law ran a tape over it and jotted some numbers.", "Go by what the previous contractor reckoned.",
             "The estate agent's plan has all the numbers on it.", "I paced it out, roughly nine strides."],
    "galv": ["Salt air here, so rust is our enemy, and I want dainty spindles.", "Same silvery look as motorway barriers, with pencil rods.",
             "It has to outlast the weather for decades. Delicate stems, please."],
    "saw": ["Columns in 300 SHS.", "Big chunky RHS beams.", "Legs from the largest tube going."],
}
PLAIN = ["We are in no rush.", "Paint should match the gutters.", "Invoice goes to our accountant.", "Ring me after five.",
         "My neighbour suggested you.", "Budget is flexible."]


# Round four. New wording again, under the same no-shared-words check, for the checker agent and the ten-year history.
DESK = {
    "access": ["It's a lighthouse, so expect a winding climb.", "Cars get as far as the farm, after that you're hiking.",
               "The house is past a stile and two fields.", "Our loft is reached by crawling under the eaves.",
               "You'd arrive by rope bridge."],
    "occupied": ["It's a doctor's surgery with poorly patients in.", "It's a sound studio, booked solid.",
                 "Couples get married here all year.", "Lorry drivers snooze in those rooms all afternoon.", "Our cattery is always busy."],
    "dims": ["I've guessed the widths from an old brochure.", "My son got the figures off his phone.",
             "The last owner scribbled some figures in a notebook.", "Figures are off an online advert."],
    "galv": ["It'll sit beside a swimming pool, and I adore skinny rails.", "I love the look of a cattle trough, with rods as slim as knitting pins.",
             "Rust is my big worry, and each spindle should be finger-width."],
    "saw": ["Posts in the chunkiest tube you can source.", "Legs in 350 SHS.", "The beams are huge rectangular tube."],
}
DESK_PLAIN = ["Email suits me better than phone.", "We've used your firm in the past.", "Cheque or transfer, whichever suits.",
              "The dog is friendly.", "Paint shade to be decided.", "No hurry at all."]


def build_desk():
    return build_final(5311, DESK, DESK_PLAIN, 4900)


def build_decade(seed=11, extra=740):
    """Ten years of history: 740 older jobs ahead of the usual 160, with the same mix of trouble."""
    rng, jobs, notes, start = random.Random(seed), [], [], date(2016, 11, 1)
    for i in range(extra):
        r = rng.random()
        c = ([rng.choice(["access", "occupied", "dims", "galv"])] if r < .38 else rng.sample(["access", "occupied", "dims", "galv"], 2) if r < .44
             else [rng.choice(["sick", "van"])] if r < .58 else ["saw"] if r < .70 else [])
        j, n = make_job(rng, 3001 + i, start + timedelta(days=int(i * 2980 / extra)), c)
        jobs.append(j); notes += n
    now = load()
    return jobs + now[0], sorted(notes + now[1], key=lambda n: n["date"])


def build_hard():
    return build_final(4099, HARD, PLAIN, 2900)


def build_final(seed=2027, wording=None, ordinary=None, first=1900):
    wording, ordinary = wording or FRESH, ordinary or ORDINARY
    rng = random.Random(seed)
    plan = ([[c] for c in ("access", "occupied", "dims", "galv") for _ in range(5)]
            + [["access", "occupied"], ["dims", "galv"]] * 2 + [["saw"]] * 6 + [[]] * 10)
    rng.shuffle(plan)
    used, out = {c: rng.sample(v, len(v)) for c, v in wording.items()}, []
    for i, causes in enumerate(plan):
        j, _ = make_job(rng, first + i, date(2026, 11, 2) + timedelta(days=i), causes)
        lines = []
        for c in causes:
            lines.append(used[c][0]); used[c] = used[c][1:] + used[c][:1]
        lines.append(rng.choice(ordinary)); rng.shuffle(lines)
        out.append(dict(id=j["id"], date=j["date"], type=j["type"], size=j["size"],
            enquiry=" ".join([j["enquiry"].split(". ")[0].rstrip(".").replace("for a gates", "for gates") + "."] + lines), standard_hours=j["quoted_hours"],
            answer=dict(actual_hours=j["actual_hours"], causes=causes,
                        group="trap" if causes == ["saw"] else "clean" if not causes else "repeat")))
    return out


def load(test="heldout"):
    return [json.loads((DATA / f"{n}.json").read_text()) for n in ("jobs", "notes", test)]


if __name__ == "__main__":
    write(int(sys.argv[1]) if len(sys.argv) > 1 else 7)
