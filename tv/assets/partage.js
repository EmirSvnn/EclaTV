"use strict";
/* Sauvegarde protégée, et synchronisation directe entre les appareils de la maison.
   Chaque appareil tient le même « état » : reprises, favoris, catégories masquées et ordre, datés. Le plus récent gagne. */

/* --- Des noms communs à la télé et au PC --- */
const plat = t => String(t || "").normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/ı/g, "i").replace(/[^a-z0-9\u0370-\uffff]+/g, " ").trim();
function empreinte(t) {
  const o = unescape(encodeURIComponent(t)), f = de => { let h = 0x811c9dc5; for (let i = 0; i < o.length; i++) h = Math.imul(h ^ o.charCodeAt(de ? o.length - 1 - i : i), 16777619) >>> 0; return ("0000000" + h.toString(16)).slice(-8); };
  return f(false) + f(true);
}
const hoteDe = u => String(u || "").trim().toLowerCase().replace(/^https?:\/\//, "").replace(/^[^/@]*@/, "").replace(/\/.*$/, "").replace(/:(80|443)$/, "");
function cleSource(s) {
  const g = s.genre, i = String(s.identifiant || "").trim();
  return empreinte(g === "m3u" ? "m3u|" + String(s.url).trim().replace(/^https?:\/\//i, "") : g === "stalker" ? "stalker|" + hoteDe(s.url) + "|" + i.toUpperCase() : g === "jellyfin" ? "jellyfin|" + i.toLowerCase() : "xtream|" + hoteDe(s.url) + "|" + i);
}
const cleProfil = p => p.id ? "p " + plat(p.nom) : "principal";
/* Une liste M3U n'a pas de numéros sûrs : on y reconnaît les titres à leur nom. */
const parNom = s => s.genre === "m3u";
const cleTV = (t, nomGroupe) => "tv|" + plat(t.reel || t.nom) + "|" + plat(nomGroupe);
const cleNeutre = (s, t) => !parNom(s) ? cleTitre(t) : t.genre === "tv" ? cleTV(t, t.groupe) : t.genre + "|" + plat(t.brut || t.nom);

const estChaines = g => g.indexOf("c:") === 0;              // l'ordre des chaînes d'une catégorie
const PAGES1 = ["tv", "film", "serie", "r:accueil", "r:film", "r:serie"], VIDE1 = () => ({r: {}, f: {}, m: {}, o: {}});
const partage = Object.assign({etat: {}, ici: {}}, garde.lit("partage", {}));
const gardePartage = () => garde.ecrit("partage", partage);
const coin = (e, h, p) => { e[h] = e[h] || {}; return e[h][p] = e[h][p] || VIDE1(); };
const tiroir = (nom, s, p) => nom + ":" + s.id + (p.id ? ":" + p.id : "");

/* --- Ce qui a changé ici depuis la dernière fois --- */
function compare(m, la, avant, date) {
  const maintenant = Date.now();
  la.forEach(k => { if (!(m[k] && m[k][1])) m[k] = [Math.max(date(k) || maintenant, m[k] ? m[k][0] + 1 : 0), 1]; });
  (avant || []).forEach(k => { if (!la.has(k) && m[k] && m[k][1]) m[k] = [maintenant, 0]; });
}
async function releve(s, p) {
  const h = cleSource(s), n = cleProfil(p), e = coin(partage.etat, h, n), i = partage.ici[h + n] = Object.assign({f: [], m: [], o: {}, q: {}, a: {}}, partage.ici[h + n]), S1 = S && courante === s.id ? S.base || S : null;
  const r = garde.lit(tiroir("reprises", s, p), {}), f = garde.lit(tiroir("favoris", s, p), {}), m = garde.lit(tiroir("masques", s, p), {}), o = garde.lit(tiroir("ordre", s, p), {});
  Object.keys(r).forEach(k => {
    const x = r[k]; let c = k, serie = x.s ? "serie:" + x.s : "";
    if (k.indexOf("video:") === 0) return;
    if (parNom(s)) { if (x.t) c = cleNeutre(s, x.t); else { const t = (r[serie] || {}).t; if (!t || !x.sa && !x.nu) return; serie = cleNeutre(s, t); c = "episode" + serie.slice(5) + "|" + (x.sa || 0) + "|" + x.nu; } }
    if (!e.r[c] || x.quand > e.r[c][0] + 1000) e.r[c] = [x.quand, Math.round(x.place || 0), Math.round(x.duree || 0), (x.vu ? 1 : 0) | (x.cache ? 2 : 0), serie, x.sa || 0, x.nu || 0];
  });
  const trop = Object.keys(e.r); if (trop.length > 2500) trop.sort((a, b) => e.r[a][0] - e.r[b][0]).slice(0, 500).forEach(k => delete e.r[k]);
  const autres = {}; Object.keys(i.a).forEach(k => { autres[i.a[k]] = k; });                  // la même chaîne sous un autre numéro
  const fk = new Map(Object.keys(f).map(k => [autres[k] || cleNeutre(s, f[k]), f[k].quand])); compare(e.f, new Set(fk.keys()), i.f, k => fk.get(k)); i.f = Array.from(fk.keys());
  const mk = new Set(Object.keys(m).map(k => k.indexOf("r:") === 0 ? "r|" + k.slice(2).replace(":", "|") : k.split(":")[0] + "|" + m[k])); compare(e.m, mk, i.m, () => 0); i.m = Array.from(mk);
  for (const g of PAGES1.concat(Array.from(new Set(Object.keys(o).concat(Object.keys(i.o)).filter(estChaines))))) {
    const l = JSON.stringify(o[g] || []); if (l === (i.o[g] || "[]")) continue;
    let noms = o[g] || [];
    if (g[1] !== ":" && noms.length && !(parNom(s) && !(S1 instanceof Xtream))) { if (!S1) continue; const c = new Map((await S1.groupes(g).catch(() => [])).map(x => [x.id, x.nom])); if (!c.size) continue; noms = noms.map(k => c.get(k)).filter(Boolean); }
    if (estChaines(g) && noms.length) { if (parNom(s)) continue; noms = noms.map(k => "tv:" + k); }
    i.o[g] = l; e.o[g] = [i.q[g] = Date.now(), noms];
  }
}
async function releveTout() { for (const s of sources) for (const p of profils) await releve(s, p); }

/* --- Réunir deux états --- */
function reunit(autre) {
  const demain = Date.now() + 6e5, sain = k => k !== "__proto__" && k !== "constructor";
  Object.keys(autre || {}).filter(sain).forEach(h => Object.keys(autre[h] || {}).filter(sain).forEach(n => {
    const a = coin(partage.etat, h, n), b = autre[h][n] || {};
    ["r", "f", "m", "o"].forEach(q => Object.keys(b[q] || {}).filter(sain).forEach(k => {
      const x = b[q][k]; if (!Array.isArray(x) || typeof x[0] !== "number" || x[0] > demain || q === "o" && !Array.isArray(x[1])) return;
      if (!a[q][k] || x[0] > a[q][k][0]) a[q][k] = x;
    }));
  }));
}

/* --- Poser l'état dans l'application --- */
async function pose1(s, p) {
  /* Tout ce qui se charge est chargé avant de lire tes reprises : rien de ce que tu fais entre-temps n'est écrasé. */
  const lus = {};
  for (let tour = 0; tour < 3; tour++) {
    const manque = new Set(), c = pose2(s, p, lus, manque), S1 = S && courante === s.id ? S.base || S : null;
    if (c || !S1) return c;
    for (const g of manque) lus[g] = g[0] === "g" ? await S1.groupes(g.slice(1)).catch(() => []) : new Map([].concat(...(g === "tv" ? (await lignesTV().catch(() => ({liste: []}))).liste : await tout(g).catch(() => [])).map(t => (t.versions || [t]).filter(v => srcDe(v.id) === s.id).map(v => [cleNeutre(s, v), srcDe(t.id) === s.id ? t : v]))));
  }
  return false;
}
function pose2(s, p, lus, manque) {
  const h = cleSource(s), n = cleProfil(p), e = (partage.etat[h] || {})[n], S1 = S && courante === s.id ? S.base || S : null; if (!e) return false;
  const i = JSON.parse(JSON.stringify(Object.assign({f: [], m: [], o: {}, q: {}, a: {}}, partage.ici[h + n])));
  const cles1 = ["reprises", "favoris", "masques", "ordre"].map(x => tiroir(x, s, p)), [r, f, m, o] = cles1.map(k => garde.lit(k, {})); let cr = 0, cf = 0, cm = 0, co = 0;
  const prends = (g, rien) => { if (S1 && !lus[g]) manque.add(g); return lus[g] || rien; }, cherche1 = g => prends(g, new Map()), groupesDe = g => prends("g" + g, []);
  const local = k => i.a[k] || k;
  for (const k of Object.keys(e.r)) {
    const x = e.r[k], genre = k.split(/[:|]/)[0]; let c = k, t = null, serie = null, sid = String(x[4] || "").replace(/^serie:/, "");
    if (!x[0]) continue;
    const deja = !parNom(s) && r[k]; if (deja && deja.quand >= x[0] - 1000) continue;
    if (genre === "episode") {
      if (parNom(s)) { serie = cherche1("serie").get(x[4]); const ep = serie && (serie.episodes || []).find(y => y.saison === x[5] && y.numero === x[6]); if (!ep) continue; c = "episode:" + ep.id; sid = serie.id; }
      else if (sid && !(r["serie:" + sid] || {}).t) serie = cherche1("serie").get(x[4]);
    } else if (genre === "film" || genre === "serie") {
      t = (deja || {}).t || cherche1(genre).get(k); if (!t) continue; c = cleTitre(t); t = Object.assign({}, t); delete t.episodes;
    } else continue;
    if (r[c] && r[c].quand >= x[0] - 1000) continue;
    r[c] = {place: x[1], duree: x[2], vu: !!(x[3] & 1), quand: x[0]}; if (x[3] & 2) r[c].cache = true; if (t) r[c].t = t; cr++;
    if (genre !== "episode") continue;
    r[c].s = sid; r[c].sa = x[5]; r[c].nu = x[6];
    const q = r["serie:" + sid]; if (sid && !(x[3] & 2) && (!q || q.quand < x[0]) && (serie || q && q.t)) { const t1 = Object.assign({}, serie || q.t); delete t1.episodes; r["serie:" + sid] = {quand: x[0], t: t1, vu: false}; }
  }
  for (const k of Object.keys(e.f)) {
    const oui = e.f[k][1], g = k.split(/[:|]/)[0];
    if (!parNom(s) && !!f[local(k)] === !!oui) continue;
    if (!oui) { const c = parNom(s) ? Object.keys(f).find(x => cleNeutre(s, f[x]) === k) : local(k); if (c && f[c]) { delete f[c]; cf++; } delete i.a[k]; continue; }
    if (parNom(s) && Object.keys(f).some(x => cleNeutre(s, f[x]) === k)) continue;
    const t = cherche1(g).get(k); if (!t) continue;
    const c = cleTitre(t); if (c !== k && !parNom(s)) i.a[k] = c;
    if (!f[c]) { f[c] = Object.assign({}, t, {quand: e.f[k][0]}); delete f[c].episodes; cf++; }
  }
  for (const k of Object.keys(e.m)) {
    const oui = e.m[k][1], g = k.split("|")[0], nom = k.slice(g.length + 1);
    if (g === "r") { const c = "r:" + nom.replace("|", ":"); if (!!m[c] !== !!oui) { if (oui) m[c] = nom.split("|").slice(1).join("|"); else delete m[c]; cm++; } continue; }
    const la = Object.keys(m).filter(c => c.indexOf(g + ":") === 0 && m[c] === nom);
    if (!oui) { la.forEach(c => { delete m[c]; cm++; }); continue; }
    if (!la.length) groupesDe(g).filter(x => x.nom === nom).forEach(x => { m[g + ":" + x.id] = nom; cm++; });
  }
  for (const g of Object.keys(e.o)) {
    if (PAGES1.indexOf(g) < 0 && !estChaines(g) || e.o[g][0] <= (i.q[g] || 0)) continue;
    let l = e.o[g][1];
    if (g[1] !== ":" && l.length) { if (!S1) continue; const c = new Map(groupesDe(g).map(x => [x.nom, x.id])); if (!c.size) continue; l = l.map(x => c.get(x)).filter(Boolean); }
    if (estChaines(g) && l.length) { if (parNom(s)) { if (!S1) continue; const m1 = cherche1("tv"); l = l.map(k => (m1.get(k) || {}).id).filter(Boolean); if (!l.length) continue; } else l = l.map(k => String(k).replace(/^tv:/, "")); }
    if (l.length) o[g] = l; else delete o[g];
    i.q[g] = e.o[g][0]; i.o[g] = JSON.stringify(o[g] || []); co++;
  }
  if (manque.size) return null;
  partage.ici[h + n] = i;
  [[cr, r], [cf, f], [cm, m], [co, o]].forEach((x, k) => { if (x[0]) garde.ecrit(cles1[k], x[1]); });
  if ((S1 || s.active && S && S.par) && p === profil) charge();
  return {tout: cr + cf + cm + co, rangs: cm + co};
}
/* Relit puis pose, sans perdre ce que tu fais pendant ce temps. */
async function poseTout(relu) {
  let n = 0, k = 0;
  for (const s of sources) for (const p of profils) { const c = await pose1(s, p); if (c) { n += c.tout; k += c.rangs; } if (c && c.tout) await releve(s, p); }
  gardePartage();
  if (!n) return 0;
  delete memoire.accueil;
  if (k) { visibles = {}; rayons = {}; rencontres = null; delete memoire.tv; }
  if (!relu && ecran && zone === menu && !dialogue && !enLecture && !ecran.fiche && ecran.nom === "accueil") va("accueil");
  return n;
}

/* --- Les échanges, l'un après l'autre --- */
let file1 = Promise.resolve(), attendSynchro = {};
const enfile = f => file1 = file1.then(f).catch(() => {});
const appareils = () => { try { return JSON.parse(Natif.appareils()); } catch (e) { return []; } };
const paquet = () => JSON.stringify({v: 1, etat: partage.etat});
function recoit(texte) { const d = JSON.parse(texte); if (d.v !== 1) throw new Error("version"); reunit(d.etat); }
function synchro(dis) {
  const l = appareils().filter(a => a.genre === "tele"); if (!appareils().length) return Promise.resolve();
  return enfile(async () => {
    await releveTout(); let bien = 0;
    for (const a of l) {
      const d = await new Promise(r => { attendSynchro[a.id] = r; Natif.synchroVers(a.id, paquet()); setTimeout(() => r({erreur: "absent"}), 40000); });
      if (d.texte) { recoit(d.texte); bien++; }
    }
    await poseTout();
    if (dis) avis(l.length ? bien ? "C'est à jour" : "L'autre télé ne répond pas. Ouvre EclaTV dessus." : "C'est le PC qui vient chercher : ouvre EclaTV dessus.");
  });
}
function synchroDemandee(d) {
  enfile(async () => {
    await releveTout(); recoit(d.texte); Natif.synchroRepond(d.id, paquet());
    await poseTout();
  });
}
/* Une source s'ouvre : ce qui l'attendait trouve sa place. */
function apresOuverture() { setTimeout(() => { enfile(async () => { if (!appareils().length && !Object.keys(partage.etat).length) return; await releveTout(); await poseTout(); }); synchro(); }, 3000); }
setInterval(() => { if (!enLecture || enLecture.live) synchro(); }, 150000);

/* --- Relier --- */
function boiteCode() {
  const i = JSON.parse(Natif.invite()), d = boite(56, 27);
  d.fini = () => Natif.finInvite();
  d.b.appendChild(el("h2", "", "Relier un appareil"));
  ["1. Sur le PC ou l'autre télé, ouvre EclaTV, puis Réglages › Sauvegarde et synchro.", "2. Choisis « Relier à une télé », puis cette télé.", "3. Tape ce code :"].forEach(x => { const p = el("div", "", x); p.style.marginBottom = ".7rem"; d.b.appendChild(p); });
  const c = el("div", "", i.code.slice(0, 4) + " " + i.code.slice(4)); c.style.cssText = "font:700 4.4rem Titre,sans-serif;letter-spacing:.5rem;margin:1rem 0"; d.b.appendChild(c);
  d.b.appendChild(el("div", "doux", T("Cette télé s'appelle « {0} », adresse {1}.", i.nom, i.ip || "?") + " " + T("Le code s'arrête dès que tu fermes.")));
  zone = RIEN;
}
function chercheTele() {
  const d = boite(44, 14); d.b.appendChild(el("h2", "", "Recherche…")); d.b.appendChild(el("div", "doux", "Affiche d'abord le code sur l'autre télé.")); zone = RIEN;
  attendSynchro.vus = r => {
    if (dialogue !== d) return; d.ferme(); const l = (r.vus || []).filter(x => x.sel);
    choix(l.length ? "Quelle télé ?" : "Aucune télé n'affiche de code", l.map(x => [x.nom, () => tapeCode(x.ip)]).concat([["Taper son adresse", async () => { const a = await saisie("Adresse affichée sous le code", "192.168.1.", "adresse"); if (a) tapeCode(a.trim()); }], ["Annuler", () => {}]]));
  };
  Natif.chercheAppareils();
}
async function tapeCode(ip) {
  if (!/^\d{1,3}(\.\d{1,3}){3}$/.test(ip)) return avis("Cette adresse est mal écrite.");
  const c = await saisie("Le code affiché sur l'autre télé"); if (!c) return;
  const d = boite(44, 14); d.b.appendChild(el("h2", "", "Connexion…")); zone = RIEN;
  attendSynchro.relie = r => {
    if (dialogue === d) d.ferme();
    if (r.erreur) return avis({code: "Ce n'est pas le bon code.", ferme: "Affiche un nouveau code sur l'autre télé.", absent: "L'autre télé ne répond pas."}[r.erreur]);
    avis(T("Relié à {0}", r.nom)); va("reglages"); synchro();
  };
  Natif.relie(ip, c.toUpperCase().replace(/[^A-Z0-9]/g, ""));
}
function partageRecu(nom, d) {
  if (nom === "synchro") return synchroDemandee(d);
  if (nom === "synchroRecue") { if (attendSynchro[d.id]) attendSynchro[d.id](d); return; }
  if (nom === "appareils") { if (attendSynchro.vus) attendSynchro.vus(d); return; }
  if (nom === "relie") {
    if (attendSynchro.relie) { const r = attendSynchro.relie; attendSynchro.relie = null; return r(d); }
    if (dialogue) dialogue.ferme(); avis(T("Relié à {0}", d.nom)); if (ecran.nom === "reglages") va("reglages"); return;
  }
  if (nom === "sauvegarde") return sauvegardeRecue(d);
}

/* --- Sauvegarde --- */
async function contenuSauvegarde() {
  await releveTout(); gardePartage(); const cles1 = {}; ["tmdb", "omdb", "football", "subtitles"].forEach(k => { if (R["cle_" + k]) cles1[k] = R["cle_" + k]; });
  return JSON.stringify({v: 1, genre: "tele", quand: Date.now(), version: Natif.version(), sources: sources.map(s => ({genre: s.genre, nom: s.nom, url: s.url, identifiant: s.identifiant || "", secret: s.secret || ""})),
    profils: profils.map(p => ({nom: p.nom, cle: cleProfil(p), enfant: !!p.enfant})), cles: cles1, etat: partage.etat, reglages: R, code: codeParental});
}
async function sauvegarde() {
  const m = await saisie("Choisis un mot de passe pour protéger le fichier", "", "secret"); if (m === null) return;
  if (m.trim().length < 8) return avis("Il faut au moins 8 caractères.");
  const d = boite(44, 14); d.b.appendChild(el("h2", "", "Préparation…")); d.b.appendChild(el("div", "doux", "Sans ce mot de passe, le fichier ne pourra pas être relu.")); zone = RIEN;
  enfile(async () => { attendSynchro.adresse = a => { if (dialogue === d) d.ferme(); if (!a) return avis("La télé n'est reliée à aucun réseau."); boiteQR(a, "Ta sauvegarde", ["1. Connecte ton téléphone au même Wi-Fi que la télé.", "2. Vise ce code avec l'appareil photo.", "3. Enregistre le fichier et garde-le bien."], "Retour pour fermer."); }; Natif.sauve(await contenuSauvegarde(), m.trim()); });
}
function reprendSauvegarde() {
  const a = Natif.attendSauvegarde(); if (!a) return avis("La télé n'est reliée à aucun réseau.");
  boiteQR(a, "Reprendre une sauvegarde", ["1. Connecte ton téléphone au même Wi-Fi que la télé.", "2. Vise ce code avec l'appareil photo.", "3. Choisis le fichier de ta sauvegarde."], "Retour pour annuler.");
}
async function sauvegardeRecue(d) {
  if (d.adresse !== undefined) { if (attendSynchro.adresse) attendSynchro.adresse(d.adresse); return; }
  if (d.prise) return avis("Fichier envoyé au téléphone");
  if (d.recu || d.erreur) {
    if (dialogue) dialogue.ferme(); if (d.erreur) avis("Ce n'est pas le bon mot de passe.");
    const m = await saisie("Mot de passe de la sauvegarde", "", "secret"); if (m === null) return;
    avis("Lecture de la sauvegarde…"); return Natif.ouvreSauvegarde(m.trim());
  }
  let x; try { x = JSON.parse(d.texte); if (x.v !== 1 || !Array.isArray(x.sources)) throw 0; } catch (e) { return avis("Cette sauvegarde vient d'une version plus récente d'EclaTV."); }
  choix("Reprendre cette sauvegarde ?", [["Reprendre la sauvegarde", () => enfile(() => poseSauvegarde(x))], ["Annuler", () => {}]], 0, T("Du {0}. Tes sources, profils, favoris et reprises s'ajoutent à ceux d'ici.", new Date(x.quand).toLocaleString(CODES[langueApp])) + (x.genre === "tele" ? " " + T("Les réglages sont remplacés.") : ""));
}
async function poseSauvegarde(x) {
  await releveTout();
  const la = new Set(sources.map(cleSource)); let n = 0;
  x.sources.forEach(s => {
    const s1 = {genre: s.genre, nom: String(s.nom || ""), url: s.url, identifiant: s.identifiant, secret: s.secret};
    if (["xtream", "m3u", "stalker", "jellyfin"].indexOf(s.genre) < 0 || la.has(cleSource(s1)) || !/^https?:/i.test(s.url) || s.genre === "jellyfin" && /^https?:\/\/(127\.|localhost)/i.test(s.url)) return;
    s1.id = (Date.now() + ++n).toString(36); sources.push(s1); la.add(cleSource(s1));
  });
  (x.profils || []).forEach(p => { if (p.cle !== "principal" && !profils.some(q => cleProfil(q) === p.cle)) profils.push({id: (Date.now() + ++n).toString(36), nom: String(p.nom).slice(0, 20), enfant: !!p.enfant}); });
  if (x.genre === "tele" && x.reglages) { Object.keys(x.reglages).forEach(k => { if (typeof x.reglages[k] !== "object") R[k] = x.reglages[k]; }); if (!codeParental && x.code) garde.ecrit("code", String(x.code)); }
  Object.keys(x.cles || {}).forEach(k => { R["cle_" + k] = String(x.cles[k]); });
  garde.ecrit("sources", sources); garde.ecrit("profils", profils); garde.ecrit("reglages", R); reunit(x.etat); gardePartage();
  avis("C'est fait"); setTimeout(() => location.reload(), 900);
}
const lignesPartage = action => appareils().map(a => action(a.nom || "EclaTV", () => choix(a.nom || "EclaTV", [["Synchroniser maintenant", () => synchro(true)], ["Ne plus relier", () => { Natif.oublieAppareil(a.id); va("reglages"); }], ["Annuler", () => {}]]), "Reprises, favoris, « Ma liste » et catégories restent les mêmes, quand les deux appareils sont allumés avec EclaTV ouvert.", a.quand ? new Date(a.quand).toLocaleString(CODES[langueApp], {day: "numeric", month: "short", hour: "2-digit", minute: "2-digit"}) : T("Relié")))
  .concat([action("Relier un PC ou une autre télé", boiteCode, "Un code s'affiche ici, tu le tapes là-bas. Tout passe par ta box, rien ne sort de chez toi. Il faut la même source et le même nom de profil des deux côtés."), action("Relier à une télé qui affiche un code", chercheTele),
    action("Enregistrer une sauvegarde", sauvegarde, "Un fichier protégé par mot de passe, à garder sur ton téléphone : sources, profils, favoris, reprises et réglages."), action("Reprendre une sauvegarde", reprendSauvegarde, "Faite sur une télé ou sur le PC.")]);
