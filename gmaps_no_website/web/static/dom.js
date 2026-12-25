// Small helpers. Everything that comes from outside is written as text, never as HTML.

export function h(tag, props, ...children) {
  const el = document.createElement(tag);
  for (const [name, value] of Object.entries(props ?? {})) {
    if (value === undefined || value === null || value === false) continue;
    if (name.startsWith("on")) el.addEventListener(name.slice(2), value);
    else if (name === "value") el.value = value;
    else el.setAttribute(name === "className" ? "class" : name, value === true ? "" : value);
  }
  el.append(...children.flat(Infinity).filter((c) => c !== undefined && c !== null && c !== false));
  return el;
}

const SHAPES = {
  // How present each business is on the web, from an empty ring to a full dot.
  none: '<circle cx="10" cy="10" r="6.5" fill="#fff" stroke="currentColor" stroke-width="3"/>',
  social: '<circle cx="10" cy="10" r="6.5" fill="#fff" stroke="currentColor" stroke-width="3"/><path d="M10 3.5a6.5 6.5 0 0 1 0 13z" fill="currentColor"/>',
  broken: '<circle cx="10" cy="10" r="6.5" fill="#fff" stroke="currentColor" stroke-width="3"/><path d="M5.6 14.4l8.8-8.8" stroke="currentColor" stroke-width="3"/>',
  own: '<circle cx="10" cy="10" r="8" fill="currentColor" stroke="#fff"/>',
  star: '<path d="M10 2.8l2.2 4.6 5 .7-3.6 3.5.9 5-4.5-2.4-4.5 2.4.9-5L2.8 8.1l5-.7z" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/>',
  cross: '<path d="M5 5l10 10M15 5L5 15" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>',
};

export const shape = (name) =>
  `<svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true">${SHAPES[name]}</svg>`;

export function icon(name) {
  const holder = h("span", { className: "icon" });
  holder.innerHTML = shape(name);
  return holder;
}

/** Only web addresses become links: other schemes could run code. */
export function safeUrl(value) {
  try {
    const url = new URL(value);
    return ["http:", "https:"].includes(url.protocol) ? url.href : null;
  } catch {
    return null;
  }
}

export const external = (url, text, className) =>
  h("a", { href: url, target: "_blank", rel: "noopener noreferrer", className }, text);

export async function api(path, body) {
  const options = body === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Dashboard": "1" },
    body: JSON.stringify(body),
  };
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new ApiError(["The dashboard is closed. Start it again with gmaps-no-website dashboard."]);
  }
  if (!response.ok) {
    const { problems } = await response.json().catch(() => ({}));
    throw new ApiError(problems ?? ["Something went wrong. The terminal shows why."]);
  }
  return response.headers.get("Content-Type") === "application/json" ? response.json() : response.blob();
}

export class ApiError extends Error {
  constructor(problems) {
    super(problems.join(" "));
    this.problems = problems;
  }
}

export const number = (value) => value.toLocaleString("en");
export const metres = (value) =>
  value < 1000 ? `${value} m` : `${(value / 1000).toLocaleString("en", { maximumFractionDigits: 1 })} km`;
