"use strict";
/* Pages for goals, steps, skills, memory, figures and connections. Uses the helpers in app.js. */

const STATES = {done: ["Done", "good"], skipped: ["Left out", ""], ready: ["Can start", ""], again: ["Needs redoing", "warn"], approve: ["Waits for you", "warn"], started: ["Handed out", ""],
  waiting: ["Waiting", ""], failed: ["Did not work", "bad"], rejected: ["Turned down", "bad"], unknown: ["Did it happen?", "bad"], open: ["In progress", ""], finished: ["Finished", "good"],
  "needs a person": ["Needs you", "warn"], stopped: ["Stopped", ""]};
const stateTag = (s) => tag(...STATES[s]);
const DOTS = {done: "current", finished: "current", again: "stale", approve: "stale", unknown: "stale", failed: "stale", rejected: "stale", "needs a person": "stale", waiting: "blocked", skipped: "blocked", stopped: "blocked"};
const command = (text) => h("div", {class: "command"}, h("code", {}, text), button("Copy", () => attempt(() => copy(text)), "", `Copy the command ${text}`));
const copy = async (text) => { await navigator.clipboard.writeText(text); notice("Copied."); };
const table = (heads, rows) => h("div", {class: "scroll"}, h("table", {}, h("thead", {}, h("tr", {}, heads.map((t) => h("th", {scope: "col"}, t)))), h("tbody", {}, rows.map((cells) => h("tr", {}, cells.map((c) => h("td", {}, c)))))));
const fresh = async (path, text) => { await refresh(); if (path) go(path); if (text) notice(text); };
const chips = (items) => h("p", {class: "chips"}, items.map((i) => h("span", {}, i)));
const lines = (items) => list(items, (i) => h("li", {}, i), {class: "dots"});

/* Any value a step can hand back: words, lists, and lists of small objects. */
function shown(value) {
  if (value === null || value === undefined || value === "") return h("p", {class: "soft"}, "Nothing was given");
  if (Array.isArray(value)) return value.length ? list(value, (v) => h("li", {}, typeof v === "object" && v ? objectLine(v) : show(v)), {class: "dots"}) : h("p", {class: "soft"}, "None");
  if (typeof value === "object") return h("p", {}, objectLine(value));
  return h("p", {class: "words"}, show(value));
}

function objectLine(value) {
  const known = (id) => state.records.some((r) => r.record === id);
  return Object.entries(value).filter(([, v]) => v !== null && v !== "").map(([k, v], n) => [n ? h("br") : null, n ? h("span", {class: "soft"}, `${say(k)}: `) : null, typeof v === "string" && known(v) ? link(v) : show(v)]);
}

const formOf = (box) => new FormData(box);

/* Ask: read a request, show the plan, start it. */
Object.assign(views, {
  async ask() {
    const words = store.get("ask") || "";
    const out = h("div", {"aria-live": "polite", class: "stack"});
    const look = async (request, extra = {}) => {
      store.set("ask", request);
      out.replaceChildren(h("p", {class: "soft"}, "Looking for a plan…"));
      try {
        const found = await call("plan", null, {q: request, ...extra});
        out.replaceChildren(...planView(request, found, look).flat(9).filter(Boolean));
      } catch (problem) { out.replaceChildren(h("p", {class: "error"}, problem.message)); }
    };
    const box = h("textarea", {id: "wish", name: "wish", required: true, value: words, rows: 3});
    const form = h("form", {class: "ask", onsubmit: (e) => { e.preventDefault(); look(box.value.trim()); }},
      h("label", {for: "wish"}, "What do you want to achieve or find out?"), box, h("div", {class: "row gap"}, h("button", {type: "submit", class: "main"}, "Show me a plan"),
        h("span", {class: "soft small"}, "Nothing starts until you say so.")));
    if (words) look(words);
    return [h("div", {}, h("h1", {}, "Ask"), h("p", {class: "lead"}, "You get an answer from your records, or a plan with the steps, who works on each and where you decide.")), form,
      words ? null : section("For example", null, h("div", {class: "row"}, ["Should we raise the price?", "Plan the launch of our product", "What did we decide?", "Fix a bug that users reported", "Which competitors should we worry about?"].map((t) => button(t, () => { box.value = t; look(t); })))), out];
  },

  async work() {
    const {runs, waiting} = await call("work");
    return [h("div", {class: "row apart"}, h("div", {}, h("h1", {}, "Work"), h("p", {class: "lead"}, "Goals in steps. When a fact changes, the steps that used it open again.")), button("Start something", () => go("ask"), "main")),
      waiting.length ? section("Waits for you", null, waitingList(waiting)) : null,
      runs.length ? section("All work", null, list(runs, (r) => h("li", {class: DOTS[r.state] || "ready"}, h("div", {class: "line"}, h("a", {href: `#/run/${r.run}`}, r.goal), stateTag(r.state)),
        h("p", {class: "detail"}, `${r.done} of ${r.total} steps done${r.stopped ? ". Stopped: " + r.stopped : ""}`, h("progress", {max: r.total || 1, value: r.done, "aria-label": `Progress of ${r.goal}`}))), {class: "trail"})) : empty("Nothing has been started.", button("Ask for a plan", () => go("ask"), "main"))];
  },

  async run(id) {
    const v = await call("run", null, {id});
    const live = v.state !== "stopped" && v.state !== "finished", unanswered = v.objections.filter((o) => !o.answer);
    return [h("div", {}, h("p", {class: "small soft"}, h("a", {href: "#/work"}, "Work"), " / ", h("span", {class: "code"}, v.run)), h("h1", {}, v.goal),
      h("div", {class: "row gap"}, stateTag(v.state), h("span", {class: "soft small"}, v.stopped ? `Stopped: ${v.stopped}` : v.used.calls ? `${v.used.calls} of ${v.limits.calls} model calls used` : "No model was used")),
      h("div", {class: "row gap"}, button("Read as a document", () => attempt(async () => { const {text} = await call("paper", null, {run: id}); documentBox("Results so far", `${id}.md`, text); })),
        live ? button("Stop this work", () => sayWhy("Stop this work?", "Results so far are kept. It cannot be started again.", "Stop", (why) => call("step", {run: id, what: "stop", why}))) : null)),
      v.disagreements.length ? h("section", {class: "banner"}, h("h2", {}, "Results that disagree"), lines(v.disagreements)) : null,
      unanswered.length ? h("section", {class: "banner"}, h("h2", {}, `${plural(unanswered.length, "objection")} without an answer`), list(unanswered, (o) => h("li", {}, `${o.text} `, h("span", {class: "soft"}, `Settled by: ${o.would_change}`)))) : null,
      section("Steps", null, list(v.steps, (s) => stepView(id, s, v), {class: "trail"})),
      v.suggested.length ? suggestions(id, v.suggested) : null,
      live && v.steps.some((s) => s.role && ["ready", "waiting", "again", "failed"].includes(s.state)) ? section("Let a model do the thinking steps", "This sends project text to the provider you name, so it is started in the terminal. Without --yes it only shows what would be sent.", command(`${state.program} run auto ${id} --with claude`)) : null];
  },

  async goals() {
    const a = await call("aims");
    const group = (title, hint, type, rows, text) => section(title, hint, rows.length ? list(rows, (r) => h("li", {}, h("span", {class: "id"}, r.record), link(r.record, r.title), r.state === "stale" ? tag("stale") : tag(say(r.status || r.kind)), h("p", {class: "detail"}, text(r))), {class: "records"}) : h("p", {class: "soft"}, "None yet."),
      h("div", {class: "row gap"}, button(`Add a ${type === "constraint" ? "limit" : type}`, () => attempt(() => addRecord(type)))));
    const order = {doing: 0, open: 1, done: 2, dropped: 3};
    return [h("div", {}, h("h1", {}, "Goals and tasks"), h("p", {class: "lead"}, "What you want to reach, what stands in the way and who does what.")),
      group("Goals", null, "goal", a.goal, (g) => [g.target !== undefined && g.target !== null ? h("span", {class: "measure"}, `${show(g.actual ?? g.start ?? 0)} of ${show(g.target)} ${g.metric || ""}`, h("progress", {max: Math.abs(g.target - (g.start || 0)) || 1, value: Math.max(0, Math.abs((g.actual ?? g.start ?? 0) - (g.start || 0))), "aria-label": `Progress of ${g.title}`})) : "No number set", g.due ? `. Due ${g.due}` : ""]),
      group("Tasks", null, "task", a.task.sort((x, y) => (order[x.status] ?? 1) - (order[y.status] ?? 1) || (x.due || "9") .localeCompare(y.due || "9")), (t) => `${t.owner || "Nobody"}${t.due ? ", due " + t.due : ""}. Done when: ${t.acceptance}`),
      group("Limits", "Every plan is given these.", "constraint", a.constraint, (c) => c.until ? `Until ${c.until}` : "No end date"),
      group("Open questions", null, "question", a.question, (q) => q.answer || q.why || "No answer yet")];
  },

  async memory() {
    const m = await call("known"), out = h("div", {"aria-live": "polite"});
    const find = async (event) => {
      const {lines: found, gaps, records: used} = await call("recall", null, {q: new FormData(event.target).get("q")});
      out.replaceChildren(h("div", {class: "answer"}, lines([...found, ...gaps]), used.length ? h("p", {class: "soft small"}, "From ", used.map((r, n) => [n ? ", " : "", link(r)])) : null));
    };
    const joined = (d, same) => attempt(async () => { await call("pair", {record: d.records[1], other: d.records[0], same, request: crypto.randomUUID()}); await fresh(null, same ? "Treated as one. You can undo this in the history." : "Noted."); });
    return [h("div", {class: "row apart"}, h("div", {}, h("h1", {}, "Memory"), h("p", {class: "lead"}, "Facts, lessons and preferences, each with where it came from and since when.")), button("Remember something", rememberBox, "main")),
      h("form", {role: "search", class: "row", onsubmit: (e) => { e.preventDefault(); attempt(() => find(e)); }}, h("div", {class: "grow"}, h("input", {type: "search", name: "q", required: true, "aria-label": "Ask your records", placeholder: "Ask, such as: why did we decide this?"})), h("button", {}, "Ask")), out,
      m.conflicts.length ? h("section", {class: "banner"}, h("h2", {}, "These cannot both hold"), list(m.conflicts, (c) => h("li", {}, `${c.text} `, c.values.map((v, n) => [n ? ", " : "", link(v.record, `Look at ${v.record}`)])))) : null,
      m.duplicates.length ? section("Perhaps the same", null, list(m.duplicates, (d) => h("li", {}, h("span", {class: "id"}, d.records.join(" ")), h("span", {}, d.names.join(" and ")), h("span", {class: "row"}, button("Same", () => joined(d, true)), button("Different", () => joined(d, false))), h("p", {class: "detail"}, d.why)), {class: "records"})) : null,
      section("Facts", "A newer value ends the older one. Nothing is overwritten.", m.facts.length ? table(["About", "What", "Value", "When", "Known from"], m.facts.flatMap((f) => f.values.map((v) => [f.subject, f.attribute, h("span", {}, link(v.record, `${v.value}${f.unit ? " " + f.unit : ""}`), " ", v.phase === "conflict" ? tag("In conflict", "warn") : v.phase === "past" ? tag("Earlier") : null),
        h("span", {class: "num"}, v.until ? `${v.since || "?"} to ${v.until}` : v.since ? `Since ${v.since}` : "No date"), say(v.origin)]))) : empty("No facts yet. A fact has a subject, an attribute and a value, such as Acme, plan, Pro.")),
      m.kept.length ? section("Also kept", null, list(m.kept, (k) => h("li", {}, h("span", {class: "id"}, k.record), link(k.record, k.title), tag(say(k.type)), k.label ? h("p", {class: "detail"}, k.label) : null), {class: "records"})) : null];
  },

  async support() {
    const a = await call("audit");
    return [h("div", {}, h("h1", {}, "How well is it supported?"), h("p", {class: "lead"}, "Every claim, weakest first, with what is missing. Two pages of one publisher count as one origin.")),
      a.claims.length ? list(a.claims, (c) => h("li", {}, h("div", {class: "row"}, h("h2", {}, link(c.claim, c.statement)), tag(c.state === "current" ? c.verdict : c.state)), h("p", {class: "soft"}, `${plural(c.origins.length, "independent origin")}${c.newest ? ", newest from " + c.newest : ""}`), c.gaps.length ? lines(c.gaps) : null), {class: "asks"}) :
        empty("No claims yet. Write down what you believe and link the evidence.", button("Add a claim", () => attempt(() => addRecord("claim")), "main")),
      section("Sources", null, a.sources.length ? table(["Date", "Source", "Where", "Quality"], a.sources.map((s) => [h("span", {class: "num"}, s.observed || "No date"), link(s.record, s.title), s.ref, `${say(s.quality)}${s.limitation ? ". " + s.limitation : ""}`])) : h("p", {class: "soft"}, "None yet."))];
  },

  async figures() {
    const all = await call("formulas"), saved = state.records.filter((r) => r.type === "calculation");
    return [h("div", {}, h("h1", {}, "Figures"), h("p", {class: "lead"}, "Fixed formulas, worked out on this computer. No model does the arithmetic.")),
      saved.length ? section("Saved", null, records(saved)) : null,
      section("Work something out", null, list(Object.entries(all), ([k, f]) => h("li", {}, h("h3", {}, f.purpose), h("p", {class: "soft small"}, f.text), h("div", {class: "row"}, button("Open", () => figureBox(k, f), "", `Open: ${f.purpose}`))), {class: "cards"}))];
  },

  async skills(id) {
    if (id) return skillView(await call("skill", null, {id}));
    const q = store.get("skill-q") || "", category = q ? "" : store.get("skill-c") || "";
    const s = await call("skills", null, q ? {q} : category ? {category} : {});
    const pick = (c) => { store.set("skill-c", c); store.set("skill-q", ""); render(); };
    const flows = q || category ? null : await call("flows");
    return [h("div", {}, h("h1", {}, "Skills"), h("p", {class: "lead"}, `${s.total} written methods an assistant can follow, in ${s.categories.length} areas. You do not have to know their names: Ask chooses.`)),
      h("form", {role: "search", class: "row", onsubmit: (e) => { e.preventDefault(); store.set("skill-q", new FormData(e.target).get("q").trim()); render(); }}, h("div", {class: "grow"}, h("input", {type: "search", name: "q", value: q, "aria-label": "Search skills", placeholder: "Search skills"})), h("button", {}, "Search"),
        h("div", {}, h("select", {id: "area", "aria-label": "Area", onchange: (e) => pick(e.target.value)}, h("option", {value: ""}, "All areas"), s.categories.map((c) => h("option", {value: c.id, selected: c.id === category}, `${c.name} (${c.count})`))))),
      q || category ? section(q ? `Skills for “${q}”` : s.categories.find((c) => c.id === category).name, null, s.skills.length ? list(s.skills, (e) => h("li", {}, h("h3", {}, h("a", {href: `#/skills/${e.id}`}, e.name)), e.enabled ? null : tag("Switched off"), h("p", {}, e.summary)), {class: "cards"}) : h("p", {class: "soft"}, "No skill matches these words."), h("div", {class: "row gap"}, button("Show all areas", () => pick(""), "plain"))) : null,
      flows ? section("Areas", null, h("ul", {class: "areas"}, s.categories.map((c) => h("li", {share: c.count / Math.max(...s.categories.map((x) => x.count))}, button(`${c.name}`, () => pick(c.id), "", `${c.name}, ${plural(c.count, "skill")}`), h("span", {class: "soft num"}, c.count))))) : null,
      flows ? section("Ready-made plans", "Steps in a fixed order, with checks and a place where you decide.", list(flows.workflows, (w) => h("li", {}, h("h3", {}, w.name), h("p", {}, w.summary), h("details", {}, h("summary", {}, plural(w.steps.length, "step")), stepsList(w.steps)), h("div", {class: "row"}, button("Use this", () => useFlow(w), "", `Use this: ${w.name}`))), {class: "cards"})) : null,
      flows ? section("Roles", "Each step is given to a role: what it may see and do, and what it has to hand over. A role is a set of rules for one step. It does not stand for a real person.", list(flows.roles, (r) => h("li", {}, h("details", {}, h("summary", {}, r.name), h("p", {}, r.job), h("p", {class: "soft"}, r.may.length ? `May: ${r.may.join(", ").replaceAll("_", " ")}` : "May only think and write"), h("p", {class: "soft"}, `Hands over: ${Object.keys(r.gives).join(", ").replaceAll("_", " ")}`))), {class: "roles"})) : null];
  },

  async connections() {
    const c = await call("links");
    const act = (body, text) => attempt(async () => { const done = await call("routine", body); await fresh(null, typeof text === "function" ? text(done) : text); });
    return [h("div", {}, h("h1", {}, "Connections"), h("p", {class: "lead"}, "What VentureTrail can read, what it writes on a schedule, and whether everything is in order.")),
      section("Read issues from GitHub", "Titles, states and dates of issues and pull requests. Names of people are left out. The repository name is sent to GitHub; nothing from your project is.",
        c.repositories.length ? list(c.repositories, (r) => h("li", {}, h("span", {class: "id"}, r.record), link(r.record, r.title), h("span", {class: "soft num"}, r.observed)), {class: "records"}) : null, h("div", {class: "row gap"}, button("Read a repository", githubBox))),
      section("Files", null, h("div", {class: "row"}, button("Import text or CSV", importFile), button("Import a test report", importReceipt))),
      section("Your assistant", "Claude Code, Codex and other programs that speak MCP can read this project with this command. It cannot change anything unless you add --write.", command(`${state.program} mcp`)),
      section("Models", "Only used when you start a run with one in the terminal. Found means that the program or key is present. It has not been tried.", table(["Name", "Here", "Text would go to"], c.models.map((m) => [m.name, m.ready ? "Found" : "Not set up", m.to]))),
      section("Reports on a schedule", `Written as files into ${c.folder}. Nothing is sent.`, c.routines.length ? table(["Report", "How often", "Last written", "", ""], c.routines.map((r) => [link(r.record, r.title), r.every === "week" ? `Every ${say(r.weekday)}` : `Every ${r.every}`, r.last || "Never", r.status === "paused" ? tag("Paused") : r.due ? tag("Due", "warn") : tag("Up to date", "good"),
        button(r.status === "paused" ? "Resume" : "Pause", () => act({what: r.status === "paused" ? "resume" : "pause", id: r.record}, "Saved."), "", `${r.status === "paused" ? "Resume" : "Pause"} ${r.title}`)])) : null,
      h("div", {class: "row gap"}, button("Add a report", () => routineBox(c)), c.routines.some((r) => r.due) ? button("Write what is due", () => act({what: "run"}, (d) => `Wrote ${d.written.map((w) => w.file).join(", ")}`), "main") : null), h("details", {class: "gap"}, h("summary", {}, "Let your computer do it every day"), h("pre", {tabindex: "0", "aria-label": "Schedule"}, c.schedule))),
      healthView()];
  },
});

function stepsList(steps) {
  return h("ol", {class: "steps"}, steps.map((s) => h("li", {}, h("span", {class: "num soft"}, s.order), h("div", {}, h("strong", {}, s.do), h("p", {class: "soft small"}, s.who, s.skill ? [", with ", h("a", {href: `#/skills/${s.skill}`}, s.skill)] : null, s.gate ? ", then you decide" : null, s.effect ? `, changes something outside: ${s.effect}` : null)))));
}

function planView(request, found, look) {
  if (found.kind === "answer") return [section("From your records", null, h("div", {class: "answer"}, lines(found.lines), h("p", {class: "soft small"}, "From ", found.records.map((r, n) => [n ? ", " : "", link(r)])))), h("div", {}, button("Plan work on this instead", () => look(request, {work: "yes"})))];
  const guesses = found.guesses || [];
  if (found.kind === "none") return [section("No plan fits well enough", null, h("p", {}, found.note), guesses.length ? [h("p", {class: "gap"}, "These are loosely related. Take one if it fits:"), list(guesses, (g) => h("li", {}, h("h3", {}, h("a", {href: `#/skills/${g.id}`}, say(g.id.replaceAll("-", " ")))), h("p", {}, found.names[g.id]), h("div", {class: "row"}, button("Plan with this", () => look(request, {skill: g.id}), "", `Plan with this: ${g.id}`))), {class: "cards"})] : null, h("div", {class: "row gap"}, button("Browse skills and plans", () => go("skills"))))];
  const others = found.skills.filter((s) => !found.plan.some((p) => p.skill === s.id)).slice(0, 4);
  return [section("The plan", found.workflow ? `A ready-made plan, chosen because of: ${found.workflow.because.join(", ")}` : "Put together from skills.", stepsList(found.steps), h("p", {class: "soft small gap"}, "Steps with the same number do not depend on each other.")),
    found.limits.length || found.inputs.length || found.outputs.length ? h("div", {class: "sides"}, h("div", {}, h("h3", {}, "You get"), lines(found.outputs)), h("div", {}, h("h3", {}, "It would help to know"), lines([...found.inputs, ...found.limits.map((l) => `Limit found: ${l.text}`)]))) : null,
    h("div", {class: "row"}, button("Start", () => attempt(async () => { const {run} = await call("begin", {goal: request, workflow: found.workflow ? found.source : null, skills: found.workflow ? [] : found.plan.map((p) => p.skill).filter(Boolean), request: crypto.randomUUID()}); store.set("ask", ""); await fresh("run/" + run, "Started. Your records were searched first."); }), "main"), h("span", {class: "soft small"}, `${plural(found.steps.filter((s) => s.who !== "Worked out here").length, "step")} for you or your assistant. No model is called.`)),
    others.length ? section("Or work with one of these", null, list(others, (s) => h("li", {}, h("a", {href: `#/skills/${s.id}`}, found.names[s.id] || s.id), " ", button("Use this instead", () => look(request, {skill: s.id}), "plain", `Use this instead: ${s.id}`)))) : null];
}

const waitingList = (items) => list(items, (i) => h("li", {class: "first"}, h("h2", {}, h("a", {href: `#/run/${i.run}`}, i.title)), h("p", {}, i.why + "."), h("div", {class: "row"}, button("Open", () => go("run/" + i.run), "main", `Open ${i.title}`))), {class: "asks"});

function stepView(run, s, view) {
  const can = view.ready.includes(s.key) && !s.auto, live = !view.stopped;
  const send = (body, text) => attempt(async () => { await call("step", {run, step: s.key, ...body}); await fresh(null, text); });
  return h("li", {class: DOTS[s.state] || "ready"}, h("div", {class: "line"}, h("strong", {}, s.do), stateTag(s.state)),
    h("p", {class: "detail"}, `${s.who}${s.skill ? ", with " + s.skill : ""}${s.by && s.by !== "VentureTrail" ? (["done", "approve"].includes(s.state) ? ". Done by " : ". With ") + s.by : ""}${s.why ? ". " + s.why : ""}`),
    s.result ? h("details", {open: s.state === "approve"}, h("summary", {}, "Result"), h("dl", {class: "result"}, Object.entries(s.result).map(([k, v]) => [h("dt", {}, say(k)), h("dd", {}, shown(v))])), h("p", {class: "small"}, link(s.record, "What this rests on"))) : null,
    live ? h("div", {class: "row gap"}, can || s.state === "started" ? button(s.state === "started" ? "Enter the result" : "Work on this", () => attempt(() => workOn(run, s)), can ? "main" : "") : null,
      s.state === "approve" ? button("Decide", () => decideBox(run, s), "main") : null, s.state === "started" ? button("Give it back", () => send({what: "release", why: "It was given back unfinished"}, "It can be started again."), "plain") : null,
      s.state === "unknown" ? [button("It happened", () => sayWhy("It happened", "Say how you know.", "Save", (why) => call("step", {run, step: s.key, what: "settle", happened: true, why}))), button("It did not happen", () => sayWhy("It did not happen", "Say how you know. The step can then be tried again.", "Save", (why) => call("step", {run, step: s.key, what: "settle", happened: false, why})))] : null,
      !s.gate && ["ready", "failed", "again"].includes(s.state) && !s.auto ? button("Leave it out", () => sayWhy(`Leave out this step?`, s.do, "Leave it out", (why) => call("step", {run, step: s.key, what: "skip", why})), "plain", `Leave it out: ${s.do}`) : null) : null);
}

function sayWhy(title, text, action, act) {
  dialog(title, h("div", {}, h("p", {class: "lead"}, text), input("why", "Reason", {hint: "It stays in the history"})), action, async (data) => { await act(data.get("why")); return () => fresh(null, "Saved."); });
}

async function workOn(run, s) {
  const {text, fields} = await call("packet", null, {run, step: s.key});
  if (s.state !== "started") await call("step", {run, step: s.key, what: "begin", by: "operator"});
  await refresh();
  const blank = JSON.stringify(Object.fromEntries(Object.keys(fields).map((k) => [k, ""])), null, 1);
  dialog(s.do, h("div", {}, h("p", {class: "lead"}, "Give these instructions to your assistant, or follow them yourself. Then paste the answer below. It is checked before it is saved."),
    h("pre", {tabindex: "0", class: "short", "aria-label": "Instructions"}, text), h("div", {class: "row gap"}, button("Copy the instructions", () => attempt(() => copy(text)))),
    input("answer", "The answer", {kind: "area", hint: `One JSON object with: ${Object.keys(fields).join(", ")}`}), h("details", {class: "gap"}, h("summary", {}, "An empty answer to fill in"), h("pre", {}, blank)), input("by", "Who did this", {value: "me"})), "Check and save", async (data) => {
    await call("step", {run, step: s.key, what: "finish", answer: data.get("answer"), by: data.get("by"), request: crypto.randomUUID()});
    return () => fresh(null, "Accepted and saved.");
  });
}

function decideBox(run, s) {
  dialog("Your decision", h("div", {}, h("p", {class: "lead"}, `You decide on exactly this version (${s.code}). If something it rests on changes, you are asked again.`), h("dl", {class: "result"}, Object.entries(s.result).map(([k, v]) => [h("dt", {}, say(k)), h("dd", {}, shown(v))])),
    input("reviewer", "Your name"), input("verdict", "Decision", {choices: [["approved", "Approve"], ["rejected", "Turn down"]]}), input("note", "Why", {kind: "area"})), "Save", async (data) => {
    await call("decide", {run, step: s.key, reviewer: data.get("reviewer"), verdict: data.get("verdict"), note: data.get("note"), code: s.code, request: crypto.randomUUID()});
    return () => fresh(null, "Your decision is recorded.");
  });
}

function suggestions(run, found) {
  return section("Worth keeping?", "The steps suggest these. Nothing is added unless you tick it.", h("form", {onsubmit: (e) => { e.preventDefault(); const chosen = [...new FormData(e.target).getAll("keep")]; if (chosen.length) attempt(async () => { const done = await call("keep", {run, chosen}); await fresh(null, `Added ${done.records.join(", ")}.`); }); }},
    found.map((p) => h("label", {class: "check"}, h("input", {type: "checkbox", name: "keep", value: p.id}), h("span", {}, `${say(p.type)}: ${p.data.title || p.data.statement}`))), h("div", {class: "row gap"}, h("button", {}, "Add the ticked ones"))));
}

function documentBox(title, name, text) {
  dialog(title, h("div", {}, h("pre", {tabindex: "0", "aria-label": title}, text), h("div", {class: "row gap"}, button("Copy", () => attempt(() => copy(text))), button("Save as a file", () => save(name, text, "text/markdown")))));
}

function useFlow(w) {
  dialog(w.name, h("div", {}, h("p", {class: "lead"}, w.summary), h("p", {class: "gap"}, `Not for: ${w.not_when.join("; ")}`), input("goal", "What is it about?", {hint: "In one sentence. It becomes the goal", kind: "area"})), "Start", async (data) => {
    const {run} = await call("begin", {goal: data.get("goal"), workflow: w.id, request: crypto.randomUUID()});
    return () => fresh("run/" + run, "Started.");
  });
}

function skillView(s) {
  const part = (title, items) => items && items.length ? [h("dt", {}, title), h("dd", {}, lines(items))] : null;
  return [h("div", {}, h("p", {class: "small soft"}, h("a", {href: "#/skills"}, "Skills"), " / ", s.category_name), h("h1", {}, s.name), h("p", {class: "lead"}, s.summary), h("div", {class: "row gap"}, s.enabled ? null : tag("Switched off"),
      button("Plan with this", () => skillGoal(s), "main"), button(s.enabled ? "Switch off here" : "Switch on", () => attempt(async () => { await call("switch", {name: s.id, on: !s.enabled}); render(); })))),
    s.caveats && s.caveats.length ? h("section", {class: "banner"}, h("h2", {}, "Mind"), lines(s.caveats)) : null,
    h("dl", {class: "facts"}, part("Use when", s.use_when), part("Not when", s.not_when), part("Needs", s.inputs), part("Gives", s.outputs), part("Has to be allowed to", (s.permissions || []).map((p) => p.replaceAll("_", " "))), part("Also has", s.others)),
    s.source ? h("p", {class: "soft"}, `Adapted from ${s.source.repo}, revision ${s.source.commit.slice(0, 12)}, under ${s.source.license}. ${s.source.copyright}`) : h("p", {class: "soft"}, "Written in this project."),
    section("Copy it into an assistant", null, command(`${state.program} skills add ${s.id} --to .claude/skills`)),
    section("The instructions", null, h("pre", {tabindex: "0", "aria-label": "Instructions"}, s.text)),
    s.related && s.related.length ? section("Related", null, h("p", {}, s.related.map((r, n) => [n ? ", " : "", h("a", {href: `#/skills/${r}`}, r)]))) : null];
}

function skillGoal(s) {
  dialog(s.name, input("goal", "What do you want to achieve with it?", {kind: "area", hint: "It becomes the goal"}), "Start", async (data) => {
    const {run} = await call("begin", {goal: data.get("goal"), skills: [s.id], request: crypto.randomUUID()});
    return () => fresh("run/" + run, "Started.");
  });
}

function rememberBox() {
  const kinds = [["fact", "A fact: subject | attribute | value"], ["lesson", "A lesson"], ["preference", "A preference"], ["constraint", "A limit"], ["event", "Something that happened"]];
  const box = dialog("Remember something", h("div", {}, input("kind", "What is it?", {choices: kinds}), input("text", "In words", {kind: "area", hint: "A fact is written with two bars, such as: Acme | plan | Pro"}), input("applies_to", "When does the lesson matter?", {required: false}),
    input("since", "Since when", {kind: "date", required: false}), input("origin", "How do you know?", {choices: [["stated", "Someone said it"], ["observed", "I saw it"], ["external", "I read it"], ["inferred", "I concluded it"], ["predicted", "I expect it"]]})), "Remember", async (data) => {
    const done = await call("remember", {...Object.fromEntries(data), request: crypto.randomUUID()});
    return () => fresh(null, `Remembered as ${done.record}.`);
  });
  const kind = box.querySelector("[name=kind]"), sync = () => {
    const lesson = box.querySelector("[name=applies_to]");
    lesson.closest(".field").hidden = kind.value !== "lesson";
    lesson.required = kind.value === "lesson";
    box.querySelector("[name=since]").closest(".field").hidden = !["fact", "event"].includes(kind.value);
  };
  kind.addEventListener("change", sync);
  sync();
}

/* A form built from an example of the inputs. Lists of rows are typed one row per line. */
const cells = (line) => line.split(",").map((c) => c.trim());
const numeric = (text) => { if (text === "" || Number.isNaN(Number(text))) throw new Error(`“${text}” is not a number.`); return Number(text); };
const rowsIn = (text) => text.split("\n").map((l) => l.trim()).filter(Boolean);
const like = (sample, text) => typeof sample === "number" ? numeric(text) : text;

function figureField(name, v) {
  if (typeof v === "number") return input(name, say(name), {kind: "number", value: v});
  if (typeof v === "string") return input(name, say(name), {value: v});
  if (Array.isArray(v) && typeof v[0] === "number") return input(name, say(name), {value: v.join(", "), hint: "Numbers separated by commas"});
  if (Array.isArray(v)) return input(name, say(name), {kind: "area", value: v.map((r) => Object.values(r).join(", ")).join("\n"), hint: `One per line: ${Object.keys(v[0]).map((k) => say(k).toLowerCase()).join(", ")}`});
  if (Array.isArray(Object.values(v)[0])) return input(name, say(name), {kind: "area", value: Object.entries(v).map(([k, n]) => `${k}, ${n.join(", ")}`).join("\n"), hint: "One per line: start month, then how many were active in each month"});
  return input(name, say(name), {value: Object.values(v).join(", "), hint: Object.keys(v).map((k) => say(k).toLowerCase()).join(", ")});
}

function figureValue(v, text) {
  if (typeof v !== "object") return like(v, text);
  if (Array.isArray(v) && typeof v[0] === "number") return cells(text).map(numeric);
  const pack = (sample, line) => {
    const parts = cells(line), names = Object.keys(sample);
    if (parts.length !== names.length) throw new Error(`Each line needs ${names.map((k) => say(k).toLowerCase()).join(", ")}. This one does not: ${line}`);
    return Object.fromEntries(names.map((k, n) => [k, like(sample[k], parts[n])]));
  };
  if (Array.isArray(v)) return rowsIn(text).map((l) => pack(v[0], l));
  if (Array.isArray(Object.values(v)[0])) return Object.fromEntries(rowsIn(text).map((l) => { const [k, ...n] = cells(l); return [k, n.map(numeric)]; }));
  return pack(v, text);
}

function figureBox(name, f) {
  const out = h("div", {"aria-live": "polite"});
  const read = (data) => Object.fromEntries(Object.entries(f.example).map(([k, v]) => [k, data.get(k)]).filter(([k, t]) => t !== "" || !f.optional.includes(k)).map(([k, t]) => [k, figureValue(f.example[k], t)]));
  const box = dialog(f.purpose, h("div", {}, h("p", {class: "lead"}, f.text), h("p", {class: "soft gap"}, "The numbers are an invented example. Replace them with yours."), Object.entries(f.example).map(([k, v]) => figureField(k, v)),
    h("div", {class: "row gap"}, button("Work it out", async () => {
      try {
        const {formula, notes, ...result} = await call("calculate", {formula: name, inputs: read(formOf(box.querySelector("form")))});
        out.replaceChildren(h("h3", {class: "field"}, "Result"), h("dl", {class: "result"}, Object.entries(result).map(([k, v]) => [h("dt", {}, say(k)), h("dd", {}, shown(v))])), notes.length ? lines(notes) : "");
      } catch (problem) { out.replaceChildren(h("p", {class: "error"}, problem.message)); }
      out.scrollIntoView({block: "nearest"});
    }, "main")), out, input("title", "Name, to save it", {hint: "Such as break-even at 50 a month"})), "Save", async (data) => {
    const done = await call("add", {type: "calculation", data: {title: data.get("title"), formula: name, inputs: read(data)}, request: crypto.randomUUID()});
    return () => fresh("record/" + done.records[0], "Saved. It stays with its inputs.");
  });
}

function githubBox() {
  dialog("Read a repository", h("div", {}, h("p", {class: "lead"}, "Sends the repository name to api.github.com. You see what would change before anything is saved."), input("repository", "Repository", {hint: "Owner and name, such as octocat/Hello-World"})), "Read it", async (data) => {
    const repository = data.get("repository").trim(), seen = await call("github", {repository});
    if (!seen.changed) return () => notice(`${seen.record} is up to date.`);
    return () => dialog("Save it?", h("div", {}, h("p", {}, `This becomes ${seen.record}, a table with one row for each issue.`), seen.complete ? null : h("p", {class: "gap"}, "Only the newest 1,000 were read."), seen.reopened.length ? h("p", {class: "gap"}, `Would need another look: ${seen.reopened.join(", ")}`) : null), "Save", async () => {
      const done = await call("github", {repository, save: true});
      return () => fresh("record/" + done.record, "Saved.");
    });
  });
}

function routineBox(c) {
  const box = dialog("Add a report", h("div", {}, input("title", "Name"), input("work", "What it shows", {choices: Object.entries(c.work)}), input("every", "How often", {choices: [["week", "Every week"], ["day", "Every day"], ["month", "Every month"]]}), input("weekday", "On", {choices: c.days.map((d) => [d, say(d)])})), "Add", async (data) => {
    await call("routine", {what: "add", ...Object.fromEntries(data), request: crypto.randomUUID()});
    return () => fresh(null, "Added. It is written when you, or your scheduler, ask for what is due.");
  });
  const every = box.querySelector("[name=every]");
  every.addEventListener("change", () => { box.querySelector("[name=weekday]").closest(".field").hidden = every.value !== "week"; });
}

function healthView() {
  const out = h("div", {"aria-live": "polite"});
  return section("Is everything in order?", "Reads the whole project file and every skill, and compares them with their recorded codes.", h("div", {class: "row"}, button("Check now", () => attempt(async () => {
    out.replaceChildren(h("p", {class: "soft gap"}, "Checking…"));
    const {checks} = await call("health");
    out.replaceChildren(list(checks, (k) => h("li", {}, h("div", {}, tag(k.ok ? "In order" : "Look", k.ok ? "good" : "bad")), h("strong", {}, k.check), h("p", {class: "detail"}, k.detail)), {class: "checks"}));
  }))), out);
}

function onboardBox() {
  dialog("Three things worth writing down", h("div", {}, h("p", {class: "lead"}, "Each one is optional. Plans take them into account."), input("goal", "What do you want to reach, and by when?", {kind: "area", required: false}), input("limit", "What limits you?", {required: false, hint: "Money, time or people"}), input("question", "What do you most need to find out?", {required: false})), "Save", async (data) => {
    await call("onboard", Object.fromEntries(data));
    return () => fresh("goals", "Saved. Next, ask for a plan.");
  });
}

/* Go anywhere: pages, records and skills by name. Opens with Ctrl or Command and K. */
function palette() {
  if (document.querySelector("dialog")) return;
  const places = [...VIEWS.flatMap(([, items]) => items.map(([id, name]) => [name, "Page", () => go(id)])), ["Import a file", "Action", importFile], ["Remember something", "Action", rememberBox], ["Add a claim", "Action", () => attempt(() => addRecord("claim"))], ["Start a project", "Action", newProject],
    ...state.records.map((r) => [`${r.title} (${r.record})`, say(r.type), () => go("record/" + r.record)])];
  let found = [], at = 0, asked = 0;
  const box = h("input", {type: "text", id: "find", role: "combobox", autocomplete: "off", "aria-label": "Go to a page, record or skill", "aria-expanded": "true", "aria-controls": "found", placeholder: "Go to a page, record or skill"});
  const results = h("ul", {id: "found", role: "listbox", "aria-label": "Results"});
  const opener = document.activeElement;
  const frameBox = h("dialog", {class: "palette", "aria-label": "Go to"}, box, results);
  const pick = (n) => { const target = found[n]; if (target) { frameBox.close(); target[2](); } };
  const draw = () => {
    results.replaceChildren(...(found.length ? found.map(([name, kind], n) => h("li", {id: `found-${n}`, role: "option", "aria-selected": String(n === at), onclick: () => pick(n)}, h("span", {}, name), h("span", {class: "soft small"}, kind))) : [h("li", {class: "soft"}, "Nothing found")]));
    box.setAttribute("aria-activedescendant", found.length ? `found-${at}` : "");
    const row = results.children[at];
    if (row) row.scrollIntoView({block: "nearest"});
  };
  const look = async () => {
    const words = box.value.toLowerCase().split(/\s+/).filter(Boolean), mine = ++asked;
    found = places.filter(([name, kind]) => words.every((w) => `${name} ${kind}`.toLowerCase().includes(w))).slice(0, 8);
    at = 0;
    draw();
    if (words.join("").length < 3) return;
    const {skills} = await call("skills", null, {q: box.value}).catch(() => ({skills: []}));
    if (mine !== asked || !frameBox.isConnected) return;
    found = [...found, ...skills.slice(0, 5).map((s) => [s.name, "Skill", () => go("skills/" + s.id)])];
    draw();
  };
  box.addEventListener("input", look);
  box.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); at = found.length ? (at + (e.key === "ArrowDown" ? 1 : found.length - 1)) % found.length : 0; draw(); }
    if (e.key === "Enter") { e.preventDefault(); pick(at); }
  });
  frameBox.addEventListener("close", () => { frameBox.remove(); if (opener && opener.isConnected) opener.focus(); });
  frameBox.addEventListener("click", (e) => { if (e.target === frameBox) frameBox.close(); });
  document.body.append(frameBox);
  frameBox.showModal();
  look();
}

addEventListener("keydown", (e) => { if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k" && state && state.project) { e.preventDefault(); palette(); } });
