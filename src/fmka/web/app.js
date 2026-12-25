// Search page: one question in, the clause out, quoted word for word.
"use strict";

const TEXTS = {
  en: {
    title: "Find the clause",
    about: "Type a question about a building code. The page looks for the sentence that answers it and shows it with its clause number and page.",
    label: "Your question",
    find: "Find",
    example: "How wide must an exit door be?",
    example_demo: "How wide must the entrance door be?",
    loading: "Loading the documents ...",
    searching: "Searching ...",
    not_english: "The documents are in English. Please ask in English.",
    asked: "Question: {question}",
    only_in: "Searched only in: {titles}",
    official: "Searching {n} official documents.",
    keys: "Press / to ask again, c to read the clause around the first sentence.",
    documents: "Which ones?",
    demo: "Trial with a fictional code, searched by keywords. Nothing on this page is a real requirement.",
    use_demo: "Try the fictional code",
    use_official: "Use the official documents",
    no_official: "The official documents are not on this computer yet; the README says how to add them.",
    keywords: "Keyword search only, because the search model is not installed. Use the words of the code, for example \"refuse\" for rubbish.",
    found: "Best match. Read the clause before you use the value.",
    candidates: "{n} places may fit. Compare them.",
    unsure: "Not sure. These are the closest sentences; the answer may be among them.",
    not_found: "Not found in these documents. Try other words.",
    advice: "Advice in the code, not a requirement.",
    example: "An example in the guide, not a requirement.",
    beside: "The same item also says:",
    beside_advice: "The clause itself requires:",
    clause: "Clause {ref}",
    section: "Section {ref}, PDF page {page}",
    asked_there: "{ref}, PDF page {page}",
    no_clause: "PDF page {page} (no clause number)",
    copy: "Copy",
    copy_label: "Copy {ref}",
    copied: "Copied",
    open_pdf: "Open the PDF at page {page}",
    no_pdf: "PDF page {page} (the PDF is not on this computer)",
    note: "Conditions and exceptions in the clause still apply.",
    whole_clause: "Read the whole clause",
    whole_table: "Read the whole table",
    whole_page: "Read the whole page",
    by_meaning: "Found by its meaning. The sentence uses other words than your question, so check that it is about the same thing.",
    missing: "Check the match. In your question but not in this quote: {words}",
    around: "Only in the heading or lead-in, not in the quoted sentence: {words}",
    also: "Your question also asks for something that is not in this quote: {kinds}",
    or: "or",
    length: "a length",
    area: "an area",
    volume: "a volume",
    time: "a time",
    frequency: "a frequency",
    percent: "a percentage",
    temperature: "a temperature",
    pressure: "a pressure",
    flow: "a flow rate",
    light: "a lighting level",
    sound: "a sound level",
    force: "a weight or force",
    speed: "a speed",
    power: "a power",
    money: "an amount of money",
    slope: "a slope",
    count: "a number",
    number: "a factor",
    standard: "a standard",
    failed: "That did not work: {why}",
  },
  zh: {
    title: "查条文",
    about: "输入一个关于建筑规范的问题，页面会查找能回答它的原文，并给出条文编号和页码。",
    label: "你的问题",
    find: "查找",
    example: "How wide must an exit door be?（请用英文提问）",
    example_demo: "How wide must the entrance door be?（请用英文提问）",
    loading: "正在载入文件……",
    searching: "正在查找……",
    not_english: "文件是英文的，请用英文提问。",
    asked: "问题：{question}",
    only_in: "只查了这份文件：{titles}",
    official: "在 {n} 份官方文件中查找。",
    keys: "按 / 键可再次提问，按 c 键可查看第一句所在的整条条文。",
    documents: "是哪些文件？",
    demo: "这是虚构规范，仅供试用，只做关键词查找。本页内容都不是真实要求。",
    use_demo: "试用虚构规范",
    use_official: "使用官方文件",
    no_official: "这台电脑上还没有官方文件；添加方法见 README。",
    keywords: "目前只做关键词查找，因为没有安装检索模型。请用规范里的词提问，例如垃圾用 refuse，不用 rubbish。",
    found: "最符合的一条。使用数值前请先读条文。",
    candidates: "有 {n} 处可能符合，请比较。",
    unsure: "没有把握。下面是最接近的几句，答案可能在其中。",
    not_found: "这些文件里没有找到。请换个说法再查。",
    advice: "这是规范里的建议，不是强制要求。",
    example: "这是指南里的示例，不是要求。",
    beside: "同一条目里还有：",
    beside_advice: "本条的强制要求是：",
    clause: "条文 {ref}",
    section: "第 {ref} 节，PDF 第 {page} 页",
    asked_there: "{ref}，PDF 第 {page} 页",
    no_clause: "PDF 第 {page} 页（没有条文编号）",
    copy: "复制",
    copy_label: "复制 {ref}",
    copied: "已复制",
    open_pdf: "打开 PDF 第 {page} 页",
    no_pdf: "PDF 第 {page} 页（这台电脑上没有该 PDF）",
    note: "条文中的条件和例外仍然适用。",
    whole_clause: "查看整条条文",
    whole_table: "查看整张表",
    whole_page: "查看整页",
    by_meaning: "这一句是按意思找到的，用词和你的问题不同。请确认说的是同一件事。",
    missing: "请确认引文说的就是你问的内容。问题里有、引文里没有的词：{words}",
    around: "只出现在标题或引导语里、不在引文里的词：{words}",
    also: "你的问题还问了引文里没有的内容：{kinds}",
    or: "或",
    length: "长度",
    area: "面积",
    volume: "体积",
    time: "时间",
    frequency: "多久一次",
    percent: "百分比",
    temperature: "温度",
    pressure: "压力",
    flow: "流量",
    light: "照度",
    sound: "声级",
    force: "重量或力",
    speed: "速度",
    power: "功率",
    money: "金额",
    slope: "坡度",
    count: "数量",
    number: "系数",
    standard: "标准",
    failed: "出错了：{why}",
  },
};

const corpora = {};        // what the server knows about "official" and "demo"
let corpus = "official";
let result = null;
let message = "loading";   // key of the text in the status line, or an Error
let latest = 0;            // number of the latest question; an answer to an earlier one is thrown away
const inStudy = new URLSearchParams(location.search).has("study");  // opened from the timing study: no change of documents

const { t, apply } = interfaceLanguage(TEXTS, () => { showCorpus(); showResult(); });

function showCorpus() {
  $("#question").placeholder = t(corpus === "demo" ? "example_demo" : "example");
  const line = $("#corpus");
  line.replaceChildren();
  if (!corpora[corpus]) return;
  const other = corpus === "demo" ? "official" : "demo";
  const documents = corpora[corpus].documents;
  if (corpus === "demo") line.append(element("strong", {}, t("demo")), " ");
  else line.append(t("official", { n: documents.length }), " ", element("span", { class: "keys" }, t("keys")), " ");
  if (inStudy) {
    // nothing to change
  } else if (corpora[other] && corpora[other].ready) {
    line.append(element("button", { type: "button", class: "link", onclick: () => useCorpus(other) }, t(`use_${other}`)));
  } else if (corpora[other]) line.append(t("no_official"));
  if (corpus === "official") {
    line.append(element("details", {}, element("summary", {}, t("documents")), element("ul", {},
      ...documents.map((d) => element("li", {}, `${d.agency}: ${withEdition(d)}`)))));
  }
}

function useCorpus(name) {
  latest += 1;  // an answer from the other documents may still be on its way
  corpus = name;
  result = null;
  message = null;
  showCorpus();
  showResult();
  $("#question").focus();
}

/** Text with the given spans marked. */
function marked(text, spans, from = 0, to = text.length) {
  const nodes = [];
  let at = from;
  for (const [start, end] of spans) {
    if (start < from || end > to) continue;
    nodes.push(text.slice(at, start), element("mark", {}, text.slice(start, end)));
    at = end;
  }
  return [...nodes, text.slice(at, to)];
}

/** " › " stands between the levels of a table header. It is not printed in the document, so the page writes a colon. */
const levels = (words) => words.replaceAll(" › ", ": ");

/** A table row under its header, if the two have the same number of cells. */
function tableRow(header, sentence) {
  let at = 0;
  const cells = sentence.text.split(" | ").map((cell) => {
    const td = element("td", {}, ...marked(sentence.text, sentence.highlights, at, at + cell.length));
    at += cell.length + 3;
    return td;
  });
  return element("div", { class: "scroll" }, element("table", { class: "answer" },
    element("thead", {}, element("tr", {}, ...header.split(" | ").map((cell) => element("th", { scope: "col" }, levels(cell))))),
    element("tbody", {}, element("tr", {}, ...cells))));
}

function quotation(q) {
  const lead = [...q.lead];
  const sentence = q.sentences[0];
  const header = lead.length ? lead[lead.length - 1][1] : "";
  const asTable = sentence.kind === "row" && header.split(" | ").length === sentence.text.split(" | ").length;
  if (asTable) lead.pop();
  const beside = q.beside || [];
  return element("div", {},
    q.standing ? element("p", { class: "check" }, t(q.standing)) : null,
    element("blockquote", { lang: "en" },
      ...lead.map(([mark, words]) => element("p", { class: "lead" }, `${mark} ${levels(words)}`.trim())),
      ...(asTable ? [tableRow(header, sentence)] : q.sentences.map((s) =>
        element("p", { class: "answer" }, s.mark ? `${s.mark} ` : "", ...marked(s.text, s.highlights))))),
    beside.length ? element("p", { class: "note" }, t(q.standing === "advice" ? "beside_advice" : "beside")) : null,
    beside.length ? element("blockquote", { lang: "en", class: "beside" }, ...beside.map((s) => element("p", {}, `${s.mark} ${s.text}`.trim()))) : null);
}

function copyButton(text) {
  const button = element("button", { type: "button", "aria-label": t("copy_label", { ref: text }) }, t("copy"));
  button.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(text);
    } catch {  // the clipboard is only open to pages on this computer (or https); select the number instead
      getSelection().selectAllChildren(button.previousElementSibling);
      return;
    }
    button.textContent = t("copied");
    setTimeout(() => { button.textContent = t("copy"); }, 1500);
  });
  return button;
}

function pdfLink(q) {
  const known = corpora[corpus] && corpora[corpus].documents.find((d) => d.id === q.document);
  if (known && !known.pdf) return element("span", {}, t("no_pdf", { page: q.page }));
  return element("a", { href: q.pdf, target: "_blank", rel: "noopener" }, t("open_pdf", { page: q.page }));
}

function wholeClause(q) {
  const kind = q.table ? "whole_table" : q.clause ? "whole_clause" : "whole_page";
  const details = element("details", { class: "whole" }, element("summary", {}, t(kind)));
  const fill = async () => {
    const where = new URLSearchParams({ corpus_name: corpus, document: q.document });
    if (q.table) where.set("table", q.table);
    else if (q.clause) where.set("clause", q.clause);
    else where.set("page", q.page);
    try {
      const lines = await request(`/clause?${where}`);
      const quoted = new Set(q.sentences.map((s) => s.text));
      details.append(element("div", { lang: "en", class: "text", tabindex: "0" }, ...lines.map((line) =>
        element("p", { class: `depth-${Math.min(line.depth, 4)}${quoted.has(line.text) ? " quoted" : ""}` },
          `${line.mark} ${line.text}`.trim()))));
    } catch (error) {
      details.append(element("p", {}, t("failed", { why: error.message })));
    }
  };
  details.addEventListener("toggle", async () => {
    if (!details.open) return;
    if (details.children.length < 2) await fill();
    // A clause can be long. The box and the page move, so that the quoted sentence stands in the middle of the window.
    const first = details.querySelector(".quoted");
    if (first) first.scrollIntoView({ block: "center" });
  });
  return details;
}

/** "Clause 4.2", "Table 5", "Annex 3A", "Section 3.3.3, PDF page 136", "Q5, PDF page 3" or "PDF page 8 (no clause number)". */
function placeName(q) {
  if (!q.clause_ref && q.section) return t(/^\d/.test(q.section) ? "section" : "asked_there", { ref: q.section, page: q.page });
  if (!q.clause_ref) return t("no_clause", { page: q.page });
  return /^\d/.test(q.clause_ref) ? t("clause", { ref: q.clause_ref }) : q.clause_ref;
}

/** What the reader has to check: words or kinds of quantity that the question has and the quoted sentence has not. */
function checks(q) {
  const kinds = q.also_asked.map((part) => part.map((kind) => t(kind)).join(` ${t("or")} `)).join("; ");
  const words = (key, list) => (list.length ? t(key, { words: list.join(", ") }) : "");
  return [["check", kinds ? t("also", { kinds }) : ""], ["check", q.other_words ? t("by_meaning") : ""], ["check", words("missing", q.not_in_quote)], ["check", words("around", q.only_around)]]
    .filter(([, text]) => text).map(([style, text]) => element("p", { class: style }, text));
}

/** One clause. sure: is it given as an answer, or only as one of the closest? */
function card(q, sure) {
  return element("li", {},
    quotation(q),
    ...(sure ? [element("p", { class: "note" }, t("note")), ...checks(q)] : []),
    element("p", { class: "where" }, element("strong", { class: "number" }, placeName(q)),
      copyButton(q.clause_ref || (q.section ? `${q.section}, PDF page ${q.page}` : `PDF page ${q.page}`)), pdfLink(q)),
    element("p", { class: "small" }, `${withEdition(q)}, ${q.agency}`,
      q.heading ? element("span", { class: "path" }, q.heading) : null),
    wholeClause(q));
}

function showResult() {
  const status = $("#status");
  if (message instanceof Error) status.textContent = t("failed", { why: message.message });
  else if (message) status.textContent = t(message);
  else if (result) status.textContent = t(result.status, { n: result.quotes.length });
  else status.textContent = "";
  status.className = result && !result.quotes.length ? "nothing" : "";
  const only = result && result.only_in.length ? t("only_in", { titles: result.only_in.join("; ") }) : "";
  $("#about").hidden = Boolean(result);  // leaves more room for the answer on a phone
  $("#asked").textContent = result ? [t("asked", { question: result.question }), only].filter((text) => text).join(" ") : "";
  $("#quotes").replaceChildren(...(result ? result.quotes.map((q) => card(q, true)) : []));
  const closest = result ? result.closest : [];
  $("#closest").hidden = !closest.length;
  $("#closest").replaceChildren(...closest.map((q) => card(q, false)));
  if (result && corpus === "official" && result.search === "keywords") status.append(" ", t("keywords"));
}

$("#search").addEventListener("submit", async (event) => {
  event.preventDefault();
  const question = $("#question").value.trim();
  const mine = ++latest;
  result = null;
  message = "searching";
  showResult();
  let answer = null;
  let problem = null;
  try {
    answer = await request("/quote", { question, corpus });
  } catch (error) {
    problem = error;
  }
  if (mine !== latest) return;  // another question was asked, or the documents were changed, in the meantime
  result = answer;
  message = problem;
  showResult();
  $("#status").focus();  // so that "/" and "c" work, Tab goes on into the results, and a phone hides its keyboard
});

const typing = () => /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName);

document.addEventListener("keydown", (event) => {
  if (event.key === "/" && !typing()) {
    event.preventDefault();
    $("#question").focus();
    $("#question").select();
  }
  const first = document.querySelector(".cards .whole");
  if (event.key === "c" && first && !event.ctrlKey && !event.metaKey && !event.altKey && !typing()) {
    first.open = !first.open;
  }
});

/** Ask the server which documents it has. The first call loads them, which can take some seconds. */
async function load(name) {
  corpora[name] = await request(`/corpora/${name}`);
  showCorpus();
  return corpora[name].ready;
}

(async () => {
  const address = new URLSearchParams(location.search);
  if (address.get("corpus") === "demo") corpus = "demo";
  apply();
  try {
    if (!await load(corpus)) {
      latest += 1;
      corpus = "demo";
      message = "loading";
      await load("demo");
    }
    if (message === "loading") message = null;  // a question may already have been asked
  } catch (error) {
    message = error;
  }
  apply();
  if (address.get("q")) {
    $("#question").value = address.get("q");
    $("#search").requestSubmit();
  }
  load(corpus === "demo" ? "official" : "demo").catch(() => {});  // only for the link that changes the documents
})();
