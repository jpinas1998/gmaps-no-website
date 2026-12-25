// The search area and what to look for. Edits the same file as config/config.yaml.
import { api, external, h, icon } from "./dom.js";
import { editArea, revealHandle, showArea } from "./map.js";

const LEGAL = "https://github.com/jpinas1998/gmaps-no-website/blob/main/LEGAL.md";
const COMMON = ["cafe", "restaurant", "bar", "hairdresser", "dentist", "car repair", "florist", "gym",
  "bakery", "plumber", "electrician", "lawyer"];
const MIN = 20;
const MAX = 25000;

// The slider moves in even steps from streets to cities.
const toRadius = (step) => {
  const value = 50 * (MAX / 50) ** (step / 100);
  const unit = value < 1000 ? 10 : value < 5000 ? 100 : 500;
  return Math.round(value / unit) * unit;
};
const toStep = (radius) => (Math.log(Math.max(radius, 50) / 50) / Math.log(MAX / 50)) * 100;

export function openSettings(panel, state, { onSaved, onCancel }) {
  const { values } = state.settings;
  const { geo } = values;
  const placed = Number.isFinite(geo.center_lat) && Number.isFinite(geo.center_lon);
  const draft = {
    lat: placed ? geo.center_lat : null,
    lon: placed ? geo.center_lon : null,
    radius: geo.radius_m,
    categories: [...(values.categories ?? [])],
  };
  const firstTime = state.settings.problems.length > 0;

  const point = h("p", { className: "hint" });
  const draw = (fit) => {
    point.textContent = draft.lat === null
      ? "No point yet. Click the map to place it."
      : `Point placed at ${draft.lat.toFixed(5)}, ${draft.lon.toFixed(5)}. Click or drag to move it.`;
    if (draft.lat !== null) {
      showArea({ lat: draft.lat, lon: draft.lon, radius: draft.radius }, fit);
      revealHandle();
    }
  };
  const place = (lat, lon, fit) => {
    Object.assign(draft, { lat: Number(lat.toFixed(6)), lon: Number(lon.toFixed(6)) });
    draw(fit);
  };
  const stopEditing = editArea(({ lat, lng }) => place(lat, lng, false));

  // Where
  const message = h("p", { className: "hint", role: "status" });
  const city = h("input", { type: "text", id: "city", required: true, value: values.city ?? "", maxlength: 80 });
  const find = async (event) => {
    event.preventDefault();
    if (!query.value.trim()) return;
    message.textContent = "Searching…";
    try {
      const url = `https://nominatim.openstreetmap.org/search?format=jsonv2&limit=1&q=${encodeURIComponent(query.value)}`;
      const [found] = await (await fetch(url)).json();
      message.textContent = found ? "" : "Nothing found. Try adding the town, or click the map.";
      if (!found) return;
      if (!city.value) city.value = found.name || query.value.trim();
      place(Number(found.lat), Number(found.lon), true);
    } catch {
      message.textContent = "The place search is not available. Click the map instead.";
    }
  };
  // Enter looks for the place; without this it would send the whole form.
  const query = h("input", { type: "search", id: "place", placeholder: "Street, square or town", autocomplete: "off",
    onkeydown: (event) => { if (event.key === "Enter") find(event); } });
  const locate = () => {
    message.textContent = "Waiting for your location…";
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => { message.textContent = ""; place(coords.latitude, coords.longitude, true); },
      () => { message.textContent = "Your browser did not share your location. Click the map instead."; },
    );
  };

  // How far
  const slider = h("input", { type: "range", id: "radius", min: 0, max: 100, step: 1, value: toStep(draft.radius), "aria-describedby": "radius-value" });
  const exact = h("input", { type: "number", id: "radius-value", min: MIN, max: MAX, step: 1, value: Math.round(draft.radius), "aria-label": "Radius in metres" });
  const resize = (radius, fit) => { draft.radius = radius; draw(fit); };
  slider.addEventListener("input", () => { exact.value = toRadius(Number(slider.value)); resize(Number(exact.value), true); });
  exact.addEventListener("input", () => {
    if (exact.checkValidity() && exact.value) { slider.value = toStep(Number(exact.value)); resize(Number(exact.value), true); }
  });

  // What
  const chips = h("div", { className: "chips" });
  const ideas = h("div", { className: "ideas" });
  const addCategory = (text) => {
    for (const value of text.split(",").map((v) => v.trim()).filter(Boolean)) {
      if (!draft.categories.includes(value)) draft.categories.push(value);
    }
    drawCategories();
  };
  const drawCategories = () => {
    chips.replaceChildren(...draft.categories.map((name) => h("span", { className: "chip" }, name,
      h("button", { type: "button", "aria-label": `Remove ${name}`, onclick: () => {
        draft.categories = draft.categories.filter((c) => c !== name);
        drawCategories();
      } }, icon("cross")))));
    ideas.replaceChildren(...COMMON.filter((c) => !draft.categories.includes(c)).slice(0, 7)
      .map((name) => h("button", { type: "button", className: "idea", onclick: () => addCategory(name) }, name)));
  };
  const typed = h("input", { type: "text", id: "category", placeholder: "Type one and press Enter", autocomplete: "off", list: "known", onkeydown: (event) => {
    if (event.key !== "Enter" && event.key !== ",") return;
    event.preventDefault();
    addCategory(typed.value);
    typed.value = "";
  } });
  drawCategories();

  // From where
  const source = (value, title, text) => h("label", { className: "option" },
    h("input", { type: "radio", name: "source", value, checked: (values.source ?? "maps") === value }),
    h("span", null, h("strong", null, title), h("span", { className: "hint" }, text)));

  const limit = h("input", { type: "number", id: "limit", min: 1, max: 2000, required: true, value: values.scraper.max_businesses ?? 100 });
  const tiles = h("input", { type: "number", id: "tiles", min: 1, max: 40, required: true, value: values.scraper.searches_per_category ?? 1 });
  const chains = h("textarea", { id: "chains", rows: 2, placeholder: "One per line" }, (values.scoring.franchise_blocklist ?? []).join("\n"));
  const terms = h("input", { type: "checkbox", id: "terms", checked: values.accept_terms === true });
  const problems = h("div", { className: "problems", role: "alert", hidden: true });

  const save = async (search) => {
    if (typed.value.trim()) { addCategory(typed.value); typed.value = ""; }
    problems.hidden = true;
    try {
      const next = await api("/api/settings", {
        accept_terms: terms.checked,
        city: city.value.trim(),
        geo: { center_lat: draft.lat, center_lon: draft.lon, radius_m: draft.radius },
        categories: draft.categories,
        source: form.elements.source.value,
        scraper: { max_businesses: Number(limit.value), searches_per_category: Number(tiles.value) },
        scoring: { franchise_blocklist: chains.value.split("\n").map((v) => v.trim()).filter(Boolean) },
      });
      stopEditing();
      onSaved(next, search);
    } catch (error) {
      problems.replaceChildren(h("strong", null, "Before you go on:"),
        h("ul", null, [...new Set((error.problems ?? [error.message]).map(readable))].map((text) => h("li", null, text))));
      problems.hidden = false;
      problems.scrollIntoView({ block: "nearest" });
    }
  };

  const form = h("form", { className: "settings", novalidate: true, onsubmit: (event) => { event.preventDefault(); save(true); } },
    h("header", { className: "bar" }, h("span", { className: "brand" }, "gmaps-no-website"),
      !firstTime && h("button", { type: "button", className: "quiet", onclick: () => { stopEditing(); onCancel(); } }, "Cancel")),
    h("div", { className: "scroll" },
      h("h1", null, firstTime ? "Where do you want to look?" : "Edit your search"),
      h("p", { className: "lead" }, "Only businesses inside the circle are analysed."),
      h("div", { className: "field" }, h("label", { for: "place" }, "Find a place"),
        h("div", { className: "inline" }, query, h("button", { type: "button", onclick: find }, "Find")),
        h("button", { type: "button", className: "link", onclick: locate }, "Use my location"), message, point),
      h("div", { className: "field" }, h("label", { for: "radius" }, "Radius"),
        h("div", { className: "inline" }, slider, h("span", { className: "unit" }, exact, "m"))),
      h("div", { className: "field" }, h("label", { for: "city" }, "Name of the area"), city),
      h("div", { className: "field" }, h("label", { for: "category" }, "What to look for"), chips, typed,
        h("datalist", { id: "known" }, state.osm_categories.map((name) => h("option", { value: name }))), ideas),
      h("fieldset", { className: "field" }, h("legend", null, "Source"),
        source("maps", "Google Maps", "More businesses, with ratings. Subject to Google’s terms."),
        source("osm", "OpenStreetMap", "Open data and faster, but less complete.")),
      h("div", { className: "field row-field" }, h("label", { for: "limit" }, "Most businesses per search"), limit),
      h("details", null, h("summary", null, "More options"),
        h("div", { className: "field row-field" }, h("label", { for: "tiles" }, "Searches per category",
          h("span", { className: "hint" }, "More searches find more businesses, but take longer. Google Maps only.")), tiles),
        h("div", { className: "field" }, h("label", { for: "chains" }, "Chains that lose points"), chains),
        h("p", { className: "hint" }, "The points of each finding, the pauses and everything else are explained in ",
          h("code", null, state.config_path), ".")),
      h("label", { className: "terms" }, terms, h("span", null, "I have read the ", external(LEGAL, "terms of use"),
        " and I am responsible for how I use this tool."))),
    h("footer", { className: "actions" }, problems,
      h("div", { className: "inline" }, h("button", { type: "submit", className: "primary" }, "Save and search"),
        h("button", { type: "button", onclick: () => save(false) }, "Save"))));

  panel.replaceChildren(form);
  draw(true);
  if (firstTime) query.focus();
}

/** Turn the messages meant for the file into what to do on this screen. */
function readable(text) {
  if (text.includes("accept_terms")) return "Read the terms and tick the box.";
  if (text.includes("center_l")) return "Place the point on the map.";
  if (text.includes("`city`")) return "Give the area a name.";
  if (text.includes("one category")) return "Add at least one kind of business.";
  return text.replaceAll("`", "");
}
