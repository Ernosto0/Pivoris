import { useId, useState, type Ref } from "react";
import { useTranslation } from "react-i18next";
import type { ContentType as ApiContentType } from "@/api/types";
import { Button } from "@/components/Button";
import { ImageIcon, PlusIcon, SparkIcon } from "@/components/icons";
import { SimulatedBadge } from "@/components/SimulatedBadge";
import { useSocialAccounts } from "@/features/inbox/hooks";
import { useCurrentWorkspace } from "@/features/workspaces/context";
import type { NewContentMode } from "./GenerateSheet";
import { OBJECTIVE_MAX } from "./limits";

type ContentType = ApiContentType;

export type StartContent = (mode: NewContentMode, type: ContentType, objective?: string) => void;

const TYPES: readonly ContentType[] = ["feed_image", "story_image", "feed_carousel", "reel"];

/**
 * The page's one place to start content. A brief typed here opens the existing draft sheet with
 * it filled in (nothing is generated until the owner sends it there); an empty brief opens the
 * sheet as before. A blank draft is the quieter alternative, so the AI is never the only way in.
 */
export function ContentComposer({
  onStart,
  onTemplate,
  inputRef,
}: {
  onStart: StartContent;
  /** Start a new draft from a template image (the type is the composer's feed or story choice). */
  onTemplate?: (type: Exclude<ContentType, "feed_carousel" | "reel">) => void;
  inputRef?: Ref<HTMLInputElement>;
}) {
  const { t } = useTranslation();
  const { workspace } = useCurrentWorkspace();
  const accounts = useSocialAccounts(workspace.id);
  const account = accounts.data?.find((candidate) => candidate.status !== "disconnected") ?? null;
  const ids = { title: useId(), input: useId(), hint: useId() };
  const [objective, setObjective] = useState("");
  const [type, setType] = useState<ContentType>("feed_image");

  return (
    <section aria-labelledby={ids.title} data-testid="content-composer" data-tour="content-composer" className="rounded-2xl bg-assistant p-3 sm:p-4">
      <h2 id={ids.title} className="sr-only">
        {t("content.composer.title")}
      </h2>
      <form
        className="flex flex-col gap-3 lg:flex-row lg:items-center"
        onSubmit={(event) => {
          event.preventDefault();
          if (type === "feed_carousel" || type === "reel") return;
          onStart("ai", type, objective.trim());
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
            onChange={(event) => setObjective(event.target.value)}
            placeholder={t("content.composer.placeholder")}
            aria-describedby={ids.hint}
            autoComplete="off"
            className="min-h-11 min-w-0 flex-1 bg-transparent text-form text-primary placeholder:text-secondary/80 focus:outline-none"
          />
        </div>

        <div className="flex min-w-0 flex-wrap items-center gap-2">
          <fieldset className="flex max-w-full min-w-0">
            <legend className="sr-only">{t("content.composer.typeLabel")}</legend>
            <div className="inline-flex max-w-full flex-wrap rounded-xl bg-surface/70 p-1 ring-1 ring-border/70">
              {TYPES.map((option) => (
                <label
                  key={option}
                  className={`relative inline-flex min-h-11 cursor-pointer md:min-h-9 items-center rounded-lg px-2.5 sm:px-3 text-metadata font-semibold transition-colors has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-1 has-[:focus-visible]:outline-focus ${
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
            <Button disabled={type === "feed_carousel" || type === "reel"} type="submit" className="w-full whitespace-nowrap sm:w-auto sm:flex-none">
              <SparkIcon className="text-base" />
              <span>{t("content.actions.newDraft")}</span>
            </Button>
            <Button variant="ghost" onClick={() => onStart("blank", type)} className="flex-1 px-2.5 whitespace-nowrap hover:bg-surface/70 sm:flex-none sm:px-3">
              <PlusIcon className="text-base" />
              <span>{t("content.actions.blankDraft")}</span>
            </Button>
            {onTemplate && type !== "feed_carousel" && type !== "reel" ? (
              <Button variant="ghost" onClick={() => onTemplate(type)} className="flex-1 px-2.5 whitespace-nowrap hover:bg-surface/70 sm:flex-none sm:px-3">
                <ImageIcon className="text-base" />
                <span>{t("content.actions.newFromTemplate")}</span>
              </Button>
            ) : null}
          </div>
        </div>
      </form>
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
