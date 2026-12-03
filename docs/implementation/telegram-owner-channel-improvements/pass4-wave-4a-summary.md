# Telegram pass 4, Wave 4A review

Work is in the `fix/telegram-pass4` worktree based on `origin/main` at `0eb8029`. Wave 4A is at review with CI acceptance open.

| Item | Change | Verification |
| --- | --- | --- |
| A1 | FFmpeg timeout cleanup uses a platform guard mypy can narrow. The local development guide now includes Linux type-checking. | Reproduced the unused ignore before the fix. Linux and Windows mypy passed for all 489 app source files. The focused video suite passed 13 tests, including a real FFmpeg/FFprobe run and the Windows timeout path. The POSIX resource-limit case was skipped on Windows. |
| A2 | The npm lockfile resolves `cross-spawn` 7.1.2, `minimatch` 11.0.10 and React Router 7.18.7. Removed the stale picomatch exception and refreshed optional dependency metadata for npm 10. | A clean npm install, a clean-install dry run under Node 22/npm 10, the repository audit script and a dependency-tree check passed. The audit reported zero blocking advisories and the tree resolved one version of each updated package. |
| A3 | OpenAPI export now includes both Instagram webhook variants independent of the local provider setting. Refreshed the committed API artifacts. Tests exercise the existing pilot approval policy for calendar mutations, content publication, moderation, owner answers and other DM replies requiring review. Browser fixtures that expect the legacy reply workflow explicitly select it on the demo account. | The new OpenAPI assertion failed before the fix and the three targeted export tests passed after it. All five calendar tests, 19 public/private reply tests, seven targeted owner-task/owner-question cases and seven targeted delegation/DM cases passed. Mobile WebKit passed the focused More-page and approval-sheet checks. The notification component suite passed all 20 tests on a focused rerun. |

Ruff, all 29 import contracts, pip-audit, the 272 strict fake-provider evals, all 69 account-agent journeys, frontend lint, frontend type-checking, i18n and the frontend build also passed locally.

## Open gates

- The local history scan flagged seven `generic-api-key` matches across three existing commits, covering a fake billing module, an invite security test, historical implementation notes and a generated graph. The redacted scan of the current patch found zero matches. The history findings need review before allowing specific fixtures or deciding how to handle any real credentials.
- The first unfiltered backend and three-project browser runs used the initial Wave 4A checkout. They exposed stale approval expectations and browser fixture failures. Focused reruns verify the changes above. A full run of the final revision and the GitHub Actions results are still open.
- The initial account-agent journey run passed 66 of 69. Its failures were an owner answer, destructive moderation and a follow-up DM after a private reply. Each now goes through its required approval, and the full journey rerun passed all 69.
- Browser failures observed in the initial run included the More page loading after the heading assertion, a missing legacy approval fixture, two Scenario A flows timing out, and Scenario B failures involving the seeded controller and an ambiguous `Hata` selector. The More page and the revised approval fixture passed in isolation. Scenario A and the full three-project result still need verification.
- The first frontend run passed 1,005 of 1,010 tests. Several failures timed out under concurrent local suites. The second run passed 1,009 of 1,010 with two workers and a larger test timeout. It started before the notification assertion was adjusted. The affected component suite then passed all 20 tests with the update.
- The focused legacy fixture rerun passed two of nine tests. Failures remained in the Scenario B price reply, injection and timeout cases, all three Scenario E reporting cases, and Scenario G's revoked-token case.
- Browser logs also showed the existing `agent_runs.task` constraint rejecting `narrate_briefing`. The briefing runner used its deterministic fallback. A schema change that enables paid narration is outside the approval-fixture repairs.
- The owner authorized a direct push to `main`. CI, production deployment and live retests remain open at handoff.

## Review and retest

Review the historical scan findings and the rest of the gate evidence before opening Wave 4B. After an approved release, verify navigation through Inbox, Approvals, Content and an agent task page, probe a video upload, and confirm Telegram responds to `/status`.
