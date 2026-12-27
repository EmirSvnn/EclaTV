"use strict";
/* Thèmes, sagas, affiches choisies, logos de secours, intro apprise et alerte de match. */

/* --- Images : la bonne taille, et un plan B si l'adresse ne marche pas --- */
const petite = (u, l) => String(u || "").replace(/^(https?:\/\/(?:image\.tmdb\.org|www\.themoviedb\.org)\/t\/p\/)[^/]+\//, "$1" + (l || "w342") + "/");
function poseImage(e, u, rate) {
  if (!u) { if (rate) rate(); return; }
  const i = new Image(); i.className = "jaquette"; i.decoding = "async";
  i.onerror = () => { i.remove(); if (rate) rate(); };
  i.src = /^data:|^https?:/i.test(u) || !/^[a-z]+:/i.test(u) ? u : "";
  if (!i.complete) { i.style.opacity = 0; i.onload = () => { i.style.opacity = ""; }; }
  e.appendChild(i);
}
let affiches1 = {};
const afficheDe = t => affiches1[cleTitre(t)] || petite(t.image);

/* --- Logos : la base publique iptv-org, livrée avec l'application --- */
let logos1 = null;
const chargeLogos = () => logos1 = logos1 || fetch("logos.json").then(r => r.json()).catch(() => ({}));
const PAYS_LOGO = {fr: "fr", vf: "fr", be: "be", ch: "ch", ca: "ca", tr: "tr", tur: "tr", de: "de", ger: "de", uk: "uk", gb: "uk", en: "uk", us: "us", usa: "us", es: "es", it: "it", pt: "pt", nl: "nl", ma: "ma", dz: "dz", tn: "tn", ar: "qa", pl: "pl", ro: "ro", az: "az"};
const pliLogo = n => sansAccent(n).replace(/ı/g, "i").replace(/&/g, " and ").replace(/\b(4k|uhd|fhd|full hd|hd|sd|hevc|tv channel|raw|backup|h265)\b/g, " ").replace(/[^a-z0-9+]/g, "");
async function logoSecours(t) {
  const l = await chargeLogos(), brut = lisible(base(t.nom)), m = brut.match(/^\s*[|\[(]?\s*([A-Za-z]{2,3})\s*[|\])\-:]\s*(.+)$/), groupe = String(nomsGroupes["tv" + t.groupe] || (/\D/.test(t.groupe) ? t.groupe : ""));
  const dit = PAYS_LOGO[m ? m[1].toLowerCase() : ""] || PAYS_LOGO[(groupe.match(/[A-Za-z]{2,}/) || [""])[0].toLowerCase()] || (/fran[cç]/i.test(groupe) ? "fr" : /t[uü]rk|turq/i.test(groupe) ? "tr" : ""), k = pliLogo(m && PAYS_LOGO[m[1].toLowerCase()] ? m[2] : brut);
  if (k.length < 2) return "";
  const pays = dit ? [dit, dit === "tr" || dit === "fr" ? "qa" : dit] : [{fr: "fr", tr: "tr", en: "uk"}[langueApp]].concat(k.length > 4 ? ["fr", "tr", "uk", "us", "be", "ch", "ca", "qa"] : []);
  for (const p of pays) for (const n of [k, k + "france", k + "turkiye"]) { const u = l[p] && Object.prototype.hasOwnProperty.call(l[p], n) && l[p][n]; if (u) return u[0] === "~" ? "https://i.imgur.com/" + u.slice(1) : u; }
  return "";
}

/* --- Thèmes : TMDB dit quels films y correspondent, ta source dit lesquels tu as --- */
const themesDe = g => THEMES[g].filter(t => !t.hiver || (d => d.getMonth() === 11 || d.getMonth() === 10 && d.getDate() > 14 || !d.getMonth() && d.getDate() < 7)(new Date()));
async function motsTMDB(l) {
  const ids = [];
  for (const m of l) { const r = await Fiches.tmdb("/search/keyword", 90, {query: m}); (r.results || []).forEach(x => { if (String(x.name).toLowerCase() === m) ids.push(x.id); }); }
  return ids.join("|");
}
async function titresTheme(genre, id) {
  const t = THEMES[genre].find(x => x.id === id);
  if (t.prix) return THEMES.prix[t.prix].map(p => ({id: p[0], title: p[2], date: String(p[1])}));
  const q = Object.assign({}, t.q), quoi = "/discover/" + (genre === "film" ? "movie" : "tv");
  if (t.mots) { q.with_keywords = await motsTMDB(t.mots); if (!q.with_keywords) return []; }
  if (!t.langues) return Fiches.classement(quoi, 6, 14, q);
  const lots = []; for (const l of t.langues) lots.push(await Fiches.classement(quoi, t.langues.length > 1 ? 3 : 8, 14, Object.assign({with_original_language: l}, q)));
  const l = [].concat(...lots); return lots.length > 1 ? l.sort((a, b) => b.note - a.note) : l;
}
/* Les thèmes changent chaque jour ; un thème presque vide chez toi laisse sa place au suivant. */
async function themesDuJour(genre, combien, decalage, dit) {
  if (!cle("tmdb")) return;
  const l = themesDe(genre), jour = Math.floor(Date.now() / 864e5), noel = l.find(t => t.hiver), ordre = (noel ? [noel] : []).concat(l.filter(t => !t.hiver).map((_, i, x) => x[(i + jour * 3 + (decalage || 0)) % x.length]));
  let n = 0;
  for (const t of ordre.slice(0, combien + 5)) {
    if (n >= combien) return;
    let o = []; try { o = await rayon(genre, "t:" + t.id); } catch (e) { return; }
    if (o.length >= 6) { n++; if (dit({nom: t.nom, objets: o.slice(0, 40)}) === false) return; }
  }
}

/* --- Sagas : au moins deux films présents dans ta source --- */
async function sagas() {
  const b = await biblio("film"), r = [];
  for (let i = 0; i < THEMES.sagas.length; i += 8) {
    const lot = await Promise.all(THEMES.sagas.slice(i, i + 8).map(n => Fiches.tmdb("/collection/" + n, 30).catch(() => ({}))));
    lot.forEach(c => { const f = filmsSaga(b, c); if (f.length > 1) r.push({genre: "saga", id: String(c.id), nom: nomSaga(c.name), image: c.poster_path ? IMG + "w342" + c.poster_path : f[0].image, films: f}); });
  }
  return r;
}
const nomSaga = n => String(n || "").replace(/\s*[-–(]?\s*\b(?:saga|collection|la collection|koleksiyonu|\[seri\]|serisi)\b\)?\s*$/i, "").trim() || String(n || "");
const filmsSaga = (b, c) => b.parmi((c.parts || []).map(p => ({id: p.id, title: p.title, original_title: p.original_title, date: p.release_date, note: p.vote_average})).sort((x, y) => String(x.date || "9") < String(y.date || "9") ? -1 : 1));

/* --- Choisir une autre affiche --- */
function choisitAffiche(t, l, apres) {
  const d = boite(82, 33); d.b.appendChild(el("h2", "coupe", "Choisir l'affiche"));
  const z = new Liste({parent: d.b, x: 1.6, y: 6, l: 78.4, h: 21.4, cl: 13.1, ch: 21.4, sens: "x", dessine(c, u) { c.className += " affiche"; const i = el("div", "image", u ? "" : "Celle de ta source"); i.style.height = "18.4rem"; poseImage(i, u || petite(t.image)); if (!u) i.appendChild(el("div", "note", "Celle de ta source")); c.appendChild(i); },
    ok(u) { d.ferme(); if (u) affiches1[cleTitre(t)] = u; else delete affiches1[cleTitre(t)]; ecritPartout("affiches", affiches1); apres(); }});
  z.montre([""].concat(l), Math.max(0, l.indexOf(affiches1[cleTitre(t)]) + 1)); vise(z);
}

/* --- « Passer l'intro » : EclaTV retient, pour chaque série, où elle est et combien elle dure --- */
const intros = () => garde.lit("intros", {});
const introDe = l => l.e && R.intro ? intros()[courante + ":" + l.t.id] : null;
function passeIntro() {
  const l = enLecture; if (!l) return;
  const p = passageIci(l); if (p && !(p.p.g === "credits" && l.bas)) { $("passe").hidden = true; return p.fait(); }
  if (!l.e) return;
  const connue = introDe(l), ici = instant(l);
  l.intro0 = {de: ici, quand: Date.now()}; l.introVue = true; $("passe").hidden = true;
  l.vise = Math.min((l.duree || 1e6) - 5, ici + (connue ? connue.l : R.intro)); envoieSaut(l);
}
/* Un saut dans les secondes qui suivent corrige la durée apprise. */
function apprendIntro(l, v) {
  const i = l.intro0; if (!i || !l.e) return;
  if (Date.now() - i.quand > 25000) { l.intro0 = null; return; }
  const d = v - i.de; i.quand = Date.now();
  if (d < 5 || d > 300) return;
  const t = intros(), k = Object.keys(t); if (k.length > 400) delete t[k[0]];
  t[courante + ":" + l.t.id] = {de: Math.round(i.de), l: Math.round(d)}; garde.ecrit("intros", t);
}
function guetteIntro(l) {
  const q = l.etat === "lecture" ? passageIci(l) : null, pb = $("passe");
  if (q) {
    if (R[REGLE_DE[q.p.g]] === "auto" && !l.faits1.has(q.p) && l.vise === undefined && !dialogue && (!q.suite || R.enchaine)) { avis(q.dit); pb.hidden = true; return q.fait(); }
    const vu = !l.bas; if (vu) { pb.textContent = T(q.texte) + "  ·  OK"; } pb.hidden = !vu; return;
  }
  const i = !l.introVue && !(l.passages || []).some(x => x.g === "intro") && introDe(l), p = $("passe"), oui = !!i && !l.bas && l.etat === "lecture" && l.place >= i.de - 12 && l.place < i.de + i.l - 4;
  if (oui || !p.hidden) { p.hidden = !oui; if (oui) p.textContent = T("Passer l'intro") + "  ·  OK"; }
}

/* --- Alerte : un match d'une équipe suivie va commencer --- */
let alerteVue = null, minuteurAlerte = 0;
async function guetteMatchs() {
  if (!S || !R.alerte || document.hidden || !equipes().length) return;
  if (rencontres && Date.now() - (rencontres.quand || 0) > 216e5) rencontres = null;
  let l; try { l = await lesRencontres(); } catch (e) { return; }
  const n = Date.now() / 1000, faites = garde.lit("alertes", []), k = x => Math.floor(x.de / 1800) + ":" + x.nom;
  const x = l.find(y => !y.encore && y.de > n - 60 && y.de <= n + 600 && faites.indexOf(k(y)) < 0 && Sport.suivie(equipes(), y.cotes));
  if (!x) return;
  garde.ecrit("alertes", faites.concat(k(x)).slice(-40));
  montreAlerte(x.de, x.nom, x.chaines[0].c.nom, () => { quitteTout(); regarde(x.chaines[0].c); });
}
function fermeAlerte() { clearTimeout(minuteurAlerte); $("alerte").hidden = true; alerteVue = null; }
function ouvreAlerte() { const x = alerteVue; fermeAlerte(); if (x) x.ouvre(); }
setInterval(guetteMatchs, 60000);

/* --- Réglages › Sources : la fiche de l'abonnement --- */
const milliers = n => String(n).replace(/\B(?=(\d{3})+$)/g, langueApp === "en" ? "," : langueApp === "tr" ? "." : "\u202f");
async function ficheAbonnement(parent, laquelle) {
  const s = laquelle || sources.find(x => x.id === courante) || sources[0], x1 = !s.active ? null : S && S.par ? S.par(s.id) : s.id === courante ? S : null, c = place(el("div", "abonnement"), 50.4, 5, 29.4, 39.5); parent.appendChild(c);
  const lignes = {}, ajoute1 = (k, nom, v) => { const l = el("div", "l"); l.appendChild(el("span", "doux", nom)); lignes[k] = el("b", "", v || "…"); l.appendChild(lignes[k]); c.appendChild(l); }, dit = (k, v) => { if (lignes[k]) lignes[k].textContent = v; };
  c.appendChild(el("h2", "", s.genre === "jellyfin" ? "Ton serveur" : "Abonnement"));
  ajoute1("source", "Source", s.nom); ajoute1("genre", "Type", {xtream: "Compte Xtream", m3u: "Liste M3U", stalker: "Portail Stalker", jellyfin: "Serveur Jellyfin"}[s.genre]);
  if (!x1) { ajoute1("statut", "Statut", s.active ? pannes[s.id] || panne || "Connexion à ta source…" : "Désactivée"); return; }
  const compte = () => {
    const n = Date.now() / 1000, j = Math.ceil((x1.fin - n) / 86400);
    dit("statut", x1.fin && x1.fin < n ? T("Expiré") : x1.statut === "trial" || x1.essai ? T("Essai") : T("Actif"));
    dit("fin", x1.fin ? new Date(x1.fin * 1000).toLocaleDateString(CODES[langueApp], {day: "numeric", month: "long", year: "numeric"}) : T("Non précisé"));
    lignes.fin.className = x1.fin && j < 15 ? "bientot" : "";
    dit("cons", x1.connexions ? (x1.actives === undefined ? "" : x1.actives + " / ") + x1.connexions : T("Non précisé"));
  };
  if (x1.connexions !== undefined) { ajoute1("statut", "Statut"); ajoute1("fin", "Expire le"); ajoute1("cons", "Connexions"); compte(); if (x1 instanceof Xtream) x1.ouvre().then(() => { if (c.isConnected) compte(); }).catch(e => { if (c.isConnected) dit("statut", e.message); }); }
  c.appendChild(el("h3", "", "Contenu")); if (s.genre !== "jellyfin") ajoute1("tv", "Chaînes TV"); ajoute1("film", "Films"); ajoute1("serie", "Séries"); ajoute1("quand", "Mise à jour");
  const note = el("div", "doux petit note1", ""); c.appendChild(note);
  for (const g of ["tv", "film", "serie"]) {
    let l; try { l = await x1.contenu(g, null); } catch (e) { dit(g, "–"); continue; }
    if (!c.isConnected) return;
    const f = g === "tv" || !l.length ? 0 : l.reduce((n, t) => n + (t.tmdb > 0), 0);
    dit(g, milliers(l.length) + (f ? "  ·  " + T("{0} % avec fiche TMDB", Math.round(100 * f / l.length)) : ""));
    if (f) note.textContent = T("Fiche TMDB : ta source donne le numéro exact du titre. Les autres sont cherchés par leur nom.");
    dit("quand", x1.quand && isFinite(x1.quand) ? T("{0} à {1}", jourDe(x1.quand / 1000), heure(x1.quand / 1000)) : T("À l'instant"));
  }
}

/* --- Ajouter Jellyfin : la télé cherche le serveur elle-même --- */
let jellyfinVus = null;
async function parJellyfin() {
  avis("Recherche de Jellyfin chez toi…"); jellyfinVus = null; Natif.chercheJellyfin();
  for (let i = 0; i < 28 && !jellyfinVus; i++) await new Promise(r => setTimeout(r, 100));
  const l = jellyfinVus || [], taper = async () => { const u = await saisie("Adresse de Jellyfin (http://192.168.1.20:8096)", "", "adresse"); if (u) entreJellyfin(u.trim(), ""); };
  $("avis").hidden = true;
  if (!l.length) return choix("Aucun Jellyfin trouvé tout seul", [["Taper son adresse", taper], ["Avec mon téléphone (le plus simple)", parTelephone], ["Annuler", () => {}]], 0, "Vérifie que Jellyfin est lancé sur ton PC, et que la télé est sur la même box.");
  choix("Jellyfin trouvé chez toi", l.map(x => [x.nom, () => entreJellyfin(x.adresse, x.nom), x.adresse.replace(/^https?:\/\//, "")]).concat([["Taper une autre adresse", taper]]));
}
async function entreJellyfin(url, nom) {
  const identifiant = await saisie("Identifiant Jellyfin"); if (!identifiant) return;
  const secret = await saisie("Mot de passe (vide si tu n'en as pas mis)", "", "secret"); if (secret === null) return;
  nouvelle({genre: "jellyfin", url, identifiant: identifiant.trim(), secret, nom});
}
