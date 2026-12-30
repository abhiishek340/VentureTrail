"use strict";
/* The landscape on the first page, the icons and the moving parts. Uses the helpers in app.js.
   The map is drawn here from numbers: every project gets its own terrain from its name. */

const drawn = (name, attrs, ...children) => {
  const node = document.createElementNS($("sprite").namespaceURI, name);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  node.append(...children);
  return node;
};
const icon = (id) => drawn("svg", {class: "icon", "aria-hidden": "true"}, drawn("use", {href: "#i-" + id}));
const calm = matchMedia("(prefers-reduced-motion: reduce)");

/* Smooth noise that is the same every time for the same name. */
function noiseFor(name) {
  let seed = 7;
  for (const c of name) seed = Math.imul(seed ^ c.codePointAt(0), 16777619) >>> 0;
  const at = (x, y) => {
    let n = Math.imul(x, 374761393) + Math.imul(y, 668265263) + seed | 0;
    n = Math.imul(n ^ n >>> 13, 1274126177);
    return ((n ^ n >>> 16) >>> 0) / 4294967295;
  };
  const ease = (t) => t * t * (3 - 2 * t);
  return (x, y) => {
    const i = Math.floor(x), j = Math.floor(y), u = ease(x - i), v = ease(y - j);
    return (at(i, j) * (1 - u) + at(i + 1, j) * u) * (1 - v) + (at(i, j + 1) * (1 - u) + at(i + 1, j + 1) * u) * v;
  };
}

/* Where step t (0 to 1) stands: low on the left, at the summit on the right. */
const spot = (t) => [.05 + .9 * t, .73 - .4 * t ** 1.7 + .04 * Math.sin(t * 10.5)];
const bump = (x, y, cx, cy, sx, sy) => Math.exp(-(((x - cx) / sx) ** 2) - ((y - cy) / sy) ** 2);

const STEP = 3, LEVELS = 30;  // Pixels between two measured points, and how many contour lines there are.
function survey(name, width, height, lane) {
  const noise = noiseFor(name), cols = Math.ceil(width / STEP) + 1, rows = Math.ceil(height / STEP) + 1, land = new Float32Array(cols * rows);
  const px = spot(1)[0], py = lane(1);
  for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) {
    const x = c * STEP / width, y = r * STEP / height, u = c * STEP / 210, v = r * STEP / 210;
    const rough = noise(u, v) * .56 + noise(u * 2.1 + 9, v * 2.1) * .28 + noise(u * 4.3, v * 4.3 + 5) * .11 + noise(u * 9, v * 9) * .03;
    const z = .2 + (rough - .5) * .62 + .6 * bump(x, y, px + .01, py - .06, .17, .42) + .2 * bump(x, y, .66, .16, .16, .32) + .12 * bump(x, y, .3, .95, .2, .3) + .08 * bump(x, y, .1, .15, .3, .3) - .42 * bump(x, y, .67, .98, .16, .24);
    const path = lane(Math.max(0, Math.min(1, (x - .05) / .9)));
    land[r * cols + c] = z + Math.max(0, .17 - z) * Math.exp(-(((y - path) / .1) ** 2));  // The route stays on dry land.
  }
  return {land, cols, rows};
}

function contours({land, cols, rows}) {
  const paths = Array.from({length: LEVELS}, () => new Path2D());
  for (let r = 0; r < rows - 1; r++) for (let c = 0; c < cols - 1; c++) {
    const i = r * cols + c, a = land[i], b = land[i + 1], d = land[i + cols], e = land[i + cols + 1];
    const from = Math.max(0, Math.ceil(Math.min(a, b, d, e) * LEVELS)), to = Math.min(LEVELS - 1, Math.floor(Math.max(a, b, d, e) * LEVELS));
    for (let n = from; n <= to; n++) {
      const z = n / LEVELS, cut = [];
      if (a < z !== b < z) cut.push([c + (z - a) / (b - a), r]);
      if (b < z !== e < z) cut.push([c + 1, r + (z - b) / (e - b)]);
      if (d < z !== e < z) cut.push([c + (z - d) / (e - d), r + 1]);
      if (a < z !== d < z) cut.push([c, r + (z - a) / (d - a)]);
      for (let k = 0; k + 1 < cut.length; k += 2) { paths[n].moveTo(cut[k][0] * STEP, cut[k][1] * STEP); paths[n].lineTo(cut[k + 1][0] * STEP, cut[k + 1][1] * STEP); }
    }
  }
  return paths;
}

const SEA = 2.7 / LEVELS;
function paint(canvas, name, width, height, lane, rise) {
  const map = survey(name, width, height, lane), {land, cols, rows} = map, lines = contours(map);
  const css = getComputedStyle(canvas), color = (n) => css.getPropertyValue("--" + n).trim(), rgb = (n) => [1, 3, 5].map((i) => parseInt(color(n).slice(i, i + 2), 16));
  const water = rgb("water"), tints = ["low", "wood", "heath", "rock", "snow"].map(rgb), relief = document.documentElement.dataset.theme === "dark" ? 1.15 : .8;
  const tile = document.createElement("canvas");
  tile.width = cols; tile.height = rows;
  const ink = tile.getContext("2d"), image = ink.createImageData(cols, rows);
  for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) {
    const i = r * cols + c, z = land[i], wet = Math.max(0, Math.min(1, (SEA - z) * 160 + .5));
    const right = land[i + (c < cols - 1 ? 1 : 0)], below = land[i + (r < rows - 1 ? cols : 0)];
    const light = 1 + (1 - wet) * Math.max(-.3, Math.min(.14, ((right - z) + (below - z)) * 9 * relief));
    const h = Math.max(0, Math.min(3.999, (z - SEA) / (1 - SEA) * 5)), k = Math.floor(h), f = h - k;
    for (let n = 0; n < 3; n++) image.data[i * 4 + n] = (water[n] * wet + (tints[k][n] * (1 - f) + tints[k + 1][n] * f) * (1 - wet)) * light;
    image.data[i * 4 + 3] = 255;
  }
  ink.putImageData(image, 0, 0);
  const sharp = Math.min(devicePixelRatio || 1, 2), pen = canvas.getContext("2d");
  canvas.width = width * sharp; canvas.height = height * sharp;
  pen.setTransform(sharp, 0, 0, sharp, 0, 0);
  pen.imageSmoothingQuality = "high";
  pen.drawImage(tile, 0, 0, cols * STEP, rows * STEP);
  let done = 0;  // Each line is drawn once, from the water up to the summit.
  const upTo = (end) => {
    for (; done < end; done++) {
      const strong = done % 5 === 0;
      pen.globalAlpha = strong ? .62 : .3;
      pen.lineWidth = strong ? 1.15 : .7;
      pen.strokeStyle = color(done / LEVELS <= SEA ? "shore" : "contour");
      pen.stroke(lines[done]);
    }
  };
  if (!rise) { upTo(LEVELS); return; }
  const start = performance.now();
  const tick = (now) => { const t = Math.min(1, Math.max(0, now - start) / 600); upTo(Math.round((1 - (1 - t) ** 2) * LEVELS)); if (t < 1 && canvas.isConnected) requestAnimationFrame(tick); };
  requestAnimationFrame(tick);
}

/* One smooth line through all steps, cut into one piece per step so that each piece can show its own state. */
function pieces(points) {
  return points.slice(1).map((b, i) => {
    const a = points[i], before = points[i - 1] || a, after = points[i + 2] || b;
    return `M${a} C${[a[0] + (b[0] - before[0]) / 6, a[1] + (b[1] - before[1]) / 6]} ${[b[0] - (after[0] - a[0]) / 6, b[1] - (after[1] - a[1]) / 6]} ${b}`;
  });
}

let lastSeen = {};  // The state each step had when the map was last drawn, so that a change can be shown happening.
let visited = "";

/* The stages as a route. `header` stands in the upper left, where the land is flat. */
function landscape(name, header, stages) {
  const first = visited !== name, was = first ? {} : lastSeen;
  visited = name;
  lastSeen = Object.fromEntries(stages.map((s) => [s.stage, s.state]));
  const canvas = h("canvas", {"aria-hidden": "true"}), route = drawn("svg", {class: "route", "aria-hidden": "true"});
  const last = Math.max(1, stages.length - 1), here = stages.findIndex((s) => s.state === "stale" || s.state === "ready");
  let turnNo = 0;
  const changed = stages.map((s) => was[s.stage] && was[s.stage] !== s.state ? ++turnNo : 0);
  const nodes = stages.map((s, i) => {
    const words = [h("span", {class: "pin"}), h("span", {class: "plate"}, stageName(s.stage), h("span", {class: "unseen"}, `, ${WORDS[s.state].toLowerCase()}`)), h("span", {class: "peek"}, h("strong", {}, WORDS[s.state]), stageNote(s) ? h("span", {}, stageNote(s)) : null)];
    const node = h("li", {class: `${s.state} ${i % 2 ? "under" : "over"}${i === here ? " here" : ""}${changed[i] ? " changed" : ""}${i < 3 ? " early" : i > last - 3 ? " late" : ""}`},
      s.state === "current" || s.state === "stale" ? h("a", {href: `#/record/${s.stage}`}, words) : s.state === "ready" ? h("button", {type: "button", onclick: () => attempt(() => recordStage(s.stage))}, words) : h("span", {class: "ahead"}, words));
    node.style.left = spot(i / last)[0] * 100 + "%";
    node.style.setProperty("--n", changed[i] || i);
    return node;
  });
  const title = h("div", {class: "title"}, header, here >= 0 ? h("p", {class: "now"}, "Now at: ", h("strong", {}, stageName(stages[here].stage))) : null);
  const box = h("section", {class: `land${first ? " first" : ""}`, "aria-label": "Where the project stands"}, h("div", {class: "ground"}, canvas), stages.length ? route : null, title, stages.length ? h("ol", {class: "points", "aria-label": "The trail"}, nodes) : null);
  const lined = (lane, height) => nodes.forEach((n, i) => { n.style.top = lane(i / last) * height + "px"; });
  /* Signs must not touch each other, the title or the edge. When they do, the map shows only the route, and the list below has the names. */
  const crowded = () => {
    const edge = box.getBoundingClientRect(), all = [title.querySelector("h1, h2"), ...title.querySelectorAll("p")].filter((e) => e.offsetParent).map(textBox);
    for (const plate of box.querySelectorAll(".plate")) {
      const r = plate.getBoundingClientRect();
      if (r.left < edge.left + 6 || r.right > edge.right - 6 || r.top < edge.top + 4 || r.bottom > edge.bottom - 4 || all.some((o) => r.left < o.right + 5 && o.left < r.right + 5 && r.top < o.bottom + 3 && o.top < r.bottom + 3)) return true;
      all.push(r);
    }
    return false;
  };
  const draw = (rise) => {
    let lane = (t) => spot(t)[1];
    box.classList.remove("tight");
    if (stages.length) {
      lined(lane, box.clientHeight);
      if (crowded()) {
        box.classList.add("tight");
        const top = title.offsetTop + title.offsetHeight + 20, span = box.clientHeight - top - 24;
        lane = (t) => (top + (spot(t)[1] - .33) / .44 * span) / box.clientHeight;
      }
    }
    box.classList.add("drawn");
    const width = box.clientWidth, height = box.clientHeight;
    paint(canvas, name, width, height, lane, rise && !calm.matches);
    if (!stages.length) return;
    route.setAttribute("viewBox", `0 0 ${width} ${height}`);
    const at = stages.map((s, i) => [Math.round(spot(i / last)[0] * width), Math.round(lane(i / last) * height)]), lines = pieces(at);
    const line = (d, i, kind) => { const p = drawn("path", {d, class: kind, pathLength: 1}); p.style.setProperty("--n", changed[i + 1] || i); return p; };
    route.replaceChildren(...lines.map((d, i) => line(d, i, "case")), ...lines.map((d, i) => line(d, i, "leg " + stages[i + 1].state + (changed[i + 1] ? " changed" : ""))),
      ...lines.flatMap((d, i) => changed[i + 1] && stages[i + 1].state === "stale" ? [line(d, i, "leg lost")] : []),
      ...at.map(([cx, cy], i) => drawn("circle", {cx, cy, r: i === here ? 7 : 4, class: `dot ${stages[i].state}`})));
  };
  let rise = first;
  keepDrawn(box, () => { draw(rise); rise = false; });
  return box;
}

/* The words themselves, without the empty rest of the line or what is cut off. */
function textBox(node) {
  const range = document.createRange();
  range.selectNodeContents(node);
  const words = range.getBoundingClientRect(), box = node.getBoundingClientRect();
  return new DOMRect(words.x, words.y, Math.min(words.right, box.right) - words.x, words.height);
}

/* Draws again when the size or the colours change, and lets go when the page is left. */
function keepDrawn(box, draw) {
  let size = "";
  const measure = () => `${box.clientWidth} ${box.clientHeight}`;
  const again = () => { if (box.isConnected) draw(); else stop(); };
  const watch = new ResizeObserver(() => {
    if (!box.isConnected) stop(); else if (measure() !== size && box.clientWidth) { draw(); size = measure(); }
  });
  const stop = () => { watch.disconnect(); removeEventListener("themechange", again); };
  addEventListener("themechange", again);
  watch.observe(box);
}

/* The marker in the menu slides from the old page to the new one. */
let signAt = null;
function slideSign() {
  const link = document.querySelector("nav a[aria-current]");
  if (!link || !link.offsetParent) { signAt = null; return; }
  const top = link.offsetTop, from = signAt;
  signAt = top;
  if (from === null || from === top || calm.matches) return;
  link.querySelector(".sign").animate([{transform: `translateY(${from - top}px)`}, {transform: "none"}], {duration: 220, easing: "cubic-bezier(.2,.8,.2,1)"});
}
