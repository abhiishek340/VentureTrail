"use strict";
/* The pages for calculators and checks, and for what works. Uses the helpers in app.js and work.js. */

const CHECKED = {GUIDANCE_ONLY: ["Written guide", ""], IMPLEMENTED: ["Not checked", "warn"], STRUCTURALLY_VALIDATED: ["Runs, not compared", "warn"], FIXTURE_TESTED: ["Tested with examples", "good"],
  INTEGRATION_TESTED: ["Tested together", "good"], LIVE_VERIFIED: ["Used for real", "good"], BLOCKED: ["Not testable here", "bad"], DEPRECATED: ["Replaced", "bad"]};
const checkedTag = (s) => tag(...CHECKED[s]);

Object.assign(views, {
  async tools(id) {
    if (id) return toolView(await call("tools", null, {id}));
    const {tools, categories} = await call("tools"), q = store.get("tool-q") || "", words = q.toLowerCase().split(/\s+/).filter(Boolean);
    const found = tools.filter((t) => words.every((w) => `${t.id} ${t.title} ${t.about} ${t.needs} ${categories[t.skill]}`.toLowerCase().includes(w)));
    const groups = Map.groupBy ? Map.groupBy(found, (t) => categories[t.skill]) : found.reduce((m, t) => m.set(categories[t.skill], [...(m.get(categories[t.skill]) || []), t]), new Map());
    return [head("Calculators and checks", `${tools.length} small programs that came with the skills. They run on this computer, without a network, and see only what you give them.`),
      h("form", {role: "search", class: "row find", onsubmit: (e) => { e.preventDefault(); store.set("tool-q", new FormData(e.target).get("q").trim()); render(); }}, h("div", {class: "grow"}, h("input", {type: "search", name: "q", value: q, "aria-label": "Search calculators and checks", placeholder: "Search, such as: forecast"})), h("button", {type: "submit"}, "Search")),
      found.length ? [...groups].sort(([a], [b]) => a.localeCompare(b)).map(([name, group]) => section(name, null, list(group, (t) => h("li", {class: "card"}, h("div", {class: "row apart"}, h("h3", {}, h("a", {href: `#/tools/${t.id}`}, t.title)), checkedTag(t.status)), h("p", {class: "soft"}, t.about)), {class: "cards"}))) : blank("search", "Nothing found", `Nothing matches “${q}”.`, button("Show all", () => { store.set("tool-q", ""); render(); }))];
  },

  async abilities() {
    const a = await call("abilities");
    const tally = (title, counts, total, more) => h("section", {class: "card"}, h("h2", {}, title), h("p", {class: "soft num"}, `${total} in all${more || ""}`), h("table", {class: "tally"}, h("tbody", {}, Object.entries(counts).map(([s, n]) => h("tr", {}, h("td", {}, checkedTag(s)), h("td", {}, n))))));
    const groups = [...new Set(a.features.map((f) => f.group))];
    return [head("What works", "How far each part was really checked. A written guide is not counted as a working program."),
      h("div", {class: "cards"}, tally("Skills", a.skills, a.total.skills), tally("Calculators and checks", a.tools, a.total.tools, `. ${a.total.helpers} more only serve others`)),
      ...groups.map((g) => section(g, null, table(["Part", "Checked", "Here now", "How it was checked, and its limits"], a.features.filter((f) => f.group === g).map((f) => [f.name, checkedTag(f.status), f.needs && f.needs.length ? f.ready ? tag("Found", "good") : tag("Needs setup") : tag("Built in", "good"), [h("p", {}, f.proof), f.limits ? h("p", {class: "soft"}, f.limits) : null, f.needs && f.needs.length ? h("p", {class: "soft"}, `Needs: ${f.needs.join(", ")}`) : null]])))),
      a.look.length ? section("Calculators to be careful with", "These run, but their results were not compared with known ones, or something better replaces them.", list(a.look, (t) => h("li", {}, h("div", {class: "what"}, h("a", {href: `#/tools/${t.id}`}, t.title), t.problems.length ? h("p", {class: "detail"}, t.problems.map((x) => x.replace(/[.]?$/, ".")).join(" ")) : null), checkedTag(t.status)), {class: "rows"})) : null,
      section("What the words mean", null, h("dl", {class: "facts"}, Object.entries(a.meanings).map(([s, text]) => [h("dt", {}, checkedTag(s)), h("dd", {}, text)])))];
  },
});

/* One tool: its example is filled in, and every part of it can be replaced. */
function toolView(t) {
  const out = h("div", {"aria-live": "polite"}), words = (args) => args.map((a) => /[\s"']/.test(a) || !a ? JSON.stringify(a) : a).join(" ");
  const read = (text) => (text.match(/"(?:\\.|[^"\\])*"|\S+/g) || []).map((a) => a.startsWith("\"") ? JSON.parse(a) : a);
  const sheet = h("div", {});
  const fill = (example) => {
    const files = Object.entries(example.files || {});
    sheet.replaceChildren(h("p", {class: "soft"}, `The example: ${example.why || "none"}`), input("args", "Options", {required: false, hint: "As in the list of options below"}), ...files.map(([name]) => input(`file:${name}`, name, {kind: "area", required: false})), example.stdin === undefined ? "" : input("stdin", "Input", {kind: "area", required: false}));
    sheet.querySelector("[name=args]").value = words(example.args || []);
    for (const [name, text] of files) { const box = sheet.querySelector(`[name="${CSS.escape(`file:${name}`)}"]`); box.value = typeof text === "string" ? text : JSON.stringify(text, null, 1); box.rows = Math.min(16, box.value.split("\n").length + 1); box.classList.add("code"); }
    if (example.stdin !== undefined) sheet.querySelector("[name=stdin]").value = example.stdin;
  };
  const run = (save) => attempt(async () => {
    const data = new FormData(form), files = Object.fromEntries([...data].filter(([k]) => k.startsWith("file:")).map(([k, v]) => [k.slice(5), v]));
    out.replaceChildren(h("p", {class: "soft gap"}, "Working…"));
    try {
      const r = await call("use", {id: t.id, args: read(data.get("args")), files, stdin: data.get("stdin"), save});
      if (r.record) { await refresh(); notice(`Kept as ${r.record}.`); }
      out.replaceChildren(section("Result", r.code ? `It ended with code ${r.code}. For a check this can mean that it found something.` : null, r.output ? h("pre", {tabindex: "0", "aria-label": "Result"}, r.output) : null, r.trouble ? h("pre", {tabindex: "0", "aria-label": "Remarks"}, r.trouble) : null,
        Object.entries(r.made).map(([name, text]) => [h("h3", {class: "gap"}, name), h("pre", {tabindex: "0", "aria-label": name}, text)])));
      out.scrollIntoView({block: "nearest"});
    } catch (problem) { out.replaceChildren(h("p", {class: "error gap"}, problem.message)); }
  });
  const form = h("form", {onsubmit: (e) => { e.preventDefault(); run(false); }}, sheet, h("div", {class: "row gap"}, h("button", {type: "submit", class: "main"}, "Run"), state.project ? button("Run and keep the result", () => run(true)) : null));
  fill(t.cases[0] || {});
  const page = [head(t.title, t.about, {crumbs: [["tools", "Calculators and checks"], t.title], meta: [checkedTag(t.status)]}),
    t.problems.length ? h("section", {class: "banner"}, h("h2", {}, icon("alert"), "Mind"), lines(t.problems)) : null,
    h("p", {class: "soft"}, t.meaning, ". ", t.needs ? `Needs: ${t.needs}. ` : "", "Part of the skill ", h("a", {href: `#/skills/${t.skill}`}, t.skill.replaceAll("-", " ")), "."),
    section("Try it", "The data is made up. Replace it with yours.", t.cases.length > 1 ? input("example", "Example", {choices: t.cases.map((c, n) => [n, `${n + 1}. ${c.why.length > 90 ? c.why.slice(0, 88) + "…" : c.why}`])}) : null, form, out),
    section("All options", null, h("pre", {tabindex: "0", "aria-label": "Options"}, t.options), command(`${state.program} tools show ${t.id}`)),
    h("p", {class: "soft"}, `From ${t.license.repo}, under ${t.license.license}. ${t.license.copyright}`)];
  const pick = page[3].querySelector("[name=example]");
  if (pick) pick.addEventListener("change", () => { fill(t.cases[pick.value]); out.replaceChildren(); });
  return page;
}
