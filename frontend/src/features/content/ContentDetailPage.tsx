import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router-dom";
import { AppError } from "@/api/errors";
import type { ContentCheckItem, ContentIssue, ContentItem, SocialAccount } from "@/api/types";
import { Button } from "@/components/Button";
import { useSocialAccounts } from "@/features/inbox/hooks";
import { ErrorMessage } from "@/components/ErrorMessage";
import { AlertIcon, ChevronLeftIcon, SpinnerIcon } from "@/components/icons";
import { StatusBadge } from "@/components/StatusBadge";
import { useCurrentWorkspace } from "@/features/workspaces/context";
import { CancelAction } from "./CancelAction";
import { ContentEditor } from "./ContentEditor";
import { ContentStatusPanel } from "./ContentStatusPanel";
import { FailureDetail } from "./FailureDetail";
import { isGenerating, useContentItem } from "./hooks";
import { checkMessage } from "./messages";
import { OnHoldActions } from "./OnHoldActions";
import { needsMedia, prepublishProblems } from "./prepublish";
import { ScheduleSheet } from "./ScheduleSheet";
import { TemplateImageNotice } from "./TemplateImageNotice";
import { contentBadge } from "./status";

const SLOW_AFTER_MS = 30_000;
const EDITOR_ID = "content-editor";

/** Move to the text: the way to "edit it" from a hold, a failure or a refusal. */
function focusEditor() {
  const root = document.getElementById(EDITOR_ID);
  root?.scrollIntoView?.({ behavior: "smooth", block: "start" });
  root?.querySelector<HTMLElement>("textarea")?.focus();
}

function claimIssuesOf(problem: ContentCheckItem): ContentIssue[] {
  const issues = problem.params?.issues;
  return Array.isArray(issues) ? (issues as ContentIssue[]).filter((issue) => !issue.matches_verified) : [];
}

/** The AI draft is prepared by a job: say so while it runs, and say what is left when it failed. */
function GenerationNotice({ item }: { item: ContentItem }) {
  const { t } = useTranslation();
  const running = isGenerating(item);
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    if (!running) return;
    const waited = Date.now() - new Date(item.created_at).getTime();
    const timer = window.setTimeout(() => setSlow(true), Math.max(0, SLOW_AFTER_MS - waited));
    return () => window.clearTimeout(timer);
  }, [running, item.created_at]);

  if (running) {
    return (
      <div
        role="status"
        className="flex items-start gap-3 rounded-panel border border-info bg-info-subtle p-4 text-sm text-info shadow-xs"
        data-testid="generation-running"
      >
        <SpinnerIcon className="mt-0.5 size-5 shrink-0 motion-safe:animate-spin" />
        <div>
          <p className="font-semibold">{t("content.generation.running")}</p>
          <p className="mt-0.5 text-secondary">{slow ? t("content.generation.slow") : t("content.generation.hint")}</p>
        </div>
      </div>
    );
  }
  if (item.generation?.status === "failed") {
    return (
      <p
        className="rounded-panel border border-attention bg-attention-subtle p-4 text-sm font-medium text-attention shadow-xs"
        data-testid="generation-failed"
      >
        {t("content.generation.failed")}
      </p>
    );
  }
  return null;
}

/**
 * Scheduling a draft: runs the client pre-publish check before opening the confirmation sheet so an
 * owner never reaches "Approve and schedule" on a post that lacks its image, caption, or account.
 */
function ScheduleAction({
  item,
  dirty,
  chooseMedia,
  openTemplate,
  accountState,
}: {
  item: ContentItem;
  dirty: boolean;
  chooseMedia: () => void;
  openTemplate: (() => void) | null;
  accountState: { loaded: boolean; account: SocialAccount | undefined };
}) {
  const { t } = useTranslation();
  const { workspace } = useCurrentWorkspace();
  const [open, setOpen] = useState(false);
  const [showPrecheck, setShowPrecheck] = useState(false);
  const generating = isGenerating(item);
  const blocked = dirty || generating;
  const problems = prepublishProblems(item, accountState);

  const chooseLabel =
    item.content_type === "reel"
      ? t("content.reel.uploadVideo")
      : item.content_type === "feed_carousel"
        ? t("content.carousel.upload")
        : t("content.media.choose");

  return (
    <>
      <div className="flex flex-col gap-1.5">
        <div>
          <Button
            disabled={blocked}
            onClick={() => {
              if (problems.length > 0) {
                setShowPrecheck(true);
                return;
              }
              setShowPrecheck(false);
              setOpen(true);
            }}
            className="shadow-xs"
          >
            {t("content.actions.schedule")}
          </Button>
        </div>
        {dirty ? <p className="text-xs font-medium text-secondary">{t("content.actions.saveFirst")}</p> : null}
        {generating ? <p className="text-xs font-medium text-secondary">{t("content.actions.waitGeneration")}</p> : null}
      </div>

      {showPrecheck && !blocked && problems.length > 0 ? (
        <div
          role="alert"
          data-testid="schedule-prepublish-problems"
          className="w-full rounded-panel border border-danger bg-danger-subtle p-4 text-sm text-danger shadow-xs"
        >
          <p className="flex items-center gap-2 font-semibold">
            <AlertIcon className="shrink-0 text-base" />
            <span>{t("content.schedule.problemsTitle")}</span>
          </p>
          <ul className="mt-2.5 flex flex-col gap-2.5">
            {problems.map((problem, index) => {
              const isMedia =
                problem.code === "CONTENT_MEDIA_REQUIRED" ||
                problem.code === "CAROUSEL_TOO_FEW_ITEMS" ||
                problem.code === "TEMPLATE_IMAGE_STALE";
              const isText =
                problem.code === "CAPTION_REQUIRED" ||
                problem.code === "CAPTION_TOO_LONG" ||
                problem.code === "CAPTION_NOT_ALLOWED" ||
                problem.code === "CLAIM_VALIDATION_FAILED";
              const isAccount = problem.code === "ACCOUNT_NOT_CONNECTED" || problem.code === "CAPABILITY_MISSING";
              const claims = claimIssuesOf(problem);
              return (
                <li key={`${problem.code}-${index}`} data-code={problem.code} className="flex flex-col gap-2">
                  <div>
                    <p>{checkMessage(problem, t)}</p>
                    {claims.length > 0 ? (
                      <ul className="mt-1 list-disc space-y-0.5 pl-5">
                        {claims.map((issue, position) => (
                          <li key={position} data-testid="prepublish-claim-issue">
                            {t("content.schedule.claimIssue", { text: issue.text })}
                          </li>
                        ))}
                      </ul>
                    ) : null}
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    {isMedia && problem.code !== "TEMPLATE_IMAGE_STALE" ? (
                      <Button variant="secondary" onClick={chooseMedia} className="shadow-xs">
                        {chooseLabel}
                      </Button>
                    ) : null}
                    {isMedia && openTemplate ? (
                      <Button variant="secondary" onClick={openTemplate} className="shadow-xs">
                        {t("content.actions.fromTemplate")}
                      </Button>
                    ) : null}
                    {isText ? (
                      <Button variant="secondary" onClick={focusEditor} className="shadow-xs">
                        {t("content.schedule.editText")}
                      </Button>
                    ) : null}
                    {isAccount ? (
                      <Link
                        to={`/w/${workspace.id}/more/settings/connections`}
                        className="inline-flex min-h-11 items-center rounded-control border border-control bg-surface px-4 py-2 text-form font-medium text-primary shadow-xs transition-colors hover:bg-surface-subtle focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
                      >
                        {t("content.hold.openConnection")}
                      </Link>
                    ) : null}
                  </div>
                </li>
              );
            })}
          </ul>
        </div>
      ) : null}

      {open ? (
        <ScheduleSheet
          item={item}
          mode="submit"
          onClose={() => setOpen(false)}
          onEditText={() => {
            setOpen(false);
            window.setTimeout(focusEditor, 0);
          }}
        />
      ) : null}
    </>
  );
}

/** One content item: where it stands and why, what can be done next, and the editor. */
export function ContentDetailPage() {
  const { id } = useParams();
  return <ContentDetail key={id} />;
}

function ContentDetail() {
  const { t, i18n } = useTranslation();
  const { workspace } = useCurrentWorkspace();
  const { id = "" } = useParams();
  const query = useContentItem(workspace.id, id);
  const accounts = useSocialAccounts(workspace.id);

  const back = (
    <Link
      to={`/w/${workspace.id}/content`}
      className="inline-flex items-center gap-1.5 text-sm font-semibold text-action transition-colors hover:text-action-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
    >
      <ChevronLeftIcon className="text-base" />
      <span>{t("content.back")}</span>
    </Link>
  );

  if (query.isPending) {
    return (
      <div className="flex items-center gap-2 py-6 text-sm text-secondary">
        <SpinnerIcon className="text-base text-action motion-safe:animate-spin" />
        <p>{t("common.loading")}</p>
      </div>
    );
  }
  if (query.isError) {
    return (
      <div className="flex max-w-4xl flex-col gap-4">
        {back}
        {query.error instanceof AppError && query.error.status === 404 ? (
          <div className="rounded-panel border border-border bg-surface p-6 text-center text-sm text-secondary shadow-xs">
            {t("content.notFound")}
          </div>
        ) : (
          <ErrorMessage error={query.error} />
        )}
      </div>
    );
  }
  const item = query.data;
  const activeAccount = accounts.data?.find((a) => a.status !== "disconnected");
  const accountId = item.status === "draft" ? activeAccount?.id : (item.social_account_id ?? activeAccount?.id);
  const account = accounts.data?.find((a) => a.id === accountId);
  const badge = contentBadge(item, t, i18n.language, workspace.timezone);
  const missingMedia = needsMedia(item);

  return (
    <div className="flex min-w-0 flex-col gap-6">
      <div className="border-b border-border pb-5">
        {back}
        <h1 className="mt-3 break-words type-page text-primary">
          {item.title || t("content.card.untitled")}
        </h1>
        <div className="mt-2 flex flex-wrap items-center gap-3 text-sm text-secondary">
          <span className="font-semibold text-primary">{t(`content.type.${item.content_type}`)}</span>
          <span className="text-secondary/40">·</span>
          <StatusBadge status={badge.status} params={badge.params} simulated={item.is_simulated} />
          {missingMedia ? (
            <span
              data-testid="detail-media-required"
              className="inline-flex items-center gap-1.5 rounded-full border border-attention/40 bg-attention-subtle px-2.5 py-0.5 text-xs font-semibold text-attention"
            >
              <AlertIcon aria-hidden="true" className="text-xs" />
              <span>{t(item.content_type === "reel" ? "content.incomplete.videoRequired" : "content.incomplete.mediaRequired")}</span>
            </span>
          ) : null}
        </div>
      </div>

      <GenerationNotice item={item} />
      <ContentStatusPanel item={item} />
      <FailureDetail item={item} onEdit={focusEditor} />
      <TemplateImageNotice item={item} />
      <div className="flex min-w-0 flex-wrap items-end gap-4">
        <div className="flex min-w-0 flex-col gap-2">
          <span className="font-medium">{t("agent.account")}</span>
          <span className="min-h-11 break-all py-2.5 text-form">
            {account?.username ? `@${account.username}` : t("core.noAccount")}
          </span>
        </div>
        <div className="flex flex-col gap-2">
          <span className="font-medium">{t("core.typeLabel")}</span>
          <span className="min-h-11 py-2.5">{t(`content.type.${item.content_type}`)}</span>
        </div>
      </div>
      {accounts.error ? <ErrorMessage error={accounts.error} /> : null}
      <div id={EDITOR_ID} className="min-w-0">
        <ContentEditor
          item={item}
          account={account?.username ?? undefined}
          actions={({ dirty, chooseMedia, openTemplate }) =>
            item.status === "draft" ? (
              <ScheduleAction
                item={item}
                dirty={dirty}
                chooseMedia={chooseMedia}
                openTemplate={openTemplate}
                accountState={{ loaded: accounts.isSuccess, account: activeAccount }}
              />
            ) : null
          }
        />
      </div>
      {item.status === "on_hold" ? <OnHoldActions item={item} onEdit={focusEditor} /> : <CancelAction item={item} />}
    </div>
  );
}
