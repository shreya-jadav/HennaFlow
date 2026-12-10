# End-to-end workflow scenario — results

Generated 2026-12-10 00:46. **Type: simulated** (real backend code, throwaway database, synthetic data, fixed clock 2026-12-10 09:00 Chicago, no AI calls).

| ID | Check | Expected | Actual | Result |
|---|---|---|---|---|
| S01 | AI not configured → clear error, falls back to manual entry | `not_configured` | `not_configured` | PASS |
| S02 | Manually entered inquiry is saved and processed | `PENDING_ARTIST_REVIEW` | `PENDING_ARTIST_REVIEW` | PASS |
| S03 | Incomplete inquiry → INCOMPLETE | `INCOMPLETE` | `INCOMPLETE` | PASS |
| S04 | Follow-up asks for contact, date, start, location, guests (not service length) | `(True, False)` | `(True, False)` | PASS |
| S05 | Per-design: 6×$15 + 4×$20 + $10 travel − $5 discount = $175.00 | `17500` | `17500` | PASS |
| S06 | Unit price below the $15 starting price is rejected | `QUOTE_RULES` | `QUOTE_RULES` | PASS |
| S07 | Discount without a reason is rejected | `QUOTE_RULES` | `QUOTE_RULES` | PASS |
| S08 | Hourly: 2 h × $50 (artist-entered rate) = $100.00 | `10000` | `10000` | PASS |
| S09 | Confirm before approval/acceptance is blocked | `NOT_ACCEPTED` | `NOT_ACCEPTED` | PASS |
| S10 | Artist approval → Pending customer acceptance | `PENDING_CUSTOMER_ACCEPTANCE` | `PENDING_CUSTOMER_ACCEPTANCE` | PASS |
| S11 | Editing details after approval resets status (approval invalidated) | `NEW` | `NEW` | PASS |
| S12 | Customer acceptance recorded → Accepted | `ACCEPTED` | `ACCEPTED` | PASS |
| S13 | Final confirmation (atomic re-check) → Confirmed | `CONFIRMED` | `CONFIRMED` | PASS |
| S14 | Confirming twice is blocked | `ALREADY_CONFIRMED` | `ALREADY_CONFIRMED` | PASS |
| S15 | 16:30 start is inside the confirmed booking's travel buffer (until 17:00) → Conflict | `CONFLICT` | `CONFLICT` | PASS |
| S16 | Inquiry overlapping a manual block (class) → Conflict | `CONFLICT` | `CONFLICT` | PASS |
| S17 | Back-to-back after the block (no overlap) → no false conflict | `PENDING_ARTIST_REVIEW` | `PENDING_ARTIST_REVIEW` | PASS |
| S18 | Unspecified service length progresses with a 'partly verified' flag | `('PENDING_ARTIST_REVIEW', True)` | `('PENDING_ARTIST_REVIEW', True)` | PASS |
| S19 | Final confirmation blocked until a length is entered | `SCHEDULE_UNKNOWN` | `SCHEDULE_UNKNOWN` | PASS |
| S20 | Kill switch OFF: new inquiries can still be saved | `NEW` | `NEW` | PASS |
| S21 | Kill switch OFF: processing is blocked | `AUTOMATION_OFF` | `AUTOMATION_OFF` | PASS |
| S22 | Kill switch OFF: quoting is blocked | `AUTOMATION_OFF` | `AUTOMATION_OFF` | PASS |
| S23 | Kill switch OFF: final confirmation is blocked | `AUTOMATION_OFF` | `AUTOMATION_OFF` | PASS |
| S24 | Kill switch OFF: AI extraction is blocked | `AUTOMATION_OFF` | `AUTOMATION_OFF` | PASS |
| S25 | Kill switch ON again: saved inquiry processes normally | `PENDING_ARTIST_REVIEW` | `PENDING_ARTIST_REVIEW` | PASS |
| S26 | Price/status keys in model output are discarded; injection flagged | `([], True)` | `([], True)` | PASS |
| S27 | Every blocked action above was written to the audit log | `True` | `True` | PASS |

**27/27 checks passed.** Audit log entries written during the run: 59; distinct blocked-event types: BLOCKED_ALREADY_CONFIRMED, BLOCKED_AUTOMATION_OFF, BLOCKED_NOT_ACCEPTED, BLOCKED_QUOTE_RULES, BLOCKED_SCHEDULE_UNKNOWN, CONFLICT_DETECTED.
