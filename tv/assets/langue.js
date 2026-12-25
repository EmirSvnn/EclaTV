"use strict";
/* Le français est dans le code ; les autres langues sont dans textes.js. */
let langueApp = "fr";
(() => {
  let l = "auto";
  try { l = (JSON.parse(localStorage.getItem("reglages")) || {}).langue || "auto"; } catch (e) { /* premier démarrage */ }
  if (l === "auto") l = String(navigator.language || "fr").slice(0, 2);
  langueApp = l === "tr" || l === "en" || l === "fr" ? l : "en";
})();
function T(s, ...v) {
  if (typeof s !== "string") return s;
  const d = langueApp !== "fr" && typeof TEXTES === "object" && TEXTES[langueApp], t = d && Object.prototype.hasOwnProperty.call(d, s) ? d[s] : s;
  return v.length ? t.replace(/\{(\d)\}/g, (m, i) => v[i] === undefined ? "" : v[i]) : t;
}
