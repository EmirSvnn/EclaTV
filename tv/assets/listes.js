"use strict";
/* Une liste, une rangée ou une grille : seules les cases visibles existent, même avec 20 000 chaînes. */
function el(balise, classe, texte) {
  const e = document.createElement(balise);
  if (classe) e.className = classe;
  if (texte !== undefined && texte !== null) e.textContent = T(texte);
  return e;
}
function place(e, x, y, l, h) {
  e.style.left = x + "rem"; e.style.top = y + "rem"; e.style.width = l + "rem"; e.style.height = h + "rem";
  return e;
}
class Liste {
  /* o : parent, x, y, l, h (place en rem), cl et ch (taille d'une case), colonnes, sens « y » ou « x »,
     dessine(case, objet, i), ok(objet), long(objet), survol(objet) */
  constructor(o) {
    Object.assign(this, {colonnes: 1, sens: "y", objets: [], i: 0, haut: 0, marge: 0}, o);
    this.e = place(el("div", "liste " + this.sens), o.x, o.y, o.l, o.h);
    this.bande = el("div", "bande");
    this.e.appendChild(this.bande);
    this.cases = new Map();
    o.parent.appendChild(this.e);
  }
  montre(objets, i) {
    this.objets = objets;
    this.i = Math.max(0, Math.min(i || 0, objets.length - 1));
    this.haut = 0;
    this.cases.forEach(c => c.remove());
    this.cases.clear();
    this.bande.style.transition = "none";      // se place d'un coup ; seuls les déplacements glissent
    this.suit();
    requestAnimationFrame(() => { this.bande.style.transition = ""; });
  }
  get objet() { return this.objets[this.i]; }
  redessine() { const i = this.i, h = this.haut; this.cases.forEach(c => c.remove()); this.cases.clear(); this.i = i; this.haut = h; this.suit(); }
  suit() {
    const y = this.sens === "y", pas = y ? this.ch : this.cl, vue = y ? this.h : this.l;
    const rang = Math.floor(this.i / this.colonnes), rangs = Math.ceil(this.objets.length / this.colonnes);
    // La case choisie reste visible, avec une voisine de chaque côté si possible.
    const avant = Math.min(pas, Math.max(0, (vue - pas) / 2));
    this.haut = Math.min(this.haut, rang * pas - avant);
    this.haut = Math.max(this.haut, (rang + 1) * pas + avant - vue);
    this.haut = Math.max(0, Math.min(this.haut, rangs * pas - vue));
    this.bande.style.transform = y ? `translateY(${-this.haut}rem)` : `translateX(${-this.haut}rem)`;
    const de = Math.max(0, Math.floor(this.haut / pas) - 1) * this.colonnes;
    const a = Math.min(this.objets.length, (Math.ceil((this.haut + vue) / pas) + 1) * this.colonnes);
    this.cases.forEach((c, i) => { if (i < de || i >= a) { c.remove(); this.cases.delete(i); } });
    for (let i = de; i < a; i++) {
      let c = this.cases.get(i);
      if (!c) {
        c = el("div", "case");
        const col = i % this.colonnes, r = Math.floor(i / this.colonnes);
        place(c, y ? col * this.cl : r * this.cl, y ? r * this.ch : 0, this.cl - (this.espace || 0), this.ch - (y ? this.espace || 0 : 0));
        this.dessine(c, this.objets[i], i);
        c.onclick = () => { this.i = i; this.suit(); if (this.clic) this.clic(this); if (this.ok) this.ok(this.objets[i]); };
        this.cases.set(i, c);
        this.bande.appendChild(c);
      }
      c.classList.toggle("choisi", i === this.i);
    }
  }
  actif(oui) { this.e.classList.toggle("actif", oui); if (oui && this.survol && this.objet) this.survol(this.objet); }
  /* Renvoie false au bord : l'écran décide alors où aller. */
  bouge(t) {
    const n = this.objets.length, c = this.colonnes, col = this.i % c;
    let i = this.i;
    if (this.sens === "x") {
      if (t === "gauche") i--; else if (t === "droite") i++; else return false;
      if (i < 0 || i >= n) return false;
    } else if (t === "haut") { if (i < c) return false; i -= c; }
    else if (t === "bas") { if (Math.floor(i / c) >= Math.floor((n - 1) / c)) return false; i = Math.min(n - 1, i + c); }
    else if (t === "gauche") { if (!col) return false; i--; }
    else if (t === "droite") { if (col === c - 1 || i === n - 1) return false; i++; }
    else if (t === "chaine+" || t === "chaine-") {
      const page = Math.max(1, Math.floor(this.h / this.ch) - 1) * c;
      i = Math.max(0, Math.min(n - 1, i + (t === "chaine+" ? -page : page)));
    } else return false;
    this.i = i;
    this.suit();
    if (this.survol) this.survol(this.objet);
    return true;
  }
}
