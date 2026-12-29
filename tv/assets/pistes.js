"use strict";
/* « Audio et sous-titres » : les langues cachées dans toutes les versions d'un film ou d'un épisode.
   Chaque version est ouverte juste le temps d'en lire le début, une par une : l'abonnement n'a souvent qu'une connexion. */
const codeLangue = c => { c = String(c || "").toLowerCase().split("-")[0]; c = COURTS[c] || c; return /^(und|mis|mul|zxx)?$/.test(c) ? "" : c; };
const clePistes = x => courante + ":" + x.genre + ":" + x.id;
const pistesVues = garde.lit("pistes", {});
function retientPistes(x, f) {
  if (!(f.sons || []).length && !(f.textes || []).length) return;
  pistesVues[clePistes(x)] = [Date.now(), f.sons, f.textes];
  const c = Object.keys(pistesVues); if (c.length > 900) c.sort((a, b) => pistesVues[a][0] - pistesVues[b][0]).slice(0, 200).forEach(k => delete pistesVues[k]);
  garde.ecrit("pistes", pistesVues);
}
const abonnementPris = x => { const c = compteDe(x); return !!(c && c.connexions) && prises(srcDe(x.id)) >= c.connexions; };
/* Le début d'une seule vidéo. Rien si elle ne répond pas. */
async function litPistes(x, encore1) {
  const k = x.urls && x.urls[0], v = pistesVues[clePistes(x)]; if (!k) return null;
  if (v) return {sons: v[1], textes: v[2]};
  if (formats[k] && (formats[k].sons || []).length) { retientPistes(x, formats[k]); return formats[k]; }
  let u = k; if (/^(stalker|jellyfin):/.test(k)) try { u = await S.resout(k); } catch (e) { return null; }
  if (!encore1()) return null;
  const f = await new Promise(r => {
    const moi = formatEnCours = {id: ++numeroFormat, cle: k, fini: r};
    setTimeout(() => { if (formatEnCours === moi) finFormat(); r(null); }, 25000);
    Natif.format(moi.id, u, x.agent || "");
  });
  if (f) retientPistes(x, f);
  return f && ((f.sons || []).length || (f.textes || []).length) ? f : null;
}
const voulues = {};                            // série → piste choisie, gardée pour les épisodes suivants
/* Lance la vidéo, puis choisit la piste dès que le lecteur la connaît. */
function choisitVoulue(l) {
  choisitMelange(l); const v = l.veut; if (!v) return;
  const p = l.pistes.find(x => x.genre === v.genre && codeLangue(x.langue) === v.code); if (!p) return;
  l.veut = null; Natif.piste(p.numero, v.genre); l.pistes.forEach(x => { if (x.genre === v.genre) x.choisie = x === p; });
}
function joueAvec(o, genre, code, de) {
  joue(o.t, o.e, o.episodes, de); const l = enLecture; if (!l) return; if (o.e) voulues[o.t.id] = code ? {genre, code} : null; if (!code) return;
  l.veut = {genre, code};
  setTimeout(() => { if (enLecture === l && l.veut && l.etat === "lecture") { l.veut = null; avis("Le lecteur ne trouve pas cette piste. Essaie une autre version."); } }, 15000);
}
async function cherchePistes(t, e, episodes) {
  fermePetit();
  const film = t.genre === "film", vu = reprises[(e || t).genre + ":" + (e || t).id], de = vu && !vu.vu ? vu.place : 0;
  const d = boite(80, 46), nom = t.nom + (e ? "  ·  " + T("S{0}:É{1}", e.saison, e.numero) : ""), trouves = []; let muets = 0, fini = false, bouge1 = false;
  const encore1 = () => dialogue === d;
  d.fini = () => { finFormat(); };
  d.b.appendChild(el("h2", "coupe", "Audio et sous-titres"));
  const pose1 = (c, x, y, l, h, txt) => { const q = place(el("div", c, txt), x, y, l, h); q.style.position = "absolute"; d.b.appendChild(q); return q; };
  pose1("doux coupe", 2.2, 5.2, 75.6, 2).textContent = nom;
  const colonne = (genre, titre, x) => {
    pose1("titre3", x, 8.4, 36, 2, titre); const vide = pose1("doux", x, 11.4, 36, 2, "…");
    const z = new Liste({parent: d.b, x, y: 11, l: 36.6, h: 23.2, cl: 36.6, ch: 4.2, espace: .4, genre, vide,
      dessine(c, o) { c.className += " texte"; c.appendChild(el("div", "coupe", o.nom)); c.appendChild(el("div", "valeur", T(o.l.length > 1 ? "{0} versions" : "{0} version", o.l.length))); },
      ok(o) { lance1(o, genre); }, clic(z1) { vise(z1); }});
    return z;
  };
  const sons = colonne("son", "Audio", 2.2), textes = colonne("texte", "Sous-titres", 41.2);
  const etat = pose1("doux coupe", 2.2, 35, 75.6, 2, "Recherche des versions…"), jauge = barre(0); jauge.style.cssText = "position:absolute;left:2.2rem;width:75.6rem;top:37.4rem;height:.4rem"; d.b.appendChild(jauge);
  const ligne = () => { d.ferme(); joue(t, e, episodes, de); const l = enLecture; if (l) l.enLigne = true; };
  let actions = boutons(d.b, 2.2, 39, [["Fermer", () => d.ferme()], ["Chercher des sous-titres en ligne", ligne]], 0, 75.6);
  vise(actions);
  const propose = () => { actions.e.remove(); actions = boutons(d.b, 2.2, 39, [["Composer…", () => { d.ferme(); compose(trouves, e, de); }], ["Sous-titres en ligne", ligne], ["Fermer", () => d.ferme()]], 0, 75.6); suite1(actions, {haut: () => sons.objets.length ? sons : textes}); if (!zone || !zone.e.isConnected) vise(actions); };
  function lance1(o, genre) {
    if (o.l.length < 2) { d.ferme(); return joueAvec(o.l[0], genre, o.code, de); }
    const noms = o.l.map(x => nomVersion(x.t));
    choix(T(genre === "son" ? "Audio : {0}" : "Sous-titres : {0}", o.nom), o.l.map((x, i) => [noms[i] + (noms.slice(0, i).includes(noms[i]) ? "  " + (noms.slice(0, i).filter(y => y === noms[i]).length + 1) : ""), () => joueAvec(x, genre, o.code, de), genre === "texte" ? nomsLangues(x.f.sons).slice(0, 3).join(" · ") : ""]), 0, genre === "texte" ? "À droite : la langue parlée dans cette version." : "");
  }
  function range1() {
    [[sons, "sons"], [textes, "textes"]].forEach(([z, k]) => {
      const m = new Map(), garde1 = z.objet && z.objet.code;
      trouves.forEach(x => new Set((x.f[k] || []).map(codeLangue)).forEach(c => { if (!m.has(c)) m.set(c, {code: c, nom: nomLangue(c), l: []}); m.get(c).l.push(x); }));
      const rang = o => !o.code ? 9 : o.code === langueApp ? 0 : 1, l = Array.from(m.values()).sort((a, b) => rang(a) - rang(b) || b.l.length - a.l.length || a.nom.localeCompare(b.nom));
      z.vide.textContent = l.length ? "" : fini ? T(k === "sons" ? "Aucune langue indiquée" : "Aucun sous-titre dans ces versions") : "…";
      z.montre(l, Math.max(0, l.findIndex(o => o.code === garde1)));
    });
  }
  /* Gauche et droite passent d'une colonne à l'autre, bas descend aux boutons. */
  const suite1 = (z, sens) => { const b = z.bouge; z.bouge = function (k) { bouge1 = true; if (sens[k] && (k !== "bas" && k !== "haut" || !b.call(this, k))) { const c = sens[k](); return vise(c) || true; } return sens[k] ? true : b.call(this, k); }; };
  suite1(sons, {droite: () => textes, bas: () => actions}); suite1(textes, {gauche: () => sons, bas: () => actions}); suite1(actions, {haut: () => sons.objets.length ? sons : textes});
  let l = [t]; try { l = (await biblio(t.genre)).versions(t); } catch (x) { /* seulement celle-ci */ }
  l = [t].concat(l.filter(x => x.id !== t.id)).slice(0, 24);
  let bloque = false;
  for (let i = 0; i < l.length && encore1(); i++) {
    const v = l[i], o = {t: v, e: null, episodes: null}; etat.textContent = T("Version {0} sur {1} : {2}", i + 1, l.length, nomVersion(v)); jauge.firstChild.style.width = 100 * i / l.length + "%";
    if (!film) {
      if (v.id === t.id) { o.e = e; o.episodes = episodes; }
      else { const y = await S.details(v).catch(() => null); if (!encore1()) return; o.episodes = y ? y.episodes : []; o.e = o.episodes.find(q => q.saison === e.saison && q.numero === e.numero); if (!o.e) continue; }
    }
    const x = o.e || v; if (!pistesVues[clePistes(x)] && abonnementPris(x)) { bloque = true; continue; }
    const connu = !!pistesVues[clePistes(x)]; o.f = await litPistes(x, encore1); if (!encore1()) return;
    if (o.f) { trouves.push(o); range1(); } else muets++;
    if (!connu) await new Promise(r => setTimeout(r, 400));             // le temps que le serveur libère la connexion
  }
  if (!encore1()) return;
  fini = true; jauge.hidden = true; range1();
  etat.textContent = bloque ? T("Ton abonnement est déjà utilisé : arrête l'enregistrement ou le téléchargement, puis recommence.") : [T(trouves.length > 1 ? "{0} versions lues" : "{0} version lue", trouves.length), muets ? T(muets > 1 ? "{0} n'ont pas répondu" : "{0} n'a pas répondu", muets) : ""].filter(Boolean).join("  ·  ");
  if (trouves.length > 1) propose();
  if (!bouge1 && zone === actions) vise(sons.objets.length ? sons : textes);
}
