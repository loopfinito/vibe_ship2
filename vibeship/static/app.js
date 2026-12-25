// Live view of the world: reads /world every second and animates in between.

const POLL_MS = 1000;
const QUEUE_SHOWN = 5;
const SLOTS = 3;
const MARGIN = { x: 80, y: 85 };
const SVG = "http://www.w3.org/2000/svg";

const $ = (id) => document.getElementById(id);
const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");

let world = null;
let receivedAt = 0;
let online = false;
let selected = null; // "planet-1" or "ship-1"
let view = null;
const slots = new Map(); // planet id -> ship id or null, for each slot

// ---- Helpers ----

function svg(tag, attributes = {}, parent = null) {
  const node = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  parent?.append(node);
  return node;
}

function setText(node, text) {
  if (node.textContent !== text) node.textContent = text;
}

function html(tag, className, parent) {
  const node = document.createElement(tag);
  node.className = className;
  parent?.append(node);
  return node;
}

// Keep one node per key, so that focus and clicks survive updates.
function sync(nodes, keys, create) {
  const wanted = new Set(keys);
  for (const [key, node] of nodes) {
    if (!wanted.has(key)) {
      node.remove();
      nodes.delete(key);
    }
  }
  for (const key of keys) if (!nodes.has(key)) nodes.set(key, create(key));
}

const planetById = (id) => world.planets.find((planet) => planet.id === id);
const shipById = (id) => world.ships.find((ship) => ship.id === id);
const shipNames = (ids) => ids.map((id) => shipById(id).name).join(", ");
const place = (item) => `${item.x},${item.y}`;

function number(value) {
  if (Math.abs(value) >= 1e7) return value.toExponential(1);
  return String(Number(value.toFixed(1)));
}

// ---- State between two readings ----

function elapsed() {
  if (reducedMotion.matches) return 0;
  // Without news from the server, stop guessing after two readings.
  return Math.min(performance.now() - receivedAt, 2 * POLL_MS) / 1000;
}

function shipPosition(ship, dt) {
  if (ship.status !== "travelling" || ship.seconds_left === null) return ship;
  const target = planetById(ship.planet_id);
  const done = ship.seconds_left > 0 ? Math.min(1, dt / ship.seconds_left) : 1;
  return {
    x: ship.x * (1 - done) + target.x * done,
    y: ship.y * (1 - done) + target.y * done,
  };
}

function updateSlots() {
  for (const { id, port } of world.planets) {
    const docked = new Set(port.docked);
    const old = slots.get(id) ?? Array(SLOTS).fill(null);
    const kept = old.map((ship) => (docked.delete(ship) ? ship : null));
    const arriving = [...docked];
    slots.set(id, kept.map((ship) => ship ?? arriving.shift() ?? null));
  }
}

// ---- Map ----

// Coordinates are halved so that even the largest numbers do not overflow.
function fitView() {
  const { width, height } = $("map").getBoundingClientRect();
  const points = [...world.planets, ...world.ships.filter((ship) => ship.x !== null)];
  if (!points.length || !width) return null;
  const range = (values) => {
    const min = values.reduce((a, b) => Math.min(a, b));
    const max = values.reduce((a, b) => Math.max(a, b));
    return { middle: (min + max) / 2, span: max - min };
  };
  const x = range(points.map((point) => point.x / 2));
  const y = range(points.map((point) => point.y / 2));
  const scale = Math.min(
    x.span ? Math.max(40, width - 2 * MARGIN.x) / x.span : Infinity,
    y.span ? Math.max(40, height - 2 * MARGIN.y) / y.span : Infinity,
  );
  return { width, height, x, y, scale: Number.isFinite(scale) ? scale : 0 };
}

const toScreen = ({ x, y }) => ({
  x: view.width / 2 + (x / 2 - view.x.middle) * view.scale,
  y: view.height / 2 - (y / 2 - view.y.middle) * view.scale,
});

function drawGrid() {
  const grid = $("grid");
  grid.replaceChildren();
  const pixelsPerUnit = view.scale / 2;
  const rough = 110 / pixelsPerUnit;
  if (!Number.isFinite(rough) || rough > 1e12 || rough < 1e-6) return;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].find((factor) => factor * power >= rough) * power;
  const lines = (middle, size, draw) => {
    const reach = size / 2 / pixelsPerUnit;
    const first = Math.ceil((middle * 2 - reach) / step);
    const last = Math.floor((middle * 2 + reach) / step);
    if (last - first > 100) return;
    for (let i = first; i <= last; i++) draw(i * step);
  };
  const label = (value) => String(Number(value.toPrecision(10)));
  lines(view.x.middle, view.width, (value) => {
    const { x } = toScreen({ x: value, y: 0 });
    svg("line", { x1: x, x2: x, y1: 0, y2: view.height }, grid);
    if (x > 50) {
      svg("text", { x, y: view.height - 8, class: "x" }, grid).textContent = label(value);
    }
  });
  lines(view.y.middle, view.height, (value) => {
    const { y } = toScreen({ x: 0, y: value });
    svg("line", { x1: 0, x2: view.width, y1: y, y2: y }, grid);
    if (y < view.height - 30) {
      svg("text", { x: 8, y: y - 4, class: "y" }, grid).textContent = label(value);
    }
  });
}

const markers = new Map(); // place -> node; planets at the same place share one
const shipNodes = new Map();
const pathNodes = new Map();

function slotOffset(index, count) {
  const angle = (index / count) * 2 * Math.PI - Math.PI / 2;
  return { x: 27 * Math.cos(angle), y: 27 * Math.sin(angle) };
}

function drawPlanets() {
  const places = Map.groupBy(world.planets, place);
  // The key includes the ids, as the number of slots depends on the planets.
  const keys = new Map(
    [...places.values()].map((planets) => [planets.map(({ id }) => id).join(), planets]),
  );
  sync(markers, [...keys.keys()], (key) => {
    const count = keys.get(key).length * SLOTS;
    const node = svg("g", { class: "planet" }, $("planets"));
    svg("circle", { r: 38, fill: "transparent" }, node);
    svg("circle", { r: 14, class: "body" }, node);
    for (let i = 0; i < count; i++) {
      const { x, y } = slotOffset(i, count);
      svg("circle", { cx: x, cy: y, r: 7, class: "slot" }, node);
    }
    svg("text", { y: 54, class: "label" }, node);
    svg("text", { x: QUEUE_SHOWN * 9 + 4, y: -42, class: "more" }, node);
    // Clicking again goes to the next planet at the same place.
    node.addEventListener("click", () => {
      const ids = key.split(",").map((id) => `planet-${id}`);
      select(ids[(ids.indexOf(selected) + 1) % ids.length]);
    });
    return node;
  });
  for (const [key, planets] of keys) {
    const node = markers.get(key);
    const { x, y } = toScreen(planets[0]);
    node.setAttribute("transform", `translate(${x} ${y})`);
    node.classList.toggle("selected", planets.some(({ id }) => selected === `planet-${id}`));
    const name = planets.map((planet) => planet.name).join(" · ");
    setText(node.querySelector(".label"), name.length > 20 ? `${name.slice(0, 19)}…` : name);
    const queued = planets.reduce((sum, planet) => sum + planet.port.queue.length, 0);
    const hidden = queued - QUEUE_SHOWN;
    setText(node.querySelector(".more"), hidden > 0 ? `+${hidden}` : "");
  }
}

// Where each docked, waiting or idle ship is drawn around its planet, in pixels.
function parkingOffsets() {
  const offsets = new Map();
  for (const planets of Map.groupBy(world.planets, place).values()) {
    const taken = planets.flatMap((planet) => slots.get(planet.id));
    taken.forEach((id, i) => id !== null && offsets.set(id, slotOffset(i, taken.length)));
    const queue = planets.flatMap((planet) => planet.port.queue);
    const shown = Math.min(queue.length, QUEUE_SHOWN);
    queue.slice(0, shown).forEach((id, i) => {
      offsets.set(id, { x: (i - (shown - 1) / 2) * 18, y: -46 });
    });
    for (const ship of world.ships) {
      if (ship.status === "idle" && place(ship) === place(planets[0])) {
        offsets.set(ship.id, { x: 42, y: 22 });
      }
    }
  }
  return offsets;
}

function drawShips() {
  const dt = elapsed();
  const offsets = parkingOffsets();
  const visible = world.ships.filter(
    (ship) => ship.x !== null && (ship.status !== "waiting" || offsets.has(ship.id)),
  );
  sync(shipNodes, visible.map((ship) => ship.id), (id) => {
    const node = svg("g", {}, $("ships"));
    svg("title", {}, node);
    svg("circle", { r: 11, class: "hit" }, node);
    svg("path", { d: "M8 0-6 5.5-3 0-6-5.5z", class: "hull" }, node);
    svg("text", { y: -14 }, node);
    node.addEventListener("click", () => select(`ship-${id}`));
    return node;
  });

  const labels = [];
  const paths = new Map();
  // The selected ship comes first, so that its name is always shown.
  visible.sort((a, b) => (selected === `ship-${b.id}`) - (selected === `ship-${a.id}`));
  for (const ship of visible) {
    const node = shipNodes.get(ship.id);
    const isSelected = selected === `ship-${ship.id}`;
    const offset = offsets.get(ship.id) ?? { x: 0, y: 0 };
    const at = toScreen(shipPosition(ship, dt));
    let angle = -90;
    if (ship.status === "travelling") {
      const target = toScreen(planetById(ship.planet_id));
      angle = (Math.atan2(target.y - at.y, target.x - at.x) * 180) / Math.PI;
      paths.set(`leg-${ship.id}`, `M${at.x} ${at.y}L${target.x} ${target.y}`);
    }
    if (isSelected && ship.destinations.length > 1) {
      const stops = ship.destinations.map((id) => toScreen(planetById(id)));
      paths.set("route", `M${stops.map(({ x, y }) => `${x} ${y}`).join("L")}Z`);
    }
    const x = at.x + offset.x;
    const y = at.y + offset.y;
    node.setAttribute("class", `ship ${ship.status}${isSelected ? " selected" : ""}`);
    node.setAttribute("transform", `translate(${x} ${y})`);
    node.querySelector(".hull").setAttribute("transform", `rotate(${angle})`);
    setText(node.querySelector("title"), ship.name);

    // Only name ships in flight, and skip names that would overlap another.
    const free = labels.every((label) => Math.abs(label.x - x) > 90 || Math.abs(label.y - y) > 16);
    const named = isSelected || (ship.status === "travelling" && free);
    if (named) labels.push({ x, y });
    const short = ship.name.length > 16 ? `${ship.name.slice(0, 15)}…` : ship.name;
    setText(node.querySelector("text"), named ? short : "");
  }

  sync(pathNodes, [...paths.keys()], (key) =>
    svg("path", { class: key === "route" ? "route" : "leg" }, $("paths")),
  );
  for (const [key, d] of paths) pathNodes.get(key).setAttribute("d", d);
}

// ---- Side panel ----

const items = { planet: new Map(), ship: new Map() };

function shipInfo(ship) {
  const planet = ship.planet_id === null ? "" : planetById(ship.planet_id).name;
  const left = ship.seconds_left === null ? null : Math.max(0, ship.seconds_left - elapsed());
  const time = left === null ? "" : `, ${Math.ceil(left)} s left`;
  switch (ship.status) {
    case "travelling": return `Flying to ${planet}${time}`;
    case "docked": return `Docked at ${planet}${time}`;
    case "waiting": {
      const rank = planetById(ship.planet_id).port.queue.indexOf(ship.id) + 1;
      return `Waiting at ${planet}, #${rank} in queue`;
    }
    default: return ship.x === null ? "Idle, no position yet" : "Idle";
  }
}

function shipDetails(ship) {
  const at = shipPosition(ship, elapsed());
  const route = ship.destinations.map((id) => planetById(id).name).join(" → ");
  return [
    `Speed: ${number(ship.speed)} per second`,
    ship.x === null ? null : `Position: ${number(at.x)}, ${number(at.y)}`,
    `Route: ${route || "none"}`,
  ].filter(Boolean).join("\n");
}

function planetInfo({ port }) {
  const queue = port.queue.length ? `, ${port.queue.length} waiting` : "";
  return `${port.docked.length} of ${SLOTS} slots taken${queue}`;
}

const planetDetails = (planet) => [
  `Position: ${number(planet.x)}, ${number(planet.y)}`,
  `Docked: ${shipNames(planet.port.docked) || "none"}`,
  `Queue: ${shipNames(planet.port.queue) || "empty"}`,
].join("\n");

function drawList(kind, entries, info, details) {
  const list = $(`${kind}-list`);
  sync(items[kind], entries.map((entry) => entry.id), (id) => {
    const row = html("li", "", list);
    const button = html("button", "item", row);
    button.type = "button";
    for (const name of ["name", "info", "details"]) html("span", name, button);
    button.addEventListener("click", () => {
      select(selected === `${kind}-${id}` ? null : `${kind}-${id}`);
    });
    return row;
  });
  for (const entry of entries) {
    const button = items[kind].get(entry.id).firstChild;
    const [name, infoLine, detailLines] = button.children;
    const open = selected === `${kind}-${entry.id}`;
    button.className = `item ${entry.status ?? ""}`;
    button.setAttribute("aria-expanded", open);
    setText(name, entry.name);
    setText(infoLine, info(entry));
    detailLines.hidden = !open;
    if (open) setText(detailLines, details(entry));
  }
  let none = list.querySelector(".none");
  if (!entries.length && !none) {
    none = html("li", "none", list);
    none.textContent = `No ${kind}s yet.`;
  } else if (entries.length) {
    none?.remove();
  }
}

function drawPanel() {
  if (!world) return;
  drawList("planet", world.planets, planetInfo, planetDetails);
  drawList("ship", world.ships, shipInfo, shipDetails);
}

function select(key) {
  selected = key;
  draw();
  if (key) {
    const [kind, id] = key.split("-");
    const row = items[kind].get(Number(id));
    // On narrow screens the list is below the map: do not scroll away from it.
    if (matchMedia("(min-width: 761px)").matches) row?.scrollIntoView({ block: "nearest" });
  }
}

// ---- Main loop ----

function draw() {
  if (!world) return;
  $("empty").hidden = world.planets.length > 0;
  view = fitView();
  if (view) {
    drawGrid();
    drawPlanets();
    drawShips();
  } else {
    $("grid").replaceChildren();
    for (const nodes of [markers, shipNodes, pathNodes]) sync(nodes, [], null);
  }
  drawPanel();
}

function plural(count, word) {
  return `${count} ${word}${count === 1 ? "" : "s"}`;
}

async function poll() {
  try {
    const response = await fetch("/world", { signal: AbortSignal.timeout(5000) });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    world = await response.json();
    receivedAt = performance.now();
    online = true;
  } catch {
    online = false;
  }
  if (online) {
    updateSlots();
    setText($("summary"), `${plural(world.planets.length, "planet")}, ${plural(world.ships.length, "ship")}`);
    draw();
  }
  setText($("connection"), online ? "Live" : "Connection lost, trying again…");
  $("connection").classList.toggle("lost", !online);
  setTimeout(poll, POLL_MS);
}

function animate() {
  if (world && view && !reducedMotion.matches) drawShips();
  requestAnimationFrame(animate);
}

addEventListener("resize", draw);
setInterval(drawPanel, 250);
poll();
animate();
