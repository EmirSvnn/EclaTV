"use strict";
/* Rencontres reconnues dans le guide, avec toutes les chaînes qui les diffusent. Même méthode que la version Windows. */
const Sport = (() => {
  const bloc = m => "(?<!\\w)(?:" + m + ")(?!\\w)";
  const SORTES = MOTS.SPORTS.map(s => [s[0], new RegExp(bloc(s[2]))]), TOUT = MOTS.SPORTS.map(s => bloc(s[2])).join("|");
  const UN = new RegExp(TOUT), UNI = new RegExp(TOUT, "i"), SEUL = new RegExp("^(?:" + TOUT + ")$"), DEBUT = new RegExp("^(?:" + TOUT + ")"), DEBUTI = new RegExp("^(?:" + TOUT + ")", "i");
  const PAS = new RegExp(MOTS.PAS_DIRECT), ENCORE = new RegExp(MOTS.ENCORE), DIRECT = new RegExp(MOTS.DIRECT), NUIT = new RegExp(MOTS.NUIT), ETIQ = new RegExp(MOTS.ETIQUETTE);
  const HEURE = /\b\d{1,2}\s?[:hH]\s?\d{2}\b|\b\d{1,2}[/.]\d{1,2}(?:[/.]\d{2,4})?\b/g, FORT = /\s+(?:vs?\.?|versus|contre|@)\s+/i, FAIBLE = /\s+[-–—x]\s+|\s*\/\s*|\s*–\s*/;
  const BRUIT = new Set(MOTS.BRUIT), VARIANTE = new Set(MOTS.VARIANTE), PAIRES = new Set(MOTS.PAIRES), CONNUS = new Set(Object.values(MOTS.ALIAS));
  const ALIAS = n => Object.prototype.hasOwnProperty.call(MOTS.ALIAS, n) ? MOTS.ALIAS[n] : n;
  const plie = t => sansAccent(t).replace(/ı/g, "i").trim();
  const sorte = t => { const s = SORTES.find(x => x[1].test(t)); return s ? s[0] : ""; };
  const vus = new Map();
  function jetons(cote) {
    if (vus.has(cote)) return vus.get(cote);
    const nom = ALIAS(plie(cote).replace(/[^\w' -]/g, " ").replace(/\s+/g, " ").trim());
    const mots = nom.split(/[\s\-']+/).filter(Boolean);
    let u = mots.filter(m => !BRUIT.has(m) && !(m.length === 1 && !VARIANTE.has(m)));
    const sans = u.filter(m => !/^\d+$/.test(m)); if (sans.length) u = sans;
    const joint = u.filter(m => !VARIANTE.has(m)).join(" ");
    u = ALIAS(joint).split(" ").filter(Boolean).concat(u.filter(m => VARIANTE.has(m)));
    const r = new Set(u.length ? u : mots);
    if (vus.size > 20000) vus.clear();
    vus.set(cote, r);
    return r;
  }
  const dans = (a, b) => { for (const x of a) if (!b.has(x)) return false; return true; };
  function memeCote(a, b) {
    if (!a.size || !b.size) return false;
    for (const v of VARIANTE) if (a.has(v) !== b.has(v)) return false;
    return dans(a, b) || dans(b, a);
  }
  const memes = (a, b) => a.length === 2 && b.length === 2 && (memeCote(a[0], b[0]) && memeCote(a[1], b[1]) || memeCote(a[0], b[1]) && memeCote(a[1], b[0]));
  const bord = t => t.replace(/^[ \-–—.*'"“”«»]+|[ \-–—.*'"“”«»]+$/g, "");
  const net = t => bord(bord(t.trim()).replace(/^\W*(?:en direct|direct|live|canl[ıi]|en vivo)\b\W*/i, "").replace(/\W*(?:en direct|direct|live|canl[ıi]|rediffusion|main card|prelims?)$/i, ""));
  const bon = c => {
    const p = plie(c);
    if (p.length < 2 || p.length > 40 || p.split(/\s+/).length > 5 || !/[a-z]/.test(p) || ETIQ.test(p) || SEUL.test(p) || PAS.test(p)) return false;
    return !(UN.test(p) && !Array.from(jetons(p.replace(new RegExp(TOUT, "g"), " "))).filter(Boolean).length);
  };
  const pareils = (a, b) => a.size === b.size && dans(a, b);
  function contre(texte) {
    texte = texte.replace(HEURE, " ").replace(/\bvs?\.\s/gi, "vs ");
    const seg = texte.split(/[:|•\n(){}[\],;]|\.\s/).filter(s => s.trim());
    for (const [motif, fort] of [[FORT, true], [FAIBLE, false]]) for (const s of seg) {
      let p = s.split(motif).map(net);
      if (p.length > 2) p = p.filter(x => bon(x) && !UN.test(plie(x)));
      else if (p.length === 2 && !fort && p.some(x => DEBUT.test(plie(x)))) continue;
      else if (p.length === 2 && fort) { p = [net(p[0].split(FAIBLE).pop()), net(p[1].split(FAIBLE)[0])].map(x => DEBUTI.test(x) ? net(x.replace(new RegExp(TOUT, "gi"), " ")) : x); }
      if (p.length === 2 && p.every(bon) && !pareils(jetons(p[0]), jetons(p[1]))) return p;
    }
    for (const s of seg) { const p = s.trim().split("-").map(x => x.trim()); if (p.length === 2 && p.every(x => Object.prototype.hasOwnProperty.call(MOTS.ALIAS, plie(x)) || CONNUS.has(plie(x)))) return p; }
    return [];
  }
  const VAGUE = /^(football|foot|soccer|futbol|basket|basketball|rugby|tennis|sport|handball|boxe|mma|volley|hockey|volleyball)$/;
  function competition(titre, cotes) {
    for (let p of titre.replace(HEURE, " ").split(/[:|•\n()[\]]|\.\s|\s[-–—]\s/)) { p = net(p); if (p && p.length < 60 && UN.test(plie(p)) && !cotes.some(c => c && p.indexOf(c) >= 0) && !VAGUE.test(plie(p))) return p; }
    return "";
  }
  const nomme = t => net(t.replace(HEURE, " ").replace(new RegExp(MOTS.ENCORE, "gi"), " ").replace(/\s+/g, " ")).slice(0, 90);
  const mots = t => new Set((plie(t).replace(DIRECT, " ").match(/\w+/g) || []).filter(m => m.length > 1 || /\d/.test(m)));
  function memeNom(a, b) {
    const n = x => Array.from(x).filter(m => /^\d+$/.test(m)).sort().join(), c = Array.from(a).filter(x => b.has(x)).length;
    return !(n(a) !== n(b) && n(a) && n(b)) && c > 0 && c >= .6 * Math.min(a.size, b.size);
  }
  /* r : réponse du guide. chaines : numéro → chaîne visible. */
  function trouve(r, chaines) {
    const ev = [], reste = [], index = new Map(), siennes = {};
    Object.keys(r.chaines).forEach(e => { siennes[e] = r.chaines[e].map(i => chaines.get(i)).filter(Boolean); });
    r.lignes.forEach(([epg, de, a, titre, texte, sportive]) => {
      if (!siennes[epg] || !siennes[epg].length || a - de < 1500 || a - de > 9 * 3600) return;
      const simple = plie(titre), tete = plie(titre + "\n" + texte.slice(0, 160));
      if (PAS.test(simple)) return;
      const e = {epg, de, a, titre, texte}, premier = texte.split("\n")[0].slice(0, 140);
      let s = sorte(simple) || sorte(tete) || siennes[epg].map(c => sorte(plie(c.nom))).find(Boolean) || "";
      let cotes = contre(titre); if (!cotes.length) cotes = contre(premier);
      if (!s && cotes.length && sportive && (FORT.test(titre) || FORT.test(premier))) s = "autre";
      if (!s || !cotes.length && PAIRES.has(s) && simple.indexOf("multiplex") < 0 || !cotes.length && !sorte(simple) && !sportive) { reste.push([e, plie(titre + "\n" + texte)]); return; }
      const paire = cotes.map(jetons), m = mots(nomme(titre)), nuit = (simple.match(NUIT) || [""])[0];
      const indices = new Set(paire.length ? [].concat(...paire.map(x => Array.from(x))) : m); if (nuit) indices.add(nuit);
      const pres = new Set(); indices.forEach(i => (index.get(i) || []).forEach(x => pres.add(x)));
      for (const x of pres) {
        if (de >= x.a - 600 || a <= x.de + 600) continue;
        if (nuit && x.nuit === nuit) { x.emissions.push(e); if (cotes.length && !x.paire.length) { x.cotes = cotes; x.paire = paire; x.nom = cotes.join(" – "); } return; }
        if ((s === x.sport || s === "autre" || x.sport === "autre") && (paire.length || x.paire.length ? memes(paire, x.paire) : memeNom(m, x.mots))) {
          x.emissions.push(e); if (x.sport === "autre") x.sport = s; if (!x.competition) x.competition = competition(titre + "\n" + premier, cotes); return;
        }
      }
      const x = {genre: "rencontre", sport: s, nom: cotes.length ? cotes.join(" – ") : nomme(titre), cotes, paire, mots: m, nuit, competition: competition(titre + "\n" + premier, cotes), de, a, emissions: [e]};
      ev.push(x);
      indices.forEach(i => { if (!index.has(i)) index.set(i, []); index.get(i).push(x); });
    });
    // « Soirée Ligue 1 », dont seul le résumé cite les deux équipes, rejoint le match.
    ev.forEach(x => {
      if (x.paire.length !== 2) return;
      const k = x.paire.map(c => Array.from(c).filter(m => !VARIANTE.has(m)).sort((a, b) => b.length - a.length)[0] || "");
      if (Math.min(k[0].length, k[1].length) < 4) return;
      reste.forEach(([e, t]) => { if (e.de > x.de - 14400 && e.de < x.de + 5400 && e.a > x.de + 1800 && k.every(m => t.split(/[^a-z0-9]+/).indexOf(m) >= 0)) x.emissions.push(e); });
    });
    ev.forEach(x => {
      const debuts = {}; x.emissions.forEach(e => { debuts[e.de] = (debuts[e.de] || 0) + 1; });
      x.de = +Object.keys(debuts).sort((a, b) => debuts[b] - debuts[a] || a - b)[0];
      x.a = Math.max(...x.emissions.filter(e => e.de <= x.de + 5400).map(e => e.a));
      const redites = x.emissions.map(e => ENCORE.test(plie(e.titre + "\n" + e.texte.slice(0, 200))));
      const avant = ev.some(y => y !== x && y.sport === x.sport && x.de - y.de > 0 && x.de - y.de < 108000 && x.de >= y.a - 600 && (x.paire.length ? memes(x.paire, y.paire) : !y.paire.length && memeNom(x.mots, y.mots)));
      x.encore = redites.every(Boolean) || avant;
      const pris = new Set(); x.chaines = [];
      x.emissions.forEach((e, i) => siennes[e.epg].forEach(c => { if (!pris.has(c.id)) { pris.add(c.id); x.chaines.push({c, e, direct: !redites[i] && DIRECT.test(plie(e.titre + "\n" + e.texte.slice(0, 200)))}); } }));
      x.chaines.sort((a, b) => b.direct - a.direct);
    });
    return ev.sort((a, b) => a.de - b.de);
  }
  const estMatch = (x, m) => x.sport === "foot" && x.cotes.length === 2 && Math.abs(x.de - m.debut) < (m.simple ? 345600 : 10800) && [m.a.nom, m.a.entier || m.a.nom].some(a => [m.b.nom, m.b.entier || m.b.nom].some(b => memes(x.paire, [jetons(a), jetons(b)])));
  const suivie = (equipes, noms) => equipes.some(e => noms.some(n => n && pareils(jetons(n), jetons(e))));
  return {trouve, estMatch, suivie, contre, sorte, jetons, memes, TOUT, nom: k => { const s = MOTS.SPORTS.find(x => x[0] === k); return s ? T(s[1]) : ""; }};
})();
