"use strict";
/* Les boutons de la télécommande au choix : les quatre couleurs, « Guide », et n'importe quelle touche que la télé laisse passer. */
const COULEUR_TOUCHES = [["rouge", "Bouton rouge"], ["vert", "Bouton vert"], ["jaune", "Bouton jaune"], ["bleu", "Bouton bleu"], ["guide", "Touche Guide"]];
const ouvreEcran = nom => () => { quitteTout(); va(nom); };
const surDirect = f => () => enLecture && enLecture.live ? f(enLecture) : avis("Ce bouton sert pendant une chaîne.");
const ACTIONS = [["", "Rien", () => {}], ["favori", "Mettre la chaîne en favori", surDirect(l => { favori(l.t); if (l.bas) dessineLecteur(true); })], ["avant", "Chaîne d'avant", () => revientChaine()], ["programmes", "Programmes de la chaîne", surDirect(l => carteChaine(l.t))],
  ["enregistre", "Enregistrer l'émission en cours", surDirect(l => { const p = enCeMoment(l.t), n = Date.now() / 1000; enregistre(l.t, p ? p.nom : l.nom, n, p ? p.a + 300 : n + 3600); })], ["multi", "Multi-écran", surDirect(l => ouvreMulti(l.t, l.rangs))],
  ["sous", "Sous-titres", () => enLecture ? menuSous(enLecture, enLecture.pistes.filter(x => x.genre === "texte")) : avis("Ce bouton sert pendant une vidéo.")], ["voix", "Voix claires", () => { regleVoix((R.voix + 1) % 3); avis(T("Voix claires") + (langueApp === "fr" ? " : " : ": ") + T(VOIX[R.voix][1])); if (enLecture && enLecture.bas) dessineLecteur(true); }],
  ["accueil", "Ouvrir l'accueil", ouvreEcran("accueil")], ["tv", "Ouvrir la TV", ouvreEcran("tv")], ["guide", "Ouvrir le guide", ouvreEcran("guide")], ["film", "Ouvrir les films", ouvreEcran("film")], ["serie", "Ouvrir les séries", ouvreEcran("serie")], ["sport", "Ouvrir le sport", ouvreEcran("sport")], ["videos", "Ouvrir mes vidéos", ouvreEcran("videos")], ["cherche", "Rechercher", ouvreEcran("cherche")],
  ["source", "Changer de source", () => { quitteTout(); changeSource(); }]];
const boutonsChoisis = () => Object.assign({rouge: "favori", vert: "guide", jaune: "avant", bleu: "cherche", guide: "guide"}, R.touches);
const actionDe = t => { const a = boutonsChoisis()[t]; return a && ACTIONS.find(x => x[0] === a) || null; };
const annonceTouches = () => Natif.touches(Object.keys(boutonsChoisis()).filter(k => /^k\d+$/.test(k)).map(k => k.slice(1)).join(","));
const nomTouche = t => (COULEUR_TOUCHES.find(x => x[0] === t) || [0, T("Touche {0}", Natif.nomTouche(+t.slice(1)))])[1];
let apprend = null;
function regleTouche(t, apres) {
  const a = boutonsChoisis()[t] || "";
  choix(nomTouche(t), ACTIONS.map(x => [x[1], () => { R.touches = Object.assign({}, R.touches, {[t]: x[0]}); if (!x[0] && t[0] === "k") delete R.touches[t]; garde.ecrit("reglages", R); annonceTouches(); apres(); }, x[0] === a ? "✓" : ""]), Math.max(0, ACTIONS.findIndex(x => x[0] === a)));
}
function decouvreTouche(apres) {
  const d = boite(48, 14); d.b.appendChild(el("h2", "", "Appuie sur la touche à régler")); d.b.appendChild(el("div", "doux", "Retour pour annuler. Le volume et l'accueil de la télé ne peuvent pas changer.")); zone = RIEN;
  Natif.touches("*"); d.fini = () => { apprend = null; annonceTouches(); };
  apprend = t => { if (t === "retour") return d.ferme(); if (!/^(k\d+|rouge|vert|jaune|bleu|guide)$/.test(t)) return avis("Cette touche sert déjà dans EclaTV. Essaie une autre."); d.ferme(); regleTouche(t, apres); };
}
const lignesTouches = (action, apres) => COULEUR_TOUCHES.map(x => x[0]).concat(Object.keys(R.touches || {}).filter(k => k[0] === "k" && R.touches[k])).map(t => action(nomTouche(t), () => regleTouche(t, apres), "", T((actionDe(t) || ACTIONS[0])[1])))
  .concat([action("Régler une autre touche", () => decouvreTouche(apres), "Pour une télécommande sans boutons de couleur : choisis une touche qui ne sert à rien, comme celle d'une application."), action("Remettre comme à l'origine", () => { delete R.touches; garde.ecrit("reglages", R); annonceTouches(); apres(); })]);
annonceTouches();
