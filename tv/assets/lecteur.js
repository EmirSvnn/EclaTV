"use strict";
/* Lecture : direct, pause du direct, replay, films, sous-titres et voyant. */
let enLecture = null, minuteurBas = 0, veille = 0, dormir = 0;
function regarde(t, rangs) {
  if (petit && petit.t.id === t.id) { petit.rangs = rangs || petit.rangs; return agrandit(); }
  const v = siennes(t);
  if (v.length > 1 && R.qualite === "demander") return choix(t.nom, v.map(x => [qualite(x.nom).nom + (v.filter(y => qualite(y.nom).nom === qualite(x.nom).nom).length > 1 ? "  ·  " + x.nom : ""), () => direct(t, x, rangs)]));
  direct(t, prefere(t), rangs);
}
function prefere(t) { const v = siennes(t); return R.qualite === "basse" ? v[v.length - 1] : R.qualite === "moyenne" ? v.find(x => qualite(x.nom).rang <= 2) || v[v.length - 1] : v[0]; }
function direct(t, v, rangs) {
  const r = garde.lit(place0("recentes"), []).filter(x => x !== v.id); r.unshift(v.id); garde.ecrit(place0("recentes"), r.slice(0, 40));
  retientChaine(t, v, rangs);
  lance({live: true, t, v, rangs, urls: v.urls, agent: v.agent || "", nom: t.nom, place: 0, duree: 0});
}
function joue(t, e, episodes, de, plus) {
  const x = e || t, local = videos.find(v => v.de1 === x.genre + ":" + x.id && v.etat === "fini" && v.chemin);
  lance(Object.assign({live: false, t, e, episodes, urls: local ? [local.chemin] : x.urls, video: !!local, agent: x.agent || "", nom: t.nom, sous: e ? T("S{0}:É{1}", e.saison, e.numero) : "", cle: x.genre + ":" + x.id, place: de || 0, duree: 0}, plus || {}));
  if (e && voulues[t.id] && enLecture) enLecture.veut = voulues[t.id];
}
function joueVideo(v, de) { lance({live: false, video: true, t: v, urls: [v.chemin], agent: "", nom: v.nom, sous: String(v.sous || ""), cle: "video:" + v.id, place: de, duree: 0}); }
function joueReplay(t, v, p, de) {
  de = Math.max(0, Math.min(de, Math.min(p.a, Date.now() / 1000 - 60) - p.de - 30));
  const debut = Math.floor((p.de - R.decalage * 60 + de) / 60) * 60;      // ces serveurs ne comptent qu'en minutes
  const l = enLecture && enLecture.replay && enLecture.replay.p === p ? enLecture : null, base1 = Math.max(0, debut + R.decalage * 60 - p.de);
  lance({live: false, replay: {t, v, p}, base: base1, t, v, urls: S.replay(v, debut, p.a - R.decalage * 60), agent: v.agent || "", nom: p.nom, sous: t.nom, place: base1, duree: p.a - p.de, pistes: l ? l.pistes : [], vusEssais: l ? l.vusEssais : 0});
}
function lance(l) {
  fermePetit();
  if (R.lecteur === "vlc" && !l.melange && !/^(stalker|jellyfin):/.test(l.urls[0])) {
    if (Natif.vlc(l.urls[l.urls.length - 1], l.nom, l.place)) return;
    avis("VLC n'est pas installé sur la télé : lecteur intégré utilisé.");
  }
  if (enLecture) { memorise(); libere(enLecture); l.avant = enLecture.avant; l.format = enLecture.format; } else l.avant = zone;
  finFormat();
  enLecture = l; l.essai = 0; l.tour = -1; l.etat = "ouverture"; l.pistes = l.pistes || []; l.format = l.format || "adapte"; l.coupures = [];
  document.body.classList.add("video"); $("lecteur").hidden = false;
  if (l.live) { l.programmes = []; programmes(l.t).then(p => { if (enLecture === l) { l.programmes = p.filter(x => x.a > Date.now() / 1000).slice(0, 3); dessineLecteur(); } }); }
  else sousGardes(l);
  Natif.moteur(R.lecteur === "ancien" ? "ancien" : "media3", R.sonDecode === "eclatv"); Natif.image(l.format); Natif.voix(R.voix); Natif.rythme(R.rythme);
  demarre();
}
function libere(l) { $("passe").hidden = true; if (l.garde) { Natif.finGarde(); l.garde = null; } $("soustitre").textContent = ""; }
async function demarre() {
  const l = enLecture, n = l.numero = (l.numero || 0) + 1;
  l.tour = -1; l.etat = "ouverture";
  dessineLecteur(true);
  clearTimeout(veille);
  let u = l.urls[l.essai % l.urls.length];
  if (/^(stalker|jellyfin):/.test(u)) { Natif.arreter(); try { u = await S.resout(u); } catch (e) { if (enLecture === l && l.numero === n) rate(e.message); return; } if (enLecture !== l || l.numero !== n) return; }
  l.adresse = u;
  if (l.melange && l.melange.autres.length) {
    let bien; try { bien = await ouvreMelange(l, u, () => enLecture === l && l.numero === n); } catch (e) { if (enLecture === l && l.numero === n) rate(e.message); return; }
    if (enLecture !== l || l.numero !== n) return;
    if (!bien) { avis("Il faut le lecteur Media3 : Réglages › Lecture."); l.melange = null; }
  }
  if (!l.melange || !l.melange.autres.length) Natif.lire(u, l.agent, l.live || l.replay ? 0 : l.place, l.live);
  veille = setTimeout(() => { if (enLecture === l && l.etat === "ouverture") rate("lent"); }, secours(l) ? 12000 : l.melange ? 45000 : 25000);
}
function rate(code) {
  const l = enLecture;
  clearTimeout(veille);
  Natif.arreter();
  if (l.garde) return auDirect();
  l.essai++; l.code = code;
  const autre = secours(l); if (autre && l.essai >= Math.min(2, l.urls.length)) return passeSecours(l, autre);
  if (l.essai < l.urls.length * (l.live ? 2 : 1) || l.live && l.etat === "lecture" && l.essai < 4) { l.etat = "ouverture"; dessineLecteur(true); veille = setTimeout(() => { if (enLecture === l) demarre(); }, 700); return; }
  l.etat = "erreur";
  memorise();
  dessineLecteur(true);
}
function memorise() {
  const l = enLecture;
  if (!l || l.live || !l.cle || l.place < 5) return;
  const vu = l.duree > 0 && l.place > l.duree * R.vuA / 100, quand = Date.now(), net = Object.assign({}, l.t); delete net.episodes;
  reprises[l.cle] = {place: l.place, duree: l.duree, vu, quand, t: l.e || l.cle.indexOf("video:") === 0 ? undefined : net}; if (l.e) Object.assign(reprises[l.cle], {s: l.t.id, sa: l.e.saison, nu: l.e.numero});
  if (l.e) reprises["serie:" + l.t.id] = {quand, t: net, vu: false};
  const cles = Object.keys(reprises);
  if (cles.length > 1500) cles.sort((a, b) => reprises[a].quand - reprises[b].quand).slice(0, 300).forEach(k => delete reprises[k]);
  range.reprises();
}
function arrete() {
  const l = enLecture;
  if (!l) return;
  memorise();
  finFormat();
  clearTimeout(veille); clearTimeout(minuteurBas); clearInterval(l.decompte);
  Natif.arreter();
  libere(l);
  enLecture = null; dormir = 0;
  if (dialogue) dialogue.ferme();
  document.body.classList.remove("video", "commandes"); $("lecteur").hidden = true; $("lecteur").textContent = ""; $("voyant").hidden = true;
  zone = null; setTimeout(synchro, 1500);
  if (ecran.revient) ecran.revient(); else { if (l.avant && l.avant.redessine) l.avant.redessine(); vise(l.avant && l.avant.e && l.avant.e.isConnected ? l.avant : menu); }
}
function zappe(pas) {
  const l = enLecture, r = l.rangs || [], i = r.indexOf(l.t);
  if (r.length < 2 || i < 0) return;
  const t = r[(i + pas + r.length) % r.length];
  if (l.avant && l.avant.objets === r && l.avant.suit) { l.avant.i = r.indexOf(t); l.avant.suit(); }
  direct(t, prefere(t), r);
}
function suivant(pas) {
  const l = enLecture;
  if (!l.e) return false;
  const e = l.episodes[l.episodes.indexOf(l.e) + pas];
  if (e) joue(l.t, e, l.episodes, 0);
  return !!e;
}

/* --- Pause du direct : la chaîne s'écrit sur la télé pendant ce temps --- */
const vuGarde = l => l.garde.etat === "lecture" ? l.garde.moment + Date.now() - l.garde.depuis : l.garde.moment;
async function pauseDirect() {
  const l = enLecture;
  if (l.garde) {
    if (l.garde.etat === "lecture") { l.garde.moment = vuGarde(l); l.garde.etat = "pause"; Natif.arreter(); l.etat = "pause"; return dessineLecteur(true); }
    return liseGarde(l.garde.moment);
  }
  if (l.etat !== "lecture") return;
  if (!R.pause) return avis("La pause du direct est coupée dans les Réglages.");
  let u = l.urls.find(x => /\.ts(\?|$)/.test(x)) || (/^(stalker|jellyfin):/.test(l.urls[0]) ? l.urls[0] : /m3u8/.test(l.urls[0]) ? "" : l.urls[0]);
  if (!u) return avis("Cette chaîne ne peut pas être mise en pause.");
  l.etat = "pause"; l.garde = {etat: "pause", moment: Date.now()};
  dessineLecteur(true);
  try { u = /^(stalker|jellyfin):/.test(u) ? await S.resout(u) : u; } catch (e) { u = ""; }
  if (enLecture !== l || !l.garde) return;
  if (!u || !Natif.garde(u, l.agent)) { l.garde = null; avis("Il n'y a pas assez de place sur la télé pour la pause."); demarre(); }
}
function liseGarde(moment) {
  const l = enLecture, i = JSON.parse(Natif.gardeInfos());
  if (!i.debut) return avis("Un instant, la chaîne n'est pas encore gardée.");
  if (moment >= i.fin - 3000 && l.garde.etat === "lecture") return auDirect();
  l.garde.moment = Math.max(i.debut, Math.min(moment, i.fin - 2000)); l.garde.etat = "ouverture"; l.garde.depuis = Date.now();
  l.tour = -1; l.etat = "ouverture"; dessineLecteur(true);
  Natif.lire(Natif.gardeDepuis(l.garde.moment), "", 0, true);
  clearTimeout(veille); veille = setTimeout(() => { if (enLecture === l && l.etat === "ouverture") rate("lent"); }, 20000);
}
function auDirect() { const l = enLecture; Natif.arreter(); libere(l); l.essai = 0; demarre(); }

/* --- Sous-titres venus d'Internet, dessinés ici --- */
const choisis = () => garde.lit("soustitres", {});
async function sousGardes(l) { const c = l.cle && choisis()[l.cle]; if (!c) return; try { const t = SousTitres.lit(await SousTitres.prend(c.id)); if (enLecture === l) l.sous1 = {lignes: t, decal: c.decal || 0, id: c.id}; } catch (e) { /* sans sous-titres */ } }
function gardeSous(l) { const c = choisis(); c[l.cle] = {id: l.sous1.id, decal: l.sous1.decal}; const k = Object.keys(c); if (k.length > 200) delete c[k[0]]; garde.ecrit("soustitres", c); }
const instant = l => l.place + (l.etat === "lecture" && l.placeQuand ? Math.min(3, (Date.now() - l.placeQuand) / 1000) : 0);
setInterval(() => {
  const l = enLecture;
  if (l && l.sous1) { const t = instant(l) - l.sous1.decal, x = l.sous1.lignes.find(y => y.de <= t && y.a > t), s = $("soustitre"), v = x ? x.nom : ""; if (s.textContent !== v) s.textContent = v; }
  if (l && l.garde && l.bas) avancement();
  if (dormir && Date.now() > dormir) { dormir = 0; if (petit) fermePetit(); else if (l) arrete(); }
}, 200);
const LANGUES1 = [["fr", "Français"], ["en", "Anglais"], ["tr", "Turc"], ["ar", "Arabe"], ["es", "Espagnol"], ["de", "Allemand"], ["it", "Italien"], ["pt-pt,pt-br", "Portugais"]];
async function chercheSous(langue) {
  const l = enLecture; if (!cle("subtitles")) return avis("Il faut une clé OpenSubtitles, à mettre dans Réglages › Mes clés.");
  langue = langue || R.souslangue || langueApp; avis("Recherche des sous-titres…");
  let r; try { let id = l.t.tmdb; if (!id && cle("tmdb")) { const i = await Fiches.info(l.t).catch(() => null); id = i && i.tmdb; } r = await SousTitres.cherche(langue, l.t, l.e, id); } catch (e) { return avis(e.message); }
  if (enLecture !== l) return;
  choix(T("Sous-titres") + "  ·  " + T((LANGUES1.find(x => x[0] === langue) || ["", langue])[1]), [["Autre langue…", () => choix("Langue", LANGUES1.map(x => [x[1], () => chercheSous(x[0])]))]].concat(r.map(x => [x.nom, async () => {
    try { const t = SousTitres.lit(await SousTitres.prend(x.id)); if (!t.length) throw new Error(T("Ce fichier de sous-titres est illisible.")); if (enLecture !== l) return; Natif.piste(-1, "texte"); l.sous1 = {lignes: t, decal: 0, id: x.id}; gardeSous(l); avis("Sous-titres ajoutés"); } catch (e) { avis(e.message); }
  }, x.sourds ? T("malentendants") : x.fois > 999 ? Math.round(x.fois / 1000) + " k" : ""])), r.length ? 1 : 0, r.length ? "" : T("Aucun sous-titre dans cette langue."));
}
function caleSous() {
  const l = enLecture, d = boite(34, 48, 60); d.b.appendChild(el("h2", "", "Caler les sous-titres")); const aide = el("div", "doux petit", "OK sur la phrase au moment où tu l'entends. Gauche ou droite : un quart de seconde."); d.b.appendChild(aide);
  const dit = place(el("div", "doux"), 2.2, 42.8, 28, 2); dit.style.position = "absolute"; d.b.appendChild(dit);
  const montre = () => { dit.textContent = T("Décalage : {0} s", (l.sous1.decal > 0 ? "+" : "") + l.sous1.decal.toFixed(2)); gardeSous(l); };
  const z = new Liste({parent: d.b, x: 2.2, y: 9.8, l: 29.4, h: 32, cl: 29.4, ch: 3.8, espace: .3, dessine(c, x) { c.className += " texte petit"; c.appendChild(el("div", "coupe", duree(x.de) + "   " + x.nom.replace(/\n/g, " "))); }, ok(x) { l.sous1.decal = instant(l) - x.de; montre(); }});
  const b = z.bouge; z.bouge = t => { if (t === "gauche" || t === "droite") { l.sous1.decal += t === "gauche" ? -.25 : .25; montre(); return true; } return b.call(z, t); };
  const t = instant(l) - l.sous1.decal; z.montre(l.sous1.lignes, Math.max(0, l.sous1.lignes.findIndex(x => x.a >= t))); montre(); vise(z);
}

/* --- Voyant --- */
let minuteurVoyant = 0;
function mesure(force) { if (!force && R.voyant === "jamais") return; const x = S && enLecture && !enLecture.video && (S.par ? S.par(srcLue()) : S); Natif.mesure(x && x.s.url || "file:///"); }
function montreVoyant(d) {
  const l = enLecture; if (!l) return;
  const v = $("voyant"), ok = ms => ms < 0 ? ["Ne répond pas", "non"] : [T("Répond en {0} ms", ms), ms < 180 ? "oui" : "moyen"]; v.textContent = ""; v.hidden = false;
  l.coupures = l.coupures.filter(x => Date.now() - x < 120000);
  const c = l.coupures.length, lignes = [["Internet", ...ok(d.internet)]]; if (d.serveur > -2) lignes.push(["Serveur", ...ok(d.serveur)]);
  lignes.push(["Flux", c ? T("{0} coupures en 2 min", c) : l.taille ? image4K({l: l.large || 0, h: l.taille}) : T("En lecture"), c > 2 ? "non" : c ? "moyen" : "oui"]);
  lignes.forEach(x => { const e = el("div", "l"); e.appendChild(el("i", x[2])); e.appendChild(el("b", "", x[0])); e.appendChild(el("span", "doux", x[1])); v.appendChild(e); });
  const mal = d.internet < 0 ? "Internet ne répond pas" : d.serveur === -1 ? "Le serveur de ta source ne répond pas" : c > 2 ? "Le flux est instable" : c ? "Quelques coupures" : "Tout va bien";
  v.appendChild(el("div", "verdict " + (mal === "Tout va bien" ? "oui" : "moyen"), mal));
  clearTimeout(minuteurVoyant); if (R.voyant !== "toujours") minuteurVoyant = setTimeout(() => { v.hidden = true; }, 9000);
}

/* --- La barre du bas : infos, avancement et boutons --- */
const FORMATS = {adapte: "adaptée", etire: "étirée", rempli: "remplie"};
const LANGUES = {fre: "Français", fra: "Français", fr: "Français", eng: "Anglais", en: "Anglais", tur: "Turc", tr: "Turc", ara: "Arabe", ar: "Arabe", spa: "Espagnol", es: "Espagnol", ger: "Allemand", deu: "Allemand", de: "Allemand", ita: "Italien", it: "Italien", por: "Portugais", pt: "Portugais"};
const langue = (x, i) => (T(LANGUES[x.langue] || "") || T("Piste {0}", i + 1)) + (x.choisie ? "  ✓" : "");
function dessineLecteur(forcer) {
  const l = enLecture, L = $("lecteur");
  if (!l) return;
  if (forcer) l.bas = true;
  document.body.classList.toggle("commandes", !!l.bas);
  const garderI = l.zone ? l.zone.i : 0, glisse = !l.live || !!l.garde, surBarre = l.surBarre !== false && glisse;
  L.textContent = ""; l.barre = null; l.zone = null;
  if (l.etat === "ouverture" || l.attente) { const m = el("div"); m.id = "message"; m.appendChild(el("div", "rond")); if (l.etat === "ouverture") m.appendChild(el("h1", "", l.essai ? "Nouvel essai…" : "Ouverture…")); L.appendChild(m); }
  if (l.garde && l.etat === "pause") { const m = el("div"); m.id = "message"; m.appendChild(el("h1", "", "Direct en pause")); m.appendChild(el("div", "doux", "La chaîne continue de s'enregistrer. OK pour reprendre.")); L.appendChild(m); }
  if (l.etat === "erreur" || l.etat === "suite") {
    const m = el("div"), S1 = l.etat === "suite"; m.id = "message"; m.appendChild(el("h1", "", S1 ? T("Épisode suivant dans {0} s", l.reste) : l.live ? "Cette chaîne ne répond pas" : l.replay ? "Ce replay ne répond pas" : "Cette vidéo ne se lit pas"));
    m.appendChild(el("div", "doux", S1 ? l.nom : T("Elle est peut-être coupée, déjà ouverte ailleurs, ou d'un format que la télé ne connaît pas.") + "  (" + l.code + ")")); L.appendChild(m);
    l.zone = boutons(L, S1 ? 29 : 20, 27, S1 ? [["Lire maintenant", () => { clearInterval(l.decompte); suivant(1); }], ["Arrêter", arrete]] : [["Réessayer", () => { l.essai = 0; demarre(); }], ["Ouvrir dans VLC", versVLC], ["Retour", arrete]], 19);
    l.zone.i = Math.min(garderI, 2); l.zone.suit(); zone = null; vise(l.zone);
    return;
  }
  if (!l.bas) { if (!dialogue) zone = RIEN; return; }
  const b = el("div", "bas"); L.appendChild(b);
  const p = l.live && l.programmes && l.programmes[0];
  b.appendChild(el("h1", "coupe", l.nom + (l.sous ? "  ·  " + l.sous : "")));
  l.eti = el("div", "etiquettes"); b.appendChild(l.eti); etiquettes(l);
  if (l.live) b.appendChild(el("div", "doux coupe", p ? p.nom + (l.programmes[1] ? "   ·   " + T("ensuite à {0} : {1}", heure(l.programmes[1].de), l.programmes[1].nom) : "") : l.v.nom));
  const g = el("div", "ligne"); b.appendChild(g);
  if (glisse || p) {
    l.texte = el("div", "", ""); l.barre = el("div", "piste" + (surBarre ? " actif" : "")); l.barre.appendChild(el("i")); l.bout = el("div", "", "");
    g.appendChild(l.texte); g.appendChild(l.barre); g.appendChild(l.bout);
    avancement();
  }
  const liste = [], son = l.pistes.filter(x => x.genre === "son"), txt = l.pistes.filter(x => x.genre === "texte");
  liste.push([l.etat === "pause" ? "Lire" : "Pause", bascule]);
  if (!l.live && l.duree > 120) liste.push(["Aller à…", menuAller]);
  if (l.garde) liste.push(["Revenir au direct", auDirect]);
  if (l.live && !l.garde && p && peutRevoir(l.t, p)) liste.push(["Depuis le début", () => joueReplay(l.t, peutRevoir(l.t, p), p, 0)]);
  if (l.replay) liste.push(["Revenir au direct", () => direct(l.t, l.v, l.rangs)]);
  if (l.live) liste.push([favoris[cleTitre(l.t)] ? "Favori ★" : "Favori ☆", () => { favori(l.t); dessineLecteur(true); }]);
  if (l.live && !l.garde && chaineAvant && chaineAvant.ici === courante) liste.push(["Chaîne d'avant", revientChaine]);
  if (l.live && versions(l.t).length > 1) liste.push([qualite(l.v.nom).nom, () => choix("Qualité", l.t.versions.map(v => [v.nom, () => direct(l.t, v, l.rangs), l.t.versions.some(y => srcDe(y.id) !== srcDe(l.t.versions[0].id)) ? nomSource(srcDe(v.id)) : ""]), l.t.versions.indexOf(l.v))]);
  if (l.e && l.place < 600 && R.intro && !(l.passages || []).some(x => x.g === "intro")) liste.push(["Passer l'intro", passeIntro]);
  if (son.length > 1) liste.push(["Son", () => choix("Langue du son", son.map((x, i) => [langue(x, i), () => { Natif.piste(x.numero, "son"); son.forEach(y => { y.choisie = y === x; }); }]))]);
  liste.push([R.voix ? "Voix claires ✓" : "Voix claires", () => { regleVoix(R.voix ? 0 : 1); dessineLecteur(true); }]);
  if (txt.length || l.cle) liste.push(["Sous-titres", () => menuSous(l, txt)]);
  if (l.e && l.episodes.indexOf(l.e) < l.episodes.length - 1) liste.push(["Épisode suivant", () => suivant(1)]);
  if (l.live && !l.garde) liste.push(["Enregistrer", () => { const n = Date.now() / 1000; choix("Enregistrer", (p ? [[T("Jusqu'à la fin de l'émission ({0})", heure(p.a)), () => enregistre(l.t, p.nom, n, p.a + 300)]] : []).concat([[1800, "30 minutes"], [3600, "1 heure"], [7200, "2 heures"]].map(x => [x[1], () => enregistre(l.t, p ? p.nom : l.nom, n, n + x[0])]))); }]);
  if (l.melange && l.melange.autres.some(x => x.son)) liste.push(["Caler le son", () => regleCalage("son")]);
  liste.push(["Plus…", menuPlus]);
  l.zone = boutons(L, 5, 47, liste, 14.4, 86.6);
  l.zone.i = Math.min(garderI, liste.length - 1); l.zone.suit();
  l.surBarre = surBarre;
  if (!dialogue) { zone = null; if (surBarre) zone = RIEN; else vise(l.zone); }
  clearTimeout(minuteurBas);
  if (l.etat === "lecture") minuteurBas = setTimeout(cacheBas, 5000);
}
function menuSous(l, txt) {
  const x = [["Aucun", () => { Natif.piste(-1, "texte"); if (l.sous1) { l.sous1 = null; $("soustitre").textContent = ""; const c = choisis(); delete c[l.cle]; garde.ecrit("soustitres", c); } }]].concat(txt.map((y, i) => [langue(y, i), () => { l.sous1 = null; $("soustitre").textContent = ""; Natif.piste(y.numero, "texte"); }]));
  if (l.cle && !l.cle.startsWith("video:")) x.push(["Chercher en ligne…", () => chercheSous()]);
  if (l.sous1) x.push(["Caler sur une phrase…", caleSous]);
  choix("Sous-titres", x);
}
function versVLC() { const l = enLecture; if (!l.adresse || l.adresse[0] === "/" || !Natif.vlc(l.adresse, l.nom, l.live ? 0 : l.place)) avis("Installe VLC depuis le Play Store de la télé."); }
function menuPlus() {
  const l = enLecture;
  choix(l.nom, [["Image", () => { const k = Object.keys(FORMATS); l.format = k[(k.indexOf(l.format) + 1) % k.length]; Natif.image(l.format); }, T(FORMATS[l.format])], ["Arrêt automatique", () => choix("Arrêt automatique", [0, 30, 60, 90, 120].map(m => [m ? T("Dans {0} minutes", m) : "Désactivé", () => { dormir = m ? Date.now() + m * 60000 : 0; }])), dormir ? heure(dormir / 1000) : ""],
    ["Voix claires", () => choix("Voix claires", VOIX.map(x => [x[1], () => { regleVoix(x[0]); if (enLecture === l) dessineLecteur(true); }]), R.voix), T(VOIX[R.voix][1])],
    ["Voyant de connexion", () => { if ($("voyant").hidden) mesure(true); else $("voyant").hidden = true; }]].concat(l.live ? [["Programmes de la chaîne", () => carteChaine(l.t)], ["Multi-écran", () => ouvreMulti(l.t, l.rangs)]] : []).concat([["Infos techniques", () => choix("Infos techniques", [["Fermer", () => {}]], 0, Natif.faits())]]).concat(l.video ? [] : [["Ouvrir dans VLC", versVLC]]).concat(l.melange && l.melange.autres.some(x => x.texte) ? [["Caler les sous-titres", () => regleCalage("texte")]] : []).concat([["Arrêter la lecture", arrete]]));
}
const VOIX = [[0, "Désactivé"], [1, "Normal"], [2, "Fort"]];
function regleVoix(n) { R.voix = n; garde.ecrit("reglages", R); Natif.voix(n); }
/* Ce qui est vraiment lu : image, HDR et son. */
const SONS = {"audio/eac3-joc": "Dolby Atmos", "audio/eac3": "Dolby Digital Plus", "audio/ac3": "Dolby Digital", "audio/true-hd": "Dolby TrueHD", "audio/vnd.dts": "DTS", "audio/vnd.dts.hd": "DTS-HD"};
function etiquettes(l) {
  if (!l.eti) return;
  const f = l.lu || {}, c = l.codecs || {}; l.eti.textContent = "";
  [image4K({l: l.large || 0, h: l.taille || 0}), c.image === "video/dolby-vision" ? "Dolby Vision" : f.hdr || "", f.atmos ? "Dolby Atmos" : SONS[c.son] || ""].forEach(x => { if (x) l.eti.appendChild(el("span", "", x)); });
}
function examine(l) {
  if (l.lu !== undefined || l.garde) return;
  const x = l.live || l.replay ? null : (l.e || l.t), k = x && x.urls && x.urls[0]; l.lu = (k && formats[k]) || null;
  if (l.lu || !l.adresse || !(l.video || R.langues && S && (compteDe(l.live || l.replay ? l.v : l.e || l.t) || {}).connexions >= 2 && !videos.some(v => v.etat === "actif"))) return etiquettes(l);
  formatEnCours = {id: ++numeroFormat, cle: l.live ? "" : k || l.adresse, fini(d) { if (enLecture === l) { l.lu = d; etiquettes(l); } }};
  Natif.format(numeroFormat, l.adresse, l.agent);
}
function cacheBas() { const l = enLecture; if (l && l.etat === "lecture" && !dialogue) { l.bas = false; dessineLecteur(); } else if (dialogue) minuteurBas = setTimeout(cacheBas, 3000); }
function avancement() {
  const l = enLecture;
  if (!l || !l.barre || !l.bas) return;
  let p = 0;
  if (l.garde) {
    const i = JSON.parse(Natif.gardeInfos()), v = l.garde.vise || vuGarde(l), n = i.fin || Date.now(), d = i.debut || l.garde.moment;
    p = n > d ? 100 * (v - d) / (n - d) : 0; l.texte.textContent = "− " + duree((n - v) / 1000); l.bout.textContent = T("Direct");
  } else if (l.live) { const x = l.programmes[0]; if (!x) return; p = avance(x); l.texte.textContent = heure(x.de); l.bout.textContent = heure(x.a); }
  else { p = l.duree ? 100 * l.place / l.duree : 0; l.texte.textContent = duree(l.place); l.bout.textContent = l.duree ? duree(l.duree) : ""; }
  p = Math.max(0, Math.min(100, p));
  l.barre.firstChild.style.width = p + "%"; l.barre.style.setProperty("--p", p + "%");
}
function bascule() { const l = enLecture; if (l.live) return pauseDirect(); if (l.etat === "lecture") Natif.pause(true); else if (l.etat === "pause") Natif.pause(false); }
let appuiTenu = false;                           // la télécommande répète une touche restée enfoncée
let minuteurSaut = 0, minuteurDit = 0;
function montreSaut(sens, s, vers) {
  const e = boiteNumero(); e.textContent = ""; e.appendChild(el("b", "", (sens > 0 ? "+ " : "− ") + (s >= 60 ? Math.floor(s / 60) + " min" + (s % 60 ? " " + s % 60 : "") : s + " s")));
  if (vers !== undefined) e.appendChild(el("span", "", duree(vers))); e.hidden = false;
  clearTimeout(minuteurDit); minuteurDit = setTimeout(() => { if (!chiffres) e.hidden = true; }, 900);
}
/* « Aller à… » : tout le film sur une page, tous les 1, 2, 5, 10… minutes, pour y aller en un seul saut. */
const moment = s => { const m = Math.round(s / 60), h = Math.floor(m / 60); return !m ? T("Début") : h ? h + " h" + (m % 60 ? " " + String(m % 60).padStart(2, "0") : "") : m + " min"; };
function vaA(l, v) {
  if (enLecture !== l || l.live || !l.duree) return;
  clearTimeout(minuteurSaut); l.vise = Math.max(0, Math.min(l.duree - 30, v)); l.dernier = 0; envoieSaut(l, true); dessineLecteur(true);
}
function menuAller() {
  const l = enLecture; if (!l || l.live || !l.duree) return;
  const pas = 60 * ([1, 2, 5, 10, 15, 30].find(m => l.duree / (m * 60) <= 24) || 60), t = [];
  for (let s = 0; s < l.duree - 30; s += pas) t.push(s);
  const n = Math.min(6, Math.ceil(t.length / 6)), d = boite(64, 12.4 + n * 5);
  d.b.appendChild(el("h2", "coupe", "Aller à…"));
  d.b.appendChild(el("div", "doux", T("Tu es à {0} sur {1}", duree(l.place), duree(l.duree))));
  const z = new Liste({parent: d.b, x: 2.2, y: 9, l: 59.6, h: n * 5, cl: 59.6 / 6, ch: 5, colonnes: 6, espace: .8,
    dessine(c, s) { c.className += " bouton"; c.textContent = moment(s); }, ok(s) { d.ferme(); vaA(l, s); }});
  z.montre(t, Math.max(0, Math.min(t.length - 1, Math.round(l.place / pas)))); vise(z);
}
function envoieSaut(l, direct1) {
  const v = l.vise; if (!direct1) apprendIntro(l, v); l.place = v; l.vise = undefined; l.sourd = Date.now() + 1500; l.placeQuand = 0;
  if (l.replay) joueReplay(l.replay.t, l.replay.v, l.replay.p, v); else Natif.aller(v);
  avancement();
}
function saute(sens) {
  const l = enLecture;
  if (l.live && !l.garde) { if (sens < 0) avis("Mets d'abord le direct en pause pour pouvoir revenir en arrière."); return; }
  if (l.etat === "ouverture" && !l.replay) return;
  /* Un appui : 10 s. Deux : 30 s en tout. Ensuite, 30 s de plus à chaque fois. La vidéo ne bouge qu'à la fin.
     Touche tenue : la télécommande répète 20 fois par seconde ; on avance quatre fois par seconde, doucement au début.
     « l.base » est le début d'un replay : ne pas s'en servir ici. */
  const ici = Date.now(), tenu = appuiTenu, suite1 = ici - (l.dernier || 0) < 600 && l.sens === sens, fort = Math.max(R.sautDeux, R.sautUn);
  l.dernier = ici; l.sens = sens;
  if (!suite1) { l.elan = 0; l.saut = 0; l.tenuDe = 0; l.depart = l.garde ? l.garde.vise || vuGarde(l) : l.vise === undefined ? l.place : l.vise; }
  if (!tenu) { l.elan++; l.tenuDe = 0; l.saut = l.elan === 1 ? R.sautUn : l.elan === 2 ? fort : l.saut + fort; l.pasQuand = ici; }
  else if (!suite1 || ici - l.pasQuand >= 250) { l.tenuDe = l.tenuDe || ici; l.elan = Math.max(l.elan, 2); l.saut += ici - l.tenuDe < 3000 ? R.sautUn : ici - l.tenuDe < 6000 ? fort : Math.max(fort, 60); l.pasQuand = ici; }
  const pas = sens * l.saut;
  clearTimeout(minuteurSaut);
  if (l.garde) {
    const i = JSON.parse(Natif.gardeInfos()); l.garde.vise = Math.max(i.debut, Math.min(i.fin, l.depart + pas * 1000)); montreSaut(sens, l.saut);
    minuteurSaut = setTimeout(() => { if (enLecture !== l || !l.garde) return; const v = l.garde.vise; l.garde.vise = 0; if (v >= i.fin - 3000) auDirect(); else if (l.garde.etat === "pause") { l.garde.moment = v; avancement(); } else liseGarde(v); }, 600);
  } else {
    /* En avançant, on s'arrête 30 s avant la fin : la fin ne doit pas arriver par surprise. */
    const bout = l.duree ? l.duree - (l.depart < l.duree - 30 ? 30 : 5) : 1e6;
    l.vise = Math.max(0, Math.min(Math.max(bout, 0), l.depart + pas)); l.place = l.vise; montreSaut(sens, l.saut, l.vise);
    minuteurSaut = setTimeout(() => { if (enLecture === l && l.vise !== undefined) envoieSaut(l); }, l.replay ? 900 : 450);
  }
  if (!l.bas) dessineLecteur(true); else { avancement(); clearTimeout(minuteurBas); minuteurBas = setTimeout(cacheBas, 5000); }
}
function toucheLecteur(t) {
  const l = enLecture;
  if (t === "stop") return arrete();
  if (t === "chaine+" || t === "chaine-") return l.live ? zappe(t === "chaine+" ? -1 : 1) : suivant(t === "chaine+" ? -1 : 1);
  if (t === "suivant") return l.live ? zappe(1) : suivant(1);
  if (l.etat === "erreur" || l.etat === "suite") { if (t === "retour") return arrete(); if (t === "ok") return zone.ok(zone.objet); if (l.live && (t === "haut" || t === "bas")) return zappe(t === "haut" ? -1 : 1); zone.bouge(t); return; }
  if (t === "avance" || t === "recule") return saute(t === "avance" ? 1 : -1);
  if (t === "pause" || t === "lire" && l.etat === "pause" || t === "arreter" && l.etat === "lecture") return bascule();
  if (t === "long" && l.live && !l.garde) return revientChaine();
  if (t === "menu") return menuPlus();
  if (t === "retour") { if (l.bas && l.etat === "lecture") { l.bas = false; return dessineLecteur(); } return peutReduire(l) ? reduit() : arrete(); }
  const glisse = !l.live || !!l.garde;
  if (!l.bas) {
    if (t === "ok" && !$("passe").hidden) return passeIntro();
    if (l.live && !l.garde && (t === "haut" || t === "bas")) return zappe(t === "haut" ? -1 : 1);
    l.surBarre = glisse;
    if (glisse && (t === "gauche" || t === "droite")) return saute(t === "gauche" ? -1 : 1);
    if (glisse && t === "ok") return bascule();
    return dessineLecteur(true);
  }
  clearTimeout(minuteurBas); minuteurBas = setTimeout(cacheBas, 5000);
  if (l.surBarre && glisse) {
    if (t === "gauche" || t === "droite") return saute(t === "gauche" ? -1 : 1);
    if (t === "ok") return bascule();
    if (t === "bas") { l.surBarre = false; return dessineLecteur(true); }
    if (t === "haut") return menuAller();
    return;
  }
  if (t === "ok" && zone.ok) return zone.ok(zone.objet);
  if (t === "haut" && glisse) { l.surBarre = true; return dessineLecteur(true); }
  if (l.live && (t === "haut" || t === "bas")) return zappe(t === "haut" ? -1 : 1);
  if (zone.bouge) zone.bouge(t);
}
function evenementLecteur(nom, d) {
  const l = enLecture;
  if (!l) return petit ? petitRecu(nom, d) : undefined;
  if (nom === "ouverture") { l.tour = d.tour; return; }
  if (d.tour === l.tour && nom === "pistes") { l.pistes = d.pistes; choisitVoulue(l); return; }
  if (d.tour === l.tour && (nom === "sansimage" || nom === "sansson")) { avis(T(nom === "sansimage" ? "Ta télé ne sait pas afficher cette image ({0}). Essaie une autre qualité, ou VLC." : "Aucun son lisible dans cette vidéo ({0}). Essaie une autre langue, ou VLC.", d.format)); return; }
  if (nom === "sansvoix") { regleVoix(0); return avis("Cette télé ne permet pas ce réglage du son."); }
  if (d.tour !== l.tour) return;                 // vient d'une vidéo déjà quittée
  if (nom === "lecture") {
    clearTimeout(veille);
    if (d.duree !== undefined) { if (!l.replay) l.duree = d.duree; l.pistes = d.pistes || []; }
    const debut = l.etat === "ouverture";
    l.etat = "lecture"; l.attente = false; choisitVoulue(l);
    if (debut && !l.passages) chargePassages(l);
    if (l.enLigne) { l.enLigne = false; chercheSous(); }
    if (l.garde) { l.garde.etat = "lecture"; l.garde.depuis = Date.now(); }
    if (debut) { l.quand = Date.now(); if (R.voyant !== "jamais" && !l.mesure) { l.mesure = true; mesure(); } setTimeout(() => { if (enLecture === l && l.etat === "lecture") examine(l); }, 2500); }
    dessineLecteur(debut);
  } else if (nom === "pause") { l.etat = "pause"; memorise(); dessineLecteur(true); }
  else if (nom === "attente") { if (l.attente !== d.oui) { l.attente = d.oui; if (d.oui && Date.now() - (l.quand || Date.now()) > 8000 && Date.now() > (l.sourd || 0) + 4000) { l.coupures.push(Date.now()); if (l.coupures.length === 2) mesure(); } dessineLecteur(); } }
  else if (nom === "taille") { l.taille = d.h; l.large = d.l; etiquettes(l); }
  else if (nom === "codecs") { l.codecs = d; etiquettes(l); }
  else if (nom === "texte") { if (!l.sous1) $("soustitre").textContent = d.texte; }
  else if (nom === "temps") {
    if (l.vise === undefined && Date.now() > (l.sourd || 0) && !l.live) { l.place = (l.base || 0) + d.place; l.placeQuand = Date.now(); }
    if (Date.now() - (l.quand || 0) > 20000) { if (l.live) l.essai = 0; l.vusEssais = 0; }      // tient bien : une coupure aura de nouveau tous ses essais
    if (l.live && l.programmes && l.programmes[0] && l.programmes[0].a * 1000 < Date.now()) { l.programmes.shift(); if (l.bas) dessineLecteur(); }
    if (Date.now() - (l.garde1 || 0) > 15000) { l.garde1 = Date.now(); memorise(); }
    if (l.e || (l.passages || []).length) guetteIntro(l);
    avancement();
  } else if (nom === "erreur") {
    if (l.replay && l.place > l.base + 10 && (l.vusEssais || 0) < 3) { l.vusEssais = (l.vusEssais || 0) + 1; return joueReplay(l.replay.t, l.replay.v, l.replay.p, l.place); }
    rate(d.code);
  } else if (nom === "fin") {
    if (l.live) return l.garde ? auDirect() : rate("coupure");
    if (l.replay) { if (l.place < Math.min(l.duree, Date.now() / 1000 - l.replay.p.de) - 120 && (l.vusEssais || 0) < 3) { l.vusEssais = (l.vusEssais || 0) + 1; return joueReplay(l.replay.t, l.replay.v, l.replay.p, l.place); } return arrete(); }
    if (l.duree && l.place < l.duree * .9 - 30 && !l.video) return rate("coupure");
    if (l.duree) l.place = l.duree;
    memorise();
    if (!l.e || !R.enchaine || l.episodes.indexOf(l.e) >= l.episodes.length - 1) return arrete();
    if (!R.compte) return suivant(1);
    l.etat = "suite"; l.reste = R.compte; dessineLecteur();
    l.decompte = setInterval(() => { if (enLecture !== l) return clearInterval(l.decompte); if (--l.reste <= 0) { clearInterval(l.decompte); suivant(1); } else dessineLecteur(); }, 1000);
  }
}
