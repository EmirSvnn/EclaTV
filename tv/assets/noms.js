"use strict";
/* Des noms plus propres, et ceux que tu choisis. Le nom de la source reste dans « reel » : le guide, les pays et la synchronisation s'en servent. */
let nomsChoisis = null;
const mesNoms = () => nomsChoisis = nomsChoisis || garde.lit("noms:" + courante, {});
const DECOR = /[\u2190-\u21ff\u2300-\u23ff\u2500-\u27bf\u2900-\u297f\u2b00-\u2bff\ufe0f\u200d]|\ud83c[\udf00-\udfff]|\ud83d[\udc00-\udeff]|\ud83e[\udd00-\uddff]/g;
const estPays = c => PAYS_CAT.some(p => p[2].test(c)) || Object.prototype.hasOwnProperty.call(SIGLES, c);
const deborde = n => lisible(n).replace(DECOR, " ").replace(/([#*=_~+|-])\1+/g, " ").replace(/\s+/g, " ").trim();
const assez = (n, avant) => (n.match(/[0-9A-Za-zÀ-ɏͰ-￿]/g) || []).length >= 2 ? n : avant;
/* « |FR| ★ TF1 HD ★ » → « TF1 HD » */
function nomPropre(brut) {
  let n = deborde(brut);
  for (let i = 0; i < 2; i++) { const m = n.match(/^[\s|\[(]*([A-Z]{2,5})\s*(?:[|:\])»]+\s*|\s[-–]\s+)(?=\S)/); if (!m || !estPays(m[1])) break; n = n.slice(m[0].length); }
  return assez(n.replace(/^[\s|:.\-–]+|[\s|:\-–]+$/g, ""), String(brut).trim());
}
/* « |FR| SPORT ★ » → « FR · SPORT » : le pays reste, c'est lui qui distingue deux catégories. */
function catPropre(brut) {
  const n = deborde(brut).replace(/^[\s|\[(]*([A-Z]{2,5})\s*[|:\])»]+\s*(?=\S)/, (m, c) => estPays(c) ? c + " · " : m);
  return assez(n.replace(/^[\s|:.\-–]+|[\s|:\-–]+$/g, ""), String(brut).trim());
}
function nommeCat(genre, g) { const n = mesNoms()["g:" + genre + ":" + g.id]; return n || (R.propre ? catPropre(g.nom) : g.nom); }
function nommeChaine(t) {
  const m = mesNoms(), brut = t.reel || t.nom, v = (t.versions || [t]).find(x => m["tv:" + x.id]);
  t.reel = brut; t.nom = v ? m["tv:" + v.id] : R.propre ? nomPropre(brut) : brut; return t;
}
function rangeNoms() { garde.ecrit("noms:" + courante, mesNoms()); visibles = {}; rayons = {}; rencontres = null; guides.clear(); delete memoire.accueil; }
async function renomme(cles1, brut, vu, apres) {
  const n = await saisie("Nouveau nom (vide : celui de la source)", vu); if (n === null) return;
  const m = mesNoms(), v = n.trim().slice(0, 80); cles1.forEach(k => { if (v && v !== brut) m[k] = v; else delete m[k]; });
  rangeNoms(); avis(v && v !== brut ? "Renommé" : "Nom d'origine"); apres();
}
