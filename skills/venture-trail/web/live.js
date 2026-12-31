"use strict";
/* The page for watched sources, and the parts of other pages for outside services, councils and the care of memory. Uses app.js and work.js. */

const KIND_NAMES = {feed: "Blog or news feed", youtube: "YouTube channel", hn: "Hacker News", github: "GitHub project", bluesky: "Bluesky", mastodon: "Mastodon", arxiv: "arXiv papers", page: "Page, for changes", pricing: "Page with prices", search: "Search service"};
const outside = (url, text) => /^https?:\/\//.test(url || "") ? h("a", {href: url, target: "_blank", rel: "noopener noreferrer"}, text) : text;

Object.assign(views, {
  async watching() {
    const w = await call("watching"), due = w.sources.filter((s) => s.due && !s.paused).length;
    const act = (body, text) => attempt(async () => { const done = await call("watch", body); await fresh(null, typeof text === "function" ? text(done) : text); });
    const read = (all) => { notice("Reading the sources. This can take a minute…"); return act({what: "run", all}, (d) => `${plural(d.read, "source")} read, ${plural(d.new, "new item")}.${d.failed.length ? " Not read: " + d.failed.join("; ") : ""}`); };
    const status = (s) => s.paused ? tag("Paused") : s.error ? tag("Could not be read", "bad") : s.due ? tag("Due", "warn") : tag("Up to date", "good");
    const item = (i) => {
      const touches = w.touches[i.n] || [];
      return h("li", {class: "card"}, h("div", {class: "row apart"}, h("h3", {}, outside(i.url, i.title)), h("span", {class: "soft num"}, `${i.score} points`)),
        i.text && i.text !== i.title ? h("p", {class: "detail"}, i.text.length > 260 ? i.text.slice(0, 258) + "…" : i.text) : null, h("p", {class: "soft small"}, `${i.published ? "Published " + shortDay(i.published.slice(0, 10)) + ". " : ""}${say(i.reasons.join("; "))}`),
        touches.length ? h("p", {class: "small"}, "May touch ", touches.map((r, n) => [n ? ", " : "", link(r.record, r.title)])) : null,
        h("div", {class: "row"}, i.record ? h("span", {class: "small"}, "Kept as ", link(i.record)) : button("Keep as a source…", () => keepItem(i, touches), "small", `Keep as a source: ${i.title}`)));
    };
    return [head("Watching", "Public places you follow. Only titles and short excerpts are read, and nothing is read until you ask.", {actions: [w.sources.length ? button("Read all now", () => read(true)) : null, button("Watch something", () => watchBox(w.kinds, act), "main")]}),
      w.sources.length ? section("Sources", due ? `${plural(due, "source")} can be read again.` : null, table(["Name", "Kind", "Last read", "State", "Change"], w.sources.map((s) => [h("div", {}, h("strong", {}, s.name), s.error ? h("p", {class: "detail"}, s.error) : null), KIND_NAMES[s.kind] || s.kind, s.last ? shortDay(s.last.slice(0, 10)) : "Never", status(s),
        h("span", {class: "row"}, button(s.paused ? "Resume" : "Pause", () => act({what: s.paused ? "resume" : "pause", id: s.id}, "Saved."), "small", `${s.paused ? "Resume" : "Pause"} ${s.name}`), button("Remove", () => act({what: "remove", id: s.id}, "Removed. What it found before stays."), "small", `Remove ${s.name}`))])),
      due ? h("div", {class: "row gap"}, button("Read what is due", () => read(false))) : null) : blank("watching", "Nothing is watched yet", "Follow a competitor's prices, a project on GitHub, a blog or a search on Hacker News. You see what is new and which of your records it may touch.", button("Watch something", () => watchBox(w.kinds, act))),
      w.decisions.length ? section("Decisions that may need another look", "Matched by words, so this can be wrong. Nothing was changed.", list(w.decisions, (d) => h("li", {}, h("div", {class: "what"}, link(d.record, d.title), h("p", {class: "detail"}, d.why))), {class: "rows"})) : null,
      w.items.length ? section("What is new", "The best matches with your records and your focus come first on each day.", list(w.items, item, {class: "stack"})) : w.sources.length ? section("What is new", null, h("p", {class: "soft"}, w.last ? "Nothing was found that is worth a look." : "Read the sources to see what is there.")) : null,
      w.sources.length ? section("Focus", "Say what you want to hear about, and what not. It only changes the order.", h("form", {class: "row find", onsubmit: (e) => { e.preventDefault(); act({what: "focus", text: new FormData(e.target).get("text")}, "Saved. It counts from the next reading."); }},
        h("div", {class: "grow"}, h("input", {name: "text", value: w.focus, "aria-label": "Focus", placeholder: "Such as: booking software, no-shows. Not: hiring"})), h("button", {type: "submit"}, "Save"))) : null];
  },
});

function watchBox(kinds, act) {
  const hint = h("p", {class: "soft small", "aria-live": "polite"}), kind = input("kind", "What to watch", {choices: Object.keys(kinds).filter((k) => k !== "search").map((k) => [k, KIND_NAMES[k] || k])});
  const tell = () => { hint.textContent = `Give ${kinds[kind.querySelector("select").value]}.`; };
  kind.addEventListener("change", tell);
  tell();
  dialog("Watch something", h("div", {}, h("p", {class: "lead"}, "It is read once now, to see that it works. The address is all that is sent."), kind, hint, input("target", "Address or name"), input("every", "How often it is due", {choices: [["day", "Every day"], ["week", "Every week"], ["month", "Every month"]]}),
    input("focus", "What you want from it", {required: false, hint: "Such as: pricing, churn. Not: hiring"})), "Watch this", async (data) => {
    const done = await call("watch", {what: "add", ...Object.fromEntries(data)});
    return () => fresh(null, `Added.${done.newest.length ? " Newest there: " + done.newest[0] : ""}`);
  });
}

function keepItem(i, touches) {
  const places = state.records.filter((r) => ["claim", "assumption", "fact"].includes(r.type) && r.state !== "retracted"), first = touches.map((t) => t.record);
  places.sort((a, b) => first.includes(b.record) - first.includes(a.record));
  dialog("Keep as a source", h("div", {}, h("p", {class: "lead"}, i.title), h("p", {class: "soft"}, "Its page is opened to check the words. It counts for or against something only if you say so."),
    input("side", "What it shows", {required: false, choices: [["", "Nothing yet, only keep it"], ["supports", "It speaks for…"], ["contradicts", "It speaks against…"]]}),
    input("record", "Which record", {required: false, choices: [["", "None"], ...places.map((r) => [r.record, `${r.title.slice(0, 90)} (${r.record})`])]})), "Keep", async (data) => {
    const side = data.get("side"), done = await call("watch", {what: "keep", item: i.n, side, record: side ? data.get("record") : ""});
    return () => fresh("record/" + done.record, done.reopened.length ? `Kept. ${plural(done.reopened.length, "record")} need another look.` : "Kept.");
  });
}

/* Outside services, on the page Connections. */
async function servicesView() {
  const s = await call("services"), proof = {live: ["Used for real", "good"], listed: ["Starts, no account tried", "warn"], contract: ["Checked on paper", "warn"], documented: ["Checked on paper", "warn"], untested: ["Not tested", "warn"]};
  const state_ = (c) => tag(say(c.state), c.state === "working" ? "good" : c.state === "never tested" ? "" : "bad");
  return section("Other services", "Reached through servers that others maintain. You add one, look at its tools and accept them. Anything that changes something is shown first and needs a code. This is done in the terminal, so no page can do it for you.",
    s.connected.length ? table(["Name", "Starts or contacts", "State", "Tools accepted"], s.connected.map((c) => [c.name, h("span", {class: "url"}, c.target), h("div", {}, state_(c), c.reason ? h("p", {class: "detail"}, c.reason) : null), String(c.accepted)])) : null,
    h("details", {class: "gap"}, h("summary", {}, `${s.presets.length} services that can be added`), table(["Service", "For", "Needs", "How far it was checked"], s.presets.map((p) => [h("div", {}, h("strong", {}, p.title), h("p", {class: "id"}, p.id)), p.about, p.needs.length ? list(p.needs, (n) => h("li", {class: "id"}, n), {class: "bare"}) : "No key", tag(...proof[p.proof])]))),
    command(`${state.program} connect presets`));
}

/* What in memory needs a person's eye. */
async function careView() {
  const c = await call("care"), names = (n) => `${n[0]} and ${n[1]}`;
  if (!c.ties.length && !c.clashes.length && !c.repeats.length && !c.expired.length) return null;
  const say_ = (body, text) => attempt(async () => { await call("tie", {...body, request: crypto.randomUUID()}); await fresh(null, text); });
  const both = (r, n) => h("strong", {}, link(r[0], n[0]), " and ", link(r[1], n[1]));
  const row = (what, why, ...acts) => h("li", {}, h("div", {class: "what"}, what, why ? h("p", {class: "detail"}, why) : null), h("span", {class: "row"}, acts));
  return section("Worth a look", "Suggestions, worked out from your records. Nothing changes until you decide.", h("ul", {class: "rows"},
    c.clashes.map((x) => row(both(x.records, x.names), `May not both hold: ${x.why.join(", ")}`, tag("Compare", "warn"), button("Both hold", () => say_({accept: false, clash: true, one: x.records[0], other: x.records[1]}, "Noted. It comes back if one of them changes."), "small", `Both hold: ${names(x.names)}`))),
    c.repeats.map((x) => row(both(x.records, x.names), "They say the same.", button("Make one of them…", () => attempt(() => confirmChange({action: "merge", id: x.records[1], other: x.records[0], reason: "They say the same"}, "Join these two records?", `${x.records[1]} is withdrawn, and its evidence goes to ${x.records[0]}, “${x.names[0]}”. You can undo this in the history.`)), "small", `Make one of ${names(x.names)}`))),
    c.expired.map((x) => row(link(x.record, x.title), `Nobody checked it again after ${shortDay(x.expires)}.`, button("It ended then…", () => attempt(() => confirmChange({action: "close", id: x.record, reason: "It was not true any longer"}, "End this fact?")), "small", `It ended then: ${x.title}`), button("Still true…", () => attempt(async () => correct(await call("record", null, {id: x.record}))), "small", `Still true: ${x.title}`))),
    c.ties.map((x) => row(both([x.one, x.other], x.names), `${x.why}.`, button("Connect", () => say_({accept: true, one: x.one, other: x.other, how: x.how}, "Connected."), "small", `Connect ${names(x.names)}`), button("Not related", () => say_({accept: false, one: x.one, other: x.other}, "Noted."), "small", `Not related: ${names(x.names)}`)))));
}

/* What a council came to, on the page of its run. */
function councilView(c) {
  if (!c) return null;
  const points = (items, none) => items.length ? list(items, (e) => h("li", {}, e.text, e.settled_by ? h("span", {class: "soft"}, ` Settled by: ${e.settled_by}`) : null)) : h("p", {class: "soft"}, none);
  return [c.summary ? section("What the council came to", "Opinions of models. That they agree does not make something true.", h("p", {class: "lead"}, c.summary), c.next ? h("p", {}, h("strong", {}, "Next: "), c.next) : null,
    h("div", {class: "sides plain"}, h("div", {}, h("h3", {}, "Agreed"), points(c.agreement, "Nothing was agreed by everyone.")), h("div", {}, h("h3", {}, "Still disputed"), points(c.disagreements, "No dispute was stated."), h("h3", {class: "gap"}, "Minority view"), points(c.minority, "None.")))) : null,
    section("Who took part", null, list(c.seats, (s) => h("li", {}, h("div", {class: "what"}, h("strong", {}, `${s.letter}. ${s.view}`), h("p", {class: "detail"}, s.now || s.first || "No answer yet"), s.moved_by ? h("p", {class: "soft small"}, `Changed by: ${s.moved_by}`) : null), h("span", {class: "kind"}, s.by || "Waiting")), {class: "rows"}))];
}
