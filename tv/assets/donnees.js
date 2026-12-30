"use strict";
/* Sources : codes Xtream et listes M3U. Rien ici ne touche à l'écran. */
const garde = {
  lit(nom, defaut) { try { const v = JSON.parse(localStorage.getItem(nom)); return v === null ? defaut : v; } catch (e) { return defaut; } },
  ecrit(nom, valeur) { try { localStorage.setItem(nom, JSON.stringify(valeur)); } catch (e) { /* mémoire pleine */ } }
};
const sansAccent = t => { t = String(t || ""); return (/^[\x00-\x7f]*$/.test(t) ? t : t.normalize("NFD").replace(/[\u0300-\u036f]/g, "")).toLowerCase(); };
/* Un long calcul par petits morceaux : la télécommande répond pendant ce temps. */
async function parLots(l, fait) {
  let fin = performance.now() + 10;
  for (let i = 0; i < l.length; i++) { fait(l[i], i); if (i % 100 === 99 && performance.now() > fin) { await new Promise(r => setTimeout(r)); fin = performance.now() + 10; } }
}
/* Le travail de fond attend que la télécommande se repose, et qu'aucune vidéo ne vienne de s'ouvrir. */
let derniereTouche = Date.now();
const libre = ms => new Promise(r => { const voit = () => Date.now() - derniereTouche >= ms ? r() : setTimeout(voit, 400); voit(); });
let fileFond = Promise.resolve();
const enFond = fait => fileFond = fileFond.then(() => libre(typeof enLecture !== "undefined" && enLecture ? 120000 : 20000)).then(fait).catch(() => {});
const JOUR = 864e5;
const cleNom = n => sansAccent(n).replace(/[^a-z0-9]+/g, " ").trim();
const nombre = v => { const n = parseFloat(v); return isFinite(n) ? n : 0; };
const QUALITES = [["4K", /\b(4k|uhd|2160p)\b/i, 3], ["FHD", /\b(fhd|full ?hd|1080[pi])\b/i, 2], ["HD", /\b(hd|720p)\b/i, 1], ["SD", /\b(sd|480p|576[pi])\b/i, 0]];
const EXTRAS = /\b(4k|uhd|2160p|fhd|full ?hd|1080[pi]|hd|720p|sd|480p|576[pi]|hevc|h\.?265|h\.?264|50 ?fps|60 ?fps|raw)\b/ig;
function qualite(nom) { const q = QUALITES.find(x => x[1].test(nom)); return q ? {nom: q[0], rang: q[2]} : {nom: "Normale", rang: 0.5}; }
function base(nom) { return nom.replace(EXTRAS, " ").replace(/[(\[]\s*[)\]]/g, " ").replace(/\s+/g, " ").trim().replace(/^[\s|._:-]+|[\s|._:-]+$/g, "") || nom; }
/* « 4K-FR-HDR - Mon film » → langue « fr » et pastille « 4K HDR », d'après ce qu'annonce la source. */
const SIGLES = {FR: "fr", VF: "fr", VFF: "fr", VFQ: "fr", TRUEFRENCH: "fr", FRENCH: "fr", EN: "en", ENG: "en", UK: "en", US: "en", TR: "tr", TUR: "tr", DE: "de", GER: "de", ES: "es", SPA: "es", LAT: "es", IT: "it", ITA: "it",
  PT: "pt", POR: "pt", BR: "pt", AR: "ar", ARA: "ar", NL: "nl", PL: "pl", RU: "ru", RO: "ro", GR: "el", AL: "sq", SE: "sv", NO: "no", DK: "da", FI: "fi", IN: "hi", JP: "ja", KR: "ko", MULTI: "multi", VOSTFR: "vost", VOST: "vost", SUB: "vost"};
const PREFIXE = new RegExp("^\\s*(?:(?:" + Object.keys(SIGLES).join("|") + "|4K|UHD|2160P|3840P|FHD|1080P|HD|720P|SD|HDR10\\+?|HDR|DV|SDR|HEVC|X265|H265)(?:[-+ /.]+(?=[A-Z0-9])|(?=\\s*[-:|]))){1,5}\\s*[-:|]\\s+");
/* « NETFLIX ⁴ᴷ ᴰⱽ » → « NETFLIX 4K DV » */
const PETITS = /[\u02b0-\u02ff\u1d2c-\u1d6a\u2c7c\u2c7d\u1d78\u1d9b-\u1dbf\u2070-\u209c\u00b2\u00b3\u00b9ʜᴅꜰꜱᴋᴜʀᴀᴡ]+/g, GRANDS = {"ʜ": "H", "ᴅ": "D", "ꜰ": "F", "ꜱ": "S", "ᴋ": "K", "ᴜ": "U", "ʀ": "R", "ᴀ": "A", "ᴡ": "W"};
const lisible = t => String(t || "").replace(PETITS, m => " " + m.normalize("NFKC").replace(/./g, c => GRANDS[c] || c) + " ");
function marques(brut, groupe) {
  brut = lisible(brut); groupe = lisible(groupe);
  const p = brut.match(PREFIXE), tete = (p ? p[0] : "") + " " + (brut.match(/[|\[(][^|\])]{1,16}[|\])]/g) || []).join(" "), code = l => { const m = l.find(x => Object.prototype.hasOwnProperty.call(SIGLES, x)); return m ? SIGLES[m] : ""; };
  let l = code(tete.split(/[^A-Z0-9]+/));
  if (!l) { const m = brut.match(/\b(TRUEFRENCH|FRENCH|VOSTFR|VOST|MULTI|VFF|VFQ|VF)\b/i); if (m) l = SIGLES[m[1].toUpperCase()]; }
  if (!l) { const g = sansAccent(groupe), m = [["vost", "vost"], ["multi", "multi"], ["franc", "fr"], ["french", "fr"], ["english", "en"], ["anglais", "en"], ["turk", "tr"], ["turc", "tr"]].find(x => g.indexOf(x[0]) >= 0); l = code(groupe.split(/[^A-Z0-9]+/).slice(0, 3)) || (m ? m[1] : ""); }
  const tout1 = brut + " " + groupe;
  return {langue: l, image: [/\b(4K|UHD|2160P?|3840P?)\b/i.test(tout1) ? "4K" : "", /\bDOLBY ?VISION\b|\bDV\b/.test(tout1) ? "Dolby Vision" : /\bHDR(?:10)?\b/.test(tout1) ? "HDR" : ""].filter(Boolean).join(" ")};
}
/* Codes de langue lus dans les vidéos, en deux ou trois lettres. */
const COURTS = {fre: "fr", fra: "fr", eng: "en", tur: "tr", ara: "ar", spa: "es", ger: "de", deu: "de", ita: "it", por: "pt", dut: "nl", nld: "nl", pol: "pl", rus: "ru", rum: "ro", ron: "ro", gre: "el", ell: "el", alb: "sq", sqi: "sq", swe: "sv", nor: "no", nob: "no",
  dan: "da", fin: "fi", hin: "hi", jpn: "ja", kor: "ko", chi: "zh", zho: "zh", cze: "cs", ces: "cs", slo: "sk", slk: "sk", hun: "hu", bul: "bg", hrv: "hr", srp: "sr", ukr: "uk", heb: "he", per: "fa", fas: "fa", kur: "ku", tha: "th", vie: "vi", ind: "id", cat: "ca"};
const NOMS_LANGUES = {fr: "Français", en: "Anglais", tr: "Turc", ar: "Arabe", es: "Espagnol", de: "Allemand", it: "Italien", pt: "Portugais", nl: "Néerlandais", pl: "Polonais", ru: "Russe", ro: "Roumain", el: "Grec", sq: "Albanais", sv: "Suédois", no: "Norvégien", da: "Danois",
  fi: "Finnois", hi: "Hindi", ja: "Japonais", ko: "Coréen", zh: "Chinois", cs: "Tchèque", sk: "Slovaque", hu: "Hongrois", bg: "Bulgare", hr: "Croate", sr: "Serbe", uk: "Ukrainien", he: "Hébreu", fa: "Persan", ku: "Kurde", th: "Thaï", vi: "Vietnamien", id: "Indonésien", ca: "Catalan"};
function nomLangue(c) { c = String(c || "").toLowerCase().split("-")[0]; c = COURTS[c] || c; return NOMS_LANGUES[c] ? T(NOMS_LANGUES[c]) : c && !/^(und|mis|mul|zxx)$/.test(c) ? c.toUpperCase() : T("Non précisée"); }
const nomsLangues = l => { const n = Array.from(new Set((l || []).map(nomLangue))); return n.length === 1 && n[0] === T("Non précisée") ? [] : n; };
function titreNet(nom) {
  let t = lisible(nom).replace(/(?:\s+(?:4K|UHD|3840P|2160P|FHD|HDR|DV))+\s*$/, "").replace(PREFIXE, "").replace(/^\s*[|\[(]?\s*[A-Z]{2,5}(?:[- ](?:FHD|UHD|HD|4K))?\s*[|\])]\s*/, "").replace(/^[A-Z]{2,3}\s+-\s+/, "");
  const an = t.match(/[(\[]((?:19|20)\d\d)[)\]]/) || t.match(/\s-\s((?:19|20)\d\d)\s*$/);
  if (an) t = t.replace(an[0], " ");
  return {nom: t.replace(/\s+/g, " ").trim() || String(nom), an: an ? +an[1] : 0};
}
const ADULTE = /\b(xxx|x[- ]rated|adults?|adultes?|adulti|porn\w*|erotic\w*|erotique\w*|hentai|yetiskin)\b|(\+ ?18|18 ?\+)(?!\d)/;

async function demande(url, h, b) {
  const r = await fetch("/net?u=" + encodeURIComponent(url) + (h ? "&h=" + encodeURIComponent(JSON.stringify(h)) : "") + (b ? "&b=" + encodeURIComponent(b) : ""));
  const t = await r.text(), n = t.indexOf("\n"), tete = n < 0 ? t : t.slice(0, n);
  if (tete !== "OK") {
    const c = tete.match(/ \(code (\d+)\)/), e = new Error(tete.indexOf("ERR ") !== 0 ? T("La connexion a été interrompue.") : c ? T(tete.slice(4, c.index)) + c[0] + "." : T(tete.slice(4)));
    e.code = c ? +c[1] : 0;
    throw e;
  }
  return t.slice(3);
}
/* Une très longue liste est lue à côté, puis donnée par petits morceaux : l'écran ne se fige pas. */
let ouvrier = null, suiviOuvrier = new Map(), numeroOuvrier = 0;
function faitOuvrier() {
  const code = `onmessage = async e => {
    const d = e.data; if (d.suite) return self["s" + d.id] && self["s" + d.id]();
    try {
      const t = await (await fetch(d.u)).text(), n = t.indexOf("\\n"), tete = n < 0 ? t : t.slice(0, n);
      if (tete !== "OK") return postMessage({id: d.id, refus: true});
      const l = JSON.parse(t.slice(3)); if (!Array.isArray(l)) return postMessage({id: d.id, refus: true});
      for (let i = 0; i < l.length; i += 300) { const p = new Promise(r => { self["s" + d.id] = r; }); postMessage({id: d.id, l: l.slice(i, i + 300)}); await p; }
      postMessage({id: d.id, fin: true});
    } catch (x) { postMessage({id: d.id, refus: true}); }
  };`;
  const o = new Worker(URL.createObjectURL(new Blob([code], {type: "text/javascript"})));
  o.onmessage = e => { const s = suiviOuvrier.get(e.data.id); if (s) s(e.data); };
  o.onerror = () => { ouvrier = false; suiviOuvrier.forEach(s => s({refus: true})); };
  return o;
}
/* Faux : l'ouvrier n'a pas pu, il faut demander comme d'habitude. */
function parOuvrier(url, fait) {
  if (ouvrier === null) try { ouvrier = faitOuvrier(); } catch (e) { ouvrier = false; }
  if (!ouvrier) return Promise.resolve(false);
  const id = ++numeroOuvrier;
  return new Promise(r => {
    const fini = v => { suiviOuvrier.delete(id); r(v); };
    suiviOuvrier.set(id, d => {
      if (d.refus) return fini(false); if (d.fin) return fini(true);
      try { d.l.forEach(fait); } catch (e) { return fini(false); }
      setTimeout(() => ouvrier && ouvrier.postMessage({id, suite: true}), 4);
    });
    ouvrier.postMessage({id, u: location.origin + "/net?u=" + encodeURIComponent(url)});
  });
}
function adresse(texte) {
  let u = String(texte || "").trim();
  if (!u) throw new Error(T("L'adresse du serveur manque."));
  if (!/^https?:\/\//i.test(u)) u = "http://" + u;
  let p; try { p = new URL(u); } catch (e) { throw new Error(T("L'adresse du serveur est mal écrite.")); }
  return p.origin;
}

class Xtream {
  /* Ce que la source annonce, sauf si l'utilisateur sait qu'elle en accepte plus. */
  get connexions() { return this.s && this.s.permises || this.annoncees; }
  set connexions(n) { this.annoncees = n; }
  constructor(s) { this.s = s; this.lots = {}; }
  lien(action, plus) {
    const q = Object.assign({username: this.s.identifiant, password: this.s.secret}, action ? {action} : {}, plus);
    return this.s.url + "/player_api.php?" + Object.keys(q).map(k => k + "=" + encodeURIComponent(q[k])).join("&");
  }
  async api(action, plus) {
    const t = await demande(this.lien(action, plus));
    try { return JSON.parse(t); } catch (e) { throw new Error(T("Ce serveur ne répond pas comme un serveur Xtream.")); }
  }
  async ouvre() {
    this.s.url = adresse(this.s.url);
    const c = await this.api(), u = c && c.user_info;
    if (!u) throw new Error(T("Ce serveur ne répond pas comme un serveur Xtream."));
    const refus = t => { const e = new Error(t); e.refus = true; return e; };
    if (String(u.auth) === "0") throw refus(T("Identifiant ou mot de passe refusé par le serveur."));
    const etat = String(u.status || "Active").toLowerCase();
    if (etat !== "active" && etat !== "trial") throw refus(T("Cet abonnement {0}.", T({expired: "a expiré", banned: "est bloqué", disabled: "est désactivé"}[etat] || "n'est pas actif")));
    this.statut = etat; this.actives = nombre(u.active_cons); this.essai = String(u.is_trial) === "1";
    this.fin = nombre(u.exp_date);
    this.connexions = nombre(u.max_connections);
    this.fuseau = (c.server_info && c.server_info.timezone) || "";
    this.formats = Array.isArray(u.allowed_output_formats) ? u.allowed_output_formats : [];
  }
  chemin(genre, id, ext) { return [this.s.url, genre, encodeURIComponent(this.s.identifiant), encodeURIComponent(this.s.secret), encodeURIComponent(id) + "." + ext].join("/"); }
  /* Les listes sont gardées sur la télé : le démarrage suivant ne les attend plus. */
  async deja(quoi, demande1, neuve) {
    if (!this.memoire) return demande1();
    const k = "lot " + this.memoire + " " + quoi, pour = this.s.url + this.s.identifiant + this.s.secret, m = await memo.litListe(k).catch(() => null);
    const prend = async () => { const l = await demande1(); this.quand = Date.now(); if (l.length) setTimeout(() => memo.ecritListe(k, {quand: Date.now(), pour}, l), 2500); return l; };
    if (!m || m.pour !== pour || !m.l.length) return prend();
    if (Date.now() - m.quand > JOUR) enFond(() => prend().then(neuve));      // une fois par jour, quand personne ne touche à rien
    this.quand = Math.min(this.quand || Infinity, m.quand); return m.l;
  }
  groupes(genre) { return this.deja("groupes " + genre, () => this.groupes1(genre), () => { if (this.neuve) this.neuve(genre); }); }
  async groupes1(genre) {
    const r = await this.api({tv: "get_live_categories", film: "get_vod_categories", serie: "get_series_categories"}[genre]);
    return (Array.isArray(r) ? r : []).map(c => ({id: String(c.category_id), nom: String(c.category_name || "Sans catégorie").trim()}));
  }
  /* groupe : numéro de catégorie, ou null pour tout. Chaque réponse est gardée le temps de la séance. */
  async contenu(genre, groupe) {
    const cle = genre + ":" + groupe;
    if (this.lots[genre + ":null"] && groupe !== null) return this.lots[genre + ":null"].filter(t => t.groupe === groupe);
    if (this.lots[cle]) return this.lots[cle];
    const c = this.cours = this.cours || {}; if (c[cle]) return c[cle];      // demandée deux fois en même temps : une seule réponse sert aux deux
    c[cle] = (groupe === null ? this.deja(genre, () => this.contenu1(genre, null), l => { this.lots[cle] = l; if (this.neuve) this.neuve(genre); }) : this.contenu1(genre, groupe)).then(l => { delete c[cle]; return this.lots[cle] = l; }, e => { delete c[cle]; throw e; });
    return c[cle];
  }
  async contenu1(genre, groupe) {
    const action = {tv: "get_live_streams", film: "get_vod_streams", serie: "get_series"}[genre], lit1 = this["lit_" + genre].bind(this);
    let l = []; const prend1 = x => { if (x && (x.stream_id || x.series_id)) l.push(lit1(x)); };
    if (groupe === null && await parOuvrier(this.lien(action), prend1)) return l;
    const r = await this.api(action, groupe === null ? {} : {category_id: groupe}); l = [];
    if (!Array.isArray(r)) throw new Error(T("Le serveur n'a pas envoyé cette liste."));
    await parLots(r, prend1); return l;
  }
  lit_tv(x) {
    const id = String(x.stream_id), ts = this.chemin("live", id, "ts"), hls = this.chemin("live", id, "m3u8");
    const f = this.formats;
    return {genre: "tv", id, nom: String(x.name || "Chaîne sans nom").trim(), image: x.stream_icon || "", groupe: String(x.category_id),
      archive: nombre(x.tv_archive) ? Math.min(30, nombre(x.tv_archive_duration) || 1) : 0, epg: x.epg_channel_id || "", numero: nombre(x.num),
      urls: f.length && f.indexOf("m3u8") < 0 ? [ts] : f.length && f.indexOf("ts") < 0 ? [hls] : [hls, ts]};
  }
  lit_film(x) {
    const id = String(x.stream_id), t = titreNet(x.name);
    return {genre: "film", id, brut: x.name, nom: t.nom, cle: cleNom(t.nom), an: nombre(x.year) || t.an, image: x.stream_icon || "", note: nombre(x.rating), groupe: String(x.category_id), tmdb: nombre(x.tmdb),
      date: nombre(x.added), urls: [this.chemin("movie", id, x.container_extension || "mp4")]};
  }
  lit_serie(x) {
    const t = titreNet(x.name);
    return {genre: "serie", id: String(x.series_id), brut: x.name, nom: t.nom, cle: cleNom(t.nom), an: nombre(String(x.releaseDate || x.release_date || "").slice(0, 4)) || t.an, image: x.cover || "",
      note: nombre(x.rating), groupe: String(x.category_id), tmdb: nombre(x.tmdb), date: nombre(x.last_modified)};
  }
  async details(t) {
    const r = await this.api(t.genre === "film" ? "get_vod_info" : "get_series_info", t.genre === "film" ? {vod_id: t.id} : {series_id: t.id});
    const i = (r && r.info) || {}, fond = Array.isArray(i.backdrop_path) ? i.backdrop_path[0] : i.backdrop_path;
    const d = {resume: i.plot || i.description || "", acteurs: i.cast || i.actors || "", realisateur: i.director || "", genres: i.genre || "",
      fond: fond || "", image: i.movie_image || i.cover || "", duree: nombre(i.duration_secs), note: nombre(i.rating), tmdb: nombre(i.tmdb_id || i.tmdb), ba: i.youtube_trailer || "", episodes: []};
    const e = r && r.episodes;
    if (e && typeof e === "object") Object.keys(e).forEach(k => (Array.isArray(e[k]) ? e[k] : Object.values(e[k] || {})).forEach(x => {
      if (!x || !x.id) return;
      const p = x.info || {};
      d.episodes.push({genre: "episode", id: String(x.id), saison: nombre(x.season || k), numero: nombre(x.episode_num), nom: String(x.title || ""),
        resume: p.plot || "", duree: nombre(p.duration_secs), urls: [this.chemin("series", x.id, x.container_extension || "mp4")]});
    }));
    d.episodes.sort((a, b) => (a.saison || 999) - (b.saison || 999) || a.numero - b.numero);
    return d;
  }
  adressesGuide() { return [this.s.url + "/xmltv.php?username=" + encodeURIComponent(this.s.identifiant) + "&password=" + encodeURIComponent(this.s.secret)]; }
  /* L'adresse d'une émission passée. Le serveur veut l'heure de son propre pays. */
  replay(c, de, a) {
    const o = {year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false};
    if (this.fuseau) o.timeZone = this.fuseau;
    let p; try { p = new Intl.DateTimeFormat("en-GB", o).formatToParts(new Date(de * 1000)); } catch (e) { delete o.timeZone; p = new Intl.DateTimeFormat("en-GB", o).formatToParts(new Date(de * 1000)); }
    const v = n => p.find(x => x.type === n).value, h = v("hour") === "24" ? "00" : v("hour");
    const quand = v("year") + "-" + v("month") + "-" + v("day") + ":" + h + "-" + v("minute"), minutes = Math.max(1, Math.ceil((a - de) / 60));
    return ["ts", "m3u8"].map(x => [this.s.url, "timeshift", encodeURIComponent(this.s.identifiant), encodeURIComponent(this.s.secret), minutes, quand, c.id + "." + x].join("/"));
  }
  async guide(c) {
    const r = await this.api("get_short_epg", {stream_id: c.id, limit: 6});
    const clair = t => { try { return decodeURIComponent(escape(atob(t || ""))); } catch (e) { return String(t || ""); } };
    return ((r && r.epg_listings) || []).map(p => ({de: nombre(p.start_timestamp), a: nombre(p.stop_timestamp), nom: clair(p.title), resume: clair(p.description)}))
      .filter(p => p.a > p.de && p.a > Date.now() / 1000);
  }
}

class M3U {
  constructor(s) { this.s = s; }
  async ouvre() {
    if (!/^https?:\/\//i.test(this.s.url)) throw new Error(T("Le lien doit commencer par http:// ou https://."));
    const texte = await demande(this.s.url);
    if (texte.slice(0, 500).indexOf("#EXT") < 0) throw new Error(T("Ce lien ne donne pas une liste M3U."));
    const g = texte.slice(0, 2000).match(/(?:url-tvg|x-tvg-url)="([^"]+)"/i);
    this.guides = g ? g[1].split(",").map(x => x.trim()).filter(x => /^https?:/i.test(x)).slice(0, 4) : [];
    this.tout = await lisM3U(texte); this.quand = Date.now(); setTimeout(() => this.retient(), 2500);
    if (!this.tout.tv.length && !this.tout.film.length && !this.tout.serie.length) throw new Error(T("Cette liste est vide."));
  }
  /* La liste est gardée sur la télé : le démarrage suivant ne la retélécharge pas. */
  async retient() {
    if (!this.memoire || !this.tout) return; const k = "lot " + this.memoire + " m3u ";
    for (const g of ["tv", "film", "serie"]) await memo.ecritListe(k + g, {quand: this.quand, pour: this.s.url}, this.tout[g]);
    await memo.ecrit(k + "tete", {quand: this.quand, pour: this.s.url, guides: this.guides});
  }
  async liste(genre) {
    if (!this.tout) this.tout = {};
    if (this.tout[genre]) return this.tout[genre];
    const m = await memo.litListe("lot " + this.memoire + " m3u " + genre).catch(() => null);
    if (m && m.pour === this.s.url) return this.tout[genre] = m.l;
    await (this.enCours = this.enCours || this.ouvre()); return this.tout[genre];
  }
  async groupes(genre) { return Array.from(new Set((await this.liste(genre)).map(t => t.groupe))).map(n => ({id: n, nom: n})); }
  async contenu(genre, groupe) { const l = await this.liste(genre); return groupe === null ? l : l.filter(t => t.groupe === groupe); }
  async details(t) { return {resume: "", acteurs: "", realisateur: "", genres: "", fond: "", image: "", duree: 0, note: 0, episodes: t.episodes || []}; }
  adressesGuide() { return this.guides || []; }
  replay() { return null; }
  async guide() { return []; }
}
async function lisM3U(texte) {
  const r = {tv: [], film: [], serie: []}, series = new Map(), vus = new Map();
  let info = null, agent = "";
  const lignes = texte.split("\n");
  const numero = (nom, url) => {            // le même numéro d'une fois à l'autre, sans garder l'adresse
    let h = 5381; const s = nom + "|" + url.replace(/\?.*/, "").split("/").pop();
    for (let i = 0; i < s.length; i++) h = (h * 33 ^ s.charCodeAt(i)) >>> 0;
    const n = vus.get(h) || 0; vus.set(h, n + 1);
    return h.toString(36) + (n ? "-" + n : "");
  };
  let fin = performance.now() + 10, vues = 0;
  for (let l of lignes) {
    if (++vues % 200 === 0 && performance.now() > fin) { await new Promise(r => setTimeout(r)); fin = performance.now() + 10; }
    l = l.trim();
    if (!l) continue;
    if (l.indexOf("#EXTINF") === 0) {
      const champ = n => { const m = l.match(new RegExp(n + '="([^"]*)"', "i")); return m ? m[1].trim() : ""; };
      const reste = l.replace(/="[^"]*"/g, m => "=" + "x".repeat(m.length - 1)), v = reste.indexOf(",");
      info = {nom: (v < 0 ? "" : l.slice(v + 1).trim()) || champ("tvg-name") || "Sans nom", image: champ("tvg-logo"), epg: champ("tvg-id"), numero: nombre(champ("tvg-chno")), groupe: champ("group-title") || "Sans catégorie"};
      agent = "";
    } else if (l.indexOf("#EXTGRP:") === 0) { if (info) info.groupe = l.slice(8).trim() || info.groupe; }
    else if (/^#EXTVLCOPT:http-user-agent=/i.test(l)) agent = l.slice(l.indexOf("=") + 1);
    else if (l[0] !== "#" && info) {
      const m = l.match(/^([^|]*)\|.*?user-agent=([^&]*)/i), url = m ? m[1] : l.split("|")[0];
      if (m) { try { agent = decodeURIComponent(m[2]); } catch (e) { agent = m[2]; } }
      if (/^(https?|rtsp|rtmp):\/\//i.test(url)) {
        const vod = /\/(movie|series)\//i.test(url) || /\.(mp4|mkv|avi|mov|m4v|wmv)(\?|$)/i.test(url);
        const ep = vod && info.nom.match(/^(.*?)[\s._-]*\bS(\d{1,2})[\s._-]*E(\d{1,4})\b[\s:._-]*(.*)$/i);
        const id = numero(info.nom, url), commun = {id, image: info.image, groupe: info.groupe, urls: [url], agent};
        if (ep) {
          const t = titreNet(ep[1]), cle = info.groupe + "|" + sansAccent(t.nom);
          if (!series.has(cle)) { const s = {genre: "serie", id: numero(t.nom, "serie"), brut: ep[1], nom: t.nom, an: t.an, image: info.image, groupe: info.groupe, note: 0, date: 0, episodes: []}; series.set(cle, s); r.serie.push(s); }
          series.get(cle).episodes.push(Object.assign(commun, {genre: "episode", saison: +ep[2], numero: +ep[3], nom: ep[4] || "", resume: "", duree: 0}));
        } else if (vod) { const t = titreNet(info.nom); r.film.push(Object.assign(commun, {genre: "film", brut: info.nom, nom: t.nom, an: t.an, note: 0, date: 0})); }
        else r.tv.push(Object.assign(commun, {genre: "tv", nom: info.nom, epg: info.epg, numero: info.numero}));
      }
      info = null;
    }
  }
  r.serie.forEach(s => s.episodes.sort((a, b) => a.saison - b.saison || a.numero - b.numero));
  return r;
}
/* Un lien « get.php?username=…&password=… » cache des codes Xtream, bien plus complets qu'une liste. */
async function source(s) {
  if (s.genre === "m3u") {
    let p = null; try { p = new URL(s.url); } catch (e) { /* le message vient de M3U.ouvre */ }
    if (p && /get\.php$/.test(p.pathname) && p.searchParams.get("username") && p.searchParams.get("password")) {
      const x = new Xtream({url: p.origin, identifiant: p.searchParams.get("username"), secret: p.searchParams.get("password")});
      try { await x.ouvre(); return x; } catch (e) { /* on se rabat sur la liste */ }
    }
  }
  const x = s.genre === "m3u" ? new M3U(s) : s.genre === "stalker" ? new Stalker(s) : s.genre === "jellyfin" ? new Jellyfin(s) : new Xtream(s);
  await x.ouvre();
  return x;
}
/* Une seule ligne pour « Une HD », « Une FHD » et « Une 4K » d'une même catégorie. */
async function regroupe(chaines) {
  const lignes = [], connus = new Map();
  await parLots(chaines, c => {
    const cle = c.groupe + "|" + sansAccent(base(c.nom)), l = connus.get(cle);
    if (l) l.versions.push(c);
    else { const n = {genre: "tv", id: c.id, nom: c.nom, image: c.image, groupe: c.groupe, versions: [c]}; connus.set(cle, n); lignes.push(n); }
  });
  lignes.forEach(l => {
    if (l.versions.length > 1) { l.nom = base(l.nom); l.versions.sort((a, b) => qualite(b.nom).rang - qualite(a.nom).rang); l.image = l.image || (l.versions.find(v => v.image) || {}).image || ""; }
  });
  return lignes;
}
