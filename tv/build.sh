#!/bin/sh
# Fabrique EclaTV.apk avec les seuls outils d'Ubuntu : aapt zipalign apksigner dalvik-exchange libandroid-23-java, et un JDK.
set -e
cd "$(dirname "$0")"
SORTIE=EclaTV.apk
echo 'var CLES = {};' > assets/cles.js
trap "echo 'var CLES = {};' > assets/cles.js" EXIT
SDK=/usr/lib/android-sdk/platforms/android-23/android.jar
unset JAVA_TOOL_OPTIONS
rm -rf build && mkdir -p build/classes build/stubs
javac -nowarn -Xlint:-options -encoding UTF-8 -source 8 -target 8 -d build/stubs $(find stubs -name "*.java")
aapt package -f -m -J build -M AndroidManifest.xml -S res -A assets -I "$SDK" -F build/a.apk
javac -nowarn -Xlint:-options -encoding UTF-8 -source 8 -target 8 -bootclasspath "$SDK" -classpath build/stubs -d build/classes build/tv/eclatv/R.java src/tv/eclatv/*.java
dalvik-exchange --dex --min-sdk-version=21 --output=build/classes.dex build/classes
(cd build && aapt add a.apk classes.dex > /dev/null)
zipalign -f 4 build/a.apk build/b.apk
apksigner sign --ks cle/eclatv.jks --ks-pass file:cle/mot-de-passe.txt --out "$SORTIE" build/b.apk
rm -rf build "$SORTIE.idsig"
apksigner verify --verbose --min-sdk-version 21 "$SORTIE" | head -5
