"use strict";
/* Guide, sport, enregistrements. */
const heure = s => { const d = new Date(s * 1000); return langueApp === "fr" ? d.getHours() + "h" + ("0" + d.getMinutes()).slice(-2) : ("0" + d.getHours()).slice(-2) + ":" + ("0" + d.getMinutes()).slice(-2); };
const avance = p => Math.max(0, Math.min(100, 100 * (Date.now() / 1000 - p.de) / (p.a - p.de)));
const duree = s => { s = Math.max(0, Math.floor(s)); const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60; return (h ? h + ":" + ("0" + m).slice(-2) : m) + ":" + ("0" + s % 60).slice(-2); };
const jourDe = s => { const d = new Date(s * 1000), n = Math.round((new Date(d.getFullYear(), d.getMonth(), d.getDate()) - new Date(new Date().getFullYear(), new Date().getMonth(), new Date().getDate())) / 864e5); return n === 0 ? T("Aujourd'hui") : n === 1 ? T("Demain") : n === -1 ? T("Hier") : d.toLocaleDateString(CODES[langueApp], {weekday: "long", day: "numeric", month: "long"}); };

/* --- Données du guide --- */
const guides = new Map();
let guideEnCours = false;
async function questionUne(quoi, q, src) { const t = await (await fetch("/guide/" + quoi + "?" + params(Object.assign({s: src}, q)))).text(); if (t.slice(0, 3) !== "OK\n") throw new Error(t.slice(4)); return JSON.parse(t.slice(3)); }
/* Chaque source a son guide. Leurs réponses sont réunies, avec les numéros du mélange. */
async function questionGuide(quoi, q) {
  const autres = S && S.autres ? Array.from(S.autres.keys()) : []; if (!autres.length) return questionUne(quoi, q, courante);
  const r = quoi === "cherche" ? {lignes: [], chaines: {}} : {}; let bon = false, err = null;
  await Promise.all([courante].concat(autres).map(async src => {
    let q1 = q; if (q.c) { const l = q.c.split(",").filter(i => srcDe(i) === src); if (!l.length) return; q1 = Object.assign({}, q, {c: l.map(nu).join(",")}); }
    let x; try { x = await questionUne(quoi, q1, src); bon = true; } catch (e) { err = e; return; }
    const p = src === courante ? "" : src + "~";
    if (quoi !== "cherche") Object.keys(x).forEach(k => { r[p + k] = x[k]; });
    else { x.lignes.forEach(l => { l[0] = p + l[0]; r.lignes.push(l); }); Object.keys(x.chaines).forEach(k => { r.chaines[p + k] = x.chaines[k].map(i => p + i); }); }
  }));
  if (!bon && err) throw err; if (r.lignes) r.lignes.sort((a, b) => a[1] - b[1]); return r;
}
async function majGuide(force) {
  rafraichitAir();
  if (guideEnCours || !S) return;
  const l = [courante].concat(S.autres ? Array.from(S.autres.keys()) : []);
  fileGuide = l.filter(c => force || R.maj !== "jamais" && Date.now() - garde.lit("guideQuand:" + c, 0) >= (R.maj === "lancement" ? 6e5 : 72e6)); guideForce = !!force;
  if (fileGuide.length && force) avis("Mise à jour du guide… Cela peut prendre quelques minutes.");
  suiteGuide();
}
let fileGuide = [];
async function suiteGuide() {                    // une source après l'autre
  const c = fileGuide.shift(), s1 = S && c && (S.par ? S.par(c) : c === courante ? S : null); if (!c || guideEnCours) return; if (!s1) return suiteGuide();
  const pays = R.secours === "auto" ? {fr: "FR", en: "GB", tr: "TR"}[langueApp] : R.secours;
  const secours = pays ? ["https://epgshare01.online/epgshare01/epg_ripper_" + ({GB: "UK1", US: "US2", CA: "CA2"}[pays] || pays + "1") + ".xml.gz", "https://epg.pw/xmltv/epg_" + pays + ".xml.gz", "https://iptv-epg.org/files/epg-" + pays.toLowerCase() + ".xml"] : [];
  let l; try { l = (await tout("tv")).filter(x => srcDe(x.id) === c); } catch (e) { return; }
  if (guideEnCours || !sources.some(x => x.id === c && x.active)) return;
  const g = {}; (await groupes("tv")).forEach(x => { g[x.id] = x.reel || x.nom; });
  const own = R.lienGuide ? [R.lienGuide] : s1.adressesGuide();
  if (!l.length || !own.length && !secours.length) return suiteGuide();
  guideEnCours = true;
  Natif.guide(c, JSON.stringify(own), JSON.stringify(secours), JSON.stringify(l.map(x => [nu(x.id), x.epg || "", x.nom, g[x.groupe] || ""])));
}
let guideForce = false; const guideVide = new Set();       // plus rien d'enregistré : on n'attend pas demain pour le reprendre
function guideRecu(d) {
  guideEnCours = false;
  if (d.total > 0) garde.ecrit("guideQuand:" + d.source, Date.now());
  if (fileGuide.length) setTimeout(suiteGuide, 500);
  if (d.source !== courante && !(S && S.par && S.par(d.source))) return;
  guides.clear(); rencontres = null;
  if (guideForce && !fileGuide.length) avis(d.total > 0 ? "Guide à jour" : d.erreur);
  setTimeout(suitRegles, 4000);
  rafraichitAir().then(() => { if (!enLecture && !dialogue && (ecran.nom === "guide" || ecran.nom === "sport" && !ecran.occupe)) va(ecran.nom); });
}
async function rafraichitAir() {
  const c = courante;
  try { const a = await questionGuide("maintenant", {a: Math.floor(Date.now() / 1000) - R.decalage * 60}); if (c === courante) { if (!Object.keys(a).length && !guideEnCours && !guideVide.has(c) && garde.lit("guideQuand:" + c, 0)) { guideVide.add(c); garde.ecrit("guideQuand:" + c, 0); libre(8000).then(() => majGuide(false)); } air = a; if (ecran && ecran.rafraichit && !enLecture) ecran.rafraichit(); } } catch (e) { /* pas encore de guide */ }
}
setInterval(() => { if (S && !document.hidden) rafraichitAir(); }, 60000);
const decale = l => l.map(p => Object.assign({}, p, {de: p.de + R.decalage * 60, a: p.a + R.decalage * 60}));
async function programmes(t) {
  const v = versions(t), k = courante + ":" + t.id, connu = guides.get(k), maintenant = Date.now() / 1000;
  if (connu && Date.now() - connu.quand < 6e5) return connu.p;
  let p = [];
  try {
    const r = await questionGuide("chaines", {c: v.map(x => x.id).join(","), a: Math.floor(maintenant - 4 * 86400), b: Math.floor(maintenant + 3 * 86400)});
    p = decale(v.map(x => r[x.id] || []).sort((a, b) => b.length - a.length)[0] || []);
  } catch (e) { /* on demande à la source */ }
  if (!p.some(x => x.a > maintenant)) try { for (const x of v.slice(0, 2)) { const q = decale(await S.guide(x)); if (q.length) { p = p.concat(q); break; } } } catch (e) { return p; }
  if (guides.size > 300) guides.clear();
  guides.set(k, {quand: Date.now(), p});
  return p;
}
async function chercheEmissions(voulu) {
  const {par} = await lignesTV(), n = Math.floor(Date.now() / 1000), sur = voulu.map(m => m.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const r = await questionGuide("cherche", {a: n - 3 * 3600, b: n + 3 * 86400, mots: sur.map(m => "(?=.*" + m + ")").join("")}), l = [], vus = new Set();
  r.lignes.forEach(([epg, de, a, nom, texte]) => {
    const c = Array.from(new Set((r.chaines[epg] || []).map(i => par.get(i)).filter(Boolean))), k = nom + de;
    if (!c.length || a < n || vus.has(k)) return;
    vus.add(k);
    const e = {de: de + R.decalage * 60, a: a + R.decalage * 60, nom, resume: texte};
    l.push({genre: "rencontre", emission: true, nom, de: e.de, a: e.a, competition: c[0].nom, chaines: c.map(x => ({c: x, e}))});
  });
  return l.slice(0, 60);
}

/* --- Une émission : regarder, revoir ou enregistrer --- */
function peutRevoir(t, p) { const n = Date.now() / 1000; return versions(t).find(v => v.archive && p.de < n && p.de > n - v.archive * 86400 && S.replay(v, p.de, p.a)); }
function carte(t, p) {
  const n = Date.now() / 1000, l = [], v = peutRevoir(t, p);
  if (p.de <= n && p.a > n) l.push(["Regarder", () => regarde(t)]);
  if (v) l.push([p.a > n ? "Revoir depuis le début" : "Revoir", () => joueReplay(t, v, p, 0)]);
  if (p.a > n) l.push([p.de > n ? "Programmer l'enregistrement" : "Enregistrer jusqu'à la fin", () => enregistre(t, p.nom, p.de - 60, p.a + 300)]);
  if (p.a > n) { const r = regleDe(t, p); l.push(r ? ["Ne plus enregistrer à chaque fois", () => oublieRegle(r)] : ["Enregistrer à chaque diffusion", () => chaqueFois(t, p)]); }
  if (p.de > n) l.push([aRappel(t, p) ? "Ne plus me prévenir" : "Me prévenir", () => rappelle(t, p)]);
  if (p.de > n) l.push(["Regarder la chaîne maintenant", () => regarde(t)]);
  l.push(["Fermer", () => {}]);
  choix(p.nom, l, 0, t.nom + "  ·  " + jourDe(p.de) + ", " + heure(p.de) + " – " + heure(p.a) + (p.resume ? ".  " + p.resume.replace(/\s+/g, " ").slice(0, 330) : ""));
}
async function carteChaine(t) {
  const p = (await programmes(t)).filter(x => x.a > Date.now() / 1000 - 86400 * 3), n = Date.now() / 1000;
  if (!p.length) return avis("Pas de programme connu.");
  choix(t.nom, p.map(x => [jourDe(x.de).slice(0, 14) + "  " + heure(x.de) + "   " + x.nom, () => carte(t, x), x.de <= n && x.a > n ? T("En ce moment") : ""]), Math.max(0, p.findIndex(x => x.a > n)));
}

/* --- Grille du guide --- */
const CAT_GUIDE = {};
async function ecranGuide(mien) {
  const attente = message(guideEnCours ? "Chargement du guide… Cela peut prendre quelques minutes." : "Chargement…");
  let g, lignes; try { g = await groupes("tv"); lignes = (await lignesTV()).liste; } catch (e) { attente.textContent = e.message; return; }
  if (!encore(mien)) return;
  if (!guideEnCours) attente.remove(); else attente.style.top = "50.2rem";
  const cats = [{id: "favoris", nom: T("Favoris")}, {id: "tout", nom: T("Toutes les chaînes")}].concat(g), cat = CAT_GUIDE[courante] || (mesFavoris("tv").length ? "favoris" : (g[0] || {id: "tout"}).id);
  const l = cat === "favoris" ? mesFavoris("tv") : cat === "tout" ? lignes : lignes.filter(t => dansGroupe(t, cat));
  const LARGE = 65.5, HEURE = 24, H = 4.8, N = 8, demi = x => Math.floor(x / 1800) * 1800;
  let i = 0, haut = 0, t0 = demi(Date.now() / 1000), moment = Date.now() / 1000, donnees = new Map(), minuteur = 0; const demandes = new Set(), nomTitre = x => /^\W*#{2,}/.test(x);
  const cadre = place(el("div", "grille"), 0, 10.4, 80, H * N + 2.6); $("ecran").appendChild(cadre);
  const tete = boutons($("ecran"), 0, 4.8, [[(cats.find(c => c.id === cat) || cats[0]).nom.slice(0, 15) + "  ▾", () => choix("Catégorie", cats.map(c => [c.nom, () => { CAT_GUIDE[courante] = c.id; va("guide"); }]), cats.findIndex(c => c.id === cat))],
    ["Maintenant", () => saut(Date.now() / 1000)], ["Ce soir", () => { const d = new Date(); d.setHours(20, 45, 0, 0); saut(d / 1000); }], ["− 1 jour", () => saut(moment - 86400)], ["+ 1 jour", () => saut(moment + 86400)]], 15.8, 80);
  const saut = m => { const n = Date.now() / 1000; moment = Math.max(n - 4 * 86400, Math.min(n + 3.5 * 86400, m)); t0 = demi(moment); donnees = new Map(); dessine(); vise(grille); };
  const de = t => (donnees.get(t.id) || []), courant = () => de(l[i]).find(p => p.de <= moment && p.a > moment);
  const grille = {e: cadre, objets: l, get objet() { return l[i]; }, actif(o) { cadre.classList.toggle("actif", o); }, ok() { const p = courant(); if (p) carte(l[i], p); else regarde(l[i], l); }, long() { menuChaine(l[i], () => {}); },
    bouge(t) {
      const page = t === "chaine-" ? N - 1 : t === "chaine+" ? 1 - N : 0;
      if (t === "haut" || t === "bas" || page) { const j = Math.max(0, Math.min(l.length - 1, i + (page || (t === "bas" ? 1 : -1)))); if (j === i) return t === "bas"; i = j; }
      else {
        const p = courant(), fin = t0 + LARGE / HEURE * 3600;
        if (t === "droite") { moment = p ? p.a + 1 : Math.min(...de(l[i]).filter(x => x.de > moment).map(x => x.de + 1), moment + 1800); if (moment >= fin - 900) { t0 = demi(moment) - 1800; } }
        else { const n = Date.now() / 1000; if (moment < n - 4 * 86400) return true; moment = (p ? p.de : moment - 1800) - 1; const q = courant(); if (q) moment = Math.max(q.de, Math.min(moment, t0 > q.de && q.a > t0 + 60 ? t0 : q.de)) + 1; if (moment < t0) t0 = demi(moment); }
      }
      dessine();
      return true;
    }};
  function dessine() {
    haut = Math.max(0, Math.min(haut, i), i - N + 1); if (i < haut) haut = i;
    cadre.textContent = "";
    const X = s => 14.5 + (s - t0) / 3600 * HEURE, fin = t0 + LARGE / HEURE * 3600, n = Date.now() / 1000, notes = rappels(), prevus = videos.filter(v => v.etat === "prevu" || v.etat === "actif");
    cadre.appendChild(place(el("div", "jour doux", jourDe(t0).replace(/^./, c => c.toUpperCase())), 0, 0, 14, 2));
    for (let s = t0; s < fin - 600; s += 1800) cadre.appendChild(place(el("div", "doux", heure(s)), X(s), 0, 8, 2));
    l.slice(haut, haut + N).forEach((t, k) => {
      const y = 2.6 + k * H, c = place(el("div", "ligneguide" + (haut + k === i ? " choisi" : "")), 0, y, 14, H - .4); c.appendChild(logo(t)); c.appendChild(el("div", "coupe", t.nom)); cadre.appendChild(c);
      const p = de(t).filter(x => x.a > t0 && x.de < fin);
      if (!p.length) cadre.appendChild(place(el("div", "case vide1" + (haut + k === i ? " choisi" : ""), donnees.has(t.id) ? "Pas de programme" : "Chargement…"), 14.5, y, LARGE - .3, H - .4));
      p.forEach(x => {
        const a = Math.max(t0, x.de), b = Math.min(fin, x.a), e = place(el("div", "case prog1" + (haut + k === i && x.de <= moment && x.a > moment ? " choisi" : "") + (x.a < n ? " passe" : x.de <= n ? " direct1" : "")), X(a), y, Math.max(.6, (b - a) / 3600 * HEURE - .3), H - .4);
        e.appendChild(el("div", "coupe", x.nom)); e.appendChild(el("div", "coupe doux petit", heure(x.de) + (prevus.some(v => v.chaine && Math.abs(v.de + 60 - x.de) < 90 && versions(t).some(y => y.id === v.chaine)) ? "  ·  ● " + T("Enr.") : "") + (notes.some(memeEmission(t, x)) ? "  ·  " + T("Rappel") : ""))); e.onclick = () => { i = haut + k; moment = Math.max(x.de, t0) + 1; vise(grille); dessine(); carte(t, x); };
        cadre.appendChild(e);
      });
    });
    if (n > t0 && n < fin) cadre.appendChild(place(el("div", "trait"), X(n), 2.4, .15, H * N));
    clearTimeout(minuteur);
    minuteur = setTimeout(async () => {
      const d = donnees, ici = l.slice(haut, haut + N), prend = async lot => {
        const manque = lot.filter(t => !d.has(t.id)); if (!manque.length) return true;
        const ids = [].concat(...manque.map(t => versions(t).map(v => v.id)));
        let r = {}; try { r = await questionGuide("chaines", {c: ids.join(","), a: Math.floor(moment - 43200), b: Math.floor(moment + 43200)}); } catch (e) { /* lignes vides */ }
        if (!encore(mien) || d !== donnees) return false;
        manque.forEach(t => d.set(t.id, decale(versions(t).map(v => r[v.id] || []).sort((a, b) => b.length - a.length)[0] || [])));
        dessine(); return true;
      };
      if (!await prend(ici)) return;                        // d'abord ce qui se voit, puis les lignes voisines
      if (!await prend(l.slice(Math.max(0, haut - 2), haut + N + 4))) return;
      /* Le guide enregistré ne dit rien d'une chaîne : on demande à la source ce qui passe en ce moment. */
      const n = Date.now() / 1000; if (Math.abs(moment - n) > 3 * 3600) return;
      for (const t of ici) {
        if (demandes.has(t.id) || de(t).some(p => p.a > n) || nomTitre(t.nom)) continue; demandes.add(t.id);
        const p = await programmes(t).catch(() => []); if (!encore(mien) || d !== donnees) return;
        if (p.length) { d.set(t.id, p); dessine(); }
      }
    }, 120);
  }
  // Un long défilement dans le temps recharge les programmes autour de la nouvelle heure.
  let charge0 = moment; const b0 = grille.bouge; grille.bouge = t => { const r = b0(t); if (Math.abs(moment - charge0) > 6 * 3600) { charge0 = moment; donnees = new Map(); dessine(); } return r; };
  ecran.touche = t => zone === tete && t === "bas" ? vise(grille) || true : zone === grille && t === "haut" ? vise(tete) : false;
  if (!l.length) { message("Tes chaînes favorites s'afficheront ici.", 0, 11); return vise(tete); }
  dessine();
  vise(grille);
}

/* --- Sport --- */
let rencontres = null;
function lesRencontres() {
  if (rencontres) return rencontres;
  rencontres = (async () => {
    const {par, liste} = await lignesTV(), n = Math.floor(Date.now() / 1000), g = await questionGuide("cherche", {a: n - 6 * 3600, b: n + 3 * 86400, mots: Sport.TOUT, chaine: MOTS.CHAINE}).catch(() => null);
    const vus = g ? Sport.trouve(g, par).map(x => Object.assign(x, {de: x.de + R.decalage * 60, a: x.a + R.decalage * 60})) : [];
    return Sport.dedies(vus, liste, c => nomsGroupes["tv" + c.groupe] || c.groupe);         // les soirées PPV n'ont souvent pas de guide
  })().catch(e => { rencontres = null; throw e; });
  rencontres.quand = Date.now(); return rencontres;
}
const quandMatch = x => !x.aFixer ? jourDe(x.debut) + ", " + heure(x.debut) : T([0, 6].indexOf(new Date(x.debut * 1000).getDay()) >= 0 ? "Week-end du {0}, jour et heure à confirmer" : "Le {0}, à confirmer", new Date(x.debut * 1000).toLocaleDateString(CODES[langueApp]));
/* Le guide TV connaît le vrai jour et la vraie heure d'un match du calendrier seul. */
function relieMatchs(l, r) { l.forEach(x => { x.tv = r.find(y => Sport.estMatch(y, x)); if (x.simple && x.tv) { x.debut = x.tv.de; x.aFixer = false; x.etat = "avenir"; } }); return l; }
/* Ce qu'on sait de l'heure : sûre, seulement annoncée par le nom de la chaîne, ou rien. */
const quandRencontre = (x, court) => x.general ? T("Leur nom ne dit pas ce qui passe") : x.de ? court ? jourDe(x.de).slice(0, 14) + " " + heure(x.de) : jourDe(x.de) + ", " + heure(x.de) : x.dit ? T("Annoncé : {0}", x.dit) : T("Horaire non donné");
const equipes = () => garde.lit(place0("equipes"), []);
function dessineRencontre(c, x) {
  c.className += " rencontre";
  const n = Date.now() / 1000;
  if (x.genre === "match") {
    const direct = x.simple ? !!x.tv && x.tv.de <= n && x.tv.a > n : x.etat === "direct" || x.etat === "pause", s = x.score && !R.scores ? x.score.join(" – ") : "";
    c.appendChild(el("div", "coupe doux petit", x.competition + (x.detail ? "  ·  " + x.detail : "")));
    const m = el("div", "versus"); [x.a, x.b].forEach((e, i) => { const q = el("div", "equipe"); const b = el("div", "blason"); peint(b, e.image); q.appendChild(b); q.appendChild(el("div", "coupe", e.nom)); m.appendChild(q); if (!i) m.appendChild(el("div", "score", s || (x.aFixer ? "–" : heure(x.debut)))); }); c.appendChild(m);
    c.appendChild(el("div", "coupe petit " + (direct ? "enlair" : "doux"), direct ? T(x.etat === "pause" ? "Mi-temps" : "En direct") : x.etat === "reporte" ? T("Reporté") : x.etat === "fini" ? T(R.scores ? "Terminé  ·  OK pour le score" : "Terminé") : (x.simple ? (x.aFixer ? quandMatch(x) : jourDe(x.debut)) + (x.tv ? "  ·  " : "") : "") + (x.tv ? T(x.tv.chaines.length > 1 ? "{0} chaînes" : "{0} chaîne", x.tv.chaines.length) : "")));
    return;
  }
  const direct = x.de <= n && x.a > n;
  c.appendChild(el("div", "coupe doux petit", x.emission ? x.competition : Sport.nom(x.sport) + (x.competition ? "  ·  " + x.competition : "")));
  c.appendChild(el("div", "nomme", x.nom));
  const p = el("div", "coupe petit"); if (direct) p.appendChild(el("span", "enlair", T("En direct") + "   ")); p.appendChild(document.createTextNode((direct ? "" : quandRencontre(x, true) + "   ") + (x.encore ? T("Rediffusion") + "   " : "") + (x.emission ? "" : T(x.chaines.length > 1 ? "{0} chaînes" : "{0} chaîne", x.chaines.length)))); c.appendChild(p);
}
function ouvreRencontre(x) {
  const suivre = [].concat(x.cotes || [], x.a && x.a.nom ? [x.a.nom, x.b.nom] : []).slice(0, 2), l = [], tv = x.tv || (x.chaines ? x : null), n = Date.now() / 1000;
  if (tv) tv.chaines.forEach(o => { if (!o.e) return l.push([o.c.nom, () => regarde(o.c), ""]); const v = peutRevoir(o.c, o.e); l.push([o.c.nom, () => o.e.de > n + 300 ? carte(o.c, o.e) : o.e.a < n && v ? joueReplay(o.c, v, o.e, 0) : regarde(o.c), o.direct ? T("Direct") : o.e.de > n ? heure(o.e.de) : ""]); });
  suivre.forEach(e => { const on = Sport.suivie(equipes(), [e]); l.push([T(on ? "Ne plus suivre {0}" : "Suivre {0}", e), () => { garde.ecrit(place0("equipes"), on ? equipes().filter(y => !Sport.suivie([y], [e])) : equipes().concat(e)); avis(T(on ? "{0} n'est plus suivi" : "{0} est suivi", e)); }]); });
  l.push(["Fermer", () => {}]);
  const texte = x.genre === "match" ? x.competition + "  ·  " + quandMatch(x) + (x.simple ? "  ·  " + T("Calendrier seulement : pas de score pour ce championnat") : "") + (x.score ? "  ·  " + x.score.join(" – ") : "") + (tv ? "" : ".  " + T("Aucune de tes chaînes ne l'annonce dans le guide.")) : quandRencontre(x) + (x.competition ? "  ·  " + x.competition : "");
  choix(x.genre === "match" ? x.a.nom + " – " + x.b.nom : x.nom, l, 0, texte);
}
async function ecranSport(mien) {
  const moi = memoire.sport = memoire.sport || {cat: "direct"};
  const attente = message("Recherche des rencontres dans le guide…", 21, 6);
  let r = []; try { r = await lesRencontres(); } catch (e) { r = []; }
  if (!encore(mien)) return;
  attente.remove();
  const n = Date.now() / 1000, futur = r.filter(x => x.a > n || !x.de).sort((a, b) => !!a.general - !!b.general || !a.de - !b.de || !a.dit - !b.dit || a.de - b.de), le = (x, k) => x.de ? 0 : x.jour && Math.round((x.jour - jour(0)) / 86400) === k, jour = k => { const d = new Date(); d.setHours(0, 0, 0, 0); return d / 1000 + k * 86400; };
  /* Partout : le foot, puis les combats, puis le reste ; dans chaque sport, les rediffusions après. */
  const rang1 = x => x.sport === "foot" ? 0 : x.sport === "combat" ? 1 : 2, range2 = l => l.map((x, i) => [x, i]).sort((a, b) => rang1(a[0]) - rang1(b[0]) || !!a[0].encore - !!b[0].encore || a[1] - b[1]).map(x => x[0]);
  const cats = [{id: "direct", nom: "En direct", f: () => futur.filter(x => x.de && x.de <= n)}, {id: "24h", nom: "24 h à venir", f: () => futur.filter(x => x.de ? x.de < n + 86400 : !x.general && (x.jour ? le(x, 0) || le(x, 1) : x.sport === "combat"))}, {id: "jour", nom: "Aujourd'hui", f: () => futur.filter(x => x.de && x.de < jour(1) || le(x, 0))}, {id: "demain", nom: "Demain", f: () => futur.filter(x => x.de >= jour(1) && x.de < jour(2) || le(x, 1))}], suite2 = [
    {id: "equipes", nom: "Mes équipes", f: () => futur.filter(x => Sport.suivie(equipes(), x.cotes)), vide: "Ouvre une rencontre, puis choisis « Suivre »."}, {id: "cal", nom: "Calendrier"}, {id: "turquie", nom: "Süper Lig"}, {id: "resultats", nom: "Résultats"}, {id: "table", nom: "Classements"}, {id: "buteurs", nom: "Buteurs"}];
  MOTS.SPORTS.map(s => ({s, k: futur.filter(x => x.sport === s[0])})).sort((a, b) => rang1({sport: a.s[0]}) - rang1({sport: b.s[0]}))
    .forEach(({s, k}) => { if (k.length || rang1({sport: s[0]}) < 2) cats.push({id: "s:" + s[0], nom: T(s[1]) + (k.length ? "  ·  " + k.length : ""), f: () => k}); });
  cats.push(...suite2);
  let demandee = 0, minuteur = 0, note = null, affichee = null, table = null, competitions = null;
  const liste = new Liste({parent: $("ecran"), x: 0, y: 5, l: 19, h: 46.5, cl: 19, ch: 4, espace: .4, dessine(c, o) { c.className += " texte"; c.appendChild(el("div", "coupe", o.nom)); },
    survol(o) { moi.cat = o.id; clearTimeout(minuteur); if (affichee !== o) minuteur = setTimeout(() => montre(o), 300); }, ok(o) { if (affichee !== o) montre(o, true); else droite1(); }, clic(l) { vise(l); }});
  const droite = new Liste({parent: $("ecran"), x: 20.5, y: 5, l: 59.4, h: 46.5, cl: 29.7, ch: 10.2, colonnes: 2, espace: .8, dessine: dessineRencontre, ok: ouvreRencontre, clic: l => vise(l)});
  const droite1 = () => vise(competitions || droite);
  async function montre(o, entrer) {
    affichee = o; const m = ++demandee, bon = () => m === demandee && encore(mien);
    [note, table, competitions && competitions.e].forEach(e => e && e.remove()); note = table = competitions = null;
    droite.montre([]);
    if (o.f) { const l = range2(o.f()); if (l.length) droite.montre(l); else note = message(o.vide || (r.length ? "Aucune rencontre trouvée ici." : guideEnCours ? "Le guide se charge. Les rencontres arrivent ensuite." : "Aucune rencontre : le guide est vide ou pas encore chargé."), 21, 6); if (entrer) vise(droite); return; }
    note = message("Chargement…", 21, 12);
    if (o.id === "turquie") {
      try {
        const l = relieMatchs(await Turquie.matchs(), r); if (!bon()) return;
        l.sort((a, b) => a.debut - b.debut); note.remove(); note = null;
        if (l.length) droite.montre(l); else note = message("Le calendrier de la saison n'est pas encore publié.", 21, 6);
        if (entrer) vise(droite);
      } catch (e) { if (bon()) note.textContent = T("Süper Lig : le calendrier ne répond pas."); }
      return;
    }
    if (!cle("football")) { note.textContent = T("Il faut une clé football-data.org, à mettre dans Réglages › Mes clés."); return; }
    try {
      if (o.id === "cal" || o.id === "resultats") {
        const l = await Foot.matchs(o.id === "cal" ? 0 : -6, o.id === "cal" ? 9 : 0); if (!bon()) return;
        if (o.id === "cal") { const t = await Turquie.matchs().catch(() => []), fin = Date.now() / 1000 + 9 * 86400; if (!bon()) return; relieMatchs(t, r).forEach(x => { if (x.debut < fin) l.push(x); }); l.sort((a, b) => a.debut - b.debut); }
        relieMatchs(l, r);
        const s = o.id === "cal" ? l.filter(x => x.etat !== "fini") : l.filter(x => x.etat === "fini").reverse();
        s.sort((a, b) => Sport.suivie(equipes(), [b.a.nom, b.b.nom]) * (jourDe(a.debut) === jourDe(b.debut)) - Sport.suivie(equipes(), [a.a.nom, a.b.nom]) * (jourDe(a.debut) === jourDe(b.debut)));
        note.remove(); note = null; droite.montre(s); if (!s.length) note = message("Aucun match sur cette période.", 21, 6); if (entrer) vise(droite); return;
      }
      competitions = new Liste({parent: $("ecran"), x: 20.5, y: 5, l: 59.4, h: 3.8, cl: 14.8, ch: 3.8, sens: "x", espace: .7, dessine(c, x) { c.className += " bouton saison"; c.appendChild(el("div", "coupe", x[1])); }, survol(x) { if (x[0] !== R.competition) { R.competition = x[0]; garde.ecrit("reglages", R); remplit(); } }, ok() {}, clic(z) { vise(z); }});
      const remplit = async () => {
        const code = R.competition, but = o.id === "buteurs"; if (table) table.remove(); table = null; note.textContent = T("Chargement…"); let d;
        try { d = but ? [{groupe: "", lignes: await Foot.buteurs(code)}] : await Foot.classement(code); } catch (e) { if (bon() && code === R.competition) note.textContent = e.message; return; }
        if (!bon() || code !== R.competition) return;
        note.textContent = d.length && d[0].lignes.length ? "" : T("Rien à montrer ici pour l'instant.");
        table = place(el("div", "table"), 20.5, 9.6, 59, 42); const l = d.length === 1 ? d[0].lignes : [].concat(...d.map(x => x.lignes.slice(0, 4)));
        const ch = Math.min(1.9, 39 / Math.max(1, l.length)), rang = (v, k) => { const e = el("div", "rangt" + k); e.style.height = ch + "rem"; e.style.fontSize = Math.min(1.25, ch * .68) + "rem"; v.forEach((y, j) => { const q = el("div", j === 1 ? "blason" : j === 2 ? "coupe large" : but && j === 3 ? "coupe large doux" : "", j === 1 ? "" : y === null || y === undefined ? "–" : y); if (j === 1) peint(q, y); e.appendChild(q); }); return e; };
        table.appendChild(rang(but ? ["", "", T("Joueur"), "", T("J"), T("Buts"), T("Passes")] : ["", "", T("Équipe"), T("J"), T("G"), T("N"), T("P"), T("Diff"), T("Pts")], " doux"));
        l.forEach(x => table.appendChild(rang(x, Sport.suivie(equipes(), [x[but ? 3 : 2]]) ? " mienne" : ""))); $("ecran").appendChild(table);
      };
      competitions.montre(MOTS.COMPETITIONS, Math.max(0, MOTS.COMPETITIONS.findIndex(x => x[0] === R.competition)));
      remplit(); if (entrer) vise(competitions);
    } catch (e) { if (bon()) note.textContent = e.message; }
  }
  ecran.touche = t => zone === liste ? t === "droite" ? droite1() || true : false : t === "gauche" ? vise(liste) : false;
  ecran.retour = () => { if (zone === liste) { ecran.retour = null; vise(menu); } else vise(liste); };
  const d = Math.max(0, cats.findIndex(c => c.id === moi.cat));
  liste.montre(cats, d); affichee = cats[d]; vise(liste); clearTimeout(minuteur); montre(cats[d]);
}

/* --- Mes vidéos --- */
let videos = garde.lit("videos", []);
const rangeVideos = () => garde.ecrit("videos", videos);
const octets = o => o > 1e9 ? (o / 1e9).toFixed(1).replace(".", ",") + " " + T("Go") : Math.round(o / 1e6) + " " + T("Mo");
const compteSrc = v => S && S.par ? S.par(srcVideo(v)) : S && srcVideo(v) === courante ? S : null;
async function lance1(v) {                       // démarre vraiment l'écriture
  try {
    let u = v.urls.find(x => /\.ts(\?|$)/.test(x)) || v.urls[0];
    if (/^(stalker|jellyfin):/.test(u)) { if (!S || v.source !== courante && !compteSrc(v)) throw new Error(T("Ouvre d'abord la source de cette vidéo.")); u = await S.resout(u); }
    if (v.direct && petit && srcLue() === srcVideo(v) && (compteSrc(v) || {}).connexions === 1) { fermePetit(); avis("Ton abonnement n'a qu'une connexion : l'enregistrement la prend."); }
    if (v.direct && enLecture && enLecture.live && srcLue() === srcVideo(v) && (compteSrc(v) || {}).connexions === 1 && !enLecture.garde && !(enLecture.v && v.chaine === enLecture.v.id && false)) { arrete(); avis("Ton abonnement n'a qu'une connexion : l'enregistrement la prend."); }
    const fin = v.direct ? "ts" : (u.split("?")[0].match(/\.(\w{2,4})$/) || [0, "mp4"])[1];
    v.etat = "actif"; v.erreur = "";
    v.chemin = Natif.enregistre(v.id, u, v.agent || "", fin, !!v.direct, v.direct ? v.fin : 0, v.chemin || "");
  } catch (e) { v.etat = "arrete"; v.erreur = e.message; }
  rangeVideos(); if (ecran.nom === "videos" && !enLecture && !dialogue) ecran.maj();
}
function prevoit(t, nom, de, a) {
  const v = prefere(t), n = Date.now() / 1000, x = {id: "e" + Date.now().toString(36), genre: "video", nom, sous: t.nom, image: t.image, direct: true, chaine: v.id, urls: v.urls, agent: v.agent, source: courante, src: srcDe(v.id), de, fin: a, quand: Date.now(), etat: "prevu", octets: 0, total: 0};
  if (!v.urls.some(u => /\.ts(\?|$)|^(stalker|jellyfin):/.test(u)) && /m3u8/.test(v.urls[0])) return null;
  videos.unshift(x); return x;
}
function enregistre(t, nom, de, a) {
  const n = Date.now() / 1000, x = prevoit(t, nom, de, a); if (!x) return avis("Cette chaîne ne peut pas être enregistrée.");
  rangeVideos();
  if (de <= n) { lance1(x); avis("Enregistrement en cours"); } else avis("Programmé. EclaTV doit rester ouvert à cette heure-là.");
}
function telecharge(t, e, muet) {
  const x = e || t; if (videos.some(v => v.de1 === x.genre + ":" + x.id && v.etat !== "arrete")) return muet || avis("Déjà dans Mes vidéos.");
  videos.unshift({id: "t" + Date.now().toString(36) + Math.floor(Math.random() * 999), de1: x.genre + ":" + x.id, genre: "video", nom: t.nom, sous: e ? T("S{0}:É{1}", e.saison, e.numero) : t.an || "", image: t.image, urls: x.urls, agent: x.agent, source: courante, src: srcDe(x.id), quand: Date.now(), etat: "attente", octets: 0, total: 0});
  rangeVideos(); avis("Ajouté à Mes vidéos"); suitVideos();
}
function suitVideos() {
  const n = Date.now() / 1000;
  videos.forEach(v => { if (v.etat === "prevu" && v.de <= n) { if (v.fin > n) lance1(v); else { v.etat = "arrete"; v.erreur = T("EclaTV était fermé à cette heure-là."); rangeVideos(); } } });
  // Un film à la fois, et jamais pendant que l'on regarde avec une seule connexion.
  const seule = w => (compteSrc(w) || {}).connexions === 1, libre = w => !multi && !(srcLue() === srcVideo(w) && seule(w)) && !videos.some(v => v.etat === "actif" && (!v.direct || srcVideo(v) === srcVideo(w) && seule(w)));
  const suivante = videos.slice().reverse().find(v => v.etat === "attente" && libre(v));
  if (suivante) lance1(suivante);
}
setInterval(suitVideos, 5000);
function videoRecue(d) {
  const v = videos.find(x => x.id === d.id); if (!v) return;
  v.octets = d.octets; v.total = d.total;
  if (v.etat === "coupe" && d.etat === "arrete") { v.etat = "attente"; v.etat = "pause"; }
  else { if (d.etat === "fini" && v.etat === "actif") avis(T("Terminé : {0}", v.nom)); v.etat = d.etat; }
  if (d.erreur) v.erreur = T(d.erreur);
  if (d.etat !== "actif") { rangeVideos(); suitVideos(); }
  if (ecran.nom === "videos" && !enLecture && !dialogue && ecran.maj) ecran.maj();
}
function reprendVideos() {                         // au démarrage : rien ne s'écrit encore
  videos.forEach(v => { if (v.etat === "actif") { v.etat = v.direct ? (v.octets ? "fini" : "arrete") : "attente"; if (v.direct) v.erreur = T("EclaTV a été fermé."); } });
  rangeVideos();
}
function ecranVideos() {
  const compte = el("div", "compte", T("Place libre : {0}", octets(Natif.place()))); $("ecran").appendChild(compte);
  const vide = message("", 0, 6);
  const etat = v => v.etat === "actif" ? T(v.direct ? "Enregistrement" : "Téléchargement") + "  ·  " + octets(v.octets) + (v.total ? " / " + octets(v.total) : "") : v.etat === "prevu" ? jourDe(v.de) + ", " + heure(v.de) : v.etat === "attente" ? T("En attente") : v.etat === "pause" ? T("En pause") : v.etat === "arrete" && !v.octets ? T("Échec") : octets(v.octets);
  const z = new Liste({parent: $("ecran"), x: 0, y: 5, l: 79.8, h: 46.5, cl: 79.8, ch: 6, espace: .6,
    dessine(c, v) { c.className += " chaine"; c.appendChild(logo(v)); const n = el("div", "nom"); n.appendChild(el("div", "coupe", v.nom)); n.appendChild(el("div", "coupe doux petit", [v.sous, v.erreur].filter(Boolean).join("  ·  "))); c.appendChild(n); c.appendChild(el("div", "valeur", etat(v))); if (v.etat === "actif" && v.total) c.appendChild(barre(100 * v.octets / v.total)); },
    ok(v) {
      const l = [], r = reprises["video:" + v.id];
      if (v.octets && v.chemin && (v.direct || v.etat === "fini")) l.push(r && r.place > 30 && !r.vu ? [T("Reprendre à {0}", duree(r.place)), () => joueVideo(v, r.place)] : ["Lire", () => joueVideo(v, 0)]);
      if (r && r.place > 30 && !r.vu) l.push(["Depuis le début", () => joueVideo(v, 0)]);
      if (v.etat === "actif") l.push([v.direct ? "Arrêter l'enregistrement" : "Mettre en pause", () => { if (!v.direct) v.etat = "coupe"; Natif.arreteVideo(v.id); }]);
      if (!v.direct && (v.etat === "pause" || v.etat === "arrete")) l.push(["Reprendre le téléchargement", () => { v.etat = "attente"; v.erreur = ""; rangeVideos(); suitVideos(); maj(); }]);
      l.push(["Supprimer", () => choix(T("Supprimer « {0} » ?", v.nom), [["Annuler", () => {}], ["Supprimer", () => { videos = videos.filter(x => x !== v); rangeVideos(); if (v.chemin) Natif.supprimeVideo(v.id, v.chemin); maj(); }]])], ["Fermer", () => {}]);
      choix(v.nom, l);
    }, clic(l) { vise(l); }});
  const maj = ecran.maj = () => { const i = z.i, h = z.haut; z.montre(videos, i); z.haut = h; z.suit(); vide.textContent = videos.length ? "" : T("Tes enregistrements et téléchargements s'afficheront ici."); compte.textContent = T("Place libre : {0}", octets(Natif.place())); if (!videos.length && zone === z) vise(menu); };
  ecran.revient = () => { maj(); vise(videos.length ? z : menu); };
  maj();
  if (videos.length) vise(z);
}
