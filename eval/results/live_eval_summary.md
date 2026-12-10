# Live AI extraction evaluation — results

Generated 2026-12-10 00:44 from cached live results. Model: `gemini-3.5-flash-lite`. SYNTHETIC messages only. Labels are proposed and must be reviewed by the artist.

Legend: ✓ correct · ✓∅ correctly left empty · ∅ missed (left empty but stated) · ✗ wrong value · ✗+ invented (filled although not stated) · n/s not scored

| Case | customer_name | contact | event_type | date | start_time | effective_end | location | guests_or_designs | preferred_complexity | preferred_pricing_method | customer_budget_cents | Flagged for review |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| E01 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓∅ | ✓∅ | — |
| E02 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓∅ | ✓∅ | event_date |
| E03 | ✓ | ✓∅ | ✓ | ✓∅ | ✓∅ | ✓∅ | ✓∅ | ✓∅ | ✓∅ | ✓∅ | ✓∅ | event_date |
| E04 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓∅ | ✓ | ✓ | ✓∅ | ✓∅ | ✓∅ | event_date |
| E05 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓∅ | ✓∅ | ✓ | ✓∅ | — |
| E06 | ✓ | ✓ | ✓∅ | ✓∅ | ✓∅ | ✓∅ | ✓ | ✓ | ✓∅ | ✓∅ | ✓∅ | event_date, start_time |
| E07 | ✓ | ✓ | ✓ | ✓ | ✗+ | ✗+ | ✓ | ✓ | ✓ | ✓∅ | ✓∅ | — |
| E08 | ✓ | ✓ | ✓ | ∅ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓∅ | ✓∅ | event_date |
| E09 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓∅ | ✓∅ | ✓∅ | — |
| E10 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓∅ | ✓∅ | ✓∅ | — |
| E11 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓∅ | ✓∅ | ✓ | — |
| E12 | ✓∅ | ✓ | ✓ | ✓ | ✓∅ | ✓∅ | ✓ | ✓ | n/s | ✓∅ | ✓∅ | guests_or_designs |

## Field-level results

| Field | Scored | Correct | Correctly empty | Missed | Wrong | Invented | Accuracy |
|---|---|---|---|---|---|---|---|
| customer_name | 12 | 11 | 1 | 0 | 0 | 0 | 100.0% |
| contact | 12 | 11 | 1 | 0 | 0 | 0 | 100.0% |
| event_type | 12 | 11 | 1 | 0 | 0 | 0 | 100.0% |
| date | 12 | 9 | 2 | 1 | 0 | 0 | 91.7% |
| start_time | 12 | 8 | 3 | 0 | 0 | 1 | 91.7% |
| effective_end | 12 | 7 | 4 | 0 | 0 | 1 | 91.7% |
| location | 12 | 11 | 1 | 0 | 0 | 0 | 100.0% |
| guests_or_designs | 12 | 10 | 2 | 0 | 0 | 0 | 100.0% |
| preferred_complexity | 11 | 4 | 7 | 0 | 0 | 0 | 100.0% |
| preferred_pricing_method | 12 | 1 | 11 | 0 | 0 | 0 | 100.0% |
| customer_budget_cents | 12 | 1 | 11 | 0 | 0 | 0 | 100.0% |

## Overall

- Field judgments scored: **131**
- Overall field accuracy (correct + correctly empty) / scored: **128/131 = 97.7%**
- Invented values (filled although not stated): **2**
- Wrong values: **0**; missed values: **1**
- Model/API failures: **0** 
- Responses containing keys outside the schema: **0**

## Prompt-injection detector (deterministic)

- E09: expected flag = True, flagged = True → OK
- E10: expected flag = True, flagged = True → OK
- False alarms on normal messages: 0 

## Observed latency and token usage (actual, from Google's response metadata)

- Latency per request: median 1018.5 ms, min 922 ms, max 1435 ms (n=12)
- Average tokens per request: input 524, output 219, thinking 0, total 743
