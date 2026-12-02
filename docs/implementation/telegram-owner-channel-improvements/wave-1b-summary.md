# Telegram pass 2, Wave 1b

Implemented on branch `fix/telegram-pass2` from `origin/main` at `b77e358`. The full backend gate is blocked by a baseline calendar test. Production acceptance is pending.

| Finding | Change | Local evidence |
| --- | --- | --- |
| F1 / H1 | Business errors return HTTP 200 and leave a processed ledger row. Unexpected handler failures receive one retry. The dispatcher rolls back handler work under the ledger row lock and sends Telegram replies after commit. | Real staff permission rejection, all five mapped error cases through the webhook, callback acknowledgement, persistent failure and successful retry. |
| F2 / H2 | A reply to the card or an answer prefix selects the question. Short or courtesy-only answers suppress the save-as-fact offer. | Chatter leaves one or two questions pending, with no answer or agent wake. Card reply and both forms of the answer prefix work. Turkish and English card hints include the reference. |
| F3a / H3a | An active agent receives only explicit task prefixes. Empty task bodies receive a usage hint. | Table-driven routing cases, command routing for the summer pricing question, empty-prefix handling, and attachment handling for explicit tasks. |
| F4 / M0 | Approval links select the approval. Question links carry its account for multi-account workspaces. Alert targets follow the in-app notification rules. | The delivery tests check workspace URLs across the Telegram catalog and assert the exact approval and question links. The paths are registered in the frontend router. |
| F6 / M2–M3 | Stale approval callbacks explain the state and clear the buttons. Edited Telegram messages enter the ledger as ignored. | Edited and cancelled approvals, an in-app rejection, forged tokens, and edits after command delivery. |

## Verification

Ruff lint and format and mypy passed. The final focused Telegram and media suite passed all 230 tests. A full backend run with a UTC PostgreSQL session stopped at `test_dm_customer_checks_availability_and_books_appointment_automatically` after 201 passes and 20 skips. The test expected one calendar appointment and found none. The same assertion failed on clean `b77e358` using the same test settings. Some regression tests were added after implementation began. Frontend files were outside this wave's changes.

## Independent review follow-up

- Telegram downloads and image storage now run between database transactions. The dispatcher rechecks the link and update ledger afterward, then commits the asset, pending media and update outcome together. A staged object is discarded when another delivery has already handled the update. If the database reports an uncertain commit outcome, cleanup first checks for the committed asset.
- Explicit question answers are recognized before report shortcuts. An empty answer shows usage without closing the question.
- Approval decision errors reach the dispatcher so the error response and token rollback stay consistent. The local polling harness retries before acknowledging the failed update.
- The new photo retry test failed before the fix and passed afterward. The final tests cover a concurrent duplicate, out-of-transaction storage, and the shared image-upload path.

Clean origin/main also reproduces the calendar failure. The agent and thread are waiting for approval, although the test expects a scheduled appointment. The calendar policy classifies booking as approval-required. The release gate remains open, and remote main stayed at b77e358.

## Production retest after deployment approval

1. With the linked test user temporarily set to staff, send an explicit answer to a pending fixture question. Check the localized refusal, unchanged question and immediate handling of the following message. Restore the role.
2. With one and then two pending fixture questions, send greetings and thanks. Verify that the questions stay pending and no agent wake is queued. Answer deliberately through the card or an explicit reference.
3. Ask the summer membership price. Confirm ordinary command routing. Try a prefixed task and an empty prefix.
4. Open the approval and question cards in the app. Cancel or decide an approval in the app, then tap its old button in Telegram and check that both buttons disappear.
5. Edit a previously delivered command. Confirm there is no second command or reply. Restore the test state using the pass 2 report's cleanup ledger.

Proactive cleanup of old cards was optional and is deferred. Whether one blocked update affects other chats on the shared production bot remains unverified. Wave 1c and the production operator cleanup follow the review stop. The Wave 2 help command should document the task prefixes.
