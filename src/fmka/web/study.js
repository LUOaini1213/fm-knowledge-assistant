// Timing study. The server keeps the clock and the answers; this page only shows the current step.
"use strict";

const TEXTS = {
  en: {
    title: "Timing study",
    loading: "Loading the documents. The first start can take several minutes.",
    not_ready: "The study is not ready. The person who runs it has to fix this first:",
    trial: "Try the two practice questions",
    trial_note: "A trial run uses the fictional code and does not count.",
    consent_title: "Before you start",
    consent: "You will answer ten short questions about building codes: five with the PDF files only, and five with a "
      + "search tool. This takes about 20 to 25 minutes.\nThis page saves your answers and the time for each question "
      + "under a code such as P1, not under your name. The data stays on this computer.\nTaking part is your choice. You "
      + "can stop at any time without a reason, and your answers are deleted if you ask.\nThe tool is being tested, not you.",
    code: "Your code (the person who runs the study gives it to you)",
    agree: "I have read this and I agree to take part.",
    start: "Start",
    part: "Part {half} of 2: {how}",
    pdf: "PDF files only",
    tool: "with the search tool",
    how_pdf: "Find the answer in the PDF files. You may use the search box of the PDF viewer (Ctrl+F). Please do not use "
      + "the search tool or the internet.",
    how_tool: "Find the answer with the search tool. You do not need to type the name of the document. You may also open the "
      + "PDFs from the tool. Please do not use the internet.",
    close_tabs: "Before you go on, please close all other tabs.",
    answered: "Answer saved.",
    gave_up: "Saved: you gave up this question.",
    timed_out: "Time is up. This question is closed.",
    practice: "Practice question (does not count)",
    number: "Question {number} of {of}",
    clock_note: "The clock starts when the question appears. You have 4 minutes.",
    show: "Show the question",
    open_pdfs: "Open a PDF in a new tab:",
    open_tool: "Open the search tool in a new tab",
    value: "Value, with its unit",
    clause: "Clause number (or PDF page, if you see no clause number)",
    submit: "Save the answer",
    give_up: "I give up",
    give_up_sure: "Click again to give up",
    practice_right: "Both were right.",
    practice_wrong: "Not quite.",
    practice_answer: "The expected answer is {value}, clause {clause}, PDF page {page}.",
    done: "Finished. Thank you!",
    saved: "All answers of {participant} are saved on this computer. Please tell the person who runs the study.",
    trial_done: "Trial finished. Nothing was counted.",
    other: "Use another code",
    failed: "That did not work: {why}",
  },
  zh: {
    title: "用时小测试",
    loading: "正在载入文件。第一次启动可能要几分钟。",
    not_ready: "测试还没有准备好，请组织者先处理：",
    trial: "试做两道练习题",
    trial_note: "试做只用虚构规范，不计入结果。",
    consent_title: "开始之前",
    consent: "你会回答十道关于建筑规范的小题：五道只用 PDF 文件，五道用查找工具。大约需要 20 到 25 分钟。\n"
      + "本页只用编号（例如 P1）保存你的答案和每题用时，不记录姓名。数据只留在这台电脑上。\n"
      + "是否参加由你决定。你可以随时停止，不需要理由；如果你要求，我们会删除你的答案。\n测试的是工具，不是你。",
    code: "你的编号（由组织者给你）",
    agree: "我已阅读以上内容，同意参加。",
    start: "开始",
    part: "第 {half} 部分（共 2 部分）：{how}",
    pdf: "只用 PDF 文件",
    tool: "使用查找工具",
    how_pdf: "请在 PDF 文件里找答案。可以用 PDF 阅读器的查找功能（Ctrl+F）。请不要使用查找工具，也不要上网。",
    how_tool: "请用查找工具找答案，不用输入文件名，也可以从工具里打开 PDF。请不要上网。",
    close_tabs: "开始前，请先关掉其他标签页。",
    answered: "答案已保存。",
    gave_up: "已保存：你放弃了这道题。",
    timed_out: "时间到，这道题已结束。",
    practice: "练习题（不计入结果）",
    number: "第 {number} 题，共 {of} 题",
    clock_note: "题目出现时开始计时，每题最多 4 分钟。",
    show: "显示题目",
    open_pdfs: "在新标签页打开 PDF：",
    open_tool: "在新标签页打开查找工具",
    value: "数值（带单位）",
    clause: "条文编号（看不到编号时写 PDF 页码）",
    submit: "保存答案",
    give_up: "我放弃这题",
    give_up_sure: "再点一次确认放弃",
    practice_right: "两项都对。",
    practice_wrong: "不完全对。",
    practice_answer: "正确答案是 {value}，条文 {clause}，PDF 第 {page} 页。",
    done: "全部完成，谢谢！",
    saved: "{participant} 的答案都已保存在这台电脑上。请告诉组织者。",
    trial_done: "试做结束，不计入结果。",
    other: "换一个编号",
    failed: "出错了：{why}",
  },
};

const TRIAL = "TRIAL";
let setup = null;      // is the study ready?
const corpora = {};    // documents, for the PDF links
let state = null;      // the step the server says we are at
let problem = null;
let deadline = 0;      // performance.now() at which the time is up
let sending = false;
let loaded = false;    // are the documents loaded?

const { t, apply } = interfaceLanguage(TEXTS, () => show());

async function send(path, body) {
  if (sending) return;
  sending = true;
  try {
    state = await request(path, body);
    problem = null;
    if (state.open) deadline = performance.now() + (state.cap - state.elapsed) * 1000;
    if (state.participant) localStorage.setItem("participant", state.participant);
  } catch (error) {
    problem = error;
  }
  sending = false;
  show();
}

const paragraphs = (text) => text.split("\n").map((line) => element("p", {}, line));

function startPage() {
  const nodes = [];
  if (setup && !setup.ready) {
    nodes.push(element("p", { class: "check" }, t("not_ready")), element("ul", {}, ...setup.problems.map((p) => element("li", {}, p))));
  } else {
    const code = element("input", { id: "code", required: true, pattern: "[Pp][1-9][0-9]?", maxlength: 3, autocomplete: "off", size: 4 });
    const agree = element("input", { id: "agree", type: "checkbox", required: true });
    const form = element("form", { class: "stack" },
      element("h2", {}, t("consent_title")), ...paragraphs(t("consent")),
      element("label", { for: "code" }, t("code")), code,
      element("p", {}, agree, " ", element("label", { for: "agree", class: "inline" }, t("agree"))),
      element("button", { type: "submit" }, t("start")));
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      begin(code.value.trim().toUpperCase());
    });
    nodes.push(form);
  }
  nodes.push(element("p", { class: "small" }, element("button", { type: "button", class: "link", onclick: () => begin(TRIAL) }, t("trial")),
    " ", t("trial_note")));
  return nodes;
}

const begin = (participant) => send("/study/api/start", { participant, language: t.language(), agreed: true });

const partTitle = () => element("h2", {}, t("part", { half: state.half, how: t(state.condition) }));
const stepName = () => (state.practice ? t("practice") : t("number", state));

/** What happened to the question before this step. The person may have been in another tab when the time ran out. */
const lastOutcome = () => (state.last ? [element("p", { class: state.last === "timed_out" ? "check" : "small", role: "status" }, t(state.last))] : []);

function nextPage() {
  const nodes = lastOutcome();
  if (state.practice_answer) {
    const answer = state.practice_answer;
    nodes.push(element("p", {}, element("strong", {}, t(answer.value_right && answer.clause_right ? "practice_right" : "practice_wrong")),
      " ", t("practice_answer", answer)));
  }
  nodes.push(partTitle(), state.half === 2 && state.practice ? element("p", { class: "check" }, t("close_tabs")) : "",
    element("p", {}, t(`how_${state.condition}`)), element("p", {}, element("strong", {}, stepName())),
    element("p", { class: "small" }, t("clock_note")),
    element("button", { type: "button", class: "main", id: "next",
      onclick: () => send("/study/api/next", { participant: state.participant }) }, t("show")));
  return nodes;
}

/** Links to what the person may use: the PDFs, or the tool. Practice questions use the fictional code. */
function sources() {
  const corpus = state.practice ? "demo" : "official";
  if (state.condition === "tool") {
    // Always the same tab: an old one from the practice question would still search the fictional code.
    return [element("p", {}, element("a", { href: `/?corpus=${corpus}&lang=${t.language()}&study=1`, target: "study-tool" }, t("open_tool")))];
  }
  const documents = corpora[corpus] ? corpora[corpus].documents : [];
  return [element("p", {}, t("open_pdfs")), element("ul", {}, ...documents.map((d) =>
    element("li", {}, element("a", { href: `/pdf/${corpus}/${d.id}`, target: "_blank", rel: "noopener" }, withEdition(d)))))];
}

function questionPage() {
  const question = state.question;
  const draft = JSON.parse(localStorage.getItem("draft") || "{}");
  const kept = draft.question === question.id && draft.participant === state.participant ? draft : {};
  const value = element("input", { id: "value", autocomplete: "off", maxlength: 200, required: true, value: kept.value });
  const clause = element("input", { id: "clause", autocomplete: "off", maxlength: 200, required: true, value: kept.clause });
  const answer = async (outcome) => {
    await send("/study/api/answer", { participant: state.participant, question: question.id, outcome, value: value.value, clause: clause.value });
    if (!problem) localStorage.removeItem("draft");
  };
  const giveUp = element("button", { type: "button", onclick: () => {
    if (giveUp.dataset.sure) answer("gave_up");
    else {
      giveUp.dataset.sure = "yes";
      giveUp.textContent = t("give_up_sure");
    }
  } }, t("give_up"));
  const form = element("form", { class: "stack" },
    element("label", { for: "value" }, t("value")), value, element("label", { for: "clause" }, t("clause")), clause,
    element("p", { class: "bar" }, element("button", { type: "submit" }, t("submit")), giveUp));
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    answer("answered");
  });
  form.addEventListener("input", () => localStorage.setItem("draft",
    JSON.stringify({ participant: state.participant, question: question.id, value: value.value, clause: clause.value })));
  const clock = element("p", { class: "clock", role: "timer", "aria-live": "off" });
  const tick = () => {
    if (!clock.isConnected && clock.dataset.shown) return;
    clock.dataset.shown = "yes";
    const left = Math.max(0, Math.ceil((deadline - performance.now()) / 1000));
    clock.textContent = `${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}`;
    document.title = `${clock.textContent} ${t("title")}`;  // the person is reading in another tab most of the time
    if (left === 0) answer("timed_out");
    else setTimeout(tick, 250);
  };
  setTimeout(tick, 0);
  // The documents are in English, so the English question always stands on the page. Its text cannot be copied: in both
  // halves people have to choose their own search words.
  const texts = t.language() === "zh" ? [element("p", { class: "question" }, question.question_zh),
    element("p", { class: "small uncopied", lang: "en" }, question.question_en)] : [element("p", { class: "question" }, question.question_en)];
  return [partTitle(), element("p", { class: "small" }, stepName()), clock, ...texts, ...sources(), form];
}

function show() {
  let nodes = loaded || problem ? [] : [element("p", { role: "status" }, t("loading"))];
  if (!state || !state.open) document.title = state && state.last === "timed_out" ? t("timed_out") : t("title");
  if (loaded) {
    if (!state || state.started === false) nodes = startPage();
    else if (state.done) {
      nodes = [...lastOutcome(), element("h2", {}, t("done")), element("p", {}, t(state.participant === TRIAL ? "trial_done" : "saved", state)),
        element("button", { type: "button", onclick: leave }, t("other"))];
    } else {
      nodes = state.open ? questionPage() : nextPage();
      nodes.push(element("p", { class: "small" }, `${state.participant} `, state.open ? null : element("button", { type: "button", class: "link", onclick: leave }, t("other"))));
    }
  }
  if (problem) nodes.unshift(element("p", { class: "check" }, t("failed", { why: problem.message })));
  $("#step").replaceChildren(...nodes);
  const first = $("#value") || $("#next");
  if (first) first.focus();
}

function leave() {
  localStorage.removeItem("participant");
  localStorage.removeItem("draft");
  state = null;
  problem = null;
  show();
}

(async () => {
  apply();
  try {
    setup = await request("/study/api/setup");
    corpora.demo = await request("/corpora/demo");
    if (setup.ready) corpora.official = await request("/corpora/official");
  } catch (error) {
    problem = error;
  }
  loaded = Boolean(setup);
  const participant = localStorage.getItem("participant");
  if (participant) await send(`/study/api/state?participant=${encodeURIComponent(participant)}`);
  show();
})();
