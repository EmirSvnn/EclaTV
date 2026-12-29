"use strict";
/* « Me prévenir », et les émissions enregistrées à chaque diffusion. EclaTV doit être ouvert au bon moment. */
const rappels = () => garde.lit(place0("rappels"), []).filter(r => r.a > Date.now() / 1000);
const memeEmission = (t, p) => r => Math.abs(r.de - p.de) < 60 && versions(t).some(v => v.id === r.id);
const aRappel = (t, p) => rappels().some(memeEmission(t, p));
function rappelle(t, p) {
  const l = rappels(), i = l.findIndex(memeEmission(t, p));
  if (i >= 0) l.splice(i, 1); else l.push({id: t.id, c: t.nom, nom: p.nom, de: p.de, a: p.a});
  garde.ecrit(place0("rappels"), l.sort((a, b) => a.de - b.de).slice(0, 100));
  avis(i >= 0 ? "Rappel retiré" : R.rappel ? T("EclaTV te préviendra {0} min avant, s'il est ouvert.", R.rappel) : "EclaTV te préviendra au début, s'il est ouvert.");
}
/* Le bandeau en haut à droite : un match, ou une émission. */
function montreAlerte(de, nom, sous, ouvre) {
  const m = Math.ceil((de - Date.now() / 1000) / 60), b = $("alerte"); b.textContent = "";
  b.appendChild(el("div", "doux petit", m > 0 ? T("Dans {0} min", m) : T("Maintenant"))); b.appendChild(el("b", "coupe", nom)); b.appendChild(el("div", "petit coupe", sous + "   ·   " + T("OK pour regarder")));
  b.hidden = false; alerteVue = {ouvre}; b.onclick = ouvreAlerte;
  clearTimeout(minuteurAlerte); minuteurAlerte = setTimeout(fermeAlerte, 20000);
}
async function guetteRappels() {
  if (!S || document.hidden || alerteVue) return;
  const l = rappels(), n = Date.now() / 1000, r = l.find(x => x.de - R.rappel * 60 <= n + 5); if (!r) return;
  garde.ecrit(place0("rappels"), l.filter(x => x !== r));
  let t = null; try { t = (await lignesTV()).par.get(r.id); } catch (e) { return; }
  if (!t) return;
  montreAlerte(r.de, r.nom, t.nom, () => { if (enLecture && enLecture.live && enLecture.t.id === t.id) return; quitteTout(); direct(t, prefere(t), null); });
}
setInterval(guetteRappels, 10000);
/* Rend l'écran avant d'ouvrir autre chose. */
function quitteTout() { if (multi) fermeMulti(); fermePetit(); if (enLecture) arrete(); }

/* --- À chaque diffusion --- */
const regles = () => garde.lit(place0("regles"), []);
const cleRegle = r => r.id + "|" + plat(r.nom);
const regleDe = (t, p) => regles().find(r => plat(r.nom) === plat(p.nom) && versions(t).some(v => v.id === r.id));
/* L'abonnement a-t-il encore une connexion à ce moment-là ? */
const horairePris = (de, a, t) => { const c = compteDe(t), src = srcDe(t.id); return !!(c && c.connexions) && videos.filter(v => srcVideo(v) === src && v.direct && (v.etat === "prevu" || v.etat === "actif") && v.de < a && v.fin > de).length >= c.connexions; };
let reglesEnCours = false;
async function suitRegles() {
  if (!S || reglesEnCours || !regles().length) return 0;
  reglesEnCours = true; const ici = place0("regles"); let n = 0;
  try {
    const {par} = await lignesTV(), l = regles(), maintenant = Date.now() / 1000;
    for (const r of l) {
      const t = par.get(r.id); if (!t) continue;
      const p = await programmes(t); if (place0("regles") !== ici) return n;
      r.faits = (r.faits || []).filter(x => x > maintenant - 86400);
      p.filter(x => x.de > maintenant - 120 && plat(x.nom) === plat(r.nom) && !r.faits.some(y => Math.abs(y - x.de) < 600)).forEach(x => {
        const deja = videos.some(v => v.source === courante && Math.abs(v.de + 60 - x.de) < 600 && versions(t).some(y => y.id === v.chaine));
        if (!deja) { if (horairePris(x.de - 60, x.a + 300, prefere(t))) return; const v = prevoit(t, x.nom, x.de - 60, x.a + 300); if (!v) return; v.regle = cleRegle(r); n++; }
        r.faits.push(x.de);
      });
    }
    garde.ecrit(ici, regles().map(r => l.find(x => cleRegle(x) === cleRegle(r)) || r)); if (n) rangeVideos();
  } catch (e) { /* guide absent : au prochain passage */ } finally { reglesEnCours = false; }
  return n;
}
setInterval(suitRegles, 12e5);
async function chaqueFois(t, p) {
  garde.ecrit(place0("regles"), regles().concat({id: t.id, c: t.nom, nom: p.nom, faits: []}).slice(-40));
  const n = await suitRegles();
  avis(n > 1 ? T("{0} diffusions programmées. EclaTV doit être ouvert à ces heures-là.", n) : n ? "1 diffusion programmée. EclaTV doit être ouvert à cette heure-là." : "Noté. Les prochaines diffusions seront programmées.");
}
function oublieRegle(r) {
  garde.ecrit(place0("regles"), regles().filter(x => cleRegle(x) !== cleRegle(r)));
  videos = videos.filter(v => !(v.etat === "prevu" && v.source === courante && v.regle === cleRegle(r))); rangeVideos();
  avis("Cette émission n'est plus enregistrée à chaque fois.");
}
function listeRappels(apres) { const l = rappels(); if (!l.length) return avis("Aucun rappel. Ouvre une émission à venir dans le guide, puis « Me prévenir »."); choix("Mes rappels", l.map(r => [r.nom, () => choix(r.nom, [["Annuler", () => {}], ["Retirer ce rappel", () => { garde.ecrit(place0("rappels"), rappels().filter(x => x.de !== r.de || x.id !== r.id)); apres(); }]], 1, r.c + "  ·  " + jourDe(r.de) + ", " + heure(r.de)), jourDe(r.de).slice(0, 14) + " " + heure(r.de)])); }
function listeRegles(apres) { const l = regles(); if (!l.length) return avis("Aucune. Ouvre une émission dans le guide, puis « Enregistrer à chaque diffusion »."); choix("Enregistrées à chaque diffusion", l.map(r => [r.nom, () => choix(r.nom, [["Annuler", () => {}], ["Ne plus l'enregistrer", () => { oublieRegle(r); apres(); }]], 1, r.c), r.c])); }
