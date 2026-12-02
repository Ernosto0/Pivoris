# Telegram owner channel, Wave 1: summary

**Plan:** `plan.md` in this folder of the main working tree (it is untracked there and not part of this branch) §2 (S1 photo flow, S2 quiet hours, S3 command confirmations). **Branch:** `feat/telegram-owner-channel-w1` (worktree `agentnest-tg-w1`, from `main` at `62f7c82`). **Status:** implemented and tested locally; **not pushed, not deployed**. Stopped for review per the plan (a push to `main` auto-deploys).

## Decisions adopted (plan §0 recommendations)

- **D1:** overnight approvals and owner questions are *held until 08:00* (job `run_at`, no schema change); the 2-hour-expiry bypass stays; every other skipped type goes into one morning digest.
- **D4:** the photo flow uses buttons instead of free-text interpretation.
- D2 (per-workspace quiet hours) and D3 (decide command confirmations in chat) are not in Wave 1 and were not touched.

## Changes

### S1 photo flow (B1, B2, B5)

- `app/integrations/channels/telegram/photo_flow.py` (new). A photo, with or without caption, is stored as a `telegram_pending_media` row and answered with `Story olarak planla / Post oluştur / İptal`, then time buttons `Bugün 19:00 / Yarın 10:00 / Yarın 19:00` (a slot under 15 minutes away in the workspace timezone is hidden). Callback data is `pmd:<row id>:<code>`.
- The row id is the single-use reference. It is bound to the linked owner and workspace by the lookup (another user's or workspace's reference is simply not found), expires after one hour (was 15 minutes), and is deleted when the owner submits or cancels (replay → "zaten kullanıldı"). A new photo replaces the old row.
- **B1:** the draft is created and submitted only on a time tap, with `submit(self_approve=False)`. The reply says "onayınıza gönderildi" only after a pending approval exists. `CONTENT_VALIDATION_FAILED` is reported with the already-localized issues (nothing published, photo kept, another time can be chosen); no connected account is reported too. The bare `except Exception` is gone. A story is created **without** the caption (and the owner is told); a post carries it, so a time or price in it is refused as unverified. A post needs a caption: without one the owner is told to resend with one or use story (the content validator requires it).
- **B2:** the pending photo is no longer popped by every text message (`handlers.handle_linked_message` used to). It is consumed only by a button, a typed reply to the prompt that states both a type and a time, or an owner agent task whose text points at the photo ("bu fotoğraf…"). Routing of every other message is unchanged while a photo waits: a plain answer to a pending owner question still reaches it, and "yarınki story'yi 19:00'a taşı" or "story'yi iptal et" still reach the command interpreter. Only a message that points at the photo itself ("bu story…", "bu foto…", "this photo…") and is not a reply gets the buttons again.
- **B5:** no invariant id is shown to the owner. INV-04 holds: nothing publishes without the approval card (tests assert no `publish_content` job exists after submit).
- Migration `0105`: `telegram_pending_media.caption`. Dispatcher routes the `pmd:` prefix.

### S2 quiet hours (B3)

- `delivery_policy`: `quiet_hours_end()` (local wall-clock 08:00, DST-safe), `DeliveryDecision.deliver_at/digest_at`. For **Telegram only**, `approval.requested` and `owner_question.requested` inside quiet hours are `pending` with `run_at` = end of the window.
- `delivery_ledger`/`jobs`: the delivery job is enqueued with `run_at`; skipped Telegram rows enqueue one `send_quiet_hours_digest` job per recipient and local morning. The job (database only) promotes the oldest held row to a *carrier* with `delivery_metadata.digest`, stamps every held row `digested_at`, and enqueues an ordinary delivery job, so the digest uses the existing ledger fence (ambiguous send never resent). A skipped row is tagged `delivery_metadata.digest_date` (the local morning) when it is written and the job takes only rows with its own date, so skipped rows that already exist in production, or from another night, are never swept into the first digest.
- Telegram adapter: renders the digest (a title per notification, no bodies); the owner-question send now re-checks `state == pending` and expiry (the plan assumed this existed; it only did for approvals); a held row that is stale at 08:00 is recorded `skipped_quiet_hours` with `stale_at_send` instead of `failed` (a `failed` latest row would show the channel as "delivery_failure" in Settings).
- Docs: `integrations.md` (quiet-hours policy, photo flow, confirmations), `background-jobs.md` (new job type, changed `run_at` semantics), `data-model.md` (`telegram_pending_media`), AC-3 in `phase-09-sessions.md` marked superseded.

### S3 command confirmation (B4)

- `app/integrations/channels/confirmation_text.py` (new). The "Onay Gerekiyor" message is built from the stored approval summary (the same data the app card shows): pause ("Asistan … tarihine kadar duraklatılacak"), price/fact change with old → new, reschedule, cancel, price card. It carries an `Uygulamada aç` button to `<FRONTEND_ORIGIN>/w/<workspace>/approvals?approval=<id>` (the page already reads `?approval=`). An approval that is not this workspace's for this command falls back to the old generic text and no button.

## Tests proving each acceptance criterion

| Criterion | Test |
|---|---|
| B1: no false "Onay Bekliyor"; every captioned story works | `test_telegram_photo_flow.py`: `test_photo_with_caption_does_not_report_a_false_success`, `test_story_with_caption_is_scheduled_without_the_caption`, `test_post_with_unverified_time_in_caption_is_refused_and_says_how_to_fix_it`, `test_no_connected_account_is_reported_not_swallowed`, `test_post_without_caption_asks_for_one_instead_of_failing`, `test_post_with_clean_caption_carries_it` |
| B2: photo not lost | `test_a_message_in_between_does_not_lose_the_photo`, `test_posting_text_without_reply_shows_the_buttons_again`, `test_typed_reply_to_the_prompt_with_type_and_time_is_accepted`, `test_typed_reply_without_a_time_gets_the_buttons_not_a_guess` |
| B5: no invariant id | `INV-` asserted absent in the above |
| INV-04 | no `publish_content` job, item `pending_approval`; e2e `test_ac3_…` rewritten |
| Photo → buttons → time → approval row + notification queued | `test_submitted_photo_queues_the_approval_card_for_telegram` |
| Token isolation, replay, expiry | `test_replayed_button_is_refused…`, `test_expired_button_is_refused`, `test_another_user_cannot_use_my_button` (other workspace and unlinked sender), `test_a_new_photo_replaces_the_old_buttons`, `test_forged_button_data_is_invalid` |
| B3: approval at 23:00 delivered at 08:00 | `test_approval_created_at_night_is_delivered_at_eight_not_before` |
| Decided or expired before 08:00 sends nothing | `test_held_approval_decided_overnight_sends_nothing`, `test_held_approval_that_expires_overnight_sends_nothing`, `test_held_question_that_is_no_longer_open_is_not_sent` |
| Digest never sweeps old skipped rows | `test_the_digest_leaves_older_skipped_rows_alone` |
| A waiting photo does not change other routing | `test_a_plain_answer_still_reaches_the_pending_question_while_a_photo_waits`, `test_a_message_about_another_story_is_not_taken_for_the_photo`, `test_an_agent_task_only_takes_the_photo_when_it_mentions_it` |
| Digest once, not twice; ambiguous never resent | `test_overnight_leftovers_arrive_as_one_digest_sent_once`, `test_digest_is_one_job_per_night_and_the_next_night_gets_its_own`, `test_ambiguous_digest_send_is_never_resent`, `test_digest_is_not_sent_when_telegram_was_unlinked_overnight`, `test_a_single_held_message_is_sent_as_itself` |
| Critical and under-2h bypass; other channels unchanged | `test_critical_and_expiring_soon_still_bypass_with_no_deferral`, `test_other_channels_and_types_keep_the_old_quiet_hours_rule`, updated `test_quiet_hours_hold_decisions_skip_the_rest_and_bypass_the_urgent` |
| DST / timezone | `test_deferral_uses_the_local_morning_across_a_dst_change` (America/New_York across the fall-back), Istanbul cases |
| B4: specific summary and link | `test_telegram_replies.py`: price change, pause, reschedule each name the change and carry `/w/<workspace>/approvals?approval=<id>`; foreign/missing approval keeps the generic text |

## Demo steps (against a dev stack, mock provider needs a non-simulated account for the card to reach Telegram)

1. Send a photo with caption "yeni sezon geldi": buttons appear; tap *Post oluştur* → *Yarın 10:00*; the reply says it was sent for approval and the approval card follows.
2. Same photo, tap *Story olarak planla*: the reply notes the caption was not used.
3. Photo, then "bugünkü özet", then a button: the photo is still there.
4. At 23:00 workspace time create a content approval: nothing arrives; at 08:00 the card arrives. Decide it in the app first: nothing arrives at 08:00.
5. "Asistanı yarın sabaha kadar duraklat": the reply says until when and has *Uygulamada aç*.

## Deviations

- The plan puts the token isolation tests in `tests/isolation/test_telegram_delivery_isolation.py`; they are in `tests/unit/integrations/channels/test_telegram_photo_flow.py` with the photo flow they exercise.
- No new token table or SQL resolver: the pending-media row is the token (an unguessable uuid4, bound by user and workspace on lookup). Raised as a design choice below.
- A post without a caption is refused with guidance (not in the plan; the validator requires a caption for a feed post).
- A typed message that is not a reply but points at the photo gets the buttons again; only a reply to the prompt with a type and a time is read as an answer (the plan said "clearly a reply").
- Deferral is Telegram-only: Web Push and WhatsApp keep "held = not replayed" (`integrations.md`), because deferring there changes documented behaviour and WhatsApp has window/template rules.
- Existing tests changed on purpose: `test_telegram_commands_media.py` (caption test), `test_owner_channel_acceptance.py` (AC-3), `test_delivery_policy.py` and `test_telegram_channel.py` (the 5-hour approval is now held, not skipped).

## Limitations and known gaps

- An approval created at 23:00 that expires at 06:00 is past the 2-hour bypass, is held, and is never pushed (it is gone at 08:00). The owner learns of the expiry from the morning digest. Plan accepted this; flagging it.
- A pending photo now lives one hour (was 15 minutes) so the owner has time to choose; an owner agent task sent in that window takes the photo only if its text mentions it.
- The photo-flow confirmation says the approval card arrives "at 08:00" when it is quiet hours. That is correct for a delivery that is deferred, not for one expiring within 2 hours (then it arrives at once); the text follows the same rule.
- The approval card still shows raw ISO times, "Feed Image" and no photo (Wave 2, S4). The digest and alert texts are Turkish/English strings in the adapter, not i18n catalogue entries (as the existing Telegram texts).
- WhatsApp confirmations still use the generic text (only Telegram was in scope).
- `tests/integration/notifications/test_whatsapp_channel.py::test_every_supported_type_is_delivered_with_its_template_text` fails with `template_variables_missing`; it fails identically on `main` at `62f7c82` (checked in a clean worktree), so it is not from this change.
- Live production re-test (plan §6) not run; it needs deploy and the owner's go-ahead.

## Questions for review

1. Is a held-until-morning approval acceptable for the owner's **own** photo submission at night, or should an owner-initiated approval bypass quiet hours (they just asked for it)? Today it waits until 08:00 and the reply says so.
2. Should Web Push and WhatsApp get the same "hold, not drop" rule? (Needs an `integrations.md` change and, for WhatsApp, window/template thought.)
3. Is the pending-media row as the button reference acceptable, or do you want a hash-only token table with a `SECURITY DEFINER` resolver like the approval and fact-save tokens? (The current lookup sits behind the linked-owner resolution, so a foreign reference cannot match; a table would add a migration and a resolver.)
4. Should a story-with-caption keep the caption as the item's *objective* (plan: "use it as the objective or ignore it")? It is ignored for now.
