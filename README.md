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
- These 40 jobs are now used for development. Any improved version must be scored on new jobs with new wording.

## Run it on Vercel

1. In the Vercel project settings, add `ANTHROPIC_API_KEY`, `MEKO_TOKEN` and `RUN_PASSWORD` (letters and numbers),
   then redeploy so they take effect.
2. Open the site, enter the password, load the notes, try three, then run the full test.
3. Download the results. They're only kept in your browser until you do.

## Run it on your computer

Python 3.10 or newer. No packages needed.

1. Copy `.env.example` to `.env`. Add an Anthropic API key and a Meko Cloud key (Settings > API Keys).
2. Check the set-up: `python -m unittest tests.test_all`
3. Load the notes into Meko: `python -m gaffer.cli load`, then put the datapack ID it prints in `.env`.
4. Try three jobs first: `python -m gaffer.cli run meko --limit 3`
5. Run all four: `python -m gaffer.cli run none`, then `table`, `all_notes` and `meko`.
6. Compare: `python -m gaffer.cli report`

## Decision rule, set before any results

Carry on if `meko` beats `table` clearly on average error **and** gets close to `all_notes` on far fewer tokens.
Stop or rethink if `table` does as well. Don't change the test data after seeing the results.

## How Meko is used

| Part | Use |
|---|---|
| Memory | One entry per shop note, written by the role that said it (fitter, welder, site lead...) |
| `context_search` | One search per detail in the enquiry, plus one for workshop changes |
| Conversations and traces | One per quote, with the reasons and the memory IDs behind it |
| Artifacts | The full quote and its evidence, saved as JSON |

## Still to build

- Job hours in Postgres inside Meko Cloud (the code takes a `DATABASE_URL`, but this is untested)
- Closing the loop: a finished job's debrief goes into memory and changes the next quote
- The quote screen: hours, each reason, and a click through to the note behind it
- Results table, demo video under 5 minutes, screenshots, thumbnail
