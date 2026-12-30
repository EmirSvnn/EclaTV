"use strict";
/* Fiches, notes, scores, sous-titres et portails Stalker. Rien ici ne touche à l'écran. */

/* --- Mémoire des réponses, dans la télé --- */
const memo = {
  base: null,
  ouvre() {
    return this.base = this.base || new Promise(r => {
      try {
        const o = indexedDB.open("reponses", 1);
        o.onupgradeneeded = () => o.result.createObjectStore("r");
        o.onsuccess = () => r(o.result); o.onerror = () => r(null);
      } catch (e) { r(null); }
    });
  },
  async lit(k) { const b = await this.ouvre(); return b && new Promise(r => { const q = b.transaction("r").objectStore("r").get(k); q.onsuccess = () => r(q.result); q.onerror = () => r(null); }); },
  async ecrit(k, v) { const b = await this.ouvre(); if (b) try { b.transaction("r", "readwrite").objectStore("r").put(v, k); } catch (e) { /* mémoire pleine */ } },
  /* Une longue liste est coupée en morceaux : relue d'un bloc, elle figerait la télé. Le numéro « v » dit s'ils vont ensemble. */
  async ecritListe(k, tete, l) {
    const v = Date.now(), P = 500, n = Math.ceil(l.length / P);
    for (let i = 0; i < n; i++) { await this.ecrit(k + " #" + i, {v, l: l.slice(i * P, (i + 1) * P)}); await new Promise(r => setTimeout(r, 30)); }
    return this.ecrit(k, Object.assign({v, n}, tete));
  },
  async litListe(k) {
    const m = await this.lit(k); if (!m || m.l) return m;
    const l = []; let fin = performance.now() + 12;
    for (let i = 0; i < m.n; i++) {              // morceau par morceau : la télécommande passe entre deux
      const x = await this.lit(k + " #" + i); if (!x || x.v !== m.v) return null;
      for (const t of x.l) l.push(t);
      if (performance.now() > fin) { await new Promise(r => setTimeout(r)); fin = performance.now() + 12; }
    }
    return {quand: m.quand, pour: m.pour, l};
  },
  async oublie(debut) { const b = await this.ouvre(); if (b) b.transaction("r", "readwrite").objectStore("r").delete(IDBKeyRange.bound(debut, debut + "\uffff")); },
  async vide() { const b = await this.ouvre(); if (b) b.transaction("r", "readwrite").objectStore("r").clear(); },
  async garde(k, jours, demande) {
    const v = await this.lit(k);
    if (v && Date.now() - v.quand < jours * 864e5) return v.valeur;
    const valeur = await demande();
    this.ecrit(k, {quand: Date.now(), valeur});
    return valeur;
  }
};
const cle = nom => R["cle_" + nom] || (((typeof CLES === "object" && CLES[nom]) || garde.lit("fournies", {})[nom]) ? Array.from(atob((typeof CLES === "object" && CLES[nom]) || garde.lit("fournies", {})[nom])).map((c, i) => String.fromCharCode(c.charCodeAt(0) ^ (i * 37 + 91 & 255))).join("") : "");
const params = o => Object.keys(o).sort().map(k => k + "=" + encodeURIComponent(o[k])).join("&");
const CODES = {fr: "fr-FR", en: "en-US", tr: "tr-TR"};
const IMG = "https://image.tmdb.org/t/p/";

/* --- TMDB et OMDb --- */
const Fiches = {
  tmdb(chemin, jours, q) {
    const k = cle("tmdb"); q = Object.assign({language: CODES[langueApp]}, q);
    if (!k) return Promise.reject(new Error(T("Il faut une clé TMDB.")));
    return memo.garde("tmdb " + chemin + " " + params(q), jours, async () => {
      try { return JSON.parse(await demande("https://api.themoviedb.org/3" + chemin + "?" + params(Object.assign({api_key: k}, q)))); }
      catch (e) { if (e.code === 401) throw new Error(T("TMDB refuse la clé.")); if (e.code === 404) return {}; throw e; }
    });
  },
  /* « leger » : au simple passage sur une affiche. OMDb limite ses demandes par jour, il attend l'ouverture de la fiche. */
  async info(t, d, leger) {
    const quoi = t.genre === "film" ? "movie" : "tv";
    let id = t.tmdb || (d && d.tmdb) || 0;
    if (!id) {
      const r = (await this.tmdb("/search/" + quoi, 7, {query: t.nom})).results || [], voulu = sansAccent(t.nom);
      const note = x => {                    // mieux vaut aucune fiche qu'une fausse
        const noms = [x.title, x.name, x.original_title, x.original_name].filter(Boolean).map(sansAccent), an = +String(x.release_date || x.first_air_date || "").slice(0, 4);
        const m = Math.max(...noms.map(n => n === voulu ? 1 : proche(n, voulu)), 0), ecart = t.an && an ? Math.abs(an - t.an) : null;
        return m < (ecart !== null && ecart <= 1 ? .6 : .88) || ecart !== null && ecart > 2 ? 0 : m * 3 + (ecart === null ? 0 : 2 - ecart);
      };
      const mieux = r.map(x => [note(x), x]).sort((a, b) => b[0] - a[0])[0];
      if (!mieux || !mieux[0]) return null;
      id = mieux[1].id;
    }
    const x = await this.tmdb("/" + quoi + "/" + id, 14, {append_to_response: "credits,videos,external_ids,images," + (t.genre === "film" ? "release_dates" : "content_ratings"), include_video_language: langueApp + ",en", include_image_language: langueApp + ",en"});
    if (!x.id) return null;
    const c = x.credits || {}, faits = (c.crew || []).filter(p => p.job === "Director").concat(x.created_by || []).slice(0, 3).map(p => p.name);
    const ba = ((x.videos || {}).results || []).filter(v => v.site === "YouTube" && v.type === "Trailer").sort((a, b) => (a.iso_639_1 !== langueApp) - (b.iso_639_1 !== langueApp))[0];
    const logos = ((x.images || {}).logos || []).filter(l => /\.png$/.test(l.file_path)), logo1 = logos.find(l => l.iso_639_1 === langueApp) || logos.find(l => l.iso_639_1 === "en");
    const pays = {fr: "FR", en: "US", tr: "TR"}[langueApp], ages = ((x.release_dates || x.content_ratings || {}).results || []).find(r => r.iso_3166_1 === pays) || {}, age = ages.rating || ((ages.release_dates || []).find(r => r.certification) || {}).certification || "";
    const i = {saga: (x.belongs_to_collection || {}).id || 0, affiches: ((x.images || {}).posters || []).sort((a, b) => (b.iso_639_1 === langueApp) - (a.iso_639_1 === langueApp)).slice(0, 24).map(p => IMG + "w342" + p.file_path), logo: logo1 ? IMG + "w500" + logo1.file_path : "", age: age === "U" || age === "TP" ? T("Tous publics") : /^\d+$/.test(age) ? "-" + age : age, tmdb: id, tvdb: (x.external_ids || {}).tvdb_id || 0, imdb: x.imdb_id || (x.external_ids || {}).imdb_id || "", nom: x.title || x.name || "", an: +String(x.release_date || x.first_air_date || "").slice(0, 4) || 0,
      resume: x.overview || "", genres: (x.genres || []).map(g => g.name).join(", "), minutes: x.runtime || 0, note: x.vote_average || 0, realisateur: faits.join(", "),
      image: x.poster_path ? IMG + "w342" + x.poster_path : "", fond: x.backdrop_path ? IMG + "w1280" + x.backdrop_path : "", ba: ba ? ba.key : "",
      acteurs: (c.cast || []).slice(0, 14).map(p => ({genre: "acteur", id: p.id, nom: p.name || "", role: p.character || "", image: p.profile_path ? IMG + "w185" + p.profile_path : ""}))};
    if (!leger && i.imdb && cle("omdb")) try {
      const o = await memo.garde("omdb " + i.imdb, 7, async () => JSON.parse(await demande("https://www.omdbapi.com/?" + params({i: i.imdb, apikey: cle("omdb")}))));
      if (o.imdbRating && o.imdbRating !== "N/A") i.notes = {imdb: o.imdbRating, votes: o.imdbVotes};
      const rt = (o.Ratings || []).find(n => n.Source === "Rotten Tomatoes"); if (rt) i.rt = rt.Value;
    } catch (e) { /* la fiche reste utile sans cette note */ }
    return i;
  },
  async classement(chemin, pages, jours, q) {
    const tout = [];
    for (let p = 1; p <= pages; p += 4) {
      const lot = await Promise.all([0, 1, 2, 3].filter(k => p + k <= pages).map(k => this.tmdb(chemin, jours, Object.assign({page: p + k}, q))));
      lot.forEach(r => (r.results || []).forEach(x => tout.push({id: x.id, title: x.title || x.name, original_title: x.original_title || x.original_name, date: x.release_date || x.first_air_date, note: x.vote_average, genre: x.media_type})));
      if (!lot[lot.length - 1].results || p + 3 >= (lot[0].total_pages || 0)) break;
    }
    return tout;
  },
  async acteur(id) {
    const x = await this.tmdb("/person/" + id, 14, {append_to_response: "combined_credits"}), vus = new Map();
    ((x.combined_credits || {}).cast || []).forEach(r => {
      const g = {movie: "film", tv: "serie"}[r.media_type];
      if (g && !/^(self|himself|herself|lui-même|elle-même|kendisi)\b/i.test(r.character || "") && !vus.has(g + r.id))
        vus.set(g + r.id, {genre: g, id: r.id, title: r.title || r.name, original_title: r.original_title || r.original_name, date: r.release_date || r.first_air_date, votes: r.vote_count || 0});
    });
    return {nom: x.name, ne: [x.birthday, x.deathday].filter(Boolean).map(d => d.slice(0, 4)).join(" – "), lieu: x.place_of_birth || "", texte: x.biography || "", roles: Array.from(vus.values()).sort((a, b) => b.votes - a.votes)};
  },
  async saison(tmdb, n) { const x = await this.tmdb("/tv/" + tmdb + "/season/" + n, 3), r = {}; (x.episodes || []).forEach(e => { r[e.episode_number] = {nom: e.name || "", resume: e.overview || ""}; }); return r; }
};
function proche(a, b) {                       // ressemblance de deux titres, par paires de lettres
  const p = s => { const m = new Map(); for (let i = 0; i < s.length - 1; i++) { const k = s.substr(i, 2); m.set(k, (m.get(k) || 0) + 1); } return m; };
  const x = p(a), y = p(b); let n = 0;
  x.forEach((v, k) => { n += Math.min(v, y.get(k) || 0); });
  return 2 * n / Math.max(1, a.length + b.length - 2);
}
/* Retrouve dans l'abonnement un titre cité par TMDB. */
const DE_CHEZ_MOI = {fr: /^\W*(?:FR|VF|VFF)\b|\b(?:VF|VFF|TRUEFRENCH|FRENCH|france|francais)\b/i, en: /^\W*(?:EN|ENG|UK|US)\b|\bENGLISH\b/i, tr: /^\W*(?:TR|TUR)\b|\b(?:TURK|TÜRK|TURKCE|TÜRKÇE|DUBLAJ)\b/i};
class Biblio {
  constructor(titres, groupes, plusTard) {
    this.titres = titres; this.tops = new Map(); this.ids = new Map(); this.noms = new Map(); this.groupes = groupes || {};
    if (!plusTard) titres.forEach(t => this.range(t));
  }
  range(t) {
    if (t.tmdb) this.ajoute(this.ids, t.tmdb, t);
    t.cle = t.cle || cleNom(t.nom);
    if (t.cle) this.ajoute(this.noms, t.cle, t);
  }
  /* Par petits lots : la télécommande répond pendant qu'on range 130 000 films. */
  static async fait(titres, groupes) {
    const b = new Biblio(titres, groupes, true);
    for (let i = 0; i < titres.length;) { const fin = performance.now() + 10; while (i < titres.length && performance.now() < fin) for (let k = 0; k < 200 && i < titres.length; k++) b.range(titres[i++]); if (i < titres.length) await new Promise(r => setTimeout(r)); }
    return b;
  }
  ajoute(m, k, t) { const l = m.get(k); if (l) l.push(t); else m.set(k, [t]); }
  choisit(l) { const m = t => (t.double ? 8 : 0) + (t.image ? 0 : 2) + (DE_CHEZ_MOI[langueApp].test(t.brut || t.nom) || DE_CHEZ_MOI[langueApp].test(this.groupes[t.groupe] || "") ? 0 : 1); return l.slice().sort((a, b) => m(a) - m(b))[0]; }
  image(t) {                                   // la meilleure image parmi toutes les versions : « 4K HDR »
    if (!this.tops.has(t.id)) { const n = q => (/4K/.test(q) ? 4 : 0) + (/HDR|Vision/.test(q) ? 2 : 0) + (/Vision/.test(q) ? 1 : 0); this.tops.set(t.id, this.versions(t).map(x => laMarque(x).image).sort((a, b) => n(b) - n(a))[0] || ""); }
    return this.tops.get(t.id);
  }
  versions(t) {                                // le même titre dans d'autres langues ou qualités
    const c = t.cle || sansAccent(t.nom).replace(/[^a-z0-9]+/g, " ").trim(), l = new Set(t.tmdb ? this.ids.get(t.tmdb) || [] : []);
    const noms = new Set([c]); l.forEach(x => noms.add(x.cle));       // la source ne donne pas le numéro TMDB partout
    [].concat(...Array.from(noms).map(n => this.noms.get(n) || [])).forEach(x => { if ((!x.an || !t.an || Math.abs(x.an - t.an) <= 1) && !(x.tmdb && t.tmdb && x.tmdb !== t.tmdb)) l.add(x); });
    if (!Array.from(l).some(x => x.id === t.id)) l.add(t);
    const m = x => { const q = laMarque(x); return (q.langue === langueApp ? "0" : q.langue === "multi" || q.langue === "en" ? "1" : "2") + q.langue + (/4K/.test(q.image) ? "0" : "1") + (/HDR|Vision/.test(q.image) ? "0" : "1") + x.brut; };
    return Array.from(l).sort((a, b) => m(a) < m(b) ? -1 : 1);
  }
  trouve(r) {
    const s = this.ids.get(r.id); if (s) return this.choisit(s);
    const an = +String(r.date || "").slice(0, 4), flous = [];
    for (const n of new Set([r.title, r.original_title].filter(Boolean).map(x => sansAccent(x).replace(/[^a-z0-9]+/g, " ").trim()))) {
      const l = this.noms.get(n) || [], sur = l.filter(t => t.an && an && Math.abs(t.an - an) <= 1);
      if (sur.length) return this.choisit(sur);
      if (n.length > 5) l.forEach(t => { if (!t.an) flous.push(t); });
    }
    return flous.length ? this.choisit(flous) : null;
  }
  parmi(resultats) { const vus = new Set(), l = []; resultats.forEach(r => { const t = this.trouve(r); if (t && !vus.has(t)) { vus.add(t); if (r.note) t.note = Math.round(r.note * 10) / 10; l.push(t); } }); return l; }
  unique(l, n) { const vus = new Set(), r = []; for (const t of l) { if (t.double) continue; const k = t.tmdb || t.cle + t.an; if (!vus.has(k)) { vus.add(k); r.push(t); if (r.length >= (n || 120)) break; } } return r; }
}

/* --- Süper Lig : le calendrier seul, du domaine public (openfootball). Aucun service gratuit n'a ses scores à jour. --- */
const Turquie = {
  CLUBS: {"Kasimpasa": ["Kasımpaşa", ""], "Kasımpaşa SK": ["Kasımpaşa", ""], "Gençlerbirligi": ["Gençlerbirliği", ""], "Çorum": ["Çorum FK", "Çorumspor"], "Amed": ["Amedspor", "Amed SK"], "İstanbul Başakşehir": ["Başakşehir", "İstanbul Başakşehir"],
    "Çaykur Rizespor": ["Rizespor", "Çaykur Rizespor"], "Atiker Konyaspor": ["Konyaspor", ""], "Aytemiz Alanyaspor": ["Alanyaspor", ""], "BB Erzurumspor": ["Erzurumspor", ""], "Gaziantep FK": ["Gaziantep FK", "Gaziantep"]},
  lit(texte) {
    const MOIS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" "), l = [], club = n => { const c = Object.prototype.hasOwnProperty.call(this.CLUBS, n) ? this.CLUBS[n] : [n, ""]; return {nom: c[0], entier: c[1], image: ""}; };
    let an = 0, jour = null, heure1 = null, journee = "";
    String(texte).split("\n").forEach(x => {
      if (x[0] === "▪") { journee = (x.match(/\d+/) || [""])[0]; jour = null; return; }
      const d = x.match(/^\s*(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) ([A-Z][a-z]{2}) (\d{1,2})(?: (\d{4}))?\s*$/);
      if (d) { const m = MOIS.indexOf(d[1]); if (d[3]) an = +d[3] - (m < 6); jour = m >= 0 && an ? [an + (m < 6), m, +d[2]] : null; heure1 = null; return; }
      const m = x.match(/^\s+(?:(\d{1,2}):(\d\d)\s+)?([^\s('].*?)\s+(?:v|\d{1,2}-\d{1,2}(?:\s*\([^)]*\))?)\s+([^\s(].*?)\s*$/);
      if (!jour || !m || x.indexOf("'") >= 0) return;
      if (m[1]) heure1 = [+m[1], +m[2]];
      const h = heure1 || [12, 0];             // heure turque : trois heures de plus que l'heure universelle
      l.push({genre: "match", simple: true, aFixer: !heure1, debut: Date.UTC(jour[0], jour[1], jour[2], h[0] - 3, h[1]) / 1000, a: club(m[3]), b: club(m[4].replace(/\s{2,}.*$/, "")), competition: "Süper Lig", etat: /postponed|cancell?ed|abandoned/i.test(x) ? "reporte" : "avenir", score: null, detail: journee ? T("Journée {0}", journee) : ""});
    });
    return l;
  },
  async matchs() {
    const d = new Date(), an = d.getFullYear() - (d.getMonth() < 6), n = Date.now() / 1000;
    const t = await memo.garde("foot TR1 " + an, .5, () => demande("https://raw.githubusercontent.com/openfootball/europe/master/turkey/" + an + "-" + ("0" + (an + 1) % 100).slice(-2) + "_tr1.txt").catch(e => { if (e.code === 404) return ""; throw e; }));
    return this.lit(t).filter(x => x.debut > n - (x.aFixer ? 2 * 86400 : 3 * 3600));
  }
};

/* --- Football : calendrier, scores, classements --- */
const Foot = {
  appels: [],
  async demande(chemin, jours, q) {
    return memo.garde("foot " + chemin + params(q || {}), jours, async () => {
      for (;;) {                               // dix demandes par minute au plus
        this.appels = this.appels.filter(x => Date.now() - x < 61000);
        if (this.appels.length < 9) break;
        await new Promise(r => setTimeout(r, 1500));
      }
      this.appels.push(Date.now());
      try { return JSON.parse(await demande("https://api.football-data.org/v4" + chemin + (q ? "?" + params(q) : ""), {"X-Auth-Token": cle("football")})); }
      catch (e) {
        if (e.code === 400 || e.code === 401 || e.code === 403) throw new Error(T("football-data.org refuse la clé ou cette compétition."));
        if (e.code === 429) throw new Error(T("Trop de demandes à football-data.org. Réessaie dans une minute."));
        throw e;
      }
    });
  },
  jour(d) { return d.getFullYear() + "-" + ("0" + (d.getMonth() + 1)).slice(-2) + "-" + ("0" + d.getDate()).slice(-2); },
  async matchs(de, a) {                        // jours relatifs à aujourd'hui, dix au plus
    const j = n => { const d = new Date(); d.setDate(d.getDate() + n); return this.jour(d); };
    const r = await this.demande("/matches", de <= 0 && a >= 0 ? .004 : .2, {dateFrom: j(de), dateTo: j(a)});
    const equipe = e => ({nom: (e && (e.shortName || e.name)) || "?", entier: (e && e.name) || "", image: (e && e.crest) || ""});
    return (r.matches || []).map(m => {
      const f = (m.score || {}).fullTime || {}, p = (m.score || {}).penalties || {}, tab = (m.score || {}).duration === "PENALTY_SHOOTOUT" && p.home !== undefined && p.home !== null;
      const etat = {IN_PLAY: "direct", PAUSED: "pause", FINISHED: "fini", AWARDED: "fini", POSTPONED: "reporte", SUSPENDED: "reporte", CANCELLED: "reporte"}[m.status] || "avenir";
      const c = MOTS.COMPETITIONS.find(x => x[0] === (m.competition || {}).code);
      return {genre: "match", debut: Date.parse(m.utcDate) / 1000, a: equipe(m.homeTeam), b: equipe(m.awayTeam), competition: c ? T(c[1]) : (m.competition || {}).name || "", etat,
        score: etat !== "avenir" && f.home !== null && f.home !== undefined ? [f.home - (tab ? p.home : 0), f.away - (tab ? p.away : 0)] : null, detail: tab ? T("Tirs au but : {0} – {1}", p.home, p.away) : m.matchday ? T("Journée {0}", m.matchday) : ""};
    });
  },
  async classement(code) {
    const r = await this.demande("/competitions/" + code + "/standings", .04);
    return (r.standings || []).filter(s => !s.type || s.type === "TOTAL").map(s => ({groupe: String(s.group || "").replace(/GROUP_|Group /, ""), lignes: (s.table || []).map(x => [x.position, (x.team || {}).crest, (x.team || {}).shortName || (x.team || {}).name, x.playedGames, x.won, x.draw, x.lost, x.goalDifference, x.points])}));
  },
  async buteurs(code) {
    const r = await this.demande("/competitions/" + code + "/scorers", .15, {limit: 30});
    return (r.scorers || []).map((s, i) => [i + 1, (s.team || {}).crest, (s.player || {}).name, (s.team || {}).shortName || "", s.playedMatches, s.goals, s.assists || 0]);
  }
};

/* --- Sous-titres --- */
const SousTitres = {
  async demande(chemin, corps) {
    const h = {"Api-Key": cle("subtitles"), "User-Agent": "EclaTV v1.2.1", Accept: "application/json"};
    if (corps) h["Content-Type"] = "application/json";
    try { return JSON.parse(await demande("https://api.opensubtitles.com/api/v1" + chemin, h, corps ? JSON.stringify(corps) : "")); }
    catch (e) {
      if (e.code === 401 || e.code === 403) throw new Error(T("OpenSubtitles refuse la clé."));
      if (e.code === 406 || e.code === 429) throw new Error(T("La limite de téléchargements d'OpenSubtitles est atteinte. Réessaie plus tard."));
      throw e;
    }
  },
  async cherche(langue, t, ep, tmdb) {
    const q = {languages: langue, order_by: "download_count", order_direction: "desc"};
    if (ep) { q.season_number = ep.saison; q.episode_number = ep.numero; }
    if (tmdb) q[ep ? "parent_tmdb_id" : "tmdb_id"] = tmdb; else { q.query = t.nom.toLowerCase(); if (t.an && !ep) q.year = t.an; }
    const r = await this.demande("/subtitles?" + params(q));
    return (r.data || []).map(x => x.attributes || {}).filter(a => a.files && a.files[0] && a.files[0].file_id)
      .map(a => ({id: a.files[0].file_id, nom: a.release || a.files[0].file_name || t.nom, fois: a.download_count || 0, sourds: !!a.hearing_impaired}));
  },
  prend(id) {                                  // le service compte les téléchargements : jamais deux fois le même
    return memo.garde("srt " + id, 3650, async () => { const r = await this.demande("/download", {file_id: id, sub_format: "srt"}); if (!r.link) throw new Error(T("OpenSubtitles n'a pas donné ce fichier.")); return demande(r.link); });
  },
  lit(texte) {
    const l = [], H = /(?:(\d{1,2}):)?(\d{2}):(\d{2})[,.](\d{1,3})\s*-->\s*(?:(\d{1,2}):)?(\d{2}):(\d{2})[,.](\d{1,3})/;
    let c = null;
    texte.split(/\r?\n/).concat("").forEach(x => {
      const m = x.match(H);
      if (m) { const s = i => (+m[i] || 0) * 3600 + +m[i + 1] * 60 + +m[i + 2] + +("0." + m[i + 3]); c = {de: s(1), a: s(5), nom: ""}; l.push(c); }
      else if (!x.trim()) c = null;
      else if (c) c.nom += (c.nom ? "\n" : "") + x.replace(/<[^>]*>|\{[^}]*\}/g, "").trim();
    });
    return l.filter(x => x.nom);
  }
};

/* --- Portails Stalker (Ministra) : une adresse MAC au lieu d'un mot de passe --- */
class Stalker {
  /* Ce que la source annonce, sauf si l'utilisateur sait qu'elle en accepte plus. */
  get connexions() { return this.s && this.s.permises || this.annoncees; }
  set connexions(n) { this.annoncees = n; }
  constructor(s) { this.s = s; this.lots = {}; this.jeton = ""; this.quand = 0; }
  static mac(t) { const c = String(t || "").replace(/[^0-9a-f]/gi, "").toUpperCase(); return c.length === 12 ? c.match(/../g).join(":") : ""; }
  async brut(q) {
    const h = {"User-Agent": "Mozilla/5.0 (QtEmbedded; U; Linux; C) AppleWebKit/533.3 (KHTML, like Gecko) MAG200 stbapp ver: 2 rev: 250 Safari/533.3", "X-User-Agent": "Model: MAG250; Link: WiFi",
      Cookie: "mac=" + encodeURIComponent(this.s.identifiant) + "; stb_lang=en; timezone=Europe%2FParis"};
    if (this.jeton) h.Authorization = "Bearer " + this.jeton;
    try { const r = JSON.parse(await demande(this.adresse + "?" + params(Object.assign({JsHttpRequest: "1-xml"}, q)), h)); return r && r.js; }
    catch (e) { if (e instanceof SyntaxError) return null; throw e; }
  }
  async session() {
    if (this.jeton && Date.now() - this.quand < 12e5) return;
    if (this.enCours) return this.enCours;
    return this.enCours = (async () => {
      try {
        this.jeton = "";
        const essais = this.adresse ? [this.adresse] : /\.php$/.test(this.s.url) ? [this.s.url] : ["/portal.php", "/server/load.php", "/stalker_portal/server/load.php", "/c/portal.php"].map(c => new URL(this.s.url).origin + c);
        let souci = null;
        for (const a of essais) {
          this.adresse = a;
          let r = null;
          try { r = await this.brut({type: "stb", action: "handshake", token: ""}); } catch (e) { souci = souci || e; if (!e.code) { this.adresse = ""; throw e; } }
          if (r && r.token) { this.jeton = String(r.token); this.quand = Date.now(); break; }
          this.adresse = "";
        }
        if (!this.jeton) throw souci || new Error(T("Ce serveur ne répond pas comme un portail Stalker."));
        const p = await this.brut({type: "stb", action: "get_profile", hd: 1, num_banks: 2, stb_type: "MAG250", auth_second_step: 1});
        if (p && (String(p.status) === "2" || p.block_msg)) { this.jeton = ""; throw new Error(T("Le portail refuse cette adresse MAC.")); }
      } finally { this.enCours = null; }
    })();
  }
  async api(q) {
    await this.session();
    let r = await this.brut(q);
    if (r === null || r === false || r === undefined) { this.quand = 0; await this.session(); r = await this.brut(q); }
    return r;
  }
  async ouvre() {
    this.s.identifiant = Stalker.mac(this.s.identifiant);
    if (!this.s.identifiant) throw new Error(T("L'adresse MAC doit ressembler à 00:1A:79:12:34:56."));
    if (!/^https?:\/\//i.test(this.s.url)) this.s.url = "http://" + this.s.url.trim();
    adresse(this.s.url);
    this.connexions = 1;
    await this.session();
    const l = await this.contenu("tv", null);
    if (!l.length) throw new Error(T("Le portail n'a pas renvoyé la liste des chaînes."));
    try { const i = await this.api({type: "account_info", action: "get_main_info"}); this.fin = Date.parse((i && (i.phone || i.end_date)) || "") / 1000 || 0; } catch (e) { /* la date de fin n'est qu'une information */ }
  }
  async groupes(g) {
    const r = await this.api(g === "tv" ? {type: "itv", action: "get_genres"} : {type: g === "film" ? "vod" : "series", action: "get_categories"});
    return (Array.isArray(r) ? r : []).filter(x => x && x.id !== "*").map(x => ({id: String(x.id), nom: String(x.title || "")}));
  }
  lien(genre, cmd, serie) { return "stalker:" + JSON.stringify([genre, cmd, serie || ""]); }
  async contenu(g, groupe) {
    const k = g + ":" + groupe;
    if (this.lots[k]) return this.lots[k];
    if (g === "tv") {
      if (!this.lots["tv:null"]) {
        const r = await this.api({type: "itv", action: "get_all_channels"}), o = new URL(this.s.url).origin;
        this.lots["tv:null"] = (Array.isArray(r) ? r : (r && r.data) || []).filter(x => x && x.id && x.cmd).map(x => ({genre: "tv", id: String(x.id), nom: String(x.name || "").trim(), groupe: String(x.tv_genre_id), numero: nombre(x.number),
          epg: "", archive: 0, image: x.logo ? (/:\/\//.test(x.logo) ? x.logo : o + "/stalker_portal/misc/logos/320/" + x.logo) : "", urls: [this.lien("itv", x.cmd)]}));
      }
      return groupe === null ? this.lots["tv:null"] : this.lots["tv:null"].filter(t => t.groupe === groupe);
    }
    const page = p => this.api({type: g === "film" ? "vod" : "series", action: "get_ordered_list", category: groupe === null ? "*" : groupe, genre: "*", sortby: "added", p});
    const un = (await page(1)) || {}, n = Math.min(groupe === null ? 60 : 40, Math.ceil(nombre(un.total_items) / (nombre(un.max_page_items) || 14))), lots = [un];
    for (let p = 2; p <= n; p += 3) lots.push(...await Promise.all([p, p + 1, p + 2].filter(x => x <= n).map(page)));
    const o = new URL(this.s.url).origin;
    return this.lots[k] = [].concat(...lots.map(l => (l && l.data) || [])).filter(x => x && x.id).map(x => {
      const t = titreNet(x.name), dedans = g === "film" && String(x.is_series) === "1";
      return {genre: dedans || g === "serie" ? "serie" : "film", id: (dedans ? "v" : "") + x.id, brut: x.name, nom: t.nom, an: nombre(x.year) || t.an, note: Math.min(10, nombre(x.rating_imdb)), groupe: String(x.category_id), tmdb: nombre(x.tmdb_id),
        image: x.screenshot_uri ? (x.screenshot_uri[0] === "/" ? o + x.screenshot_uri : x.screenshot_uri) : "", date: Date.parse(String(x.added || "").replace(" ", "T")) / 1000 || 0, resume: x.description || "", urls: dedans || g === "serie" ? [] : [this.lien("vod", x.cmd)]};
    });
  }
  async details(t) {
    const d = {resume: t.resume || "", acteurs: "", realisateur: "", genres: "", fond: "", image: "", duree: 0, note: 0, episodes: []};
    if (t.genre === "film") return d;
    const r = await this.api({type: t.id[0] === "v" ? "vod" : "series", action: "get_ordered_list", movie_id: t.id.replace("v", ""), season_id: 0, episode_id: 0, p: 1});
    ((r && r.data) || []).forEach((x, i) => {
      const s = +(String(x.name || "").match(/\d+/) || [i + 1])[0];
      (x.series || []).forEach(n => d.episodes.push({genre: "episode", id: t.id + "-" + s + "-" + n, saison: s, numero: +n, nom: "", resume: "", duree: 0, urls: [this.lien("vod", x.cmd, n)]}));
      d.resume = d.resume || x.description || "";
    });
    d.episodes.sort((a, b) => a.saison - b.saison || a.numero - b.numero);
    return d;
  }
  async resout(url) {                          // la vraie adresse ne vaut que quelques instants
    if (url.indexOf("stalker:") !== 0) return url;
    const l = JSON.parse(url.slice(8)), r = await this.api({type: l[0], action: "create_link", cmd: l[1], series: l[2], forced_storage: "undefined", disable_ad: 0, download: 0});
    const fin = x => String(x || "").trim().split(/\s+/).pop(), bon = u => /^(https?|rtsp|rtmp):\/\//.test(u) && u.indexOf("/localhost/") < 0;
    const a = fin(r && r.cmd), b = fin(l[1]);
    if (!bon(a) && !bon(b)) throw new Error(T("Le portail n'a pas donné d'adresse pour cette vidéo."));
    return bon(a) ? a : b;
  }
  adressesGuide() { return []; }
  replay() { return null; }
  async guide(c) {
    const r = await this.api({type: "itv", action: "get_short_epg", ch_id: c.id, size: 6});
    return (Array.isArray(r) ? r : []).map(p => ({de: nombre(p.start_timestamp), a: nombre(p.stop_timestamp), nom: p.name || "", resume: p.descr || ""})).filter(p => p.a > Date.now() / 1000);
  }
}

/* --- Jellyfin : les vidéos rangées par l'utilisateur sur son propre PC --- */
class Jellyfin {
  constructor(s) { this.s = s; this.lots = {}; this.jeton = ""; this.membre = ""; }
  /* « 192.168.1.20 » → « http://192.168.1.20:8096 » */
  static adresse(t) {
    let u = String(t || "").trim().split("#")[0].replace(/\/+$/, "").replace(/\/web(\/.*)?$/, "");
    if (!u) throw new Error(T("L'adresse du serveur manque."));
    if (!/^https?:\/\//i.test(u)) u = "http://" + u;
    let p; try { p = new URL(u); } catch (e) { throw new Error(T("L'adresse du serveur est mal écrite.")); }
    const chemin = p.pathname.replace(/\/+$/, "");
    return p.protocol + "//" + p.hostname + (p.port ? ":" + p.port : p.protocol === "http:" && !chemin && !/^http:\/\/[^/]+:80$/i.test(u) ? ":8096" : "") + chemin;
  }
  async brut(chemin, q, corps) {
    const h = {Authorization: "MediaBrowser Client=\"EclaTV\", Device=\"TV\", DeviceId=\"eclatv-" + this.s.appareil + "\", Version=\"" + Natif.version() + "\"" + (this.jeton ? ", Token=\"" + this.jeton + "\"" : ""), Accept: "application/json"};
    if (corps) h["Content-Type"] = "application/json";
    const t = await demande(this.s.url + chemin + (q ? "?" + params(q) : ""), h, corps ? JSON.stringify(corps) : "");
    try { return JSON.parse(t); } catch (e) { throw new Error(T("Ce serveur ne répond pas comme un serveur Jellyfin.")); }
  }
  async entre() {
    if (this.jeton) return;
    return this.enCours = this.enCours || (async () => {
      try {
        const r = await this.brut("/Users/AuthenticateByName", null, {Username: this.s.identifiant, Pw: this.s.secret || ""});
        if (!r || !r.AccessToken || !r.User) throw new Error(T("Ce serveur ne répond pas comme un serveur Jellyfin."));
        this.jeton = r.AccessToken; this.membre = r.User.Id;
      } catch (e) {
        if (e.code === 400 || e.code === 401 || e.code === 403) throw new Error(T("Jellyfin refuse cet identifiant ou ce mot de passe."));
        if (e.code === 404 || e.code === 405) throw new Error(T("Ce serveur ne répond pas comme un serveur Jellyfin."));
        throw e;
      } finally { this.enCours = null; }
    })();
  }
  async api(chemin, q) {
    await this.entre();
    const avant = this.jeton, va1 = () => this.brut(chemin, Object.assign({userId: this.membre}, q));
    try { return await va1(); }
    catch (e) { if (e.code !== 401) throw e; }
    if (this.jeton === avant) this.jeton = "";      // l'accès a été retiré dans Jellyfin : une nouvelle connexion, une seule fois
    await this.entre();
    return va1();
  }
  async ouvre() {
    this.s.url = Jellyfin.adresse(this.s.url);
    this.s.appareil = this.s.appareil || Date.now().toString(36) + Math.random().toString(36).slice(2, 10);
    this.jeton = "";
    const l = await this.rayons1();
    let n = 0; for (const b of l) n += (await this.api("/Items", {parentId: b.id, recursive: true, includeItemTypes: "Movie,Video,MusicVideo,Series", limit: 1, enableTotalRecordCount: true})).TotalRecordCount || 0;
    if (!n) throw new Error(T("Jellyfin répond, mais il ne contient encore aucune vidéo. Ajoute une médiathèque dans Jellyfin, puis recommence."));
  }
  async rayons1() {
    if (!this.salles) this.salles = ((await this.api("/UserViews")).Items || []).filter(x => x && x.Id && ["boxsets", "playlists", "music", "livetv", "books", "photos"].indexOf(String(x.CollectionType || "").toLowerCase()) < 0).map(x => ({id: x.Id, nom: x.Name || "Jellyfin"}));
    return this.salles;
  }
  async groupes(genre) { if (genre === "tv") return []; const l = await this.contenu(genre, null), g = new Set(l.map(t => t.groupe)); return (await this.rayons1()).filter(x => g.has(x.id)); }
  image(x, sorte, l) { const m = sorte === "Backdrop" ? (x.BackdropImageTags || [])[0] : (x.ImageTags || {})[sorte]; return m ? this.s.url + "/Items/" + x.Id + "/Images/" + sorte + "?maxWidth=" + l + "&quality=90&tag=" + encodeURIComponent(m) : ""; }
  lien(x) { return "jellyfin:" + x.Id + "." + (String(x.Container || "").split(",")[0].replace(/\W/g, "").toLowerCase() || "mkv"); }
  contenu(genre, groupe) {
    if (groupe !== null) return this.contenu(genre, null).then(l => l.filter(t => t.groupe === groupe));
    return this.lots[genre] = this.lots[genre] || this.tout(genre).catch(e => { delete this.lots[genre]; throw e; });
  }
  async tout(genre) {
    if (genre === "tv") return [];
    const l = [], vus = new Set();
    for (const b of await this.rayons1()) for (let de = 0; ; de += 500) {
      const r = await this.api("/Items", {parentId: b.id, recursive: true, includeItemTypes: genre === "film" ? "Movie,Video,MusicVideo" : "Series", startIndex: de, limit: 500, fields: "ProviderIds,DateCreated,Width,Height", sortBy: "SortName", enableTotalRecordCount: true}), lot = (r.Items || []).filter(x => x && x.Id);
      lot.forEach(x => {
        if (vus.has(x.Id)) return; vus.add(x.Id);      // un même film peut être dans deux médiathèques
        const t = titreNet(x.Name || T("Sans titre")), k4 = x.Width > 3000 || x.Height > 1600;
        l.push({genre, id: x.Id, brut: (x.Name || "") + (k4 ? " 4K" : ""), nom: t.nom, cle: cleNom(t.nom), an: nombre(x.ProductionYear) || t.an, note: Math.min(10, nombre(x.CommunityRating)), groupe: b.id, tmdb: nombre((x.ProviderIds || {}).Tmdb),
          image: this.image(x, "Primary", 342), date: Date.parse(x.DateCreated || "") / 1000 || 0, urls: genre === "film" ? [this.lien(x)] : []});
      });
      if (!lot.length || de + 500 >= (r.TotalRecordCount || 0)) break;
    }
    return l;
  }
  async details(t) {
    const x = await this.api("/Items/" + t.id), noms = q => (x.People || []).filter(p => p.Type === q).map(p => p.Name).join(", ");
    const d = {resume: x.Overview || "", acteurs: noms("Actor"), realisateur: noms("Director"), genres: (x.Genres || []).join(", "), fond: this.image(x, "Backdrop", 1280), image: this.image(x, "Primary", 500), duree: nombre(x.RunTimeTicks) / 1e7, note: 0, tmdb: nombre((x.ProviderIds || {}).Tmdb), ba: "", episodes: []};
    if (t.genre === "serie") {
      const r = await this.api("/Shows/" + t.id + "/Episodes", {fields: "Overview"});
      (r.Items || []).filter(e => e && e.Id && e.LocationType !== "Virtual").forEach((e, i) => d.episodes.push({genre: "episode", id: e.Id, saison: nombre(e.ParentIndexNumber), numero: nombre(e.IndexNumber) || i + 1, nom: e.Name || "", resume: e.Overview || "", duree: nombre(e.RunTimeTicks) / 1e7, urls: [this.lien(e)]}));
      d.episodes.sort((a, b) => (a.saison || 999) - (b.saison || 999) || a.numero - b.numero);
    }
    return d;
  }
  /* « static » : le fichier part tel quel, sans conversion ni perte. */
  async resout(url) {
    if (url.indexOf("jellyfin:") !== 0) return url;
    await this.entre();
    const m = url.slice(9).split(".");
    return this.s.url + "/Videos/" + m[0] + "/stream." + (m[1] || "mkv") + "?" + params({static: true, ApiKey: this.jeton});
  }
  adressesGuide() { return []; }
  replay() { return null; }
  async guide() { return []; }
}
