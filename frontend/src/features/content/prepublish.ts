import type { ContentCheckItem, ContentIssue, ContentItem, ContentType, SocialAccount } from "@/api/types";
import { isGenerating } from "./hooks";
import { CAPTION_MAX_CHARS } from "./limits";

const CAPABILITY_FOR_TYPE: Record<ContentType, string> = {
  feed_image: "publish_feed_image",
  feed_carousel: "publish_feed_carousel",
  story_image: "publish_story_image",
  reel: "publish_reel",
};

/** True when a draft has no usable media attached yet (and AI text generation is not still running). */
export function needsMedia(item: ContentItem): boolean {
  if (item.status !== "draft" || isGenerating(item)) return false;
  if (item.content_type === "feed_carousel") {
    return (item.media_items ?? []).filter((m) => !m.media_deleted).length === 0;
  }
  return !item.media_asset_id || item.media_deleted;
}

/**
 * Client-side mirror of the item-level rules in `backend/app/content/validation.py` so clicking
 * "Schedule" surfaces missing media, caption problems, unbacked claims, or missing account setup
 * inline before opening the final confirmation sheet. The backend 422 on `/submit` remains the
 * final authority.
 */
export function prepublishProblems(
  item: ContentItem,
  accountState?: { loaded: boolean; account: SocialAccount | undefined },
): ContentCheckItem[] {
  const errors: ContentCheckItem[] = [];
  const isStory = item.content_type === "story_image";

  if (item.template_image?.stale) {
    const keys = item.template_image.facts
      .filter((fact) => fact.current_version !== fact.recorded_version || !fact.usable)
      .map((fact) => fact.key);
    const field =
      item.content_type === "feed_carousel"
        ? "media_asset_ids"
        : item.content_type === "reel"
          ? "cover_media_asset_id"
          : "media_asset_id";
    errors.push({ code: "TEMPLATE_IMAGE_STALE", field, params: { keys } });
  }

  if (item.content_type === "feed_carousel") {
    const ready = (item.media_items ?? []).filter((m) => !m.media_deleted);
    if (ready.length === 0) {
      errors.push({ code: "CONTENT_MEDIA_REQUIRED", field: "media_asset_ids", params: {} });
    } else if (ready.length < 2) {
      errors.push({ code: "CAROUSEL_TOO_FEW_ITEMS", field: "media_asset_ids", params: { count: ready.length, min: 2 } });
    }
  } else if (!item.media_asset_id || item.media_deleted) {
    errors.push({ code: "CONTENT_MEDIA_REQUIRED", field: "media_asset_id", params: {} });
  }

  const caption = item.caption?.trim() ?? "";
  if (isStory) {
    if (caption !== "") {
      errors.push({ code: "CAPTION_NOT_ALLOWED", field: "caption", params: {} });
    }
  } else if (caption === "") {
    errors.push({ code: "CAPTION_REQUIRED", field: "caption", params: {} });
  } else if (caption.length > CAPTION_MAX_CHARS) {
    errors.push({
      code: "CAPTION_TOO_LONG",
      field: "caption",
      params: { length: caption.length, max: CAPTION_MAX_CHARS },
    });
  }

  const blockingClaims: ContentIssue[] = item.validation.issues.filter((issue) => !issue.matches_verified);
  if (blockingClaims.length > 0) {
    errors.push({ code: "CLAIM_VALIDATION_FAILED", field: null, params: { issues: blockingClaims } });
  }

  if (accountState?.loaded) {
    const account = accountState.account;
    if (!account || account.status === "disconnected") {
      errors.push({ code: "ACCOUNT_NOT_CONNECTED", field: "social_account_id", params: {} });
    } else {
      const capability = CAPABILITY_FOR_TYPE[item.content_type];
      const capabilities = account.capabilities as Record<string, unknown> | undefined;
      if (capabilities?.[capability] !== true) {
        errors.push({ code: "CAPABILITY_MISSING", field: "social_account_id", params: { capability } });
      }
    }
  }

  return errors;
}
