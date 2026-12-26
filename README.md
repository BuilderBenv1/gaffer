# Gaffer

Every workshop has a gaffer who remembers why the last job like this overran. This is an estimator that does the same for small fabrication firms.

The hours table shows *that* a job lost money. Only the people on the job know *why*, and that rarely
reaches whoever prices the next one. Here, shop-floor notes go into Meko, and the estimator searches them
before it quotes. Every change to the standard hours names the old jobs behind it.

**All jobs, notes and customers are synthetic.** The test shows whether an agent can find and use the right
lesson. It doesn't show how accurate the quotes would be at a real firm.

## The test

160 past jobs, 452 notes, 40 new enquiries to price. The enquiries come after all the history.

| Enquiries | What a good estimator does |
|---|---|
| 24 with a problem the shop has hit before | Adds hours, and says which old jobs taught it |
| 10 with nothing unusual | Leaves the standard hours alone |
| 6 with a problem the shop has since fixed | Leaves the standard hours alone |

Some old jobs also overran through bad luck (illness, a broken van), which should never affect a new quote.

Four versions of the estimator get the same model and instructions. Only the context differs:

| Version | Sees |
|---|---|
| `none` | The enquiry and standard hours |
| `table` | Plus similar past jobs, quoted against actual |
| `all_notes` | The whole hours table and every note, pasted into the prompt |
| `meko` | Similar past jobs, plus what a Meko search brings back |

### Reference lines (no AI involved)

| | Average error | Jobs underquoted by over 10% | Clean jobs overpriced by over 10% |
|---|---|---|---|
| Standard hours | 15.0% | 24 of 40 | 0 of 10 |
| Standard x average overrun per job type | 12.1% | 9 of 40 | 10 of 10 |
| Perfect knowledge of the causes | 3.2% | 0 of 40 | 0 of 10 |

### Results, round one

Run on 24 December 2026 against Meko Cloud with claude-sonnet-5-6. Raw quotes: `results/round-1.json`.

| Version | Average error | Underquoted by over 10% | Clean jobs overpriced by over 10% | Overpriced for a fixed problem | Tokens in, per quote |
|---|---|---|---|---|---|
| Enquiry only | 15.0% | 24 of 40 | 0 of 10 | 0 of 6 | 248 |
| Hours table | 11.5% | 13 of 40 | 1 of 10 | 2 of 6 | 808 |
| Every note pasted in | 3.3% | 0 of 40 | 0 of 10 | 0 of 6 | 25,786 |
| **Meko** | **4.7%** | **2 of 40** | **0 of 10** | **0 of 6** | **3,059** |

Meko's lead over the hours table is 6.8 points (95% bootstrap interval 3.9 to 9.9). It trails pasting everything
in by 1.4 points (0.4 to 2.5), on 88% fewer input tokens.

Known limits:

- One run, on synthetic jobs. The enquiries reuse a small set of phrases, which makes matching easier than real life.
- Search returned a galvanising note for only 1 of the 7 galvanised jobs, because the notes never say "galvanised".
  The estimator mostly recovered by spotting the pattern in the hours table, so those reasons have weaker evidence.
- Meko turned the saved quote records into memories of its own, and 37 of the 40 Meko quotes saw at least one. They held
  earlier test enquiries, never hours or answers. Quote records now go in a separate datapack.
- Counting only problems backed by a shop note the agent had read: 19 of 28 for Meko, 28 of 28 for pasting everything in.
- These 40 jobs are now used for development. Any improved version must be scored on new jobs with new wording.

## Round two: what changed

- **Debrief agent** (`gaffer/debrief.py`). For each job that ran over, it links the shop note to what the customer had
  asked for, so "came back like a banana" is filed with "galvanised, thin bars". It must point to a real note, which is
  copied word for word. Bad luck is set aside.
- **Three datapacks**: shop notes, lessons, and quote records.
- **A final test** (`data/final.json`): 40 new enquiries in wording that appears nowhere in the history or the first 40.
  Scored once, after the practice run, with no changes afterwards.
- **A stricter score**: how many known problems the quote found *and* backed with a shop note it had read.

## Results, round two (the final test)

Run once on 24 December 2026 with claude-sonnet-5-6. Raw quotes: `results/round-2.json`.

| Version | Average error | Underquoted by over 10% | Overpriced for a fixed problem | Problems backed by a shop note | Tokens in, per quote |
|---|---|---|---|---|---|
| Enquiry only | 13.6% | 21 of 40 | 0 of 6 | 0 of 28 | 261 |
| Hours table | 9.7% | 11 of 40 | 2 of 6 | 0 of 28 | 823 |
| Meko, shop notes only | 4.5% | 0 of 40 | 0 of 6 | 27 of 28 | 4,189 |
| **Gaffer (Meko notes and debriefs)** | **4.5%** | **0 of 40** | **0 of 6** | **28 of 28** | **12,696** |
| Every note pasted in | 4.3% | 0 of 40 | 0 of 6 | 28 of 28 | 25,799 |

No version overpriced a clean job by more than 10%. Gaffer beats the hours table by 5.2 points (95% bootstrap interval
2.7 to 7.8).

What it doesn't show:

- **The debriefs didn't improve accuracy here.** Shop notes alone did as well on a third of the tokens. The debriefs also
  cost about 81,000 tokens once, up front.
- **The galvanising enquiries were too easy.** They say "zinc" and "dipping", and so do the shop notes. The check for reused
  wording looked for four-word runs and missed single words. In the practice set, which says "galvanised" and "hot dip",
  round one's search backed 19 of 28 problems and Gaffer backed 28 of 28. That gap mixes two changes: the debriefs, and
  keeping quote records out of the shop's memory.
- One run, on synthetic jobs.

## Round three: slimmer Gaffer, harder test

Fixed on 24 December 2026, before running it:

- **Slimmer Gaffer** (`search_lean`). It searches the lessons for each detail in the enquiry, and asks the raw notes only
  what the workshop has changed since. Each lesson already holds the fitter's exact note.
- **Harder test** (`data/hard.json`). 40 new enquiries that share no words with the shop notes or old enquiries, apart
  from the opening line. A test checks every word of four letters or more by its first four letters.
- **Gate**: the slimmer version runs on the 40 practice jobs first. The hard test only starts if its average error is 5%
  or less, it badly underquotes 2 or fewer, and it backs at least 26 of 28 problems.
- **Which version we enter**: slimmer Gaffer, if its average error on the hard test is no more than 0.5 points worse than
  shop notes alone and it backs at least as many problems. Otherwise the debriefs go, and we enter shop notes alone.

**Change on 26 December 2026.** The run stopped partway when the free allowance of 1,000 `context_search` calls ran out.
Gaffer now uses `memory_search`, which looks through memories only. That is all Gaffer used from the other call. Practice
and both Meko versions restart from zero on the new search, and the rules above stay as they were. The full test was then
run from a clean start: new datapacks, new debriefs and all four versions. Rounds one and two used `context_search`.

### Results, round three

Run on 26 December 2026 with claude-sonnet-5-6. Raw quotes: `results/round-3.json`. Practice passed the gate first
(4.3%, 0 badly underquoted, 28 of 28 backed).

| Version | Average error | Underquoted by over 10% | Clean jobs overpriced by over 10% | Overpriced for a fixed problem | Problems backed by a shop note | Tokens in, per quote |
|---|---|---|---|---|---|---|
| Hours table | 10.0% | 11 of 40 | 2 of 10 | 4 of 6 | 0 of 28 | 822 |
| Meko, shop notes only | 5.3% | 3 of 40 | 1 of 10 | 0 of 6 | 20 of 28 | 4,254 |
| **Gaffer (slimmer)** | **4.6%** | **3 of 40** | **1 of 10** | **0 of 6** | **23 of 28** | **3,624** |
| Every note pasted in | 4.8% | 4 of 40 | 1 of 10 | 0 of 6 | 24 of 28 | 25,797 |

By the rule above, we enter the slimmer Gaffer. It beats the hours table by 5.4 points (95% bootstrap interval 2.8 to
8.1). Its accuracy can't be told apart from shop notes alone (0.7 points, -1.1 to 2.7) or from pasting everything in.

What still goes wrong:

- Two of the three bad underquotes said "I paced it out, roughly nine strides". Gaffer didn't tie that to past trouble
  with sizes the shop hadn't measured itself. On one it did warn the estimator to measure first.
- The third had two problems at once. Gaffer priced the ferry but not the exams in the hall, because the customer was in
  no rush, so it assumed the work could wait until they were over.
- The one clean job marked as overpriced had no hours added. The standard price was 11% over because the job ran quick.
- The learning demo on the site was recorded in round two, with the earlier Gaffer and `context_search`.
- One run, on synthetic jobs.

## Round four: the quoting desk

Fixed on 26 December 2026, before running it. Rounds one to three and their results stay as they are.

`gaffer/desk.py` puts several agents and a person on one quote:

1. **Lessons a person decides on.** The debrief agent groups what it learned into a handful of lessons. A person marks each
   one as still true or put right since. Only then do they go into Meko's shared memory (`memory_promote`), and only those
   are used. Gaffer reads the whole shared list for every quote. It doesn't search it, so a lesson can't be missed because the
   customer used different words.
2. **House rules** (`data/house-rules.md`) live in Meko's knowledge base.
3. **A checker** goes through each quote before it goes out, and can send it back once.
4. **The trace is the only copy of a quote's progress.** Every step starts by reading the conversation back from Meko, then
   does the next one missing. The run stops its first quote on purpose after the lookup, then finishes it with a new request
   that is given only the quote's ID.
5. **The audit report is built from what Meko gives back**, not from anything the page kept.

The test: ten years of history (900 jobs and 2,497 notes, made by adding 740 older jobs to the usual 160) and 40 new enquiries
in new wording, under the same no-shared-words check as round three.

- **Does the checker earn its place?** Each quote is scored before and after the check. It keeps the power to send quotes
  back if the average error gets no worse, no more jobs are badly underquoted and no more clean jobs are overpriced.
  Otherwise it stays as a comment for the estimator, and we say so.
- **Does it hold up on a longer history?** We compare it with past hours only, and with pasting all ten years into every
  prompt. We publish average error, bad underquotes, problems backed by a note, and tokens read. Cached tokens count as read.
- One run. No changes to the test, prompts or limits after seeing results.

What to know before reading the results:

- The older jobs come from the same generator as the rest, so ten years holds more of the same trouble, not new kinds.
- The debriefs cover the latest 160 jobs, and are the ones made in round three.
- The person deciding on the lessons is Ben, playing the workshop manager. He was told about the new bandsaw.
- Quote records go in round three's record datapack, which nothing searches.

### Results, round four

Run once on 26 December 2026 on Meko Cloud with claude-sonnet-5-6. Raw results: `results/round-4.json`. The Gaffer rows are
scored from what Meko gave back for each quote.

| Version | Average error | Underquoted by over 10% | Clean jobs overpriced by over 10% | Overpriced for a fixed problem | Problems backed by a shop note | Tokens in, per quote |
|---|---|---|---|---|---|---|
| Past hours only | 11.6% | 12 of 40 | 2 of 10 | 4 of 6 | 0 of 28 | 815 |
| Gaffer, before the check | 5.5% | 4 of 40 | 0 of 10 | 0 of 6 | 24 of 28 | 4,465 |
| **Gaffer, checked** | **5.5%** | **4 of 40** | **0 of 10** | **0 of 6** | **24 of 28** | **9,293** |
| Ten years pasted in | 4.0% | 2 of 40 | 0 of 10 | 0 of 6 | 26 of 28 | 141,790 |

- **It holds up on a longer history.** Gaffer beats past hours by 6.1 points (95% bootstrap interval 2.8 to 9.5).
- **Pasting everything in was more accurate**, by 1.5 points (0.5 to 2.9). Gaffer read 93% less, or 97% less without the check.
- **The checker changed no hours.** It sent back one quote, and the second look came to the same number. Under the rule above
  it keeps the power to send quotes back, because nothing got worse. It hasn't earned its place on accuracy, and it doubles the
  tokens. On J4926 its summary said 53.6 hours when the quote was 41.2.
- **Three of the four bad misses came with the right question** (J4908, J4925, J4926). The estimator left the hours alone, said
  what to confirm with the customer and gave the hours to add. The fourth (J4916) added nothing and only the checker raised it.
- **Stop and carry on worked.** J4900 was stopped after its lookup and finished by a new request about 30 seconds later.
- The person marked the old saw lesson as put right and kept the other four. No quote charged for the old saw.

Run it at `/desk.html`, then `python -m gaffer.decisions results/round-4.json` adds the audit trail to the site.

## Run it

1. In Vercel, set `ANTHROPIC_API_KEY`, `MEKO_TOKEN` and `RUN_PASSWORD` for Production, then deploy.
   `RUN_PASSWORD` needs at least 16 characters. Without one, live runs stay off.
2. Open `/lab.html`, enter the password and work down the steps.
3. Download the results, save them in `results/`, and run `python -m gaffer.story results/<file>.json [file with the learning demo]` to update the site.

Checks: `python -m unittest tests.test_all tests.test_desk tests.test_api`. No packages needed.

## Decision rule, set before any results

Carry on if `meko` beats `table` clearly on average error **and** gets close to `all_notes` on far fewer tokens.
Stop or rethink if `table` does as well. Don't change the test data after seeing the results.

## How Meko is used

| Part | Use |
|---|---|
| Memory | Shop notes, written by the role that said them, and lessons from the debrief agent |
| `memory_search` | One search per detail in the enquiry, plus workshop changes, across notes and lessons |
| Conversations and traces | One per quote, with the reasons and the memory IDs behind it |
| Artifacts | The full quote and its evidence, saved as JSON |
| Shared memory (`memory_promote`) | Lessons a person has decided on, read by every agent that works on a quote (round four) |
| Knowledge base | The house rules (round four) |
| `conversation_get`, `session_id`, `seed` | Read a quote back, reopen it by its own ID, and never store a step twice (round four) |
| `track_token_usage` | Tokens for each agent's step, on the quote's own trace (round four) |
| Separate datapacks | Shop notes, lessons and quote records, so an agent can't mistake its own quotes for shop knowledge |

## Job hours on YugabyteDB AMP

On 26 December 2026 we loaded all 900 jobs into a free AMP cluster and ran the 160 lookups that the tests make. Every answer
matched SQLite (`results/postgres.json`). To repeat it, run `python -m gaffer.cli postgres`. It asks for the connection
details, and uses the password once without saving it.

The recorded quotes used SQLite, not AMP. The live site does too, because the cluster only accepts listed addresses and
Vercel's keep changing. The cluster is separate from Meko: the amp tools weren't offered on Meko Cloud at the time.

## Still to build

- Demo video under 5 minutes, screenshots, thumbnail

## Licence

MIT. See `LICENSE`. The Archivo font in `public/fonts` has its own licence, the SIL Open Font License.
