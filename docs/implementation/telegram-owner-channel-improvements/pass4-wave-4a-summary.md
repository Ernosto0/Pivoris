# Telegram pass 4, Wave 4A review

The first Wave 4A fixes landed on `main` in `4767b26`. The follow-up is in the `fix/telegram-pass4` worktree and CI acceptance is open.

| Item | Change | Verification |
| --- | --- | --- |
| A1 | FFmpeg timeout cleanup uses a platform guard mypy can narrow. The local development guide now includes Linux type-checking. | Reproduced the unused ignore before the fix. Linux and Windows mypy passed for all 489 app source files. The focused video suite passed 13 tests, including a real FFmpeg/FFprobe run and the Windows timeout path. The POSIX resource-limit case was skipped on Windows. |
| A2 | The npm lockfile resolves `cross-spawn` 7.1.2, `minimatch` 11.0.10 and React Router 7.18.7. Removed the stale picomatch exception and refreshed optional dependency metadata for npm 10. | A clean npm install, a clean-install dry run under Node 22/npm 10, the repository audit script and a dependency-tree check passed. The audit reported zero blocking advisories and the tree resolved one version of each updated package. |
| A3 | OpenAPI export now includes both Instagram webhook variants independent of the local provider setting. Refreshed the committed API artifacts. Tests exercise the existing pilot approval policy for calendar mutations, content publication, moderation, owner answers and other DM replies requiring review. Browser fixtures that expect the legacy reply workflow explicitly select it on the demo account. | The new OpenAPI assertion failed before the fix and the three targeted export tests passed after it. All five calendar tests, 19 public/private reply tests, seven targeted owner-task/owner-question cases and seven targeted delegation/DM cases passed. Mobile WebKit passed the focused More-page and approval-sheet checks. The notification component suite passed all 20 tests on a focused rerun. |

Ruff, all 29 import contracts, pip-audit, the 272 strict fake-provider evals, all 69 account-agent journeys, frontend lint, frontend type-checking, i18n and the frontend build also passed locally.

## CI follow-up

The CI run for `4767b26` passed Linux mypy, both dependency audits, the import contracts and the security job. The backend suite reported 49 failures, 6,558 passes and 20 skips. The frontend suite reported one failure in the video thumbnail test and 1,009 passes. The workflow skipped Playwright after the two suite failures. [GitHub Actions run](https://github.com/Ernosto0/Pivoris/actions/runs/47209358040)

| Failure group | Cause and repair |
| --- | --- |
| Agent publication, owner answers, reply quota and privacy races | Fixtures still expected automatic dispatch for cases that now require pilot approval. They now provide a real approval and exercise the original dispatch, revocation, accounting or reconciliation assertion. |
| Comments and voice | The automatic-path tests now use a basic public reply or a basic private-reply request. The voice fixture uses the same language as the scripted response since the transcript now informs reply language. |
| Owner-channel and API fixtures | Telegram tests send explicit question and task prefixes and commit the link before photo download. WhatsApp fixtures supply the morning briefing counts. API, packaging and retention assertions reflect their current contracts. |
| Video thumbnail and browser fixtures | The component test serves bytes and isolates its object-URL stub. Browser fixtures configure manual approval for the tested legacy topics, measure the report's change from the seeded baseline, and use touch navigation on mobile with a keyboard check of the report return link. Python job helpers use UTF-8 on Windows. |

The focused backend reruns covered all 49 failures from GitHub Actions. The initial rerun cleared 42 and the follow-up cleared the other seven. Both mypy platforms passed for 489 source files. Ruff and all 29 import contracts passed. The frontend rerun passed all 1,010 assertions. The dependency audits passed, the 272 strict fake-provider evals and 69 account-agent journeys passed, lint and type checks passed, and the frontend built successfully. OpenAPI export and TypeScript client regeneration matched the committed artifacts. Mobile WebKit passed the five onboarding scenarios, four reply scenarios, three report scenarios and two reconnect scenarios in focused runs.

The broader local runs exposed additional failures. The voice fixture now schedules transcription before the scripted reply and passed 15 cases over five repetitions. A test edit had applied approval to a negative owner-answer case. The original assertion was restored and the three related cases passed. The browser specs now allow time for the tested pages to load and locate the specific content item alongside the seeded posts. The fact-change hold, scheduling, immediate publication and schedule invalidation scenarios passed focused WebKit reruns. The price-approval flow also passed in both Chromium projects. The later WebKit rerun passed the staff price proposal, command approval, daily report and transient publish retry cases. The staff story approval reached the timeout when the test drove two UI sign-ins. The revised fixture creates a separate owner session through the API and keeps the browser approval and scheduled-state assertions. The revised scenario passed in mobile WebKit.

The [CI run for `5a21500`](https://github.com/Ernosto0/Pivoris/actions/runs/47404257150) passed the backend, frontend and security jobs. Playwright reported 161 passes, 19 failures and 3 skips. All 19 failures were desktop accessibility checks with one violation, `label-content-name-mismatch`: the sidebar brand link was labelled with the product name alone while it showed the workspace name. The monogram now carries the product name and the link takes its name from its content. A new layout test failed before the change and passed after it. Locally, frontend lint, type-checking, i18n, all 1,011 unit tests and the 22 `desktop-chromium` accessibility checks (production build, fresh database) passed.

## Remaining acceptance

- A CI run that is green on every job is required for the final revision.
- GitHub's passing Gitleaks step scanned the one pushed commit. The separate local full-history scan reported seven generic matches in a development-only billing fixture, an invite test, implementation notes and generated documentation. The redacted scan of the follow-up patch found no matches. The full-history review remains open.
- The briefing job reaches the deterministic fallback because the existing `agent_runs.task` constraint rejects `narrate_briefing`. Enabling model narration would change provider usage. The change remains an owner decision.

## Production retest

After approval and deployment, verify navigation through Inbox, Approvals, Content and an agent task page. Probe an uploaded video and confirm Telegram responds to `/status`.
