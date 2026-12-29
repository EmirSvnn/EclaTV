package tv.eclatv;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.DialogInterface;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.text.InputType;
import android.view.KeyEvent;
import android.view.SurfaceView;
import android.view.View;
import android.view.WindowManager;
import android.view.inputmethod.EditorInfo;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.TextView;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.util.HashMap;
import java.util.Map;

/** L'écran : la vidéo dessous, l'interface (pages du dossier assets) dessus. */
public class MainActivity extends Activity {
    static final String HOST = "eclatv.local";
    private WebView page;
    private volatile Player player;
    private MediaPlayer3 modern;
    private OldPlayer ancient;
    private PhoneServer phone;
    private Guide guide;
    private Recorder recorder;
    private Updater updater;
    private Link link;
    private Mosaic mosaic;
    private volatile String keys = "";                 // touches choisies dans les Réglages : « 131,132 », ou « * » pour les découvrir
    private volatile byte[] backup;                    // fichier reçu du téléphone, en attente du mot de passe
    private int spoken = -1;
    private boolean longPress, okDown;
    volatile float[] frame = {0, 0, 1, 1};             // place de l'image à l'écran : toute la télé, ou un petit cadre

    /** Une image de cette taille, au milieu du cadre. */
    FrameLayout.LayoutParams placed(View root, int w, int h) {
        float[] f = frame;
        if (f[2] >= 1) return new FrameLayout.LayoutParams(w, h, android.view.Gravity.CENTER);
        FrameLayout.LayoutParams found = new FrameLayout.LayoutParams(w, h, android.view.Gravity.TOP | android.view.Gravity.LEFT);
        found.leftMargin = Math.round(root.getWidth() * f[0] + (root.getWidth() * f[2] - w) / 2);
        found.topMargin = Math.round(root.getHeight() * f[1] + (root.getHeight() * f[3] - h) / 2);
        return found;
    }

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(0xff000000);
        SurfaceView video = new SurfaceView(this);
        root.addView(video, new FrameLayout.LayoutParams(-1, -1, 17));
        player = modern = new MediaPlayer3(this, video, root);
        ancient = new OldPlayer(this, video, root);
        mosaic = new Mosaic(this, root, video);
        guide = new Guide(this);
        recorder = new Recorder(this);
        updater = new Updater(this);
        link = new Link(this);
        try {
            page = new WebView(this);
        } catch (RuntimeException missing) {        // composant « Android System WebView » absent ou en cours de mise à jour
            TextView text = new TextView(this);
            text.setText("EclaTV a besoin de « Android System WebView ». Installe-le ou mets-le à jour depuis le Play Store, puis relance.");
            text.setTextSize(22);
            text.setPadding(80, 80, 80, 80);
            setContentView(text);
            return;
        }
        if ((getApplicationInfo().flags & android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE) != 0) WebView.setWebContentsDebuggingEnabled(true);      // essais seulement
        page.setBackgroundColor(0);
        page.setVerticalScrollBarEnabled(false);
        page.setHorizontalScrollBarEnabled(false);
        WebSettings settings = page.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setTextZoom(100);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        page.addJavascriptInterface(new Bridge(), "Natif");
        page.setWebViewClient(new Client());
        root.addView(page, new FrameLayout.LayoutParams(-1, -1));
        setContentView(root);
        page.loadUrl("http://" + HOST + "/index.html");
    }

    /** Prévient l'interface. « data » est du JSON. */
    void tell(final String kind, final JSONObject data) {
        final String script = "evenement(" + JSONObject.quote(kind) + "," + safe(data.toString()) + ")";
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                if (page != null) page.evaluateJavascript(script, null);
            }
        });
    }

    private static String safe(String json) {        // deux caractères permis en JSON mais pas en JavaScript ancien
        return json.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029");
    }

    static JSONObject pack(Object... pairs) {
        JSONObject found = new JSONObject();
        try {
            for (int i = 0; i < pairs.length; i += 2) found.put((String) pairs[i], pairs[i + 1]);
        } catch (JSONException impossible) {
            return new JSONObject();
        }
        return found;
    }

    // --- Télécommande ---
    @Override
    public boolean dispatchKeyEvent(KeyEvent event) {
        String name = name(event.getKeyCode());
        if (name == null && wanted(event.getKeyCode())) name = "k" + event.getKeyCode();
        if (name == null || page == null) return super.dispatchKeyEvent(event);
        boolean down = event.getAction() == KeyEvent.ACTION_DOWN;
        if (name.equals("ok")) {                      // un appui long sur OK a son propre rôle
            if (down && event.getRepeatCount() == 0) {
                longPress = false;
                okDown = true;
            } else if (down && okDown && !longPress) {
                longPress = true;
                press("long");
            } else if (!down) {                       // un relâchement seul vient d'une boîte de dialogue qui se ferme
                if (okDown && !longPress && !event.isCanceled()) press("ok");
                okDown = false;
            }
            return true;
        }
        if (down && event.getRepeatCount() == 0) press(name);
        else if (down && repeats(name)) page.evaluateJavascript("touche('" + name + "',true)", null);
        return true;
    }

    /** Touche restée enfoncée : seules celles qui déplacent se répètent. Pause ou retour ne servent qu'une fois. */
    private static boolean repeats(String name) {
        switch (name) {
            case "haut": case "bas": case "gauche": case "droite": case "avance": case "recule": case "chaine+": case "chaine-": return true;
            default: return false;
        }
    }

    /** Les touches qu'EclaTV ne connaît pas restent à la télé, sauf celles que l'utilisateur a choisies. */
    private boolean wanted(int code) {
        switch (code) {
            case KeyEvent.KEYCODE_UNKNOWN: case KeyEvent.KEYCODE_HOME: case KeyEvent.KEYCODE_POWER: case KeyEvent.KEYCODE_SLEEP: case KeyEvent.KEYCODE_WAKEUP:
            case KeyEvent.KEYCODE_VOLUME_UP: case KeyEvent.KEYCODE_VOLUME_DOWN: case KeyEvent.KEYCODE_VOLUME_MUTE: case KeyEvent.KEYCODE_MUTE: return false;
            default: return keys.equals("*") || ("," + keys + ",").contains("," + code + ",");
        }
    }

    private void press(String name) {
        page.evaluateJavascript("touche('" + name + "')", null);
    }

    private static String name(int code) {
        switch (code) {
            case KeyEvent.KEYCODE_DPAD_UP: return "haut";
            case KeyEvent.KEYCODE_DPAD_DOWN: return "bas";
            case KeyEvent.KEYCODE_DPAD_LEFT: return "gauche";
            case KeyEvent.KEYCODE_DPAD_RIGHT: return "droite";
            case KeyEvent.KEYCODE_DPAD_CENTER:
            case KeyEvent.KEYCODE_ENTER:
            case KeyEvent.KEYCODE_NUMPAD_ENTER:
            case KeyEvent.KEYCODE_BUTTON_A: return "ok";
            case KeyEvent.KEYCODE_BACK:
            case KeyEvent.KEYCODE_ESCAPE:
            case KeyEvent.KEYCODE_BUTTON_B: return "retour";
            case KeyEvent.KEYCODE_CHANNEL_UP:
            case KeyEvent.KEYCODE_PAGE_UP: return "chaine+";
            case KeyEvent.KEYCODE_CHANNEL_DOWN:
            case KeyEvent.KEYCODE_PAGE_DOWN: return "chaine-";
            case KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE: return "pause";
            case KeyEvent.KEYCODE_MEDIA_PLAY: return "lire";
            case KeyEvent.KEYCODE_MEDIA_PAUSE: return "arreter";
            case KeyEvent.KEYCODE_MEDIA_STOP: return "stop";
            case KeyEvent.KEYCODE_MEDIA_FAST_FORWARD: return "avance";
            case KeyEvent.KEYCODE_MEDIA_REWIND: return "recule";
            case KeyEvent.KEYCODE_MEDIA_NEXT: return "suivant";
            case KeyEvent.KEYCODE_MENU:
            case KeyEvent.KEYCODE_INFO: return "menu";
            case KeyEvent.KEYCODE_LAST_CHANNEL: return "avant";
            case KeyEvent.KEYCODE_PROG_RED: return "rouge";
            case KeyEvent.KEYCODE_PROG_GREEN: return "vert";
            case KeyEvent.KEYCODE_PROG_YELLOW: return "jaune";
            case KeyEvent.KEYCODE_PROG_BLUE: return "bleu";
            case KeyEvent.KEYCODE_GUIDE: return "guide";
            default:
                if (code >= KeyEvent.KEYCODE_0 && code <= KeyEvent.KEYCODE_9) return String.valueOf(code - KeyEvent.KEYCODE_0);
                if (code >= KeyEvent.KEYCODE_NUMPAD_0 && code <= KeyEvent.KEYCODE_NUMPAD_9) return String.valueOf(code - KeyEvent.KEYCODE_NUMPAD_0);
                return null;
        }
    }

    // --- Voix ---
    private static Intent speech() {
        Intent listen = new Intent(android.speech.RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        listen.putExtra(android.speech.RecognizerIntent.EXTRA_LANGUAGE_MODEL, android.speech.RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        return listen;
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request != 7 || spoken < 0) return;
        java.util.ArrayList<String> heard = result == RESULT_OK && data != null ? data.getStringArrayListExtra(android.speech.RecognizerIntent.EXTRA_RESULTS) : null;
        tell("saisie", pack("id", spoken, "texte", heard == null || heard.isEmpty() ? JSONObject.NULL : heard.get(0)));
        spoken = -1;
    }

    /** Le téléphone a envoyé une sauvegarde. */
    void received(byte[] file) {
        backup = file;
        tell("sauvegarde", pack("recu", true));
    }

    // --- Vie de l'application ---
    @Override
    protected void onStop() {
        super.onStop();
        recorder.release();
        player.stop();                                 // rend la connexion de l'abonnement
        mosaic.close();
        closePhone();
        link.wake(false);
        if (page != null) {
            page.evaluateJavascript("evenement('cache',{})", null);
            page.onPause();
        }
    }

    @Override
    protected void onStart() {
        super.onStart();
        if (page != null) page.onResume();
        link.wake(true);
    }

    @Override
    protected void onDestroy() {
        modern.close();
        ancient.close();
        recorder.close();
        updater.close();
        closePhone();
        if (page != null) page.destroy();
        page = null;
        super.onDestroy();
    }

    private synchronized void closePhone() {
        if (phone != null) phone.close();
        phone = null;
    }

    // --- Pages et réseau ---
    private class Client extends WebViewClient {
        @Override
        public boolean shouldOverrideUrlLoading(WebView view, String url) {
            return !HOST.equals(Uri.parse(url).getHost());      // l'interface ne quitte jamais l'application
        }

        @Override
        public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
            Uri url = request.getUrl();
            if (!HOST.equals(url.getHost())) return null;       // images des listes
            String path = url.getPath() == null ? "" : url.getPath().substring(1);
            if (path.equals("net")) return answer("text/plain", new NetStream(url.getQueryParameter("u"), url.getQueryParameter("h"), url.getQueryParameter("b")));
            if (path.startsWith("guide/")) {
                final Uri question = url;
                return answer("text/plain", new NetStream(new java.util.concurrent.Callable<String>() {
                    @Override
                    public String call() throws Exception { return guide.ask(question); }
                }));
            }
            try {
                String kind = path.endsWith(".js") ? "application/javascript" : path.endsWith(".css") ? "text/css"
                        : path.endsWith(".svg") ? "image/svg+xml" : path.endsWith(".ttf") ? "font/ttf" : "text/html";
                return answer(kind, getAssets().open(path));
            } catch (IOException absent) {
                return new WebResourceResponse("text/plain", "utf-8", 404, "Absent", null, new ByteArrayInputStream(new byte[0]));
            }
        }

        private WebResourceResponse answer(String kind, java.io.InputStream stream) {
            Map<String, String> headers = new HashMap<String, String>();
            headers.put("Cache-Control", "no-store");
            return new WebResourceResponse(kind, "utf-8", 200, "OK", headers, stream);
        }
    }

    // --- Ce que l'interface peut demander ---
    private class Bridge {
        @JavascriptInterface
        public void lire(String url, String agent, double start, boolean live) {
            player.play(url, agent, (long) (start * 1000), live);
        }

        /** Film composé : l'image de « url », le reste dans « others ». */
        @JavascriptInterface
        public boolean compose(String url, String agent, double start, String others) {
            try {
                return player.blend(url, agent, (long) (start * 1000), new org.json.JSONArray(others));
            } catch (org.json.JSONException e) {
                return false;
            }
        }

        private volatile Listener3 ear;

        /** De combien le deuxième film est en retard sur le premier. Répond par « calage ». */
        @JavascriptInterface
        public void cale(final int id, String url, String agent, String other, String otherAgent) {
            finCale();
            final Listener3 now = ear = new Listener3(MainActivity.this, new String[]{url, other}, new String[]{agent.isEmpty() ? Http.AGENT : agent, otherAgent.isEmpty() ? Http.AGENT : otherAgent},
                    new Listener3.Steps() {
                        @Override
                        public void at(int done, int count) { tell("calage", pack("id", id, "pas", done, "sur", count)); }
                    });
            new Thread("calage") {
                @Override
                public void run() {
                    try {
                        double late = Align.offset(now);
                        if (!now.stopped()) tell("calage", pack("id", id, "ms", Math.round(late * 1000)));
                    } catch (Exception e) {
                        if (!now.stopped()) tell("calage", pack("id", id, "raison", e instanceof Align.Unmatched ? e.getMessage() : "muet"));
                    }
                }
            }.start();
        }

        @JavascriptInterface
        public void finCale() {
            Listener3 now = ear;
            ear = null;
            if (now != null) now.stop();
        }

        @JavascriptInterface
        public void arreter() { player.stop(); }

        /** La télé change de fréquence pour suivre l'image : 0 jamais, 1 films, 2 tout. */
        @JavascriptInterface
        public void rythme(int mode) { modern.rhythm(mode); }

        @JavascriptInterface
        public void multiLit(int at, String url, String agent, int turn) {
            player.stop();
            player.settle();
            mosaic.play(at, url, agent, turn);
        }

        @JavascriptInterface
        public void multiPlace(int at, double x, double y, double w, double h) { mosaic.put(at, x, y, w, h); }

        @JavascriptInterface
        public void multiSon(int at) { mosaic.sound(at); }

        @JavascriptInterface
        public void multiArrete(int at) { mosaic.stop(at); }

        @JavascriptInterface
        public void multiFin() { mosaic.close(); }

        @JavascriptInterface
        public void touches(String codes) { keys = codes; }

        @JavascriptInterface
        public String nomTouche(int code) { return KeyEvent.keyCodeToString(code).replace("KEYCODE_", "").replace('_', ' '); }

        /** « media3 » ou « ancien » ; « own » : le son est toujours décodé par EclaTV. */
        @JavascriptInterface
        public void moteur(String kind, boolean own) {
            Player wanted = "ancien".equals(kind) ? ancient : modern;
            modern.ownSound(own);
            if (wanted == player) return;
            player.stop();
            player.settle();
            player = wanted;
        }

        /** Formats, décodeurs, images perdues : pour comprendre une vidéo qui se lit mal. */
        @JavascriptInterface
        public String faits() { return player.facts(); }

        /** Langues et format lus au début de la vidéo ; la réponse arrive par l'événement « format ». */
        @JavascriptInterface
        public void format(final int id, final String url, final String agent) {
            final int mine = Formats.next();
            new Thread("format") {
                @Override
                public void run() { tell("format", Formats.read(url, agent, mine).json(id)); }
            }.start();
        }

        @JavascriptInterface
        public void voix(int level) { player.voices(level); }

        @JavascriptInterface
        public void finFormat() { Formats.stop(); }

        @JavascriptInterface
        public void majInstalle(String url, String sha256) { updater.start(url, sha256); }

        @JavascriptInterface
        public boolean majPermise() { return updater.allowed(); }

        @JavascriptInterface
        public boolean majReglage() { return updater.askAllowed(); }

        @JavascriptInterface
        public String capacites() { return Screen.facts(MainActivity.this).toString(); }

        @JavascriptInterface
        public void pause(boolean on) { player.pause(on); }

        @JavascriptInterface
        public void aller(double seconds) { player.seek((long) (seconds * 1000)); }

        @JavascriptInterface
        public void piste(int track, String kind) { player.track(track, kind); }

        @JavascriptInterface
        public void image(String mode) { player.shape(mode); }

        /** Place de l'image, en parts de l'écran. « 0, 0, 1, 1 » : en grand. */
        @JavascriptInterface
        public void cadre(double x, double y, double w, double h) {
            frame = new float[]{(float) x, (float) y, (float) w, (float) h};
            runOnUiThread(new Runnable() {
                @Override
                public void run() { player.arrange(); }
            });
        }

        @JavascriptInterface
        public String version() {
            try {
                return getPackageManager().getPackageInfo(getPackageName(), 0).versionName;
            } catch (android.content.pm.PackageManager.NameNotFoundException impossible) {
                return "";
            }
        }

        @JavascriptInterface
        public boolean vlc(final String url, final String title, final double start) {
            try {
                getPackageManager().getPackageInfo("org.videolan.vlc", 0);
            } catch (android.content.pm.PackageManager.NameNotFoundException absent) {
                return false;
            }
            player.stop();                             // beaucoup d'abonnements n'acceptent qu'une connexion : VLC serait refusé
            player.settle();
            Intent intent = new Intent(Intent.ACTION_VIEW);
            intent.setDataAndType(Uri.parse(url), "video/*");
            intent.setPackage("org.videolan.vlc");
            intent.putExtra("title", title);
            if (start > 0) intent.putExtra("position", (long) (start * 1000));
            else intent.putExtra("from_start", true);
            try {
                startActivity(intent);
                return true;
            } catch (ActivityNotFoundException absent) {
                return false;
            }
        }

        @JavascriptInterface
        public void quitter() {
            runOnUiThread(new Runnable() {
                @Override
                public void run() { finish(); }
            });
        }

        @JavascriptInterface
        public void guide(String source, String own, String backup, String channels) { guide.update(source, own, backup, channels); }

        @JavascriptInterface
        public void oublieGuide(final String source) {
            new Thread() {
                @Override
                public void run() { guide.forget(source); }
            }.start();
        }

        @JavascriptInterface
        public String enregistre(String id, String url, String agent, String ending, boolean live, double until, String path) {
            return recorder.start(id, url, agent, ending, live, (long) (until * 1000), path);
        }

        @JavascriptInterface
        public void arreteVideo(String id) { recorder.stop(id); }

        @JavascriptInterface
        public void supprimeVideo(String id, String path) { recorder.delete(id, path); }

        @JavascriptInterface
        public double place() { return recorder.folder().getUsableSpace(); }

        /** Le direct s'écrit sur la télé pendant la pause. Le lecteur doit déjà avoir rendu la connexion. */
        @JavascriptInterface
        public boolean garde(String url, String agent) {
            player.stop();
            player.settle();
            return recorder.hold(url, agent);
        }

        @JavascriptInterface
        public String gardeDepuis(double moment) { return recorder.heldAt((long) moment); }

        @JavascriptInterface
        public String gardeInfos() { return recorder.heldFacts(); }

        @JavascriptInterface
        public void finGarde() { recorder.release(); }

        /** Durées de connexion vers Internet et vers la source. Rien n'est envoyé. */
        @JavascriptInterface
        public void mesure(final String url) {
            new Thread("mesure") {
                @Override
                public void run() {
                    int web = reach("1.1.1.1", 443);
                    if (web < 0) web = reach("8.8.8.8", 443);
                    Uri own = Uri.parse(url);
                    int server = own.getHost() == null ? -2 : reach(own.getHost(), own.getPort() > 0 ? own.getPort() : "https".equals(own.getScheme()) ? 443 : 80);
                    tell("voyant", pack("internet", web, "serveur", server));
                }
            }.start();
        }

        @JavascriptInterface
        public boolean ouvrir(String url) {
            if (!url.startsWith("https://www.youtube.com/") && !url.startsWith("market://")) return false;
            try {
                startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
                return true;
            } catch (ActivityNotFoundException absent) {
                return false;
            }
        }

        /** Boîte de saisie d'Android : son clavier marche avec toutes les télécommandes. */
        @JavascriptInterface
        public void saisir(final int id, final String title, final String value, final String kind) {
            runOnUiThread(new Runnable() {
                @Override
                public void run() { ask(id, title, value, kind); }
            });
        }

        /** Demande à toute la maison où est Jellyfin ; la réponse arrive par l'événement « jellyfin ». */
        @JavascriptInterface
        public void chercheJellyfin() {
            new Thread("jellyfin") {
                @Override
                public void run() { tell("jellyfin", Jellyfin.search(2000)); }
            }.start();
        }

        @JavascriptInterface
        public String telephone() {
            return page(null, false);
        }

        private String page(byte[] file, boolean wanted) {
            closePhone();
            try {
                PhoneServer started = new PhoneServer(MainActivity.this, file, wanted);
                synchronized (MainActivity.this) { phone = started; }
                return started.address();
            } catch (IOException error) {
                return "";
            }
        }

        // --- Voix ---
        @JavascriptInterface
        public boolean peutParler() { return speech().resolveActivity(getPackageManager()) != null; }

        @JavascriptInterface
        public void parle(final int id, final String title, final String language) {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    spoken = id;
                    try {
                        startActivityForResult(speech().putExtra(android.speech.RecognizerIntent.EXTRA_LANGUAGE, language)
                                .putExtra(android.speech.RecognizerIntent.EXTRA_PROMPT, title), 7);
                    } catch (RuntimeException absent) {        // aucun micro, ou service refusé
                        spoken = -1;
                        tell("saisie", pack("id", id, "texte", JSONObject.NULL));
                    }
                }
            });
        }

        // --- Sauvegarde ---
        /** Chiffre puis propose le fichier au téléphone ; l'adresse arrive par l'événement « sauvegarde ». */
        @JavascriptInterface
        public void sauve(final String text, final String password) {
            new Thread("sauvegarde") {
                @Override
                public void run() {
                    String address = "";
                    try {
                        address = page(Crypt.file(password, text), false);
                    } catch (IOException failed) {
                        // adresse vide
                    } catch (java.security.GeneralSecurityException failed) {
                        // adresse vide
                    }
                    tell("sauvegarde", pack("adresse", address));
                }
            }.start();
        }

        @JavascriptInterface
        public String attendSauvegarde() {
            backup = null;
            return page(null, true);
        }

        @JavascriptInterface
        public void ouvreSauvegarde(final String password) {
            final byte[] file = backup;
            new Thread("sauvegarde") {
                @Override
                public void run() {
                    try {
                        if (file == null) return;
                        tell("sauvegarde", pack("texte", Crypt.unfile(password, file)));
                        backup = null;
                    } catch (IOException broken) {
                        tell("sauvegarde", pack("erreur", true));
                    } catch (java.security.GeneralSecurityException wrong) {
                        tell("sauvegarde", pack("erreur", true));
                    }
                }
            }.start();
        }

        // --- Appareils de la maison ---
        @JavascriptInterface
        public String appareils() { return link.list(); }

        @JavascriptInterface
        public String invite() {
            String code = link.invite();
            return pack("code", code, "ip", PhoneServer.home(), "nom", link.name()).toString();
        }

        @JavascriptInterface
        public void finInvite() { link.uninvite(); }

        @JavascriptInterface
        public void oublieAppareil(String id) { link.forget(id); }

        @JavascriptInterface
        public void chercheAppareils() {
            new Thread("lien") {
                @Override
                public void run() { tell("appareils", link.search()); }
            }.start();
        }

        @JavascriptInterface
        public void relie(final String address, final String code) {
            new Thread("lien") {
                @Override
                public void run() { tell("relie", link.join(address, code)); }
            }.start();
        }

        @JavascriptInterface
        public void synchroVers(final String id, final String state) {
            new Thread("lien") {
                @Override
                public void run() { tell("synchroRecue", link.call(id, state)); }
            }.start();
        }

        @JavascriptInterface
        public void synchroRepond(int id, String text) { link.answer(id, text); }

        @JavascriptInterface
        public void finTelephone() { closePhone(); }
    }

    private static int reach(String host, int port) {
        long begun = System.nanoTime();
        java.net.Socket socket = new java.net.Socket();
        try {
            socket.connect(new java.net.InetSocketAddress(host, port), 3000);
            return (int) Math.max(1, (System.nanoTime() - begun) / 1000000);
        } catch (IOException none) {
            return -1;
        } catch (RuntimeException none) {
            return -1;
        } finally {
            try {
                socket.close();
            } catch (IOException ignored) {
                // déjà fermé
            }
        }
    }

    private void ask(final int id, String title, String value, String kind) {
        final EditText box = new EditText(this);
        box.setText(value);
        box.setSelection(box.getText().length());
        box.setSingleLine(true);
        box.setInputType(InputType.TYPE_CLASS_TEXT | (kind.equals("adresse") ? InputType.TYPE_TEXT_VARIATION_URI
                : kind.equals("secret") ? InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD
                : InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS));
        box.setImeOptions(EditorInfo.IME_ACTION_DONE);
        final boolean[] done = {false};
        final AlertDialog dialog = new AlertDialog.Builder(this).setTitle(title).setView(box)
                .setPositiveButton("OK", new DialogInterface.OnClickListener() {
                    @Override
                    public void onClick(DialogInterface d, int which) {
                        done[0] = true;
                        tell("saisie", pack("id", id, "texte", box.getText().toString()));
                    }
                }).setNegativeButton("Annuler", null).create();
        dialog.setOnDismissListener(new DialogInterface.OnDismissListener() {
            @Override
            public void onDismiss(DialogInterface d) {
                if (!done[0]) tell("saisie", pack("id", id, "texte", JSONObject.NULL));
            }
        });
        box.setOnEditorActionListener(new TextView.OnEditorActionListener() {
            @Override
            public boolean onEditorAction(TextView view, int action, KeyEvent event) {
                if (action != EditorInfo.IME_ACTION_DONE) return false;
                dialog.getButton(DialogInterface.BUTTON_POSITIVE).performClick();
                return true;
            }
        });
        if (dialog.getWindow() != null)
            dialog.getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_VISIBLE);
        dialog.show();
        box.requestFocus();
    }
}
