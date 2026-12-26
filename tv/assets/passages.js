"use strict";
/* Intro, résumé, générique et annonce de la suite : les moments sont donnés par TheIntroDB, une base gratuite remplie par ses utilisateurs.
   Sans réponse, l'intro apprise par EclaTV (plus.js) prend le relais. */
const REGLE_DE = {intro: "passIntro", recap: "passIntro", credits: "passFin", preview: "passFin"};
const Passages = {
  /* La réponse, en secondes. Le générique d'une autre version du film tomberait au mauvais endroit : on ne le garde pas. */
  lit(r, duree) {
    const l = [], autre = r && r.group_duration_ms && duree && Math.abs(r.group_duration_ms / 1000 - duree) > 300;
    ["recap", "intro", "credits", "preview"].forEach(g => (Array.isArray(r && r[g]) ? r[g] : []).forEach(s => {
      const fin = g === "credits" || g === "preview", de = nombre(s.start_ms) / 1000, a = s.end_ms ? nombre(s.end_ms) / 1000 : fin ? duree : 0;
      if (fin && (autre || !de) || a - de < 5 || duree && de > duree - 5) return;
      l.push({g, de, a: duree ? Math.min(a, duree) : a});
    }));
    return l;
  },
  async cherche(l) {
    if (l.live || l.replay || l.video || R.passIntro === "non" && R.passFin === "non" || l.e && !(l.e.saison > 0 && l.e.numero > 0) || garde.lit("passagesStop", 0) > Date.now()) return [];
    const i = cle("tmdb") ? await Fiches.info(l.t, null, true).catch(() => null) : null, q = {}, n = (i && i.tmdb) || l.t.tmdb;
    if (i && i.tvdb) q.tvdb_id = i.tvdb; else if (n) q.tmdb_id = n; else return [];
    if (l.e) { q.season = l.e.saison; q.episode = l.e.numero; }
    if (l.duree > 300 && l.duree < 21600) q.duration_ms = Math.round(l.duree) * 1000;
    q.details = "true";
    const r = await memo.garde("passages " + params(q), 4, async () => {
      try { const x = JSON.parse(await demande("https://api.theintrodb.org/v4/media?" + params(q), {Accept: "application/json", "User-Agent": "EclaTV/" + Natif.version() + " (+https://github.com/EmirSvnn/EclaTV)"})); return x && typeof x === "object" ? x : {}; }
      catch (e) { if (e.code === 429 || e.code === 403) garde.ecrit("passagesStop", Date.now() + 6 * 36e5); if (e.code === 400 || e.code === 404) return {}; throw e; }
    });
    return this.lit(r, l.duree);
  }
};
async function chargePassages(l) { l.passages = []; l.faits1 = new Set(); const p = await Passages.cherche(l).catch(() => []); if (enLecture === l) l.passages = p; }
/* Ce qu'il y a à passer là, maintenant : texte du bouton, et l'action. */
function passageIci(l) {
  const p = (l.passages || []).find(x => R[REGLE_DE[x.g]] !== "non" && l.place >= x.de - 1 && l.place < x.a - 3); if (!p) return null;
  const saut = () => { l.faits1.add(p); l.vise = Math.min((l.duree || 1e6) - 2, p.a); envoieSaut(l); };
  if (p.g === "intro" || p.g === "recap") return {p, texte: p.g === "intro" ? "Passer l'intro" : "Passer le résumé", dit: p.g === "intro" ? "Intro passée" : "Résumé passé", fait: saut};
  if (l.duree && p.a > l.duree - 45) {                                       // plus rien après : l'épisode suivant, s'il y en a un
    const e = l.e && l.episodes[l.episodes.indexOf(l.e) + 1]; if (!e) return null;
    return {p, texte: "Épisode suivant", dit: "Épisode suivant", suite: true, fait() { l.faits1.add(p); l.place = l.duree; suivant(1); }};
  }
  return {p, texte: "Passer le générique", dit: "Générique passé", fait: saut};
}
