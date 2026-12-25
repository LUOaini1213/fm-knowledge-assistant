// Runs the scripts of a page on a small stand-in for the browser, with a made-up server, and prints what the page shows.
// node tests/pages.js <scenario>   (tests/test_pages.py calls it and checks the output)
"use strict";
const fs = require("fs"), path = require("path"), vm = require("vm");
const WEB = path.join(__dirname, "..", "src", "fmka", "web");

class Node {
  constructor(tag) {
    Object.assign(this, { tagName: tag.toUpperCase(), kids: [], attributes: {}, on: {}, dataset: {}, value: "", hidden: false, className: "" });
  }
  append(...kids) { this.kids.push(...kids); }
  replaceChildren(...kids) { this.kids = kids; }
  setAttribute(key, value) { this.attributes[key] = value; if (key === "value" || key === "id") this[key] = value; }
  addEventListener(name, call) { this.on[name] = call; }
  set textContent(text) { this.kids = [text]; }
  get textContent() { return this.kids.map((kid) => (kid instanceof Node ? kid.textContent : String(kid))).join(" "); }
  get children() { return this.kids.filter((kid) => kid instanceof Node); }
  get isConnected() { return true; }
  all() { return this.children.flatMap((kid) => [kid, ...kid.all()]); }
  scrollIntoView(how) { Node.moved.push([this.textContent, how.block]); }
  querySelector(selector) { return this.all().find((node) => (node.attributes.class || "").split(" ").includes(selector.slice(1))) || null; }
  select() {} blur() {}
  focus() { Node.focused = this; }
}

Node.moved = [];

/** A page with its two scripts. answer(path, body) returns the made-up reply of the server, or a promise of it. */
function open(script, address, storage, answer) {
  const roots = {}, clock = { now: 0, waiting: [] };
  const keys = [];
  const find = (selector) => {
    if (selector === ".cards .whole") {
      return Object.values(roots).flatMap((root) => root.all()).find((node) => node.attributes.class === "whole") || null;
    }
    const inside = Object.values(roots).flatMap((root) => root.all()).find((node) => `#${node.id}` === selector);
    return inside || (selector === "#value" || selector === "#next" ? null : (roots[selector] ||= new Node(selector)));
  };
  const document = { querySelector: find, querySelectorAll: () => [], createElement: (tag) => new Node(tag),
    addEventListener: (name, call) => { if (name === "keydown") keys.push(call); },
    documentElement: {}, activeElement: new Node("body"), title: "" };
  const press = (key) => keys.forEach((call) => call({ key, preventDefault() {} }));
  const page = { document, storage, find, clock, press, texts: (selector) => find(selector).textContent.replace(/\s+/g, " ").trim(),
    button: (text) => Object.values(roots).flatMap((root) => root.all()).find((node) => node.tagName === "BUTTON" && node.textContent.includes(text)) };
  const context = { console, URLSearchParams, document, location: { search: address }, performance: { now: () => clock.now },
    setTimeout: (call) => clock.waiting.push(call), matchMedia: () => ({ matches: false }), getSelection: () => null, navigator: {},
    localStorage: { getItem: (key) => storage[key] ?? null, setItem: (key, value) => { storage[key] = String(value); },
      removeItem: (key) => { delete storage[key]; } },
    fetch: async (where, options) => {
      const reply = await answer(where, options && options.body ? JSON.parse(options.body) : null);
      return { ok: true, status: 200, json: async () => reply };
    } };
  vm.createContext(context);
  vm.runInContext(["common.js", script].map((file) => fs.readFileSync(path.join(WEB, file), "utf8")).join("\n"), context);
  return page;
}

const settle = () => new Promise((resolve) => setTimeout(resolve, 5));
const documents = (name) => ({ ready: true, problem: null, documents: [{ id: "d", title: `Title of ${name}`, agency: "A", edition: "E", pdf: true }] });
const clause = (text) => ({ document: "d", title: "T", agency: "A", edition: "E", clause: "1.1", clause_ref: "1.1", page: 1, heading: null, table: null,
  lead: [], not_in_quote: ["roof"], only_around: ["rail"], also_asked: [["time", "length"]], pdf: "/x",
  sentences: [{ mark: "", text, kind: "sentence", page: 1, highlights: [] }], section: null, other_words: false });

/** The search page, with a server that answers when the test says so. */
async function searchPage(address = "") {
  const pending = [];
  const page = open("app.js", address, {}, (where, body) => (where.startsWith("/corpora/") ? documents(where.slice(9))
    : where.startsWith("/clause?") ? [{ mark: "", text: "Other words.", depth: 0 }, { mark: "", text: "answer to <first> from official", depth: 0 }]
    : new Promise((resolve) => pending.push((reply) => resolve({ question: body.question, only_in: [], closest: [], quotes: [], search: "hybrid",
      ...reply(`<${body.question}> from ${body.corpus}`) })))));
  await settle();
  page.ask = async (question) => { page.find("#question").value = question; page.find("#search").on.submit({ preventDefault() {} }); await settle(); };
  page.reply = async (n, reply) => { pending[n](reply); await settle(); };
  return page;
}
const found = (text) => ({ status: "found", quotes: [clause(`answer to ${text}`)] });
const view = (page) => ({ status: page.texts("#status"), asked: page.texts("#asked"), quotes: page.texts("#quotes"), closest: page.texts("#closest"),
  closestHidden: page.find("#closest").hidden, banner: page.texts("#corpus") });

const step = (changes) => ({ participant: "P2", done: false, cap: 240, open: false, half: 1, condition: "tool", practice: false, number: 1, of: 5, ...changes });
const question = { id: "A1", question_en: "How wide?", question_zh: "?" };

/** The study page. states: what the server says, one reply for each request that is not about the setup. */
async function studyPage(storage, states, documentsReady = true) {
  const sent = [];
  const page = open("study.js", "", storage, (where, body) => {
    if (where === "/study/api/setup") return { ready: true, problems: [] };
    if (where.startsWith("/corpora/")) return documentsReady || where.endsWith("demo") ? documents(where.slice(9)) : new Promise(() => {});
    sent.push(body || where);
    return states.length > 1 ? states.shift() : states[0];
  });
  await settle();
  page.sent = sent;
  page.view = () => ({ step: page.texts("#step"), title: page.document.title });
  return page;
}

const scenarios = {
  async answers_in_the_wrong_order() {
    const page = await searchPage();
    await page.ask("first");
    await page.ask("second");
    await page.reply(1, found);
    await page.reply(0, found);
    return view(page);
  },
  async documents_changed_while_searching() {
    const page = await searchPage();
    await page.ask("first");
    page.button("fictional").on.click();
    await page.reply(0, found);
    return view(page);
  },
  async no_clear_match() {
    const page = await searchPage();
    await page.ask("first");
    await page.reply(0, (text) => ({ status: "unsure", closest: [clause(`closest to ${text}`)] }));
    return view(page);
  },
  async a_guide_without_clause_numbers() {
    const page = await searchPage();
    await page.ask("first");
    const place = (section) => ({ ...clause("x"), clause: null, clause_ref: null, page: 7, section, other_words: true, not_in_quote: [], only_around: [], also_asked: [] });
    await page.reply(0, () => ({ status: "candidates", quotes: [place("3.3.3"), place("Q5"), place(null)] }));
    const buttons = page.find("#quotes").all().filter((node) => node.attributes["aria-label"]).map((node) => node.attributes["aria-label"]);
    return { ...view(page), buttons };
  },
  async keys() {
    const page = await searchPage();
    page.press("c");  // nothing to open yet
    await page.ask("first");
    await page.reply(0, found);
    const focused = Node.focused === page.find("#status"), whole = page.find(".cards .whole"), states = [Boolean(whole.open)];
    page.press("c");
    states.push(whole.open);
    page.press("c");
    states.push(whole.open);
    page.document.activeElement = new Node("input");
    page.press("c");  // a letter of a question
    return { focused, states: [...states, whole.open] };
  },
  async the_whole_clause() {
    const page = await searchPage();
    await page.ask("first");
    await page.reply(0, found);
    const whole = page.find(".cards .whole"), before = [...Node.moved];
    page.press("c");
    await whole.on.toggle();
    const after = [...Node.moved];
    whole.open = false;
    await whole.on.toggle();
    whole.open = true;
    await whole.on.toggle();  // opened again, already loaded
    return { before, after, again: Node.moved };
  },
  async advice_and_neighbours() {
    const page = await searchPage();
    await page.ask("first");
    const row = { mark: "", text: "Shops | 4 m", kind: "row", page: 1, highlights: [] };
    await page.reply(0, () => ({ status: "candidates", quotes: [
      { ...clause("Put it at 1100 mm."), standing: "advice", beside: [{ mark: "(b)", text: "900 mm.", page: 1 }] },
      { ...clause("An access road 1:8."), standing: null, beside: [{ mark: "", text: "An accessway 1:15.", page: 1 }] },
      { ...clause("x"), standing: null, beside: [], lead: [["", "Use | Height (m) › up to 10"]], sentences: [row] }] }));
    return view(page);
  },
  async opened_from_the_study() { return view(await searchPage("?study=1")); },
  async loading() { return (await studyPage({}, [], false)).view(); },
  async time_is_up() {
    const page = await studyPage({ participant: "P2" }, [step({ last: "timed_out", number: 2 })]);
    return page.view();
  },
  async the_clock_runs_out() {
    const page = await studyPage({ participant: "P2" }, [step({ open: true, question, elapsed: 200 }), step({ last: "timed_out", number: 2 })]);
    page.clock.now = 10000;
    page.clock.waiting.shift()();
    const running = page.document.title;
    page.clock.now = 41000;
    page.clock.waiting.shift()();
    await settle();
    return { running, sent: page.sent[1], ...page.view() };
  },
  async second_half() { return (await studyPage({ participant: "P2" }, [step({ half: 2, practice: true, last: "answered" })])).view(); },
  async trial_done() { return (await studyPage({ participant: "TRIAL" }, [step({ participant: "TRIAL", done: true, last: "answered" })])).view(); },
  async question_page() {
    const draft = JSON.stringify({ participant: "P1", question: "A1", value: "999 weeks", clause: "9.9.9" });
    const page = await studyPage({ participant: "P2", draft }, [step({ open: true, question, elapsed: 0 })]);
    const other = page.find("#value").value;
    const tool = page.find("#step").all().find((node) => node.attributes.target === "study-tool");
    const mine = await studyPage({ participant: "P1", draft }, [step({ participant: "P1", open: true, question, elapsed: 0 }), step({ participant: "P1", last: "answered" })]);
    const own = mine.find("#value").value;
    mine.find("#step").all().find((node) => node.tagName === "FORM").on.submit({ preventDefault() {} });
    await settle();
    return { other: other ?? "", own, tool: tool.attributes.href, sent: mine.sent[1], draft_after: mine.storage.draft ?? null };
  },
};

scenarios[process.argv[2]]().then((result) => console.log(JSON.stringify(result)));
