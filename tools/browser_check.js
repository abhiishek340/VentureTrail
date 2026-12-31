"use strict";
/* Checks the interface in a real browser, with fictional demo data in temporary folders.

     node tools/browser_check.js                 layout, access and journey
     node tools/browser_check.js layout          no overflow, no touching map labels, at 23 sizes
     node tools/browser_check.js access          axe-core and keyboard checks, light and dark
     node tools/browser_check.js journey         clicks through every page and form
     node tools/browser_check.js pictures DIR    compares with the pictures in DIR, or saves them if DIR is empty

   This is for people who work on the interface. It needs Node and two packages that are not part of VentureTrail:
     npm install --no-save --prefix SOME_FOLDER playwright-core axe-core
     NODE_PATH=SOME_FOLDER/node_modules node tools/browser_check.js
   Set VT_BROWSER to the path of a Chromium or Chrome program if Playwright has not installed one,
   and VT_ENGINE=webkit to use WebKit. */
const {spawn} = require("child_process"), fs = require("fs"), os = require("os"), path = require("path");
const playwright = require("playwright-core");
const ROOT = path.dirname(__dirname);
const PAGES = ["today", "ask", "work", "goals", "evidence", "support", "memory", "tests", "watching", "figures", "release", "share", "history", "skills", "tools", "tools/saas-metrics-coach/metrics_calculator", "connections", "abilities", "record/DAT-1", "record/CLM-2", "record/decide", "skills/product-launch"];
const SIZES = [[320, 568], [360, 800], [375, 812], [390, 844], [430, 932], [568, 320], [844, 390], [768, 1024], [820, 1180], [1024, 768], [1100, 800], [1120, 800], [1280, 720], [1366, 768], [1440, 900], [1470, 801], [1536, 864], [1728, 1117], [1920, 1080], [2560, 1440],
  [1152, 720], [960, 600], [720, 450]];  // The last three are a window of 1440 x 900 at 125, 150 and 200% zoom; 320 is 1280 at 400%.
const LONG = "Neighbourhood equipment lending and maintenance reminders for municipal libraries, second attempt";

function serve(command, folder = ROOT) {
  return new Promise((ok, no) => {
    const child = spawn("python3", ["-u", path.join(ROOT, "vt.py"), ...command, "--no-open"], {cwd: folder});
    let text = "";
    const read = (d) => { text += d; const url = text.match(/http:\S+/); if (url) ok({url: url[0], stop: () => child.kill("SIGINT")}); };
    child.stdout.on("data", read);
    child.stderr.on("data", read);
    child.on("exit", () => no(new Error("The server stopped: " + text)));
  });
}

/* Runs `use(page)` in a browser window of its own and reports every script error in it. */
async function visit(browser, url, options, use) {
  const context = await browser.newContext({viewport: {width: 1440, height: 900}, reducedMotion: "reduce", ...options});
  const page = await context.newPage(), wrong = [];
  page.setDefaultTimeout(8000);
  page.on("pageerror", (e) => wrong.push("script error: " + e.message));
  page.on("console", (m) => { if (m.type() === "error" && !/status of 4\d\d/.test(m.text())) wrong.push("console: " + m.text()); });
  await page.goto(url);
  await page.waitForSelector("main h1").catch(async () => { throw new Error(`The page did not open: ${await page.evaluate(() => document.querySelector("main").innerText)} ${wrong.join(" ")}`); });
  try { wrong.push(...(await use(page, context) || [])); } finally { await context.close(); }
  return wrong;
}

async function open(page, route) {
  await page.evaluate(async (route) => {
    const main = document.querySelector("main"), old = main.firstChild;
    if (location.hash === "#/" + route) return;
    location.hash = "#/" + route;
    for (let i = 0; i < 200 && main.firstChild === old; i++) await new Promise((r) => setTimeout(r, 20));
    for (let i = 0; i < 200 && document.querySelector(".land:not(.drawn)"); i++) await new Promise((r) => setTimeout(r, 20));
    await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
  }, route);
}

/* Runs in the page: what sticks out, touches, is too small or has no name? */
function flaws() {
  const found = [], seen = (e) => e.checkVisibility({visibilityProperty: true}) && e.getBoundingClientRect().width > 1;
  const over = document.documentElement.scrollWidth - innerWidth;
  if (over > 0) found.push(`${over}px wider than the window`);
  for (const e of document.querySelectorAll("main :is(h1, h2, h3, p, button, a, li, dd, input, select)")) {
    if (!seen(e) || e.closest(".scroll, pre, .points, .unseen")) continue;
    const r = e.getBoundingClientRect();
    if (r.right > innerWidth + 1 || r.left < -1) found.push(`sticks out: ${e.tagName} ${e.textContent.slice(0, 40)}`);
  }
  for (const e of document.querySelectorAll("button, select, input, nav a, .points a")) {
    if (!seen(e) || e.closest("[inert]") || e.matches("#theme input")) continue;
    if (!(e.textContent.trim() || e.getAttribute("aria-label") || (e.labels && e.labels.length))) found.push(`no name: ${e.outerHTML.slice(0, 80)}`);
    const r = e.getBoundingClientRect();
    if (!e.closest(".points") && !e.matches("[type=checkbox], [type=radio]") && (r.height < 24 || r.width < 24)) found.push(`small target ${Math.round(r.width)}x${Math.round(r.height)}: ${e.textContent.slice(0, 30)}`);
    if (e.tagName === "BUTTON" && e.scrollWidth > e.clientWidth + 1) found.push(`cut off: ${e.textContent.slice(0, 40)}`);
  }
  const land = document.querySelector(".land");
  if (land) {
    const words = textBox;
    const edge = land.getBoundingClientRect(), boxes = [...land.querySelectorAll(".plate")].filter(seen).map((e) => [e.textContent, e.getBoundingClientRect()]);
    for (const e of land.querySelectorAll(".title :is(h1, h2, p)")) if (seen(e)) boxes.push([e.textContent, words(e)]);
    boxes.forEach(([name, a], i) => {
      if (a.left < edge.left || a.right > edge.right + 1 || a.top < edge.top || a.bottom > edge.bottom) found.push(`leaves the map: ${name}`);
      for (const [other, b] of boxes.slice(i + 1)) if (a.left < b.right && b.left < a.right && a.top < b.bottom - 1 && b.top < a.bottom - 1) found.push(`touching on the map: ${name} / ${other}`);
    });
    for (const dot of land.querySelectorAll(".dot")) if (getComputedStyle(dot).display !== "none") {
      const d = dot.getBoundingClientRect();
      if (d.bottom > edge.bottom || d.right > edge.right) found.push("the route leaves the map");
      for (const e of land.querySelectorAll(".title :is(h1, h2, p)")) { const w = words(e); if (seen(e) && d.left < w.right && w.left < d.right && d.top < w.bottom && w.top < d.bottom) found.push(`the route crosses: ${e.textContent}`); }
    }
  }
  return [...new Set(found)];
}

async function layout(browser) {
  const demo = await serve(["demo"]), folder = fs.mkdtempSync(path.join(os.tmpdir(), "vt-check-")), own = await serve(["serve"], folder), wrong = [];
  try {
    await visit(browser, own.url, {}, async (page) => {  // A project with a very long name and long words in it.
      await page.getByRole("button", {name: "Start a project"}).click();
      await page.getByLabel("Name", {exact: true}).fill(LONG);
      await page.getByRole("button", {name: "Start", exact: true}).click();
      await page.waitForSelector(".stages");
      await page.evaluate(async (name) => {
        const word = "x".repeat(90);
        await call("add", {type: "claim", data: {statement: `${name} ${word}`, kind: "belief"}, request: crypto.randomUUID()});
        await call("add", {type: "source", data: {title: name, ref: `${"a-long-path/".repeat(14)}`, observed: state.day, quality: "firsthand"}, request: crypto.randomUUID()}).catch(() => {});
        await call("add", {type: "task", data: {title: name, acceptance: `${name} ${word}`, owner: "Someone with a remarkably long name", priority: 3, due: state.day}, request: crypto.randomUUID()}).catch(() => {});
      }, LONG);
    });
    const todo = SIZES.flatMap((size) => [[size, demo.url, PAGES], [size, own.url, ["today", "goals", "evidence", "support", "record/CLM-1", "share"]]]);
    await Promise.all(Array.from({length: 4}, async () => {
      for (let job = todo.shift(); job; job = todo.shift()) {
        const [[width, height], url, pages] = job;
        wrong.push(...(await visit(browser, url, {viewport: {width, height}}, async (page) => {
          const found = [];
          for (const route of pages) { await open(page, route); found.push(...(await page.evaluate(flaws)).map((f) => `${route}: ${f}`)); }
          return found;
        })).map((f) => `${width}x${height} ${url === own.url ? "long names, " : ""}${f}`));
      }
    }));
    console.log(`layout: ${SIZES.length} sizes, ${PAGES.length} pages and 6 pages with long names`);
  } finally { demo.stop(); own.stop(); }
  return wrong;
}

async function access(browser) {
  const axe = fs.readFileSync(require.resolve("axe-core/axe.min.js"), "utf8"), demo = await serve(["demo"]), wrong = [];
  const scan = async (page, where) => (await page.evaluate(async () => (await axe.run(document, {runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"]})).violations.map((v) => `${v.id}: ${v.nodes.length} x ${v.nodes[0].html.slice(0, 110)} ${v.nodes[0].any.map((a) => a.message).join(" ").slice(0, 160)}`))).map((v) => `${where}: ${v}`);
  const leave = async (page) => { await page.keyboard.press("Escape"); await page.waitForFunction(() => !document.querySelector("dialog")); };
  const run = (colorScheme, viewport) => visit(browser, demo.url, {colorScheme, viewport, bypassCSP: true}, async (page) => {
    const found = [], name = `${colorScheme} ${viewport.width}`;
    await page.evaluate(axe);
    for (const route of PAGES) { await open(page, route); found.push(...await scan(page, `${name} ${route}`)); }
    await open(page, "support");
    await page.getByRole("button", {name: "Add a claim"}).click();
    await page.getByRole("button", {name: "Save"}).click();
    found.push(...await scan(page, `${name} form with a mistake`));
    await leave(page);
    await page.keyboard.press("Control+k");
    await page.waitForSelector("#found li");
    found.push(...await scan(page, `${name} search`));
    await leave(page);
    await open(page, "record/DAT-1");
    await page.getByRole("button", {name: "Leave it out, row 3"}).click();
    await page.getByRole("button", {name: "Show the effect"}).click();
    await page.getByText("What changes").waitFor();
    found.push(...await scan(page, `${name} preview of a change`));
    await leave(page);
    if (viewport.width < 900) { await page.locator("#menu").click(); found.push(...await scan(page, `${name} menu`)); }
    return found;
  });
  const keys = () => visit(browser, demo.url, {}, async (page) => {
    const found = [], active = () => page.evaluate(() => document.activeElement.id || document.activeElement.textContent.trim().slice(0, 40));
    const expect = async (what, is) => { if (!await is) found.push(`keyboard: ${what} (focus is on “${await active()}”)`); };
    await page.keyboard.press("Tab");
    await expect("the first stop skips to the content", active().then((a) => a === "Skip to content"));
    let bare = [];
    for (let i = 0; i < 45; i++) {
      await page.keyboard.press("Tab");
      const plain = await page.evaluate(() => { const e = document.activeElement; if (e === document.body) return null; const shown = [e, e.closest("label"), e.querySelector(".plate")].filter(Boolean).some((n) => getComputedStyle(n).outlineStyle !== "none" && parseFloat(getComputedStyle(n).outlineWidth) >= 2); return shown ? null : e.outerHTML.slice(0, 90); });
      if (plain) bare.push(plain);
    }
    if (bare.length) found.push(`keyboard: no visible focus on ${bare.join(" | ")}`);
    await open(page, "support");
    const add = page.getByRole("button", {name: "Add a claim"});
    await add.focus();
    await page.keyboard.press("Enter");
    await page.waitForSelector("dialog");
    await expect("a form starts in its first field", page.evaluate(() => Boolean(document.activeElement.closest("dialog") && document.activeElement.matches("textarea, input"))));
    for (let i = 0; i < 40; i++) await page.keyboard.press("Tab");
    await expect("focus stays in the form", page.evaluate(() => document.activeElement === document.body || Boolean(document.activeElement.closest("dialog"))));
    await leave(page);
    await expect("focus returns to the button", page.evaluate(() => document.activeElement.textContent === "Add a claim"));
    return found;
  });
  const drawer = () => visit(browser, demo.url, {viewport: {width: 390, height: 844}}, async (page) => {
    const found = [], check = async (what, f) => { if (!await page.evaluate(f)) found.push("menu: " + what); };
    await check("a closed menu is out of reach", () => document.getElementById("side").inert);
    await page.locator("#menu").click();
    await check("focus moves into the menu", () => Boolean(document.activeElement.closest("#side")) && document.querySelector("main").inert);
    await page.keyboard.press("Escape");
    await check("Escape closes it and focus returns", () => document.activeElement.id === "menu" && document.getElementById("menu").getAttribute("aria-expanded") === "false");
    await page.locator("#menu").click();
    await page.mouse.click(380, 500);
    await check("a click beside it closes it", () => document.getElementById("scrim").hidden);
    await page.locator("#menu").click();
    await page.locator("nav").getByText("Claims").click();
    await page.getByRole("heading", {name: "Claims", level: 1}).waitFor();
    await check("it closes after choosing a page", () => document.getElementById("scrim").hidden && !document.querySelector("main").inert);
    return found;
  });
  try {
    const big = {width: 1440, height: 900}, small = {width: 390, height: 844};
    wrong.push(...(await Promise.all([run("dark", big), run("light", big), run("dark", small), run("light", small), keys(), drawer()])).flat());
    console.log(`access: ${PAGES.length} pages, 3 dialogs and the menu, light and dark, wide and narrow; keyboard`);
  } finally { demo.stop(); }
  return wrong;
}

/* Runs in the page: uses every page and form the way a person would. */
async function clicks() {
  const log = [], wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const until = async (f, what) => { for (let i = 0; i < 300; i++) { try { const v = f(); if (v) return v; } catch { /* Not there yet. */ } await wait(40); } throw new Error("waited in vain for " + what); };
  const q = (s, r = document) => r.querySelector(s), all = (s, r = document) => [...r.querySelectorAll(s)], box = () => all("dialog").pop();
  const find = (text, r = document) => all("button, summary", r).find((b) => b.textContent.trim().startsWith(text) && !b.disabled);
  const press = async (text, r) => (await until(() => find(text, r ? r() : document), "button " + text)).click();
  const main = () => q("main"), set = (name, v) => { const e = q(`[name="${name}"]`, box()); e.value = v; e.dispatchEvent(new Event("input", {bubbles: true})); e.dispatchEvent(new Event("change", {bubbles: true})); };
  const to = async (p) => { const old = main().firstChild; if (location.hash === "#/" + p) return; location.hash = "#/" + p; await until(() => main().firstChild !== old, "page " + p); await wait(30); };
  const closed = () => until(() => !box(), "the dialog to close: " + (box() ? box().innerText : "").slice(0, 160));
  const must = (yes, what) => { if (!yes) throw new Error(what); };
  const fill = () => all(".body input:not([type=checkbox], [type=radio]), .body textarea, .body select", box()).filter((i) => i.required && !i.value && !i.disabled).forEach((i) => { i.value = i.type === "date" ? state.day : i.type === "number" ? 1 : i.tagName === "SELECT" ? i.options[i.options.length - 1].value : "Seen in the order list"; });
  const effect = async (reason) => { await until(() => box() && q("[name=reason]", box()), "reason"); if (reason) set("reason", reason); await press("Show the effect", box); await press("Apply this change", box); await closed(); await wait(200); };
  const t = async (name, f) => { try { await f(); log.push([true, name]); } catch (e) { log.push([false, `${name}: ${e.message}`]); all("dialog").forEach((d) => d.close()); await wait(80); } };
  const stale = () => state.stages.filter((s) => s.state === "stale").map((s) => s.stage);

  for (const p of VIEWS.flatMap(([, items]) => items.map(([id]) => id))) await t("page " + p, async () => { await to(p); must(q("h1", main()) && !q(".wrong"), "not shown"); });
  await t("every record opens", async () => { for (const r of state.records) { await to("record/" + r.record); must(!q(".wrong"), r.record); } });
  await t("guided demo: back, skip, hide and show", async () => { await to("today"); await press("Skip"); await until(() => /Step 2/.test(q(".guide").textContent), "step 2"); await press("Back"); await until(() => /Step 1/.test(q(".guide").textContent), "step 1"); await press("Hide"); await until(() => !q(".guide"), "no guide"); await press("Show it again"); await until(() => q(".guide"), "guide"); });
  await t("a wrong row is left out and the decision opens again", async () => { await to("record/DAT-1"); all("td button", main())[2].click(); await effect(); await until(() => stale().includes("decide"), "the decision"); must(!stale().includes("market"), "the market step does not depend on it"); });
  await t("Today asks for the decision", async () => { await to("today"); must(/to decide/.test(q(".land h2").textContent), q(".land h2").textContent); must(all(".inbox .main").length === 1, "one main action"); });
  await t("History shows the old and the new value", async () => { await to("history"); await press("What changed", main); await until(() => q(".change"), "values"); });
  await t("undo from the history", async () => { await press("Undo", main); await effect("They confirmed it"); must(!stale().length, "still open: " + stale()); });
  await t("a missing answer is named next to its field", async () => { await to("support"); await press("Add a claim"); await until(box, "form"); await press("Save", box); await until(() => q(".problem", box()), "message"); must(document.activeElement.getAttribute("aria-invalid"), "focus"); });
  await t("typed text is not lost by one slip", async () => { set("statement", "Draft"); await press("Cancel", box); must(box(), "it closed"); await press("Discard", box); await closed(); });
  await t("add a claim", async () => { await to("evidence"); const a = q("#add"); a.value = "claim"; a.dispatchEvent(new Event("change")); await until(box, "form"); fill(); await press("Save", box); await closed(); await until(() => /record\/CLM/.test(location.hash), "record"); });
  await t("correct it", async () => { await wait(200); await press("Correct", main); await until(box, "form"); q(".body textarea", box()).value = "Seen in both order lists"; await effect("Wording"); });
  await t("withdraw it", async () => { await press("Withdraw", main); await effect("Test"); await until(() => /Withdrawn/.test(main().innerText), "state"); });
  await t("record a step", async () => { await to("today"); await press("Record the review"); await until(box, "form"); fill(); await press("Save", box); await closed(); await until(() => state.stages.find((s) => s.stage === "review").state === "current", "the review to stand"); });
  await t("filter by kind", async () => { await to("evidence"); all(".segments button")[1].click(); await until(() => all(".segments button")[1].getAttribute("aria-pressed") === "true", "filter"); all(".segments button")[0].click(); });
  await t("search the evidence", async () => { await wait(100); q("#q").value = "library"; q(".find button[type=submit]").click(); await until(() => /result/.test(q("main [aria-live]").textContent), "results"); q("#q").value = "zzzz"; q(".find button[type=submit]").click(); await until(() => /Nothing found/.test(main().innerText), "no results"); });
  await t("import a table", async () => { await press("Import a file", main); await until(box, "form"); const d = new DataTransfer(); d.items.add(new File(["order,amount\n1,10\n2,20\n2,20\n"], "sales.csv", {type: "text/csv"})); q("[name=file]", box()).files = d.files; set("observed", state.day); set("key", "order"); await press("Import", box); await until(() => /record\/DAT/.test(location.hash), "record"); await wait(300); if (box()) box().close(); });
  await t("a task is marked as done", async () => { await to("goals"); await press("Mark done"); await press("Apply this change", box); await closed(); await until(() => /Every task is closed/.test(main().innerText), "closed"); });
  await t("remember a fact, then recall it", async () => { await to("memory"); await press("Remember something"); await until(box, "form"); set("kind", "fact"); set("text", "Acme | plan | Pro"); await press("Remember", box); await closed(); await wait(200); q("main [name=q]").value = "Acme plan"; q("main form button").click(); await until(() => /Pro/.test(q(".answer").innerText), "answer"); });
  await t("work out a figure and save it", async () => { await to("figures"); all(".cards button")[0].click(); await until(box, "form"); await press("Work it out", box); await until(() => q("dl.result", box()), "result"); set("title", "My figure"); await press("Save", box); await closed(); await until(() => /record\/CAL/.test(location.hash) && /My figure/.test(q("h1", main()).textContent), "record"); });
  await t("ask for an answer", async () => { await to("ask"); await press("What did we decide?"); await until(() => q(".answer a"), "answer with its record"); });
  await t("ask for a plan and start it", async () => { await press("Plan the launch"); await until(() => q("main .steps"), "plan"); await press("Start", () => q("main [aria-live]")); await until(() => /#\/run\//.test(location.hash), "work"); });
  await t("a wrong result is refused, and the step given back", async () => { await wait(400); await press("Work on this", main); await until(box, "form"); must(q("pre", box()).textContent, "instructions"); set("answer", "nonsense"); await press("Check and save", box); await until(() => q(".error", box()), "refusal"); box().close(); await wait(150); await press("Give it back", main); await until(() => !find("Give it back"), "given back"); });
  await t("results as a document", async () => { await press("Read as a document"); await until(() => box() && q("pre", box()), "document"); box().close(); });
  await t("stop the work", async () => { await press("Stop this work"); await until(box, "form"); set("why", "Test"); await press("Stop", box); await closed(); await until(() => /Stopped/.test(main().innerText), "stopped"); });
  await t("find a skill", async () => { await to("skills"); q("main [name=q]").value = "pricing"; q("main form button").click(); await until(() => q(".cards a"), "skills"); q(".cards a").click(); await until(() => q("main pre"), "text"); });
  await t("switch a skill off and on", async () => { await press("Switch off here"); await press("Switch on"); await until(() => find("Switch off here"), "on"); });
  await t("plans and roles", async () => { store.set("skill-q", ""); await to("skills"); await press("Plans", main); await press("Use this plan", main); await until(box, "form"); box().close(); await press("Roles", main); await until(() => all("main .rows details").length > 9, "roles"); });
  await t("every draft can be read", async () => { await to("share"); for (const b of all(".picks button")) { b.click(); await until(() => b.getAttribute("aria-pressed") === "true" && q(".paper pre") && q(".paper pre").textContent.length > 40, b.textContent); } });
  await t("run a calculator on its example and keep the result", async () => { await to("tools/accessibility-audit/contrast_checker"); await press("Run", main); await until(() => /Result/.test(q("main form + div").innerText) && q("main form + div pre"), "result"); await press("Run and keep the result", main); await until(() => /Kept as/.test(document.body.innerText), "kept"); });
  await t("what really works", async () => { await to("abilities"); await until(() => /Used for real/.test(main().innerText) || /tested/i.test(main().innerText), "status"); must(all(".tally tr").length > 3, "counts"); });
  await t("the page for watching starts empty and reads nothing", async () => { await to("watching"); must(/Nothing is watched yet/.test(main().innerText), main().innerText.slice(0, 200)); });
  await t("health check", async () => { await to("connections"); await press("Check now"); await until(() => q(".checks"), "checks"); must(!all(".checks .bad").length, q(".checks").innerText); });
  await t("add and pause a report", async () => { await press("Add a report"); await until(box, "form"); set("title", "Weekly"); await press("Add", box); await closed(); await press("Pause", main); await until(() => find("Resume"), "paused"); });
  await t("search and go to", async () => { document.dispatchEvent(new KeyboardEvent("keydown", {key: "k", metaKey: true, bubbles: true})); await until(box, "search"); const f = q("#find"); f.value = "history"; f.dispatchEvent(new Event("input")); await wait(100); f.dispatchEvent(new KeyboardEvent("keydown", {key: "Enter", bubbles: true})); await until(() => location.hash === "#/history", "history"); });
  await t("a record that does not exist", async () => { await to("record/NOPE-9"); must(q(".wrong"), "message"); });
  await t("an address that does not exist", async () => { await to("nonsense"); must(q("h1", main()).textContent === "Today", "Today"); });
  return log;
}

async function journey(browser) {
  const wrong = [], demo = await serve(["demo"]), again = await serve(["demo"]);
  try {
    wrong.push(...await visit(browser, demo.url, {}, async (page) => {
      const log = await page.evaluate(clicks);
      console.log(`journey: ${log.filter(([ok]) => ok).length} of ${log.length} pass`);
      return log.filter(([ok]) => !ok).map(([, what]) => what);
    }));
    wrong.push(...await visit(browser, demo.url, {colorScheme: "light"}, async (page, context) => {
      const theme = (p) => p.evaluate(() => document.documentElement.dataset.theme), found = [];
      if (await theme(page) !== "light") found.push("theme: System does not follow the system");
      await page.locator("#theme").getByText("Dark").click();
      if (await theme(page) !== "dark") found.push("theme: Dark does not work");
      const other = await context.newPage();  // Another start has another port. The choice has to survive that.
      await other.goto(again.url);
      if (await theme(other) !== "dark") found.push("theme: the choice is lost at the next start");
      return found;
    }));
  } finally { demo.stop(); again.stop(); }
  return wrong;
}

/* The dates in the demo follow the calendar, so save new pictures and compare them on the same day. */
async function pictures(browser, folder) {
  if (!folder) return ["pictures: name a folder"];
  fs.mkdirSync(folder, {recursive: true});
  const demo = await serve(["demo"]), wrong = [];
  let saved = 0, same = 0;
  try {
    await Promise.all([["dark", 1440, 900], ["light", 1470, 801], ["dark", 390, 844]].map(([colorScheme, width, height]) => visit(browser, demo.url, {colorScheme, viewport: {width, height}}, async (page, context) => {
      const judge = await context.newPage();
      for (const route of PAGES) {
        await open(page, route);
        const file = path.join(folder, `${colorScheme}-${width}-${route.replaceAll("/", "-")}.png`);
        /* A picture has a largest size. A page with a very long list shows only its first window. */
        const fits = await page.evaluate(() => document.documentElement.scrollHeight < 7000), now = await page.screenshot({fullPage: fits});
        if (!fs.existsSync(file)) { fs.writeFileSync(file, now); saved += 1; continue; }
        const share = await judge.evaluate(async (pair) => {
          const [a, b] = await Promise.all(pair.map(async (data) => { const i = new Image(); i.src = "data:image/png;base64," + data; await i.decode(); const c = new OffscreenCanvas(i.width, i.height).getContext("2d"); c.drawImage(i, 0, 0); return c.getImageData(0, 0, i.width, i.height); }));
          if (a.width !== b.width || a.height !== b.height) return 1;
          let n = 0;
          for (let i = 0; i < a.data.length; i += 4) if (Math.abs(a.data[i] - b.data[i]) + Math.abs(a.data[i + 1] - b.data[i + 1]) + Math.abs(a.data[i + 2] - b.data[i + 2]) > 48) n += 1;
          return n / (a.data.length / 4);
        }, [fs.readFileSync(file).toString("base64"), now.toString("base64")]);
        if (share > .002) { wrong.push(`${path.basename(file)}: ${(share * 100).toFixed(1)}% differs`); fs.writeFileSync(file.replace(/\.png$/, ".new.png"), now); } else same += 1;
      }
    })));
    console.log(`pictures: ${saved} saved, ${same} the same`);
  } finally { demo.stop(); }
  return wrong;
}

(async () => {
  const [what, folder] = process.argv.slice(2), checks = {layout, access, journey, pictures};
  if (what && !checks[what]) throw new Error(`Choose from ${Object.keys(checks).join(", ")}`);
  const browser = await playwright[process.env.VT_ENGINE || "chromium"].launch({executablePath: process.env.VT_BROWSER || undefined});
  let wrong;
  try {
    wrong = what ? await checks[what](browser, folder) : (await Promise.all([layout, access, journey].map((check) => check(browser)))).flat();
  } finally { await browser.close(); }
  for (const line of wrong) console.log("  FAIL " + line);
  console.log(wrong.length ? `${wrong.length} problem${wrong.length > 1 ? "s" : ""}` : "Everything is in order");
  process.exitCode = wrong.length ? 1 : 0;
})().catch((problem) => { console.error(problem.message); process.exitCode = 1; });
