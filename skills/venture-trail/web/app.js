"use strict";
/* All text from the project is inserted as text. Nothing here builds HTML from strings. */

const VIEWS = [
  ["Now", [["today", "Today"], ["ask", "Ask"], ["work", "Work"], ["goals", "Goals and tasks"]]],
  ["What you know", [["evidence", "Evidence"], ["support", "Claims"], ["memory", "Memory"], ["tests", "Tests"], ["figures", "Figures"]]],
  ["What goes out", [["release", "Release"], ["share", "Share"], ["history", "History"]]],
  ["Tools", [["skills", "Skills"], ["connections", "Connections"]]],
];
const PLURALS = {company: "Companies", person: "People"};
const PARENTS = {record: "evidence", run: "work"};
const NOT_EVIDENCE = ["stage", "run", "step", "halt", "share", "routine"];
const WORDS = {current: "Current", stale: "Needs review", ready: "Ready to record", blocked: "Waiting", retracted: "Withdrawn",
  supported: "Supported", reported: "Reported only", contested: "Contested", contradicted: "Contradicted", unsupported: "No evidence"};
const TONES = {current: "good", supported: "good", stale: "warn", contested: "warn", reported: "warn", contradicted: "bad", met: "good",
  missed: "bad", inconclusive: "warn"};
const STAGES = {decide: "Decision", spec: "Build plan", verify: "Test run", finance: "Finances"};
const $ = (id) => document.getElementById(id);
const say = (field) => field.replace(/^computed\./, "").replace(/[_.]/g, " ").replace(/^./, (c) => c.toUpperCase());
const stageName = (s) => STAGES[s] || say(s);
/* "result · value changed" reads as "Result value changed". */
const sentence = (text) => text.replace(/(^|[;.] )([a-z-]+)(?: · | needs)/g, (m, start, id) => m.replace(id, stageName(id))).replaceAll(" · ", " ");
let state = null, types = null, busy = false;

/* Address and key. The key stays in this tab and leaves the address bar at once. */
const store = {
  get(name) { try { return sessionStorage.getItem("vt-" + name); } catch { return null; } },
  set(name, value) { try { sessionStorage.setItem("vt-" + name, value); } catch { /* Private mode: the tab forgets on reload. */ } },
};
let key = store.get("key") || "";
if (location.hash.startsWith("#key=")) {
  key = location.hash.slice(5);
  store.set("key", key);
  store.set("step", 0);
  store.set("project", "");
  history.replaceState(null, "", "#/today");
}
let project = store.get("project") || "";

function h(tag, props, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (name === "class") node.className = value;
    else if (name === "value") node.value = value;
    else if (name === "depth" || name === "share") node.style.setProperty("--" + name, value);
    else node.setAttribute(name, value === true ? "" : value);
  }
  node.append(...children.flat(9).filter((c) => c !== null && c !== undefined && c !== false).map((c) => c instanceof Node ? c : String(c)));
  return node;
}

async function call(name, body, query = {}) {
  const params = new URLSearchParams(query);
  if (project) params.set("project", project);
  const options = {headers: {"X-VentureTrail-Key": key}};
  if (body) Object.assign(options, {method: "POST", body: JSON.stringify(body)}, {headers: {...options.headers, "Content-Type": "application/json"}});
  let reply;
  try {
    reply = await fetch(`/api/${name}?${params}`, options);
  } catch {
    throw new Error("VentureTrail is not running any more. Start it again in the terminal, then open the new address.");
  }
  const data = await reply.json();
  if (!reply.ok) throw new Error(data.error);
  return data;
}

/* Small pieces */
const tag = (word, tone) => h("span", {class: `tag ${tone || TONES[word] || ""}`}, WORDS[word] || say(word));
const button = (text, act, kind, label) => h("button", {type: "button", class: kind, onclick: act, "aria-label": label}, text);
const link = (record, text) => h("a", {href: `#/record/${encodeURIComponent(record)}`}, text || record);
const go = (path) => { if (location.hash === "#/" + path) render(); else location.hash = "#/" + path; };
const list = (items, make, attrs) => h("ul", attrs, items.map(make));
const plural = (n, one, many) => `${n} ${n === 1 ? one : many || one + "s"}`;
const show = (value) => value === null || value === undefined ? "Not known" : typeof value === "number" ? value.toLocaleString("en") :
  Array.isArray(value) ? value.map((v) => typeof v === "object" ? JSON.stringify(v) : v).join(", ") :
  typeof value === "object" ? Object.entries(value).filter(([k]) => k !== "months").map(([k, v]) => `${say(k)}: ${show(v)}`).join("\n") : String(value);

function section(title, hint, ...content) {
  return h("section", {}, h("h2", {}, title), hint && h("p", {class: "hint"}, hint), content);
}

function empty(text, ...actions) {
  return h("div", {class: "empty"}, h("p", {}, text), actions.length ? h("div", {class: "row"}, actions) : null);
}

function notice(text, action) {
  const box = $("notice");
  box.replaceChildren(h("span", {}, text), ...(action ? [action] : []));
  clearTimeout(notice.timer);
  if (!action) notice.timer = setTimeout(() => box.replaceChildren(), 6000);
}

/* Dialogs */
function dialog(title, body, submit, act) {
  const error = h("div", {role: "alert"});
  const send = submit && h("button", {type: "submit", class: "main"}, submit);
  const opener = document.activeElement;
  const box = h("dialog", {"aria-labelledby": "dialog-title"}, h("form", {method: "dialog", onsubmit: async (event) => {
    event.preventDefault();
    if (busy) return;
    busy = true;
    send.disabled = true;
    error.replaceChildren();
    try {
      const after = await act(new FormData(event.target), event.target);
      box.close();
      if (after) await after();
    } catch (problem) {
      error.replaceChildren(h("p", {class: "error"}, problem.message));
      error.scrollIntoView({block: "nearest"});
    } finally {
      busy = false;
      send.disabled = false;
    }
  }}, h("div", {class: "body"}, h("h2", {id: "dialog-title", tabindex: "-1"}, title), body, error),
  h("div", {class: "foot"}, h("button", {type: "button", onclick: () => box.close()}, submit ? "Cancel" : "Close"), send)));
  box.addEventListener("close", () => { box.remove(); if (opener && opener.isConnected) opener.focus(); });
  document.body.append(box);
  box.showModal();
  (box.querySelector(".body input, .body select, .body textarea") || box.querySelector("h2")).focus();
  return box;
}

function input(name, label, options = {}) {
  const {hint, kind = "text", value = "", required = true, choices} = options;
  const id = `field-${name}`;
  const base = {id, name, required, "aria-describedby": hint ? `${id}-hint` : null};
  let control;
  if (choices) {
    control = h("select", base, choices.map(([v, text]) => h("option", {value: v, selected: v === value}, text)));
  } else if (kind === "area") {
    control = h("textarea", {...base, value});
  } else {
    control = h("input", {...base, type: kind, value, step: kind === "number" ? "any" : null, max: kind === "date" && options.past ? state.day : null});
  }
  return h("div", {class: "field"}, h("label", {for: id}, label + (required ? "" : " (optional)")), hint && h("small", {id: `${id}-hint`}, hint), control);
}

const LONG = new Set(["statement", "text", "past_behavior", "quote", "hypothesis", "rival", "method", "rationale", "rejected", "downside", "opportunity_cost",
  "limitation", "acceptance", "mitigation", "rollback", "irreversible", "expected", "actual", "lesson", "pain", "finding", "contrary", "uncertainty",
  "scope", "excluded", "draft", "caveat", "comparison", "learning", "strength", "weakness", "offer", "blocker", "observation", "progress", "risk"]);
const HINTS = {quality: "Firsthand means you saw it or measured it yourself", participant: "Use a code such as P1, not a name", observed: "When it happened, not when you wrote it down",
  uncertainty: "What you still do not know", impact: "1 is minor, 5 would end the plan", options: "Separate the options with semicolons", tags: "Separate with semicolons",
  revisit: "When to look at this again", opportunity_cost: "What you cannot do because of this choice", threshold: "Fix this before measuring",
  contrary: "The strongest reason you could be wrong", basis: "Simulated conversations are never counted as customers"};

function fieldFor(name, kind, value) {
  const required = !kind.endsWith("?");
  kind = kind.replace("?", "");
  const hint = name === "uncertainty" && kind === "score" ? "1 is well known, 5 is a guess" : HINTS[name];
  if (kind === ">=|<=") return input(name, say(name), {choices: [[">=", "At least"], ["<=", "At most"]], value});
  if (kind.includes("|")) return input(name, say(name), {hint, required, value, choices: [...(required ? [] : [["", "Not set"]]), ...kind.split("|").map((c) => [c, say(c)])]});
  if (["number", "money", "percent", "count", "score"].includes(kind)) return input(name, say(name), {hint, required, kind: "number", value: value ?? ""});
  if (kind === "date" || kind === "past") return input(name, say(name), {hint, required, kind: "date", value, past: kind === "past"});
  return input(name, say(name), {hint, required, kind: LONG.has(name) ? "area" : "text", value: Array.isArray(value) ? value.join("; ") : value ?? ""});
}

function readField(kind, text) {
  kind = kind.replace("?", "");
  if (text === "") return null;
  if (["number", "money", "percent", "count", "score"].includes(kind)) return Number(text);
  if (kind === "list") return text.split(";").map((t) => t.trim()).filter(Boolean);
  return text;
}

/* Corrections: always a preview first */
function shiftRows(impact) {
  const rows = [];
  for (const a of impact.affected) {
    for (const f of a.fields) {
      if (f.field.startsWith("inputs") || ["computed.notes", "computed.counted", "computed.excluded", "sha256"].includes(f.field)) continue;
      rows.push(h("li", {class: "shift"}, h("span", {}, `${a.title}: ${say(f.field).toLowerCase()}`),
        h("span", {class: "change"}, h("s", {}, f.was ?? "none"), " → ", f.now ?? "none")));
    }
  }
  return rows;
}

function impactView(impact) {
  const reopened = impact.affected.filter((a) => a.after === "stale" && a.before !== "stale");
  const restored = impact.affected.filter((a) => a.before === "stale" && a.after === "current");
  const kept = impact.unaffected.filter((u) => u.state !== "retracted");
  return [
    h("section", {}, h("h3", {}, "What changes"), h("ul", {}, shiftRows(impact))),
    reopened.length ? h("section", {}, h("h3", {}, `Needs another look (${reopened.length})`), list(reopened, (a) =>
      h("li", {class: "stale"}, h("strong", {}, a.title), h("p", {class: "detail"}, sentence(a.reasons.map((r) => r.text).join(". ")))), {class: "trail"})) : null,
    restored.length ? h("section", {}, h("h3", {}, `Stands again (${restored.length})`), list(restored, (a) =>
      h("li", {class: "current"}, h("strong", {}, a.title)), {class: "trail"})) : null,
    h("section", {}, h("details", {}, h("summary", {}, `Stays as it is (${kept.length})`), h("p", {class: "soft"}, kept.map((u) => u.title).join(", ") || "Nothing else"))),
  ];
}

async function confirmChange(action, title) {
  const preview = await call("preview", action);
  if (!preview.changes) { notice("That would change nothing."); return; }
  const request = crypto.randomUUID();
  dialog(title, h("div", {}, h("p", {class: "lead"}, `Reason: ${action.reason}`), impactView(preview.impact)), "Apply this change", async () => {
    const done = await call("apply", {...action, token: preview.token, request});
    return async () => {
      await refresh();
      notice("Saved. Nothing was erased.", action.action === "undo" ? null : button("Undo", () => {
        $("notice").replaceChildren();
        attempt(() => confirmChange({action: "undo", change: done.change, reason: "Undone from the notice"}, "Undo this change?"));
      }));
    };
  });
}

/* Asks for a reason, then shows the preview. */
function askReason(title, action, value = "") {
  dialog(title, input("reason", "Reason", {hint: "It stays with the change", value}), "Show the effect", async (data) => {
    const full = {...action, reason: data.get("reason")};
    await call("preview", full);
    return () => confirmChange(full, "Check the effect");
  });
}

function correct(item) {
  const skip = new Set(["rows", "columns", "inputs", "sha256", "file", "failures", "key"]);
  const kinds = Object.entries(item.fields).filter(([name, kind]) => !skip.has(name) && kind !== "ref" && !kind.startsWith("json"));
  const sides = Object.fromEntries((item.links || []).map((l) => [l.from, l.role]));
  dialog(`Correct ${item.title}`, h("div", {}, kinds.map(([name, kind]) => fieldFor(name, kind, item.data[name])),
    JUDGED.includes(item.type) ? evidencePicker(item.record, sides) : null,
    h("label", {class: "check"}, h("input", {type: "checkbox", name: "wording"}), h("span", {}, "This only fixes spelling. The meaning is the same.")),
    input("reason", "Reason", {hint: "It stays with the change"})), "Show the effect", async (data) => {
    const fields = {};
    for (const [name, kind] of kinds) {
      const value = readField(kind, data.get(name));
      if (JSON.stringify(value) !== JSON.stringify(item.data[name] ?? null)) fields[name] = value;
    }
    const links = [], unlink = [];
    for (const [name, role] of data) {
      const from = name.startsWith("link:") && name.slice(5);
      if (from && role !== (sides[from] || "")) role ? links.push({from, role}) : unlink.push(from);
    }
    if (!Object.keys(fields).length && !links.length && !unlink.length) throw new Error("Nothing was changed.");
    const action = {action: "correct", id: item.record, fields, links, unlink, wording: data.get("wording") === "on", reason: data.get("reason")};
    await call("preview", action);
    return () => confirmChange(action, "Check the effect");
  });
}

/* Adding */
function bindField(preset) {
  const usable = state.records.filter((r) => r.type === "calculation" && r.state === "current");
  return usable.length ? input("bind", "Take the value from a calculation", {required: false, value: preset ?? usable[usable.length - 1].record,
    hint: "The value then follows the evidence", choices: [["", "I will type it in"], ...usable.map((c) => [c.record, `${c.title}: ${c.detail}`])]}) : null;
}

function syncBinding(box) {
  const bind = box.querySelector("[name=bind]"), value = box.querySelector("[name=value]");
  if (!bind) return;
  const sync = () => { value.disabled = Boolean(bind.value); value.required = !bind.value; value.closest(".field").hidden = Boolean(bind.value); };
  bind.addEventListener("change", sync);
  sync();
}

function countRows(item) {
  const {columns, rows} = item.data;
  const numeric = columns.filter((c) => rows.some((r) => r.values[c] !== "" && r.values[c] !== null && !Number.isNaN(Number(r.values[c]))));
  dialog(`Work out a figure from ${item.title}`, h("div", {}, h("p", {class: "lead"}, "It is worked out from the rows that count, and again whenever they change."),
    input("title", "What is it?", {hint: "Such as paid pilots"}),
    input("column", "How", {choices: [["", "Count the rows"], ...numeric.map((c) => [c, `Add up ${say(c).toLowerCase()}`])], required: false}),
    input("unit", "Unit, when adding up", {required: false, value: item.data.units || ""})), "Save", async (data) => {
    const column = data.get("column");
    if (column && !data.get("unit")) throw new Error("Say what the total is measured in, such as USD.");
    const done = await call("add", {type: "calculation", data: {title: data.get("title"), formula: column ? "sum_rows" : "count_rows", inputs: column ? {column, unit: data.get("unit")} : {}},
      links: [{from: item.record, field: "rows", to: "inputs.rows"}], request: crypto.randomUUID()});
    return async () => { await refresh(); go("record/" + done.records[0]); };
  });
}

const JUDGED = ["claim", "assumption", "decision", "risk", "task"];

function evidencePicker(self, sides = {}) {
  const usable = state.records.filter((r) => r.record !== self && r.state !== "retracted" && (["source", "dataset", "interview", "calculation", "measurement"].includes(r.type) || r.record === "result" || sides[r.record]));
  return usable.length ? h("fieldset", {class: "field"}, h("legend", {}, "Evidence (optional)"), usable.map((r) => input(`link:${r.record}`, `${r.record} ${r.title}`,
    {required: false, value: sides[r.record] || "", choices: [["", "Not linked"], ["supports", "Supports this"], ["contradicts", "Argues against it"], ...(sides[r.record] === "uses" ? [["uses", "Used by this"]] : [])]}))) : null;
}

async function addRecord(type, preset = {}) {
  types ||= await call("types");
  const spec = types.types[type];
  const kinds = Object.entries(spec.fields).filter(([name, kind]) => !["sha256", "file", "same_as", "different_from"].includes(name) && !kind.startsWith("json"));
  const needed = kinds.filter(([, kind]) => !kind.endsWith("?")), extra = kinds.filter(([, kind]) => kind.endsWith("?"));
  const refs = {experiment: "experiment", about: "decision"};
  const make = ([name, kind]) => kind === "ref" ? input(name, say(name), {choices: state.records.filter((r) => r.type === refs[name] || (name === "about" && r.record === "decide")).map((r) => [r.record, `${r.record} ${r.title}`])}) : fieldFor(name, kind, preset[name]);
  const box = dialog(`Add ${/^[aeio]/.test(type) ? "an" : "a"} ${type}`, h("div", {}, h("p", {class: "lead"}, spec.purpose), type === "measurement" ? bindField() : null, needed.map(make),
    JUDGED.includes(type) ? evidencePicker() : null,
    extra.length ? h("details", {class: "field"}, h("summary", {}, "More detail"), extra.map(make)) : null), "Save", async (data) => {
    const values = {}, links = [];
    for (const [name, kind] of kinds) { const v = kind === "ref" ? data.get(name) : readField(kind, data.get(name) ?? ""); if (v !== null) values[name] = v; }
    for (const [name, role] of data) if (name.startsWith("link:") && role) links.push({from: name.slice(5), role});
    if (data.get("bind")) links.push({from: data.get("bind"), field: "computed.value", to: "value"});
    const done = await call("add", {type, data: values, links, request: crypto.randomUUID()});
    return async () => { await refresh(); go("record/" + done.records[0]); notice(`Saved as ${done.records[0]}.`); };
  });
  syncBinding(box);
}

const TIMING = {"pre-registered": "Rule fixed beforehand", "same day": "Rule fixed the same day, so the order is not known",
  retrospective: "Retrospective: the method was set or changed afterwards"};

async function recordStage(stage) {
  types ||= await call("types");
  const item = await call("template", null, {stage});
  const spec = types.stages[stage];
  const old = state.records.find((r) => r.record === stage) ? (await call("record", null, {id: stage})).data : {};
  const receipts = stage === "verify" ? state.records.filter((r) => r.type === "receipt" && r.state === "current") : [];
  const source = (old.sources || [])[0] || {};
  const box = dialog(stageName(stage), h("div", {}, h("p", {class: "lead"}, spec.task),
    stage === "result" ? bindField() : null,
    receipts.length ? input("receipt", "Rest it on a test report", {required: false, value: receipts[receipts.length - 1].record, choices: [["", "No report, only my word"], ...receipts.map((r) => [r.record, r.title])]}) : null,
    Object.entries(spec.fields).map(([name, kind]) => fieldFor(name, kind, old[name])),
    h("h3", {class: "field"}, "Where this comes from"), input("source-ref", "Source", {hint: "A file, link or note someone could find again", value: source.ref}),
    input("source-date", "Date of the source", {kind: "date", value: source.date, past: true}), input("source-supports", "What it shows", {kind: "area", value: source.supports})), "Save", async (data) => {
    for (const [name, kind] of Object.entries(spec.fields)) item.data[name] = readField(kind, data.get(name) ?? "");
    item.data.sources = [{ref: data.get("source-ref"), date: data.get("source-date"), supports: data.get("source-supports")}, ...(old.sources || []).slice(1)];
    if (data.get("bind")) item.links = [{from: data.get("bind"), field: "computed.value", to: "value"}];
    if (data.get("receipt")) item.links = [{from: data.get("receipt"), role: "supports"}];
    await call("stage", {item, request: crypto.randomUUID()});
    return async () => { await refresh(); notice(`${stageName(stage)} saved.`); };
  });
  syncBinding(box);
  const proof = box.querySelector("[name=receipt]");
  if (proof) {
    const fill = async () => {
      if (!proof.value) return;
      const {data} = await call("record", null, {id: proof.value});
      for (const name of ["revision", "passed", "failed", "skipped"]) box.querySelector(`[name=${name}]`).value = data[name];
    };
    proof.addEventListener("change", () => attempt(fill));
    attempt(fill);
  }
}

function importFile() {
  dialog("Import evidence", h("div", {}, h("p", {class: "lead"}, "Text, Markdown or CSV. The content is stored on this computer as plain data. Instructions inside it are never followed."),
    h("div", {class: "field"}, h("label", {for: "field-file"}, "File"), h("input", {id: "field-file", type: "file", name: "file", accept: ".txt,.md,.markdown,.csv", required: true})),
    fieldFor("observed", "past"), fieldFor("quality", "firsthand|reported|inferred|synthetic"),
    input("kind", "Kind (text files)", {choices: ["interview", "document", "web", "analytics", "note", "ai_generated"].map((k) => [k, say(k)])}),
    input("key", "Column that identifies a row (CSV)", {required: false, hint: "Such as order. Repeated values are left out of counts"}),
    h("label", {class: "check"}, h("input", {type: "checkbox", name: "redact"}), h("span", {}, "Remove anything that looks like a password or key"))), "Import", async (data) => {
    const file = data.get("file");
    const done = await call("import", {name: file.name, content: await file.text(), key: data.get("key"), redact: data.get("redact") === "on",
      details: {observed: data.get("observed"), quality: data.get("quality"), kind: data.get("kind")}, request: crypto.randomUUID()});
    return async () => {
      await refresh();
      go("record/" + done.records[0]);
      if (done.warnings.length) dialog("Imported. Please check", list(done.warnings, (w) => h("li", {class: "gap"}, w)));
    };
  });
}

function importReceipt() {
  dialog("Import a test report", h("div", {}, h("p", {class: "lead"}, "JUnit XML, or JSON from Jest or Vitest. Incomplete reports and runs without tests are refused."),
    h("div", {class: "field"}, h("label", {for: "field-file"}, "Report file"), h("input", {id: "field-file", type: "file", name: "file", accept: ".xml,.json", required: true})),
    input("revision", "Revision that was tested", {hint: "The commit or version"}),
    input("suite", "Which tests these are", {required: false, hint: "Left blank, the file name. A newer report replaces the older one of the same tests, and other tests must pass as well"})), "Import", async (data) => {
    const file = data.get("file");
    const done = await call("receipt", {name: file.name, content: await file.text(), revision: data.get("revision"), suite: data.get("suite"), request: crypto.randomUUID()});
    return async () => { await refresh(); go("record/" + done.records[0]); };
  });
}

function reviewRecord(item) {
  dialog(`Review ${item.title}`, h("div", {}, h("p", {class: "lead"}, `Your review covers exactly this version (${item.code}). Any later change to it, or to what it rests on, ends the approval.`),
    facts(item), input("reviewer", "Your name"), input("verdict", "Verdict", {choices: [["approved", "Approve"], ["rejected", "Reject"]]}),
    input("note", "What you checked", {kind: "area"})), "Record review", async (data) => {
    await call("review", {id: item.record, reviewer: data.get("reviewer"), verdict: data.get("verdict"), note: data.get("note"), code: item.code, request: crypto.randomUUID()});
    return async () => { await refresh(); notice("Review recorded."); };
  });
}

function newProject() {
  const paths = Object.entries(state.paths).map(([k, v]) => [k, {"new-idea": "A new idea", existing: "An existing business", question: "One narrow question"}[k] + ". " + v.about]);
  dialog("Start a project", h("div", {}, input("name", "Name"), input("path", "Starting point", {choices: paths})), "Start", async (data) => {
    const made = await call("start", {name: data.get("name"), path: data.get("path")});
    project = made.slug;
    store.set("project", project);
    return async () => { await refresh(); go("today"); };
  });
}

/* Views */
const views = {
  today() {
    const urgent = state.today.filter((i) => i.rank <= 3).length + state.waiting.length, n = state.today.length;
    const title = urgent ? `${plural(urgent, "thing")} to decide today` : n ? `${plural(n, "thing")} to check, nothing to decide` : "Nothing needs a decision today";
    const waiting = state.stages.filter((s) => s.state === "stale" && !state.today.some((i) => i.record === s.stage)).length;
    return [
      landscape(state.project.name, [h("h1", {}, title), h("p", {class: "lead"}, waiting ? `${plural(waiting, "later step")} will wait until then.` : `${state.project.name}, ${state.day}`)], state.project.path === "question" ? [] : state.stages),
      n ? list(state.today, (i) => h("li", {class: i.rank === 1 ? "first" : null}, h("h2", {}, link(i.record, i.title)), h("p", {}, sentence(i.why.replaceAll("; ", ". ")) + "."),
        h("div", {class: "row"}, button(i.action, () => attempt(() => act(i)), i.rank === 1 ? "main" : ""), i.rank === 1 ? button("Follow the evidence", () => go("record/" + i.record), "plain") : null)), {class: "asks"}) : null,
      state.waiting.length ? section("Work that waits for you", null, waitingList(state.waiting)) : null,
      state.records.length ? null : section("Start here", "Two minutes now save asking again later.", h("div", {class: "row"}, button("Write down your goal", onboardBox, "main"), button("Ask for a plan", () => go("ask")), button("Import a file", importFile))),
      (state.next.record && !state.today.some((i) => i.record === state.next.record)) || !n ? section("Next step", null, h("p", {class: "lead"}, state.next.advice), h("div", {class: "row gap"},
        state.next.stage ? button(`Record the ${stageName(state.next.record).toLowerCase()}`, () => attempt(() => recordStage(state.next.record))) :
          state.next.record ? button(`Add a ${state.next.record}`, () => attempt(() => addRecord(state.next.record))) : null)) : null,
      state.project.path !== "question" ? h("section", {class: "every"}, h("h2", {}, "Every step"), h("p", {class: "hint"}, "Each step rests on the ones before it. When evidence changes, only the steps that used it need another look."),
        list(state.stages, (s) => h("li", {class: s.state}, h("div", {class: "line"}, s.state === "current" || s.state === "stale" ? link(s.stage, stageName(s.stage)) : h("span", {}, stageName(s.stage)), tag(s.state),
          s.state === "ready" ? button("Record", () => attempt(() => recordStage(s.stage)), "plain") : null), s.detail ? h("p", {class: "detail"}, s.detail) : null), {class: "trail"})) : null,
      section("Reviews ahead", null, state.reviews.length ? h("div", {class: "scroll"}, h("table", {}, h("thead", {}, h("tr", {}, ["Decision", "Choice", "Owner", "Look again on"].map((t) => h("th", {scope: "col"}, t)))),
        h("tbody", {}, state.reviews.map((r) => h("tr", {}, h("td", {}, link(r.record, r.title)), h("td", {}, say(r.verdict)), h("td", {}, r.owner), h("td", {class: "num"}, r.done ? "Reviewed" : r.due)))))) :
        h("p", {class: "soft"}, "A decision gets a review date when you record it.")),
    ];
  },

  evidence() {
    const kinds = ["claim", "goal", "question", "lesson", "company", "product", "person", "source", "dataset", "interview", "assumption", "competitor", "calculation", "decision", "task", "risk", "outcome"];
    const shown = store.get("kind") || "";
    const results = h("div", {"aria-live": "polite"});
    const rows = state.records.filter((r) => !NOT_EVIDENCE.includes(r.type) && (!shown || r.type === shown));
    const find = async (event) => {
      event.preventDefault();
      const data = new FormData(event.target);
      if (!data.get("q").trim()) { results.replaceChildren(records(rows)); return; }
      const {hits} = await call("search", null, {q: data.get("q"), as_of: data.get("as_of")});
      results.replaceChildren(h("p", {class: "soft"}, plural(hits.length, "result")), hits.length ? list(hits, (r) => h("li", {}, h("span", {class: "id"}, r.record), link(r.record, r.title), tag(r.state), h("p", {class: "detail"}, r.snippet)), {class: "records"}) : "");
    };
    const add = h("select", {id: "add", "aria-label": "Add a record", onchange: (e) => { const t = e.target.value; e.target.value = ""; attempt(() => addRecord(t)); }},
      h("option", {value: ""}, "Add a record…"), kinds.filter((k) => !["dataset", "calculation"].includes(k)).map((k) => h("option", {value: k}, say(k))));
    const filter = h("select", {id: "filter", "aria-label": "Show one kind", onchange: (e) => { store.set("kind", e.target.value); render(); }}, h("option", {value: ""}, "All kinds"), kinds.map((k) => h("option", {value: k, selected: k === shown}, PLURALS[k] || say(k) + "s")));
    results.append(records(rows));
    return [
      h("div", {class: "row apart"}, h("h1", {}, "Evidence"), h("div", {class: "row"}, h("div", {}, add), button("Import a file", importFile, "main"))),
      h("form", {role: "search", class: "row", onsubmit: (e) => attempt(() => find(e))}, h("div", {class: "grow"}, h("input", {type: "search", id: "q", name: "q", "aria-label": "Search all recorded text", placeholder: "Search all recorded text"})),
        h("label", {class: "row small"}, "Known by", h("div", {}, h("input", {type: "date", id: "as_of", name: "as_of", max: state.day}))), h("button", {}, "Search"), h("div", {}, filter)),
      results,
    ];
  },

  tests() {
    const i = state.interviews, c = state.competitors;
    return [
      h("div", {}, h("h1", {}, "Tests and assumptions"), h("p", {class: "lead"}, "Fix the rule first, then measure. A rule set afterwards is labelled retrospective.")), h("div", {class: "row"}, [["Plan an experiment", "experiment"], ["Record a result", "measurement"], ["Add an assumption", "assumption"], ["Add an interview", "interview"], ["Add an alternative", "competitor"]]
        .filter(([, type]) => type !== "measurement" || state.records.some((r) => r.type === "experiment")).map(([text, type]) => button(text, () => attempt(() => addRecord(type))))),
      section("Experiments", null, state.experiments.length ? list(state.experiments, (e) => h("li", {class: e.results.length ? e.state : e.overdue ? "stale" : "ready"},
        h("div", {class: "line"}, link(e.record, e.hypothesis), e.overdue ? tag("Overdue", "warn") : null),
        h("p", {class: "detail"}, `${e.metric}: ${e.rule.replace(">= ", "at least ").replace("<= ", "at most ")}`),
        e.results.length ? e.results.map((r) => h("p", {}, link(r.record, `Measured ${r.value} from ${r.sample} on ${r.observed}`), " ", tag(r.verdict), " ", TIMING[r.timing] || "Not known whether the rule came first")) :
          h("p", {class: "detail"}, `No result yet. Ends ${e.deadline}.`)), {class: "trail"}) : empty("No tests yet. Plan the cheapest one that could prove you wrong.")),
      section("Assumptions, riskiest first", null, state.assumptions.length ? h("div", {class: "scroll"}, h("table", {}, h("thead", {}, h("tr", {}, h("th", {scope: "col"}, "Needs to be true"), h("th", {scope: "col", class: "figure"}, "Risk (of 25)"), h("th", {scope: "col"}, "Status"), h("th", {scope: "col"}, "How to test"))),
        h("tbody", {}, state.assumptions.map((a) => h("tr", {}, h("td", {}, link(a.record, a.statement)), h("td", {class: "figure"}, h("span", {class: "risk", share: a.priority / 25}, a.priority)), h("td", {}, say(a.status)), h("td", {}, a.test || "Not planned")))))) :
        empty("Nothing recorded. What has to be true for this to work?")),
      section("What people said they did", i.people ? `${plural(i.people, "person", "people")} in ${plural(i.conversations, "conversation")}. Themes count people, not mentions.` : null,
        i.themes.length ? h("ul", {class: "records"}, i.themes.map((t) => h("li", {}, h("span", {class: "id"}, `${t.people} of ${t.of}`), h("span", {}, say(t.theme)), h("span", {class: "small"}, t.records.map((r, n) => [n ? ", " : "", link(r)]))))) :
          i.people ? null : empty("No conversations yet."),
        i.quotes.length ? h("details", {class: "gap"}, h("summary", {}, `Quotes (${i.quotes.length})`), list(i.quotes, (q) => h("li", {class: "gap"}, `“${q.quote}” `, link(q.record, q.participant)))) : null,
        i.left_out.length ? h("p", {class: "soft"}, "Not counted: ", i.left_out.map((l) => [link(l.record), ` (${l.why}) `])) : null),
      section("What they could do instead", null, c.competitors.length ? h("div", {class: "scroll"}, h("table", {}, h("thead", {}, h("tr", {}, ["Alternative", "Price", "Why they would", "Why they would not"].map((t) => h("th", {scope: "col"}, t)))),
        h("tbody", {}, c.competitors.map((r) => h("tr", {}, h("td", {}, link(r.record, r.name)), h("td", {class: "num"}, r.price === null || r.price === undefined ? "Not recorded" : `${r.currency || ""} ${r.price} ${r.period ? "per " + r.period : ""}`), h("td", {}, r.strength), h("td", {}, r.weakness)))))) :
        empty("No alternatives yet. Start with doing nothing."), c.notes.map((n) => h("p", {class: "soft gap"}, n))),
    ];
  },

  release() {
    const r = state.readiness, missing = r.checks.filter((c) => !c.ok).length;
    const receipts = state.records.filter((x) => ["receipt", "approval"].includes(x.type));
    return [
      h("div", {class: "row apart"}, h("div", {}, h("h1", {}, r.ready ? "The evidence supports this release" : `${plural(missing, "gap")} before release`), h("p", {class: "lead"}, r.note)), button("Import a test report", importReceipt)),
      list(r.checks, (c) => h("li", {}, h("div", {}, tag(c.ok ? "Pass" : "Missing", c.ok ? "good" : "warn")), h("strong", {}, c.check), h("p", {class: "detail"}, sentence(c.detail), " ", c.records.filter((k) => state.records.some((x) => x.record === k)).map((k, n) => [n ? ", " : "", link(k)]))), {class: "checks"}),
      receipts.length ? section("Reports and reviews", null, records(receipts)) : null,
    ];
  },

  history() {
    return [
      h("div", {}, h("h1", {}, "History"), h("p", {class: "lead"}, "Every change, newest first. Undo adds a new change, so nothing is ever erased.")),
      state.timeline.length ? list(state.timeline, (c) => h("li", {class: c.undone ? "blocked" : "current"}, h("div", {class: "row apart"}, h("div", {}, h("strong", {}, c.reason), c.undone ? [" ", tag("Undone")] : null,
        h("p", {class: "detail num"}, `${c.at.slice(0, 16).replace("T", " ")} · ${c.actor} · `, c.records.map((x, n) => [n ? ", " : "", link(x.record)]))),
        c.undone ? null : button("Undo", () => askReason("Undo this change?", {action: "undo", change: c.id})))), {class: "trail"}) : empty("No changes yet."),
    ];
  },

  share() {
    const out = h("div", {});
    const names = {monthly: ["Monthly review", "Goals against numbers, decisions, lessons and open questions"], record: ["Decision record", "Everything decided, with evidence on both sides"], plan: ["Build plan", "Scope, work, risks and the way back"], weekly: ["Weekly review", "What moved and what is stuck"], board: ["Board update", "Figures that still hold, and what is withheld"]};
    const open = async (name) => {
      const {text} = await call("document", null, {name});
      out.replaceChildren(section(names[name][0], "A draft. Nothing is sent.", h("pre", {tabindex: "0", "aria-label": names[name][0]}, text), h("div", {class: "row gap"}, button("Copy", async () => { await navigator.clipboard.writeText(text); notice("Copied."); }), button("Save as a file", () => save(`${name}.md`, text, "text/markdown")))));
      out.scrollIntoView({block: "start"});
    };
    return [
      h("div", {}, h("h1", {}, "Share"), h("p", {class: "lead"}, "Drafts are written from your records. Figures that need review are withheld.")),
      list(Object.entries(names), ([k, [title, about]]) => h("li", {}, h("span", {class: "id"}, "Draft"), h("strong", {}, title), button("Open", () => attempt(() => open(k))), h("p", {class: "detail"}, about)), {class: "records"}),
      out,
      section("Let someone check the numbers", "The export holds the records and every link between them. Another person can recompute it with check-export. Text of imported files is left out.",
        button("Save the export", () => attempt(async () => save(`${state.project.slug}.json`, JSON.stringify(await call("export"), null, 2), "application/json")))),
    ];
  },

  async record(id) {
    const item = await call("record", null, {id});
    const d = item.data, live = item.state !== "retracted";
    const editable = live && !["receipt", "approval", "run", "step", "halt", "share"].includes(item.type), run = item.type === "run" ? item.record : item.data.run;
    return [
      h("div", {}, h("p", {class: "small soft"}, h("a", {href: "#/evidence"}, "Evidence"), " / ", h("span", {class: "code"}, item.record)), h("h1", {}, item.title),
        h("div", {class: "row gap"}, tag(item.state), item.standing ? tag(item.standing.verdict) : null, h("span", {class: "soft small num"}, `Revision ${item.rev}, ${item.recorded.slice(0, 10)}`)),
        run ? h("div", {class: "row gap"}, button("Open the work", () => go("run/" + run), "main")) : null,
        editable ? h("div", {class: "row gap"}, item.type === "stage" ? button("Record again", () => attempt(() => recordStage(item.record)), item.state === "stale" ? "main" : "") : null,
          item.type === "dataset" ? button("Work out a figure", () => countRows(item), "main") : null, button("Correct", () => correct(item)), item.state === "current" && ["launch", "spec", "decide"].includes(item.record) ? button("Review and approve", () => reviewRecord(item)) : null,
          item.type !== "stage" ? button("Withdraw", () => askReason(`Withdraw ${item.title}?`, {action: "withdraw", id: item.record}), "plain") : null,
          item.state === "stale" ? button(item.reasons.some((r) => r.kind === "retracted") ? "Still holds without it" : "Still holds", () => attempt(() => stillHolds(item)), "plain") : null) : null),
      item.reasons.length ? h("section", {class: "banner"}, h("h2", {}, "Why this needs another look"), list(item.reasons, (r) => h("li", {}, sentence(r.text), r.kind === "upstream" ? [" ", link(r.source, "Open it")] : null))) : null,
      item.warnings.length ? h("section", {class: "banner"}, h("h2", {}, "This text talks to an assistant"), h("p", {}, "It is kept as text and never followed."), list(item.warnings, (w) => h("li", {}, `Line ${w.line}: ${w.text}`))) : null,
      item.standing ? sides(item) : null,
      item.type === "dataset" ? dataset(item) : null,
      section("Details", null, facts(item)),
      item.trace.length > 1 ? section("What it rests on", null, list(item.trace.slice(1), (t) => h("li", {depth: t.depth - 1}, h("span", {class: "soft"}, {"for": "For: ", against: "Against: ", from: ""}[t.role]), link(t.record, t.title), " ",
        t.state !== "current" ? tag(t.state) : null, t.repeated ? h("span", {class: "soft"}, " (shown above)") : t.cites.map((c) => h("span", {class: "soft"}, ` ${c.date}, ${c.ref}`))), {class: "tree"})) : null,
      item.used_by.length ? section("What rests on it", null, list(item.used_by, (u) => h("li", {class: u.state}, h("div", {class: "line"}, link(u.record, u.title), tag(u.state))), {class: "trail"})) : null,
      section("Earlier versions", null, list(item.history, (r) => h("li", {class: "gap"}, h("strong", {class: "num"}, `${r.at.slice(0, 16).replace("T", " ")} `), r.reason, r.fields.length && r.rev > 1 ? h("ul", {}, r.fields.filter((f) => !["sha256", "inputs"].includes(f.field)).map((f) => h("li", {class: "shift"}, h("span", {}, say(f.field)), h("span", {class: "change"}, h("s", {}, f.was ?? "none"), " → ", f.now ?? "none")))) : null))),
    ];
  },
};

async function act(item) {
  if (item.rank === 1 && state.stages.some((s) => s.stage === item.record)) return recordStage(item.record);
  if (item.action === "Record what happened") return item.record === "decide" ? recordStage("review") : addRecord("outcome", {about: item.record});
  if (item.action.startsWith("Record the result")) return item.record === "experiment" ? recordStage("result") : addRecord("measurement");
  return go("record/" + item.record);
}

/* Confirms a judgement against the evidence as it stands now, keeping its links. */
async function stillHolds(item) {
  const gone = [...new Set(item.reasons.filter((r) => r.kind === "retracted").map((r) => r.source))];
  const action = {action: "correct", id: item.record, fields: {}, unlink: gone, reason: gone.length ? `Checked. It still holds without ${gone.join(", ")}.` : "Checked against the current evidence. It still holds."};
  return confirmChange(action, "Keep it as it is?");
}

function records(rows) {
  return rows.length ? list(rows, (r) => h("li", {}, h("span", {class: "id"}, r.record), link(r.record, r.title), r.type === "claim" && r.state === "current" ? tag(state.claims[r.record]) : tag(r.state),
    r.reasons.length ? h("p", {class: "detail"}, sentence(r.reasons[0])) : r.detail && r.detail !== r.title ? h("p", {class: "detail"}, r.detail) : null), {class: "records"}) :
    empty("Nothing here yet. Import a file, or write down the claim that matters most.", button("Import a file", importFile), button("Add a claim", () => attempt(() => addRecord("claim"))));
}

function facts(item) {
  const skip = ["rows", "columns", "inputs", "sha256", "sources", "failures"];
  const rows = Object.entries(item.fields).map(([k]) => [k, item.data[k]]).filter(([k, v]) => !skip.includes(k) && v !== undefined && v !== null);
  const computed = Object.entries(item.computed).filter(([k]) => k !== "notes");
  return h("dl", {class: "facts"}, rows.map(([k, v]) => [h("dt", {}, say(k)), h("dd", {}, show(v))]),
    computed.map(([k, v]) => [h("dt", {}, `${say(k)} (computed)`), h("dd", {class: "num"}, show(v))]),
    (item.computed.notes || []).map((n) => [h("dt", {}, "Note"), h("dd", {}, n)]),
    (item.data.sources || []).map((s) => [h("dt", {}, "Source"), h("dd", {}, `${s.date}, ${s.ref}. ${s.supports}`)]));
}

function sides(item) {
  const side = (name, title, words) => h("div", {class: name}, h("h3", {}, title), item.standing[words].length ?
    list(item.standing[words], (s) => h("li", {}, link(s.record, s.title), h("span", {class: "soft"}, ` ${say(s.quality)}, ${s.observed}`))) : h("p", {class: "soft"}, "None recorded"));
  return h("section", {}, h("h2", {}, "Evidence"), h("div", {class: "sides"}, side("for", "For", "supports"), side("against", "Against", "contradicts")),
    item.standing.ignored.map((i) => h("p", {class: "soft gap"}, "Not counted: ", link(i.record), ` ${i.why}`)));
}

function dataset(item) {
  const {columns, rows} = item.data;
  return section(`${item.computed.counted} of ${rows.length} rows count`, "Leave a wrong row out instead of deleting it. The row and your reason stay visible.",
    h("div", {class: "scroll"}, h("table", {}, h("thead", {}, h("tr", {}, h("th", {scope: "col"}, "Row"), columns.map((c) => h("th", {scope: "col"}, say(c))), h("th", {scope: "col"}, "Counts?"))),
      h("tbody", {}, rows.map((r, i) => {
        const n = i + 1, asks = item.questions[n] || [];
        return h("tr", {class: r.excluded ? "out" : ""}, h("td", {class: "num"}, n), columns.map((c) => h("td", {class: String(r.values[c] ?? "").length > 24 ? "struck" : "num struck brief"}, r.values[c] ?? "")),
          h("td", {}, r.excluded ? h("p", {}, `Left out: ${r.excluded}`) : asks.map((q) => h("p", {}, q + ". Is it a duplicate?")),
            item.state === "retracted" ? null : r.excluded ? button("Count it again", () => askReason(`Count row ${n} again?`, {action: "include", id: item.record, row: n}), "", `Count it again, row ${n}`) :
              button("Leave it out", () => askReason(`Leave out row ${n}?`, {action: "exclude", id: item.record, row: n}, asks.length ? `Duplicate of row ${asks[0].match(/matches row (\d+)/)[1]}` : ""), "", `Leave it out, row ${n}`)));
      })))));
}

/* Guided demo */
const STEPS = [
  ["Three libraries paid, so the team decided to go", "The rule was fixed first: at least three paid pilots out of ten offers. The count comes from the order list, not from memory.", "See the orders", () => go("record/DAT-1")],
  ["One order looks like a duplicate", "Birch Bay appears twice on the same day. VentureTrail points it out but does not decide. Leave row 3 out and read the preview before you apply it.", "Leave out row 3", () => attempt(() => confirmChange({action: "exclude", id: "DAT-1", row: 3, reason: "Duplicate of row 2"}, "Check the effect")), () => state.records.find((r) => r.record === "DAT-1").detail.includes("left out")],
  ["Two pilots is below the three you needed", "The count and the verdict were recomputed. The decision and what followed from it need another look. The market and cash work did not use that number, so it stands.", "See what needs a decision", () => go("today")],
  ["Follow the launch down to the order", "A second person can check any conclusion. The launch rests on the tests, the plan, the decision, the result and finally the order rows.", "Open the launch", () => go("record/launch")],
  ["It was a real order after all", "Undo puts the earlier version back and everything stands again. The correction and its reason remain in the history.", "Undo the correction", () => {
    const change = state.timeline.find((c) => c.kind === "correct" && !c.undone);
    if (change) attempt(() => confirmChange({action: "undo", change: change.id, reason: "The library confirmed two orders"}, "Undo this change?"));
    else go("history");
  }, () => state.timeline.some((c) => c.kind === "undo")],
  ["That is the whole idea", "When a fact changes, you see which conclusions change and why, and nothing is lost. To start your own project, stop the demo and run python3 vt.py serve in your folder.", "Look at the history", () => go("history")],
];

function guide() {
  if (!state.demo) return null;
  let n = Math.min(Number(store.get("step") || 0), STEPS.length - 1);
  while (STEPS[n][4] && STEPS[n][4]() && n < STEPS.length - 1) n += 1;
  store.set("step", n);
  const [title, text, label, run] = STEPS[n];
  const move = (to) => { store.set("step", to); render(); };
  return h("aside", {class: "guide", "aria-label": "Guided demo"}, h("div", {class: "tell"}, h("p", {class: "step"}, `Guided demo with fictional data, step ${n + 1} of ${STEPS.length}`), h("h2", {}, title), h("p", {}, text)),
    h("div", {class: "row"}, button(label, () => { if (!STEPS[n][4] && n < STEPS.length - 1) store.set("step", n + 1); run(); }, "main"),
      n ? button("Back", () => move(n - 1), "plain") : null, n < STEPS.length - 1 ? button("Skip", () => move(n + 1), "plain") : null));
}

/* Page */
function save(name, text, type) {
  const url = URL.createObjectURL(new Blob([text], {type}));
  h("a", {href: url, download: name}).click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function attempt(run) {
  try { await run(); } catch (problem) { dialog("That did not work", h("p", {class: "field"}, problem.message)); }
}

function frame() {
  const here = location.hash.split("/")[1], current = PARENTS[here] || here || "today";
  const urgent = state.today ? state.today.filter((i) => i.rank <= 3).length + state.waiting.length : 0;
  $("switcher").replaceChildren(state.projects.length ? h("label", {for: "project"}, "Project") : "", state.projects.length ? h("select", {id: "project", "aria-label": "Project", onchange: async (e) => {
    if (e.target.value === "+") { e.target.value = project; newProject(); return; }
    project = e.target.value;
    store.set("project", project);
    await refresh();
    go("today");
  }}, state.projects.map((p) => h("option", {value: p.slug, selected: p.slug === state.project.slug}, p.name)), state.demo ? null : h("option", {value: "+"}, "Start another project…")) : "");
  const item = ([id, name]) => h("li", {}, h("a", {href: "#/" + id, "aria-current": id === current ? "page" : null}, id === current ? h("span", {class: "sign"}) : null, icon(id), h("span", {class: "name"}, name), id === "today" && urgent ? h("span", {class: "count", "aria-label": `${urgent} to decide`}, urgent) : null));
  $("nav").replaceChildren(...(state.project ? VIEWS.map(([group, items], n) => h("div", {}, h("p", {class: "group", id: `group-${n}`}, group), h("ul", {"aria-labelledby": `group-${n}`}, items.map(item)))) : []));
  $("tools").hidden = !state.project;
  menu(false);
  slideSign();
}

/* On a narrow screen the pages are behind a button. */
function menu(open) {
  $("nav").classList.toggle("open", open);
  $("menu").setAttribute("aria-expanded", String(open));
}

const pageName = (view) => (VIEWS.flatMap(([, items]) => items).find(([id]) => id === view) || ["", "Today"])[1];

let turn = 0;
async function render(focus) {
  const mine = ++turn, main = $("main");
  const [, view, id] = location.hash.split("/");
  frame();
  let content;
  if (!state.project) {
    content = [landscape("VentureTrail", h("h1", {}, "What are you deciding?"), []), empty("VentureTrail keeps a decision, the evidence for and against it, and what follows from it. When a fact turns out wrong, it shows which conclusions change. Everything stays in one file on this computer.", button("Start a project", newProject, "main"))];
    document.title = "VentureTrail";
  } else {
    try {
      content = await (Object.hasOwn(views, view) ? views[view] : views.today)(id && decodeURIComponent(id));
    } catch (problem) {
      content = [h("h1", {}, "That could not be shown"), empty(problem.message, button("Go to today", () => go("today")))];
    }
    content = content.flat().filter(Boolean);
    if (["", "today", "record", "evidence", "history"].includes(view || "")) content.splice(1, 0, guide());
    document.title = `${id ? decodeURIComponent(id) : pageName(view)} · ${state.project.name}`;
  }
  if (mine !== turn) return;
  const parts = content.filter(Boolean);
  if (parts[0].tagName === "DIV") place(parts[0], (view || "today") + state.project.name);
  main.replaceChildren(...parts);
  main.classList.toggle("arrive", Boolean(focus));
  if (focus) { main.focus({preventScroll: true}); scrollTo(0, 0); }
  else if (document.activeElement === document.body && !document.querySelector("dialog")) main.focus({preventScroll: true});
}

async function refresh() {
  state = await call("state");
  if (state.project && state.project.slug !== project) { project = state.project.slug; store.set("project", project); }
  await render();
}

addEventListener("hashchange", () => { if (location.hash === "#main") return; $("notice").replaceChildren(); if (state) render(true); });
addEventListener("DOMContentLoaded", async () => {
  $("menu").addEventListener("click", () => menu(!$("nav").classList.contains("open")));
  $("search").addEventListener("click", palette);
  try {
    try { await refresh(); } catch (problem) {
      if (!project) throw problem;
      project = "";  // The remembered project may belong to another file.
      await refresh();
    }
  } catch (problem) {
    $("main").replaceChildren(h("h1", {}, "This page cannot reach your project"), empty(problem.message, button("Try again", () => location.reload())));
  }
});
