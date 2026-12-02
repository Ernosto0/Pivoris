import { chromium } from "playwright";
import AxeBuilder from "@axe-core/playwright";
import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { preview } from "vite";

const phase = process.argv[2] === "after" ? "after" : "before";
const __dirname = path.dirname(fileURLToPath(import.meta.url));
const evidenceDir = path.resolve(__dirname, `../../docs/review/evidence/customer-readiness/${phase}`);
await fs.mkdir(evidenceDir, { recursive: true });

const frontendRoot = path.resolve(__dirname, "..");
const server = await preview({ root: frontendRoot, preview: { port: 0, host: "127.0.0.1" } });
const port = server.httpServer.address().port;
const origin = `http://127.0.0.1:${port}`;

const ws = "11111111-1111-4111-8111-111111111111";
const accountId = "a1000000-0000-4000-8000-000000000001";
const convoClosedId = "c1000000-0000-4000-8000-000000000001";
const draftId = "d1000000-0000-4000-8000-000000000001";

const viewports = [
  { label: "360", width: 360, height: 800 },
  { label: "390", width: 390, height: 844 },
  { label: "1440", width: 1440, height: 900 },
];

const ownerMe = {
  user: {
    id: "usr-owner",
    email: "owner@demo.local",
    display_name: "Demo Sahip",
    ui_locale: "tr",
    email_verified: true,
  },
  csrf_token: "csrf-token-123",
  memberships: [
    {
      workspace_id: ws,
      workspace_name: "Gölkent Fitness & Pilates",
      role: "owner",
      is_demo: true,
    },
    {
      workspace_id: "22222222-2222-4222-8222-222222222222",
      workspace_name: "Harbor Pilates Studio",
      role: "owner",
      is_demo: true,
    },
  ],
};

const mockAccount = {
  id: accountId,
  platform: "instagram",
  provider_kind: "meta",
  username: "golkent.fitness",
  status: "connected",
  capabilities: {
    messaging: true,
    publish_feed_image: true,
    publish_story_image: true,
    comment_read: true,
    comment_reply: true,
  },
  connection_expires_at: "2027-01-15T00:00:00Z",
  last_error_code: null,
  degraded_until: null,
  is_simulated: false,
};

const mockAgentOverviewLegacy = {
  account_id: accountId,
  controller_mode: "legacy",
  state: "inactive",
  config_version: 1,
  controller_epoch: 1,
  is_simulated: false,
  pending_questions: 0,
  pending_approvals: 0,
  recent_actions: [],
  session_counts: {
    active: 0,
    running: 0,
    queued: 0,
    waiting_owner: 0,
    waiting_approval: 0,
    waiting_operation: 0,
    waiting_customer: 0,
    sleeping: 0,
    completed_total: 4,
    failed_total: 0,
  },
  delegations: [],
  personality: {
    goals: "",
    tone: "warm",
    formality: "casual",
    length: "short",
    emoji: "sparse",
    dm_style: "conversational",
    comment_style: "concise",
    examples_tr: [],
    examples_en: [],
  },
  capabilities: {
    messaging: true,
    publish_feed_image: true,
    publish_story_image: true,
  },
};

const mockDraftItem = {
  id: draftId,
  workspace_id: ws,
  social_account_id: accountId,
  title: "Cumartesi Deneme Dersi",
  objective: "Cumartesi sabahı ücretsiz deneme pilates dersi duyurusu",
  content_type: "feed_image",
  status: "draft",
  caption: "Reformer Pilates ile hafta sonuna enerjik başlayın.",
  overlay_text: null,
  hashtags: ["#pilates", "#golkent"],
  visual_notes: "Sabah ışığında reformer stüdyosu fotoğrafı",
  rendered_facts: [],
  media_asset_id: null,
  media_assets: [],
  media_deleted: false,
  version: 1,
  can_edit: true,
  can_submit: true,
  can_cancel: true,
  is_simulated: false,
  scheduled_at: null,
  published_at: null,
  external_permalink: null,
  rejection_note: null,
  hold_reason: null,
  operation: null,
  approval: null,
  generation: null,
  validation: {
    passed: true,
    stale: false,
    errors: [],
    warnings: [],
    issues: [],
  },
  created_at: "2026-12-01T10:00:00Z",
  updated_at: "2026-12-01T10:00:00Z",
};

const mockClosedConversationSummary = {
  id: convoClosedId,
  customer_handle: "zeynep_kaya",
  customer_number: 1018,
  last_message_preview: "Merhaba, deneme seansı için bilgi alabilir miyim?",
  last_message_at: "2026-10-23T18:00:00Z",
  attention: "none",
  handling_mode: "automatic",
  window_ends_at: "2026-10-24T18:00:00Z",
  human_agent_window_ends_at: null,
  is_simulated: false,
  social_account_id: accountId,
};

const mockClosedConversation = {
  conversation: mockClosedConversationSummary,
  messages: [
    {
      id: "m-1",
      direction: "inbound",
      sender_kind: "customer",
      text: "Merhaba, deneme seansı için bilgi alabilir miyim?",
      attachments: [],
      provider_timestamp: "2026-10-23T18:00:00Z",
      is_simulated: false,
    },
  ],
  open_draft: null,
  recent_drafts: [],
};

const mockHealth = {
  generated_at: "2026-12-01T15:00:00Z",
  accounts: [mockAccount],
  operations: {
    counts: [
      { type: "send_reply", status: "succeeded", count: 12 },
      { type: "publish_content", status: "failed", count: 1 },
    ],
    latest_failures: [
      {
        id: "op-fail-1",
        type: "publish_content",
        status: "failed",
        error_code: "MEDIA_REJECTED",
        created_at: "2026-12-01T14:20:00Z",
        updated_at: "2026-12-01T14:20:00Z",
        subject_id: draftId,
        is_simulated: false,
      },
    ],
  },
  jobs: {
    queued: 1,
    oldest_queued_age_seconds: 25,
    dead_24h: 0,
  },
  webhooks: {
    received_24h: 120,
    ignored_24h: 5,
    failed_24h: 0,
    signature_failures_24h_system_wide: 3,
  },
  ai: {
    runs: [
      { task: "draft_reply", status: "succeeded", count: 18 },
      { task: "draft_content", status: "succeeded", count: 4 },
    ],
    total: 22,
    failed: 0,
    failure_rate: 0.0,
    input_units: 15400,
    output_units: 3200,
    estimated_cost_usd: null,
    budget_used: 22,
    budget_limit: 500,
  },
};

const mockActivity = [
  {
    id: "act-rep-1",
    action: "report.generated",
    group: "system",
    level: "info",
    routine: phase === "after",
    collapse_key: null,
    text: "Günlük rapor oluşturuldu",
    actor: { type: "system", label: "Sistem" },
    occurred_at: "2026-11-30T20:00:00Z",
    is_simulated: false,
    resource: { type: "daily_report", id: "2026-11-30", label: "2026-11-30", link: `/w/${ws}/more/reports` },
  },
  {
    id: "act-rep-2",
    action: "report.generated",
    group: "system",
    level: "info",
    routine: phase === "after",
    collapse_key: null,
    text: "Günlük rapor oluşturuldu",
    actor: { type: "system", label: "Sistem" },
    occurred_at: "2026-11-29T20:00:00Z",
    is_simulated: false,
    resource: { type: "daily_report", id: "2026-11-29", label: "2026-11-29", link: `/w/${ws}/more/reports` },
  },
  {
    id: "act-msg-1",
    action: "reply.sent",
    group: "replies",
    level: "success",
    routine: false,
    collapse_key: null,
    text: "Yanıt gönderildi",
    actor: { type: "user", label: "Demo Sahip" },
    occurred_at: "2026-11-28T14:30:00Z",
    is_simulated: false,
    resource: { type: "conversation", id: convoClosedId, label: "zeynep_kaya", link: `/w/${ws}/inbox/${convoClosedId}` },
  },
];

const browser = await chromium.launch({ headless: true });

try {
  for (const vp of viewports) {
    const context = await browser.newContext({
      viewport: { width: vp.width, height: vp.height },
      locale: "tr",
      timezoneId: "Europe/Istanbul",
      serviceWorkers: "block",
    });

    await context.addInitScript(() => {
      window.localStorage.setItem("pivoris.locale", "tr");
    });

    await context.route("**/*", async (route) => {
      const url = new URL(route.request().url());
      if (url.origin !== origin) return route.abort();
      if (!url.pathname.startsWith("/api/")) return route.continue();

      const p = url.pathname;
      const respond = (body, status = 200) =>
        route.fulfill({
          status,
          contentType: "application/json",
          body: JSON.stringify(body),
        });

      if (p === "/api/v1/meta") {
        return respond({
          product_name: "Pivoris",
          demo_tools_enabled: false,
          llm_mode: "real",
          supported_locales: ["tr", "en"],
          instagram_providers: ["meta"],
          calendar_providers: [],
          mock_requires_demo_workspace: true,
          signup_enabled: false,
          billing_enabled: true,
        });
      }
      if (p === "/api/v1/auth/me") return respond(ownerMe);
      if (p === "/api/v1/auth/sessions") return respond([]);
      if (p === "/api/v1/workspaces") {
        return respond({
          items: [
            {
              id: ws,
              name: "Gölkent Fitness & Pilates",
              slug: "golkent-fitness",
              business_category: "fitness",
              market: "tr",
              default_locale: "tr",
              reply_languages: ["tr"],
              timezone: "Europe/Istanbul",
              currency: "TRY",
              is_demo: true,
              status: "active",
              role: "owner",
              created_at: "2026-10-15T12:00:00Z",
              settings: {},
            },
            {
              id: "22222222-2222-4222-8222-222222222222",
              name: "Harbor Pilates Studio",
              slug: "harbor-pilates",
              business_category: "fitness",
              market: "eu",
              default_locale: "en",
              reply_languages: ["en"],
              timezone: "Europe/Lisbon",
              currency: "EUR",
              is_demo: true,
              status: "active",
              role: "owner",
              created_at: "2026-10-15T12:00:00Z",
              settings: {},
            },
          ],
        });
      }
      if (p === `/api/v1/workspaces/${ws}`) {
        return respond({
          id: ws,
          name: "Gölkent Fitness & Pilates",
          slug: "golkent-fitness",
          business_category: "fitness",
          market: "tr",
          default_locale: "tr",
          reply_languages: ["tr"],
          timezone: "Europe/Istanbul",
          currency: "TRY",
          is_demo: true,
          status: "active",
          role: "owner",
          created_at: "2026-10-15T12:00:00Z",
          settings: {
            automation_reviewed_at: "2026-10-15T12:00:00Z",
            disclosure_enabled: true,
            follow_up_enabled: false,
            follow_up_hours: 6,
            follow_up_text: { tr: "", en: "" },
            disclosure_text: { tr: "", en: "", ru: "", de: "", ar: "" },
            morning_briefing_enabled: true,
            morning_briefing_hour: 9,
            daily_report_hour: 20,
            publish_max_delay_minutes: 1440,
          },
        });
      }
      if (p === `/api/v1/workspaces/${ws}/readiness`) {
        return respond({ level: "ready", requirements: [] });
      }
      if (p === `/api/v1/workspaces/${ws}/social-accounts`) {
        return respond({ items: [mockAccount] });
      }
      if (p === `/api/v1/workspaces/${ws}/calendar`) {
        return respond({ items: [] });
      }
      if (p === `/api/v1/workspaces/${ws}/calendar/appointments`) {
        return respond({ items: [] });
      }
      if (p === `/api/v1/workspaces/${ws}/channels/links`) {
        return respond([]);
      }
      if (p === `/api/v1/workspaces/${ws}/channels/availability`) {
        return respond({ telegram: false, whatsapp: false });
      }
      if (p === `/api/v1/workspaces/${ws}/channels/preferences`) {
        return respond({
          telegram: false,
          whatsapp: false,
          app_only: true,
          channels: {
            telegram: { status: "unconfigured", last_error: null },
            whatsapp: { status: "unconfigured", last_error: null },
          },
        });
      }
      if (p === `/api/v1/workspaces/${ws}/members`) {
        return respond({
          items: [
            {
              user_id: "usr-owner",
              email: "owner@demo.local",
              display_name: "Demo Sahip",
              role: "owner",
              joined_at: "2026-01-01T00:00:00Z",
            },
            {
              user_id: "usr-staff",
              email: "staff@demo.local",
              display_name: "Ayşe Personel",
              role: "staff",
              joined_at: "2026-02-01T00:00:00Z",
            },
          ],
        });
      }
      if (p === `/api/v1/workspaces/${ws}/invites`) {
        return respond({ items: [] });
      }
      if (p === `/api/v1/workspaces/${ws}/accounts/${accountId}/agent`) {
        return respond(mockAgentOverviewLegacy);
      }
      if (p === `/api/v1/workspaces/${ws}/accounts/${accountId}/agent/personality`) {
        return respond({
          version: 1,
          goals: "",
          personality: {
            tone: "warm",
            formality: "casual",
            length: "short",
            emoji: "sparse",
            dm_style: "conversational",
            comment_style: "concise",
            examples: { tr: [], en: [] },
          },
        });
      }
      if (p === `/api/v1/workspaces/${ws}/accounts/${accountId}/agent/delegation`) {
        return respond(null);
      }
      if (p === `/api/v1/workspaces/${ws}/accounts/${accountId}/agent/tasks`) {
        return respond({ items: [], next_cursor: null });
      }
      if (p === `/api/v1/workspaces/${ws}/accounts/${accountId}/agent/actions`) {
        return respond({ items: [], total: 0 });
      }
      if (p === `/api/v1/workspaces/${ws}/accounts/${accountId}/insights/summary`) {
        return respond({
          status: "partial",
          range: "7d",
          as_of: "2026-12-01T12:00:00Z",
          account_created_or_connected_at: "2026-11-30T12:00:00Z",
          current_days_covered: 0,
          previous_days_covered: 0,
          reach: null,
          reach_delta_pct: null,
          views: null,
          views_delta_pct: null,
          interactions: null,
          interactions_delta_pct: null,
          follower_count: 420,
          follower_delta: null,
          sparkline: [
            { date: "2026-11-25", reach: 0, views: 0 },
            { date: "2026-11-26", reach: 0, views: 0 },
            { date: "2026-11-27", reach: 0, views: 0 },
            { date: "2026-11-28", reach: 0, views: 0 },
            { date: "2026-11-29", reach: 0, views: 0 },
            { date: "2026-11-30", reach: 0, views: 0 },
            { date: "2026-12-01", reach: 0, views: 0 },
          ],
        });
      }
      if (p === `/api/v1/workspaces/${ws}/accounts/${accountId}/insights/content`) {
        return respond({ items: [] });
      }
      if (p === `/api/v1/workspaces/${ws}/accounts/${accountId}/insights/audience`) {
        return respond({ status: "unavailable", cities: [], countries: [], age_gender: [], online_hours: [] });
      }
      if (p === `/api/v1/workspaces/${ws}/home/attention`) {
        return respond({
          approvals: 0,
          inbox_needs_human: 0,
          agent_questions: 0,
          comments_needs_attention: 0,
          content_problems: 0,
          knowledge_suggestions: 0,
        });
      }
      if (p === `/api/v1/workspaces/${ws}/reports/daily`) {
        return respond({
          local_date: "2026-12-01",
          timezone: "Europe/Istanbul",
          period_start: "2026-11-30T21:00:00Z",
          period_end: "2026-12-01T15:00:00Z",
          generated_at: "2026-12-01T15:00:00Z",
          is_partial: true,
          definitions_version: "1",
          has_simulated_data: false,
          metrics: [
            { key: "inbound_messages", value: 0, link: { route: `/w/${ws}/more/reports/2026-12-01/inbound_messages` } },
            { key: "replies_sent", value: 0, link: { route: `/w/${ws}/more/reports/2026-12-01/replies_sent` } },
            { key: "attention_now", value: 0, link: { route: `/w/${ws}/inbox` } },
            { key: "pending_approvals_now", value: 0, link: { route: `/w/${ws}/approvals` } },
          ],
          summary: { empty: true, text: "Bugün henüz bir şey olmadı.", sections: [] },
        });
      }
      if (p === `/api/v1/workspaces/${ws}/content-items`) {
        const tab = url.searchParams.get("tab");
        const status = url.searchParams.get("status");
        if (status === "failed" || tab === "scheduled" || tab === "published" || tab === "problems") {
          return respond({ items: [], next_cursor: null });
        }
        return respond({ items: [mockDraftItem], next_cursor: null });
      }
      if (p === `/api/v1/workspaces/${ws}/content-items/${draftId}`) {
        return respond(mockDraftItem);
      }
      if (p === `/api/v1/workspaces/${ws}/conversations`) {
        return respond({ items: [mockClosedConversationSummary], next_cursor: null });
      }
      if (p === `/api/v1/workspaces/${ws}/conversations/${convoClosedId}`) {
        return respond(mockClosedConversation);
      }
      if (p === `/api/v1/workspaces/${ws}/system-health`) {
        return respond(mockHealth);
      }
      if (p === `/api/v1/workspaces/${ws}/activity/summary`) {
        return respond({
          days: 7,
          total: 1,
          routine: 2,
          success: 1,
          warning: 0,
          failure: 0,
        });
      }
      if (p === `/api/v1/workspaces/${ws}/activity`) {
        const typeFilter = url.searchParams.get("type");
        const includeRoutine = url.searchParams.get("include_routine") === "true";
        let items = typeFilter ? mockActivity.filter((a) => a.group === typeFilter) : mockActivity;
        if (!includeRoutine && typeFilter !== "system" && phase === "after") {
          items = items.filter((a) => a.action !== "report.generated" && a.action !== "report.daily_generated");
        }
        return respond({ items, next_cursor: null });
      }
      if (p === `/api/v1/workspaces/${ws}/notifications`) {
        return respond({
          items: [
            {
              id: "notif-1",
              type: "report.daily_ready",
              severity: "info",
              is_simulated: false,
              read_at: null,
              created_at: "2026-11-30T20:00:00Z",
              params: {
                local_date: "2026-11-30",
                summary: "Bugün yeni bir müşteri mesajı gelmedi.",
              },
            },
          ],
          unread_count: 1,
          next_cursor: null,
        });
      }
      if (p === `/api/v1/workspaces/${ws}/notifications/unread-count`) {
        return respond({ unread_count: 1 });
      }
      if (p === `/api/v1/workspaces/${ws}/push-subscriptions/config`) {
        return respond({ enabled: false, vapid_public_key: null });
      }
      if (p === `/api/v1/workspaces/${ws}/deletion-status`) {
        return respond({ status: "active", scheduled_purge_at: null });
      }
      if (p === `/api/v1/workspaces/${ws}/brand`) {
        return respond({ primary_color: "#0F766E", accent_color: "#F59E0B", logo_media_asset_id: null });
      }
      if (p === `/api/v1/workspaces/${ws}/billing`) {
        return respond({
          enabled: true,
          status: "trialing",
          plan_key: null,
          trial_ends_at: "2026-12-15T00:00:00Z",
          current_period_end: null,
          cancel_at_period_end: false,
          founder_eligible: false,
          billing_exempt: true,
          is_simulated: false,
        });
      }
      if (p.endsWith("/facts/template")) {
        return respond([]);
      }
      if (p.endsWith("/commands") || p.endsWith("/approvals") || p.endsWith("/media")) {
        return respond({ items: [], next_cursor: null });
      }

      return respond({ items: [], next_cursor: null });
    });

    const pages = [
      { name: "01-connections", path: `/w/${ws}/more/settings/connections` },
      { name: "02-settings", path: `/w/${ws}/more/settings` },
      { name: "03-workspace-picker", path: `/` },
      { name: "04-wizard", path: `/workspaces/new` },
      { name: "05-today", path: `/w/${ws}` },
      { name: "06-notifications", path: `/w/${ws}/more/notifications` },
      { name: "07-content", path: `/w/${ws}/content` },
      { name: "08-content-detail", path: `/w/${ws}/content/${draftId}` },
      { name: "09-agent", path: `/w/${ws}/more/agent` },
      { name: "10-conversation-closed", path: `/w/${ws}/inbox/${convoClosedId}` },
      { name: "11-system-health", path: `/w/${ws}/more/settings/system-health` },
      { name: "12-members", path: `/w/${ws}/more/settings/members` },
      { name: "13-activity", path: `/w/${ws}/more/activity` },
    ];

    const page = await context.newPage();
    page.on("pageerror", (err) => {
      console.error(`PAGEERROR [${vp.label}px]:`, err.message);
      process.exitCode = 1;
    });
    for (const item of pages) {
      await page.goto(`${origin}${item.path}`, { waitUntil: "networkidle" });
      await page.waitForTimeout(250);
      await page.screenshot({
        path: path.join(evidenceDir, `${item.name}-${vp.label}px.png`),
        fullPage: true,
      });

      if (item.name === "04-wizard" && vp.label === "390") {
        const axe = await new AxeBuilder({ page }).analyze();
        const serious = axe.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
        if (serious.length > 0) {
          console.error("Wizard serious axe violations:", serious.map((v) => v.id));
          process.exitCode = 1;
        }
      }

      if (item.name === "05-today" && vp.label === "390") {
        const tourBtn = page.locator('[data-testid="home-tour-prompt"] button').first();
        if (await tourBtn.isVisible()) {
          await tourBtn.click();
          await page.waitForTimeout(300);
          await page.screenshot({
            path: path.join(evidenceDir, `05b-today-tour-${vp.label}px.png`),
            fullPage: false,
          });
        }
      }
    }

    await context.close();
  }
} finally {
  await browser.close();
  server.httpServer.close();
}
console.log(`Saved ${phase} screenshots to ${evidenceDir}`);
