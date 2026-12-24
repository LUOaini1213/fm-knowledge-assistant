// Search page: one question in, the clause out, quoted word for word.
"use strict";

const TEXTS = {
  en: {
    title: "Find the clause",
    label: "Your question",
    find: "Find",
    example: "How wide must an exit door be?",
    example_demo: "How wide must the entrance door be?",
    loading: "Loading the documents ...",
    searching: "Searching ...",
    in_english: "The documents are in English. Please ask in English.",
    official: "Searching {n} official documents.",
    keys: "Press / to ask again.",
    documents: "Which ones?",
    demo: "Trial with a fictional code. Nothing on this page is a real requirement.",
    use_demo: "Try the fictional code",
    use_official: "Use the official documents",
    no_official: "The official documents are not on this computer yet; the README says how to add them.",
    keywords: "Keyword search only: the search model is not installed.",
    found: "One clause fits best.",
    candidates: "{n} clauses fit. Compare them.",
    not_found: "Not found in these documents.",
    closest: "Closest clauses. None of them fits well.",
    clause: "Clause {ref}",
    no_clause: "No clause number, PDF page {page}",
    copy: "Copy",
    copy_label: "Copy {ref}",
    copied: "Copied",
    open_pdf: "Open the PDF at page {page}",
    no_pdf: "PDF page {page} (the PDF is not on this computer)",
    note: "Conditions and exceptions in the clause still apply.",
    whole_clause: "Read the whole clause",
    whole_table: "Read the whole table",
    whole_page: "Read the whole page",
    missing: "Check the match. In your question but not in this quote: {words}",
    failed: "That did not work: {why}",
  },
  zh: {
    title: "查条文",
    label: "你的问题",
    find: "查找",
    example: "How wide must an exit door be?（请用英文提问）",
    example_demo: "How wide must the entrance door be?（请用英文提问）",
    loading: "正在载入文件……",
    searching: "正在查找……",
    in_english: "文件是英文的，请用英文提问。",
    official: "在 {n} 份官方文件中查找。",
    keys: "按 / 键可再次提问。",
    documents: "是哪些文件？",
    demo: "这是虚构规范，仅供试用。本页内容都不是真实要求。",
    use_demo: "试用虚构规范",
    use_official: "使用官方文件",
    no_official: "这台电脑上还没有官方文件；添加方法见 README。",
    keywords: "目前只做关键词查找：没有安装检索模型。",
    found: "有一条条文最符合。",
    candidates: "有 {n} 条条文符合，请比较。",
    not_found: "这些文件里没有找到。",
    closest: "最接近的条文，但都不太符合。",
    clause: "条文 {ref}",
    no_clause: "没有条文编号，PDF 第 {page} 页",
    copy: "复制",
    copy_label: "复制 {ref}",
    copied: "已复制",
    open_pdf: "打开 PDF 第 {page} 页",
    no_pdf: "PDF 第 {page} 页（这台电脑上没有该 PDF）",
    note: "条文中的条件和例外仍然适用。",
    whole_clause: "阅读整条条文",
    whole_table: "阅读整张表",
    whole_page: "阅读整页",
    missing: "请核对是否对题。问题里有、但引文里没有的词：{words}",
    failed: "出错了：{why}",
  },
};

const corpora = {};        // what the server knows about "official" and "demo"
let corpus = "official";
let result = null;
let message = "loading";   // key of the text in the status line, or an Error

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
  if (corpora[other] && corpora[other].ready) {
    line.append(element("button", { type: "button", class: "link", onclick: () => useCorpus(other) }, t(`use_${other}`)));
  } else if (corpora[other]) line.append(t("no_official"));
  if (corpus === "official") {
    line.append(element("details", {}, element("summary", {}, t("documents")), element("ul", {},
      ...documents.map((d) => element("li", {}, `${d.agency}: ${d.title} (${d.edition})`)))));
  }
}

function useCorpus(name) {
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

/** A table row under its header, if the two have the same number of cells. */
function tableRow(header, sentence) {
  let at = 0;
  const cells = sentence.text.split(" | ").map((cell) => {
    const td = element("td", {}, ...marked(sentence.text, sentence.highlights, at, at + cell.length));
    at += cell.length + 3;
    return td;
  });
  return element("div", { class: "scroll" }, element("table", { class: "answer" },
    element("thead", {}, element("tr", {}, ...header.split(" | ").map((cell) => element("th", { scope: "col" }, cell)))),
    element("tbody", {}, element("tr", {}, ...cells))));
}

function quotation(q) {
  const lead = [...q.lead];
  const sentence = q.sentences[0];
  const header = lead.length ? lead[lead.length - 1][1] : "";
  const asTable = sentence.kind === "row" && header.split(" | ").length === sentence.text.split(" | ").length;
  if (asTable) lead.pop();
  return element("blockquote", { lang: "en" },
    ...lead.map(([mark, words]) => element("p", { class: "lead" }, `${mark} ${words}`.trim())),
    ...(asTable ? [tableRow(header, sentence)] : q.sentences.map((s) =>
      element("p", { class: "answer" }, s.mark ? `${s.mark} ` : "", ...marked(s.text, s.highlights)))));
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
  details.addEventListener("toggle", async () => {
    if (!details.open || details.children.length > 1) return;
    const where = new URLSearchParams({ corpus_name: corpus, document: q.document });
    if (q.table) where.set("table", q.table);
    else if (q.clause) where.set("clause", q.clause);
    else where.set("page", q.page);
    try {
      const lines = await request(`/clause?${where}`);
      const quoted = new Set(q.sentences.map((s) => s.text));
      details.append(element("div", { lang: "en" }, ...lines.map((line) =>
        element("p", { class: `depth-${Math.min(line.depth, 4)}${quoted.has(line.text) ? " quoted" : ""}` },
          `${line.mark} ${line.text}`.trim()))));
    } catch (error) {
      details.append(element("p", {}, t("failed", { why: error.message })));
    }
  });
  return details;
}

/** "Clause 4.2", "Table 5", "Annex 3A", or "No clause number, PDF page 8". */
function placeName(q) {
  if (!q.clause_ref) return t("no_clause", { page: q.page });
  return /^\d/.test(q.clause_ref) ? t("clause", { ref: q.clause_ref }) : q.clause_ref;
}

function card(q) {
  return element("li", {},
    quotation(q),
    element("p", { class: "note" }, t("note")),
    q.not_in_quote.length ? element("p", { class: "check" }, t("missing", { words: q.not_in_quote.join(", ") })) : null,
    element("p", { class: "where" }, element("strong", { class: "number" }, placeName(q)),
      copyButton(q.clause_ref || `PDF page ${q.page}`), pdfLink(q)),
    element("p", { class: "small" }, `${q.title} (${q.edition}), ${q.agency}`,
      q.heading ? element("span", { class: "path" }, q.heading) : null),
    wholeClause(q));
}

function showResult() {
  const status = $("#status");
  if (message instanceof Error) status.textContent = t("failed", { why: message.message });
  else if (message) status.textContent = t(message);
  else if (result) status.textContent = t(result.status, { n: result.quotes.length });
  else status.textContent = "";
  status.className = result && result.status === "not_found" ? "nothing" : "";
  $("#quotes").replaceChildren(...(result ? result.quotes.map(card) : []));
  const closest = result && result.closest ? result.closest : [];
  $("#closest").hidden = !closest.length;
  $("#closest ul").replaceChildren(...closest.map((q) => element("li", {},
    element("strong", {}, placeName(q)), " ", pdfLink(q), element("span", { class: "path small" }, q.title))));
  if (result && corpus === "official" && result.search === "keywords") status.append(" ", t("keywords"));
}

$("#search").addEventListener("submit", async (event) => {
  event.preventDefault();
  const question = $("#question").value.trim();
  result = null;
  message = /[a-z]{2}/i.test(question) ? "searching" : "in_english";
  showResult();
  if (message === "in_english") return;
  try {
    result = await request("/quote", { question, corpus });
    message = null;
  } catch (error) {
    message = error;
  }
  showResult();
  if (matchMedia("(pointer: coarse)").matches) $("#question").blur();  // hide the keyboard of a phone
  else $("#question").select();
});

document.addEventListener("keydown", (event) => {
  if (event.key === "/" && !/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName)) {
    event.preventDefault();
    $("#question").focus();
    $("#question").select();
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
      corpus = "demo";
      await load("demo");
    }
    message = null;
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
