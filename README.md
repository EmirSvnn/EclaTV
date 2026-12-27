**Français** · [English](README.en.md)

<p align="center"><img src="images/pub-accueil.png" alt="EclaTV : tes chaînes, tes films, ta télé. Un seul lecteur, sur PC et sur télé."></p>

<p align="center">
<a href="https://github.com/EmirSvnn/EclaTV/releases/latest/download/EclaTV-Setup.exe"><img src="images/telecharger-windows.png" width="320" alt="Télécharger pour Windows 10 et 11"></a>
&nbsp;
<a href="https://github.com/EmirSvnn/EclaTV/releases/latest/download/EclaTV.apk"><img src="images/telecharger-tele.png" width="320" alt="Télécharger pour Android TV et Google TV"></a>
</p>

> [!IMPORTANT]
> **EclaTV ne fournit aucune chaîne, aucun film et aucun abonnement.** C'est un lecteur vide : tu y ajoutes tes propres sources, celles auxquelles tu as droit.

<img src="images/pub-films.png" alt="Fiche d'un film : note et résumé dès le survol, puis notes, acteurs, langues, qualité et choix de la version">

<img src="images/pub-themes.png" alt="Top 10 de la semaine, sagas et thèmes du jour, avec les titres de ta source">

<img src="images/pub-sport.png" alt="Onglet Sport : les rencontres du jour et les chaînes qui les diffusent">

<img src="images/pub-guide.png" alt="Guide TV, replay, pause du direct et enregistrement">

<img src="images/pub-telephone.png" alt="Ajout d'une source depuis le téléphone, et bouton Voix claires">

## Et aussi

| | |
|---|---|
| **Tes sources** | Codes Xtream, listes M3U et portails Stalker. Une à la fois, ou deux mélangées |
| **Tes propres vidéos** | Celles de ton PC, avec [Jellyfin](https://jellyfin.org) (gratuit), sans perte de qualité |
| **Télé et PC d'accord** | Reprises, favoris et catégories se synchronisent par ta box, sans compte |
| **Rangé à ton goût** | Tu choisis les catégories, leur ordre et les pays qui passent en premier |
| **Pour toi** | Des idées d'après ce que tu regardes, des titres similaires et les nouveaux épisodes |
| **Sauvegarde** | Un fichier protégé par mot de passe, à reprendre sur une télé ou un PC |
| **Toute la famille** | Un profil chacun, un profil enfant et un code parental |
| **Plusieurs chaînes à la fois** | Jusqu'à quatre sur le même écran, une seule avec le son |
| **Intro et générique** | Passés tout seuls, quand [TheIntroDB](https://theintrodb.org) connaît la série |
| **Me prévenir** | EclaTV t'avertit quand l'émission choisie dans le guide commence |
| **À chaque diffusion** | Une émission enregistrée chaque fois qu'elle passe |
| **Alerte de match** | Dix minutes avant, pour les équipes que tu suis |
| **Sous-titres** | Cherchés en ligne, et calés sur une phrase s'ils sont en retard |
| **Süper Lig** | Le calendrier de la saison, sans les scores |
| **Trois langues** | Français, English, Türkçe |
| **Mises à jour** | EclaTV te prévient, tu acceptes, c'est installé |

## Installer

**Sur Windows.** Télécharge `EclaTV-Setup.exe` et ouvre-le. VLC est déjà dedans. L'installeur n'est pas signé : si Windows affiche « Windows a protégé votre ordinateur », clique sur *Informations complémentaires*, puis *Exécuter quand même*.

**Sur la télé.** Il faut Android 6 ou plus récent.
1. Installe **Downloader** depuis le Play Store de la télé.
2. Ouvre-le et tape ce code : **`1561433`**
3. Accepte l'installation quand la télé le demande.

## Affiches, notes, scores et sous-titres

Tout est prêt : il n'y a rien à configurer. Ces services limitent le nombre de demandes par jour, partagé entre tous les utilisateurs. Si les notes ou les sous-titres manquent, mets ta propre clé gratuite dans les Réglages.

| Service | Ce qu'il ajoute |
|---|---|
| [TMDB](https://www.themoviedb.org) | Tendances, genres, acteurs, grandes images |
| [OMDb](https://www.omdbapi.com) | Notes IMDb et Rotten Tomatoes |
| [TheIntroDB](https://theintrodb.org) | Moments de l'intro, du résumé et du générique |
| [football-data.org](https://www.football-data.org) | Scores et classements |
| [OpenSubtitles](https://www.opensubtitles.com) | Sous-titres en ligne |

Logos de secours : [iptv-org](https://github.com/iptv-org/database) (domaine public). Films primés : [Wikidata](https://www.wikidata.org) (CC0).

## Ta vie privée

Aucune statistique n'est envoyée. Sur Windows, tes sources sont chiffrées. La synchronisation passe directement d'un appareil à l'autre, chiffrée, sans sortir de chez toi. Une capture d'écran mise depuis le téléphone est lue par le téléphone et n'en sort pas. Une fois par jour au plus, EclaTV demande à GitHub le numéro de la dernière version : ça se coupe dans les Réglages.

## Le code

[`windows`](windows/LISEZMOI.md) contient la version PC (Python et Qt), [`tv`](tv/LISEZMOI.md) la version télé (Java et JavaScript). L'installeur est fabriqué par GitHub à chaque nouvelle version.

## Merci à

VLC, Media3 (Apache 2.0), FFmpeg (LGPL 2.1), Qt et PySide6, Tesseract et Tesseract.js, openfootball, les polices Figtree et Bricolage Grotesque, et les bibliothèques QR de Nayuki et Kazuhiko Arase.

This product uses the TMDB API but is not endorsed or certified by TMDB.

<sub>Les films, chaînes, équipes et affiches de ces images sont inventés.</sub>
