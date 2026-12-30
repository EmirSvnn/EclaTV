"use strict";
/* Accueil, chaînes, films, séries, fiches, acteurs et recherche. */
function dessineAffiche(c, t) {
  c.className += " affiche";
  const h = parseFloat(c.style.height);
  if (t.genre === "tuile") { const i = el("div", "image tuile", t.nom); i.style.height = (h - 1.4) + "rem"; c.appendChild(i); return; }
  const i = el("div", "image", t.nom), haute = t.genre === "saga";
  const nu = this && this.nu;                 // sous la vitrine, le titre est déjà écrit en grand
  const petits = t.genre === "film" || t.genre === "serie", sous1 = [];
  i.style.height = (h - (nu ? petits ? 3.2 : 1.4 : 4.3)) + "rem";
  poseImage(i, afficheDe(t));
  if (t.note > 0 && R.notes) sous1.push(el("b", "etoiles", "★ " + String(Math.round(t.note * 10) / 10).replace(".", langueApp === "en" ? "." : ",")));
  if (R.pastilles && petits) { const z = (rayons[t.genre] || {}).pret, m = z && !ecran.seul ? z.image(t) : laMarque(t).image; if (m) sous1.push(el("b", "or", m.replace("Dolby Vision", "DV"))); }      // sous l'image : l'affiche reste entière
  if (t.genre === "serie" && nouveaux[t.id]) i.appendChild(el("div", "note neuf", nouveaux[t.id] > 1 ? T("{0} nouveaux", nouveaux[t.id]) : "Nouveau"));
  const r = reprises[cleTitre(t)];
  if (r && r.vu && t.genre === "film") i.appendChild(el("div", "note droite", "✓"));
  else if (r && r.duree && t.genre === "film") i.appendChild(barre(100 * r.place / r.duree));
  c.appendChild(i);
  if (nu) { if (sous1.length) { const s = el("div", "sous faits1"); s.style.top = (h - 2.1) + "rem"; sous1.forEach(x => s.appendChild(x)); c.appendChild(s); } return; }
  const s = el("div", "sous"), d1 = el("div", "coupe doux", haute ? T("{0} films", t.films.length) : t.role || t.an || ""); s.style.top = (h - 3.3) + "rem"; s.appendChild(el("div", "coupe", t.nom)); sous1.forEach(x => { d1.appendChild(document.createTextNode("  ")); d1.appendChild(x); }); s.appendChild(d1);
  c.appendChild(s);
}
function barre(p) { const b = el("div", "barre"), v = el("i"); v.style.width = Math.max(0, Math.min(100, p)) + "%"; b.appendChild(v); return b; }
/* Le Top 10 : un grand chiffre, puis l'affiche. */
function dessineTop(c, t, i) {
  dessineAffiche.call(this, c, t);
  c.className += " top"; const n = el("div", "rangtop" + (i > 8 ? " dix" : ""), String(i + 1)); c.insertBefore(n, c.firstChild);
}
function logo(t) {
  const l = el("div", "logo"), lettre = () => { l.textContent = lisible(t.nom).replace(/^[^A-Za-zÀ-ÿ0-9]*[A-Z]{2,3}\s*[|:\-\])]\s*/, "").replace(/[^A-Za-zÀ-ÿ0-9]/g, "").slice(0, 1); };
  poseImage(l, t.image, () => { lettre(); if (t.genre === "tv") logoSecours(t).then(u => { if (u) { t.image = u; l.textContent = ""; poseImage(l, u, lettre); } }).catch(() => {}); });
  return l;
}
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
const mesFavoris = g => { const l = Object.values(favoris).filter(t => t.genre === g).sort((a, b) => b.quand - a.quand); if (g === "tv") l.forEach(nommeChaine); return g === "tv" ? arrange(l, ordres["c:*favoris"], cleDans(ordres["c:*favoris"])) : l; };
const enCours = g => Object.values(reprises).filter(r => r.t && r.t.genre === g && !r.vu && !r.cache).sort((a, b) => b.quand - a.quand).map(r => r.t);
function menuChaine(t, apres) {
  const ici = () => va(ecran.nom);
  choix(t.nom, [["Regarder", () => regarde(t)], [favoris[cleTitre(t)] ? "Retirer des favoris" : "Ajouter aux favoris", () => { favori(t); apres(); }], ["Programmes", () => carteChaine(t)],
    ["Enregistrer 1 heure", () => enregistre(t, (enCeMoment(t) || {}).nom || t.nom, Date.now() / 1000, Date.now() / 1000 + 3600)], ["Ouvrir en multi-écran", () => ouvreMulti(t, null)], ["Renommer", () => renomme(versions(t).map(v => "tv:" + v.id), t.reel || t.nom, t.nom, ici)]]);
}

/* --- La vitrine : tout ce qu'on sait du titre visé, sans l'ouvrir --- */
const virgule1 = v => String(Math.round(v * 10) / 10).replace(".", langueApp === "en" ? "." : ",");
const minutes1 = m => m >= 60 ? Math.floor(m / 60) + " h " + ("0" + m % 60).slice(-2) : m + " min";
function faitVitrine(x, y, l, court) {
  const v = place(el("div", "vitrine" + (court ? " court" : "")), x, y, l, court ? 11.6 : 15), haut = el("div", "enseigne"), faits = el("div", "faits"), texte = el("p", "resume"); [haut, faits, texte].forEach(e => v.appendChild(e)); $("ecran").appendChild(v);
  const ici = ecran; let vu = null, attente = 0;
  const lesFaits = l1 => { faits.textContent = ""; l1.forEach(f => { if (f) faits.appendChild(Array.isArray(f) ? el("span", f[1], f[0]) : el("span", "", f)); }); };
  const nomme = n => { haut.textContent = ""; haut.appendChild(el("h1", "coupe", n)); };
  return {e: v, montre(t) {
    if (!t || t === vu) return;
    vu = t; clearTimeout(attente);
    const g = t.genre, seul = g === "film" || g === "serie", r = seul && reprises[cleTitre(t)];
    nomme(t.nom || (t.a ? t.a.nom + " – " + t.b.nom : ""));
    texte.textContent = "";
    if (!seul) {
      if (ecran === ici) fond("");
      const p = g === "tv" && enCeMoment(t), direct = x1 => x1.de <= Date.now() / 1000 && x1.a > Date.now() / 1000;
      lesFaits(g === "tv" ? [p ? heure(p.de) + " – " + heure(p.a) : ""] : g === "tuile" ? [T(t.aide || "")] : g === "saga" ? [T("{0} films", t.films.length), [t.films[0].an, t.films[t.films.length - 1].an].filter(Boolean).join(" – ")] : [t.competition || (t.sport ? Sport.nom(t.sport) : ""), t.de ? (direct(t) ? T("En direct") : jourDe(t.de) + " " + heure(t.de)) : t.debut ? jourDe(t.debut) + (t.aFixer ? "" : " " + heure(t.debut)) : ""]);
      if (p) texte.textContent = p.nom;
      return;
    }
    const m = marques1(t);
    lesFaits([t.note ? ["★ " + virgule1(t.note), "etoiles"] : "", t.an || "", m ? [m, "or"] : ""]);
    attente = setTimeout(async () => {                    // en passant vite, rien n'est demandé
      let d = null; try { d = await Fiches.info(t, null, true); } catch (e) { /* sans fiche, le nom suffit */ }
      if (vu !== t || !v.isConnected) return;
      if (!d) { if (ecran === ici && !enLecture) fond(""); texte.textContent = t.resume || ""; return; }
      const reste = r && !r.vu && r.duree > r.place ? T("Reste {0}", minutes1(Math.max(1, Math.round((r.duree - r.place) / 60)))) : "";
      lesFaits([d.note || t.note ? ["★ " + virgule1(d.note || t.note), "etoiles"] : "", d.an || t.an || "", d.age ? [d.age, "age"] : "", d.minutes ? minutes1(d.minutes) : "", d.genres, m ? [m, "or"] : "", reste]);
      texte.textContent = d.resume || t.resume || "";
      if (d.logo) { const i = new Image(); i.onload = () => { if (vu === t) { haut.textContent = ""; i.className = "logotitre"; i.alt = d.nom || t.nom; haut.appendChild(i); } }; i.src = d.logo; }
      if (ecran !== ici || enLecture) return;
      if (!d.fond) return fond("");
      const f = new Image(); f.onload = () => { if (vu === t && ecran === ici && !enLecture) fond(d.fond); }; f.src = d.fond;
    }, 280);
  }};
}
const marques1 = t => { const z = (rayons[t.genre] || {}).pret; return (z && !ecran.seul ? z.image(t) : laMarque(t).image) || ""; };

/* --- Rangées --- */
function rangees(rangs, o) {
  const haut = o.haut, x = o.x || 0, l = o.l || 80, vue = 52 - haut, cadre = place(el("div", "liste"), x, haut, l, vue); $("ecran").appendChild(cadre);
  const bande = el("div", "rangees"); cadre.appendChild(bande);
  let y = 0;
  const zones = [];
  if (o.tete) { const b = place(el("div", "rang"), 0, 0, l, o.tete.h); bande.appendChild(b); const z = o.tete.dessine(b); if (z) { z.haut0 = 0; zones.push(z); } y = o.tete.h; }
  const ajoute = (r, k) => {
    const g = r.objets[0].genre, tv = g === "tv", carte = g === "rencontre" || g === "match", tuile = g === "tuile", saga = g === "saga", h = tv ? 9 : carte ? 11 : tuile ? 9 : 19.7, ici = k === undefined ? y : zones[k].haut0, bloc = place(el("div", "rang"), 0, ici, l, h + 3);
    bloc.appendChild(el("h2", "", r.nom)); bande.appendChild(bloc);
    const z = new Liste({parent: bloc, x: 0, y: 2.6, l: l - .2, h, cl: tv ? 22 : carte ? 27 : tuile ? 19 : r.top ? 18.4 : 13.6, ch: h, sens: "x", espace: tv || carte ? 1 : 0, nu: true, survol: t => { if (o.vitrine) o.vitrine.montre(t); },
      dessine: tv || carte ? (c, t) => { if (tv) dessineChaine(c, t, 0, true); else dessineRencontre(c, t); c.style.height = (h - 2.2) + "rem"; c.style.top = "1rem"; c.style.left = (parseFloat(c.style.left) + .7) + "rem"; } : r.top ? dessineTop : dessineAffiche,
      ok: t => tuile || saga ? t.ouvre() : tv ? regarde(t, r.objets) : carte ? ouvreRencontre(t) : fiche(t), long: t => { if (tv) menuChaine(t, () => z.redessine()); else if (r.nom === "Reprendre") menuReprise(t, () => { r.objets.splice(r.objets.indexOf(t), 1); if (r.objets.length) z.montre(r.objets, z.i); else va(ecran.nom); }); else if (!carte && !tuile && !saga) { favori(t); z.redessine(); } }, clic: q => vise(q)});
    z.montre(r.objets, 0);
    z.haut0 = ici; z.bloc = bloc; z.nomme = r.nom;
    if (k === undefined) zones.push(z);
    else { zones.slice(k).forEach(q => { q.haut0 += h + 3.2; q.bloc.style.top = q.haut0 + "rem"; }); zones.splice(k, 0, z); }
    y += h + 3.2;
    return z;
  };
  rangs.filter(r => r.objets.length).forEach(r => ajoute(r));
  /* Une rangée arrivée après les autres prend sa place sans bouger ce que tu regardes. */
  zones.insere = (r, k) => { if (!cadre.isConnected || !r.objets.length) return false; const i = zones.indexOf(zone); ajoute(r, k < zones.length ? Math.max(0, k) : undefined); if (i >= Math.max(0, k)) { bande.style.transition = "none"; defile(i + 1); bande.offsetHeight; bande.style.transition = ""; } return true; };
  const defile = j => { bande.style.transform = `translateY(${-Math.max(0, Math.min(zones[j].haut0, y - vue))}rem)`; };
  zones.touche = t => {
    const i = zones.indexOf(zone), j = i + (t === "bas" ? 1 : t === "haut" ? -1 : 0);
    if (i < 0 || j === i) return false;
    if (zones[j]) { vise(zones[j]); defile(j); return true; }
    return t === "bas";
  };
  if (o.vitrine && zones[0]) o.vitrine.montre(zones[0].objet);
  zones.e = cadre;
  return zones;
}

/* --- Classements TMDB croisés avec l'abonnement --- */
let rayons = {};
async function biblio(genre) {
  const r = rayons[genre] = rayons[genre] || {};
  return r.biblio = r.biblio || (async () => { const g = {}; (await groupes(genre)).forEach(x => { g[x.id] = x.reel || x.nom; }); return r.pret = await Biblio.fait(await tout(genre), g); })().catch(e => { delete r.biblio; delete r.pret; throw e; });
}
async function rayon(genre, nom) {
  const r = rayons[genre] = rayons[genre] || {};
  if (r[nom]) return r[nom];
  const p = (async () => {
    const b = await biblio(genre), quoi = genre === "film" ? "movie" : "tv", an = new Date().getFullYear(), date = x => b.unique(b.titres.slice().sort(x));
    if (nom === "recents") return date((x, y) => y.date - x.date).filter(t => t.date);
    if (nom === "sagas") return (await sagas()).map(s => Object.assign(s, {ouvre() {}}));
    if (/^t:/.test(nom)) return b.unique(b.parmi(await titresTheme(genre, nom.slice(2))));
    let l = [];
    if (cle("tmdb")) try {
      l = nom === "tendances" ? await Fiches.classement("/trending/" + quoi + "/week", 5, .5) : nom === "mieux" ? await Fiches.classement("/" + quoi + "/top_rated", 12, 7)
        : nom === "annee" ? await Fiches.classement("/discover/" + quoi, 6, 1, Object.assign({sort_by: "popularity.desc"}, genre === "film" ? {primary_release_year: an} : {first_air_date_year: an}))
        : await Fiches.classement("/discover/" + quoi, 12, 3, {sort_by: "popularity.desc", with_genres: nom});
      l = b.parmi(l);
    } catch (e) { avis(e.message); }
    if (typeof nom === "number") {               // un genre : TMDB d'abord, puis les catégories de la source qui portent ce nom
      const m = new RegExp("\\b(?:" + MOTS.GENRES[genre].find(g => g[0] === nom)[2] + ")\\b"), g = new Set((await groupes(genre)).filter(x => m.test(sansAccent(x.reel || x.nom))).map(x => x.id)), deja = new Set(l);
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
/* L'accueil de la dernière fois s'affiche tout de suite ; le nouveau se prépare pour la prochaine. */
const signeAccueil = () => JSON.stringify([masques, verrous(), R.adulte, !!codeParental, ouvert, langueApp, !!cle("tmdb"), autresActives().map(s => s.id)]);
async function rangsAccueil() {
  const sur = p => p.catch(() => []);
  const [tf, ts, rf, rs] = await Promise.all([sur(rayon("film", "tendances")), sur(rayon("serie", "tendances")), sur(rayon("film", "recents")), sur(rayon("serie", "recents"))]);
  return {tf: tf.slice(0, 10), ts: ts.slice(0, 10), rf: rf.slice(0, 60), rs: rs.slice(0, 60)};
}
/* Tout l'accueil est gardé, rangées en plus comprises : il s'affiche d'un coup, sans attendre les listes ni le guide. */
async function completeAccueil(x, bon, arrive) {
  const sur = p => p.catch(() => []), dit = (nom, l) => { if (l && l.length) arrive(nom, l); }, n = Date.now() / 1000;
  const y = await rangsAccueil(); if (!bon()) return; dit("Top 10 des films cette semaine", y.tf); dit("Top 10 des séries cette semaine", y.ts); dit("Films ajoutés récemment", y.rf); dit("Séries ajoutées récemment", y.rs);
  y.ne = (await sur(guetteEpisodes())).slice(0, 30); if (!bon()) return; dit("Nouveaux épisodes", y.ne);
  y.jour = (await sur(lesRencontres())).filter(t => t.a > n && t.de < n + 2 * 86400 && !t.encore).slice(0, 60); if (!bon()) return; dit("En direct et à venir", y.jour.filter(bientot));
  y.pour = await sur(pourToiMelange()); if (!bon()) return; dit("Pour toi", y.pour);
  y.themes = []; for (const g of ["film", "serie"]) { await themesDuJour(g, 1, 0, r => { y.themes.push({nom: r.nom, objets: r.objets.slice(0, 40)}); if (bon()) arrive("", null, r); }); if (!bon()) return; }
  y.fait = Date.now(); return y;
}
const bientot = t => { const n = Date.now() / 1000; return t.a > n && t.de < n + 43200 && !t.encore; };
async function accueil(mien) {
  const attente = message("Chargement…"), k = "lot " + courante + " accueil " + profil.id, signe = signeAccueil();
  let x = memoire.accueil; const garde1 = !x && await memo.lit(k).catch(() => null); if (!encore(mien)) return;
  if (garde1 && garde1.signe === signe) x = garde1.x;
  const su = !!x; if (!x) { x = await rangsAccueil(); if (!encore(mien)) return; }
  attente.remove();
  const dates = t => reprises[cleTitre(t)].quand, {tf, ts, rf, rs} = x;
  const rangs1 = [{nom: "Reprendre", objets: enCours("film").concat(enCours("serie")).sort((a, b) => dates(b) - dates(a)).slice(0, 30)}, {nom: "Chaînes favorites", objets: mesFavoris("tv")},
    {nom: "En direct et à venir", objets: (x.jour || []).filter(bientot).slice(0, 20)}, {nom: "Nouveaux épisodes", objets: x.ne || []}, {nom: "Pour toi", objets: x.pour || []}, {nom: "Top 10 des films cette semaine", objets: tf.slice(0, 10), top: true}, {nom: "Top 10 des séries cette semaine", objets: ts.slice(0, 10), top: true},
    {nom: "Ma liste", objets: mesFavoris("film").concat(mesFavoris("serie"))}, {nom: "Films ajoutés récemment", objets: rf.slice(0, 60)}, {nom: "Séries ajoutées récemment", objets: rs.slice(0, 60)}], ordre1 = rangsPerso("accueil", RANGS_ACCUEIL.map(n => rangs1.find(r => r.nom === n) || {nom: n, objets: []}));
  const rangs = ordre1.filter(r => r.objets.length), themes = x.themes || [], la = rangs.findIndex(r => r.nom === "Ma liste" || r.nom === "Films ajoutés récemment");
  rangs.splice(la < 0 ? rangs.length : la, 0, ...themes);
  let z = null;
  if (!rangs.length) { message("Tes favoris et ce que tu commences à regarder s'afficheront ici.", 0, 5); vise(boutons($("ecran"), 0, 11, [["Voir les chaînes", () => va("tv")]])); }
  else {
    z = rangees(rangs, {haut: VITRINE, l: 88, vitrine: faitVitrine(.7, 5.2, 60)});
    ecran.touche = z.touche;
    ecran.revient = () => { z.forEach(r => r.redessine()); vise(z.indexOf(ecran.derniereZone) >= 0 ? ecran.derniereZone : z[0]); };
    vise(z[0]);
  }
  /* La suite se prépare quand la télécommande se repose. Une rangée absente arrive à sa place ; celles déjà là ne bougent pas sous les doigts. */
  const place1 = () => { const i = z.findIndex(q => q.nomme === "Ma liste" || q.nomme === "Films ajoutés récemment"); return i < 0 ? z.length : i; };
  const arrive = (nom, objets, theme) => {
    if (!z || !encore(mien)) return; if (theme) { if (!themes.length) z.insere(theme, place1()); return; }
    const r = ordre1.find(q => q.nom === nom), i0 = ordre1.indexOf(r); if (!r || z.some(q => q.nomme === nom)) return;
    const suivants = ordre1.slice(i0 + 1).map(q => q.nom), i = z.findIndex(q => suivants.indexOf(q.nomme) >= 0); z.insere(Object.assign({}, r, {objets: nom === "En direct et à venir" ? objets.slice(0, 20) : objets}), i < 0 ? z.length : i);
  };
  if (x.fait && Date.now() - x.fait < 18e5) {      // tout est frais : seules ces deux rangées dépendent de ce que tu viens de regarder
    memoire.accueil = x; await libre(1500);
    for (const [c, nom, fait] of [["ne", "Nouveaux épisodes", guetteEpisodes], ["pour", "Pour toi", pourToiMelange]]) {
      if ((x[c] || []).length || !encore(mien)) continue;
      const l = await fait().catch(() => []); if (l && l.length) { x[c] = l; arrive(nom, l); }
    }
    return;
  }
  if (su) { memoire.accueil = x; await libre(6000); if (completeEnCours === signe + k || signe !== signeAccueil()) return; }
  const s = S, bon = () => S === s && signe === signeAccueil(); completeEnCours = signe + k;
  try { const y = await completeAccueil(x, bon, arrive); const plein = y && ["tf", "ts", "rf", "rs", "ne", "jour", "pour", "themes"].some(c => y[c].length);
    if (plein) { memoire.accueil = y; memo.ecrit(k, {signe, x: y}); if (!z && encore(mien) && !dialogue && !enLecture && (y.jour.some(bientot) || y.pour.length || y.themes.length || y.ne.length)) va("accueil"); } } finally { completeEnCours = ""; }
}
let completeEnCours = "";
const VITRINE = 20.8;                            // où commencent les rangées, sous la vitrine

/* --- Recherche --- */
let mots = "";
async function cherche(mien) {
  const tete = boutons($("ecran"), 0, 5.2, [[mots ? "« " + mots.slice(0, 40) + " »  ·  " + T("changer") : "Taper un nom", async () => { const t = await saisie("Chaîne, film, série ou émission", mots); if (t !== null) { mots = t.trim(); va("cherche"); } }]].concat(Natif.peutParler && Natif.peutParler() ? [["Parler", async () => { const t = await new Promise(r => { const n = ++numeroSaisie; attendus[n] = r; Natif.parle(n, T("Dis le nom d'une chaîne, d'un film ou d'une série"), CODES[langueApp]); }); if (t) { mots = t.trim(); va("cherche"); } }]] : []));
  vise(tete);
  if (!mots) return;
  const attente = message("Recherche…", 0, 11), voulu = sansAccent(mots).split(/\s+/);
  const garde1 = async l => { const r = []; await parLots(l, t => { const n = sansAccent(t.nom); if (voulu.every(m => n.indexOf(m) >= 0)) r.push(t); }); return r.sort((a, b) => a.nom.length - b.nom.length).slice(0, 80); };
  const [tv, film, serie, emissions] = await Promise.all([lignesTV().then(l => garde1(l.liste)).catch(() => []), tout("film").then(sansDoubles).then(garde1).catch(() => []), tout("serie").then(sansDoubles).then(garde1).catch(() => []), chercheEmissions(voulu).catch(() => [])]);
  if (!encore(mien)) return;
  attente.remove();
  const z = rangees([{nom: T("Chaînes") + "  ·  " + tv.length, objets: tv}, {nom: T("Films") + "  ·  " + film.length, objets: film}, {nom: T("Séries") + "  ·  " + serie.length, objets: serie}, {nom: T("Dans le guide") + "  ·  " + emissions.length, objets: emissions}], {haut: 22.6, l: 88, vitrine: tv.length + film.length + serie.length + emissions.length ? faitVitrine(.7, 10.4, 60, true) : null});
  ecran.touche = t => t === "haut" && zone === z[0] ? vise(tete) : t === "bas" && zone === tete ? vise(z[0]) || true : z.touche(t);
  if (z.length) vise(z[0]); else message("Rien à ce nom dans ta source.", 0, 11);
}

/* --- TV, Films, Séries : catégories à gauche, contenu à droite --- */
async function parcours(genre) {
  const mien = essai, m = memoire[genre] = memoire[genre] || {cat: "", case: 0}, tv = genre === "tv";
  const compte = el("div", "compte"); $("ecran").appendChild(compte);
  const attente = message("Chargement…");
  let g;
  try { g = await groupes(genre); } catch (e) { if (encore(mien)) attente.textContent = e.message; return; }
  if (!encore(mien)) return;
  attente.remove();
  const rayonne = (id, nom) => ({id, nom, charge: () => rayon(genre, id)});
  const cats = tv ? [{id: "favoris", nom: "Favoris", vide: "Un appui long sur OK ajoute une chaîne ici.", charge: async () => mesFavoris("tv")}, {id: "recentes", nom: "Récentes", vide: "Les dernières chaînes regardées.", charge: async () => { const {par} = await lignesTV(); return Array.from(new Set(garde.lit(place0("recentes"), []).map(i => par.get(i)).filter(Boolean))); }}, {id: "tout", nom: "Toutes les chaînes", charge: async () => (await lignesTV()).liste}]
    : [{id: "decouvrir", nom: "À découvrir"}, rayonne("mieux", "Les mieux notés"), rayonne("annee", "Sortis cette année"),
      {id: "genres", nom: "Genres", charge: async () => MOTS.GENRES[genre].map(x => ({genre: "tuile", id: x[0], nom: T(x[1])}))}, ...(cle("tmdb") ? [{id: "themes", nom: "Thèmes", charge: async () => themesDe(genre).map(x => ({genre: "tuile", id: "t:" + x.id, nom: T(x.nom), retour: "themes"}))}].concat(genre === "film" ? [rayonne("sagas", "Sagas")] : []) : []), rayonne("recents", "Récemment ajoutés"),
      {id: "reprendre", nom: "Reprendre", vide: "Ce que tu commences à regarder s'affichera ici.", charge: async () => enCours(genre)}, {id: "liste", nom: "Ma liste", vide: "Un appui long sur OK ajoute un titre ici.", charge: async () => mesFavoris(genre)},
      {id: "tout", nom: genre === "film" ? "Tous les films" : "Toutes les séries", charge: async () => sansDoubles(await tout(genre))}];
  g.forEach(x => cats.push({id: "c:" + x.id, nom: x.nom, brut: x, charge: async () => { if (tv && S.par) return rangeChaines((await lignesTV()).liste.filter(t => dansGroupe(t, x.id))); const l = await S.contenu(genre, x.id); return tv ? rangeChaines(ordonne(await range1(l))) : l; }}));
  let vitrine = null, note = null, demandee = 0, minuteur = 0, affichee = null, charge1 = false, rang = null;
  const liste = new Liste({parent: $("ecran"), x: 0, y: 5, l: 19, h: 46.5, cl: 19, ch: 4, espace: .4,
    dessine(c, o) { c.className += " texte"; c.appendChild(el("div", "coupe", o.nom)); },
    survol(o) { m.cat = o.id; clearTimeout(minuteur); if (affichee !== o && o.id !== "decouvrir") minuteur = setTimeout(() => montre(o, 0), 300); },
    ok(o) { clearTimeout(minuteur); if (affichee === o && !charge1) entreDroite(); else montre(o, 0, true); }, long(o) { if (o.brut) menuCategorie(genre, o.brut); }, clic(l) { vise(l); }});
  const droite = new Liste(tv ? {parent: $("ecran"), x: 20.5, y: 5, l: 33, h: 46.5, cl: 33, ch: 5.2, espace: .5, dessine: dessineChaine, survol: apercu, ok: t => regarde(t, droite.objets), long: t => menuChaine(t, () => droite.redessine()), clic: l => vise(l)}
    : {parent: $("ecran"), x: 20.6, y: 17.2, l: 67.4, h: 34.8, cl: 11.2, ch: 19.6, colonnes: 6, dessine: dessineAffiche, survol: t => vitrine.montre(t), ok: t => t.genre === "tuile" ? montre({id: "genre", nom: t.nom, retour: t.retour || "genres", charge: () => rayon(genre, t.id)}, 0, true) : t.genre === "saga" ? montre({id: "genre", nom: t.nom, retour: "sagas", charge: async () => t.films}, 0, true) : fiche(t), long: t => { if (affichee.id === "reprendre") return menuReprise(t, () => montre(affichee, m.case, true)); if (t.genre === "film" || t.genre === "serie") { favori(t); droite.redessine(); } }, clic: l => vise(l)});
  const bouge = droite.bouge; droite.bouge = function (t) { const r = bouge.call(this, t); m.case = this.i; return r; };
  const entreDroite = () => vise(rang ? rang[0] : droite);
  function range2() { if (note) note.remove(); note = null; if (rang) rang.e.remove(); rang = null; }
  async function montre(o, i, entrer) {
    affichee = o; charge1 = true; if (o.id !== "decouvrir" && !o.retour) m.derniere = o.id; ecran.seul = !!o.brut || o.id === "tout";       // une case par version dans les catégories de la source
    const moi = ++demandee, x = tv ? 22 : 21;
    const accueil1 = o.id === "decouvrir";
    range2(); if (!tv) { liste.e.hidden = droite.e.hidden = false; if (vitrine) vitrine.e.remove(); vitrine = faitVitrine(accueil1 ? .7 : 21.3, accueil1 ? 5.2 : 5, 60, !accueil1); if (accueil1) { liste.e.hidden = droite.e.hidden = true; fond(""); } }
    note = message("Chargement…", tv ? x : accueil1 ? 0 : 21.3, accueil1 ? 6 : tv ? 6 : 18);
    droite.montre([]); compte.textContent = "";
    const bon = () => moi === demandee && encore(mien);
    let l;
    try {
      if (o.id === "decouvrir") {
        const lots = []; for (const n of ["tendances", "mieux", "annee", "recents"]) { lots.push(await rayon(genre, n)); if (!bon()) return; }
        range2(); charge1 = false;
        const r1 = (nom, i) => ({nom, objets: lots[i].slice(0, 60)}), va1 = c => () => { liste.i = Math.max(0, cats.indexOf(c)); liste.suit(); montre(c, 0, true); };
        const tuile = (nom, ouvre, aide) => ({genre: "tuile", nom, ouvre, aide});
        const pour = {nom: "Pour toi", objets: (memoire["pour " + genre] || {l: []}).l}, rangs2 = rangsPerso(genre, [{nom: "Reprendre", objets: enCours(genre)}, {nom: "Ma liste", objets: mesFavoris(genre)}, pour, {nom: "Top 10 cette semaine", objets: lots[0].slice(0, 10), top: true}, {nom: "En tendance cette semaine", objets: lots[0].slice(10, 60)}, r1("Les mieux notés", 1), r1("Sortis cette année", 2),
          {nom: "Genres", objets: MOTS.GENRES[genre].map(g1 => tuile(T(g1[1]), () => montre({id: "genre", nom: T(g1[1]), retour: "decouvrir", charge: () => rayon(genre, g1[0])}, 0, true), "OK pour ouvrir ce genre"))},
          {nom: "Thèmes", objets: !cle("tmdb") ? [] : (genre === "film" ? [tuile("Sagas", va1(cats.find(c => c.id === "sagas")), "Les films qui se suivent, réunis")] : []).concat(themesDe(genre).map(x => tuile(T(x.nom), () => montre({id: "genre", nom: T(x.nom), retour: "decouvrir", charge: () => rayon(genre, "t:" + x.id)}, 0, true), "OK pour ouvrir ce thème")))}, r1("Récemment ajoutés", 3),
          {nom: "Toutes les catégories", objets: [tuile(T(genre === "film" ? "Tous les films" : "Toutes les séries"), va1(cats.find(c => c.id === "tout")), "OK pour ouvrir cette catégorie")].concat(cats.filter(c => c.brut).map(c => tuile(c.nom, va1(c), "OK pour ouvrir cette catégorie")))}]);
        rang = rangees(rangs2, {haut: VITRINE, l: 88, vitrine}); if (!rang.length) { rang.e.remove(); rang = null; liste.e.hidden = droite.e.hidden = false; return montre(cats.find(c => c.id === "tout"), 0, entrer); }
        liste.i = 0; if (entrer || zone === liste || zone === menu && entrer !== null) vise(rang[0]);
        const r0 = rang; if (!pour.objets.length && rangs2.indexOf(pour) >= 0) pourToi(genre).then(l => { if (!l.length || rang !== r0 || !bon()) return; const apres = rangs2.slice(rangs2.indexOf(pour) + 1).map(r => r.nom), i = r0.findIndex(q => apres.indexOf(q.nomme) >= 0); r0.insere({nom: "Pour toi", objets: l}, i < 0 ? r0.length : i); }).catch(() => {});
        themesDuJour(genre, 3, 1, r => rang === r0 && bon() && r0.insere(r, r0.findIndex(q => q.nomme === "Thèmes") + 1));
        return;
      }
      l = await o.charge();
    } catch (e) { if (bon()) { charge1 = false; note.textContent = e.message; } return; }
    if (!bon()) return;
    if (R.cacheVus && genre === "film" && o.id !== "liste" && o.id !== "reprendre") l = l.filter(t => !(reprises[cleTitre(t)] || {}).vu);
    charge1 = false;
    note.textContent = l.length ? "" : T(o.vide || "Rien à montrer ici pour l'instant.");
    droite.montre(l, i); m.case = droite.i;
    compte.textContent = l.length && o.id !== "genres" && o.id !== "themes" && o.id !== "sagas" ? (o.id === "genre" ? o.nom + "  ·  " : "") + l.length + " " + T({tv: l.length > 1 ? "chaînes" : "chaîne", film: l.length > 1 ? "films" : "film", serie: l.length > 1 ? "séries" : "série"}[genre]) : "";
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
    if (t === "gauche" && rang) { const c = cats.find(q => q.id === m.derniere) || cats[1]; liste.i = cats.indexOf(c); montre(c, 0); liste.suit(); return vise(liste); }
    if (t === "gauche") { if (affichee.retour) { montre(cats.find(c => c.id === affichee.retour), 0, true); return true; } return vise(liste); }
    return rang ? rang.touche(t) : false;
  };
  ecran.retour = () => {
    if (zone === menu) return va("accueil");
    if (affichee && affichee.retour && zone !== liste) return montre(cats.find(c => c.id === affichee.retour), 0, true);
    if (zone === liste && !tv) return montre(cats[0], 0, true);
    vise(zone === liste || rang ? menu : liste);
  };
  ecran.revient = () => { if (rang) { rang.forEach(z => z.redessine()); return vise(rang.includes(ecran.derniereZone) ? ecran.derniereZone : rang[0]); } if (affichee.id === "favoris" || affichee.id === "recentes" || affichee.id === "reprendre" || affichee.id === "liste") return montre(affichee, m.case, true); droite.redessine(); vise(droite.objets.length ? droite : liste); };
  ecran.rafraichit = () => { if (tv) droite.redessine(); };
  let d = cats.findIndex(c => c.id === m.cat);
  if (!tv) d = 0;
  if (d < 0) d = tv ? (mesFavoris("tv").length ? 0 : Math.min(cats.length - 1, 3)) : 0;
  liste.montre(cats, d);
  affichee = cats[d];
  if (tv) vise(liste); else liste.e.hidden = droite.e.hidden = true;
  clearTimeout(minuteur);
  montre(cats[d], m.case);
}
function menuCategorie(genre, g) {
  const k = genre + ":" + g.id, v = verrous(), ferme = v[k] === undefined ? ADULTE.test(sansAccent(g.reel || g.nom)) : v[k];
  const applique = () => { visibles = {}; rayons = {}; rencontres = null; va(genre); };
  const haut = async () => { const l = (await S.groupes(genre)).map(x => ({id: x.id})); ordres[genre] = [g.id].concat(arrange(l, ordres[genre], x => x.id).map(x => x.id).filter(x => x !== g.id)); rangeOrdre(); applique(); };
  choix(g.nom, [["Mettre en premier", haut], ["Masquer cette catégorie", () => { masques[k] = g.reel || g.nom; range.masques(); applique(); }], ["Renommer", () => renomme(["g:" + k], g.reel || g.nom, g.nom, applique)], ["Tout organiser…", ecranCategories],
    [ferme ? "Ne plus verrouiller" : "Verrouiller avec le code parental", () => { if (!codeParental) return avis("Crée d'abord un code dans Réglages › Profils et code."); demandeCode(() => { v[k] = !ferme; ecritPartout("verrous", v); applique(); }); }], ["Annuler", () => {}]]);
}

/* --- Pages posées par-dessus : fiche et acteur --- */
function pose() {
  const avant = {menu: $("menu").hidden, ecran, zone, noeuds: Array.from($("ecran").childNodes).filter(n => n.style.display !== "none"), fond: fondVu};
  avant.noeuds.forEach(n => { n.style.display = "none"; }); const large = $("ecran").className; $("menu").hidden = true;
  avant.ecran.derniereZone = zone;
  const b = place(el("div", "fiche"), large ? 4.1 : 0, 0, 80, 52); b.style.position = "absolute"; $("ecran").appendChild(b); entree(b);
  ecran = {nom: avant.ecran.nom, fiche: true, quitte: avant.ecran.quitte, b, avant, retour() {
    b.remove(); $("menu").hidden = avant.menu;
    avant.noeuds.forEach(n => { n.style.display = ""; });
    ecran = avant.ecran; fond(avant.fond);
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
  const c1 = compteDe(x); if (c1 && c1.connexions && prises(srcDe(x.id)) >= c1.connexions) return;
  let u = k; if (/^(stalker|jellyfin):/.test(k)) try { u = await S.resout(k); } catch (e) { return; }
  if (formatEnCours === moi) Natif.format(moi.id, u, x.agent || "");
}
function finFormat() { if (formatEnCours) { formatEnCours = null; Natif.finFormat(); } }
const image4K = d => d.l > 3000 || d.h > 1600 ? "4K" : d.l > 1800 || d.h > 1000 ? "Full HD" : d.l > 1200 || d.h > 700 ? "HD" : d.h > 0 ? "SD" : "";
function nomVersion(t) { const m = laMarque(t), n = m.langue === "multi" ? T("Multi-langues") : m.langue === "vost" ? T("Sous-titré") : m.langue ? nomLangue(m.langue) : T("Standard"); return n + (m.image ? "  " + m.image : ""); }

function fiche(t) {
  const moi = pose(), b = moi.b, film = t.genre === "film";
  const image1 = el("div", "image"), peins = u => { image1.textContent = ""; image1.style.backgroundImage = u ? "" : image("eclatv.svg"); image1.style.backgroundSize = u ? "" : "40%"; poseImage(image1, u); }; peins(affiches1[cleTitre(t)] || petite(t.image, "w500")); b.appendChild(image1);
  const dit = el("div", "dit"); b.appendChild(dit);
  const nom = el("h1", "coupe", t.nom), faits = el("div", "doux", t.an || ""), notes = el("div", "notes"), texte = el("p", "", "Chargement…"), gens = el("div", "doux coupe"), pistes = el("div", "pistes"); [nom, faits, notes, pistes, texte, gens].forEach(e => dit.appendChild(e));
  let vers = null, cherche = null, d = null, info = null, actions = null, saisons = null, episodes = null, cast = null, proches = null, saison = -1, saga1 = null; const textes = {};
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
    if (saga1) l.splice(l.length - 1, 0, ["La saga", () => choix(saga1.nom, saga1.films.map(f => [f.nom, () => { if (f.id !== t.id) { ecran.retour(); fiche(f); } }, f.id === t.id ? "✓" : f.an || ""]), saga1.films.findIndex(f => f.id === t.id))]);
    actions = boutons(b, 21, vers ? 21.4 : 24.5, l, 0, 58.5);
    actions.i = Math.min(i, l.length - 1); actions.suit();
    if (avait) vise(actions);
  };
  function plus() {
    const r = reprises[cleTitre(t)], l = [];
    if (film) l.push([r && r.vu ? "Marquer comme non vu" : "Marquer comme vu", () => { reprises[cleTitre(t)] = {place: 0, duree: 0, vu: !(r && r.vu), cache: !!(r && r.vu), quand: Date.now(), t}; range.reprises(); moi.dessine(true); }], ["Télécharger", () => telecharge(t, null)]);
    else if (episodes) l.push(["Marquer la saison comme vue", () => { episodes.objets.forEach(e => { reprises["episode:" + e.id] = {place: 0, duree: 0, vu: true, quand: Date.now(), s: t.id, sa: e.saison, nu: e.numero}; }); range.reprises(); moi.dessine(true); episodes.redessine(); }], ["Télécharger la saison", () => episodes.objets.forEach(e => telecharge(t, e, true))]);
    if (!film && info && info.acteurs.length) l.push(["Acteurs", () => choix("Acteurs", info.acteurs.map(a => [a.nom, () => acteur(a), a.role.slice(0, 22)]))]);
    if (info && (info.affiches || []).length > 1) l.push(["Choisir l'affiche", () => choisitAffiche(t, info.affiches, () => peins(affiches1[cleTitre(t)] || petite(t.image || info.image, "w500")))]);
    if (film || d && d.episodes.length) l.push(["Audio et sous-titres", () => cherchePistes(t, film ? null : suite(), film ? null : d.episodes)]);
    l.push(["Corriger le titre", async () => { const n = await saisie("Vrai titre, avec l'année si tu la connais", t.nom + (t.an ? " (" + t.an + ")" : "")); if (n) { const c = titreNet(n); info = null; cherche1({genre: t.genre, nom: c.nom, an: c.an}); } }], ["Retour", () => ecran.retour()]);
    choix(t.nom, l);
  }
  const suite = () => {
    const vus = d.episodes.map(e => reprises["episode:" + e.id]); let i = -1, q = 0;
    vus.forEach((r, k) => { if (r && !r.cache && r.quand >= q) { q = r.quand; i = k; } });
    return i < 0 ? d.episodes[0] : vus[i].vu ? d.episodes[i + 1] || d.episodes[0] : d.episodes[i];
  };
  moi.revient = () => { moi.dessine(); if (episodes) episodes.redessine(); if (proches && ecran.derniereZone === proches) { proches.redessine(); vise(proches); return; } b.style.transform = ""; vise(actions); };
  b.style.transition = "transform .22s ease-out";
  similaires(t).then(async l => {                                    // en bas de la page, une fois le reste en place
    for (let i = 0; i < 40 && !d && b.isConnected; i++) await new Promise(r => setTimeout(r, 250));
    if (!l.length || !b.isConnected) return;
    const y = d && d.episodes.length || cast || film && cle("tmdb") ? 49.6 : 30.4, h = el("h2", "", "Titres similaires"); h.className = "titre2"; h.style.top = y + "rem"; b.appendChild(h);
    proches = new Liste({parent: b, x: -.7, y: y + 2.3, l: 81.4, h: 19.7, cl: 12.4, ch: 19.7, sens: "x", nu: true, dessine: dessineAffiche, ok: x => fiche(x), long: x => { favori(x); proches.redessine(); }, clic: z => vise(z)});
    proches.o1 = y; proches.montre(l, 0);
  }).catch(() => {});
  moi.touche = k => {
    const o = [actions, vers, cherche, saisons, episodes, cast, proches].filter(Boolean), i = o.indexOf(zone), j = i + (k === "bas" ? 1 : k === "haut" ? -1 : 0);
    if (i >= 0 && j !== i && o[j]) { vise(o[j]); b.style.transform = o[j] === proches ? `translateY(${-(proches.o1 + 22 - 51)}rem)` : ""; }
    return true;                               // le menu de gauche ne s'atteint qu'avec Retour
  };
  function remplit() {
    const x = info || {}, y = d || {}, min = x.minutes || Math.round((y.duree || 0) / 60), virgule = v => String(v).replace(".", langueApp === "en" ? "." : ",");
    if (x.nom) nom.textContent = x.nom;
    if (!t.image && !affiches1[cleTitre(t)] && (x.image || y.image)) peins(x.image || y.image);
    if (x.fond || y.fond) fond(x.fond || y.fond);
    const n = y.episodes ? new Set(y.episodes.map(e => e.saison)).size : 0;
    faits.textContent = [x.an || t.an || "", film && min ? (min >= 60 ? Math.floor(min / 60) + " h " + ("0" + min % 60).slice(-2) : min + " min") : "", film && min ? T("Fin à {0}", heure(Date.now() / 1000 + min * 60)) : "", !film && n ? T(n > 1 ? "{0} saisons" : "{0} saison", n) : "", x.genres || y.genres].filter(Boolean).join("  ·  ");
    notes.textContent = "";
    [[x.notes && "IMDb  " + virgule(x.notes.imdb) + "/10", "imdb"], [x.rt && "Rotten Tomatoes  " + x.rt, ""], [x.note && "TMDB  " + virgule(x.note.toFixed(1)) + "/10", ""], [!x.note && t.note && T("Note de la source") + "  " + virgule(t.note) + "/10", ""]].forEach(v => { if (v[0]) notes.appendChild(el("span", v[1], v[0])); });
    texte.textContent = x.resume || y.resume || y.erreur || (d ? T("Pas de résumé pour ce titre.") : T("Chargement…"));
    gens.textContent = [(x.realisateur || y.realisateur) && T(film ? "Réalisation : {0}" : "Création : {0}", x.realisateur || y.realisateur), !x.acteurs && y.acteurs && T("Avec : {0}", y.acteurs)].filter(Boolean).join("   ·   ");
    if (film && x.acteurs && x.acteurs.length && !cast) {
      cast = new Liste({parent: b, x: 20.3, y: 30.4, l: 59.5, h: 18.9, cl: 9.6, ch: 18.6, sens: "x", dessine: dessineAffiche, ok: a => acteur(a), clic: z => vise(z)});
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
    b.classList.add("versions");
    vers = new Liste({parent: b, x: 21, y: 26.4, l: 38.6, h: 3.4, cl: Math.max(11, ...noms2.map(n => n.length * .72 + 4)), ch: 3.4, sens: "x", espace: .8,
      dessine(c, x, i) { c.className += " bouton saison" + (i === ici ? " pris" : ""); c.textContent = (i === ici ? "✓ " : "") + noms2[i]; }, ok(x) { if (x.id !== t.id) { ecran.retour(); fiche(x); } }, clic(z1) { vise(z1); }});
    cherche = boutons(b, 60.4, 26.4, [["Audio et sous-titres", () => { const e1 = film ? null : d && d.episodes.length ? episodes && episodes.i && episodes.objet || suite() : 0; if (e1 === 0) return avis("Chargement…"); cherchePistes(t, e1, film ? null : d.episodes); }]], 19); cherche.e.style.height = "3.4rem"; cherche.ch = 3.4;
    const bv = vers.bouge, bc = cherche.bouge; vers.bouge = function (k) { return bv.call(this, k) || k === "droite" && vise(cherche); }; cherche.bouge = function (k) { return k === "gauche" ? vise(vers) : bc.call(this, k); };
    vers.montre(l, ici); cherche.redessine(); moi.dessine(true);
  }).catch(() => {});
  const cherche1 = async c => { try { info = await Fiches.info(c, d); } catch (e) { info = null; } if (b.isConnected && info && info.saga) Promise.all([biblio("film"), Fiches.tmdb("/collection/" + info.saga, 30)]).then(([z, c1]) => { const f = filmsSaga(z, c1).map(x => x.tmdb === info.tmdb || x.cle === t.cle && x.an === t.an ? t : x); if (f.length > 1 && b.isConnected) { saga1 = {nom: nomSaga(c1.name), films: f}; moi.dessine(true); } }).catch(() => {}); if (b.isConnected && info) { remplit(); if (episodes && saison >= 0) montreSaison(saison, episodes.i); } };
  moi.dessine();
  (async () => {
    try { d = await S.details(t); } catch (e) { d = {resume: "", episodes: [], erreur: e.message}; }
    if (!b.isConnected) return;
    if (!film) noteEpisodes(t, d);
    if (!film && d.episodes.length) {
      litFormat(suite(), montreFormat);
      const nums = Array.from(new Set(d.episodes.map(e => e.saison))), la = suite();
      saisons = new Liste({parent: b, x: 21, y: 30.4, l: 58, h: 3.6, cl: 11, ch: 3.6, sens: "x", espace: .8, dessine(c, n) { c.className += " bouton saison"; c.textContent = n ? T("Saison {0}", n) : T("Spéciaux"); }, survol(n) { if (n !== saison) montreSaison(n); }, ok() { vise(episodes); }, clic(z) { vise(z); }});
      episodes = new Liste({parent: b, x: 21, y: 34.6, l: 58, h: 14.4, cl: 58, ch: 5.6, espace: .4, dessine(c, e) {
        const r = reprises["episode:" + e.id], x = (textes[e.saison] || {})[e.numero] || {}, cache = R.spoil && !(r && r.vu); c.className += " episode";
        const net = e.nom.replace(/^.*S\d+\s*E\d+[\s:._-]*/i, "").trim();
        c.appendChild(el("div", "coupe", e.numero + ".  " + (cache ? T("Épisode {0}", e.numero) : x.nom || net || T("Épisode {0}", e.numero)) + (r && r.vu ? "   ✓" : "")));
        c.appendChild(el("div", "coupe doux petit", cache ? "Résumé caché jusqu'à ce que tu l'aies vu." : e.resume || x.resume || ""));
        if (r && !r.vu && r.duree) c.appendChild(barre(100 * r.place / r.duree));
      }, ok(e) { const r = reprises["episode:" + e.id]; joue(t, e, d.episodes, r && !r.vu ? r.place : 0); }, long(e) {
        const r = reprises["episode:" + e.id];
        choix(T("Épisode {0}", e.numero), [["Depuis le début", () => joue(t, e, d.episodes, 0)], [r && r.vu ? "Marquer comme non vu" : "Marquer comme vu", () => { reprises["episode:" + e.id] = {place: 0, duree: 0, vu: !(r && r.vu), cache: !!(r && r.vu), quand: Date.now(), s: t.id, sa: e.saison, nu: e.numero}; range.reprises(); episodes.redessine(); moi.dessine(true); }], ["Télécharger", () => telecharge(t, e)], ["Audio et sous-titres", () => cherchePistes(t, e, d.episodes)]]);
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
  const photo = el("div", "image petite"); poseImage(photo, a.image); b.appendChild(photo);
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
