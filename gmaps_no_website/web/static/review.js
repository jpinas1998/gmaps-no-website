// The list of businesses and the detail of the selected one.
import { external, h, icon, metres, number, safeUrl } from "./dom.js";
import { hoverPin } from "./map.js";
import { SOURCES, TRIAGE, otherFindings, presenceText, reason } from "./text.js";

const PAGE = 100;
const WITHOUT = ["none", "social", "broken"];
const PRESENCES = [
  ["without", "No working website"], ["none", "No website"], ["social", "Only social media"],
  ["broken", "Website down"], ["own", "Has a website"], ["all", "Everything"],
];

export const view = { triage: "review", presence: "without", category: "", sort: "score", text: "", outside: false, shown: PAGE };

const matches = (item) => (view.outside || item.inside)
  && (view.presence === "all" || (view.presence === "without" ? WITHOUT.includes(item.presence) : item.presence === view.presence))
  && (!view.category || item.category === view.category)
  && (!view.text || `${item.name} ${item.address}`.toLowerCase().includes(view.text.toLowerCase()));

export function visible(items) {
  const order = view.sort === "distance"
    ? (a, b) => a.distance - b.distance
    : (a, b) => b.score - a.score || a.distance - b.distance;
  return items.filter((item) => item.triage === view.triage && matches(item)).sort(order);
}

const plate = (score) => h("span", { className: `plate${score > 0 ? "" : " is-empty"}`, title: `Score ${score}` }, String(score));

function select(name, options, onChange) {
  const el = h("select", { "aria-label": name, onchange: () => onChange(el.value) },
    options.map(([value, text]) => h("option", { value }, text)));
  return el;
}

/** Build the parts that stay in place, so typing or scrolling is never interrupted. */
export function buildReview(panel, handlers) {
  const change = (key) => (value) => { view[key] = value; view.shown = PAGE; handlers.onChange(); };
  const refs = {
    title: h("h1"), summary: h("p", { className: "lead" }), run: h("div", { className: "run" }),
    tabs: h("div", { className: "tabs", role: "group", "aria-label": "Your decision" }),
    search: h("input", { type: "search", placeholder: "Filter by name or street", "aria-label": "Filter by name or street",
      value: view.text, oninput: (event) => change("text")(event.target.value) }),
    presence: select("Website", PRESENCES, change("presence")),
    category: select("Category", [["", "All categories"]], change("category")),
    sort: select("Order", [["score", "Best score first"], ["distance", "Nearest first"]], change("sort")),
    list: h("ul", { className: "list" }), end: h("div", { className: "end" }),
  };
  refs.presence.value = view.presence;
  refs.sort.value = view.sort;
  const exportMenu = h("details", { className: "menu" }, h("summary", null, "Export"),
    h("div", null, ...["csv", "xlsx"].map((format) => h("button", { type: "button", onclick: () => {
      exportMenu.open = false;
      handlers.onExport(format);
    } }, format === "csv" ? "This list as CSV" : "This list as Excel"))));
  panel.replaceChildren(h("div", { className: "review" },
    h("header", { className: "bar" }, h("span", { className: "brand" }, "gmaps-no-website"),
      h("div", { className: "inline" }, exportMenu,
        h("button", { type: "button", className: "quiet", onclick: handlers.onEdit }, "Edit search"))),
    h("div", { className: "head" }, refs.title, refs.summary, refs.run),
    refs.tabs,
    h("div", { className: "filters" }, refs.search, refs.presence, refs.category, refs.sort),
    h("div", { className: "scroll" }, refs.list, refs.end)));
  return refs;
}

export function drawHead(refs, state, handlers) {
  const { values } = state.settings;
  refs.title.textContent = values.city;
  refs.summary.textContent = `${metres(values.geo.radius_m)} around your point, on ${SOURCES[values.source ?? "maps"]}`;
  const { running, stopped, exit_code: code, progress } = state.run;
  if (running) {
    const total = progress.to_process ?? 0;
    const analysing = progress.phase === "analysing" && total > 0;
    const what = progress.category || "businesses";
    refs.run.replaceChildren(
      h("div", { className: "progress-text" },
        h("strong", null, analysing ? `Checking ${progress.processed} of ${total}` : `Looking for ${what}`),
        h("span", null, progress.categories > 1 && progress.category
          ? `${analysing ? `${what}, ` : ""}category ${progress.category_number} of ${progress.categories}` : ""),
        h("button", { type: "button", className: "quiet", onclick: handlers.onStop }, "Stop")),
      h("progress", analysing ? { max: total, value: progress.processed, "aria-label": "Progress" } : { "aria-label": "Progress" }));
    return;
  }
  let note = "";
  let failed = false;
  if (stopped) note = `Search stopped. ${number(progress.saved ?? 0)} new businesses kept.`;
  else if (progress.error) { note = progress.error; failed = true; }
  else if (progress.phase === "finished") {
    note = progress.saved ? `Search finished with ${number(progress.saved)} new businesses.` : "Search finished. Nothing new inside your circle.";
    if (progress.limit_reached) note += " It stopped at your limit; search again to go on.";
    if (progress.failed) note += ` ${number(progress.failed)} could not be read.`;
  } else if (code) { note = "The search could not finish. The terminal shows why."; failed = true; }
  refs.run.replaceChildren(
    h("button", { type: "button", className: state.hasResults ? "" : "primary", onclick: handlers.onSearch }, state.hasResults ? "Search again" : "Search this area"),
    note && h("p", { className: failed ? "note is-error" : "note", role: "status" }, note));
}

export function drawList(refs, items, selected, handlers) {
  const inScope = items.filter(matches);
  refs.tabs.replaceChildren(...Object.entries(TRIAGE).map(([key, { tab }]) => h("button", {
    type: "button", "aria-pressed": String(view.triage === key), onclick: () => handlers.onTab(key),
  }, tab, h("span", { className: "count" }, number(inScope.filter((item) => item.triage === key).length)))));

  const categories = [...new Set(items.map((item) => item.category))].sort();
  if (refs.category.options.length !== categories.length + 1) {
    refs.category.replaceChildren(h("option", { value: "" }, "All categories"), ...categories.map((name) => h("option", { value: name }, name)));
    refs.category.value = view.category;
  }

  const shown = visible(items);
  refs.list.replaceChildren(...shown.slice(0, view.shown).map((item) => row(item, item.id === selected, handlers)));

  const outside = items.filter((item) => !item.inside).length;
  refs.end.replaceChildren(...[
    shown.length === 0 && emptyMessage(items, handlers),
    shown.length > view.shown && h("button", { type: "button", onclick: () => { view.shown += PAGE; handlers.onChange(); } }, `Show ${number(Math.min(PAGE, shown.length - view.shown))} more`),
    outside > 0 && h("button", { type: "button", className: "link", onclick: () => { view.outside = !view.outside; handlers.onChange(); } },
      view.outside ? "Hide results outside your circle" : `Show ${number(outside)} saved results outside your circle`),
  ].filter(Boolean));
}

function emptyMessage(items, handlers) {
  if (items.length === 0) return h("p", { className: "empty" }, "Nothing here yet. Search this area to see which businesses have no website.");
  if (view.text || view.category || view.presence !== "without") {
    return h("div", { className: "empty" }, h("p", null, "Nothing matches these filters."),
      h("button", { type: "button", onclick: handlers.onClear }, "Clear filters"));
  }
  return h("p", { className: "empty" }, {
    review: "All reviewed. Search again or widen the circle to find more.",
    shortlisted: "Your shortlist is empty. Add businesses from “To review”.",
    contacted: "Nobody contacted yet. Mark businesses here so you do not write twice.",
    discarded: "Nothing discarded.",
  }[view.triage]);
}

function row(item, active, handlers) {
  const quick = (status, name) => item.triage !== status && h("button", {
    type: "button", className: "quick", title: `${TRIAGE[status].action} (${TRIAGE[status].key.toUpperCase()})`,
    "aria-label": `${TRIAGE[status].action}: ${item.name}`, onclick: () => handlers.onDecide(item.id, status),
  }, icon(name));
  return h("li", { className: active ? "is-active" : "", "data-id": item.id, onmouseenter: () => hoverPin(item.id, true), onmouseleave: () => hoverPin(item.id, false) },
    h("button", { type: "button", className: "row", "aria-current": active ? "true" : null, onclick: () => handlers.onSelect(item.id) },
      plate(item.score),
      h("span", { className: "row-text" }, h("span", { className: "row-name" }, item.name),
        h("span", { className: `row-state is-${item.presence}` }, icon(item.presence), presenceText(item),
          h("span", { className: "row-kind" }, item.kind))),
      h("span", { className: "row-distance" }, metres(item.distance))),
    h("span", { className: "row-actions" }, quick("shortlisted", "star"), quick("discarded", "cross")));
}

const STATEMENTS = {
  none: (source) => source === "osm" ? "OpenStreetMap lists no website, but it may have one." : "Google Maps shows no website.",
  social: () => "Its website link goes to social media.",
  broken: () => "Its website does not load.",
  own: () => "It has its own website.",
};

export function drawDetail(panel, item, state, handlers) {
  if (!item) {
    panel.hidden = true;
    panel.replaceChildren();
    return;
  }
  const source = state.settings.values.source ?? "maps";
  const website = safeUrl(item.website);
  const page = safeUrl(item.source_url);
  const extra = otherFindings(item);
  const check = `https://www.google.com/search?q=${encodeURIComponent(`${item.name} ${state.settings.values.city}`)}`;
  const saved = h("span", { className: "hint", role: "status" });
  const note = h("textarea", { id: "note", rows: 3, maxlength: 5000, value: item.note, onchange: async () => {
    await handlers.onNote(item.id, note.value);
    saved.textContent = "Saved";
  }, oninput: () => { saved.textContent = ""; } });
  const fact = (name, value) => value && h("div", null, h("dt", null, name), h("dd", null, value));

  panel.replaceChildren(
    h("div", { className: "detail-body" },
      h("button", { type: "button", className: "close", "aria-label": "Close", onclick: handlers.onClose }, icon("cross")),
      h("h2", null, item.name),
      h("p", { className: "lead" }, [item.kind, `${metres(item.distance)} away`, item.rating && `rated ${item.rating}`].filter(Boolean).join(", ")),
      h("p", { className: `statement is-${item.presence}` }, icon(item.presence), h("span", null, STATEMENTS[item.presence](source),
        website && [" ", external(website, new URL(website).hostname.replace(/^www\./, ""))])),
      h("section", null, h("h3", null, "Why this score", plate(item.score)),
        item.reasons.length
          ? h("ul", { className: "reasons" }, item.reasons.map(reason).map(({ points, text }) => h("li", null, h("span", null, text), h("span", { className: "points" }, points > 0 ? `+${points}` : `−${-points}`))))
          : h("p", { className: "hint" }, "Nothing adds points: its website looks fine."),
        extra.length > 0 && h("p", { className: "hint" }, `Also found: ${extra.join(", ").toLowerCase()}.`)),
      h("dl", null,
        fact("Phone", item.phone && h("a", { href: `tel:${item.phone.replace(/[^\d+]/g, "")}` }, item.phone)),
        fact("Address", item.address), fact("Hours", item.schedule)),
      h("div", { className: "links" }, page && external(page, `Open in ${SOURCES[source]}`, "button"),
        item.presence !== "own" && external(check, "Search the web for it", "button")),
      h("div", { className: "field" }, h("label", { for: "note" }, "Your note", saved), note)),
    h("footer", { className: "decide" }, ["shortlisted", "contacted", "discarded", "review"].filter((s) => s !== item.triage)
      .map((status, i) => h("button", { type: "button", className: i === 0 && status !== "review" ? "primary" : "", onclick: () => handlers.onDecide(item.id, status) },
        TRIAGE[status].action, h("kbd", null, TRIAGE[status].key.toUpperCase())))));
  panel.hidden = false;
}
