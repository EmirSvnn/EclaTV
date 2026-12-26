"use strict";
/* « Nouveautés » : montrées une seule fois, après chaque mise à jour. La plus récente en premier. */
const NOUVEAUTES = [
  ["1.0.1", [
    ["Audio et sous-titres", "Trouve les langues cachées dans toutes les versions d'un film ou d'un épisode, et lance la bonne. C'est sur sa fiche."],
    ["Avance rapide", "Un appui sur la flèche : 10 secondes. Deux appuis : 30 secondes. Ça se change dans les Réglages."],
    ["Ordre des pays", "Choisis le 1er pays, puis le 2e, le 3e… C'est dans « Catégories affichées »."],
    ["Combats en PPV", "L'onglet Sport reconnaît les combats dans le nom des chaînes, comme « UFC Fight Night », et réunit les chaînes PPV."],
    ["Ordre des chaînes", "L'ordre choisi à la souris sur ton PC arrive aussi sur la télé, si les deux sont reliés."],
  ]]
];
const Neuf = {
  depuis(vue) {                                // sans version déjà vue : seulement celle qui est installée
    const ici = Natif.version(), l = NOUVEAUTES.filter(n => vue ? Maj.plusRecente(n[0], vue) && !Maj.plusRecente(n[0], ici) : !Maj.plusRecente(n[0], ici) && !Maj.plusRecente(ici, n[0]));
    return [].concat(...l.map(n => n[1]));
  },
  montre(l) {
    const h = Math.min(6, l.length), d = boite(62, 13.4 + h * 5.5), nom = T("Quoi de neuf dans {0} {1}", "EclaTV", Natif.version().replace(/\.0$/, ""));
    d.b.appendChild(el("h2", "coupe", nom));
    const z = new Liste({parent: d.b, x: 2.2, y: 6.2, l: 57.4, h: h * 5.5, cl: 57.4, ch: 5.5, espace: .5,
      dessine(c, o) { c.className += " neuf"; c.appendChild(el("b", "coupe", o[0])); c.appendChild(el("div", "doux", o[1])); }, ok() { d.ferme(); }});
    const b = boutons(d.b, 2.2, 7 + h * 5.5, [["C'est compris", () => d.ferme()]], 18);
    z.montre(l, 0); vise(b);
    const bz = z.bouge, bb = b.bouge;
    z.bouge = function (t) { if (t === "bas" && this.i >= l.length - 1) { vise(b); return true; } return bz.call(this, t); };
    b.bouge = function (t) { if (t === "haut") { z.i = l.length - 1; vise(z); return true; } return bb.call(this, t); };
  },
  regarde() {                                  // jamais pendant une vidéo, une boîte ou le choix du profil
    const vue = garde.lit("versionVue", ""), ici = Natif.version();
    if (vue === ici) return;
    if (!sources.length) return garde.ecrit("versionVue", ici);      // première installation : rien n'est nouveau
    if (enLecture || dialogue || !ecran || !ecran.nom || document.hidden) return setTimeout(() => this.regarde(), 2000);
    garde.ecrit("versionVue", ici);
    const l = this.depuis(vue); if (l.length) this.montre(l);
  }
};
setTimeout(() => Neuf.regarde(), 1500);
