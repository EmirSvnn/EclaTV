"use strict";
/* Catégories à ton goût, « Reprendre » qu'on nettoie, titres proches, « Pour toi », nouveaux épisodes, numéros et chaîne d'avant. */

/* --- L'ordre choisi : catégories de la source et rangées d'EclaTV --- */
let ordres = {};                                  // {tv: [ids], film, serie, "r:accueil": [noms], …}
const rangeOrdre = () => garde.ecrit(place0("ordre"), ordres);
/* Ce qui est nouveau dans la source se glisse après son voisin d'origine : rien n'est perdu quand la liste change. */
function arrange(l, ordre, cle1) {
  if (!ordre || !ordre.length) return l;
  const m = new Map(l.map(x => [cle1(x), x])), r = ordre.filter(k => m.has(k)), mis = new Set(r);
  l.forEach((x, i) => { const k = cle1(x); if (mis.has(k)) return; let j = -1; for (let q = i - 1; q >= 0 && j < 0; q--) j = r.indexOf(cle1(l[q])); r.splice(j + 1, 0, k); mis.add(k); });
  return r.map(k => m.get(k));
}
const rangsPerso = (page, rangs) => arrange(rangs.filter(r => !masques["r:" + page + ":" + r.nom]), ordres["r:" + page], r => r.nom);
/* L'ordre des chaînes d'une catégorie se choisit sur le PC, à la souris, et arrive ici par la synchronisation. */
function cleDans(ordre) { const s = new Set(ordre || []); return t => (t.versions || [t]).map(v => v.id).find(i => s.has(i)) || t.id; }
function rangeChaines(l) {
  if (R.ordre !== "source" || !Object.keys(ordres).some(k => k.indexOf("c:") === 0 && k !== "c:*favoris")) return l;
  const g = new Map(); l.forEach(t => { if (!g.has(t.groupe)) g.set(t.groupe, []); g.get(t.groupe).push(t); });
  return [].concat(...Array.from(g.values()).map(x => { const o = ordres["c:" + (nomsGroupes["tv" + x[0].groupe] || x[0].groupe)]; return o ? arrange(x, o, cleDans(o)) : x; }));
}
/* Le pays d'une catégorie, d'après son nom : « FR | Sport », « TR : Ulusal », « Films français ». */
const PAYS_CAT = [["FR", "France", /^(FR|VF|VFF|VFQ|FRA)$/, /franc(e|ais)|french|truefrench/], ["TR", "Turquie", /^(TR|TUR|TURK)$/, /\bturk|\bturq|\bturc|turkiye|yerli/], ["DE", "Allemagne", /^(DE|GER|DEU)$/, /german|allemagne|allemand|deutsch|almanya/], ["GB", "Royaume-Uni", /^(UK|GB)$/, /\bunited kingdom|\bbritish|royaume/], ["US", "États-Unis", /^(US|USA)$/, /\busa\b|\bamerican|etats.unis/], ["EN", "Anglais", /^(EN|ENG)$/, /\benglish|\banglais/],
  ["BE", "Belgique", /^(BE|BEL)$/, /belg/], ["CH", "Suisse", /^(CH|SUI)$/, /\bsuisse|\bswiss|switzerland/], ["CA", "Canada", /^(CA|CAN|QC)$/, /canad|quebec/], ["ES", "Espagne", /^(ES|ESP|SPA)$/, /\bspain|spanish|espagn|espan/], ["IT", "Italie", /^(IT|ITA)$/, /\bital/], ["PT", "Portugal", /^(PT|POR)$/, /portug/], ["BR", "Brésil", /^(BR|BRA)$/, /\bbrazil|\bbrasil|\bbresil/], ["NL", "Pays-Bas", /^(NL|HOL)$/, /netherland|\bdutch|pays.bas|hollan/],
  ["AR", "Pays arabes", /^(AR|ARA|ARB|MENA)$/, /\barab/], ["MA", "Maroc", /^(MA|MAR)$/, /\bmaroc|morocc/], ["DZ", "Algérie", /^(DZ|ALG)$/, /\balger/], ["TN", "Tunisie", /^(TN|TUN)$/, /\btunis/], ["PL", "Pologne", /^(PL|POL)$/, /\bpolog|\bpoland|\bpolish|polska/], ["RO", "Roumanie", /^(RO|ROM)$/, /\broman|\broumani/], ["AZ", "Azerbaïdjan", /^(AZ|AZE)$/, /\bazer/], ["AL", "Albanie", /^(AL|ALB)$/, /\balban|shqip/], ["RU", "Russie", /^(RU|RUS)$/, /\brussi/], ["GR", "Grèce", /^(GR|GRE)$/, /\bgreek|\bgreece|\bgrece/]];
function paysDe(nom) {
  const n = lisible(nom), tete = (n.match(/^\W*([A-Za-z]{2,4})\s*(?:[^\w\sÀ-ÿ]|$)/) || n.match(/[|\[(]\s*([A-Z]{2,4})\s*[|\])]/) || ["", ""])[1].toUpperCase(), net = sansAccent(n).replace(/ı/g, "i");
  const p = PAYS_CAT.find(x => x[2].test(tete)) || PAYS_CAT.find(x => x[3].test(net));
  return p ? p[0] : "";
}

/* --- Réglages › Catégories affichées --- */
const RANGS_ACCUEIL = ["Reprendre", "Nouveaux épisodes", "Chaînes favorites", "En direct et à venir", "Pour toi", "Top 10 des films cette semaine", "Top 10 des séries cette semaine", "Ma liste", "Films ajoutés récemment", "Séries ajoutées récemment"];
const RANGS_PAGE = ["Reprendre", "Ma liste", "Pour toi", "Top 10 cette semaine", "En tendance cette semaine", "Les mieux notés", "Sortis cette année", "Genres", "Thèmes", "Récemment ajoutés", "Toutes les catégories"];
function ecranCategories() {
  if (!S) return avis("Ouvre d'abord une source.");
  const moi = pose(), b = moi.b; b.style.left = "0"; let page = "tv", tenu = false, change = false, l = [];
  b.appendChild(el("h1", "", "Catégories affichées"));
  const compte = place(el("div", "doux", ""), 0, 13.6, 40, 2); compte.style.position = "absolute"; b.appendChild(compte);
  const aide = place(el("div", "doux", ""), 0, 49.4, 80, 2); aide.style.position = "absolute"; b.appendChild(aide);
  const dis = () => { aide.textContent = T(tenu ? "Haut et bas : déplacer. OK : poser ici." : "OK : afficher ou masquer. Flèche droite : déplacer. Appui long : tout en haut."); compte.textContent = T("{0} / {1} affichées", l.filter(x => !masques[x.m]).length, l.length); };
  const range2 = () => {
    change = true; const c = l.filter(x => x.g).map(x => x.id), r = l.filter(x => !x.g).map(x => x.id);
    if (page !== "accueil") ordres[page] = c; if (r.length) ordres["r:" + page] = r; rangeOrdre();
  };
  const onglets = new Liste({parent: b, x: 0, y: 4.4, l: 60, h: 3.6, cl: 12, ch: 3.6, sens: "x", espace: .8, dessine(c, o) { c.className += " bouton saison"; c.textContent = T(o[1]); }, survol(o) { if (o[0] !== page) { page = o[0]; montre(); } }, ok() { vise(liste); }, clic(z) { vise(z); }});
  const outils = boutons(b, 0, 9, [["Tout afficher", () => { l.forEach(x => { delete masques[x.m]; }); range.masques(); change = true; liste.redessine(); dis(); }], ["Tout masquer", () => { l.forEach(x => { masques[x.m] = x.reel || x.nom; }); range.masques(); change = true; liste.redessine(); dis(); }], ["Ordre des pays", pays], ["Ordre d'origine", () => { delete ordres[page]; delete ordres["r:" + page]; rangeOrdre(); change = true; montre(); }]], 0, 78);
  const liste = new Liste({parent: b, x: 0, y: 16.2, l: 79, h: 32.4, cl: 79, ch: 4, espace: .4,
    dessine(c, o) { const pris = tenu && liste.objet === o; c.className += " texte" + (pris ? " tenu" : ""); c.appendChild(el("span", "coche" + (masques[o.m] ? "" : " oui"), masques[o.m] ? "" : "✓")); c.appendChild(el("div", "coupe" + (masques[o.m] ? " eteint" : ""), o.nom)); if (!o.g) c.appendChild(el("span", "badge", "EclaTV")); if (pris) c.appendChild(el("div", "valeur", "↕")); },
    ok(o) { if (tenu) { tenu = false; range2(); } else { if (masques[o.m]) delete masques[o.m]; else masques[o.m] = o.reel || o.nom; range.masques(); change = true; } liste.redessine(); dis(); },
    long(o) { if (tenu) return; l.splice(l.indexOf(o), 1); l.splice(o.g ? l.findIndex(x => x.g) < 0 ? l.length : l.findIndex(x => x.g) : 0, 0, o); range2(); liste.i = l.indexOf(o); liste.redessine(); dis(); }, clic(z) { vise(z); }});
  /* Les rangées d'EclaTV restent entre elles, au-dessus des catégories de la source. */
  const bouge = liste.bouge; liste.bouge = function (t) {
    if (!tenu) return bouge.call(this, t);
    const i = this.i, j = t === "haut" ? i - 1 : t === "bas" ? i + 1 : t === "chaine+" ? Math.max(0, i - 8) : t === "chaine-" ? Math.min(l.length - 1, i + 8) : i;
    if (j !== i && l[j] && !l[j].g === !l[i].g) { const o = l.splice(i, 1)[0]; l.splice(j, 0, o); this.i = j; this.redessine(); }
    return true;
  };
  async function montre() {
    tenu = false; const p = page, g = p === "accueil" ? [] : await S.groupes(p).catch(() => []);
    if (p !== page || !b.isConnected) return;
    const adulte = x => ADULTE.test(sansAccent(x.nom)) && (R.adulte || !!codeParental && !ouvert);
    l = arrange((p === "accueil" ? RANGS_ACCUEIL : p === "tv" ? [] : RANGS_PAGE).map(n => ({id: n, nom: n, m: "r:" + p + ":" + n})), ordres["r:" + p], x => x.id).concat(arrange(g.filter(x => !adulte(x)).map(x => ({id: x.id, nom: nommeCat(p, x), reel: x.nom, m: p + ":" + x.id, g: x})), ordres[p], x => x.id));
    liste.montre(l, 0); dis();
  }
  function pays() {
    const n = new Map(); l.forEach(x => { const p = x.g && paysDe(x.reel); if (p) n.set(p, (n.get(p) || 0) + 1); });
    if (!n.size) return avis(page === "accueil" ? "Choisis d'abord TV, Films ou Séries." : "EclaTV ne reconnaît aucun pays dans les noms de ces catégories.");
    /* OK donne au pays la place suivante : 1, 2, 3… OK de nouveau la lui retire. */
    const tous = PAYS_CAT.filter(p => n.has(p[0])).sort((a, c) => n.get(c[0]) - n.get(a[0])), gardes = garde.lit(place0("pays"), {}), pris = (gardes[page] || []).filter(c => n.has(c)), h = Math.min(7, tous.length + 1), d = boite(48, 13 + h * 4.4);
    d.b.appendChild(el("h2", "", "Ordre des pays")); const e = place(el("div", "doux", "OK sur le 1er pays, puis le 2e, le 3e… Le reste suit."), 2.2, 5.4, 43, 2); e.style.position = "absolute"; d.b.appendChild(e);
    const z = new Liste({parent: d.b, x: 2.2, y: 8.6, l: 43.4, h: h * 4.4, cl: 43.4, ch: 4.4, espace: .4,
      dessine(c, o) { c.className += " texte"; if (!o) { c.appendChild(el("div", "coupe", pris.length ? "Ranger dans cet ordre" : "Fermer")); return; } const k = pris.indexOf(o[0]); c.appendChild(el("span", "coche" + (k < 0 ? "" : " oui"), k < 0 ? "" : k + 1)); c.appendChild(el("div", "coupe", o[1])); c.appendChild(el("div", "valeur", T(n.get(o[0]) > 1 ? "{0} catégories" : "{0} catégorie", n.get(o[0])))); },
      ok(o) {
        if (o) { const k = pris.indexOf(o[0]); if (k < 0) pris.push(o[0]); else pris.splice(k, 1); return z.redessine(); }
        d.ferme(); gardes[page] = pris; garde.ecrit(place0("pays"), gardes); if (!pris.length) return;
        const r = l.filter(x => !x.g), c = l.filter(x => x.g), rang = x => { const k = pris.indexOf(paysDe(x.reel)); return k < 0 ? 99 : k; };
        l = r.concat(c.map((x, i) => [rang(x), i, x]).sort((a, b) => a[0] - b[0] || a[1] - b[1]).map(x => x[2])); range2(); liste.montre(l, r.length); vise(liste); dis(); avis("C'est rangé");
      }});
    z.montre(tous.concat([null]), 0); vise(z);
  }
  const o = [onglets, outils, liste];
  moi.touche = t => {
    if (zone === liste && t === "droite" && !tenu && liste.objet) { tenu = true; liste.redessine(); dis(); return true; }
    const i = o.indexOf(zone), j = i + (t === "bas" ? 1 : t === "haut" ? -1 : 0); if (i >= 0 && j !== i && o[j] && !tenu) vise(o[j]); return true;
  };
  const quitte = moi.retour; moi.retour = () => {
    if (tenu) { tenu = false; range2(); liste.redessine(); return dis(); }
    if (change) { visibles = {}; rayons = {}; rencontres = null; delete memoire.accueil; delete memoire.tv; }
    quitte();
  };
  onglets.montre([["accueil", "Accueil"], ["tv", "TV"], ["film", "Films"], ["serie", "Séries"]], 1); vise(onglets); montre();
}

/* --- « Reprendre » : retirer un titre --- */
function retireReprise(t) {
  const k = cleTitre(t), r = reprises[k]; if (!r) return;
  reprises[k] = Object.assign({}, r, {place: 0, cache: true, quand: Date.now()}); range.reprises(); delete memoire.accueil;
  avis("Retiré de « Reprendre »");
}
function menuReprise(t, apres) {
  choix(t.nom, [["Ouvrir la fiche", () => fiche(t)], ["Retirer de « Reprendre »", () => { retireReprise(t); apres(); }], [favoris[cleTitre(t)] ? "Retirer de ma liste" : "Ajouter à ma liste", () => { favori(t); }], ["Annuler", () => {}]]);
}

/* --- Titres proches : TMDB propose, ta source dispose --- */
async function numeroTMDB(t) { if (t.tmdb) return t.tmdb; const i = await Fiches.info(t, null, true); return i ? i.tmdb : 0; }
async function proposes(t) {
  const n = await numeroTMDB(t); if (!n) return [];
  const c = "/" + (t.genre === "film" ? "movie" : "tv") + "/" + n, l = await Fiches.classement(c + "/recommendations", 3, 14).catch(() => []);
  return l.length >= 20 ? l : l.concat(await Fiches.classement(c + "/similar", 2, 14).catch(() => []));
}
async function similaires(t) {
  const b = await biblio(t.genre), moi1 = new Set(b.versions(t).map(x => x.id));
  let l = cle("tmdb") ? b.unique(b.parmi(await proposes(t).catch(() => []))) : [];
  if (l.length < 6) l = b.unique(l.concat(b.titres.filter(x => x.groupe === t.groupe).sort((x, y) => (y.note < 9.5 ? y.note : 0) - (x.note < 9.5 ? x.note : 0)).slice(0, 40)));      // sans fiche : même catégorie de ta source
  return l.filter(x => !moi1.has(x.id)).slice(0, 30);
}

/* --- « Pour toi » : d'après ce que tu as regardé et ta liste --- */
async function pourToi(genre) {
  if (!cle("tmdb")) return [];
  const m = memoire["pour " + genre], signe = Object.keys(reprises).length + ":" + Object.keys(favoris).length; if (m && m.signe === signe) return m.l;
  const vus = Object.values(reprises).filter(r => r.t && r.t.genre === genre && !r.cache && (r.vu || genre === "serie" || r.place > 600)).sort((a, b) => b.quand - a.quand).map(r => r.t), aime = mesFavoris(genre).filter(t => !vus.some(v => v.id === t.id));
  const graines = vus.slice(0, 7).concat(aime.slice(0, 5)); if (!graines.length) return [];
  const points = new Map(), titres = new Map();
  for (let i = 0; i < graines.length; i += 4) (await Promise.all(graines.slice(i, i + 4).map(t => proposes(t).catch(() => [])))).forEach((l, j) => l.slice(0, 40).forEach((x, k) => { titres.set(x.id, x); points.set(x.id, (points.get(x.id) || 0) + (1 - (i + j) * .05) * (1 - k / 60)); }));
  const b = await biblio(genre), connus = new Set(); vus.concat(mesFavoris(genre)).forEach(t => b.versions(t).forEach(v => connus.add(v.id)));
  const l = b.unique(b.parmi(Array.from(titres.values()).sort((x, y) => points.get(y.id) - points.get(x.id)))).filter(t => !connus.has(t.id)).slice(0, 40);
  memoire["pour " + genre] = {signe, l}; return l;
}
async function pourToiMelange() {
  const [f, s] = await Promise.all([pourToi("film").catch(() => []), pourToi("serie").catch(() => [])]), r = [];
  for (let i = 0; i < 24; i++) { if (f[i]) r.push(f[i]); if (i % 2 === 0 && s[i / 2]) r.push(s[i / 2]); }
  return r.slice(0, 36);
}

/* --- Nouveaux épisodes des séries suivies : celles de ta liste et celles que tu regardes --- */
let nouveaux = {};
const suivies = () => { const m = new Map(); mesFavoris("serie").concat(Object.values(reprises).filter(r => r.t && r.t.genre === "serie" && !r.cache).sort((a, b) => b.quand - a.quand).map(r => r.t)).forEach(t => m.set(t.id, t)); return Array.from(m.values()).slice(0, 60); };
const comptes = () => garde.lit(place0("episodes"), {});
function noteEpisodes(t, d) {                        // la fiche est ouverte : tout ce qui s'y trouve est connu
  if (!d.episodes.length) return;
  const c = comptes(), l = Object.keys(c); if (l.length > 300) delete c[l[0]];
  c[t.id] = {n: d.episodes.length, date: t.date || 0, neuf: 0}; garde.ecrit(place0("episodes"), c); delete nouveaux[t.id];
}
let chercheNeuf = null;
function guetteEpisodes() {
  const s = S; if (!s) return Promise.resolve([]);
  const ici = place0("episodes"), signe = ici + suivies().map(t => t.id).join();
  if (chercheNeuf && chercheNeuf.signe === signe && Date.now() - chercheNeuf.quand < 36e5) return chercheNeuf.p;
  const p = (async () => {
    const l = suivies(); if (!l.length) return [];
    const m = new Map((await tout("serie")).map(t => [t.id, t])), c = comptes(), r = []; let lus = 0;
    for (const f of l) {
      const t = m.get(f.id); if (!t) continue;
      const k = c[t.id];
      if (!k || (t.date || 0) > (k.date || 0) || (compteDe(t) || s).s.genre !== "xtream") {
        if (lus >= 12 || S !== s) { if (k && k.neuf) r.push(t); continue; }      // le reste au prochain passage
        lus++; let d; try { d = await s.details(t); } catch (e) { continue; }
        const n = d.episodes.length; c[t.id] = k ? {n: k.n, date: t.date || 0, neuf: Math.max(0, n - k.n)} : {n, date: t.date || 0, neuf: 0};
      }
      if (c[t.id].neuf) r.push(t);
    }
    if (place0("episodes") !== ici) return [];
    garde.ecrit(ici, c); nouveaux = {}; r.forEach(t => { nouveaux[t.id] = c[t.id].neuf; });
    return r;
  })().catch(() => []);
  chercheNeuf = {signe, quand: Date.now(), p}; return p;
}

/* --- Chaîne d'avant, et numéros à la télécommande --- */
let chaineVue = null, chaineAvant = null;
function retientChaine(t, v, rangs) { if (chaineVue && chaineVue.ici === courante && chaineVue.t.id !== t.id) chaineAvant = chaineVue; chaineVue = {t, v, rangs, ici: courante}; }
function revientChaine() { const a = chaineAvant; if (!a || a.ici !== courante) return avis("Pas encore de chaîne précédente."); direct(a.t, a.v, a.rangs); }
let chiffres = "", minuteurChiffres = 0;
const boiteNumero = () => { let e = $("numero"); if (!e) { e = el("div"); e.id = "numero"; document.body.appendChild(e); } return e; };
async function parNumero(n) {
  const {liste} = await lignesTV(), l = liste.find(t => versions(t).some(v => v.numero === n)); if (l) return l;
  return liste.some(t => versions(t).some(v => v.numero > 0)) ? null : liste[n - 1] || null;      // une liste sans numéros : la place dans la liste
}
function chiffre(c) {
  const f = enLecture;                         // dans un film, 5 va au milieu, 9 vers la fin
  if (f && !f.live) { if (f.duree && f.etat !== "ouverture") { vaA(f, f.duree * c / 10); boiteNumero().textContent = ""; boiteNumero().appendChild(el("b", "", c * 10 + " %")); boiteNumero().appendChild(el("span", "", duree(f.place))); boiteNumero().hidden = false; clearTimeout(minuteurDit); minuteurDit = setTimeout(() => { if (!chiffres) boiteNumero().hidden = true; }, 1500); } return; }
  if (!S || S.s.genre === "jellyfin") return;
  chiffres = (chiffres + c).slice(-5); const vu = chiffres, e = boiteNumero(); e.textContent = ""; e.hidden = false; e.appendChild(el("b", "", vu)); const nom = el("div", "coupe", ""); e.appendChild(nom);
  parNumero(+vu).then(t => { if (chiffres === vu) nom.textContent = t ? t.nom : T("Aucune chaîne à ce numéro"); }).catch(() => {});
  clearTimeout(minuteurChiffres); minuteurChiffres = setTimeout(ouvreNumero, 1900);
}
async function ouvreNumero() {
  clearTimeout(minuteurChiffres); const n = +chiffres; chiffres = "";
  let t = null; try { t = await parNumero(n); } catch (e) { /* liste absente */ }
  setTimeout(() => { if (!chiffres) boiteNumero().hidden = true; }, t ? 0 : 900);
  if (t && !dialogue) direct(t, prefere(t), (enLecture && enLecture.rangs && enLecture.rangs.indexOf(t) >= 0 ? enLecture.rangs : (await lignesTV()).liste));
}

