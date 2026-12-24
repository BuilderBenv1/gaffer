"""The debrief agent. When a job finishes over, it links what went wrong to what the customer had asked for.

A fitter writes "came back like a banana". A customer writes "galvanised". Neither uses the other's words,
so a search for one misses the other. The debrief puts both in one lesson, next to the fitter's exact note.
"""
from . import estimator

WORTH_A_LOOK = .05  # jobs that landed within 5% have nothing to explain
SYSTEM = """You run the debrief after each job at a small steel fabrication firm.
You get the customer's enquiry, the hours quoted, the hours it took and the shop's numbered notes.
Find each note that explains why the job took longer. Ignore routine notes. Never guess a cause no note supports.
For each one say what in the enquiry gave the warning, so the next estimator recognises it in other words.
Bad luck (illness, breakdowns, wrong deliveries) has no warning in the enquiry: mark it "bad luck".
Reply with JSON only: {"lessons": [{"note": number, "kind": "will happen again" or "bad luck",
"warning_sign": "what the customer asked for or told us, in general terms",
"other_wording": "three or four other ways a customer might say the same thing",
"what_happens": "what it does to the job, in one short sentence"}]}"""


def lesson_text(job, lesson, count):
    over = job["actual_hours"] - job["quoted_hours"]
    share = f"{over:.1f}h over a {job['quoted_hours']:g}h quote ({100 * over / job['quoted_hours']:.0f}%)"
    if count > 1: share += f", shared between {count} causes"
    return (f"[{job['date']}] {job['id']} lesson. Warning sign: {lesson['warning_sign']}. Also worded as: "
            f"{lesson['other_wording']}. What happens: {lesson['what_happens']} Cost: {share}. "
            f"Shop note ({lesson['by']}): {lesson['quote']}")


def debrief(job, notes, llm=None):
    """Returns (lessons to save, bad luck set aside, token usage)."""
    mine = [n for n in notes if n["job_id"] == job["id"]]
    if not mine or job["actual_hours"] <= job["quoted_hours"] * (1 + WORTH_A_LOOK): return [], [], None
    prompt = (f"JOB {job['id']}\nEnquiry: {job['enquiry']}\nQuoted {job['quoted_hours']:g}h, took {job['actual_hours']:g}h\n"
              + "\n".join(f"{i}. ({n['by']}) {n['text']}" for i, n in enumerate(mine, 1)))
    out, usage = (llm or estimator.ask)(prompt, SYSTEM)
    keep, luck = [], []
    for x in out.get("lessons", []):
        i = int(x.get("note", 0))
        if not 1 <= i <= len(mine): continue  # no real note behind it, so it isn't a lesson
        x.update(by=mine[i - 1]["by"], quote=mine[i - 1]["text"], job_id=job["id"])
        (luck if x.get("kind") == "bad luck" else keep).append(x)
    for x in keep: x["text"] = lesson_text(job, x, len(keep) + len(luck))
    return keep, luck, usage
