"use strict";
/* « Nouveautés » : montrées une seule fois, après chaque mise à jour. La plus récente en premier. */
const NOUVEAUTES = [
  ["1.0.9", [
    ["Ouverture plus rapide", "L'accueil s'affiche tout de suite et la télécommande répond pendant que le reste se prépare. Tes chaînes ne se rechargent plus à chaque ouverture : une fois par jour suffit."],
    ["Guide toujours lisible", "Le guide s'affiche même pendant sa mise à jour, et demande à ta source ce qui passe quand une chaîne n'a rien."],
  ]],
  ["1.0.8", [
    ["La chaîne en petit", "Quitte une chaîne avec Retour : elle continue à droite de la liste. OK dessus la remet en grand, Retour encore la ferme."],
  ]],
  ["1.0.7", [
    ["Connexions permises", "Choisis le nombre de connexions que ta source accepte vraiment, si elle annonce moins. Utile pour Composer et le multi-écran."],
  ]],
  ["1.0.6", [
    ["Le meilleur de chaque version", "Prends l'image d'une version, le son d'une autre et les sous-titres d'une troisième. Sur la fiche : Audio et sous-titres › Composer."],
  ]],
  ["1.0.5", [
    ["Nouveau logo", "EclaTV change de logo, sur la télé et sur le PC."],
  ]],
  ["1.0.4", [
    ["Plusieurs sources", "Ajoute-en autant que tu veux et choisis celle que tu regardes : point vert, elle est active ; point rouge, elle est désactivée."],
    ["Mélanger deux sources", "Dans Réglages › Sources. La principale passe d'abord, l'autre la complète et la remplace si une chaîne ne répond pas."],
    ["Aller à…", "Pendant un film, va directement au milieu ou à la fin. Les chiffres marchent aussi : 5 pour la moitié."],
    ["Sport mieux rangé", "En direct, 24 heures et demain en premier. Dedans : le foot, puis la boxe et le MMA, puis les autres sports."],
  ]],
  ["1.0.3", [
    ["Avance corrigée", "Avancer dans un film ne fait plus de grands bonds jusqu'à la fin. Touche enfoncée : ça avance doucement, et tu vois où tu arrives."],
    ["Plus rapide", "Le démarrage et les grosses listes figent beaucoup moins l'écran."],
  ]],
  ["1.0.2", [
    ["Intro et générique", "EclaTV passe tout seul l'intro et le résumé, et propose l'épisode suivant dès le générique, quand TheIntroDB connaît la série."],
    ["Image plus fluide", "La télé se met au rythme des films. L'écran devient noir une ou deux secondes au début : ça se coupe dans Réglages › Lecture."],
    ["Me prévenir", "Dans le guide, ouvre une émission à venir : EclaTV te prévient quand elle commence."],
    ["Multi-écran", "Jusqu'à quatre chaînes ensemble. Pendant une chaîne : Plus… › Multi-écran."],
    ["Enregistrer à chaque diffusion", "Dans le guide, une émission peut être enregistrée chaque fois qu'elle passe sur la chaîne."],
    ["Boutons de la télécommande", "Choisis ce que font les boutons de couleur, dans Réglages › Télécommande."],
    ["Noms plus propres", "Réglages › Chaînes › Nettoyer les noms. Et un appui long permet de renommer une chaîne ou une catégorie."],
  ]],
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
  /* Du texte simple, sans cadre ni couleur. La liste ne se parcourt que si elle dépasse. */
  montre(l) {
    const h = Math.min(6, l.length), d = boite(62, 13.4 + h * 6), nom = T("Quoi de neuf dans {0} {1}", "EclaTV", Natif.version().replace(/\.0$/, ""));
    d.b.appendChild(el("h2", "coupe", nom));
    const z = new Liste({parent: d.b, x: 2.2, y: 6.2, l: 57.4, h: h * 6, cl: 57.4, ch: 6, espace: .5,
      dessine(c, o) { c.className += " nouvelle"; c.appendChild(el("b", "coupe", o[0])); c.appendChild(el("div", "doux", o[1])); }, ok() { d.ferme(); }});
    const b = boutons(d.b, 2.2, 7 + h * 6, [["C'est compris", () => d.ferme()]], 18);
    z.montre(l, 0); vise(b);
    const bz = z.bouge, bb = b.bouge;
    z.bouge = function (t) { if (t === "bas" && this.i >= l.length - 1) { vise(b); return true; } return bz.call(this, t); };
    b.bouge = function (t) { if (t === "haut" && l.length > h) { z.i = l.length - 1; vise(z); return true; } return bb.call(this, t); };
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
