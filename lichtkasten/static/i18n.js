// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
// Interface languages: English (default, also the keys), German, Spanish.
import { settings } from "./settings.js";
import { DICT } from "./i18n-dict.js";

export const LANGS = { en: "English", de: "Deutsch", es: "Español" };
const LOCALES = { en: "en-GB", de: "de-DE", es: "es-ES" };

export const lang = () => (LANGS[settings.get("lang")] ? settings.get("lang") : "en");
export const loc = () => LOCALES[lang()];

// Translate an English text; {name} placeholders are replaced from vars.
export function t(key, vars) {
  const l = lang();
  let s = l === "en" ? key : (DICT[key]?.[l] ?? key);
  if (vars) s = s.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? String(vars[k]) : m));
  return s;
}

// Server messages are English; "prefix: detail" -> translated prefix + detail
export function tErr(msg) {
  msg = String(msg);
  if (DICT[msg] || lang() === "en") return t(msg);
  const i = msg.indexOf(": ");
  return i > 0 ? t(msg.slice(0, i)) + msg.slice(i) : msg;
}

// Singular/plural: tn(n, "{n} item", "{n} items")
export const tn = (n, one, other, vars) => t(n === 1 ? one : other, { n: num(n, 0), ...vars });

// Numbers in the local format (1.5 / 1,5)
export function num(x, digits = 1) {
  return Number(x).toLocaleString(loc(), { maximumFractionDigits: digits, minimumFractionDigits: 0 });
}
export const fixed = (x, digits) => Number(x).toLocaleString(loc(), { minimumFractionDigits: digits, maximumFractionDigits: digits });

const COMPASS = {
  en: "N NNE NE ENE E ESE SE SSE S SSW SW WSW W WNW NW NNW",
  de: "N NNO NO ONO O OSO SO SSO S SSW SW WSW W WNW NW NNW",
  es: "N NNE NE ENE E ESE SE SSE S SSO SO OSO O ONO NO NNO",
};
export const compass = (deg) => COMPASS[lang()].split(" ")[Math.round(deg / 22.5) % 16];

// Fill static HTML: data-i18n (text), data-i18n-title, -placeholder, -aria-label
export function applyI18n(root = document) {
  document.documentElement.lang = lang();
  for (const el of root.querySelectorAll("[data-i18n]")) el.textContent = t(el.dataset.i18n);
  for (const [attr, data] of [["title", "i18nTitle"], ["placeholder", "i18nPlaceholder"], ["aria-label", "i18nAria"]])
    for (const el of root.querySelectorAll(`[data-${attr === "aria-label" ? "i18n-aria" : "i18n-" + attr}]`))
      el.setAttribute(attr, t(el.dataset[data]));
}
