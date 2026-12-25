import { api, h } from "./dom.js";
import { selectPin, showArea, showPins } from "./map.js";
import { buildReview, drawDetail, drawHead, drawList, view, visible } from "./review.js";
import { openSettings } from "./settings.js";
import { TRIAGE } from "./text.js";

const panel = document.getElementById("panel");
const detail = document.getElementById("detail");
const toast = document.getElementById("toast");

let state = null;
let items = [];
let selected = null;
let refs = null;      // null while the settings are open
let timer = null;
let toastTimer = null;

const current = () => items.find((item) => item.id === selected) ?? null;

function say(text, undo) {
  clearTimeout(toastTimer);
  toast.replaceChildren(h("span", null, text), ...(undo ? [h("button", { type: "button", onclick: () => { toast.hidden = true; undo(); } }, "Undo")] : []));
  toast.hidden = false;
  toastTimer = setTimeout(() => { toast.hidden = true; }, 6000);
}

const attempt = (action) => async (...args) => {
  try {
    return await action(...args);
  } catch (error) {
    say(error.message);
    return undefined;
  }
};

function draw() {
  if (!refs) return;
  state.hasResults = items.length > 0;
  drawHead(refs, state, handlers);
  drawList(refs, items, selected, handlers);
  showPins(visible(items), choose);
}

function choose(id, focus = false) {
  selected = id;
  drawDetail(detail, current(), state, handlers);
  drawList(refs, items, selected, handlers);
  selectPin(id, detail.hidden || innerWidth < 860 ? 0 : detail.offsetWidth);
  const row = refs.list.querySelector(".is-active");
  row?.scrollIntoView({ block: "nearest" });
  if (focus) row?.querySelector(".row").focus({ preventScroll: true });
}

async function decide(id, status) {
  const item = items.find((entry) => entry.id === id);
  if (!item || item.triage === status) return;
  const before = item.triage;
  // Move on to the next one, so a list can be reviewed without going back to it.
  const list = visible(items);
  const place = list.indexOf(item);
  const next = list[place + 1] ?? list[place - 1] ?? null;
  await api("/api/triage", { id, status });
  item.triage = status;
  if (selected === id) selected = next?.id ?? null;
  draw();
  choose(selected);
  say(`${item.name} ${TRIAGE[status].done}.`, attempt(async () => {
    await api("/api/triage", { id, status: before });
    item.triage = before;
    draw();
    choose(id);
  }));
}

const handlers = {
  onChange: draw,
  onTab: (key) => { view.triage = key; view.shown = 100; selected = null; draw(); choose(null); refs.list.parentElement.scrollTop = 0; },
  onSelect: (id) => choose(id === selected ? null : id),
  onDecide: attempt(decide),
  onClose: () => choose(null),
  onClear: () => { Object.assign(view, { text: "", category: "", presence: "without" }); showReview(); },
  onNote: attempt(async (id, note) => { await api("/api/triage", { id, note }); items.find((item) => item.id === id).note = note; }),
  onExport: attempt(async (format) => {
    const ids = visible(items).map((item) => item.id);
    if (!ids.length) { say("This list is empty."); return; }
    const link = h("a", { href: URL.createObjectURL(await api("/api/export", { format, ids })), download: `businesses.${format}` });
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 10000);
  }),
  onEdit: showSettings,
  onSearch: attempt(async () => { state = await api("/api/run", {}); draw(); follow(); }),
  onStop: attempt(async () => { state = await api("/api/stop", {}); await refresh(); }),
};

async function refresh() {
  items = await api("/api/businesses");
  if (selected && !current()) selected = null;
  draw();
}

/** While a search runs, show its progress and the businesses as they arrive. */
function follow() {
  clearTimeout(timer);
  timer = setTimeout(async () => {
    try {
      const saved = state.run.progress.saved;
      state = await api("/api/state");
      if (!refs) { /* the settings are open: keep following quietly */ }
      else if (state.run.progress.saved !== saved || !state.run.running) await refresh();
      else drawHead(refs, state, handlers);
      if (state.run.running) follow();
    } catch (error) {
      say(error.message);
    }
  }, 1200);
}

function showSettings() {
  refs = null;
  selected = null;
  drawDetail(detail, null, state, handlers);
  showPins([], choose);
  openSettings(panel, state, {
    onCancel: showReview,
    onSaved: attempt(async (next, search) => {
      state = next;
      await showReview();
      if (search) await handlers.onSearch();
      else say("Search saved.");
    }),
  });
}

async function showReview() {
  const { geo } = state.settings.values;
  showArea({ lat: geo.center_lat, lon: geo.center_lon, radius: geo.radius_m }, true);
  refs = buildReview(panel, handlers);
  await refresh();
}

document.addEventListener("keydown", (event) => {
  if (!refs || event.metaKey || event.ctrlKey || event.altKey) return;
  if (event.target.closest("input, textarea, select")) {
    if (event.key === "Escape") event.target.blur();
    return;
  }
  const list = visible(items);
  const place = list.findIndex((item) => item.id === selected);
  const status = Object.keys(TRIAGE).find((key) => TRIAGE[key].key === event.key.toLowerCase());
  if (["ArrowDown", "j"].includes(event.key)) choose(list[Math.min(place + 1, list.length - 1)]?.id ?? null, true);
  else if (["ArrowUp", "k"].includes(event.key)) choose(list[Math.max(place - 1, 0)]?.id ?? null, true);
  else if (event.key === "Escape") choose(null);
  else if (event.key === "/") refs.search.focus();
  else if (status && selected) handlers.onDecide(selected, status);
  else return;
  event.preventDefault();
});

attempt(async () => {
  state = await api("/api/state");
  if (state.settings.problems.length) showSettings();
  else await showReview();
  if (state.run.running) follow();
})();
