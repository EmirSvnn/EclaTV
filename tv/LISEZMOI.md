# EclaTV pour Android TV (1.8.0)

- `src/` : la partie Android (écran, lecteur vidéo, télécommande, page pour le téléphone).
- `assets/` : l'interface. `donnees.js` lit les sources, `listes.js` dessine les listes, `services.js` les fiches, scores,
  sous-titres et portails, `sport.js` les rencontres, `textes.js` les traductions ; les autres fichiers font les écrans.
- `stubs/` : forme d'une classe d'Android 9, juste pour compiler.
- `build.sh` : fabrique `EclaTV.apk` sous Ubuntu, après `apt install aapt zipalign apksigner libandroid-23-java`.
- `lecteur/` : Media3 (Apache 2.0) et FFmpeg 7.1.5 (LGPL 2.1, sans modification ni option GPL). `build.sh` les prend sur la branche `bibliotheque` ;
  la recette qui les fabrique est sur la branche `lecteur`. On peut remplacer `libffmpegJNI.so` par la sienne.
- `cle/` : absente d'ici. Il faut y mettre sa propre clé de signature, `eclatv.jks`, et son mot de passe dans `mot-de-passe.txt`.

`assets/telephone/` : page du téléphone, avec lecture des captures d'écran (Tesseract et Tesseract.js, licence Apache 2.0).

QR codes : qrcode-generator, de Kazuhiko Arase (licence MIT). Polices Figtree et Bricolage Grotesque (licence OFL).
À chaque nouvelle version, augmenter `versionName` et `versionCode` dans `AndroidManifest.xml`.
`assets/maj.js` et `Updater.java` : mises à jour, prises dans les versions publiées sur GitHub.
