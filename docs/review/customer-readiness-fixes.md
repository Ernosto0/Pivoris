# Customer-Readiness Fix Sessions

**Source:** hands-on review of production (`app.pivoris.com`) on 2026-11-30, as `owner@demo.local`, at 390 px and 1440 px, in Turkish. The Gölkent demo workspace was used for most flows; Bombal Bilinyo was looked at read-only.
**Out of scope:** self-service signup (`SIGNUP_ENABLED`), which stays off for the invite-only pilot.
**How to use:** start one coding session per block below and paste its prompt. Sessions are independent unless a block says otherwise; 1 and 2 are the most urgent.

Production facts checked on 2026-12-01 (`GET /api/v1/meta`): `llm_mode: real`, `calendar_providers: []`, `demo_tools_enabled: false`, `instagram_providers: ["meta"]`, `billing_enabled: true`.

| # | Session | Findings | Needs a decision from you | Size |
|---|---|---|---|---|
| 1 | Hide unfinished integrations and developer text | B2 | D1, D2 | S |
| 2 | Notification and activity noise | B5, U8 | none | S |
| 3 | Quick polish batch | P1 to P8 | none | S |
| 4 | Content flow: one-step drafting, image requirement up front | U1, U3 | none | M |
| 5 | AI draft quality | U2 | none | M |
| 6 | Assistant naming and expired conversations | B4, U4 | D3 | M |
| 7 | Owner-facing screens: system health, performance, members | U5, U6, U7 | D4 | M |
| 8 | Demo workspace freshness | B3 | D5 | M |

## Findings

**Blockers**
- **B2.** The Instagram bağlantısı page shows developer setup text to customers: "….env dosyasında CALENDAR_ENABLED_PROVIDERS=google,mock ve GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET…" (`calendar.googleConfigHint`). Production has no calendar provider, so the "Google Takvim'i bağla" button there is disabled. Today (`AppointmentsCard`) and the Asistan page (`CalendarPanel`) still invite the owner to connect, which leads to that dead end. Telegram shows a "Yapılandırılmadı" badge next to an active "Telegram'ı bağla" button. The briefing settings promise delivery by "Telegram, WhatsApp".
- **B3.** The demo workspace looks abandoned:
  - every conversation is from 23 Oct and marked "Süre doldu";
  - Today shows zeros and "Bugün henüz bir şey olmadı";
  - the assistant card says "Aktif değil · Önceki otomasyon".
- **B4.** Two assistant systems are shown to the owner with internal names: "Hesap asistanı" and "Önceki otomasyon" / "Önceki konu otomasyonu". The Asistan page says "Hesap asistanı kontrolde değil. Önceki otomasyon ayarlarınız geçerli." An owner cannot tell what answers their DMs.
- **B5.** The bell shows 9+ for one notification per evening that says "Bugün yeni bir müşteri mesajı gelmedi." The morning briefing already skips quiet nights; the evening report does not.

**Should fix**
- **U1.** Drafting is two steps. You type a brief in the Content composer and press "Taslak iste". A sheet then opens with the same fields and a second "Taslağı hazırla" button.
- **U2.** With the real LLM, the brief "Cumartesi sabahı ücretsiz deneme pilates dersi duyurusu" produced this caption:

  "Reformer Pilates'i yakından tanımak ister misiniz? İlk deneme seansı ücretsiz, rezervasyon gerekir. Rezervasyon için Tercih ettiğiniz günü bize arayarak veya DM ile iletin; deneme seansları için rezervasyon gerekir."

  It ignores "Cumartesi sabahı" and repeats "rezervasyon gerekir". It also capitalizes "Tercih" mid-sentence, because a full-sentence fact (`facts_golkent_fitness.yaml:55`) was placed inside another sentence.
- **U3.** "Zamanla" opens the confirm sheet even though the post has no image, and the sheet shows "Görsel yok". The owner only sees "Önce şunları düzeltin: Bir görsel ekleyin" after pressing "Onayla ve zamanla", which returns a 422 from `/submit`.
- **U4.** A conversation whose 24-hour window has closed shows "Asistan yürütüyor" next to "Yanıt süresi doldu". It still offers "Yanıt öner" and "Kendi yanıtını yaz".
- **U5.** Sistem durumu is visible to owners and managers. It shows operator data: system-wide invalid-signature webhook counts, AI input/output units, "Tahmini maliyet: Fiyat tablosu yok", and the daily call limit.
- **U6.** Instagram Performansı on a newly connected account shows "Eksik geçmiş: 7 günün 0 günü mevcut; önceki dönemde 7 günün 0 günü mevcut…" above a flat zero chart, with "Kullanılamıyor" in every tile.
- **U7.** Üyeler shows a role dropdown and "Üyeyi çıkar" on the owner's own row.
- **U8.** Etkinlik (activity feed) is mostly one "Günlük rapor oluşturuldu" entry per day.

**Polish**
- **P1.** The tour progress reads "1 of 4" in English in the Turkish UI. driver.js's default `progressText` is not translated (`useTour.ts:50`).
- **P2.** Typo "Asistanından iste" (`tr/common.json:1084`). It should read "Asistanınızdan isteyin".
- **P3.** The draft page back link shows two arrows, "‹ ← İçerik". The `content.back` string contains "←" and the link also renders a chevron.
- **P4.** In the Content composer at 390 px, "Şablondan yeni" runs past the card's right edge, and a stray "·" appears before "Yayın hesabı".
- **P5.** The workspace picker header wraps badly on phones: the logo sits on one row, the language toggle and "Çıkış yap" on the next.
- **P6.** The "Yeni misiniz? Turu başlat" card on Today squeezes its text into a narrow column on phones.
- **P7.** The Bildirimler breadcrumb says "Daha fazla". `shellContext` in `navigation.ts` has no label for `more/notifications`.
- **P8.** The wizard step heading ("İşletmeniz") gets programmatic focus, and its focus ring makes it look like a text input.

## Decisions needed before the sessions that use them

- **D1 (session 1). Google Calendar.**
  - **Recommended:** hide every calendar entry point while `calendar_providers` is empty.
  - **Alternative:** set up a Google OAuth client now. The calendar scope needs Google verification, which can take weeks.
- **D2 (session 1). Telegram. Decided 2026-12-01: configure it.** Bot `@PivorisAsistanBot` was created. `TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_USERNAME` and `TELEGRAM_WEBHOOK_SECRET` are set on the Railway `api` and `worker` services, and the webhook is registered at `https://app.pivoris.com/api/v1/webhooks/telegram`. Session 1 still hides the Telegram card for self-hosted installs where the server reports Telegram as unconfigured.
- **D3 (session 6). Assistant naming.**
  - **Recommended:** copy-only. Present one assistant with two modes:
    - "Konu bazlı yanıtlar" (per-topic replies; the legacy automation);
    - "Hesap asistanı" (account assistant; the Phase 7.5 agent).
  - **Alternative:** move every workspace to the account agent and remove the legacy mode from the UI. That is a product and architecture change, so it would need its own ADR.
- **D4 (session 7). Sistem durumu.**
  - **Recommended:** keep a short customer version, covering connection health, failed posts or replies, and queued work. Move the operator numbers (webhooks, signatures, AI units and cost, call limit) out of the customer UI, into the operator CLI or an operator-only view.
  - **Alternative:** remove the page from the More menu entirely and keep only the connection card.
- **D5 (session 8). Demo workspaces in production.** `seed` refuses to run in production (`demo/seed.py:184`), and `POST /dev/workspaces/{ws}/reset` needs `DEMO_TOOLS_ENABLED`, which is off. Options:
  - **(a) Recommended:** an operator CLI command that resets one named demo workspace in production, run before each demo.
  - **(b)** a nightly job that resets demo workspaces automatically.
  - **(c)** remove the demo workspaces from production and demo from a local or staging instance.

**Rules for every session:**
- Read `CLAUDE.md` and `docs/invariants.md` first.
- Railway deploys `main`, so nothing reaches `main` before the backend and frontend checks pass.
- Other sessions may share the working tree. Do not `git stash`; do not reset or discard files you did not change.
- Keep `tr` and `en` i18n keys in sync and run `npm run i18n:check`. If a contract changes (endpoint, notification type, env var, job), update the matching doc in the same change.
- Take before and after screenshots at 390 px and 1440 px. Render with mocked `**/api/v1/**` responses; see the visual-check note in `docs/operations/local-development.md` or the existing scripts in `frontend/scripts/`.
- When you finish, add a status line (date, commit, what is done, what is left) under the session's heading in this file.

---

## Session 1. Hide unfinished integrations and developer text

**Status (2026-12-02):** Done in `0686724` — kept Calendar & Telegram cards visible, removed `.env` setup hint, disabled Telegram connect when unconfigured, and built `BriefingSettings` channel copy dynamically; nothing left.

**Covers:** B2. **Apply D1 first** (default: hide Google Calendar). D2 is done: Telegram is configured in production; the hide logic below is for installs without it.

```text
Goal: a customer never sees setup instructions or a connect button for an integration production cannot provide.

Read first:
- docs/review/customer-readiness-fixes.md, finding B2 and decisions D1, D2.
- frontend/src/features/settings/Connections.tsx (calendar section ~line 180-343), Channels.tsx, BriefingSettings.tsx.
- frontend/src/features/home/AppointmentsCard.tsx, frontend/src/features/agent/SidePanels.tsx (CalendarPanel ~line 129).
- backend/app/api/router.py (/meta: calendar_providers), backend/app/api/v1/channels_router.py and core/config.py (telegram_configured).

Steps:
1. Delete the `calendar.googleConfigHint` key (tr and en) and its use in Connections.tsx. Developer setup belongs in docs/operations/environment-variables.md; check it is documented there.
2. When /meta returns no usable calendar provider for this workspace (no google, and mock not allowed), hide:
   - the calendar section on Connections;
   - AppointmentsCard's unconnected state on Today;
   - CalendarPanel on the Asistan page.
   Keep everything visible when a provider is available, and for a workspace that already has a calendar connection.
3. Telegram: when the server reports Telegram as unconfigured, hide the Telegram card and its connect button. Check every place that offers Telegram as a channel (Channels.tsx, the notification-channel selector, BriefingSettings copy).
4. BriefingSettings copy ("Telegram, WhatsApp ve uygulama içinden"): build the list from the channels that are actually available. If only in-app is available, say so.
5. Tests: update connections.test.tsx, channels.test.tsx, home.test.tsx and the agent panel tests. Cover both a meta with no providers and a meta with providers.

Done when:
- with production-like meta (calendar_providers: [], Telegram unconfigured), no calendar or Telegram connect UI and no env var names appear anywhere in the app;
- with providers configured, the UI is unchanged;
- checks are green and screenshots are attached.
```

---

## Session 2. Notification and activity noise

**Status (2026-12-02):** Done in `bb2b424` — suppressed quiet-day evening reports (`Report.is_quiet`), marked `report.generated` as `routine=True`, and moved routine rows to `Sistem` / `Teknik kayıtlar`; nothing left.

**Covers:** B5, U8.

```text
Goal: the bell and the activity feed only show things the owner should look at.

Read first:
- backend/app/reporting/jobs.py: generate_daily_report ~line 78-139 (evening), generate_morning_briefing ~line 142 (which already skips `facts.is_quiet`).
- backend/app/reporting/service.py (announce_daily_report, generate_daily_report notify flag).
- backend/app/core/narrator.py ~line 461-520 (evening narration).
- backend/app/activity/ (groups.py, labels.py ~line 220 and 317 for daily_report), frontend/src/features/activity/ActivityFeed.tsx.
- docs for notifications and reporting under docs/ (find the doc that defines DAILY_REPORT notifications and update it).

Steps:
1. Evening report: still generate and store the report every day, but do not create the notification on a quiet day. Define quiet the same way as the morning `is_quiet`: 0 inbound, 0 replies sent, 0 published, 0 pending approvals, 0 posts scheduled in the next 24 h. Put the definition in one place; do not copy it.
2. Delivery through Telegram or WhatsApp follows the notification, so it is skipped on quiet days too. Confirm this in code.
3. Activity feed: show "Günlük rapor oluşturuldu" only in the "Sistem" group / "Teknik kayıtlar" view, not in the default "Tümü" view and not in the "Önemli olay" count. Every audit row is still kept; this changes what is shown, not what is stored.
4. Tests: backend tests for a quiet day (report stored, no notification) and a busy day (notification sent); a frontend test that the default activity view hides daily-report rows.
5. Update the reporting/notification doc for the quiet-day rule.

Done when: a quiet seeded day creates a report but no notification; the default activity view of the demo workspace shows no daily-report rows; checks are green.
```

---

## Session 3. Quick polish batch

**Status (2026-12-02):** Done in `c019080` — completed P1–P8 (tour progress i18n, `"Asistanınızdan isteyin"`, back arrow, mobile wrap/stack polish, breadcrumb, wizard focus outline); nothing left.

**Covers:** P1 to P8, plus the "Asistanından iste" typo (P2).

```text
Goal: fix eight small UI problems found on 2026-11-30. Each one is a small change.

Read first: docs/review/customer-readiness-fixes.md, findings P1 to P8. Known CSS gotcha: `.an-card` is unlayered, so utility classes such as p-0 on Card are ignored.

Steps:
1. P1 frontend/src/components/tour/useTour.ts: set driver.js `progressText` from a new i18n key `tour.progress` ("{{current}} / {{total}}" in tr, "{{current}} of {{total}}" in en). driver.js uses its own `{{current}}` and `{{total}}` tokens, so make sure i18next does not interpolate them first; for example, pass them through as values.
2. P2 tr/common.json:1084 `requestTitle`: "Asistanınızdan isteyin". Search the tr files for other "Asistanından" occurrences.
3. P3 content.back (tr and en): drop the "←" because the link already renders a chevron. Grep for other strings that start with "←" and are rendered next to an icon.
4. P4 ContentComposer.tsx: at 360 px and 390 px the action row ("Taslak iste", "Boş taslak", "Şablondan yeni") must wrap or stack inside the card. Remove the leading "·" separator when it starts a line; render separators only between items.
5. P5 WorkspacePickerPage.tsx: on phones, put the logo, language toggle and "Çıkış yap" on one row, or move the toggle under the title. Nothing should wrap onto a second header row at 360 px.
6. P6 HomeWelcomePrompt.tsx: below the sm breakpoint, stack the text above the buttons so the text uses the full card width.
7. P7 frontend/src/app/layout/navigation.ts shellContext(): give `more/notifications` the label `more.notifications`. Add a navigation.test.tsx case for it.
8. P8 CreateWorkspaceWizard.tsx: keep moving focus to the step heading for screen readers, but do not draw the input-like ring on it. Use `focus:outline-none` on a tabIndex=-1 heading, or a visually subtle focus style. Keep it accessible: run axe on the wizard.

Done when: before and after screenshots at 360, 390 and 1440 px show all eight fixed; frontend checks (lint, typecheck, test, i18n:check) are green.
```

---

## Session 4. Content flow: one-step drafting, image requirement up front

**Status (2026-12-02):** Done in `62f7c82` — added `prepublish.ts` (`needsMedia`, `prepublishProblems`), one-step brief drafting, `"Görsel gerekli"` badges, and media-first `ContentDetailPage` layout; nothing left.

**Covers:** U1, U3.

```text
Goal: asking for a draft takes one action, and an owner can't reach the final confirm on a post that can't be published.

Read first:
- frontend/src/features/content/ContentComposer.tsx, GenerateSheet.tsx, ContentPage.tsx, ContentDetailPage.tsx, ScheduleSheet.tsx, ContentEditor.tsx.
- The pre-publish check ("Yayın öncesi kontrol") client code and the backend check behind `/content-items/{id}/submit` (it returned 422 "Bir görsel ekleyin").
- docs/ui (or the content UX doc) for the draft and schedule flow; update it with the change.

Steps:
1. U1: when the inline composer already has a brief and a format, "Taslak iste" starts generation straight away and shows progress inline. When it finishes, open the draft (or show "Taslak hazır · Taslağı aç"). Keep GenerateSheet only for the empty-composer entry points ("Üret" on Today, "Asistanla başlayın"), and for adding the optional note. Do not change the backend generate endpoint.
2. Show generation progress and a clear error state. Generation took tens of seconds in production, so the owner must see that it is still running.
3. U3: run the same pre-publish check before the schedule sheet opens. If it fails, do not open the sheet. Show the problems inline next to "Zamanla", each with its fix action ("Görsel seç" or "Şablondan görsel oluştur"). The backend 422 stays the final authority; the client only shows it earlier.
4. In the draft list and detail, a post with no image should look incomplete ("Görsel gerekli"), not ready.
5. Tests: flows.test.tsx and content.test.tsx for one-step generation, a schedule attempt without an image, and schedule with an image (the sheet opens).

Done when: in the mocked app, typing a brief and pressing "Taslak iste" produces a draft with no second form; "Zamanla" on an image-less post shows the image requirement without opening the confirm sheet; checks are green.
```

---

## Session 5. AI draft quality

**Status (2026-12-02):** Done in `0ca8ac0` — added `DraftFact.shape`, `draft_content` `v3.md` prompt, duplicate-placeholder & mid-sentence validation, and `brief_and_shape.yaml` evals (real OpenAI eval improved 15/30 -> 21/30, 0 sentence-fact embedding failures); nothing left.

**Covers:** U2. Production runs the real LLM (`llm_mode: real`).

```text
Goal: drafts follow the owner's brief and read like natural Turkish, still using only verified facts through placeholders.

Read first:
- docs/invariants.md (INV-02, INV-04), docs/architecture/agent-runtime.md §5.
- backend/app/ai/tasks/draft_content.py (build_messages, post_validate) and its system prompt; the draft_content evals under backend/evals/ and their tests (backend/tests/unit/evals/test_draft_content_evals.py, backend/tests/unit/ai/test_draft_content_task.py).
- backend/app/knowledge/render.py (how {{fact:key}} placeholders are rendered).
- backend/app/demo/data/facts_golkent_fitness.yaml lines ~45-60 (sentence-style facts: promotion and booking).

Background: the brief "Cumartesi sabahı ücretsiz deneme pilates dersi duyurusu" produced a caption that ignores Saturday morning and repeats "rezervasyon gerekir". It also reads "Rezervasyon için Tercih ettiğiniz günü…", because the model put a full-sentence fact placeholder in the middle of its own sentence.

Steps:
1. Reproduce: find the AI run for that draft (content item 22c09d2f-d690-46a4-8afb-b7623795bb4d in the Gölkent demo workspace). Ask me before reading production data; use the app API or the operator CLI over SSH, never a direct DB connection. Otherwise, reproduce locally with the same facts and the real provider, with my OK for the API cost.
2. Give the model each fact's shape. Add a field to DraftFact: `sentence` for values that are a complete sentence, `value` for short values such as prices and hours. Add a prompt rule: a `sentence` fact stands alone as its own sentence and is never embedded in another sentence. Also: use each fact at most once, and do not restate a fact's content in your own words.
3. Prompt rule: specifics in the owner's objective (day, time of day, audience, offer) must appear in the caption unless they contradict a verified fact. If they contradict one, the draft follows the fact and the model flags the conflict in visual_notes. It must not invent a price or time (INV-02).
4. post_validate: reject (so the runner retries) a template where the same fact key appears twice, or where a sentence-fact placeholder directly follows a lowercase word or a preposition.
5. Bump prompt_version. Add eval cases:
   - the Saturday-morning brief, checking that "Cumartesi" or "cumartesi" appears;
   - no duplicate fact use;
   - no mid-sentence sentence-fact;
   - one English case.
   Run the draft_content evals against the real provider once, with my OK for the cost, and report the before and after scores.
6. Update the fake implementation only if the new DraftFact field needs it to keep CI and the demo offline.

Done when: the new evals pass on the real provider, existing evals do not regress, the claim validator still blocks unverified values, and checks are green.
```

---

## Session 6. Assistant naming and expired conversations

**Status (2026-12-02):** Done in `54fcdcf` — unified assistant mode labels (`"Konu bazlı yanıtlar"` / `"Topic-based replies"`), fixed Today's legacy status pill, and hid reply actions on closed 24h windows; nothing left.

**Covers:** B4, U4. **Apply D3 first** (default: copy-only).

```text
Goal: an owner can tell in one glance who answers their messages, and an expired conversation does not offer actions that cannot work.

Read first:
- docs/invariants.md (Phase 7.5 account agent vs legacy bounded tasks), the ADR that introduced the account agent, and docs/ui copy guidelines.
- frontend/src/i18n/locales/{tr,en}/agent.json (keys with "legacy": ~lines 16, 62, 130, 147, 153, 179, 275), tr/common.json:133, tr/testChat.json:14 ("Standart Asistan").
- frontend/src/features/agent/OverviewPanel.tsx, frontend/src/features/home/AssistantPanel.tsx.
- frontend/src/features/inbox/ConversationPage.tsx, ReplyComposer.tsx, inbox.json keys `suggest`, `closed`, and MESSAGING_WINDOW_CLOSED.

Steps:
1. B4, copy only, with no behaviour change:
   - pick one name for the assistant;
   - present the two modes as "Konu bazlı yanıtlar" (legacy) and "Hesap asistanı" (account agent), each with a one-line plain description of what it does;
   - never show "Önceki"/"Legacy" to the owner;
   - replace "Hesap asistanı kontrolde değil. Önceki otomasyon ayarlarınız geçerli." with a sentence that says what is happening now, e.g. "Yanıtlar konu bazlı kurallarla hazırlanıyor. Hesap asistanını açarak…";
   - align "Standart Asistan" in testChat.json with the same names.
   Show me the proposed tr and en strings before applying them.
2. On Today's AssistantPanel, "Aktif değil" next to the mode is confusing. Show one status: Active, Paused, or Rules-only.
3. U4: when the Instagram 24-hour window is closed:
   - hide or disable "Yanıt öner" and "Kendi yanıtını yaz", with the existing explanation as the reason;
   - replace "Asistan yürütüyor" with a status that matches, e.g. "Müşterinin yeniden yazması bekleniyor".
   Do not change the server-side window check.
4. Tests: agent and home tests for the new strings; conversation tests for a closed window (no reply actions) and an open window (unchanged).

Done when: no owner-visible string says "Önceki otomasyon"; a closed-window conversation offers no reply actions; screenshots are attached and checks are green.
```

---

## Session 7. Owner-facing screens: system health, performance, members

**Status (2026-12-02):** Done in `735ea1c` — simplified customer `SystemHealth` and moved operator metrics to `python -m app.cli system-health --slug <slug>`, added empty performance state, and locked own role/remove controls in `Members`; nothing left.

**Covers:** U5, U6, U7. **Apply D4 first.**

```text
Goal: owners see plain status, not operator metrics, and empty states explain themselves.

Read first:
- frontend/src/features/settings/SystemHealth.tsx and systemHealth.test.tsx, the system-health endpoint in backend/app (router plus schema), frontend/src/app/layout/navigation.ts:50.
- frontend/src/features/home/InsightsPerformanceCard.tsx and tr/en common.json key `partial` (~line 192).
- frontend/src/features/settings/Members.tsx and members.test.tsx, plus the backend member-role and removal endpoints (check how last-owner and self-removal are guarded).

Steps:
1. U5 (with D4 default):
   - the customer page keeps Instagram connection status, recent failed sends or posts with their fix links, and queued work in plain words;
   - remove from the customer UI: webhook received/ignored/failed counts, system-wide invalid signatures, AI input/output units, estimated cost, the "Fiyat tablosu yok" text and the daily call limit;
   - if the API response shrinks, update the schema, openapi.json and gen:api, plus the API doc;
   - keep the operator view of these numbers available through the operator CLI. Ask me before adding a new operator role.
2. U6: when insights history is incomplete, replace the "Eksik geçmiş: X günün Y günü…" text and the flat zero chart with a single empty state. Example: "Instagram verileri toplanıyor. İlk 7 günlük özet {{date}} tarihinde hazır olur." Show tiles and the chart only when the data exists. Keep "Kullanılamıyor" only for metrics Instagram does not provide for this account type.
3. U7: on the current user's own row, show the role as text and no "Üyeyi çıkar". Put leaving the workspace in a separate, clearly labelled action if the backend supports it. Check that the backend already refuses removing or demoting the last owner, and add a test if not.
4. Tests for each change.

Done when: the owner's Sistem durumu shows no operator numbers; a new account's performance card shows one clear "collecting data" state; the owner cannot remove or demote themselves from the UI; checks are green.
```

---

## Session 8. Demo workspace freshness

**Status (2026-12-02):** Done in `93f44ca` — added `python -m app.cli demo-reset --slug <slug>`, enriched demo history with recent open-window conversations, a scheduled post (+2d), and active agent state, and updated `pilot-onboarding-checklist.md`; left: operator runs `demo-reset --slug golkent-fitness` via SSH on production.

**Covers:** B3. **Apply D5 first** (default: an operator CLI reset).

```text
Goal: the demo workspaces in production look alive whenever we show them: recent conversations inside the 24-hour window, an active assistant, a few items waiting.

Read first:
- backend/app/demo/reset.py (reset_workspace: new id, same slug, yesterday's history), demo/seed.py (production guard ~line 184), demo/history_seed.py, demo/dev_router.py ~line 352, backend/app/cli.py (seed command ~line 429).
- docs/invariants.md (is_simulated, workspace isolation), docs/operations/ (the pilot runbook and the CLI reference).

Steps:
1. Add an operator CLI command, e.g. `python -m app.cli demo-reset --slug <slug>`:
   - it calls demo.reset.reset_workspace;
   - it refuses any workspace that is not `is_demo` (reset_workspace already does this);
   - it works in production without enabling DEMO_TOOLS_ENABLED or the seed.
   The reset gives the workspace a new id, so print the new id and URL.
2. Make the history seed produce a demo that looks alive at reset time:
   - 2-3 conversations from the last few hours (window open), one waiting for approval;
   - one scheduled post in the next days;
   - the assistant in its active mode.
   Everything stays is_simulated.
3. Add the command to the operator runbook: when to run it and that open browser tabs on the old id will 404.
4. Tests: the CLI refuses a non-demo workspace; after a reset, the workspace has at least one conversation inside the window.
5. Do not run it in production yourself. Tell me the exact SSH command (see docs/operations for the operator CLI over SSH) and I will run it or approve it.

Done when: the command exists, is tested and documented, and a reset demo workspace shows recent, answerable conversations on Today and in the Inbox.
```
