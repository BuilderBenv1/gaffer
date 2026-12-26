"""One estimator, four levels of context. Only the context changes between arms, never the instructions."""
import json, os, re, urllib.request

MODEL = os.environ.get("MODEL") or "claude-sonnet-5-6"
SYSTEM = """You estimate labour hours for a small steel fabrication firm. Start from the standard hours given.
Change them only for a reason the evidence supports, and only if it applies to THIS job.
Bad luck on an old job is not a reason. A problem the workshop has since fixed is not a reason.
If the evidence gives no reason, keep the standard hours. Do not add a safety margin.
Reply with JSON only: {"hours": number, "reasons": [{"why": string, "extra_hours": number, "job_ids": [string]}]}"""


def note_line(n):
    return f"[{n['date']}] {n['job_id'] or 'workshop'} ({n['by']}): {n['text']}"


def job_line(j):
    return f"{j['id']} [{j['date']}] size {j['size']:g}, quoted {j['quoted']:g}h, actual {j['actual']:g}h: {j['enquiry']}"


def ask(prompt, system=None, history=None):
    """history: a long block that stays the same between quotes. It goes first and is cached by the provider."""
    content = prompt if history is None else [dict(type="text", text=history, cache_control=dict(type="ephemeral")), dict(type="text", text=prompt)]
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", json.dumps(dict(
        model=MODEL, max_tokens=4000, system=system or SYSTEM, messages=[dict(role="user", content=content)])).encode(),
        {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01",
         "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        d = json.load(r)
    text = "".join(b.get("text", "") for b in d["content"])
    out = json.loads(re.search(r"\{.*\}", text, re.S).group())
    if "hours" in out: out["hours"] = float(out["hours"])
    u = d["usage"]
    cached = (u.get("cache_read_input_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0)  # still read, so still counted
    return out, dict(input=u["input_tokens"] + cached, output=u["output_tokens"], **(dict(cached=u.get("cache_read_input_tokens") or 0) if history else {}))


def base_prompt(t):
    return f"ENQUIRY {t['id']} [{t['date']}]\n{t['enquiry']}\nStandard hours: {t['standard_hours']:g}\n"


def table(rows):
    return "\nPAST JOBS FROM THE HOURS TABLE\n" + "\n".join(map(job_line, rows)) + "\n"


def queries(t):
    """One search per sentence of the enquiry, plus workshop changes that might cancel an old lesson."""
    parts = [s.strip() for s in re.split(r"(?<=\.)\s+", t["enquiry"]) if s.strip()]
    return (parts[1:] or parts) + [f"what went wrong making or fitting a {t['type']}", "workshop equipment changes"]


def search_all(t, *stores):
    """Ask every question of every store. A failed quote can be retried, so errors are left to rise."""
    seen = {}
    for store in stores:
        conv = store.conversation(f"Looking up {t['id']}")
        for q in queries(t):
            for h in store.search(q, conv): seen.setdefault(h["text"], dict(h, asked=q, store=store.agent))
    return list(seen.values())


def search_lean(t, shop, lessons):
    """Lessons first. Each already holds the shop's own note, so the raw notes are only asked what has changed since."""
    conv, seen = lessons.conversation(f"Looking up {t['id']}"), {}
    for q in queries(t)[:-2]:  # the details of this enquiry, without the general questions
        for h in lessons.search(q, conv, 5): seen.setdefault(h["text"], dict(h, asked=q, store=lessons.agent))
    conv = shop.conversation(f"Looking up {t['id']}")
    for h in shop.search(queries(t)[-1], conv, 4): seen.setdefault(h["text"], dict(h, asked=queries(t)[-1], store=shop.agent))
    return list(seen.values())


def quote(arm, t, db, notes=(), shop=None, lessons=None, record=None, llm=ask):
    """shop, lessons and record are three separate Meko datapacks.

    Quotes are recorded apart from the shop's memory. Meko turns saved conversations into memories, so
    keeping them together lets the estimator read its own old quotes back as if the shop had said them.
    """
    prompt, hits = base_prompt(t), []
    if arm != "none":
        rows = db.similar(t["type"], t["size"])
        if arm == "lean":
            hits = search_lean(t, shop, lessons)
        if arm in ("meko", "gaffer"):
            hits = search_all(t, *([shop, lessons] if arm == "gaffer" else [shop]))
        if hits:  # leave out jobs this estimator has no record of, such as the learning demo's
            known = {r[0] for r in db.q("SELECT id FROM jobs")}
            hits = [h for h in hits if set(re.findall(r"J\d{4}", h["text"])) <= known]
            rows += [r for r in db.by_ids(re.findall(r"J\d{4}", " ".join(h["text"] for h in hits))) if r["id"] not in {x["id"] for x in rows}]
        if arm == "all_notes":
            rows = db.by_ids([r[0] for r in db.q("SELECT id FROM jobs")])
        prompt += table(rows)
    if arm == "all_notes": prompt += "\nSHOP NOTES\n" + "\n".join(map(note_line, notes))
    if arm in ("meko", "gaffer", "lean"): prompt += "\nWHAT THE SHOP REMEMBERS\n" + "\n".join(h["text"] for h in hits)
    out, usage = llm(prompt)
    if record:
        conv = record.conversation(f"Quote {t['id']}")
        why = "; ".join(f"{r['why']} (+{r['extra_hours']}h, {', '.join(r['job_ids'])})" for r in out["reasons"]) or "Standard hours, no reason to change."
        record.trace(conv, t["enquiry"], f"{out['hours']:g} hours", why, dict(quote_id=t["id"], memory_ids=[h["id"] for h in hits]))
        record.file(f"{t['id']}-quote.json", dict(enquiry=t["enquiry"], quote=out, evidence=hits), conv)
    return dict(id=t["id"], arm=arm, hours=out["hours"], reasons=out["reasons"], usage=usage, evidence=hits)
