"use strict";
/* « Composer » : l'image d'une version, le son d'une autre, les sous-titres d'une troisième, calés tout seuls. */
const calages = garde.lit("calages", {});       // « version|autre » → décalage en millisecondes
const cleCalage = (a, b) => [a, b].map(o => { const x = o.e || o.t; return srcDe(x.id) + ":" + x.genre + ":" + nu(x.id); }).join("|");
function retientCalage(k, ms) { calages[k] = ms; const c = Object.keys(calages); if (c.length > 400) delete calages[c[0]]; garde.ecrit("calages", calages); }
let numeroCalage = 0, calageEnCours = null;
function calageRecu(d) {
  const c = calageEnCours; if (!c || c.id !== d.id) return;
  if (d.sur) return c.pas(d.pas, d.sur);
  calageEnCours = null; c.fini(d);
}
function finCalage() { calageEnCours = null; if (Natif.finCale) Natif.finCale(); }
const RAISONS = {vitesse: "Ces deux versions ne tournent pas à la même vitesse : le son se décalerait. Choisis une autre version.",
  montage: "Ces deux versions n'ont pas le même montage : des scènes sont en plus ou en moins. Choisis une autre version.",
  muet: "Une des versions ne répond pas. Réessaie, ou choisis-en une autre.",
  introuvable: "Le calage automatique n'a pas marché. Tu peux lancer quand même, puis régler le décalage dans le lecteur."};
/* La plus belle image d'abord. */
const rangImage = o => { const m = (laMarque(o.t).image || "").toUpperCase(), i = ["4K", "FHD", "1080", "HD", "720"].findIndex(q => m.includes(q)); return (i < 0 ? 2 : i) * 2 + (/HDR|DV/.test(m) ? 0 : 1); };
/* Beaucoup de fichiers ne disent pas leur langue : le nom de la version la donne, s'il n'y a qu'un son. */
function parlee(o, k, brut) { const c = codeLangue(brut); if (c || k !== "sons" || (o.f.sons || []).length > 1) return c; const m = laMarque(o.t).langue || ""; return m === "multi" || m === "vost" ? "" : m; }

function compose(trouves, e, de) {
  const noms = trouves.map(o => nomVersion(o.t)), nom = o => { const i = trouves.indexOf(o), n = noms[i]; return noms.filter(x => x === n).length > 1 ? n + "  (" + (noms.slice(0, i).filter(x => x === n).length + 1) + ")" : n; };
  const pistes = k => { const vu = new Set(), l = []; trouves.forEach((o, n) => (o.f[k] || []).forEach((b, i) => { const c = parlee(o, k, b); if (!vu.has(c + n)) { vu.add(c + n); l.push({o, c, i}); } })); return l.sort((a, b) => (a.c === langueApp ? 0 : a.c ? 1 : 2) - (b.c === langueApp ? 0 : b.c ? 1 : 2) || a.c.localeCompare(b.c)); };
  const images = trouves.slice().sort((a, b) => rangImage(a) - rangImage(b)), sons = pistes("sons"), textes = pistes("textes");
  const x = {image: images[0], son: sons.find(p => p.o === images[0] && p.c === langueApp) || sons[0] || null, texte: null}, dit = p => p ? nomLangue(p.c) + "  –  " + nom(p.o) : T("Aucun");
  const fichiers = () => Array.from(new Set([x.image, x.son && x.son.o, x.texte && x.texte.o].filter(Boolean)));
  /* Chaque vidéo prend une connexion à sa source. */
  const manque = () => { const m = new Map(); fichiers().forEach(o => { const s = srcDe((o.e || o.t).id); m.set(s, (m.get(s) || 0) + 1); }); for (const o of fichiers()) { const y = o.e || o.t, s = srcDe(y.id), n = m.get(s), lim = (compteDe(y) || {}).connexions; if (lim && n > lim - prises(s)) return [n, Math.max(0, lim - prises(s))]; } return null; };
  function montre(i, texte) {
    const n = fichiers().length, m = manque();
    const mot = texte || (m ? T("Il faut {0} connexions en même temps, et ton abonnement en permet {1}. Choisis une version qui a déjà le son ou les sous-titres voulus.", m[0], m[1]) : n < 2 ? T("Cette version a déjà tout : rien à caler.") : T("{0} vidéos seront lues en même temps : il faut une bonne connexion Internet.", n));
    const change = (titre, l, champ, dire) => () => choix(titre, l.map(p => [dire(p), () => { x[champ] = p; montre(champ === "image" ? 0 : champ === "son" ? 1 : 2); }]), Math.max(0, l.indexOf(x[champ])));
    choix("Composer", [["Image", change("Image", images, "image", nom), nom(x.image)], ["Audio", change("Audio", sons, "son", dit), dit(x.son)], ["Sous-titres", change("Sous-titres", [null].concat(textes), "texte", dit), dit(x.texte)],
      [n < 2 ? "Lancer" : "Caler et lancer", () => m ? montre(3) : cale1()]].concat(texte === T(RAISONS.introuvable) ? [["Lancer quand même", () => lit({})]] : []), i === undefined ? 3 : i, mot);
  }
  async function cale1() {
    const l = fichiers(), ms = {}; if (l.length < 2) return lit(ms);
    if (!Natif.cale || R.lecteur === "ancien") return montre(3, T("Il faut le lecteur Media3 : Réglages › Lecture."));
    const d = boite(50, 17); d.b.appendChild(el("h2", "", "Calage en cours…")); d.b.appendChild(el("div", "doux", "Une ou deux minutes, une seule fois pour ces versions."));
    const jauge = barre(0); jauge.style.cssText = "position:absolute;left:2.2rem;width:45.6rem;top:9.4rem;height:.4rem"; d.b.appendChild(jauge);
    let parti = false; d.fini = () => { parti = true; finCalage(); };
    vise(boutons(d.b, 2.2, 11.4, [["Annuler", () => { d.ferme(); montre(3); }]]));
    let raison = "";
    for (let i = 1; i < l.length && !raison; i++) {
      const k = cleCalage(l[0], l[i]); if (calages[k] !== undefined) { ms[i] = calages[k]; continue; }
      const u = []; for (const o of [l[0], l[i]]) { let a = (o.e || o.t).urls[0]; if (/^(stalker|jellyfin):/.test(a)) try { a = await S.resout(a); } catch (z) { raison = "muet"; } u.push(a); }
      if (parti) return; if (raison) break;
      const r = await new Promise(f => { const id = ++numeroCalage; calageEnCours = {id, fini: f, pas: (a, b) => { jauge.firstChild.style.width = 100 * (i - 1 + a / b) / (l.length - 1) + "%"; }}; Natif.cale(id, u[0], (l[0].e || l[0].t).agent || "", u[1], (l[i].e || l[i].t).agent || ""); });
      if (parti) return;
      if (r.ms === undefined) raison = RAISONS[r.raison] ? r.raison : "introuvable"; else { ms[i] = r.ms; retientCalage(k, r.ms); }
    }
    d.fini = null; d.ferme();
    if (raison) return montre(3, T(RAISONS[raison]));
    lit(ms);
  }
  function lit(ms) {
    const l = fichiers(), o = l[0]; if (dialogue) dialogue.ferme();
    if (o.e) delete voulues[o.t.id];
    const autres = l.slice(1).map((y, i) => ({urls: (y.e || y.t).urls, agent: (y.e || y.t).agent || "", son: !!x.son && x.son.o === y, texte: !!x.texte && x.texte.o === y, ms: ms[i + 1] || 0, cle: cleCalage(o, y)}));
    joue(o.t, o.e, o.episodes, de, {melange: {autres, son: x.son, texte: x.texte}});
  }
  montre();
}
/* Les pistes des autres fichiers sont les seules présentées par le lecteur : il reste à prendre la bonne langue. */
function choisitMelange(l) {
  const m = l.melange; if (!m || m.fait) return; let pret = true;
  [["son", m.son], ["texte", m.texte]].forEach(([g, p]) => {
    if (!p) return; const c = l.pistes.filter(y => y.genre === g), v = c.find(y => p.c && codeLangue(y.langue) === p.c) || c[p.i] || c[0]; if (!v) { pret = false; return; }
    if (g === "texte" || !v.choisie) Natif.piste(v.numero, g); c.forEach(y => { y.choisie = y === v; });
  });
  m.fait = pret;
}
/* Ouvre tous les fichiers. Faux : le lecteur choisi ne sait pas le faire. */
async function ouvreMelange(l, u, bon) {
  const autres = []; for (const a of l.melange.autres) { let v = a.urls[0]; if (/^(stalker|jellyfin):/.test(v)) v = await S.resout(v); if (!bon()) return true; autres.push({url: v, agent: a.agent, son: a.son, texte: a.texte, ms: a.ms}); }
  l.melange.fait = false; return Natif.compose(u, l.agent, l.place, JSON.stringify(autres));
}
/* Réglage à la main : la vidéo se rouvre au même endroit, avec le nouveau décalage. */
function regleCalage(g, i) {
  const l = enLecture, a = l.melange.autres.find(y => y[g]); if (!a) return;
  choix(g === "son" ? "Caler le son" : "Caler les sous-titres", [["Plus tôt : 1 seconde", 1000], ["Plus tôt : un dixième", 100], ["Plus tard : un dixième", -100], ["Plus tard : 1 seconde", -1000]].map((y, n) => [y[0], () => { a.ms += y[1]; retientCalage(a.cle, a.ms); l.place = instant(l); demarre(); regleCalage(g, n); }]), i || 0, T("Décalage : {0} s", (-a.ms / 1000).toFixed(1)));
}
