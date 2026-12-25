"use strict";
/* Navigation, sources et profils. */
const $ = id => document.getElementById(id);
const ICONES = {
  accueil: '<path d="M4 11l8-7 8 7v9h-5v-6H9v6H4z"/>', tv: '<rect x="3" y="6" width="18" height="12" rx="2"/><path d="M8 21h8"/>',
  guide: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M9 9v11M13 14h8"/>',
  film: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M8 4v16M16 4v16M3 9h5M3 15h5M16 9h5M16 15h5"/>',
  serie: '<rect x="3" y="8" width="18" height="12" rx="2"/><path d="M6 5h12M8 2h8M10.5 11.5v5l4-2.5z"/>',
  sport: '<circle cx="12" cy="12" r="9"/><path d="M12 7l4 3-1.500 5h-5L8 10zM12 3v4M20.500 10L16 10M17 19l-2.500-4M7 19l2.500-4M3.500 10L8 10"/>',
  videos: '<path d="M12 3v12M7 10l5 5 5-5M4 20h16"/>', cherche: '<circle cx="11" cy="11" r="6"/><path d="M20 20l-4.500-4.500"/>',
  reglages: '<path d="M4 7h10M18 7h2M4 17h2M10 17h10"/><circle cx="16" cy="7" r="2"/><circle cx="8" cy="17" r="2"/>'};
const ENTREES = [["accueil", "Accueil"], ["tv", "TV"], ["guide", "Guide"], ["film", "Films"], ["serie", "Séries"], ["sport", "Sport"], ["videos", "Mes vidéos"], ["cherche", "Rechercher"], ["reglages", "Réglages"]];
const DEFAUTS = {langue: "auto", ambiance: "eclat", calme: false, depart: "accueil", lecteur: "integre", qualite: "demander", regroupe: true, ordre: "source", numeros: false, adulte: false, pause: true, voyant: "utile",
  saut: 30, intro: 85, compte: 8, enchaine: true, vuA: 92, spoil: false, cacheVus: false, voix: 0, majAuto: true, notes: true, pastilles: true, langues: true, maj: "jour", secours: "auto", decalage: 0, scores: false, souslangue: "", soustaille: 2.6, sousfond: false, competition: "FL1"};
const R = Object.assign({}, DEFAUTS, garde.lit("reglages", {}));
let sources = garde.lit("sources", []), courante = garde.lit("courante", ""), S = null, panne = "";
let profils = garde.lit("profils", [{id: "", nom: "Principal", enfant: false}]), profil = profils[0], codeParental = garde.lit("code", ""), ouvert = false, qui = false;
let favoris = {}, reprises = {}, masques = {};
const cleTitre = t => t.genre + ":" + t.id;
const place0 = nom => nom + ":" + courante + (profil.id ? ":" + profil.id : "");
const range = {favoris() { garde.ecrit(place0("favoris"), favoris); }, reprises() { garde.ecrit(place0("reprises"), reprises); }, masques() { garde.ecrit(place0("masques"), masques); }};
function charge() { favoris = garde.lit(place0("favoris"), {}); reprises = garde.lit(place0("reprises"), {}); masques = garde.lit(place0("masques"), {}); }

function habille() {
  const a = MOTS.AMBIANCES[R.ambiance] || MOTS.AMBIANCES.eclat, s = document.documentElement.style;
  ["fond", "bas", "lueur", "panneau", "relief", "trait", "texte", "doux", "accent", "sur", "halo"].forEach((n, i) => s.setProperty("--" + n, a[i + 1]));
  s.setProperty("--sous", R.soustaille + "rem");
  s.setProperty("--sousfond", R.sousfond ? "rgba(0,0,0,.6)" : "transparent");
}
habille();

/* --- Écrans : chacun a des zones, une seule reçoit la télécommande --- */
let ecran = null, zone = null, menu = null, dialogue = null, essai = 0;
const RIEN = {actif() {}, bouge() { return true; }};
function vise(z) {
  if (!z || (z.objets && !z.objets.length)) return false;
  if (zone) zone.actif(false);
  zone = z;
  z.actif(true);
  return true;
}
function image(u) { try { u = decodeURI(u); } catch (e) { /* déjà propre */ } return `url("${encodeURI(u).replace(/["()\\]/g, m => "%" + m.charCodeAt(0).toString(16))}")`; }
function peint(e, u) { if (u) e.style.backgroundImage = image(u); }
function fond(u) { const f = $("fond"); f.classList.toggle("scene", !!u); f.style.backgroundImage = u ? image(u) : ""; }
let minuteurAvis = 0;
function avis(texte) { const a = $("avis"); a.textContent = T(texte); a.hidden = false; clearTimeout(minuteurAvis); minuteurAvis = setTimeout(() => { a.hidden = true; }, 4500); }
function message(texte, x, y) { const m = el("div", "vide", texte); m.style.left = (x || 0) + "rem"; m.style.top = (y || 6) + "rem"; $("ecran").appendChild(m); return m; }
function titre(texte) { const h = el("h1", "", texte); $("ecran").appendChild(h); return h; }
function boutons(parent, x, y, liste, l, large) {
  const cl = l || Math.max(13, ...liste.map(b => T(b[0]).length * .8 + 4));
  const b = new Liste({parent, x, y, l: Math.min(large || 78, cl * liste.length), h: 4.2, cl, ch: 4.2, sens: "x", espace: 1,
    dessine(c, o) { c.className += " bouton"; c.textContent = T(o[0]); }, ok(o) { o[1](); }, clic(z) { vise(z); }});
  b.montre(liste, 0);
  return b;
}
function faitMenu() {
  menu = new Liste({parent: $("entrees"), x: 0, y: 0, l: 10, h: 46, cl: 10, ch: 5.05, espace: .35,
    dessine(c, o) { c.className += " entree" + (ecran && ecran.nom === o[0] ? " ici" : ""); c.innerHTML = `<svg viewBox="0 0 24 24">${ICONES[o[0]]}</svg>`; c.appendChild(document.createTextNode(T(o[1]))); },
    ok(o) { va(o[0]); }, clic(l) { vise(l); }});
  menu.montre(ENTREES, 0);
}
function va(nom) {
  if (nom === "reglages" && profil.enfant && !ouvert) return demandeCode(() => { ouvert = true; va(nom); });
  const mien = ++essai;
  if (ecran && ecran.quitte) ecran.quitte();
  fond("");
  $("ecran").textContent = "";
  ecran = {nom};
  menu.i = Math.max(0, ENTREES.findIndex(e => e[0] === nom));
  menu.redessine();
  vise(menu);
  if (nom !== "reglages" && nom !== "videos") {
    if (!sources.length) return bienvenue();
    if (!S) return attendSource();
  }
  ({accueil, tv: () => parcours("tv"), film: () => parcours("film"), serie: () => parcours("serie"), cherche, guide: ecranGuide, sport: ecranSport, videos: ecranVideos, reglages})[nom](mien);
}
const encore = mien => mien === essai;
function bienvenue() {
  titre("Bienvenue dans EclaTV");
  message("EclaTV est un lecteur vide : ajoute la source donnée par ton fournisseur.", 0, 5);
  vise(boutons($("ecran"), 0, 10, [["Ajouter une source", ajoute]]));
}
function attendSource() {
  message(panne || "Connexion à ta source…", 0, 5);
  if (panne) vise(boutons($("ecran"), 0, 12, [["Réessayer", () => ouvre(courante)], ["Voir mes sources", () => va("reglages")]]));
}
async function ouvre(id) {
  const s = sources.find(x => x.id === id) || sources[0];
  S = null; panne = ""; oublie();
  if (!s) return va("accueil");
  courante = s.id; garde.ecrit("courante", courante);
  charge();
  va(R.depart);
  try {
    const x = await source(s);
    if (courante !== s.id) return;
    S = x;
  } catch (e) { if (courante !== s.id) return; panne = e.message; }
  if (ecran.nom !== "reglages" && ecran.nom !== "videos" && !enLecture) va(ecran.nom);
  if (S) majGuide(false);
}
/* Tout ce qui dépend de la source ou du profil est recalculé. */
let visibles = {}, air = {};
const memoire = {};
function oublie() { visibles = {}; air = {}; Object.keys(memoire).forEach(k => delete memoire[k]); guides.clear(); rayons = {}; rencontres = null; }

/* --- Ce que le profil peut voir --- */
const verrous = () => garde.lit("verrous:" + courante, {});
function interdit(genre, g) {
  if (masques[genre + ":" + g.id]) return true;
  const adulte = ADULTE.test(sansAccent(g.nom)), v = verrous()[genre + ":" + g.id], ferme = v === undefined ? adulte : v;
  return adulte && R.adulte || ferme && !!codeParental && !ouvert;
}
const nomsGroupes = {}, laMarque = t => t.marque = t.marque || marques(t.brut || t.nom, nomsGroupes[t.genre + t.groupe] || (S && S.s.genre === "m3u" ? t.groupe : ""));
function groupes(genre) {
  const k = "g:" + genre;
  return visibles[k] = visibles[k] || S.groupes(genre).then(g => { g.forEach(x => { nomsGroupes[genre + x.id] = x.nom; }); const l = g.filter(x => !interdit(genre, x)); l.tous = l.length === g.length; return l; }, e => { delete visibles[k]; throw e; });
}
async function tout(genre) {
  const k = "t:" + genre;
  return visibles[k] = visibles[k] || (async () => {
    const g = await groupes(genre), l = await S.contenu(genre, null);
    if (g.tous) return l;
    const p = new Set(g.map(x => x.id));
    return l.filter(t => p.has(t.groupe));
  })().catch(e => { delete visibles[k]; throw e; });
}
/* Lignes de chaînes, et la ligne à laquelle appartient chaque numéro. */
async function lignesTV() {
  return visibles.lignes = visibles.lignes || (async () => {
    const l = ordonne(range1(await tout("tv"))), m = new Map();
    l.forEach(t => (t.versions || [t]).forEach(v => m.set(v.id, t)));
    return {liste: l, par: m};
  })().catch(e => { delete visibles.lignes; throw e; });
}
const range1 = l => R.regroupe ? regroupe(l) : l.map(c => Object.assign({versions: [c]}, c));
const ordonne = l => R.ordre === "nom" ? l.slice().sort((a, b) => a.nom.localeCompare(b.nom)) : R.ordre === "numero" ? l.slice().sort((a, b) => (a.numero || 1e6) - (b.numero || 1e6)) : l;

/* --- Boîtes --- */
function boite(l, h, x) {
  if (dialogue) dialogue.ferme();
  const v = $("voile"), b = place(el("div", "boite"), x === undefined ? (96 - l) / 2 : x, (54 - h) / 2, l, h), avant = zone;
  v.textContent = ""; v.hidden = false; v.className = x === undefined ? "" : "clair"; v.appendChild(b);
  const d = dialogue = {b, ferme() { if (dialogue !== d) return; dialogue = null; v.hidden = true; v.textContent = ""; if (d.fini) d.fini(); zone = null; vise(avant); }};
  return d;
}
/* lignes : [texte, action, valeur à droite] */
function choix(nom, lignes, i, texte) {
  const haut = texte ? Math.min(12, 2 + Math.ceil(texte.length / 58) * 1.9) : 0, n = Math.min(Math.floor((44 - haut) / 4.4), lignes.length), d = boite(48, 9 + haut + n * 4.4);
  d.b.appendChild(el("h2", "coupe", nom));
  if (texte) { const p = place(el("div", "doux resume", texte), 2.2, 5.6, 43.4, haut - .8); p.style.position = "absolute"; d.b.appendChild(p); }
  const z = new Liste({parent: d.b, x: 2.2, y: 6.2 + haut, l: 43.4, h: n * 4.4, cl: 43.4, ch: 4.4, espace: .4,
    dessine(c, o) { c.className += " texte"; c.appendChild(el("div", "coupe", o[0])); if (o[2]) c.appendChild(el("div", "valeur", o[2])); }, ok(o) { d.ferme(); o[1](); }});
  z.montre(lignes, i || 0);
  vise(z);
  return d;
}
const attendus = {}; let numeroSaisie = 0;
function saisie(nom, valeur, genre) { return new Promise(r => { const n = ++numeroSaisie; attendus[n] = r; Natif.saisir(n, T(nom), valeur || "", genre || "texte"); }); }

/* --- Sources --- */
function ajoute() { choix("Ajouter une source", [["Avec mon téléphone (le plus simple)", parTelephone], ["Codes Xtream", parXtream], ["Lien M3U", parM3U], ["Portail Stalker", parStalker]]); }
function parTelephone() {
  const url = Natif.telephone();
  if (!url) return avis("La télé n'est reliée à aucun réseau.");
  const d = boite(66, 30);
  d.fini = () => Natif.finTelephone();
  const q = qrcode(0, "M"); q.addData(url); q.make();
  const c = el("div", "qr"); c.innerHTML = q.createSvgTag({cellSize: 4, margin: 0, scalable: true}); d.b.appendChild(c);
  const t = el("div"); t.style.marginLeft = "27rem"; d.b.appendChild(t);
  t.appendChild(el("h2", "", "Depuis ton téléphone"));
  ["1. Connecte-le au même Wi-Fi que la télé.", "2. Vise ce code avec l'appareil photo.", "3. Colle le message reçu ou mets une capture d'écran, vérifie, puis envoie."].forEach(x => { const p = el("div", "", x); p.style.marginBottom = ".7rem"; t.appendChild(p); });
  const a = el("div", "doux", url); a.style.cssText = "margin:1.4rem 0;word-break:break-all"; t.appendChild(a);
  t.appendChild(el("div", "doux", "Ce code ne sert qu'une fois. Retour pour annuler."));
  zone = RIEN;
}
async function parXtream() {
  const url = await saisie("Adresse du serveur (http://…)", "", "adresse"); if (!url) return;
  const identifiant = await saisie("Identifiant"); if (!identifiant) return;
  const secret = await saisie("Mot de passe", "", "secret"); if (secret) nouvelle({genre: "xtream", url, identifiant: identifiant.trim(), secret: secret.trim()});
}
async function parM3U() { const url = await saisie("Lien M3U (http://…)", "", "adresse"); if (url) nouvelle({genre: "m3u", url: url.trim()}); }
async function parStalker() {
  const url = await saisie("Adresse du portail (http://…/c/)", "", "adresse"); if (!url) return;
  const mac = await saisie("Adresse MAC (00:1A:79:…)"); if (mac) nouvelle({genre: "stalker", url: url.trim(), identifiant: mac});
}
async function nouvelle(s) {
  const d = boite(44, 14); d.b.appendChild(el("h2", "", "Vérification…")); d.b.appendChild(el("div", "doux", "Connexion à ta source."));
  zone = RIEN;
  let x;
  try { if (s.genre === "xtream") s.url = adresse(s.url); x = await source(s); }
  catch (e) { if (dialogue === d) d.ferme(); return choix(e.message, [["Recommencer", ajoute], ["Annuler", () => {}]]); }
  if (dialogue !== d) return;                    // annulé pendant la vérification
  s.id = Date.now().toString(36);
  s.nom = s.nom || (s.genre === "m3u" ? T("Liste M3U") : s.url.split("//")[1].split("/")[0]);
  sources.push(s); garde.ecrit("sources", sources);
  d.ferme();
  courante = s.id; garde.ecrit("courante", courante); S = x; panne = ""; oublie(); charge();
  va("tv");
  majGuide(false);
}
function supprime(s) {
  sources = sources.filter(x => x !== s); garde.ecrit("sources", sources);
  Object.keys(localStorage).filter(k => k.indexOf(":" + s.id) > 0).forEach(k => localStorage.removeItem(k));
  Natif.oublieGuide(s.id);
  if (s.id === courante) { S = null; courante = ""; panne = ""; oublie(); if (sources.length) return ouvre(sources[0].id); favoris = {}; reprises = {}; }
  va("reglages");
}

/* --- Profils et code parental --- */
function hache(t) { let a = 0x811c9dc5, b = 5381; for (let k = 0; k < 2000; k++) for (let i = 0; i < t.length; i++) { a = Math.imul(a ^ t.charCodeAt(i), 16777619) >>> 0; b = (b * 33 ^ t.charCodeAt(i) + a) >>> 0; } return a.toString(36) + b.toString(36); }
async function demandeCode(apres) {
  if (!codeParental) return apres();
  const attente = garde.lit("codeAttente", 0) - Date.now();
  if (attente > 0) return avis(T("Trop d'essais. Attends {0} s.", Math.ceil(attente / 1000)));
  const c = await saisie("Code parental", "", "secret");
  if (c === null) return;
  if (hache("eclatv" + c.trim()) === codeParental) { garde.ecrit("codeEssais", 0); return apres(); }
  const n = garde.lit("codeEssais", 0) + 1; garde.ecrit("codeEssais", n % 5);
  if (n >= 5) garde.ecrit("codeAttente", Date.now() + 60000);
  avis("Ce n'est pas le bon code.");
}
function quiRegarde() {
  if (profils.length < 2) return entre(profils[0]);
  ecran = {nom: "", retour() { Natif.quitter(); }};
  $("menu").hidden = true; $("ecran").textContent = "";
  const h = titre("Qui regarde ?"); h.style.cssText = "text-align:center;margin-top:9rem;font-size:3.4rem";
  const l = profils.length * 15, z = new Liste({parent: $("ecran"), x: Math.max(0, (79.7 - 11.5 - l) / 2), y: 18, l: Math.min(79, l), h: 19, cl: 15, ch: 19, sens: "x",
    dessine(c, p) { c.className += " qui"; const r = el("div", "tete", p.nom.slice(0, 1).toUpperCase()); r.style.background = COULEURS[profils.indexOf(p) % COULEURS.length]; c.appendChild(r); c.appendChild(el("div", "coupe", p.nom)); if (p.enfant) c.appendChild(el("div", "doux", "Enfant")); },
    ok(p) { p.enfant || !codeParental || !profils.some(x => x.enfant) ? entre(p) : demandeCode(() => entre(p)); }});
  z.montre(profils, 0);
  vise(z);
}
const COULEURS = ["#6fe0b7", "#7db4ff", "#ffb86b", "#ff8fa3", "#c79bff", "#ffe066"];
function entre(p) {
  profil = p; ouvert = false; $("menu").hidden = false; ecran = null;
  oublie(); charge();
  if (S) return va(R.depart);
  va(sources.length ? R.depart : "accueil");
  if (sources.length) ouvre(courante || sources[0].id);
}

/* --- Télécommande --- */
function retour() {
  if (ecran.retour) return ecran.retour();
  if (zone !== menu) return vise(menu);
  if (ecran.nom !== "accueil") return va("accueil");
  choix("Quitter EclaTV ?", [["Rester", () => {}], ["Changer de profil", quiRegarde], ["Quitter", () => Natif.quitter()]].filter(x => x[1] !== quiRegarde || profils.length > 1));
}
function touche(t) {
  if (dialogue) {
    if (t === "retour") return dialogue.retour ? dialogue.retour() : dialogue.ferme();
    if (t === "ok") { if (zone.ok && zone.objet !== undefined) zone.ok(zone.objet); return; }
    zone.bouge(t);
    return;
  }
  if (enLecture) return toucheLecteur(t);
  if (t === "retour") return retour();
  if (t === "ok") { if (zone.ok && zone.objet !== undefined) zone.ok(zone.objet); return; }
  if (t === "long" || t === "menu") { if (zone.objet === undefined) return; if (zone.long) zone.long(zone.objet); else if (zone.ok && t === "long") zone.ok(zone.objet); return; }
  if (zone.bouge(t)) return;
  if (zone === menu) { if (t === "droite") { const d = ecran.derniere; if (d && d.e && d.e.isConnected) vise(d); else touche("ok"); } return; }
  if (ecran.touche && ecran.touche(t)) return;
  if (t === "gauche" && !$("menu").hidden) { ecran.derniere = zone; vise(menu); }
}
function evenement(nom, d) {
  if (nom === "saisie") { const r = attendus[d.id]; delete attendus[d.id]; if (r) r(d.texte); return; }
  if (nom === "telephone") {
    if (dialogue) { dialogue.fini = null; dialogue.ferme(); }
    const n = d.nom || "";
    if (d.genre === "cles") { ["tmdb", "omdb", "football", "subtitles"].forEach(k => { if (d[k]) R["cle_" + k] = d[k]; }); garde.ecrit("reglages", R); rayons = {}; avis("Clés enregistrées"); return va(ecran.nom); }
    if (d.genre === "m3u") nouvelle({genre: "m3u", url: d.lien || "", nom: n});
    else if (d.genre === "stalker") nouvelle({genre: "stalker", url: d.portail || "", identifiant: d.mac || "", nom: n});
    else nouvelle({genre: "xtream", url: d.serveur || "", identifiant: d.identifiant || "", secret: d.secret || "", nom: n});
    return;
  }
  if (nom === "guide") return guideRecu(d);
  if (nom === "video") return videoRecue(d);
  if (nom === "maj") return Maj.recu(d);
  if (nom === "format") return formatRecu(d);
  if (nom === "voyant") return montreVoyant(d);
  if (nom === "cache") { if (enLecture) arrete(); return; }
  evenementLecteur(nom, d);
}
