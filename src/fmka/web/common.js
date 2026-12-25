// Shared by the search page and the study page: interface language, small DOM helpers and requests to this server.
"use strict";

const $ = (selector) => document.querySelector(selector);

/** element("a", {href: "/x", class: "y"}, "text", otherElement) */
function element(name, attributes = {}, ...children) {
  const node = document.createElement(name);
  for (const [key, value] of Object.entries(attributes)) {
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (value !== null && value !== undefined && value !== false) node.setAttribute(key, value === true ? "" : value);
  }
  node.append(...children.filter((child) => child !== null && child !== undefined));
  return node;
}

/** Title of a document, with its edition unless the title already says it. */
const withEdition = (d) => (d.title.includes(d.edition) ? d.title : `${d.title}. Edition: ${d.edition}`);

async function request(path, body) {
  const options = body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {};
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : `Error ${response.status}`);
  return data;
}

/** Interface texts in English and Chinese. Clause text always stays as published. */
function interfaceLanguage(texts, onChange) {
  let language = new URLSearchParams(location.search).get("lang") || localStorage.getItem("language") || "en";
  if (!Object.hasOwn(texts, language)) language = "en";
  const t = (key, values = {}) => texts[language][key].replace(/\{(\w+)\}/g, (_, name) => values[name]);
  t.language = () => language;
  const apply = () => {
    document.documentElement.lang = language === "zh" ? "zh-Hans" : "en";
    document.title = t("title");
    document.querySelectorAll("[data-t]").forEach((node) => { node.textContent = t(node.dataset.t); });
    $("#language").textContent = language === "zh" ? "English" : "中文";
    onChange();
  };
  $("#language").addEventListener("click", () => {
    language = language === "zh" ? "en" : "zh";
    localStorage.setItem("language", language);
    apply();
  });
  return { t, apply };
}
