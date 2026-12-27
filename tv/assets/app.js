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
  source: '<path d="M4 8h13M14 5l3 3-3 3M20 16H7M10 13l-3 3 3 3"/>',
  reglages: '<path d="M4 7h10M18 7h2M4 17h2M10 17h10"/><circle cx="16" cy="7" r="2"/><circle cx="8" cy="17" r="2"/>'};
const ENTREES = [["accueil", "Accueil"], ["tv", "TV"], ["guide", "Guide"], ["film", "Films"], ["serie", "Séries"], ["sport", "Sport"], ["videos", "Mes vidéos"], ["cherche", "Rechercher"], ["reglages", "Réglages"]];
const DEFAUTS = {passIntro: "auto", passFin: "bouton", rythme: 1, rappel: 2, propre: false, sautUn: 10, sautDeux: 30, langue: "auto", ambiance: "graphite", depart: "accueil", lecteur: "integre", sonDecode: "auto", qualite: "demander", regroupe: true, ordre: "source", numeros: false, adulte: false, pause: true, voyant: "utile",
  saut: 30, intro: 85, compte: 8, enchaine: true, vuA: 92, spoil: false, cacheVus: false, voix: 0, anim: true, alerte: true, majAuto: true, notes: true, pastilles: true, langues: true, maj: "jour", secours: "auto", decalage: 0, scores: false, souslangue: "", soustaille: 2.6, sousfond: false, competition: "FL1"};
const R = Object.assign({}, DEFAUTS, garde.lit("reglages", {}));
if (!garde.lit("graphite", false)) { if (R.ambiance === "eclat") { R.ambiance = "graphite"; garde.ecrit("reglages", R); } garde.ecrit("graphite", true); }      // devient l'ambiance d'origine, une seule fois
let sources = garde.lit("sources", []), courante = garde.lit("courante", ""), S = null, panne = "";
let profils = garde.lit("profils", [{id: "", nom: "Principal", enfant: false}]), profil = profils[0], codeParental = garde.lit("code", ""), ouvert = false, qui = false;
let favoris = {}, reprises = {}, masques = {};
const cleTitre = t => t.genre + ":" + t.id;
const place0 = nom => nom + ":" + courante + (profil.id ? ":" + profil.id : "");
const range = {favoris() { garde.ecrit(place0("favoris"), favoris); }, reprises() { garde.ecrit(place0("reprises"), reprises); }, masques() { garde.ecrit(place0("masques"), masques); }};
function charge() { favoris = garde.lit(place0("favoris"), {}); reprises = garde.lit(place0("reprises"), {}); masques = garde.lit(place0("masques"), {}); affiches1 = garde.lit(place0("affiches"), {}); ordres = garde.lit(place0("ordre"), {}); nouveaux = {}; Object.keys(garde.lit(place0("episodes"), {})).forEach(k => { const n = garde.lit(place0("episodes"), {})[k].neuf; if (n) nouveaux[k] = n; }); }

function habille() {
  const a = MOTS.AMBIANCES[R.ambiance] || MOTS.AMBIANCES.graphite, s = document.documentElement.style;
  ["fond", "bas", "lueur", "panneau", "relief", "trait", "texte", "doux", "accent", "sur", "halo"].forEach((n, i) => s.setProperty("--" + n, a[i + 1]));
  s.setProperty("--sous", R.soustaille + "rem");
  s.setProperty("--sousfond", R.sousfond ? "rgba(0,0,0,.6)" : "transparent");
  document.documentElement.classList.toggle("fixe", !R.anim);
}
habille();

/* --- Écrans : chacun a des zones, une seule reçoit la télécommande --- */
let ecran = null, zone = null, menu = null, dialogue = null, essai = 0;
const RIEN = {actif() {}, bouge() { return true; }};
function vise(z) {
  if (!z || (z.objets && !z.objets.length)) return false;
  const avant = zone; zone = z;
  if (avant && avant !== z) avant.actif(false);
  if (z !== menu && ecran && !dialogue) ecran.derniere = z;
  z.actif(true);
  return true;
}
function image(u) { try { u = decodeURI(u); } catch (e) { /* déjà propre */ } return `url("${encodeURI(u).replace(/["()\\]/g, m => "%" + m.charCodeAt(0).toString(16))}")`; }
function peint(e, u) { if (u) e.style.backgroundImage = image(u); }
let fondVu = "", couche = 0;
/* Deux couches : la nouvelle image apparaît pendant que l'ancienne s'efface. */
function fond(u) {
  u = u || ""; if (u === fondVu) return; fondVu = u;
  const l = [$("scene0"), $("scene1")]; l[couche].className = "";
  if (u) { couche = 1 - couche; l[couche].style.backgroundImage = image(u); l[couche].className = "vue"; }
  $("fond").classList.toggle("scene", !!u);
}
function entree(e, dy) { if (R.anim && e.animate) e.animate([{opacity: 0, transform: `translateY(${dy === undefined ? .8 : dy}rem)`}, {opacity: 1, transform: "none"}], {duration: 190, easing: "ease-out"}); }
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
/* La barre du haut : les onglets au milieu, les outils à droite. Même contrat qu'une Liste. */
const OUTILS = ["videos", "cherche", "reglages", "source"];
function faitMenu() {
  menu = {e: $("menu"), objets: ENTREES, i: 0, actuel: 0, get objet() { return this.objets[this.i]; }, ok(o) { if (o[0] === "profil") return quiRegarde(); if (o[0] === "source") return changeSource(); va(o[0]); },
    actif(oui) { this.e.classList.toggle("actif", oui); if (!oui) this.i = this.actuel; this.suit(); },
    bouge(t) { const i = this.i + (t === "gauche" ? -1 : t === "droite" ? 1 : 0); if (i === this.i) return false; if (this.objets[i]) { this.i = i; this.suit(); } return true; },
    suit() { this.cases.forEach((c, i) => { c.classList.toggle("choisi", i === this.i && zone === this); c.classList.toggle("ici", i === this.actuel); }); },
    redessine() {
      this.objets = ENTREES.concat(sources.length > 1 ? [["source", (sources.find(s => s.id === courante) || sources[0]).nom]] : [], profils.length > 1 ? [["profil", profil.nom]] : []);
      $("onglets").textContent = $("boutons").textContent = "";
      this.cases = this.objets.map((o, i) => {
        const outil = OUTILS.indexOf(o[0]) >= 0, c = el("div", "onglet" + (outil ? " outil" : ""));
        if (outil) { c.innerHTML = `<svg viewBox="0 0 24 24">${ICONES[o[0]]}</svg>`; c.setAttribute("aria-label", T(o[1])); c.appendChild(el("span", "bulle", o[1])); }
        else if (o[0] === "profil") { c.className += " outil"; const r = el("div", "tete", o[1].slice(0, 1).toUpperCase()); r.style.background = COULEURS[Math.max(0, profils.indexOf(profil)) % COULEURS.length]; c.appendChild(r); }
        else c.textContent = T(o[1]);
        c.onclick = () => { vise(this); this.i = i; this.suit(); this.ok(o); };
        $(outil || o[0] === "profil" ? "boutons" : "onglets").appendChild(c);
        return c;
      });
      this.suit();
    }};
  menu.redessine();
  const h = () => { $("horloge").textContent = heure(Date.now() / 1000); }; h(); setInterval(h, 10000);
}
function va(nom) {
  if (nom === "reglages" && profil.enfant && !ouvert) return demandeCode(() => { ouvert = true; va(nom); });
  const mien = ++essai;
  if (ecran && ecran.quitte) ecran.quitte();
  fond("");
  $("ecran").textContent = ""; $("ecran").className = ["accueil", "film", "serie", "cherche"].indexOf(nom) >= 0 ? "large" : ""; $("menu").hidden = false;
  if (!ecran || ecran.nom !== nom) entree($("ecran"), 0);
  ecran = {nom};
  menu.i = menu.actuel = Math.max(0, ENTREES.findIndex(e => e[0] === nom));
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
  titre("Bienvenue dans EclaTV").style.marginTop = "6.4rem";
  message("EclaTV est un lecteur vide : ajoute la source donnée par ton fournisseur, ou ton propre Jellyfin.", 0, 10.6);
  vise(boutons($("ecran"), 0, 16, [["Ajouter une source", ajoute], ["Reprendre une sauvegarde", reprendSauvegarde]]));
}
function attendSource() {
  message(panne || "Connexion à ta source…", 0, 5);
  if (panne) vise(boutons($("ecran"), 0, 12, [["Réessayer", () => ouvre(courante)], ["Voir mes sources", () => va("reglages")]]));
}
async function ouvre(id, neuf) {
  const s = sources.find(x => x.id === id) || sources[0];
  S = null; panne = ""; oublie();
  if (!s) return va("accueil");
  courante = s.id; garde.ecrit("courante", courante);
  charge();
  if (neuf) await memo.oublie("lot " + s.id + " ");
  const connu = await memo.lit("compte " + s.id).catch(() => null);
  if (courante !== s.id) return;
  // Déjà venu : on montre tout de suite ce qu'on connaît, et le serveur confirme l'abonnement pendant ce temps.
  if (!neuf && connu && s.genre === "xtream" && connu.pour === s.url + s.identifiant) { S = suitListes(Object.assign(new Xtream(s), connu.infos), s.id); va(R.depart); majGuide(false); apresOuverture(); S.ouvre().then(() => gardeCompte(s, S), e => { if (courante === s.id && e.refus && S) { S = null; panne = e.message; oublie(); if (enLecture) arrete(); va(ecran.nom || R.depart); } }); return; }
  va(R.depart);
  try {
    const x = await source(s);
    if (courante !== s.id) return;
    S = suitListes(x, s.id); gardeCompte(s, x);
  } catch (e) { if (courante !== s.id) return; panne = e.message; }
  if (ecran.nom !== "reglages" && ecran.nom !== "videos" && !enLecture) va(ecran.nom);
  if (S) { majGuide(false); apresOuverture(); }
}
function gardeCompte(s, x) { if (s.genre === "xtream") memo.ecrit("compte " + s.id, {pour: s.url + s.identifiant, infos: {statut: x.statut, fin: x.fin, connexions: x.connexions, fuseau: x.fuseau, formats: x.formats}}); }
/* La source a envoyé une liste plus récente : elle servira au prochain écran ouvert. */
function suitListes(x, id) { x.neuve = genre => { if (S !== x) return; delete visibles["g:" + genre]; delete visibles["t:" + genre]; if (genre === "tv") { delete visibles.lignes; rencontres = null; } else delete rayons[genre]; }; x.memoire = id; return x; }
/* Tout ce qui dépend de la source ou du profil est recalculé. */
let visibles = {}, air = {};
const memoire = {};
function oublie() { nomsChoisis = null; visibles = {}; air = {}; Object.keys(memoire).forEach(k => delete memoire[k]); guides.clear(); rayons = {}; rencontres = null; }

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
  return visibles[k] = visibles[k] || S.groupes(genre).then(g => { g.forEach(x => { nomsGroupes[genre + x.id] = x.nom; }); const l = arrange(g.filter(x => !interdit(genre, x)).map(x => Object.assign({}, x, {nom: nommeCat(genre, x), reel: x.nom})), ordres[genre], x => x.id); l.tous = l.length === g.length; return l; }, e => { delete visibles[k]; throw e; });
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
    let l = ordonne(await range1(await tout("tv"))); const m = new Map();
    if (R.ordre === "source" && ordres.tv) { const rang = new Map((await groupes("tv")).map((g, i) => [g.id, i])); l = l.slice().sort((a, b) => rang.get(a.groupe) - rang.get(b.groupe)); }
    if (Object.keys(ordres).some(k => k.indexOf("c:") === 0)) await groupes("tv").catch(() => []);      // rangées par nom de catégorie
    l = rangeChaines(l); l.forEach(t => (t.versions || [t]).forEach(v => m.set(v.id, t)));
    return {liste: l, par: m};
  })().catch(e => { delete visibles.lignes; throw e; });
}
const range1 = async l => { l = R.regroupe ? await regroupe(l) : l.map(c => Object.assign({versions: [c]}, c)); await parLots(l, nommeChaine); return l; };
const ordonne = l => R.ordre === "nom" ? l.slice().sort((a, b) => a.nom.localeCompare(b.nom)) : R.ordre === "numero" ? l.slice().sort((a, b) => (a.numero || 1e6) - (b.numero || 1e6)) : l;

/* --- Boîtes --- */
function boite(l, h, x) {
  if (dialogue) dialogue.ferme();
  const v = $("voile"), b = place(el("div", "boite"), x === undefined ? (96 - l) / 2 : x, (54 - h) / 2, l, h), avant = zone;
  v.textContent = ""; v.hidden = false; v.className = x === undefined ? "" : "clair"; v.appendChild(b); entree(b, 1);
  const d = dialogue = {b, ferme() { if (dialogue !== d) return; dialogue = null; v.hidden = true; v.textContent = ""; if (d.fini) d.fini(); zone = null; vise(avant); }};
  return d;
}
/* lignes : [texte, action, valeur à droite] */
function choix(nom, lignes, i, texte) {
  const haut = texte ? Math.min(16, 2 + texte.split("\n").reduce((n, x) => n + Math.max(1, Math.ceil(x.length / 58)), 0) * 1.9) : 0, n = Math.min(Math.floor((44 - haut) / 4.4), lignes.length), d = boite(48, 9 + haut + n * 4.4);
  d.b.appendChild(el("h2", "coupe", nom));
  if (texte) { const p = place(el("div", "doux resume", texte), 2.2, 5.6, 43.4, haut - .8); p.style.position = "absolute"; if (texte.indexOf("\n") > 0) p.style.whiteSpace = "pre-line"; d.b.appendChild(p); }
  const z = new Liste({parent: d.b, x: 2.2, y: 6.2 + haut, l: 43.4, h: n * 4.4, cl: 43.4, ch: 4.4, espace: .4,
    dessine(c, o) { c.className += " texte"; c.appendChild(el("div", "coupe", o[0])); if (o[2]) c.appendChild(el("div", "valeur", o[2])); }, ok(o) { d.ferme(); o[1](); }});
  z.montre(lignes, i || 0);
  vise(z);
  return d;
}
const attendus = {}; let numeroSaisie = 0;
function saisie(nom, valeur, genre) { return new Promise(r => { const n = ++numeroSaisie; attendus[n] = r; Natif.saisir(n, T(nom), valeur || "", genre || "texte"); }); }

/* --- Sources --- */
function ajoute() { choix("Ajouter une source", [["Avec mon téléphone (le plus simple)", parTelephone], ["Codes Xtream", parXtream], ["Lien M3U", parM3U], ["Portail Stalker", parStalker], ["Jellyfin (mes propres vidéos)", parJellyfin]]); }
function parTelephone() {
  const url = Natif.telephone();
  if (!url) return avis("La télé n'est reliée à aucun réseau.");
  boiteQR(url, "Depuis ton téléphone", ["1. Connecte-le au même Wi-Fi que la télé.", "2. Vise ce code avec l'appareil photo.", "3. Colle le message reçu ou mets une capture d'écran, vérifie, puis envoie."], "Ce code ne sert qu'une fois. Retour pour annuler.");
}
function boiteQR(url, nom, lignes, bas) {
  const d = boite(66, 30);
  d.fini = () => Natif.finTelephone();
  const q = qrcode(0, "M"); q.addData(url); q.make();
  const c = el("div", "qr"); c.innerHTML = q.createSvgTag({cellSize: 4, margin: 0, scalable: true}); d.b.appendChild(c);
  const t = el("div"); t.style.marginLeft = "27rem"; d.b.appendChild(t);
  t.appendChild(el("h2", "", nom));
  lignes.forEach(x => { const p = el("div", "", x); p.style.marginBottom = ".7rem"; t.appendChild(p); });
  const a = el("div", "doux", url); a.style.cssText = "margin:1.4rem 0;word-break:break-all"; t.appendChild(a);
  t.appendChild(el("div", "doux", bas));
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
  const nomme = s.nom || (s.genre === "jellyfin" ? "Jellyfin" : s.genre === "m3u" ? T("Liste M3U") : s.url.split("//")[1].split("/")[0]);
  d.ferme(); if (!s.nom) s.nom = ((await saisie("Nom de cette source, par exemple Maison", nomme)) || "").trim() || nomme;
  s.id = Date.now().toString(36);
  sources.push(s); garde.ecrit("sources", sources);
  courante = s.id; garde.ecrit("courante", courante); S = suitListes(x, s.id); gardeCompte(s, x); panne = ""; oublie(); charge();
  va(s.genre === "jellyfin" ? "film" : "tv");
  majGuide(false); apresOuverture();
}
function supprime(s) {
  sources = sources.filter(x => x !== s); garde.ecrit("sources", sources);
  Object.keys(localStorage).filter(k => k.indexOf(":" + s.id) > 0).forEach(k => localStorage.removeItem(k));
  Natif.oublieGuide(s.id); memo.oublie("lot " + s.id + " "); memo.oublie("compte " + s.id);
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
  if (ecran && ecran.quitte) ecran.quitte();
  essai++; fond(""); $("menu").hidden = true; $("ecran").textContent = ""; $("ecran").className = "";
  const h = titre("Qui regarde ?"); h.style.cssText = "text-align:center;margin-top:9rem;font-size:3.4rem";
  const l = profils.length * 15, z = new Liste({parent: $("ecran"), x: Math.max(0, (79.8 - l) / 2), y: 18, l: Math.min(79, l), h: 19, cl: 15, ch: 19, sens: "x",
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
function touche(t, tenu) {
  appuiTenu = !!tenu;
  if (apprend) return apprend(t);
  if (/^\d$/.test(t)) { if (!dialogue && !multi) chiffre(t); return; }
  if (chiffres && t === "ok") return ouvreNumero();
  if (chiffres && t === "retour") { chiffres = ""; clearTimeout(minuteurChiffres); boiteNumero().hidden = true; return; }
  if (alerteVue && !dialogue) { if (t === "ok") return ouvreAlerte(); if (t === "retour") return fermeAlerte(); }
  if (t === "avant") { if (!dialogue && !multi) revientChaine(); return; }
  if (dialogue) {
    if (t === "retour") return dialogue.retour ? dialogue.retour() : dialogue.ferme();
    if (t === "ok") { if (zone.ok && zone.objet !== undefined) zone.ok(zone.objet); return; }
    zone.bouge(t);
    return;
  }
  const a1 = actionDe(t); if (a1) return a1[2]();
  if (/^(k\d+|rouge|vert|jaune|bleu|guide)$/.test(t)) return;
  if (multi) return toucheMulti(t);
  if (enLecture) return toucheLecteur(t);
  if (t === "retour") return retour();
  if (t === "ok") { if (zone.ok && zone.objet !== undefined) zone.ok(zone.objet); return; }
  if (t === "long" || t === "menu") { if (zone.objet === undefined) return; if (zone.long) zone.long(zone.objet); else if (zone.ok && t === "long") zone.ok(zone.objet); return; }
  if (zone.bouge(t)) return;
  if (zone === menu) { if (t === "bas") { const d = ecran.derniere; if (d && d.e && d.e.isConnected) vise(d); } return; }
  if (ecran.touche && ecran.touche(t)) return;
  if (t === "haut" && !$("menu").hidden) vise(menu);
}
function evenement(nom, d) {
  if (nom === "saisie") { const r = attendus[d.id]; delete attendus[d.id]; if (r) r(d.texte); return; }
  if (nom === "telephone") {
    if (dialogue) { dialogue.fini = null; dialogue.ferme(); }
    const n = d.nom || "";
    if (d.genre === "cles") { ["tmdb", "omdb", "football", "subtitles"].forEach(k => { if (d[k]) R["cle_" + k] = d[k]; }); garde.ecrit("reglages", R); rayons = {}; avis("Clés enregistrées"); return va(ecran.nom); }
    if (d.genre === "m3u") nouvelle({genre: "m3u", url: d.lien || "", nom: n});
    else if (d.genre === "stalker") nouvelle({genre: "stalker", url: d.portail || "", identifiant: d.mac || "", nom: n});
    else if (d.genre === "jellyfin") nouvelle({genre: "jellyfin", url: d.jserveur || "", identifiant: d.jidentifiant || "", secret: d.jsecret || "", nom: n});
    else nouvelle({genre: "xtream", url: d.serveur || "", identifiant: d.identifiant || "", secret: d.secret || "", nom: n});
    return;
  }
  if (nom === "jellyfin") { jellyfinVus = d.serveurs || []; return; }
  if (nom === "guide") return guideRecu(d);
  if (nom === "video") return videoRecue(d);
  if (nom === "maj") return Maj.recu(d);
  if (nom === "format") return formatRecu(d);
  if (["synchro", "synchroRecue", "appareils", "relie", "sauvegarde"].indexOf(nom) >= 0) return partageRecu(nom, d);
  if (nom === "voyant") return montreVoyant(d);
  if (nom === "mosaique") return multiRecu(d);
  if (nom === "cache") { quitteTout(); return; }
  evenementLecteur(nom, d);
}
