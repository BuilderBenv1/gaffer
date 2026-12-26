"""The quoting desk. Several agents work one quote, and Meko holds the only copy of where they have got to.

  look up  ->  price  ->  check  ->  second look (only if the checker sends it back)

Every step starts by reading the quote's conversation back from Meko and does the next thing missing from it. So a quote
that stops halfway carries on from its own trace, on any machine, knowing nothing but the quote's ID. The audit report
is built from the same trace.
"""
import datetime, json, re, time
from collections import defaultdict
from pathlib import Path
from . import dataset, estimator

RULES = Path(__file__).resolve().parent.parent / "data" / "house-rules.md"
MARK, RETIRED = "\n\nDATA ", "NO LONGER TRUE"
CHANGES = ("workshop equipment changes", "a problem the workshop has fixed for good")

GROUP = """You look after the lessons at a small steel fabrication firm. After each late job, a debrief wrote down what went wrong.
Different people describe the same trouble in different words. Put the numbered shop notes into groups, one for each kind of trouble.
Every note goes in exactly one group. For each group, describe the trouble so an estimator would recognise it in a customer's
own words, however they put it. Use only what the notes and warning signs say.
Reply with JSON only: {"groups": [{"name": "a few words", "notes": [number], "warning_sign": string,
"other_wording": "several other ways a customer might say it", "what_happens": "one short sentence"}]}"""

CHECK = """You check quotes at a small steel fabrication firm before they go out. Someone else wrote this one.
Go through the customer's message one detail at a time. For each, ask what it would mean for the people making and fitting
the job, and whether any lesson covers it, even if the customer's words are nothing like the lesson's.
Then check the quote: is every extra hour backed by a lesson or past jobs that fit THIS enquiry, is each trouble counted once,
is anything charged for that the workshop has fixed, and is it free of safety margin?
Send it back only for something that should change the hours. Don't ask for extra hours that no evidence supports.
Reply with JSON only: {"details": [{"said": "the customer's words", "means": "short", "covered_by": "lesson name or empty"}],
"send_back": true or false, "points": ["what to look at again, and which lesson or job says so"], "verdict": "one plain sentence"}"""


# --- lessons a person can read and approve ---

def shop_notes(debriefs):
    """The same trouble is often reported in the same words. One entry per shop note, with every job that said it."""
    out = {}
    for job_id, d in debriefs.items():
        for x in d["lessons"]:
            n = out.setdefault(x["quote"], dict(quote=x["quote"], by=x["by"], jobs=[], signs=[]))
            n["jobs"].append(job_id); n["signs"].append(x["warning_sign"])
    for n in out.values(): n["jobs"].sort()
    return sorted(out.values(), key=lambda n: n["jobs"][0])


def suggest(debriefs, jobs, llm=estimator.ask):
    notes = shop_notes(debriefs)
    out, usage = llm("\n".join(f"{i}. “{n['quote']}” Warning signs: {'; '.join(n['signs'][-3:])}" for i, n in enumerate(notes, 1)), GROUP)
    if sorted(i for g in out["groups"] for i in g["notes"]) != list(range(1, len(notes) + 1)):
        raise ValueError("The lessons came back with a note missing or used twice. Try again.")
    past, alone = {j["id"]: j for j in jobs}, {i for i, d in debriefs.items() if len(d["lessons"]) == 1 and not d["bad_luck"]}
    lessons = []
    for g in out["groups"]:
        mine = [notes[i - 1] for i in g["notes"]]
        ids = sorted({j for n in mine for j in n["jobs"]})
        over = [past[i]["actual_hours"] / past[i]["quoted_hours"] - 1 for i in ids if i in alone]
        x = dict(name=g["name"], jobs=ids, last=max(past[i]["date"] for i in ids), over_pct=round(100 * sum(over) / len(over)) if over else None,
                 warning_sign=g["warning_sign"], other_wording=g["other_wording"], what_happens=g["what_happens"],
                 notes=[dict(quote=n["quote"], by=n["by"], jobs=n["jobs"][-2:], times=len(n["jobs"])) for n in mine])
        lessons.append(dict(x, text=lesson_text(x)))
    return lessons, usage


def lesson_text(x):
    cost = f" When it was the only trouble, those jobs took {x['over_pct']}% longer than quoted on average." if x["over_pct"] is not None else ""
    return (f"LESSON: {x['name']}. Warning sign: {x['warning_sign']} Also worded as: {x['other_wording']} What happens: {x['what_happens']} "
            f"Seen on {len(x['jobs'])} jobs, last on {x['last']}.{cost} The shop said: "
            + " ".join(f"“{n['quote']}” ({n['by']}, {', '.join(n['jobs'])})" for n in x["notes"]))


def decided_text(x, by, keep):
    """What goes into the firm's shared memory once a person has decided. A lesson that no longer holds is worth remembering too."""
    today = datetime.date.today().isoformat()
    return f"{x['text']} Approved by {by}, {today}." if keep else (
        f"{RETIRED}: {x['name']}. {by} says this has been put right, {today}. Don't add hours for it. It used to be: {x['what_happens']}")


# --- the trace ---

def read(store, quote_id):
    """Open the quote's conversation by its own ID and return (conversation ID, steps so far), exactly as Meko holds them."""
    conv = store.call("conversation_create", title=f"Quote {quote_id}", agent_id=store.agent,
                      session_id=f"quote-{store.datapack[:8]}-{quote_id}")["id"]
    got = store.call("conversation_get", conversation_id=conv, agent_id=store.agent, include_messages=True, limit=100)
    steps = []
    for m in got.get("messages") or []:
        said, mark, data = (m.get("output") or "").partition(MARK)
        if mark: steps.append(dict(json.loads(data), asked=m.get("input"), said=said, why=m.get("reasoning") or "",
                                   at=m.get("created_at"), message_id=m.get("message_id") or m.get("id")))
    return conv, sorted(steps, key=lambda s: s["n"])


def write(store, conv, quote_id, step, asked, said, why):
    out = store.call("conversation_add_message", conversation_id=conv, agent_id=store.agent, input=asked, output=said + MARK + json.dumps(step, ensure_ascii=False),
                     reasoning=why, seed=f"{conv}-{step['n']}", metadata=json.dumps(dict(quote_id=quote_id, step=step["step"], agent=step["agent"])))
    u = step.get("usage")
    if u:
        try: store.call("track_token_usage", conversation_id=conv, name=f"{step['agent']}: {step['step']}", input_tokens=u["input"],
                        output_tokens=u["output"], total_tokens=u["input"] + u["output"], model=estimator.MODEL, message_id=out.get("message_id"))
        except Exception as e: return f"{type(e).__name__}: {str(e)[:200]}"  # the quote matters more than the meter


# --- the agents ---

def look_up(t, db, desk):
    conv = desk.conversation(f"Looking up {t['id']}")
    got = desk.call("memory_get_all", conversation_id=conv, agent_id="debrief", promoted=True, page_size=100)
    lessons = [m.get("data") or m.get("memory") or "" for m in got.get("promoted_memories") or got.get("memories") or []]
    lessons = [x for x in lessons if x.startswith(("LESSON", RETIRED))]
    if not lessons: raise RuntimeError("Meko returned no approved lessons, so nothing was priced.")
    changes = {}  # hundreds of old notes say nearly the same thing, so keep one of each
    for q in CHANGES:
        for h in desk.search(q, conv, 10): changes.setdefault(h["text"].split("): ", 1)[-1], h["text"])
    found = desk.call("knowledgebase_search", query="rules for putting a quote together", conversation_id=conv, agent_id=desk.agent, limit=5)
    rules = [c.get("chunk_text") or "" for c in found.get("results") or []]
    rules = [r for r in rules if r and not r.startswith(("LESSON", RETIRED))]
    if not rules: raise RuntimeError("Meko returned no house rules, so nothing was priced.")
    jobs = [r["id"] for r in db.similar(t["type"], t["size"])]
    return dict(lessons=lessons, changes=list(changes.values()), rules=rules, jobs=jobs)


def context(t, db, seen):
    ids = set(seen["jobs"]) | set(re.findall(r"J\d{4}", " ".join(seen["lessons"] + seen["changes"])))
    return (estimator.base_prompt(t) + estimator.table(db.by_ids(ids)) + "\nTHE FIRM'S RULES\n" + "\n".join(seen["rules"])
            + "\n\nLESSONS A PERSON HAS DECIDED ON\n" + "\n".join(seen["lessons"]) + "\n\nWHAT THE WORKSHOP SAID ABOUT CHANGES\n" + "\n".join(seen["changes"]))


def reasons(q):
    return "; ".join(f"{r['why']} (+{r['extra_hours']}h, {', '.join(r['job_ids'])})" for r in q["reasons"]) or "No reason to change the standard hours."


def advance(t, db, desk, record, llm=estimator.ask):
    """Do the next missing step and save it. Returns every step so far, with done=True when the quote is finished."""
    conv, steps = read(record, t["id"])
    have = {s["step"]: s for s in steps}
    if finished(steps): return dict(id=t["id"], conversation=conv, steps=len(steps), done=True)
    n, usage = len(steps) + 1, None
    if "look up" not in have:
        seen = look_up(t, db, desk)
        data = dict(step="look up", agent="estimator", **seen)
        said = f"Read the house rules, {len(seen['lessons'])} lessons a person has decided on, {len(seen['changes'])} notes about workshop changes and {len(seen['jobs'])} similar jobs."
        asked, why = f"{t['enquiry']} Standard hours: {t['standard_hours']:g}.", "Gather everything first, so the later steps all work from the same evidence."
    elif "price" not in have:
        q, usage = llm(context(t, db, have["look up"]))
        data, said, asked, why = dict(step="price", agent="estimator", hours=q["hours"], reasons=q["reasons"]), f"{q['hours']:g} hours.", "Price it from the evidence.", reasons(q)
    elif "check" not in have:
        q = have["price"]
        c, usage = llm(context(t, db, have["look up"]) + f"\n\nTHE QUOTE\n{q['hours']:g} hours. {reasons(q)}", CHECK)
        back = c.get("send_back") is True and bool(c.get("points"))
        data = dict(step="check", agent="checker", send_back=back, points=c.get("points", []), details=c.get("details", []), verdict=c.get("verdict", ""))
        said, asked, why = "Sent back." if back else "Good to go.", f"Check the quote of {q['hours']:g} hours.", c.get("verdict", "")
    else:
        q, usage = llm(context(t, db, have["look up"]) + f"\n\nYOUR FIRST QUOTE\n{have['price']['hours']:g} hours. {reasons(have['price'])}\n\n"
                       "THE CHECKER'S POINTS\n" + "\n".join(have["check"]["points"]) + "\n\nLook again. Change the quote only where the evidence agrees with the checker.")
        data, said, asked, why = dict(step="second look", agent="estimator", hours=q["hours"], reasons=q["reasons"]), f"{q['hours']:g} hours.", "Look again at the checker's points.", reasons(q)
    data = dict(n=n, **data, **(dict(usage=usage) if usage else {}))
    meter = write(record, conv, t["id"], data, asked, said, why)
    steps.append(data)
    return dict(id=t["id"], conversation=conv, steps=len(steps), done=finished(steps), did=data["step"], **(dict(meter=meter) if meter else {}))


def finished(steps):
    have = {s["step"]: s for s in steps}
    return "second look" in have or ("check" in have and not have["check"]["send_back"])


def audit(t, record, expect=0, wait=20):
    """The whole decision, read back from Meko. A turn can take a moment to appear, so give it time."""
    end = time.time() + wait
    while True:
        conv, steps = read(record, t["id"])
        if finished(steps) and len(steps) >= expect: return dict(id=t["id"], conversation=conv, enquiry=t["enquiry"], standard=t["standard_hours"], steps=steps)
        if time.time() > end: raise RuntimeError(f"{t['id']}: Meko shows {len(steps)} steps, and the quote isn't finished.")
        time.sleep(2)


def as_quote(a, first=False):
    """An audited decision in the shape the scorer reads. first=True takes the price before the checker saw it."""
    have = {s["step"]: s for s in a["steps"]}
    q, seen = have["price"] if first else have.get("second look") or have["price"], have["look up"]
    used = [have["price"]] if first else [s for s in a["steps"] if s.get("usage")]
    return dict(id=a["id"], arm="desk", hours=q["hours"], reasons=q["reasons"], evidence=[dict(text=x) for x in seen["lessons"] + seen["changes"]],
                usage=dict(input=sum(s["usage"]["input"] for s in used), output=sum(s["usage"]["output"] for s in used)))


# --- the house rules, as a document in Meko's knowledge base ---

def upload_rules(desk):
    import base64, hashlib, urllib.request, uuid
    raw, conv = RULES.read_bytes(), desk.conversation("Adding the house rules")
    up = desk.call("knowledgebase_upload_document", conversation_id=conv, filename=RULES.name, size=len(raw),
                   content_hash=hashlib.sha256(raw).hexdigest(), content_head_base64=base64.b64encode(raw[:3072]).decode())
    if not up.get("already_uploaded"):
        edge = uuid.uuid4().hex
        parts = [f'--{edge}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in (up.get("fields") or {}).items()]
        parts += [f'--{edge}\r\nContent-Disposition: form-data; name="file"; filename="{RULES.name}"\r\nContent-Type: text/markdown\r\n\r\n'.encode(), raw, f"\r\n--{edge}--\r\n".encode()]
        urllib.request.urlopen(urllib.request.Request(up["url"], b"".join(parts), {"Content-Type": f"multipart/form-data; boundary={edge}"}), timeout=60).read()
    return up["key"]


def rules_state(desk, key):
    return desk.call("knowledgebase_document_status", document_key=key, conversation_id=desk.conversation("Checking the house rules"))


# --- pasting ten years in, for comparison ---

def paste_all(t, jobs, notes, llm):
    """Every job and note first, so the provider can cache them between quotes. The enquiry comes last."""
    db_rows = [dict(id=j["id"], date=j["date"], size=j["size"], enquiry=j["enquiry"], quoted=j["quoted_hours"], actual=j["actual_hours"]) for j in jobs]
    history = estimator.table(db_rows) + "\nSHOP NOTES\n" + "\n".join(map(estimator.note_line, notes))
    out, usage = llm(estimator.base_prompt(t), None, history)
    return dict(id=t["id"], arm="all_notes", hours=out["hours"], reasons=out["reasons"], usage=usage, evidence=[])
