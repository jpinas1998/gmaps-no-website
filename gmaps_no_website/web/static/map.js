/* global L */
import { shape } from "./dom.js";

const map = L.map("map", { zoomControl: false, attributionControl: false }).setView([20, 0], 2);
L.control.zoom({ position: "bottomright" }).addTo(map);
L.control.attribution({ position: "bottomleft", prefix: false }).addTo(map);
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors',
}).addTo(map);
new ResizeObserver(() => map.invalidateSize()).observe(map.getContainer());

const WORLD = [[-89, -540], [-89, 540], [89, 540], [89, -540]];
const markers = new Map();
let area = null;
let shade = null;
let edge = null;
let handle = null;
let selected = null;

function ring({ lat, lon, radius }) {
  const latitude = radius / 111195;
  const longitude = latitude / Math.cos((lat * Math.PI) / 180);
  return Array.from({ length: 96 }, (_, i) => {
    const angle = (i / 96) * 2 * Math.PI;
    return [lat + latitude * Math.sin(angle), lon + longitude * Math.cos(angle)];
  });
}

/** Draw the search circle and fade everything outside it. */
export function showArea(next, fit = false) {
  area = next;
  if (!area) return;
  const circle = ring(area);
  if (shade) {
    shade.setLatLngs([WORLD, circle]);
    edge.setLatLngs(circle);
  } else {
    shade = L.polygon([WORLD, circle], { className: "map-shade", smoothFactor: 0, stroke: false, interactive: false }).addTo(map);
    edge = L.polygon(circle, { className: "map-edge", smoothFactor: 0, fill: false, interactive: false }).addTo(map);
  }
  handle?.setLatLng([area.lat, area.lon]);
  if (fit) map.fitBounds(L.latLngBounds(circle), { padding: [36, 36], animate: false });
}

/** Let the person place the point by clicking or dragging. */
export function editArea(onMove) {
  const move = (event) => onMove(event.latlng ?? event.target.getLatLng());
  map.on("click", move);
  map.getContainer().classList.add("is-editing");
  handle = L.marker(area ? [area.lat, area.lon] : [0, 0], {
    draggable: true, keyboard: false, opacity: area ? 1 : 0,
    icon: L.divIcon({ className: "map-handle", iconSize: [28, 28] }),
  }).on("drag", move).addTo(map);
  return () => {
    map.off("click", move);
    map.getContainer().classList.remove("is-editing");
    handle?.remove();
    handle = null;
  };
}

export const revealHandle = () => handle?.setOpacity(1);

function dress(marker, item) {
  const active = item.id === selected;
  marker.setIcon(L.divIcon({
    className: `map-pin is-${item.triage}${active ? " is-active" : ""}`,
    html: active ? `<span class="plate">${Number(item.score)}</span>` : shape(item.presence),
    iconSize: active ? [42, 34] : [20, 20],
  }));
  marker.setZIndexOffset(active ? 1000 : 0);
}

export function showPins(items, onSelect) {
  const wanted = new Set(items.map((item) => item.id));
  for (const [id, { marker }] of markers) {
    if (!wanted.has(id)) {
      marker.remove();
      markers.delete(id);
    }
  }
  for (const item of items) {
    let entry = markers.get(item.id);
    if (!entry) {
      const marker = L.marker([item.lat, item.lon], {
        title: item.name, alt: item.name, keyboard: false, icon: L.divIcon({ className: "map-pin" }),
      })
        .on("click", () => onSelect(item.id)).addTo(map);
      entry = { marker };
      markers.set(item.id, entry);
    }
    if (entry.triage !== item.triage || entry.presence !== item.presence || !entry.item) dress(entry.marker, item);
    Object.assign(entry, { item, triage: item.triage, presence: item.presence });
  }
}

export function selectPin(id, room = 0) {
  const previous = selected;
  selected = id;
  for (const key of [previous, id]) {
    const entry = markers.get(key);
    if (entry) dress(entry.marker, entry.item);
  }
  const entry = markers.get(id);
  if (entry) {
    map.panInside(entry.marker.getLatLng(), {
      paddingTopLeft: [40, 60], paddingBottomRight: [room + 40, 60],
    });
  }
}

export function hoverPin(id, on) {
  markers.get(id)?.marker.getElement()?.classList.toggle("is-hovered", on);
}
