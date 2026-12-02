import { PageHeader } from "@/components/Layout";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { Button } from "@/components/Button";
import { ErrorMessage } from "@/components/ErrorMessage";
import { SimulatedBadge } from "@/components/SimulatedBadge";
import { useCurrentWorkspace } from "@/features/workspaces/context";
import { AccountStatusBadge } from "./AccountStatusBadge";
import { useErrorText, useLocalTime, useSystemHealth } from "./hooks";

function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-4 rounded-panel border border-border bg-surface p-5 shadow-xs" data-testid={id}>
      <h2 className="text-base font-heading font-semibold text-primary">{title}</h2>
      {children}
    </div>
  );
}

/** A duration in whole seconds, shown in the largest sensible unit. */
function useDuration() {
  const { t } = useTranslation();
  return (seconds: number) => {
    if (seconds < 60) return t("systemHealth.jobs.seconds", { count: seconds });
    if (seconds < 3600)
      return t("systemHealth.jobs.minutes", {
        count: Math.floor(seconds / 60),
      });
    return t("systemHealth.jobs.hours", { count: Math.floor(seconds / 3600) });
  };
}

/**
 * Customer-facing system health (owner and manager): Instagram connection status, recent
 * failed sends or posts with fix links, and queued work in plain words. Operator metrics
 * (webhooks, system-wide signature failures, AI units/cost, daily call limit) live in
 * the operator CLI (`python -m app.cli system-health --slug <slug>`).
 */
export function SystemHealth() {
  const { t } = useTranslation();
  const { workspace } = useCurrentWorkspace();
  const health = useSystemHealth(workspace.id);
  const errorText = useErrorText();
  const localTime = useLocalTime();
  const duration = useDuration();

  const reason = (code: string | null | undefined) => {
    if (!code) return null;
    const { what } = errorText(code);
    return what !== "" ? what : t("systemHealth.unknownError");
  };

  const failureDestination = (type: string) => {
    if (type === "publish_content") return `/w/${workspace.id}/content?tab=problems`;
    if (type === "refresh_token") return `/w/${workspace.id}/more/settings/connections`;
    return `/w/${workspace.id}/inbox?attention=failed`;
  };

  const failureLinkLabel = (type: string) => {
    if (type === "publish_content") return t("home.upcoming.all");
    if (type === "refresh_token") return t("systemHealth.accounts.manage");
    return t("convo.title");
  };

  return (
    <div className="flex flex-col gap-6">
      <PageHeader title={t("systemHealth.title")} description={t("systemHealth.intro")} />

      <div className="flex flex-wrap items-center gap-3">
        <Button variant="secondary" disabled={health.isFetching} onClick={() => void health.refetch()}>
          {health.isFetching ? t("systemHealth.refreshing") : t("systemHealth.refresh")}
        </Button>
        {health.data ? (
          <p className="text-xs text-secondary" data-testid="health-generated-at">
            {t("systemHealth.generatedAt", {
              time: localTime(health.data.generated_at),
            })}
          </p>
        ) : null}
      </div>

      {health.isError ? <ErrorMessage error={health.error} /> : null}
      {health.isPending ? <p className="text-sm text-secondary">{t("common.loading")}</p> : null}

      {health.data ? (
        <div className="grid min-w-0 items-start gap-6 xl:grid-cols-2">
          <Section id="health-accounts" title={t("systemHealth.accounts.title")}>
            {health.data.accounts.length === 0 ? (
              <p className="text-sm text-secondary">{t("systemHealth.accounts.none")}</p>
            ) : null}
            <ul className="flex flex-col divide-y divide-border">
              {health.data.accounts.map((account) => (
                <li key={account.id} className="flex flex-col gap-1.5 py-3" data-testid="health-account">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-medium text-primary">@{account.username ?? account.id}</span>
                    <AccountStatusBadge status={account.status} />
                    {account.is_simulated ? <SimulatedBadge /> : null}
                  </div>
                  {account.last_error_code ? (
                    <span className="text-xs text-danger" data-testid="health-account-error">
                      {reason(account.last_error_code)}
                    </span>
                  ) : null}
                  {account.status === "degraded" && account.degraded_until ? (
                    <span className="text-xs font-medium text-attention">
                      {t("systemHealth.accounts.degradedUntil", {
                        time: localTime(account.degraded_until),
                      })}
                    </span>
                  ) : null}
                  {account.connection_expires_at ? (
                    <span className="text-xs text-secondary">
                      {t("systemHealth.accounts.expires", {
                        time: localTime(account.connection_expires_at),
                      })}
                    </span>
                  ) : null}
                </li>
              ))}
            </ul>
            <div>
              <Link
                to={`/w/${workspace.id}/more/settings/connections`}
                className="text-sm font-medium text-action underline hover:text-action-hover focus-visible:outline-2 focus-visible:outline-focus"
              >
                {t("systemHealth.accounts.manage")}
              </Link>
            </div>
          </Section>

          <Section id="health-operations" title={t("systemHealth.operations.failures")}>
            {health.data.operations.latest_failures.length === 0 ? (
              <p className="text-sm text-secondary">{t("systemHealth.operations.noFailures")}</p>
            ) : (
              <ul className="flex flex-col gap-2 text-sm">
                {health.data.operations.latest_failures.map((failure) => (
                  <li
                    key={failure.id}
                    data-testid="health-failure"
                    className="flex flex-col gap-1 rounded-control border border-border bg-surface-subtle p-3"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2 font-medium text-primary">
                        <span>
                          {t("systemHealth.operations.row", {
                            type: t(`systemHealth.operations.type.${failure.type}`, {
                              defaultValue: failure.type,
                            }),
                            status: t(`systemHealth.operations.status.${failure.status}`, {
                              defaultValue: failure.status,
                            }),
                          })}
                        </span>
                        {failure.is_simulated ? <SimulatedBadge /> : null}
                      </div>
                      <Link
                        to={failureDestination(failure.type)}
                        className="text-xs font-semibold text-action underline hover:text-action-hover focus-visible:outline-2 focus-visible:outline-focus"
                      >
                        {failureLinkLabel(failure.type)}
                      </Link>
                    </div>
                    {failure.last_error_code ? (
                      <span className="text-xs text-danger">{reason(failure.last_error_code)}</span>
                    ) : null}
                    <span className="text-xs text-secondary">{localTime(failure.occurred_at)}</span>
                  </li>
                ))}
              </ul>
            )}
          </Section>

          <Section id="health-jobs" title={t("systemHealth.jobs.title")}>
            <p className="text-sm font-medium text-primary" data-testid="jobs-queued">
              {t("systemHealth.jobs.queuedPlain", { count: health.data.jobs.queued })}
            </p>
            {health.data.jobs.queued > 0 && health.data.jobs.oldest_queued_age_seconds !== null ? (
              <p className="text-xs text-secondary" data-testid="jobs-oldest">
                {t("systemHealth.jobs.oldest")}: {duration(health.data.jobs.oldest_queued_age_seconds)}
              </p>
            ) : null}
          </Section>
        </div>
      ) : null}
    </div>
  );
}
