"use strict";
/* Retour pendant une chaîne : elle continue en petit, à droite de la liste. « petit » est alors la lecture ; « enLecture » reste vide,
   et tout le reste de l'appli se comporte comme si rien n'était ouvert. */
let petit = null;
const TROU = !!(window.CSS && CSS.supports && CSS.supports("clip-path", "polygon(evenodd,0 0,1px 0,1px 1px,0 0)"));      // très vieille télé : comme avant
/* La vidéo est derrière la page : on y découpe une fenêtre. */
function decoupe(e, r) {
  if (!r) { e.style.clipPath = ""; return; }
  const u = innerWidth / 96, x = r[0] * u - e.offsetLeft, y = r[1] * u - e.offsetTop, w = r[2] * u, h = r[3] * u, p = (a, c) => a.toFixed(1) + "px " + c.toFixed(1) + "px";
  e.style.clipPath = "polygon(evenodd," + [p(-9999, -9999), p(9999, -9999), p(9999, 9999), p(-9999, 9999), p(-9999, -9999), p(x, y), p(x + w, y), p(x + w, y + h), p(x, y + h), p(x, y), p(-9999, -9999)].join(",") + ")";
}
function placePetit() {
  const tv = ecran && ecran.nom === "tv" && !ecran.fiche, r = tv ? [63.6, 7.5, 24, 13.5] : [73, 41.4, 19.2, 10.8];
  decoupe($("fond"), r); decoupe($("ecran"), tv ? null : r); document.body.classList.toggle("petite", tv);
  let e = $("petit"); if (!e) { e = el("div"); e.id = "petit"; e.onclick = () => agrandit(); document.body.appendChild(e); }
  place(e, r[0], r[1], r[2], r[3]); e.textContent = ""; if (petit.etat !== "lecture") e.appendChild(el("div", "rond"));
  Natif.cadre(r[0] / 96, r[1] / 54, r[2] / 96, r[3] / 54);
}
function enleveCadre() { const e = $("petit"); if (e) e.remove(); decoupe($("fond")); decoupe($("ecran")); document.body.classList.remove("petite"); Natif.cadre(0, 0, 1, 1); }
const peutReduire = l => R.petit && TROU && l.live && !l.garde && (l.etat === "lecture" || l.etat === "ouverture");
function reduit() {
  const l = enLecture; finFormat(); clearTimeout(minuteurBas); $("passe").hidden = true; $("soustitre").textContent = "";
  petit = l; l.essaiPetit = 0; enLecture = null; l.bas = false; if (dialogue) dialogue.ferme();
  document.body.classList.remove("video", "commandes"); $("lecteur").hidden = true; $("lecteur").textContent = ""; $("voyant").hidden = true;
  if (l.etat === "ouverture") { clearTimeout(veille); veille = setTimeout(() => { if (petit === l && l.etat === "ouverture") relancePetit(l); }, 25000); }
  placePetit(); zone = null;
  if (ecran.revient) ecran.revient(); else { if (l.avant && l.avant.redessine) l.avant.redessine(); vise(l.avant && l.avant.e && l.avant.e.isConnected ? l.avant : menu); }
}
function agrandit() {
  const l = petit; if (!l) return; if (dialogue) dialogue.ferme(); petit = null; enleveCadre(); clearTimeout(veille);
  l.avant = zone; enLecture = l; document.body.classList.add("video"); $("lecteur").hidden = false;
  programmes(l.t).then(p => { if (enLecture === l) { l.programmes = p.filter(x => x.a > Date.now() / 1000).slice(0, 3); if (l.bas) dessineLecteur(); } });
  if (l.etat === "ouverture") veille = setTimeout(() => { if (enLecture === l && l.etat === "ouverture") rate("lent"); }, 25000);
  dessineLecteur(true);
}
function fermePetit() { const l = petit; if (!l) return; petit = null; clearTimeout(veille); Natif.arreter(); enleveCadre(); dormir = 0; setTimeout(synchro, 1500); }
async function relancePetit(l) {
  if (++l.essaiPetit > 4) { fermePetit(); return avis(T("{0} s'est coupée.", l.nom)); }
  l.etat = "ouverture"; l.tour = -1; placePetit(); let u = l.urls[l.essaiPetit % l.urls.length];
  try { if (/^(stalker|jellyfin):/.test(u)) u = await S.resout(u); } catch (e) { u = ""; }
  if (petit !== l) return; if (!u) return fermePetit(); l.adresse = u; Natif.lire(u, l.agent, 0, true);
}
function petitRecu(nom, d) {
  const l = petit; if (nom === "ouverture") { l.tour = d.tour; return; } if (d.tour !== l.tour) return;
  if (nom === "lecture") { clearTimeout(veille); if (d.duree !== undefined) l.pistes = d.pistes || []; if (l.etat !== "lecture") l.quand = Date.now(); l.etat = "lecture"; placePetit(); }
  else if (nom === "pistes") l.pistes = d.pistes; else if (nom === "taille") { l.taille = d.h; l.large = d.l; } else if (nom === "codecs") l.codecs = d;
  else if (nom === "temps") { if (Date.now() - (l.quand || 0) > 20000) l.essaiPetit = 0; }
  else if (nom === "erreur" || nom === "fin") { l.etat = "ouverture"; clearTimeout(veille); veille = setTimeout(() => { if (petit === l) relancePetit(l); }, 900); placePetit(); }
}
