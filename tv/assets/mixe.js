"use strict";
/* Plusieurs sources ensemble. La première active est la principale : ses numéros ne changent pas, et rien ne bouge quand elle est seule.
   Les autres s'y ajoutent, avec des numéros « source~numéro ». Favoris, reprises et verrous restent rangés chez leur source. */
const actives = () => sources.filter(s => s.active);
const autresActives = () => sources.filter(s => s.active && s.id !== courante);
const pannes = {};                              // source active qui ne répond pas → message
if (sources.length && !actives().length) { (sources.find(s => s.id === courante) || sources[0]).active = true; garde.ecrit("sources", sources); }
function srcDe(id) { id = String(id); const i = id.indexOf("~"); return i > 0 && sources.some(s => s.id === id.slice(0, i)) ? id.slice(0, i) : courante; }
const nu = id => { id = String(id); const i = id.indexOf("~"); return i > 0 && sources.some(s => s.id === id.slice(0, i)) ? id.slice(i + 1) : id; };
const compteDe = x => S && S.par ? S.par(srcDe(x.id)) : S;
const srcLue = () => { const l = enLecture || petit; return l && !l.video ? srcDe((l.live || l.replay ? l.v : l.e || l.t).id) : ""; };
const srcVideo = v => v.src || v.source;
/* Connexions déjà prises chez une source : ce qui se lit, s'enregistre ou se télécharge. */
const prises = (src, sauf) => (multi ? multi.cases.filter(c => c !== sauf && c.v && srcDe(c.v.id) === src).length : 0) + (srcLue() === src ? 1 : 0) + videos.filter(v => v.etat === "actif" && srcVideo(v) === src).length;
const nomSource = id => (sources.find(s => s.id === id) || {nom: ""}).nom;

const marque1 = (src, u) => /^(stalker|jellyfin):(?!~)/.test(u) ? u.replace(":", ":~" + src + "~") : u, demarque = u => String(u).replace(/^(stalker|jellyfin):~[^~]+~/, "$1:");
const avec = (src, t) => { const r = Object.assign({}, t, {id: src + "~" + t.id}); if (t.groupe !== undefined) r.groupe = src + "~" + t.groupe; if (t.urls) r.urls = t.urls.map(u => marque1(src, u)); if (t.versions) delete r.versions; return r; };
const sans = t => { const r = Object.assign({}, t, {id: nu(t.id)}); if (t.groupe !== undefined) r.groupe = nu(t.groupe); if (t.urls) r.urls = t.urls.map(demarque); return r; };

class Melange {
  constructor(base) { this.base = base; this.autres = new Map(); this.lots = {}; this.alias = {tv: {}, film: {}, serie: {}}; }
  get s() { return this.base.s; }
  get connexions() { return this.base.connexions; }
  par(id) { return id === courante ? this.base : this.autres.get(id) || null; }
  contient(x) { return x === this.base || Array.from(this.autres.values()).includes(x); }
  perime(genre) { delete this.lots[genre]; delete this.lots["g" + genre]; }
  retire(id) { this.autres.delete(id); this.lots = {}; }
  ajoute(id, x) { this.autres.set(id, x); this.lots = {}; }
  /* Une source en panne ne doit pas vider les autres. */
  async chacune(fait) {
    let bon = false, err = null; const r = [];
    for (const [id, x] of [[courante, this.base]].concat(Array.from(this.autres))) try { r.push([id, x, await fait(x)]); bon = true; } catch (e) { err = err || e; }
    if (!bon) throw err; return r;
  }
  groupes(genre) {
    const k = "g" + genre;
    return this.lots[k] = this.lots[k] || (async () => {
      const g = [], noms = new Map(), alias = this.alias[genre] = {};
      (await this.chacune(x => x.groupes(genre))).forEach(([id, , l]) => l.forEach(y => {
        const mien = id === courante, i = mien ? y.id : id + "~" + y.id, n = plat(y.nom) || y.nom, meme = !mien && noms.get(n);
        if (meme) { alias[i] = meme.id; meme.aussi.push(i); return; }      // « FR | SPORT » dans deux sources : une seule catégorie
        const z = Object.assign({}, y, {id: i, aussi: []}); g.push(z); if (!noms.has(n)) noms.set(n, z);
      }));
      return g;
    })().catch(e => { delete this.lots[k]; throw e; });
  }
  async contenu(genre, groupe) {
    const l = await (this.lots[genre] = this.lots[genre] || (async () => {
      await this.groupes(genre).catch(() => []); const alias = this.alias[genre], r = [];
      for (const [id, x, l1] of await this.chacune(x => x.contenu(genre, null))) {
        if (id === courante) { l1.forEach(t => r.push(t)); continue; }
        /* « double » : la principale l'a déjà. Une seule affiche, et cette version reste proposée sur sa fiche. */
        const c1 = t => (t.cle = t.cle || cleNom(t.nom || "")) + "|" + (t.an || ""), ids = new Set(), noms = new Set(); if (genre !== "tv") await parLots(r, t => { if (t.tmdb) ids.add(t.tmdb); noms.add(c1(t)); });
        await parLots(l1, t => { const y = avec(id, t); y.groupe = alias[y.groupe] || y.groupe; if (genre !== "tv" && (t.tmdb && ids.has(t.tmdb) || noms.has(c1(t)))) y.double = true; r.push(y); });
        if (x instanceof Xtream && x.memoire) delete x.lots[genre + ":null"];           // relue de la télé au besoin : inutile de la garder deux fois
      }
      return r;
    })().catch(e => { delete this.lots[genre]; throw e; }));
    return groupe === null ? l : l.filter(t => t.groupe === groupe);
  }
  chez(t) { const x = this.par(srcDe(t.id)); if (!x) throw new Error(T("La source de ce titre est désactivée ou ne répond pas.")); return x; }
  async details(t) {
    const src = srcDe(t.id), d = await this.chez(t).details(src === courante ? t : sans(t));
    return src === courante ? d : Object.assign({}, d, {episodes: (d.episodes || []).map(e => avec(src, e))});
  }
  replay(v, de, a) { const x = this.par(srcDe(v.id)); return x ? x.replay(sans(v), de, a) : null; }
  async guide(v) { return this.chez(v).guide(sans(v)); }
  async resout(u) {
    const m = String(u).match(/^(?:stalker|jellyfin):~([^~]+)~/), x = m ? this.par(m[1]) : this.base;
    if (!x) throw new Error(T("La source de ce titre est désactivée ou ne répond pas.")); return x.resout ? x.resout(demarque(u)) : u;
  }
  adressesGuide() { return this.base.adressesGuide(); }
}

/* --- Ce qui est rangé chez chaque source --- */
const CLE_ID = /^(g:\w+|tv|film|serie|episode):([^]*)$/, COMMUNS = {verrous: 1, noms: 1};
const ouEst = (nom, id) => nom + ":" + id + (!COMMUNS[nom] && profil.id ? ":" + profil.id : "");
function litPartout(nom) {
  const r = garde.lit(ouEst(nom, courante), {});
  autresActives().forEach(s => { const l = garde.lit(ouEst(nom, s.id), {}); Object.keys(l).forEach(k => {
    const m = k.match(CLE_ID); if (!m) return; let v = l[k];
    if (v && typeof v === "object") { v = v.id !== undefined ? avec(s.id, v) : Object.assign({}, v); if (v.t) v.t = avec(s.id, v.t); if (v.s) v.s = s.id + "~" + v.s; }
    r[m[1] + ":" + s.id + "~" + m[2]] = v;
  }); });
  return r;
}
const dernieres = {};
function ecritPartout(nom, o) {
  const l = autresActives(); if (!l.length) return garde.ecrit(ouEst(nom, courante), o);
  const tas = {[courante]: {}}; l.forEach(s => { tas[s.id] = {}; });
  Object.keys(o).forEach(k => {
    const m = k.match(CLE_ID), src = m ? srcDe(m[2]) : courante; if (src === courante || !tas[src]) { tas[courante][k] = o[k]; return; }
    let v = o[k]; if (v && typeof v === "object") { v = v.id !== undefined ? sans(v) : Object.assign({}, v); if (v.t) v.t = sans(v.t); if (v.s) v.s = nu(v.s); }
    tas[src][m[1] + ":" + nu(m[2])] = v;
  });
  garde.ecrit(ouEst(nom, courante), tas[courante]);
  l.forEach(s => {
    const c = ouEst(nom, s.id), t = JSON.stringify(tas[s.id]); if (dernieres[c] === t) return; dernieres[c] = t;
    const vieux = garde.lit(c, {}); Object.keys(vieux).forEach(k => { if (!CLE_ID.test(k)) tas[s.id][k] = vieux[k]; });
    garde.ecrit(c, tas[s.id]);
  });
}

/* --- Ouvrir --- */
/* Ce qu'on sait déjà d'une source : ses listes gardées s'ouvrent sans attendre le serveur. */
const compteVite = async s => {
  if (s.genre !== "xtream" && s.genre !== "m3u") return null;
  const c = await memo.lit("compte " + s.id).catch(() => null);
  if (c && c.pour === s.url + s.identifiant) {
    if (s.genre === "xtream") return Object.assign(new Xtream(s), c.infos);
    const p = new URL(s.url); return Object.assign(new Xtream({url: p.origin, identifiant: p.searchParams.get("username"), secret: p.searchParams.get("password")}), c.infos);
  }
  const m = s.genre === "m3u" && await memo.lit("lot " + s.id + " m3u tete").catch(() => null);
  return m && m.pour === s.url ? Object.assign(new M3U(s), {guides: m.guides, quand: m.quand}) : null;
};
let tourOuvre = 0;
/* Remet l'écran à jour sans rien interrompre. */
function rafraichitTout() { visibles = {}; rayons = {}; rencontres = null; guides.clear(); delete memoire.accueil; if (ecran && ecran.nom && ecran.nom !== "reglages" && ecran.nom !== "videos" && !enLecture && !dialogue && !multi) va(ecran.nom); }
function perdue(s, e) {                          // une source active ne répond plus
  pannes[s.id] = e.message;
  if (s.id !== courante) { if (S && S.retire) { S.retire(s.id); rafraichitTout(); } return; }
  const autre = actives().find(x => !pannes[x.id]); S = null; oublie(); fermePetit(); if (enLecture) arrete();
  if (autre) { ouvre(autre.id, false, {garde: true, reste: ecran && ecran.nom === "reglages"}); avis(T("{0} ne répond pas. Tes autres sources restent ouvertes.", s.nom)); return; }
  panne = e.message; if (ecran) va(ecran.nom || R.depart);
}
async function ouvre(id, neuf, o) {
  fermePetit();
  o = o || {}; const tour = ++tourOuvre, bon = () => tour === tourOuvre, aller = n => { if (!o.reste) va(n); };
  if (!o.garde) Object.keys(pannes).forEach(k => delete pannes[k]);
  const l = actives(), s = l.find(x => x.id === id) || l.find(x => x.genre !== "jellyfin") || l[0] || sources[0];
  S = null; panne = ""; oublie();
  if (!s) return aller("accueil");
  courante = s.id; if (!o.garde) garde.ecrit("courante", courante);
  charge();
  const autres = autresActives().filter(x => !pannes[x.id]);
  if (neuf) for (const x of [s].concat(autres)) await memo.oublie("lot " + x.id + " ");
  // Déjà venu : on montre tout de suite ce qu'on connaît, et le serveur confirme l'abonnement pendant ce temps.
  const vite = neuf ? null : await compteVite(s), prets = neuf ? [] : await Promise.all(autres.map(compteVite)); if (!bon()) return;
  const pose1 = x => { S = suitListes(x, s.id); if (!autres.length) return; const m = new Melange(x); autres.forEach((a, i) => { if (prets[i]) m.ajoute(a.id, suitListes(prets[i], a.id)); }); S = m; };
  const verifie = (y, x) => x instanceof M3U ? Date.now() - x.quand > JOUR && enFond(() => { const n = new M3U(y); n.memoire = y.id; return n.ouvre().then(() => { x.tout = n.tout; x.guides = n.guides; ["tv", "film", "serie"].forEach(g => x.neuve && x.neuve(g)); }); }) : x.ouvre().then(() => gardeCompte(y, x), e => { if (bon() && e.refus && S) perdue(y, e); });
  if (vite) { pose1(vite); aller(R.depart); setTimeout(() => bon() && rafraichitAir(), 1200); libre(12000).then(() => bon() && majGuide(false)); apresOuverture(); setTimeout(() => bon() && verifie(s, vite), 1500); }
  else {
    aller(R.depart);
    try { const x = await source(s); if (!bon()) return; pose1(x); gardeCompte(s, x); }
    catch (e) { if (bon()) perdue(s, e); return; }
    if (ecran.nom !== "reglages" && ecran.nom !== "videos" && !enLecture) va(ecran.nom);
    majGuide(false); apresOuverture();
  }
  autres.forEach((a, i) => { if (prets[i]) verifie(a, prets[i]); });
  await joint(autres.filter((a, i) => !prets[i]), bon);
  if (bon() && ecran && ecran.etats) ecran.etats();
}
/* Ajoute les sources qui demandent d'attendre une réponse. */
async function joint(l, bon) {
  let n = 0;
  await Promise.all(l.map(async a => { try { const x = await source(a); if (!bon() || !S || !S.ajoute) return; S.ajoute(a.id, suitListes(x, a.id)); gardeCompte(a, x); n++; } catch (e) { if (bon()) pannes[a.id] = e.message; } }));
  if (n && bon()) { rafraichitTout(); majGuide(false); }
}

/* --- Choisir --- */
const etatSource = s => !s.active ? ["non", T("Désactivée")] : pannes[s.id] || panne && s.id === courante ? ["souci", T("Ne répond pas")] : ["oui", autresActives().length ? T(s.id === courante ? "Principale" : "En complément") : T("Active")];
const point = s => el("i", "point " + etatSource(s)[0]);
/* Une seule source à la fois, sauf avec « Mélanger deux sources » : deux au plus, et c'est l'utilisateur qui choisit la principale. */
function basculeSource(s) {
  if (s.active) {
    if (actives().length < 2) { avis("C'est ta source active. Pour en changer, active une autre."); return false; }
    delete s.active;
  } else {
    if (R.melange && actives().length >= 2) { avis("Deux sources au maximum. Désactive d'abord l'une des deux."); return false; }
    if (!R.melange) { actives().forEach(x => { delete x.active; }); courante = s.id; }
    s.active = true;
  }
  delete pannes[s.id]; if (!sources.some(x => x.id === courante && x.active)) courante = actives()[0].id;
  garde.ecrit("sources", sources); return true;
}
function rendPrincipale(s) { courante = s.id; garde.ecrit("courante", courante); }
/* Le réglage est coupé : seule la principale reste. */
function suitMelange() { const l = autresActives(); if (R.melange || !l.length) return; l.forEach(x => { delete x.active; }); garde.ecrit("sources", sources); ouvre(courante, false, {reste: true}); }

/* --- La même chaîne dans les deux sources --- */
const sansDoubles = l => l.some(t => t.double) ? l.filter(t => !t.double) : l;
const dansGroupe = (t, g) => t.groupe === g || (t.aussi || []).includes(g);
/* Ce que l'on propose d'abord : la source principale. L'autre ne sert que si elle est seule, ou en secours. */
const siennes = t => { const v = versions(t), l = v.filter(x => srcDe(x.id) === courante); return l.length ? l : v; };
const paysLigne = t => paysDe(versions(t)[0].nom) || paysDe(nomsGroupes["tv" + t.groupe] || "");
async function reunitLignes(l) {
  if (!S || !S.par || !S.autres.size) return l;
  const cle1 = t => plat(nomPropre(base(versions(t)[0].nom))), m = new Map(), r = [];
  await parLots(l, t => { if (srcDe(t.id) !== courante) return; const k = cle1(t); if (k.length > 1) m.set(k, (m.get(k) || []).concat(t)); });
  await parLots(l, t => {
    if (srcDe(t.id) === courante) return r.push(t);
    const la = m.get(cle1(t)), p = la && paysLigne(t), x = la && la.find(y => { const q = paysLigne(y); return !p || !q || p === q; });
    if (!x) return r.push(t);
    x.versions.push(...versions(t)); x.aussi = (x.aussi || []).concat(t.groupe);
  });
  const loin = v => srcDe(v.id) === courante ? 0 : 1;
  r.forEach(t => { if (t.versions.length > 1) t.versions.sort((a, b) => loin(a) - loin(b) || qualite(b.nom).rang - qualite(a.nom).rang); });
  return r;
}
/* La chaîne ne répond pas : la même, chez l'autre source. */
const secours = l => l.live && !l.garde && S && S.par ? versions(l.t).find(v => srcDe(v.id) !== srcDe(l.v.id) && !(l.vues1 || []).includes(srcDe(v.id))) : null;
function passeSecours(l, v) {
  const de = nomSource(srcDe(l.v.id)), vues1 = (l.vues1 || []).concat(srcDe(l.v.id)); avis(T("{0} ne répond pas. Essai avec {1}.", de, nomSource(srcDe(v.id))));
  direct(l.t, v, l.rangs); if (enLecture) enLecture.vues1 = vues1;
}

function changeSource() {
  const n = Math.min(7, sources.length), d = boite(56, 17.4 + n * 4.8); let change = false;
  d.b.appendChild(el("h2", "coupe", "Tes sources"));
  d.b.appendChild(el("div", "doux", R.melange ? "OK active ou désactive. Deux au maximum, mélangées." : "OK pour choisir celle que tu veux regarder."));
  const z = new Liste({parent: d.b, x: 2.2, y: 9.2, l: 51.4, h: n * 4.8, cl: 51.4, ch: 4.8, espace: .4,
    dessine(c, s) { c.className += " texte"; c.appendChild(point(s)); c.appendChild(el("div", "coupe", s.nom)); c.appendChild(el("div", "valeur", etatSource(s)[1])); },
    ok(s) { if (!basculeSource(s)) return; change = true; if (R.melange) z.redessine(); else d.ferme(); }, clic(q) { vise(q); }});
  const b = boutons(d.b, 2.2, 10.2 + n * 4.8, [["Terminé", () => d.ferme()], ["Ajouter une source", () => { d.ferme(); ajoute(); }]].concat(autresActives().length ? [["Changer la principale", () => { rendPrincipale(autresActives()[0]); change = true; d.ferme(); }]] : []), 16.6);
  const bz = z.bouge, bb = b.bouge;
  z.bouge = function (t) { return bz.call(this, t) || t === "bas" && vise(b); };
  b.bouge = function (t) { return t === "haut" ? vise(z) : bb.call(this, t); };
  d.fini = () => { if (change) setTimeout(() => ouvre(courante)); };
  z.montre(sources, 0); vise(z);
}
