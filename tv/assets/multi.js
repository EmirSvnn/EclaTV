"use strict";
/* Multi-écran : jusqu'à quatre chaînes ensemble. Le son suit la case choisie. */
let multi = null;
const PLACES = {1: [[0, 0, 1, 1]], 2: [[0, .25, .5, .5], [.5, .25, .5, .5]], 3: [[0, 0, .5, .5], [.5, 0, .5, .5], [.25, .5, .5, .5]], 4: [[0, 0, .5, .5], [.5, 0, .5, .5], [0, .5, .5, .5], [.5, .5, .5, .5]]};
/* Quatre images à la fois : une qualité moyenne suffit, et la télé suit mieux. */
const legere = t => {
  let v = siennes(t); if (S && S.par && prises(srcDe(v[0].id)) >= ((compteDe(v[0]) || {}).connexions || 99)) { const w = versions(t).filter(x => srcDe(x.id) !== srcDe(v[0].id)); if (w.length) v = w; }      // l'autre source a peut-être une connexion libre
  return v.find(x => qualite(x.nom).rang <= 1) || v[v.length - 1]; };
/* Chaque source a ses propres connexions : à plusieurs, on en cumule. */
const placeMulti = () => !S ? 4 : (S.par ? [courante].concat(Array.from(S.autres.keys())) : [courante]).reduce((n, id) => { const c = S.par ? S.par(id) : S; return n + (c && c.connexions ? Math.max(0, c.connexions - videos.filter(v => v.etat === "actif" && srcVideo(v) === id).length) : 4); }, 0);
const complete = (t, sauf) => { const v = legere(t), c = compteDe(v), oui = !!(c && c.connexions) && prises(srcDe(v.id), sauf) >= c.connexions; if (oui) avis(sources.length > 1 ? T("{0} permet {1} chaînes en même temps.", nomSource(srcDe(v.id)), c.connexions) : T("Ton abonnement permet {0} chaînes en même temps.", c.connexions)); return oui; };
function ouvreMulti(t, rangs) {
  fermePetit(); if (S && placeMulti() < 2) return avis(S.connexions < 2 ? "Ton abonnement ne permet qu'une chaîne à la fois." : "Un enregistrement ou un téléchargement utilise déjà ton abonnement.");
  if (enLecture) arrete();
  multi = {cases: [], i: 0, avant: zone, tour: 0};
  document.body.classList.add("video"); const e = el("div"); e.id = "multi"; document.body.appendChild(e);
  zone = RIEN; ajouteCase(t, rangs); avis("OK pour ajouter une chaîne. Les flèches changent le son de place.");
}
function fermeMulti() {
  const m = multi; if (!m) return; multi = null; if (dialogue) dialogue.ferme();
  Natif.multiFin(); $("multi").remove(); document.body.classList.remove("video"); zone = null;
  if (m.avant && m.avant.redessine) m.avant.redessine(); vise(m.avant && m.avant.e && m.avant.e.isConnected ? m.avant : menu);
}
function ajouteCase(t, rangs) {
  const m = multi, k = [0, 1, 2, 3].find(x => !m.cases.some(c => c.k === x)); if (k === undefined) return;
  m.cases.push({k}); m.i = m.cases.length - 1; metChaine(m.cases[m.i], t, rangs);
}
function metChaine(c, t, rangs) { c.t = t; c.v = legere(t); c.rangs = rangs || c.rangs || []; c.essai = 0; dessineMulti(); lanceCase(c); }
async function lanceCase(c) {
  const m = multi, tour = c.tour = ++m.tour, u0 = c.v.urls[c.essai % c.v.urls.length]; c.etat = "ouverture"; dessineMulti();
  let u = u0; if (/^(stalker|jellyfin):/.test(u)) try { u = await S.resout(u); } catch (e) { if (multi === m && c.tour === tour) { c.etat = "erreur"; c.code = e.message; dessineMulti(); } return; }
  if (multi !== m || c.tour !== tour || m.cases.indexOf(c) < 0) return;
  Natif.multiLit(c.k, u, c.v.agent || "", tour); Natif.multiSon(m.cases[m.i].k);
}
function dessineMulti() {
  const m = multi, e = $("multi"); if (!m) return; e.textContent = "";
  m.cases.forEach((c, i) => {
    const p = PLACES[m.cases.length][i], b = place(el("div", "tuile1" + (i === m.i ? " choisi" : "")), p[0] * 96, p[1] * 54, p[2] * 96, p[3] * 54); c.p = p; Natif.multiPlace(c.k, p[0], p[1], p[2], p[3]);
    if (c.etat !== "lecture") b.appendChild(el("div", "dit1", c.etat === "erreur" ? c.code === "puissance" ? "Ta télé n'arrive pas à en lire autant" : "Cette chaîne ne répond pas" : "Ouverture…"));
    b.appendChild(el("div", "nom1 coupe", (i === m.i ? "♪  " : "") + c.t.nom)); b.onclick = () => { choisitCase(i); menuMulti(); }; e.appendChild(b);
  });
}
function choisitCase(i) { const m = multi; m.i = i; Natif.multiSon(m.cases[i].k); dessineMulti(); }
function multiRecu(d) {
  const m = multi, c = m && m.cases.find(x => x.k === d.i && x.tour === d.tour); if (!c) return;
  if (d.etat === "erreur") {
    c.essai++; if (d.code !== "puissance" && c.essai < c.v.urls.length * 2) { setTimeout(() => { if (multi === m && c.tour === d.tour) lanceCase(c); }, 900); return; }
    Natif.multiArrete(c.k); c.code = d.code;
  } else if (d.etat === "lecture") setTimeout(() => { if (c.tour === d.tour && c.etat === "lecture") c.essai = 0; }, 30000);
  if (c.etat !== d.etat && !(d.etat === "attente" && c.etat === "ouverture")) { c.etat = d.etat; dessineMulti(); }
}
async function choisitChaine(prend) {
  const {liste} = await lignesTV(), g = await groupes("tv"), dans = (nom, l) => [nom, () => l.length ? choix(nom, l.map(t => [t.nom, () => prend(t, l), (enCeMoment(t) || {}).nom ? enCeMoment(t).nom.slice(0, 26) : ""])) : avis("Aucune chaîne ici."), l.length];
  if (!multi) return;
  choix("Choisir une chaîne", [dans(T("Favoris"), mesFavoris("tv"))].concat(g.map(x => dans(x.nom, liste.filter(t => dansGroupe(t, x.id))))).filter(x => x[2]));
}
function menuMulti() {
  const m = multi, c = m.cases[m.i], l = [];
  if (m.cases.length < 4) l.push(["Ajouter une chaîne", () => m.cases.length >= placeMulti() ? avis(T("Ton abonnement permet {0} chaînes en même temps.", placeMulti())) : choisitChaine((t, r) => { if (!complete(t)) ajouteCase(t, r); })]);
  l.push(["Voir en grand", () => { const {t, rangs} = c; fermeMulti(); direct(t, prefere(t), rangs); }], ["Changer de chaîne", () => choisitChaine((t, r) => { if (!complete(t, c)) metChaine(c, t, r); })]);
  if (c.etat === "erreur") l.push(["Réessayer", () => { c.essai = 0; lanceCase(c); }]);
  if (m.cases.length > 1) l.push(["Retirer cette chaîne", () => { Natif.multiArrete(c.k); m.cases.splice(m.i, 1); choisitCase(Math.min(m.i, m.cases.length - 1)); }]);
  l.push(["Quitter le multi-écran", fermeMulti]); choix(c.t.nom, l);
}
function toucheMulti(t) {
  const m = multi, c = m.cases[m.i];
  if (t === "retour" || t === "stop") return fermeMulti();
  if (t === "ok" || t === "long" || t === "menu") return menuMulti();
  if (t === "chaine+" || t === "chaine-") { const r = c.rangs, i = r.indexOf(c.t); if (r.length > 1 && i >= 0) metChaine(c, r[(i + (t === "chaine+" ? -1 : 1) + r.length) % r.length], r); return; }
  const [dx, dy] = {gauche: [-1, 0], droite: [1, 0], haut: [0, -1], bas: [0, 1]}[t] || [0, 0]; if (!dx && !dy) return;
  const mi = p => [p[0] + p[2] / 2, p[1] + p[3] / 2], a = mi(c.p);
  const v = m.cases.map((x, i) => { const b = mi(x.p), avant = (b[0] - a[0]) * dx + (b[1] - a[1]) * dy; return [avant > .01 ? avant + 2 * Math.abs((b[0] - a[0]) * dy + (b[1] - a[1]) * dx) : 99, i]; }).sort((x, y) => x[0] - y[0])[0];
  if (v[0] < 99) choisitCase(v[1]);
}
