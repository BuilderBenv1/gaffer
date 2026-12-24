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


def ask(prompt):
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", json.dumps(dict(
        model=MODEL, max_tokens=2000, system=SYSTEM, messages=[dict(role="user", content=prompt)])).encode(),
        {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01",
         "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        d = json.load(r)
    text = "".join(b.get("text", "") for b in d["content"])
    out = json.loads(re.search(r"\{.*\}", text, re.S).group())
    out["hours"] = float(out["hours"])
    return out, dict(input=d["usage"]["input_tokens"], output=d["usage"]["output_tokens"])


def base_prompt(t):
    return f"ENQUIRY {t['id']} [{t['date']}]\n{t['enquiry']}\nStandard hours: {t['standard_hours']:g}\n"


def table(rows):
    return "\nPAST JOBS FROM THE HOURS TABLE\n" + "\n".join(map(job_line, rows)) + "\n"


def queries(t):
    """One search per sentence of the enquiry, plus workshop changes that might cancel an old lesson."""
    parts = [s.strip() for s in re.split(r"(?<=\.)\s+", t["enquiry"]) if s.strip()]
    return (parts[1:] or parts) + [f"what went wrong making or fitting a {t['type']}", "workshop equipment changes"]


def quote(arm, t, db, notes=(), meko=None, llm=ask):
    prompt, hits, conv = base_prompt(t), [], None
    if arm != "none":
        rows = db.similar(t["type"], t["size"])
        if arm == "meko":
            conv = meko.conversation(f"Quote {t['id']}")
            seen = {}
            for q in queries(t):
                for h in meko.search(q, conv): seen.setdefault(h["text"], h)
            hits = list(seen.values())
            rows += [r for r in db.by_ids(re.findall(r"J\d{4}", " ".join(seen))) if r["id"] not in {x["id"] for x in rows}]
        if arm == "all_notes":
            rows = db.by_ids([r[0] for r in db.q("SELECT id FROM jobs")])
        prompt += table(rows)
    if arm == "all_notes": prompt += "\nSHOP NOTES\n" + "\n".join(map(note_line, notes))
    if arm == "meko": prompt += "\nWHAT THE SHOP REMEMBERS\n" + "\n".join(h["text"] for h in hits)
    out, usage = llm(prompt)
    if arm == "meko":
        why = "; ".join(f"{r['why']} (+{r['extra_hours']}h, {', '.join(r['job_ids'])})" for r in out["reasons"]) or "Standard hours, no reason to change."
        meko.trace(conv, t["enquiry"], f"{out['hours']:g} hours", why, dict(quote_id=t["id"], memory_ids=[h["id"] for h in hits]))
        meko.file(f"{t['id']}-quote.json", dict(enquiry=t["enquiry"], quote=out, evidence=hits), conv)
    return dict(id=t["id"], arm=arm, hours=out["hours"], reasons=out["reasons"], usage=usage, evidence=hits)
