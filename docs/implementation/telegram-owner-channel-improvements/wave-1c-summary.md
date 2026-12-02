# Telegram pass 2, Wave 1c

Implemented on the branch `fix/telegram-pass2-wave-1c` in a separate worktree. The third production report records Wave 1b as verified on `a948e6d`. Wave 1c is at the review gate.

| Finding | Change | Local coverage |
| --- | --- | --- |
| F3b / H3b | A task clarification, completion or failure creates a requester-only notice in the same transaction as the session transition. Telegram delivers each event, with a task reference and an app link. Clarifications accept a Reply to the delivered message or an explicit task reference. The Reply is bound to the question version. | The real worker loop with PostgreSQL, a fake LLM and a mocked Telegram API delivers the question, accepts both answer forms, ignores chatter and update replays, and delivers completed and failed outcomes. Catalog drift and repeated state evaluation are covered. |
| F5 / M5 | An answer is saved, and a wake on a closed DM window completes with `window_closed` before claiming a model step. The owner receives a localized notice. | Closed-window wake makes zero model calls and sends no DM. Repeating the same customer request opens a fresh session and retains the original scoped answer. An actual customer DM also creates a fresh session on a failed thread. |
| F7 / M1 and M4 | Command replies show stored clarification choices and the 30-minute expiry. Alert copy renders known fields only, uses readable names for expired command confirmations and translates stale question states. | Turkish and English clarification tests cover both Reformer choices. Alert coverage checks every Telegram catalog type for raw IDs, codes and states. Approval-expiry and stale question tests check localized copy. |
| F8 | Linking copy points to Workspace → Instagram connection. Settings renders the unlink prompt once and describes App-only as a choice while Telegram is on. Owner-question cards display only known short category labels. | Link copy, Settings dialog and channel preference tests pass. |

## F5 investigation

The pass 2 report records four saved answers and four advances of the fixture conversation's event cursor. Each answer wrote an owner-answer event and queued a wake. The next cursor could create a goal even when the previous session had completed or failed. The coordinator used to claim a model step before checking the messaging window. The send tool was where the window check occurred, and it needed eligible source evidence. The test questions had no source message, so their answers could not supply that evidence. The reported final run consumed eight model steps and eight tool calls, reaching the activation budget without a send. A real owner question can also outlive the customer window, so the new check handles both a waiting goal and a new goal created by an answer event. A fresh customer DM on the failed thread already starts a new session.

## Verification

- The focused backend run passed 211 tests, with six deselected under the baseline failure filters. A final seven-test rerun covered the catalog, Telegram round trips and repeat evaluation, closed and reopened customer windows, and Turkish and English clarification copy.
- The full backend run stopped at `test_dm_customer_checks_availability_and_books_appointment_automatically` after 201 passes and 20 skips, the same calendar failure documented for Wave 1b.
- Baseline runs also reproduced the content scheduling approval mismatch and the three existing owner-question send failures excluded from the focused run. The rewritten reopen test verifies the fresh session, validates the retained answer and completes the mock send through the current approval policy.
- Ruff lint and formatting, mypy and all 29 import contracts passed.
- The frontend suite passed 1,010 tests, including the notification catalog. A focused rerun passed 21 Settings and notification tests.

## Independent review

- A late media event can no longer mask an unconsumed owner answer on a closed DM window.
- A Reply to a task card whose delivery record is still unavailable prompts for the explicit task reference. It cannot become a new command. Replies to recorded cards retain the question-version check.
- Telegram asks owners to repeat the full request with the selected option or answer in Pivoris. WhatsApp points to the app.

A follow-up review found no remaining release blockers. The focused backend rerun passed 174 tests, with the three baseline owner-question send tests deselected.

## Production retest after deployment approval

1. Start a prefixed task that needs clarification. Check the Telegram card, the app link and the answer receipt. Repeat once with Reply and once with `yanıt T-xxxxxxxx: …`. Verify chatter leaves the task waiting, replaying the same update creates no second wake and the task result arrives.
2. Send the Reformer clarification query and confirm the bot lists both choices. Trigger an expiry alert and a stale question reply to verify the localized wording. Open channel settings and the unlink dialog.
3. Answer a fixture question on a closed test conversation. Check the saved answer, the `window_closed` outcome, the owner notice and zero model steps. Send a new inbound DM through an authorized test account and verify a fresh goal.
4. Restore fixtures according to the production report.

## Follow-up

- Production deployment, retest and the D5 cleanup are pending. The operator CLI currently has no targeted failed-session reset or owner-task close command, and the production report records two waiting test tasks. The four uploaded photos still need a disposition.
- The retention job clears agent-step checkpoints and input/output references after the configured agent-input retention window, 30 days by default. It preserves step rows and audit history. The production report records that the source-less fixture answers were ineligible for model evidence and that their domain bodies were redacted. Production retention settings and the stored step references were not inspected in this wave.
- Briefing figures, caption confirmation and routine-info delivery retain their current behavior pending the product decisions in the plan. The linked welcome and help changes remain in Wave 2.
