// What each code means, in plain words.

const REASONS = {
  no_website: "No website",
  website_not_listed: "No website listed",
  only_instagram: "Only on Instagram",
  social_only: "Only on social media",
  broken_website: "The website does not load",
  not_responsive: "Not adapted to phones",
  no_https: "Not secure (no HTTPS)",
  no_form: "No contact form",
  no_cta: "No link to call, email or message",
  no_seo_metadata: "No title or description",
  outdated_copyright: "Old copyright notice",
  slow_website: "Slow to load",
  many_reviews: "Many reviews",
  high_rating: "Very well rated",
  franchise: "Belongs to a chain",
  permanently_closed: "Permanently closed",
  no_favicon: "No icon",
  no_sitemap: "No sitemap",
  no_robots: "No robots.txt",
  unverifiable_website: "It blocks automatic checks",
};
const NETWORKS = { only_facebook: "Facebook", only_instagram: "Instagram", only_tiktok: "TikTok",
  only_linktree: "Linktree", only_whatsapp: "WhatsApp", only_twitter: "X", only_youtube: "YouTube" };

export const SOURCES = { maps: "Google Maps", osm: "OpenStreetMap" };

export function presenceText(item) {
  if (item.presence === "social") {
    const network = item.flags.map((flag) => NETWORKS[flag]).find(Boolean);
    return network ? `Only on ${network}` : "Only on social media";
  }
  return { none: "No website", broken: "Website down", own: "Has a website" }[item.presence];
}

/** "+50 no_website" becomes { points: 50, text: "No website" }. */
export function reason(value) {
  const [, points, code] = value.match(/^([+-]?\d+) (.+)$/) ?? [null, "0", value];
  return { code, points: Number(points), text: REASONS[code] ?? code };
}

/** Findings that add no points, so they are not in the breakdown. */
export function otherFindings(item) {
  const scored = new Set(item.reasons.map((r) => reason(r).code));
  return item.flags.filter((flag) => REASONS[flag] && !scored.has(flag) && flag !== "social_only")
    .map((flag) => REASONS[flag]);
}

export const TRIAGE = {
  review: { tab: "To review", action: "Back to review", done: "moved back to review", key: "r" },
  shortlisted: { tab: "Shortlist", action: "Shortlist", done: "added to your shortlist", key: "s" },
  contacted: { tab: "Contacted", action: "Mark as contacted", done: "marked as contacted", key: "c" },
  discarded: { tab: "Discarded", action: "Discard", done: "discarded", key: "x" },
};
