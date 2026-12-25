"use strict";
/* Remplit la page toute seule à partir d'un message collé ou d'une capture d'écran.
   Tout se passe dans le téléphone : ni l'image ni le texte ne sortent d'ici avant l'envoi. */
var Remplir = (function () {
  var NOMS = {
    user: "user ?name|username|user ?id|user|nom d.?utilisateur|utilisateur|identifiants?|login|kullan[ıi]c[ıi] ?ad[ıi]|kullan[ıi]c[ıi]|usuario|benutzername",
    password: "pass ?word|pass|pwd|mot de passe|mdp|[şs]ifre|parola|contrase[ñn]a|passwort",
    port: "port",
    link: "lien m3u8?|m3u8? ?(?:url|link|lien|playlist)?|playlist(?: url)?",
    server: "(?:server|serveur|host|portal|portail|dns|sunucu) ?(?:url|address|adresse|name|adresi)?|(?:adresse|url|lien) (?:du |de la )?(?:serveur|portail|server|portal)|adresse|host ?name|h[ôo]te|url|link|lien"
  };
  var TOUS = Object.keys(NOMS).map(function (n) { return NOMS[n]; }).join("|") + "|mac(?: ?address| ?adresse?)?|adresse mac";
  var FIN = "[*_`~]*\\s*(?:\\([^)]*\\))?\\s*[*_`~]*";
  var DEDANS = new RegExp("([\\s|,;/•]+)(?=(?:" + TOUS + ")" + FIN + "\\s*[:=：])", "gi");
  var SEUL = new RegExp("^[^a-z0-9çşıñéèà]*(?:" + TOUS + ")" + FIN + "\\s*(?:[:=：].*)?$", "i");
  var AUTRE = /(?:wa\.me|whatsapp\.|t\.me|telegram\.|youtube\.|youtu\.be|facebook\.|instagram\.|play\.google|apps\.apple|aftv\.news|bit\.ly)/i;

  function nettoie(v) {
    v = v.replace(/^[\s"'“”«»`]+|[\s"'“”«»`]+$/g, "");
    var m = v.match(/^([*_~]+)([^]+?)\1$/);
    return m ? m[2] : v;
  }
  function valeur(reste, image) {
    reste = nettoie(reste.replace(/^[*_`~]+\s+/, ""));
    // Une image lue met parfois une espace au milieu d'un code ; un vrai texte, jamais.
    return image ? reste.replace(/\s+/g, "") : nettoie(reste.split(/\s+/)[0] || "");
  }
  function repare(t) {           // ce qu'une image lue abîme le plus souvent dans une adresse
    return t.replace(/\b[hn]t{1,3}p(s?)\s*[:;.]\s*[\/|\\Il]\s*[\/|\\Il]\s*/gi, "http$1://").replace(/(https?:\/\/[^\s]+)\s*:\s*(\d{2,5})\b/gi, "$1:$2").replace(/(https?:\/\/[\w-]+(?:\s?\.\s?[\w-]+)+)/gi, function (x) { return x.replace(/\s/g, ""); })
      .replace(/(get\.php|player_api\.php)\s*\?\s*/gi, "$1?").replace(/\?\s*usern?ame\s*=\s*/gi, "?username=").replace(/\s*&\s*(password|type|output)\s*=\s*/gi, "&$1=");
  }
  function origine(u) { var m = u.match(/^(https?:\/\/[^\/?#\s]+)/i); return m ? m[1] : u; }
  function decode(v) { try { return decodeURIComponent(v.replace(/\+/g, " ")); } catch (e) { return v; } }

  function lit(texte, image) {
    var t = String(texte || "").slice(0, 8000).replace(/[\u200b-\u200f\u2060\ufeff\u202a-\u202e]/g, "").replace(/[\u00a0\u2007\u202f]/g, " ").replace(/\r/g, "\n").replace(/[ \t]+/g, " ").replace(/([*_~`=-])\1{3,}/g, "$1");
    if (image) t = repare(t);
    var r = {}, liens = (t.match(/https?:\/\/[^\s"'<>«»|]+/gi) || []).map(function (u) { return u.replace(/[)\],;.*_`]+$/, ""); }).filter(function (u) { return !AUTRE.test(u); });
    // 1. Un lien complet contient déjà tout.
    liens.some(function (u) {
      var a = u.match(/[?&]username=([^&#]+)/i), b = u.match(/[?&]password=([^&#]+)/i);
      if (!a || !b) return false;
      r = {kind: "xtream", server: origine(u), user: decode(a[1]), password: decode(b[1])};
      return true;
    });
    if (r.kind) return r;
    // 2. Des lignes « Identifiant : … ».
    var lignes = t.replace(DEDANS, "\n").split("\n").map(function (l) { return l.trim(); }).filter(Boolean), pris = {};
    lignes.forEach(function (l, i) {
      if (pris[i]) return;
      Object.keys(NOMS).some(function (n) {
        var m = l.match(new RegExp("^[^a-z0-9çşıñéèà]*(?:" + NOMS[n] + ")" + FIN + "(\\s*(?:[:=：→➡➜]\\ufe0f?|[-=]+>|[-–]\\s)\\s*|\\s+|$)(.*)$", "i"));
        if (!m) return false;
        var net = /[:=：→➡➜>–-]/.test(m[1]), reste = m[2].trim();
        if (!reste && i + 1 < lignes.length && !SEUL.test(lignes[i + 1])) { reste = lignes[i + 1]; pris[i + 1] = true; net = true; }
        if (!reste || !net && /\s/.test(reste)) return false;       // « user guide is here » n'est pas un identifiant
        var v = valeur(reste, image);
        if (n === "port" && !/^\d{2,5}$/.test(v)) return false;
        if ((n === "server" || n === "link") && !/^https?:\/\//i.test(v) && !/^[\w-]+(\.[\w-]+)+(:\d+)?(\/\S*)?$/.test(v)) return false;
        if ((n === "server" || n === "link") && AUTRE.test(v)) return true;
        pris[i] = true;
        if (v && !r[n]) r[n] = v;
        return true;
      });
    });
    var mac = t.match(/(?:^|[^0-9a-f:])((?:[0-9a-f]{2}\s?[:-]\s?){5}[0-9a-f]{2})(?![0-9a-f:])/i), port = r.port;
    delete r.port;
    if (r.link && !/m3u|\/playlist|get\.php/i.test(r.link)) { r.server = r.server || r.link; delete r.link; }
    var m3u = liens.filter(function (u) { return /\.m3u8?(\?|$)|\/playlist|type=m3u/i.test(u); })[0];
    var serveur = r.server || liens.filter(function (u) { return u !== m3u; })[0] || "";
    // 3. Sans étiquette : une adresse, puis deux mots seuls sur leur ligne.
    if (serveur && !r.user && !r.password && !mac) {
      var seuls = lignes.filter(function (l, i) { return !pris[i] && !/^https?:/i.test(l) && l.indexOf(serveur) < 0 && /^[^\s:]{3,40}$/.test(l) && /[a-z0-9]{3}/i.test(l) && !SEUL.test(l); });
      if (seuls.length === 2) { r.user = nettoie(seuls[0]); r.password = nettoie(seuls[1]); }
    }
    if (serveur && !/^https?:\/\//i.test(serveur)) serveur = "http://" + serveur;
    if (serveur && port && !/^https?:\/\/[^\/]+:\d+/i.test(serveur)) serveur = serveur.replace(/^(https?:\/\/[^\/]+)/i, "$1:" + port);
    if (r.user || r.password) { r.kind = "xtream"; r.server = origine(serveur || m3u || r.link || ""); delete r.link; if (!r.server) delete r.server; return r; }
    if (mac) {
      var portail = liens.filter(function (u) { return /\/c\/?$|portal|stalker/i.test(u); })[0] || serveur;
      r = {kind: "stalker", mac: mac[1].replace(/\s/g, "").replace(/-/g, ":").toUpperCase()};
      if (portail) r.portal = portail;
      return r;
    }
    if (m3u || r.link) return {kind: "m3u", link: m3u || (/^https?:/i.test(r.link) ? r.link : "http://" + r.link)};
    if (serveur) return /^https?:\/\/[^\/]+\/?$/i.test(serveur) ? {kind: "xtream", server: serveur.replace(/\/$/, "")} : /\/c\/?$/.test(serveur) ? {kind: "stalker", portal: serveur} : {kind: "m3u", link: serveur};
    return {};
  }

  // --- La page ---
  var MOTS = {
    fr: ["Colle ici tout le message reçu", "Le texte ou une capture d'écran : les cases se remplissent toutes seules.", "Mettre une capture d'écran", "Je lis l'image…", "Préparation, une dizaine de secondes la première fois…", "C'est rempli. Vérifie, puis envoie.", "Compare avec ton image : 0 et O, 1, l et I se ressemblent.", "Il manque : ", "Je n'ai pas trouvé de codes. Essaie de coller le texte, ou remplis les cases.", "Cette image ne se lit pas. Essaie de coller le texte.", "À corriger peut-être, l'image se lit mal ici : "],
    en: ["Paste the whole message here", "The text or a screenshot: the boxes fill in by themselves.", "Add a screenshot", "Reading the picture…", "Getting ready, about ten seconds the first time…", "Filled in. Check, then send.", "Compare with your picture: 0 and O, 1, l and I look alike.", "Missing: ", "No codes found. Try pasting the text, or fill in the boxes.", "This picture cannot be read. Try pasting the text.", "May need fixing, the picture is hard to read here: "],
    tr: ["Gelen mesajın tamamını buraya yapıştır", "Metin veya ekran görüntüsü: kutular kendiliğinden dolar.", "Ekran görüntüsü ekle", "Görüntü okunuyor…", "Hazırlanıyor, ilk seferde yaklaşık on saniye…", "Dolduruldu. Kontrol et, sonra gönder.", "Görüntünle karşılaştır: 0 ile O, 1, l ve I birbirine benzer.", "Eksik: ", "Kod bulunamadı. Metni yapıştırmayı dene veya kutuları doldur.", "Bu görüntü okunamıyor. Metni yapıştırmayı dene.", "Düzeltmek gerekebilir, görüntü burada zor okunuyor: "]
  };
  var BESOINS = {xtream: ["server", "user", "password"], m3u: ["link"], stalker: ["portal", "mac"]};

  function branche(champs) {      // champs : nom d'ici → nom de la case dans la page
    var M = MOTS[document.documentElement.lang] || MOTS.fr, ici = document.getElementById("remplir"), forme = document.querySelector("form"), tour = 0, liseur = null;
    var cree = function (b, parent, texte) { var e = document.createElement(b); if (texte) e.textContent = texte; parent.appendChild(e); return e; };
    var zone = cree("textarea", ici), aide = cree("small", ici, M[1]), bouton = cree("label", ici, M[2]), fichier = cree("input", bouton), dit = cree("div", ici), vue = cree("img", ici);
    zone.placeholder = M[0]; zone.rows = 3; zone.setAttribute("aria-label", M[0]); zone.setAttribute("autocapitalize", "off"); zone.setAttribute("autocorrect", "off"); zone.spellcheck = false;
    bouton.className = "bouton"; fichier.type = "file"; fichier.accept = "image/*"; dit.setAttribute("role", "status"); vue.hidden = true; vue.alt = "";
    var boite = function (n) { return forme.elements[champs[n]]; };
    function pose(r, image, doute) {
      doute = doute || [];
      if (!r.kind) { dit.textContent = M[image ? 9 : 8]; dit.className = "non"; return; }
      var choix = boite("kind"); choix.value = r.kind; choix.onchange();
      Object.keys(champs).forEach(function (n) { if (n !== "kind" && n !== "name" && boite(n)) { boite(n).value = r[n] || ""; boite(n).className = doute.indexOf(n) >= 0 ? "doute" : r[n] ? "plein" : ""; } });
      var manque = BESOINS[r.kind].filter(function (n) { return !r[n]; });
      var noms = function (l) { return l.map(function (n) { return boite(n).parentNode.firstChild.textContent.trim(); }).join(", "); };
      dit.textContent = manque.length ? M[7] + noms(manque) : doute.length ? M[10] + noms(doute) + ". " + M[6] : M[5] + (image ? " " + M[6] : "");
      dit.className = manque.length || doute.length ? "non" : "oui";
      dit.scrollIntoView({block: "start", behavior: "smooth"});
    }
    function charge(adresse) { return new Promise(function (oui, non) { var s = document.createElement("script"); s.src = adresse; s.onload = oui; s.onerror = non; document.head.appendChild(s); }); }
    function prepare(f) {         // en gris, assez grande, et toujours en foncé sur clair
      return new Promise(function (oui, non) {
        var i = new Image(), u = URL.createObjectURL(f);
        i.onerror = non;
        i.onload = function () {
          var l = i.naturalWidth, h = i.naturalHeight, e = Math.min(l < 1000 ? 2 : 1, Math.sqrt(6e6 / (l * h))), c = document.createElement("canvas"), x = c.getContext("2d");
          c.width = Math.round(l * e); c.height = Math.round(h * e); x.imageSmoothingQuality = "high"; x.drawImage(i, 0, 0, c.width, c.height);
          var d = x.getImageData(0, 0, c.width, c.height), p = d.data, s = 0, k, g;
          for (k = 0; k < p.length; k += 4) s += p[k] = .3 * p[k] + .59 * p[k + 1] + .11 * p[k + 2];
          for (k = 0, s = s / (p.length / 4) < 110; k < p.length; k += 4) { g = s ? 255 - p[k] : p[k]; p[k] = p[k + 1] = p[k + 2] = g; p[k + 3] = 255; }
          x.putImageData(d, 0, 0); vue.src = u; vue.hidden = false; oui({c: c, i: i, e: e});
        };
        i.src = u;
      });
    }
    function reduit(c, e) { var r = document.createElement("canvas"), x = r.getContext("2d"); r.width = Math.round(c.width * e); r.height = Math.round(c.height * e); x.imageSmoothingQuality = "high"; x.drawImage(c, 0, 0, r.width, r.height); return r; }
    /* Ne montre que le morceau d'image où sont les codes, pour comparer facilement. */
    function morceau(p, blocs, r) {
      var v = Object.keys(r).filter(function (n) { return n !== "kind"; }).map(function (n) { return r[n].replace(/^https?:\/\//, "").slice(0, 6).toLowerCase(); }), h = 1e9, b = 0;
      (blocs || []).forEach(function (x) { x.paragraphs.forEach(function (y) { y.lines.forEach(function (l) { var t = l.text.replace(/\s/g, "").toLowerCase(); if (v.some(function (w) { return t.indexOf(w) >= 0; })) { h = Math.min(h, l.bbox.y0); b = Math.max(b, l.bbox.y1); } }); }); });
      if (b <= h) return;
      var m = (b - h) * .15 + 30 * p.e, c = document.createElement("canvas"), y0 = Math.max(0, (h - m) / p.e), y1 = Math.min(p.i.naturalHeight, (b + m) / p.e);
      c.width = p.i.naturalWidth; c.height = Math.round(y1 - y0); c.getContext("2d").drawImage(p.i, 0, y0, c.width, y1 - y0, 0, 0, c.width, c.height); vue.src = c.toDataURL("image/jpeg", .9);
    }
    async function image(f) {
      zone.value = "";
      var moi = ++tour, base = location.origin + location.pathname.replace(/\/$/, "") + "/";
      dit.className = ""; dit.textContent = M[liseur ? 3 : 4];
      try {
        var c = await prepare(f);
        liseur = liseur || charge(base + "tesseract.js").then(function () { return Tesseract.createWorker("eng", 1, {workerPath: base + "worker.js", corePath: base + "core.js", langPath: base.slice(0, -1), workerBlobURL: false, cacheMethod: "none"}); });
        var w = await liseur; if (moi !== tour) return;
        dit.textContent = M[3];
        // Trois tailles : deux lectures d'accord sur trois l'emportent, et tout désaccord est signalé.
        var lus = [], d = null, tailles = [1, .7, .5], k;
        for (k = 0; k < 3; k++) {
          var s = (await w.recognize(k ? reduit(c.c, tailles[k]) : c.c, {}, {text: true, blocks: !k})).data; if (moi !== tour) return;
          if (!k) d = s.blocks;
          lus.push(lit(s.text, true));
        }
        var genre = (lus.filter(function (x) { return x.kind; })[0] || {}).kind, r = genre ? {kind: genre} : {}, doute = [];
        var bons = lus.filter(function (x) { return x.kind === genre; });
        (BESOINS[genre] || []).forEach(function (n) {
          var l = bons.map(function (x) { return x[n]; }).filter(Boolean), fois = function (x) { return l.filter(function (y) { return y === x; }).length; };
          if (!l.length) return;
          r[n] = l.slice().sort(function (a, b) { return fois(b) - fois(a); })[0];
          if (fois(r[n]) < 3) doute.push(n);
        });
        if (genre) morceau(c, d, r);
        pose(r, true, doute);
      } catch (e) { liseur = null; if (moi === tour) { dit.textContent = M[9]; dit.className = "non"; } }
    }
    fichier.onchange = function () { if (fichier.files[0]) image(fichier.files[0]); fichier.value = ""; };
    zone.oninput = function () { tour++; vue.hidden = true; if (zone.value.trim().length > 7) pose(lit(zone.value, false), false); else dit.textContent = ""; };
    zone.onpaste = function (e) { var f = e.clipboardData && e.clipboardData.files[0]; if (f && /^image\//.test(f.type)) { e.preventDefault(); image(f); } };
  }
  return {lit: lit, branche: branche};
})();
if (typeof module === "object") module.exports = Remplir;
