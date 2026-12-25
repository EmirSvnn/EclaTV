"use strict";
/* Accueil, chaînes, films, séries, fiches, acteurs et recherche. */
function dessineAffiche(c, t) {
  c.className += " affiche";
  const h = parseFloat(c.style.height);
  if (t.genre === "tuile") { const i = el("div", "image tuile", t.nom); i.style.height = (h - 1.4) + "rem"; c.appendChild(i); return; }
  const i = el("div", "image", t.image ? "" : t.nom);
  i.style.height = (h - 4.3) + "rem";
  peint(i, t.image);
  if (t.image) { const p = new Image(); p.onerror = () => { i.insertBefore(document.createTextNode(t.nom), i.firstChild); }; p.src = t.image; }
  if (t.note > 0 && R.notes) i.appendChild(el("div", "note", String(Math.round(t.note * 10) / 10).replace(".", langueApp === "en" ? "." : ",")));
  if (R.pastilles && (t.genre === "film" || t.genre === "serie")) { const z = (rayons[t.genre] || {}).pret, m = z && !ecran.seul ? z.image(t) : laMarque(t).image; if (m) i.appendChild(el("div", "note qualite", m)); }
  const r = reprises[cleTitre(t)];
  if (r && r.vu && t.genre === "film") i.appendChild(el("div", "note droite", "✓"));
  else if (r && r.duree && t.genre === "film") i.appendChild(barre(100 * r.place / r.duree));
  c.appendChild(i);
  const s = el("div", "sous"); s.style.top = (h - 3.3) + "rem"; s.appendChild(el("div", "coupe", t.nom)); s.appendChild(el("div", "coupe doux", t.role || t.an || ""));
  c.appendChild(s);
}
function barre(p) { const b = el("div", "barre"), v = el("i"); v.style.width = Math.max(0, Math.min(100, p)) + "%"; b.appendChild(v); return b; }
function logo(t) { const l = el("div", "logo", t.image ? "" : t.nom.replace(/[^A-Za-zÀ-ÿ0-9]/g, "").slice(0, 1)); peint(l, t.image); return l; }
const versions = t => t.versions || [t];
function enCeMoment(t) { for (const v of versions(t)) { const p = air[v.id]; if (p && p[1] + R.decalage * 60 > Date.now() / 1000) return {de: p[0] + R.decalage * 60, a: p[1] + R.decalage * 60, nom: p[2]}; } return null; }
function dessineChaine(c, t, i, court) {
  c.className += " chaine";
  if (R.numeros && !court && t.numero) c.appendChild(el("div", "numero doux", t.numero));
  c.appendChild(logo(t));
  const n = el("div", "nom"), p = enCeMoment(t);
  n.appendChild(el("div", "coupe", t.nom));
  if (p) { n.appendChild(el("div", "coupe doux petit", p.nom)); const b = barre(avance(p)); b.className += " fine"; n.appendChild(b); }
  c.appendChild(n);
  if (!court && versions(t).length > 1) Array.from(new Set(t.versions.map(v => qualite(v.nom).nom))).slice(0, 3).forEach(q => c.appendChild(el("span", "badge", q)));
  if (favoris[cleTitre(t)]) c.appendChild(el("span", "etoile", "★"));
}
function favori(t) {
  const k = cleTitre(t), tv = t.genre === "tv";
  if (favoris[k]) delete favoris[k]; else { favoris[k] = Object.assign({}, t, {quand: Date.now()}); delete favoris[k].episodes; }
  range.favoris();
  avis(favoris[k] ? (tv ? "Ajouté aux favoris" : "Ajouté à ta liste") : (tv ? "Retiré des favoris" : "Retiré de ta liste"));
}
const mesFavoris = g => Object.values(favoris).filter(t => t.genre === g).sort((a, b) => b.quand - a.quand);
const enCours = g => Object.values(reprises).filter(r => r.t && r.t.genre === g && !r.vu).sort((a, b) => b.quand - a.quand).map(r => r.t);
function menuChaine(t, apres) {
  choix(t.nom, [["Regarder", () => regarde(t)], [favoris[cleTitre(t)] ? "Retirer des favoris" : "Ajouter aux favoris", () => { favori(t); apres(); }], ["Programmes", () => carteChaine(t)],
    ["Enregistrer 1 heure", () => enregistre(t, (enCeMoment(t) || {}).nom || t.nom, Date.now() / 1000, Date.now() / 1000 + 3600)]]);
}

/* --- Rangées --- */
function rangees(rangs, o) {
  const haut = o.haut, x = o.x || 0, l = o.l || 80, vue = 52 - haut, cadre = place(el("div", "liste"), x, haut, l, vue); $("ecran").appendChild(cadre);
  const bande = el("div", "rangees"); cadre.appendChild(bande);
  let y = 0;
  const zones = [];
  if (o.tete) { const b = place(el("div", "rang"), 0, 0, l, o.tete.h); bande.appendChild(b); const z = o.tete.dessine(b); if (z) { z.haut0 = 0; zones.push(z); } y = o.tete.h; }
  rangs.filter(r => r.objets.length).forEach(r => {
    const g = r.objets[0].genre, tv = g === "tv", carte = g === "rencontre" || g === "match", h = tv ? 9 : carte ? 11 : 23, bloc = place(el("div", "rang"), 0, y, l, h + 3);
    bloc.appendChild(el("h2", "", r.nom)); bande.appendChild(bloc);
    const z = new Liste({parent: bloc, x: 0, y: 2.6, l: l - .2, h, cl: tv ? 22 : carte ? 27 : 13.3, ch: h, sens: "x", espace: tv || carte ? 1 : 0,
      dessine: tv || carte ? (c, t) => { if (tv) dessineChaine(c, t, 0, true); else dessineRencontre(c, t); c.style.height = (h - 2.2) + "rem"; c.style.top = "1rem"; c.style.left = (parseFloat(c.style.left) + .7) + "rem"; } : dessineAffiche,
      ok: t => tv ? regarde(t, r.objets) : carte ? ouvreRencontre(t) : fiche(t), long: t => { if (tv) menuChaine(t, () => z.redessine()); else if (!carte) { favori(t); z.redessine(); } }, clic: q => vise(q)});
    z.montre(r.objets, 0);
    z.haut0 = y;
    zones.push(z);
    y += h + 3.4;
  });
  const defile = j => { bande.style.transform = `translateY(${-Math.max(0, Math.min(zones[j].haut0, y - vue))}rem)`; };
  zones.touche = t => {
    const i = zones.indexOf(zone), j = i + (t === "bas" ? 1 : t === "haut" ? -1 : 0);
    if (i < 0 || j === i) return false;
    if (zones[j]) { vise(zones[j]); defile(j); return true; }
    return t === "bas";
  };
  zones.e = cadre;
  return zones;
}

/* --- Classements TMDB croisés avec l'abonnement --- */
let rayons = {};
async function biblio(genre) {
  const r = rayons[genre] = rayons[genre] || {};
  return r.biblio = r.biblio || (async () => { const g = {}; (await groupes(genre)).forEach(x => { g[x.id] = x.nom; }); return r.pret = new Biblio(await tout(genre), g); })().catch(e => { delete r.biblio; delete r.pret; throw e; });
}
async function rayon(genre, nom) {
  const r = rayons[genre] = rayons[genre] || {};
  if (r[nom]) return r[nom];
  const p = (async () => {
    const b = await biblio(genre), quoi = genre === "film" ? "movie" : "tv", an = new Date().getFullYear(), date = x => b.unique(b.titres.slice().sort(x));
    if (nom === "recents") return date((x, y) => y.date - x.date).filter(t => t.date);
    let l = [];
    if (cle("tmdb")) try {
      l = nom === "tendances" ? await Fiches.classement("/trending/" + quoi + "/week", 5, .5) : nom === "mieux" ? await Fiches.classement("/" + quoi + "/top_rated", 12, 7)
        : nom === "annee" ? await Fiches.classement("/discover/" + quoi, 6, 1, Object.assign({sort_by: "popularity.desc"}, genre === "film" ? {primary_release_year: an} : {first_air_date_year: an}))
        : await Fiches.classement("/discover/" + quoi, 12, 3, {sort_by: "popularity.desc", with_genres: nom});
      l = b.parmi(l);
    } catch (e) { avis(e.message); }
    if (typeof nom === "number") {               // un genre : TMDB d'abord, puis les catégories de la source qui portent ce nom
      const m = new RegExp("\\b(?:" + MOTS.GENRES[genre].find(g => g[0] === nom)[2] + ")\\b"), g = new Set((await groupes(genre)).filter(x => m.test(sansAccent(x.nom))).map(x => x.id)), deja = new Set(l);
      return b.unique(l.concat(b.titres.filter(t => g.has(t.groupe) && !deja.has(t)).sort((x, y) => y.date - x.date)), 600);
    }
    if (l.length) return b.unique(l);
    return nom === "mieux" ? date((x, y) => (y.note < 9.5 ? y.note : 0) - (x.note < 9.5 ? x.note : 0)).filter(t => t.note >= 5) : nom === "annee" ? date((x, y) => y.date - x.date).filter(t => t.an === an) : [];
  })();
  r[nom] = p;
  p.catch(() => { delete r[nom]; });
  return p;
}

/* --- Accueil --- */
async function accueil(mien) {
  const h = titre("Accueil"), attente = message("Chargement…");
  const sur = p => p.catch(() => []);
  const [tf, ts, rf, rs] = await Promise.all([sur(rayon("film", "tendances")), sur(rayon("serie", "tendances")), sur(rayon("film", "recents")), sur(rayon("serie", "recents"))]);
  if (!encore(mien)) return;
  const jour = await sur(lesRencontres()); if (!encore(mien)) return;
  attente.remove();
  const maintenant = Date.now() / 1000, une = (tf.length || ts.length ? [tf[0], ts[0], tf[1], ts[1], tf[2], ts[2]] : rf.slice(0, 5)).filter(Boolean);
  const dates = t => reprises[cleTitre(t)].quand;
  const rangs = [{nom: "Reprendre", objets: enCours("film").concat(enCours("serie")).sort((a, b) => dates(b) - dates(a)).slice(0, 30)}, {nom: "Chaînes favorites", objets: mesFavoris("tv")},
    {nom: "En direct et à venir", objets: jour.filter(x => x.a > maintenant && x.de < maintenant + 43200 && !x.encore).slice(0, 20)}, {nom: "Films en tendance", objets: tf}, {nom: "Séries en tendance", objets: ts},
    {nom: "Ma liste", objets: mesFavoris("film").concat(mesFavoris("serie"))}, {nom: "Films ajoutés récemment", objets: rf.slice(0, 60)}, {nom: "Séries ajoutées récemment", objets: rs.slice(0, 60)}];
  let place1 = 0, minuteur = 0, tour = 0;
  const tete = !une.length ? null : {h: 22, dessine(b) {
    const nom = el("h1", "une"), faits = el("div", "doux"), texte = el("p", "resume"), points = el("div", "points"); [nom, faits, texte, points].forEach(e => b.appendChild(e)); points.style.cssText = "position:absolute;left:.7rem;top:19.4rem";
    const montre = async i => {
      place1 = (i + une.length) % une.length;
      const t = une[place1], moi = ++tour;
      nom.textContent = t.nom; faits.textContent = [T(t.genre === "film" ? "Film" : "Série"), t.an || "", t.note ? "★ " + t.note : ""].filter(Boolean).join("  ·  "); texte.textContent = t.resume || "";
      points.textContent = une.map((x, k) => k === place1 ? "●" : "○").join(" ");
      let d = null; try { d = await Fiches.info(t); } catch (e) { /* sans fiche, le titre suffit */ }
      if (moi !== tour || !encore(mien)) return;
      if (d) { faits.textContent = [T(t.genre === "film" ? "Film" : "Série"), d.an || "", d.genres, d.notes ? "IMDb " + d.notes.imdb : d.note ? "TMDB " + d.note.toFixed(1) : ""].filter(Boolean).join("  ·  "); texte.textContent = d.resume; }
      if (!enLecture && ecran.nom === "accueil" && !ecran.fiche) fond((d && d.fond) || "");
    };
    const z = boutons(b, .7, 14.2, [["Voir la fiche", () => fiche(une[place1])], ["Ajouter à ma liste", () => favori(une[place1])], ["‹", () => montre(place1 - 1)], ["›", () => montre(place1 + 1)]]);
    montre(0);
    if (!R.calme) minuteur = setInterval(() => { if (zone === z && z.i === 0 && !enLecture && !dialogue) montre(place1 + 1); }, 12000);
    ecran.quitte = () => clearInterval(minuteur);
    return z;
  }};
  if (tete) h.remove();
  const z = rangees(rangs, {haut: tete ? 0 : 4.6, tete});
  ecran.touche = z.touche;
  if (!z.length) { message("Tes favoris et ce que tu commences à regarder s'afficheront ici."); return vise(boutons($("ecran"), 0, 11, [["Voir les chaînes", () => va("tv")]])); }
  vise(z[0]);
}

/* --- Recherche --- */
let mots = "";
async function cherche(mien) {
  titre("Rechercher");
  const tete = boutons($("ecran"), 0, 4.4, [[mots ? "« " + mots.slice(0, 40) + " »  ·  " + T("changer") : "Taper un nom", async () => { const t = await saisie("Chaîne, film, série ou émission", mots); if (t !== null) { mots = t.trim(); va("cherche"); } }]]);
  vise(tete);
  if (!mots) return;
  const attente = message("Recherche…", 0, 11), voulu = sansAccent(mots).split(/\s+/);
  const garde1 = l => l.filter(t => voulu.every(m => sansAccent(t.nom).indexOf(m) >= 0)).sort((a, b) => a.nom.length - b.nom.length).slice(0, 80);
  const [tv, film, serie, emissions] = await Promise.all([lignesTV().then(l => garde1(l.liste)).catch(() => []), tout("film").then(garde1).catch(() => []), tout("serie").then(garde1).catch(() => []), chercheEmissions(voulu).catch(() => [])]);
  if (!encore(mien)) return;
  attente.remove();
  const z = rangees([{nom: T("Chaînes") + "  ·  " + tv.length, objets: tv}, {nom: T("Films") + "  ·  " + film.length, objets: film}, {nom: T("Séries") + "  ·  " + serie.length, objets: serie}, {nom: T("Dans le guide") + "  ·  " + emissions.length, objets: emissions}], {haut: 10});
  ecran.touche = t => t === "haut" && zone === z[0] ? vise(tete) : t === "bas" && zone === tete ? vise(z[0]) || true : z.touche(t);
  if (z.length) vise(z[0]); else message("Rien à ce nom dans ta source.", 0, 11);
}

/* --- TV, Films, Séries : catégories à gauche, contenu à droite --- */
async function parcours(genre) {
  const mien = essai, m = memoire[genre] = memoire[genre] || {cat: "", case: 0}, tv = genre === "tv";
  titre({tv: "TV", film: "Films", serie: "Séries"}[genre]);
  const compte = el("div", "compte"); $("ecran").appendChild(compte);
  const attente = message("Chargement…");
  let g;
  try { g = await groupes(genre); } catch (e) { if (encore(mien)) attente.textContent = e.message; return; }
  if (!encore(mien)) return;
  attente.remove();
  const rayonne = (id, nom) => ({id, nom, charge: () => rayon(genre, id)});
  const cats = tv ? [{id: "favoris", nom: "Favoris", vide: "Un appui long sur OK ajoute une chaîne ici.", charge: async () => mesFavoris("tv")}, {id: "recentes", nom: "Récentes", vide: "Les dernières chaînes regardées.", charge: async () => { const {par} = await lignesTV(); return Array.from(new Set(garde.lit(place0("recentes"), []).map(i => par.get(i)).filter(Boolean))); }}, {id: "tout", nom: "Toutes les chaînes", charge: async () => (await lignesTV()).liste}]
    : [{id: "decouvrir", nom: "À découvrir"}, rayonne("mieux", "Les mieux notés"), rayonne("annee", "Sortis cette année"),
      {id: "genres", nom: "Genres", charge: async () => MOTS.GENRES[genre].map(x => ({genre: "tuile", id: x[0], nom: T(x[1])}))}, rayonne("recents", "Récemment ajoutés"),
      {id: "reprendre", nom: "Reprendre", vide: "Ce que tu commences à regarder s'affichera ici.", charge: async () => enCours(genre)}, {id: "liste", nom: "Ma liste", vide: "Un appui long sur OK ajoute un titre ici.", charge: async () => mesFavoris(genre)},
      {id: "tout", nom: genre === "film" ? "Tous les films" : "Toutes les séries", charge: () => tout(genre)}];
  g.forEach(x => cats.push({id: "c:" + x.id, nom: x.nom, brut: x, charge: async () => { const l = await S.contenu(genre, x.id); return tv ? ordonne(range1(l)) : l; }}));
  let note = null, demandee = 0, minuteur = 0, affichee = null, charge1 = false, rang = null;
  const liste = new Liste({parent: $("ecran"), x: 0, y: 5, l: 19, h: 46.5, cl: 19, ch: 4, espace: .4,
    dessine(c, o) { c.className += " texte"; c.appendChild(el("div", "coupe", o.nom)); },
    survol(o) { m.cat = o.id; clearTimeout(minuteur); if (affichee !== o) minuteur = setTimeout(() => montre(o, 0), 300); },
    ok(o) { clearTimeout(minuteur); if (affichee === o && !charge1) entreDroite(); else montre(o, 0, true); }, long(o) { if (o.brut) menuCategorie(genre, o.brut); }, clic(l) { vise(l); }});
  const droite = new Liste(tv ? {parent: $("ecran"), x: 20.5, y: 5, l: 33, h: 46.5, cl: 33, ch: 5.2, espace: .5, dessine: dessineChaine, survol: apercu, ok: t => regarde(t, droite.objets), long: t => menuChaine(t, () => droite.redessine()), clic: l => vise(l)}
    : {parent: $("ecran"), x: 20, y: 4.6, l: 59.8, h: 47.4, cl: 11.9, ch: 21.6, colonnes: 5, dessine: dessineAffiche, ok: t => t.genre === "tuile" ? montre({id: "genre", nom: t.nom, retour: "genres", charge: () => rayon(genre, t.id)}, 0, true) : fiche(t), long: t => { if (t.genre !== "tuile") { favori(t); droite.redessine(); } }, clic: l => vise(l)});
  const bouge = droite.bouge; droite.bouge = function (t) { const r = bouge.call(this, t); m.case = this.i; return r; };
  const entreDroite = () => vise(rang ? rang[0] : droite);
  function range2() { if (note) note.remove(); note = null; if (rang) rang.e.remove(); rang = null; }
  async function montre(o, i, entrer) {
    affichee = o; charge1 = true; ecran.seul = !!o.brut || o.id === "tout";       // une case par version dans les catégories de la source
    const moi = ++demandee, x = tv ? 22 : 21;
    range2();
    note = message("Chargement…", x, 6);
    droite.montre([]); compte.textContent = "";
    const bon = () => moi === demandee && encore(mien);
    let l;
    try {
      if (o.id === "decouvrir") {
        const lots = []; for (const n of ["tendances", "mieux", "annee", "recents"]) { lots.push(await rayon(genre, n)); if (!bon()) return; }
        range2(); charge1 = false;
        rang = rangees([["En tendance cette semaine", 0], ["Les mieux notés", 1], ["Sortis cette année", 2], ["Récemment ajoutés", 3]].map(r => ({nom: r[0], objets: lots[r[1]].slice(0, 60)})), {haut: 4.6, x: 19.6, l: 60.2});
        if (!rang.length) { range2(); note = message("Rien à montrer ici pour l'instant.", x, 6); } else if (entrer) vise(rang[0]);
        return;
      }
      l = await o.charge();
    } catch (e) { if (bon()) { charge1 = false; note.textContent = e.message; } return; }
    if (!bon()) return;
    if (R.cacheVus && genre === "film" && o.id !== "liste" && o.id !== "reprendre") l = l.filter(t => !(reprises[cleTitre(t)] || {}).vu);
    charge1 = false;
    note.textContent = l.length ? "" : T(o.vide || "Rien à montrer ici pour l'instant.");
    droite.montre(l, i); m.case = droite.i;
    compte.textContent = l.length && o.id !== "genres" ? (o.id === "genre" ? o.nom + "  ·  " : "") + l.length + " " + T({tv: l.length > 1 ? "chaînes" : "chaîne", film: l.length > 1 ? "films" : "film", serie: l.length > 1 ? "séries" : "série"}[genre]) : "";
    if (tv && l.length) apercu(droite.objet);
    if (entrer) vise(droite);
  }
  let volet = null, minuteurGuide = 0;
  function apercu(t) {
    if (!volet) { volet = el("div"); volet.id = "apercu"; place(volet, 55.5, 5.3, 24, 44); $("ecran").appendChild(volet); }
    volet.textContent = "";
    volet.appendChild(logo(t)); volet.appendChild(el("h2", "", t.nom));
    const ici = el("div"); volet.appendChild(ici);
    clearTimeout(minuteurGuide);
    minuteurGuide = setTimeout(async () => {
      const p = (await programmes(t)).filter(x => x.a > Date.now() / 1000);
      if (droite.objet !== t || !ici.isConnected) return;
      p.slice(0, 5).forEach((x, i) => { const d = el("div", "prog"); d.appendChild(el("b", "", heure(x.de) + "  ")); d.appendChild(document.createTextNode(x.nom)); if (!i && x.de < Date.now() / 1000) d.appendChild(barre(avance(x))); ici.appendChild(d); });
      if (!p.length) ici.appendChild(el("div", "doux", "Pas de programme connu."));
    }, 350);
  }
  ecran.touche = t => {
    if (zone === liste) return t === "droite" ? (charge1 ? true : entreDroite() || true) : false;
    if (t === "gauche") { if (affichee.retour) { montre(cats.find(c => c.id === affichee.retour), 0, true); return true; } return vise(liste); }
    return rang ? rang.touche(t) : false;
  };
  ecran.retour = () => { if (affichee && affichee.retour) return montre(cats.find(c => c.id === affichee.retour), 0, true); vise(zone === liste ? menu : liste); if (zone === menu) ecran.retour = null; };
  ecran.revient = () => { if (rang) { rang.forEach(z => z.redessine()); return vise(rang.includes(ecran.derniereZone) ? ecran.derniereZone : rang[0]); } if (affichee.id === "favoris" || affichee.id === "recentes" || affichee.id === "reprendre" || affichee.id === "liste") return montre(affichee, m.case, true); droite.redessine(); vise(droite.objets.length ? droite : liste); };
  ecran.rafraichit = () => { if (tv) droite.redessine(); };
  let d = cats.findIndex(c => c.id === m.cat);
  if (d < 0) d = tv ? (mesFavoris("tv").length ? 0 : Math.min(cats.length - 1, 3)) : 0;
  liste.montre(cats, d);
  affichee = cats[d];
  vise(liste);
  clearTimeout(minuteur);
  montre(cats[d], m.case);
}
function menuCategorie(genre, g) {
  const k = genre + ":" + g.id, v = verrous(), ferme = v[k] === undefined ? ADULTE.test(sansAccent(g.nom)) : v[k];
  const applique = () => { visibles = {}; rayons = {}; rencontres = null; va(genre); };
  choix(g.nom, [["Masquer cette catégorie", () => { masques[k] = g.nom; range.masques(); applique(); }],
    [ferme ? "Ne plus verrouiller" : "Verrouiller avec le code parental", () => { if (!codeParental) return avis("Crée d'abord un code dans Réglages › Profils et code."); demandeCode(() => { v[k] = !ferme; garde.ecrit("verrous:" + courante, v); applique(); }); }], ["Annuler", () => {}]]);
}

/* --- Pages posées par-dessus : fiche et acteur --- */
function pose() {
  const avant = {ecran, zone, noeuds: Array.from($("ecran").childNodes).filter(n => n.style.display !== "none"), fond: $("fond").style.backgroundImage, scene: $("fond").classList.contains("scene")};
  avant.noeuds.forEach(n => { n.style.display = "none"; });
  avant.ecran.derniereZone = zone;
  const b = place(el("div", "fiche"), 0, 0, 80, 52); b.style.position = "absolute"; $("ecran").appendChild(b);
  ecran = {nom: avant.ecran.nom, fiche: true, quitte: avant.ecran.quitte, b, avant, retour() {
    b.remove();
    avant.noeuds.forEach(n => { n.style.display = ""; });
    ecran = avant.ecran; $("fond").style.backgroundImage = avant.fond; $("fond").classList.toggle("scene", avant.scene);
    if (ecran.revient) ecran.revient(); else { if (avant.zone.redessine) avant.zone.redessine(); vise(avant.zone); }
  }};
  return ecran;
}
/* Langues, taille et format lus au début de la vidéo, si l'abonnement a une connexion libre. */
const formats = {}; let formatEnCours = null, numeroFormat = 0;
function formatRecu(d) {
  const f = formatEnCours; if (!f || d.id !== f.id) return;
  formatEnCours = null;
  if (d.video || d.octets || (d.sons || []).length) formats[f.cle] = d;
  f.fini(d);
}
async function litFormat(x, fini) {
  const k = x.urls && x.urls[0]; if (!k) return;
  if (formats[k]) return fini(formats[k]);
  const moi = formatEnCours = {id: ++numeroFormat, cle: k, fini};
  await new Promise(r => setTimeout(r, 700));             // une fiche seulement survolée ne lit rien
  if (formatEnCours !== moi || !R.langues) return;
  const pris = (enLecture && !enLecture.video ? 1 : 0) + videos.filter(v => v.etat === "actif").length;
  if (S && S.connexions && pris >= S.connexions) return;
  let u = k; if (/^stalker:/.test(k)) try { u = await S.resout(k); } catch (e) { return; }
  if (formatEnCours === moi) Natif.format(moi.id, u, x.agent || "");
}
function finFormat() { if (formatEnCours) { formatEnCours = null; Natif.finFormat(); } }
const image4K = d => d.l > 3000 || d.h > 1600 ? "4K" : d.l > 1800 || d.h > 1000 ? "Full HD" : d.l > 1200 || d.h > 700 ? "HD" : d.h > 0 ? "SD" : "";
function nomVersion(t) { const m = laMarque(t), n = m.langue === "multi" ? T("Multi-langues") : m.langue === "vost" ? T("Sous-titré") : m.langue ? nomLangue(m.langue) : T("Standard"); return n + (m.image ? "  " + m.image : ""); }

function fiche(t) {
  const moi = pose(), b = moi.b, film = t.genre === "film";
  const image1 = el("div", "image"); peint(image1, t.image || "eclatv.svg"); if (!t.image) image1.style.backgroundSize = "40%"; b.appendChild(image1);
  const dit = el("div", "dit"); b.appendChild(dit);
  const nom = el("h1", "coupe", t.nom), faits = el("div", "doux", t.an || ""), notes = el("div", "notes"), texte = el("p", "", "Chargement…"), gens = el("div", "doux coupe"), pistes = el("div", "pistes"); [nom, faits, notes, pistes, texte, gens].forEach(e => dit.appendChild(e));
  let vers = null, d = null, info = null, actions = null, saisons = null, episodes = null, cast = null, saison = -1; const textes = {};
  moi.dessine = garder => {
    const i = garder && actions ? actions.i : 0, avait = !actions || zone === actions || zone === moi.avant.zone;
    if (actions) actions.e.remove();
    const r = reprises[cleTitre(t)], l = [];
    if (film) {
      if (r && r.place > 30 && !r.vu) l.push([T("Reprendre à {0}", duree(r.place)), () => joue(t, null, null, r.place)], ["Depuis le début", () => joue(t, null, null, 0)]);
      else l.push([r && r.vu ? "Revoir" : "Lecture", () => joue(t, null, null, 0)]);
    } else if (d && d.episodes.length) {
      const e = suite(), p = reprises["episode:" + e.id];
      l.push([T(p && p.place > 30 && !p.vu ? "Reprendre" : "Lecture") + " " + T("S{0}:É{1}", e.saison, e.numero), () => joue(t, e, d.episodes, p && !p.vu ? p.place : 0)]);
    }
    const ba = (info && info.ba) || (d && d.ba);
    if (ba) l.push(["Bande-annonce", () => { if (!Natif.ouvrir("https://www.youtube.com/watch?v=" + String(ba).replace(/^.*[=/]/, ""))) avis("YouTube n'est pas installé."); }]);
    l.push([favoris[cleTitre(t)] ? "Dans ma liste ✓" : "Ma liste", () => { favori(t); moi.dessine(true); }], ["Plus…", plus]);
    actions = boutons(b, 21, vers ? 21.4 : 24.5, l, 0, 58.5);
    actions.i = Math.min(i, l.length - 1); actions.suit();
    if (avait) vise(actions);
  };
  function plus() {
    const r = reprises[cleTitre(t)], l = [];
    if (film) l.push([r && r.vu ? "Marquer comme non vu" : "Marquer comme vu", () => { if (r && r.vu) delete reprises[cleTitre(t)]; else reprises[cleTitre(t)] = {place: 0, duree: 0, vu: true, quand: Date.now(), t}; range.reprises(); moi.dessine(true); }], ["Télécharger", () => telecharge(t, null)]);
    else if (episodes) l.push(["Marquer la saison comme vue", () => { episodes.objets.forEach(e => { reprises["episode:" + e.id] = {place: 0, duree: 0, vu: true, quand: Date.now()}; }); range.reprises(); moi.dessine(true); episodes.redessine(); }], ["Télécharger la saison", () => episodes.objets.forEach(e => telecharge(t, e, true))]);
    if (!film && info && info.acteurs.length) l.push(["Acteurs", () => choix("Acteurs", info.acteurs.map(a => [a.nom, () => acteur(a), a.role.slice(0, 22)]))]);
    l.push(["Corriger le titre", async () => { const n = await saisie("Vrai titre, avec l'année si tu la connais", t.nom + (t.an ? " (" + t.an + ")" : "")); if (n) { const c = titreNet(n); info = null; cherche1({genre: t.genre, nom: c.nom, an: c.an}); } }], ["Retour", () => ecran.retour()]);
    choix(t.nom, l);
  }
  const suite = () => {
    const vus = d.episodes.map(e => reprises["episode:" + e.id]); let i = -1, q = 0;
    vus.forEach((r, k) => { if (r && r.quand >= q) { q = r.quand; i = k; } });
    return i < 0 ? d.episodes[0] : vus[i].vu ? d.episodes[i + 1] || d.episodes[0] : d.episodes[i];
  };
  moi.revient = () => { moi.dessine(); if (episodes) episodes.redessine(); vise(actions); };
  moi.touche = k => {
    const o = [actions, vers, saisons, episodes, cast].filter(Boolean), i = o.indexOf(zone), j = i + (k === "bas" ? 1 : k === "haut" ? -1 : 0);
    if (i >= 0 && j !== i && o[j]) vise(o[j]);
    return true;                               // le menu de gauche ne s'atteint qu'avec Retour
  };
  function remplit() {
    const x = info || {}, y = d || {}, min = x.minutes || Math.round((y.duree || 0) / 60), virgule = v => String(v).replace(".", langueApp === "en" ? "." : ",");
    if (x.nom) nom.textContent = x.nom;
    if (!t.image && (x.image || y.image)) { image1.style.backgroundSize = ""; peint(image1, x.image || y.image); }
    if (x.fond || y.fond) fond(x.fond || y.fond);
    const n = y.episodes ? new Set(y.episodes.map(e => e.saison)).size : 0;
    faits.textContent = [x.an || t.an || "", film && min ? (min >= 60 ? Math.floor(min / 60) + " h " + ("0" + min % 60).slice(-2) : min + " min") : "", film && min ? T("Fin à {0}", heure(Date.now() / 1000 + min * 60)) : "", !film && n ? T(n > 1 ? "{0} saisons" : "{0} saison", n) : "", x.genres || y.genres].filter(Boolean).join("  ·  ");
    notes.textContent = "";
    [[x.notes && "IMDb  " + virgule(x.notes.imdb) + "/10", "imdb"], [x.rt && "Rotten Tomatoes  " + x.rt, ""], [x.note && "TMDB  " + virgule(x.note.toFixed(1)) + "/10", ""], [!x.note && t.note && T("Note de la source") + "  " + virgule(t.note) + "/10", ""]].forEach(v => { if (v[0]) notes.appendChild(el("span", v[1], v[0])); });
    texte.textContent = x.resume || y.resume || y.erreur || (d ? T("Pas de résumé pour ce titre.") : T("Chargement…"));
    gens.textContent = [(x.realisateur || y.realisateur) && T(film ? "Réalisation : {0}" : "Création : {0}", x.realisateur || y.realisateur), !x.acteurs && y.acteurs && T("Avec : {0}", y.acteurs)].filter(Boolean).join("   ·   ");
    if (film && x.acteurs && x.acteurs.length && !cast) {
      cast = new Liste({parent: b, x: 20.3, y: 30.4, l: 59.5, h: 21.1, cl: 10.6, ch: 20.5, sens: "x", dessine: dessineAffiche, ok: a => acteur(a), clic: z => vise(z)});
      cast.montre(x.acteurs, 0);
    }
    moi.dessine(true);
  }
  function montreSaison(n, i) {
    saison = n; episodes.montre(d.episodes.filter(e => e.saison === n), i || 0);
    if (info && info.tmdb && !textes[n]) Fiches.saison(info.tmdb, n).then(x => { textes[n] = x; if (saison === n && b.isConnected) episodes.redessine(); }).catch(() => {});
  }
  const montreFormat = f => {
    if (!b.isConnected) return;
    const s = nomsLangues(f.sons), x = nomsLangues(f.textes), q = [/^4K/.test(image4K(f)) ? "4K" : "", f.hdr, f.atmos ? "Dolby Atmos" : "", f.octets > 5e7 ? T("{0} Go", (f.octets / 1e9).toFixed(2).replace(".", langueApp === "en" ? "." : ",")) : ""].filter(Boolean);
    const l = l1 => l1.length > 5 ? l1.slice(0, 5).join(" · ") + " +" + (l1.length - 5) : l1.join(" · "); pistes.textContent = "";
    [s.length && T("Audio : {0}", l(s)), x.length && T("Sous-titres : {0}", l(x)), q.join("  ·  ")].forEach(y => { if (y) pistes.appendChild(el("span", "", y)); });
  };
  const quitte1 = moi.retour; moi.retour = () => { finFormat(); quitte1(); };
  if (film) litFormat(t, montreFormat);
  biblio(t.genre).then(z => {
    const l = z.versions(t).slice(0, 12); if (!b.isConnected || l.length < 2) return;
    const noms = l.map(nomVersion), noms2 = noms.map((n, i) => { const k = noms.slice(0, i).filter(y => y === n).length; return n + (k ? "  " + (k + 1) : ""); }), ici = Math.max(0, l.findIndex(x => x.id === t.id));
    b.classList.add("versions"); const e = el("div", "doux", "Version"); e.style.cssText = "position:absolute;left:21rem;top:27.1rem"; b.appendChild(e);
    vers = new Liste({parent: b, x: 27, y: 26.4, l: 52.5, h: 3.4, cl: Math.max(11, ...noms2.map(n => n.length * .72 + 4)), ch: 3.4, sens: "x", espace: .8,
      dessine(c, x, i) { c.className += " bouton saison" + (i === ici ? " pris" : ""); c.textContent = (i === ici ? "✓ " : "") + noms2[i]; }, ok(x) { if (x.id !== t.id) { ecran.retour(); fiche(x); } }, clic(z1) { vise(z1); }});
    vers.montre(l, ici); moi.dessine(true);
  }).catch(() => {});
  const cherche1 = async c => { try { info = await Fiches.info(c, d); } catch (e) { info = null; } if (b.isConnected && info) { remplit(); if (episodes && saison >= 0) montreSaison(saison, episodes.i); } };
  moi.dessine();
  (async () => {
    try { d = await S.details(t); } catch (e) { d = {resume: "", episodes: [], erreur: e.message}; }
    if (!b.isConnected) return;
    if (!film && d.episodes.length) {
      litFormat(suite(), montreFormat);
      const nums = Array.from(new Set(d.episodes.map(e => e.saison))), la = suite();
      saisons = new Liste({parent: b, x: 21, y: 30.4, l: 58, h: 3.6, cl: 11, ch: 3.6, sens: "x", espace: .8, dessine(c, n) { c.className += " bouton saison"; c.textContent = n ? T("Saison {0}", n) : T("Spéciaux"); }, survol(n) { if (n !== saison) montreSaison(n); }, ok() { vise(episodes); }, clic(z) { vise(z); }});
      episodes = new Liste({parent: b, x: 21, y: 34.8, l: 58, h: 16.8, cl: 58, ch: 5.8, espace: .4, dessine(c, e) {
        const r = reprises["episode:" + e.id], x = (textes[e.saison] || {})[e.numero] || {}, cache = R.spoil && !(r && r.vu); c.className += " episode";
        const net = e.nom.replace(/^.*S\d+\s*E\d+[\s:._-]*/i, "").trim();
        c.appendChild(el("div", "coupe", e.numero + ".  " + (cache ? T("Épisode {0}", e.numero) : x.nom || net || T("Épisode {0}", e.numero)) + (r && r.vu ? "   ✓" : "")));
        c.appendChild(el("div", "coupe doux petit", cache ? "Résumé caché jusqu'à ce que tu l'aies vu." : e.resume || x.resume || ""));
        if (r && !r.vu && r.duree) c.appendChild(barre(100 * r.place / r.duree));
      }, ok(e) { const r = reprises["episode:" + e.id]; joue(t, e, d.episodes, r && !r.vu ? r.place : 0); }, long(e) {
        const r = reprises["episode:" + e.id];
        choix(T("Épisode {0}", e.numero), [["Depuis le début", () => joue(t, e, d.episodes, 0)], [r && r.vu ? "Marquer comme non vu" : "Marquer comme vu", () => { if (r && r.vu) delete reprises["episode:" + e.id]; else reprises["episode:" + e.id] = {place: 0, duree: 0, vu: true, quand: Date.now()}; range.reprises(); episodes.redessine(); moi.dessine(true); }], ["Télécharger", () => telecharge(t, e)]]);
      }, clic(z) { vise(z); }});
      saisons.montre(nums, nums.indexOf(la.saison));
      montreSaison(la.saison, d.episodes.filter(e => e.saison === la.saison).indexOf(la));
    }
    remplit();
    if (cle("tmdb")) cherche1(t);
  })();
}
async function acteur(a) {
  const moi = pose(), b = moi.b;
  const photo = el("div", "image petite"); peint(photo, a.image); b.appendChild(photo);
  const dit = el("div", "dit"); dit.style.left = "14rem"; b.appendChild(dit);
  const faits = el("div", "doux"), texte = el("p", "", "Recherche dans ton abonnement…"); [el("h1", "", a.nom), faits, texte].forEach(e => dit.appendChild(e));
  zone = RIEN;
  moi.touche = () => true;
  let p, l;
  try {
    p = await Fiches.acteur(a.id); const [f, s] = await Promise.all([biblio("film"), biblio("serie")]);
    l = []; p.roles.forEach(r => { const t = (r.genre === "film" ? f : s).trouve(r); if (t && l.indexOf(t) < 0) l.push(t); });
  } catch (e) { if (b.isConnected) texte.textContent = e.message; return; }
  if (!b.isConnected || ecran !== moi) return;
  faits.textContent = [p.ne, p.lieu].filter(Boolean).join("  ·  "); texte.textContent = p.texte;
  const n = el("div", "doux", l.length ? T(l.length > 1 ? "{0} titres dans ton abonnement" : "{0} titre dans ton abonnement", l.length) : T("Aucun autre titre avec cette personne dans ton abonnement.")); n.style.cssText = "position:absolute;left:0;top:19rem"; b.appendChild(n);
  if (!l.length) return;
  const g = new Liste({parent: b, x: -.7, y: 21, l: 80.5, h: 31, cl: 11.4, ch: 21, colonnes: 7, dessine: dessineAffiche, ok: t => fiche(t), long: t => favori(t), clic: z => vise(z)});
  g.montre(l, 0); moi.revient = () => vise(g); vise(g);
}
