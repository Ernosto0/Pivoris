import { useId, useState, type Ref } from "react";
import { useTranslation } from "react-i18next";
import type { ContentItem, ContentType as ApiContentType } from "@/api/types";
import { Button } from "@/components/Button";
import { ErrorMessage } from "@/components/ErrorMessage";
import { AlertIcon, CheckIcon, ImageIcon, PlusIcon, SparkIcon, SpinnerIcon } from "@/components/icons";
import { SimulatedBadge } from "@/components/SimulatedBadge";
import { useSocialAccounts } from "@/features/inbox/hooks";
import { useCurrentWorkspace } from "@/features/workspaces/context";
import type { NewContentMode } from "./GenerateSheet";
import { OBJECTIVE_MAX } from "./limits";

type ContentType = ApiContentType;
type AiContentType = Exclude<ContentType, "feed_carousel" | "reel">;

export type StartContent = (mode: NewContentMode, type: ContentType, objective?: string) => void;

export interface ComposerGenerationState {
  pending: boolean;
  error: unknown;
  item: ContentItem | null;
  slow: boolean;
  onOpen: (id: string) => void;
}

const TYPES: readonly ContentType[] = ["feed_image", "story_image", "feed_carousel", "reel"];

function ComposerGenerationBanner({ generation }: { generation: ComposerGenerationState }) {
  const { t } = useTranslation();
  if (generation.error) {
    return (
      <div className="mt-3" data-testid="composer-generation-error">
        <ErrorMessage error={generation.error} />
      </div>
    );
  }
  const item = generation.item;
  if (!generation.pending && !item) return null;

  const status = item?.generation?.status ?? "queued";
  const code = item?.generation?.error_code ?? null;
  const cause = code ? t(`errors.${code}.what`, { defaultValue: "" }) : "";

  return (
    <div className="mt-3" data-testid="composer-generation" data-generation={status}>
      {status === "failed" ? (
        <div
          role="alert"
          className="flex flex-wrap items-start justify-between gap-3 rounded-panel border border-attention bg-attention-subtle p-3.5 text-sm text-attention shadow-xs"
        >
          <div className="flex min-w-0 items-start gap-2.5">
            <AlertIcon className="mt-0.5 shrink-0 text-base" />
            <div className="flex flex-col gap-0.5">
              <p className="font-semibold">{t("content.generate.failedTitle")}</p>
              {cause ? <p>{cause}</p> : null}
              <p className="opacity-90">{t("content.generate.failedHint")}</p>
            </div>
          </div>
          {item ? (
            <Button variant="secondary" onClick={() => generation.onOpen(item.id)} className="shrink-0 shadow-xs">
              {t("content.generate.open")}
            </Button>
          ) : null}
        </div>
      ) : status === "succeeded" ? (
        <div
          role="status"
          className="flex flex-wrap items-center justify-between gap-3 rounded-panel border border-success/30 bg-success-subtle p-3.5 text-sm font-semibold text-success shadow-xs"
        >
          <div className="flex items-center gap-2">
            <CheckIcon className="shrink-0 text-base" />
            <p>{t("content.generate.ready")}</p>
          </div>
          {item ? (
            <Button onClick={() => generation.onOpen(item.id)} className="shrink-0 shadow-xs">
              {t("content.generate.open")}
            </Button>
          ) : null}
        </div>
      ) : (
        <div
          role="status"
          className="flex flex-wrap items-start justify-between gap-3 rounded-panel border border-info bg-info-subtle p-3.5 text-sm text-info shadow-xs"
        >
          <div className="flex min-w-0 items-start gap-2.5">
            <SpinnerIcon className="mt-0.5 shrink-0 text-lg motion-safe:animate-spin" />
            <div className="flex flex-col gap-0.5">
              <p className="font-semibold">{t("content.generate.running")}</p>
              <p className="text-secondary">
                {generation.slow ? t("content.generate.slow") : t("content.generate.runningHint")}
              </p>
            </div>
          </div>
          {item ? (
            <Button variant="secondary" onClick={() => generation.onOpen(item.id)} className="shrink-0 shadow-xs">
              {t("content.generate.open")}
            </Button>
          ) : null}
        </div>
      )}
    </div>
  );
}

/**
 * The page's one place to start content. When a brief is already typed here, "Ask for a draft"
 * starts generation immediately in one step and reports progress inline; an empty brief (or
 * "Add note") opens the draft sheet. A blank draft sits beside it so AI is never the only way in.
 */
export function ContentComposer({
  onStart,
  onGenerate,
  generation = null,
  onTemplate,
  inputRef,
}: {
  onStart: StartContent;
  /** One-step generation when the brief is already filled in; resolves true when accepted. */
  onGenerate?: (type: AiContentType, objective: string) => Promise<boolean> | boolean;
  generation?: ComposerGenerationState | null;
  /** Start a new draft from a template image (the type is the composer's feed or story choice). */
  onTemplate?: (type: AiContentType) => void;
  inputRef?: Ref<HTMLInputElement>;
}) {
  const { t } = useTranslation();
  const { workspace } = useCurrentWorkspace();
  const accounts = useSocialAccounts(workspace.id);
  const account = accounts.data?.find((candidate) => candidate.status !== "disconnected") ?? null;
  const ids = { title: useId(), input: useId(), hint: useId() };
  const [objective, setObjective] = useState("");
  const [type, setType] = useState<ContentType>("feed_image");

  const aiUnavailable = type === "feed_carousel" || type === "reel";
  const running =
    Boolean(generation?.pending) ||
    generation?.item?.generation?.status === "queued" ||
    generation?.item?.generation?.status === "running";
  const trimmed = objective.trim();

  return (
    <section
      aria-labelledby={ids.title}
      data-testid="content-composer"
      data-tour="content-composer"
      className="rounded-2xl bg-assistant p-3 sm:p-4"
    >
      <h2 id={ids.title} className="sr-only">
        {t("content.composer.title")}
      </h2>
      <form
        className="flex flex-col gap-3 lg:flex-row lg:items-center"
        onSubmit={async (event) => {
          event.preventDefault();
          if (aiUnavailable || running) return;
          if (trimmed !== "" && onGenerate) {
            const ok = await onGenerate(type, trimmed);
            if (ok) setObjective("");
            return;
          }
          onStart("ai", type, trimmed);
          setObjective("");
        }}
      >
        <div className="flex min-w-0 flex-1 items-center gap-3 rounded-xl bg-surface py-1 pr-1.5 pl-2 ring-1 ring-border transition-shadow focus-within:ring-2 focus-within:ring-action">
          <span aria-hidden="true" className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-action text-base text-on-action">
            <SparkIcon />
          </span>
          <label htmlFor={ids.input} className="sr-only">
            {t("content.composer.inputLabel")}
          </label>
          <input
            ref={inputRef}
            id={ids.input}
            value={objective}
            maxLength={OBJECTIVE_MAX}
            disabled={running}
            onChange={(event) => setObjective(event.target.value)}
            placeholder={t("content.composer.placeholder")}
            aria-describedby={ids.hint}
            autoComplete="off"
            className="min-h-11 min-w-0 flex-1 bg-transparent text-form text-primary placeholder:text-secondary/80 focus:outline-none disabled:opacity-60"
          />
        </div>

        <div className="flex min-w-0 flex-wrap items-center gap-2">
          <fieldset className="flex max-w-full min-w-0" disabled={running}>
            <legend className="sr-only">{t("content.composer.typeLabel")}</legend>
            <div className="inline-flex max-w-full flex-wrap rounded-xl bg-surface/70 p-1 ring-1 ring-border/70">
              {TYPES.map((option) => (
                <label
                  key={option}
                  className={`relative inline-flex min-h-11 cursor-pointer items-center rounded-lg px-2.5 text-metadata font-semibold transition-colors has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-1 has-[:focus-visible]:outline-focus sm:px-3 md:min-h-9 ${
                    type === option ? "bg-surface text-primary shadow-xs ring-1 ring-border" : "text-secondary hover:text-primary"
                  }`}
                >
                  <input
                    type="radio"
                    name={`${ids.input}-type`}
                    value={option}
                    checked={type === option}
                    onChange={() => setType(option)}
                    className="sr-only"
                  />
                  {t(`content.type.${option}`)}
                </label>
              ))}
            </div>
          </fieldset>
          <div className="flex w-full min-w-0 flex-wrap items-center gap-2 sm:w-auto sm:flex-none">
            <Button
              disabled={aiUnavailable || running}
              pending={Boolean(generation?.pending)}
              type="submit"
              className="w-full whitespace-nowrap sm:w-auto sm:flex-none"
            >
              <SparkIcon className="text-base" />
              <span>{generation?.pending ? t("content.generate.submitting") : t("content.actions.newDraft")}</span>
            </Button>
            {trimmed !== "" && !aiUnavailable ? (
              <Button
                variant="ghost"
                disabled={running}
                onClick={() => {
                  onStart("ai", type, trimmed);
                  setObjective("");
                }}
                className="flex-1 px-2.5 whitespace-nowrap hover:bg-surface/70 sm:flex-none sm:px-3"
              >
                <span>{t("content.composer.addNote")}</span>
              </Button>
            ) : null}
            <Button
              variant="ghost"
              disabled={running}
              onClick={() => onStart("blank", type)}
              className="flex-1 px-2.5 whitespace-nowrap hover:bg-surface/70 sm:flex-none sm:px-3"
            >
              <PlusIcon className="text-base" />
              <span>{t("content.actions.blankDraft")}</span>
            </Button>
            {onTemplate && !aiUnavailable ? (
              <Button
                variant="ghost"
                disabled={running}
                onClick={() => onTemplate(type)}
                className="flex-1 px-2.5 whitespace-nowrap hover:bg-surface/70 sm:flex-none sm:px-3"
              >
                <ImageIcon className="text-base" />
                <span>{t("content.actions.newFromTemplate")}</span>
              </Button>
            ) : null}
          </div>
        </div>
      </form>
      {generation ? <ComposerGenerationBanner generation={generation} /> : null}
      <div id={ids.hint} className="mt-2.5 flex flex-col gap-1 px-1 text-xs text-secondary lg:flex-row lg:flex-wrap lg:items-center lg:gap-x-2">
        <span>
          {t(
            type === "reel"
              ? "content.reel.manualHint"
              : type === "feed_carousel"
                ? "content.carousel.manualHint"
                : "content.composer.hint",
          )}
        </span>
        {account ? (
          <span className="inline-flex flex-wrap items-center gap-1.5">
            <span aria-hidden="true" className="hidden lg:inline">·</span>
            <span>{t("content.composer.account", { account: `@${account.username ?? account.id}` })}</span>
            {account.is_simulated ? <SimulatedBadge compact /> : null}
          </span>
        ) : accounts.isSuccess ? (
          <span className="inline-flex flex-wrap items-center gap-1.5">
            <span aria-hidden="true" className="hidden lg:inline">·</span>
            <span>{t("content.composer.noAccount")}</span>
          </span>
        ) : null}
      </div>
    </section>
  );
}
