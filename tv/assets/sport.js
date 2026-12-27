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
      const c1 = x.sport === "foot" && sorte(plie(x.competition)); if (c1) x.sport = c1;          // « South Africa – England », mais « Test Cricket »
      x.encore = redites.every(Boolean) || avant;
      const pris = new Set(); x.chaines = [];
      x.emissions.forEach((e, i) => siennes[e.epg].forEach(c => { if (!pris.has(c.id)) { pris.add(c.id); x.chaines.push({c, e, direct: !redites[i] && DIRECT.test(plie(e.titre + "\n" + e.texte.slice(0, 200)))}); } }));
      x.chaines.sort((a, b) => b.direct - a.direct);
    });
    return ev.sort((a, b) => a.de - b.de);
  }
  /* --- Chaînes ouvertes pour une soirée : « PPV 4 | UFC 312 », « doumbe vs jake paul ». Même méthode que sport.py. --- */
  const PPV = new RegExp(MOTS.PPV), SPECIAL = new RegExp(MOTS.SPECIAL), VIDE = new RegExp(MOTS.VIDE), SOIREE = new RegExp(MOTS.SOIREE), SPORTIVE = new RegExp(MOTS.CHAINE), GENERAL = new Set(MOTS.GENERAL), NATIONS = new Set(MOTS.NATIONS), CLUBS = new Set(MOTS.CLUBS);
  const QUALITE1 = /\b(?:4k|8k|uhd|fhd|hd|sd|hevc|raw|vip|h\.?26[45]|\d{2} ?fps|1080[pi]?|720p|3840p|2160p)\b/gi, PAYS1 = /^\W*[A-Z]{2,3}\s*[|:\-–]\s*/, COMPTEUR = /\b(?:ppv|pay[- ]?per[- ]?view|(?:live |special )?events?|channel|ch)\b\s*#?\d*\b/gi;
  const H1 = new RegExp("(?<![\\w:/.-])(\\d{1,2})(?:\\s?[:h]\\s?(\\d{2})(?::\\d{2})?)?\\s?(am|pm)?(?:\\s?\\(?(" + Object.keys(MOTS.FUSEAUX).join("|") + ")\\b\\)?)?(?![\\w:/.])", "g");
  const MOIS1 = "jan|fev|feb|mar|avr|apr|mai|may|juin|jun|juil|jul|aou|aug|sep|oct|nov|dec", NOMME = new RegExp("(?<!\\w)(?:(\\d{1,2})(?:st|nd|rd|th|er)? (" + MOIS1 + ")[a-z]*|(" + MOIS1 + ")[a-z]* (\\d{1,2})(?:st|nd|rd|th)?)(?!\\w)");
  const date1 = (a, m, j) => { const d = new Date(a, m - 1, j); return d.getMonth() === m - 1 && d.getDate() === j ? d : null; };
  /* L'instant où il est telle heure dans tel pays. */
  function instant(z, a, m, j, h, mn) {
    const u = Date.UTC(a, m - 1, j, h, mn), vu = t => { const p = {}; new Intl.DateTimeFormat("en-GB", {timeZone: z, year: "numeric", month: "numeric", day: "numeric", hour: "numeric", minute: "numeric", hour12: false}).formatToParts(new Date(t)).forEach(x => { p[x.type] = +x.value; }); return Date.UTC(p.year, p.month - 1, p.day, p.hour % 24, p.minute); };
    return (u - (vu(u) - u)) / 1000;
  }
  function quand1(texte, n) {
    texte = texte.trim().replace(/\s*\(?\b(?:stop|end|fin)\s?[:=].*$/i, "");
    const p = plie(texte + "~").slice(0, -1); if (p.length !== texte.length) texte = p;
    const auj = new Date(n * 1000); auj.setHours(0, 0, 0, 0); let jour = null, m, iso = false; const pris = [];
    if ((m = p.match(/(\d{4})-(\d{2})-(\d{2})/))) { jour = date1(+m[1], +m[2], +m[3]); iso = true; }
    else if ((m = p.match(NOMME))) jour = date1(auj.getFullYear(), MOTS.MOIS[m[2] || m[3]], +(m[1] || m[4]));
    else if ((m = p.match(/(?<![\w:/.-])(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{2,4}))?(?![\w/.-])/))) { const l = []; [0, -1, 1].forEach(k => [[+m[2], +m[1]], [+m[1], +m[2]]].forEach(x => { const d = date1(auj.getFullYear() + k, x[0], x[1]); if (d) l.push(d); })); jour = l.sort((a, b) => Math.abs(a - auj) - Math.abs(b - auj))[0] || null; }
    if (jour && !iso && auj - jour > 200 * 864e5) jour = date1(jour.getFullYear() + 1, jour.getMonth() + 1, jour.getDate());
    if (jour) { const k = Math.round((jour - auj) / 864e5); if (k < -4 || k > 60) jour = null; }
    if (jour) pris.push([m.index, m.index + m[0].length]);
    let de = 0, h = "", x; H1.lastIndex = 0;
    while ((x = H1.exec(p))) {
      const a = x.index, b = a + x[0].length; if (!x[2] && !x[3] || pris.some(q => q[0] < b && a < q[1])) continue;
      let k = +x[1]; const mn = +(x[2] || 0); if (x[3]) k = k % 12 + (x[3] === "pm" ? 12 : 0); if (k > 23 || mn > 59) continue;
      pris.push([a, b]); h = ("0" + k).slice(-2) + ":" + ("0" + mn).slice(-2);
      if (x[4]) { try { const z = MOTS.FUSEAUX[x[4]], d = jour ? [jour.getFullYear(), jour.getMonth() + 1, jour.getDate()] : new Intl.DateTimeFormat("en-CA", {timeZone: z, year: "numeric", month: "2-digit", day: "2-digit"}).format(new Date(n * 1000)).split("-").map(Number); de = instant(z, d[0], d[1], d[2], k, mn); } catch (e) { de = 0; } }
      break;
    }
    pris.sort((a, b) => b[0] - a[0]).forEach(q => { texte = texte.slice(0, q[0]) + " " + texte.slice(q[1]); });
    return {de, jour: jour ? jour / 1000 : 0, dit: de ? "" : [jour ? ("0" + jour.getDate()).slice(-2) + "/" + ("0" + (jour.getMonth() + 1)).slice(-2) : "", h].filter(Boolean).join(" "), nu: texte.replace(/\bstart\s?[:=]/gi, " ")};
  }
  function ligue(cotes) {
    const f = cotes.map(c => plie(c).split(/\s+/).pop()); if (f.length !== 2) return "";
    const g = Object.keys(MOTS.LIGUES).find(k => f.every(x => MOTS.LIGUES[k].indexOf(x) >= 0)); if (g) return g;
    const n = cotes.map(c => Array.from(jetons(c)).filter(m => !VARIANTE.has(m)).sort().join(" "));
    return n.some(x => CLUBS.has(x)) || n.every(x => NATIONS.has(x)) ? "foot" : "";
  }
  const propre = c => c === c.toLowerCase() || c === c.toUpperCase() && c.length > 4 ? c.toLowerCase().replace(/(^|[\s'-])(\S)/g, (_, a, b) => a + b.toUpperCase()) : c;
  const chiffres1 = s => (s.match(NUIT) || [""])[0];
  function dedies(ev, chaines, nomGroupe) {
    const n = Date.now() / 1000, plus = [], tas = {genre: "rencontre", sport: "combat", nom: T("Chaînes PPV"), cotes: [], paire: [], mots: new Set(), nuit: "", competition: "", de: 0, a: 0, emissions: [], chaines: [], general: true, dit: "", jour: 0};
    const ajoute = (x, c) => { if (!x.chaines.some(o => o.c === c)) x.chaines.push({c, e: null, direct: false}); };
    chaines.forEach(c => {
      const nom = lisible(c.nom), simple = plie(nom), groupe = plie(lisible(nomGroupe(c) || "")), dit = sorte(simple), range = sorte(groupe), paye = PPV.test(simple) || PPV.test(groupe), special = paye || SPECIAL.test(simple) || SPECIAL.test(groupe), fort = FORT.test(nom);
      if (!dit && !range && !special && !(fort && SPORTIVE.test(groupe))) return;
      const q = quand1(nom, n); if (q.jour && q.jour < n - 172800 || q.de && q.de < n - 28800) return;
      const nu = q.nu.replace(PAYS1, "").replace(QUALITE1, " ").replace(COMPTEUR, " : ").replace(/\s+/g, " ").replace(/^[ :|\-–•]+|[ :|\-–•]+$/g, "");
      const cotes = fort || (dit || range) && FAIBLE.test(nu) ? contre(nu).map(propre) : [], nuit = chiffres1(simple), s = dit || ligue(cotes) || range || (paye ? "combat" : cotes.length ? "autre" : ""); let titre = "";
      if (!cotes.length && nuit) titre = nuit.toUpperCase();
      else if (!cotes.length && special && s === "combat" && !VIDE.test(simple)) { const m = (plie(nu).match(/\w+/g) || []).filter(w => !GENERAL.has(w) && !/^\d+$/.test(w)); if (m.length && dit === "combat" || SOIREE.test(simple)) titre = nu.replace(/\s*[:|•]\s*/g, " : ").slice(0, 70).replace(/^[ :]+|[ :]+$/g, ""); }
      if (!cotes.length && !titre) { if (paye && s === "combat") ajoute(tas, c); return; }
      const paire = cotes.map(jetons), m = mots(nuit || nu), pareil = x => paire.length ? memes(paire, x.paire) : !x.paire.length && dans(m, x.mots) || nuit && (x.nuit === nuit || plie(x.competition).indexOf(nuit) >= 0);
      const x = ev.filter(y => y.a > n && y.de < n + 172800 && pareil(y)).sort((a, b) => a.encore - b.encore || a.de - b.de)[0] || plus.find(y => paire.length ? memes(paire, y.paire) : !y.paire.length && pareils(m, y.mots) || nuit && plie(y.competition).indexOf(nuit) >= 0);
      if (x) { if (x.sport === "autre") x.sport = s; if (!x.de && (q.de || q.dit && !x.dit)) Object.assign(x, {de: q.de, a: q.de ? q.de + 21600 : 0, jour: q.jour, dit: q.dit}); return ajoute(x, c); }
      const y = {genre: "rencontre", sport: s, nom: cotes.length ? cotes.join(" – ") : titre, cotes, paire, mots: m, nuit, competition: cotes.length ? competition(nu, cotes) : "", de: q.de, a: q.de ? q.de + 21600 : 0, jour: q.jour, dit: q.dit, emissions: [], chaines: [], encore: false};
      ajoute(y, c); plus.push(y);
    });
    return ev.concat(plus, tas.chaines.length ? [tas] : []);
  }
  const estMatch = (x, m) => x.sport === "foot" && x.cotes.length === 2 && Math.abs(x.de - m.debut) < (m.simple ? 345600 : 10800) && [m.a.nom, m.a.entier || m.a.nom].some(a => [m.b.nom, m.b.entier || m.b.nom].some(b => memes(x.paire, [jetons(a), jetons(b)])));
  const suivie = (equipes, noms) => equipes.some(e => noms.some(n => n && pareils(jetons(n), jetons(e))));
  return {trouve, dedies, estMatch, suivie, contre, sorte, jetons, memes, TOUT, nom: k => { const s = MOTS.SPORTS.find(x => x[0] === k); return s ? T(s[1]) : ""; }};
})();
