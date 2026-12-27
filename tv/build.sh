#!/bin/sh
# Fabrique EclaTV.apk avec les seuls outils d'Ubuntu : aapt zipalign apksigner libandroid-23-java, et un JDK.
set -e
cd "$(dirname "$0")"
SORTIE=EclaTV.apk
echo 'var CLES = {};' > assets/cles.js
trap "echo 'var CLES = {};' > assets/cles.js" EXIT
SDK=/usr/lib/android-sdk/platforms/android-23/android.jar
unset JAVA_TOOL_OPTIONS
# Media3 (Apache 2.0), FFmpeg (LGPL 2.1) et d8 : fabriqués par GitHub (branche « lecteur »), rangés sur la branche « bibliotheque ».
[ -f lecteur/d8.jar ] || git clone -q --depth 1 --branch bibliotheque https://github.com/EmirSvnn/EclaTV lecteur
LIBS=$(ls lecteur/libs/*.jar | tr '\n' ':')
rm -rf build && mkdir -p build/classes build/stubs build/dex
javac -nowarn -Xlint:-options -encoding UTF-8 -source 8 -target 8 -d build/stubs $(find stubs -name "*.java")
aapt package ${ESSAI:+--debug-mode} -f -m -J build -M AndroidManifest.xml -S res -A assets -I "$SDK" -F build/a.apk
javac -nowarn -Xlint:-options -encoding UTF-8 -source 8 -target 8 -bootclasspath "$SDK" -classpath "build/stubs:$LIBS" -d build/classes build/tv/eclatv/R.java src/tv/eclatv/*.java src/androidx/media3/exoplayer/source/*.java
java -cp lecteur/d8.jar com.android.tools.r8.D8 --release --min-api 23 --lib "${ANDROID_JAR:-$SDK}" --output build/dex $(find build/classes -name "*.class") lecteur/libs/*.jar 2> build/d8.txt || { cat build/d8.txt; exit 1; }
mkdir -p build/dex/lib
for a in ${ABIS:-armeabi-v7a arm64-v8a}; do cp -r lecteur/jni/$a build/dex/lib/; done
(cd build/dex && aapt add ../a.apk $(find . -type f | sed 's#^./##' | sort) > /dev/null)
zipalign -p -f 4 build/a.apk build/b.apk
apksigner sign --ks cle/eclatv.jks --ks-pass file:cle/mot-de-passe.txt --out "$SORTIE" build/b.apk
rm -rf build "$SORTIE.idsig"
apksigner verify --verbose --min-sdk-version 23 "$SORTIE" | head -5
