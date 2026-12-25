"use strict";
/* Mises à jour publiées sur GitHub : cherche, propose, puis laisse la télé installer. */
const Maj = {
  DERNIERE: "https://api.github.com/repos/EmirSvnn/EclaTV/releases/latest", FICHIERS: "https://github.com/EmirSvnn/EclaTV/releases/download/", trouvee: null, d: null,
  nombres: v => (String(v).match(/\d+/g) || []).slice(0, 4).map(Number),
  plusRecente(a, b) { a = this.nombres(a); b = this.nombres(b); for (let i = 0; i < 4; i++) if ((a[i] || 0) !== (b[i] || 0)) return (a[i] || 0) > (b[i] || 0); return false; },
  lit(r, ici) {                                // rien si la version n'est pas plus récente, ou si son fichier ne peut pas être vérifié
    if (!r || r.draft || r.prerelease || !/^v?\d+(\.\d+){1,3}$/.test(r.tag_name || "") || !this.plusRecente(r.tag_name, ici)) return null;
    const f = (r.assets || []).find(x => x.name === "EclaTV.apk" && String(x.browser_download_url).indexOf(this.FICHIERS) === 0 && /^sha256:[0-9a-f]{64}$/.test(x.digest || ""));
    return f ? {version: r.tag_name.replace(/^v/, ""), notes: String(r.body || "").replace(/[#*`]+/g, "").trim(), url: f.browser_download_url, empreinte: f.digest.slice(7)} : null;
  },
  async cherche(dit) {
    if (dit) avis("Recherche…");
    let r; try { r = this.lit(JSON.parse(await demande(this.DERNIERE, {Accept: "application/vnd.github+json"})), Natif.version()); }
    catch (e) { if (dit) avis(e.code === 404 ? T("Tu as la dernière version ({0}).", Natif.version()) : e.message); return; }
    garde.ecrit("majQuand", Date.now());
    if (!r) { if (dit) avis(T("Tu as la dernière version ({0}).", Natif.version())); return; }
    if (!dit && garde.lit("majIgnoree", "") === r.version) return;
    this.trouvee = r; this.propose(dit);
  },
  propose(force) {                             // jamais pendant une vidéo, une boîte ou le choix du profil
    if (!this.trouvee || !force && (enLecture || dialogue || !ecran || !ecran.nom || document.hidden)) return;
    const r = this.trouvee; this.trouvee = null;
    choix(T("EclaTV {0} est disponible", r.version), [["Installer", () => this.installe(r)], ["Plus tard", () => {}], ["Ignorer cette version", () => garde.ecrit("majIgnoree", r.version)]], 0,
      T("Tu as la version {0}. Tes sources et tes réglages sont gardés.", Natif.version()) + (r.notes ? " " + r.notes.replace(/\s+/g, " ").slice(0, 240) : ""));
  },
  installe(r) {
    if (!Natif.majPermise()) {
      return choix("Autorise EclaTV une seule fois", [["Ouvrir le réglage", () => { if (!Natif.majReglage()) avis("Ouvre les réglages de la télé, puis Applis › Sources inconnues."); this.trouvee = r; }], ["Annuler", () => {}]], 0,
        T("La télé demande ton accord pour qu'EclaTV installe ses mises à jour. Active EclaTV dans la page qui s'ouvre, puis reviens ici."));
    }
    const d = this.d = boite(46, 15); d.b.appendChild(el("h2", "", T("Mise à jour vers {0}", r.version)));
    d.texte = el("div", "doux", "Téléchargement…"); d.b.appendChild(d.texte); d.barre = barre(0); d.barre.style.cssText = "position:absolute;left:2.2rem;right:2.2rem;bottom:2.4rem;height:.7rem"; d.b.appendChild(d.barre);
    zone = RIEN; Natif.majInstalle(r.url, r.empreinte);
  },
  recu(x) {
    const d = this.d; if (!d) return;
    if (x.part !== undefined) { d.barre.firstChild.style.width = x.part + "%"; return; }
    if (x.pret) { d.barre.firstChild.style.width = "100%"; d.texte.textContent = T("Accepte l'installation sur l'écran de la télé. EclaTV se fermera, puis tu pourras le rouvrir."); return; }
    this.d = null; if (dialogue === d) d.ferme(); if (x.erreur) avis(x.erreur);
  }
};
// Les clés livrées restent sur la télé : une mise à jour publique, qui n'en contient pas, les garde.
if (typeof CLES === "object" && Object.keys(CLES).length) garde.ecrit("fournies", CLES);
setTimeout(() => { if (R.majAuto && Date.now() - garde.lit("majQuand", 0) > 20 * 3600000) Maj.cherche(false); }, 12000);
setInterval(() => Maj.propose(false), 30000);
