package tv.eclatv;

import android.content.Context;
import android.content.SharedPreferences;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.provider.Settings;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.BufferedInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.HttpURLConnection;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.SocketTimeoutException;
import java.net.URL;
import java.security.GeneralSecurityException;
import java.util.HashMap;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * Les appareils de la maison se parlent directement, sans compte ni serveur extérieur.
 * On les relie une fois avec un code affiché sur la télé ; ensuite, tout est chiffré avec une clé propre à chaque paire.
 */
class Link {
    static final int PORT = 47813;
    private static final int MOST = 8 * 1024 * 1024;
    private static final String LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789";
    private final MainActivity app;
    private final SharedPreferences saved;
    private final Map<Integer, String[]> answers = new HashMap<Integer, String[]>();
    private final Map<Integer, CountDownLatch> waits = new HashMap<Integer, CountDownLatch>();
    private final AtomicInteger number = new AtomicInteger(), visitors = new AtomicInteger();
    private final java.util.concurrent.ExecutorService order = java.util.concurrent.Executors.newSingleThreadExecutor();
    private ServerSocket server;
    private DatagramSocket ear;
    private WifiManager.MulticastLock lock;
    private volatile String code = "";
    private volatile byte[] salt = new byte[0];
    private volatile int tries;

    Link(MainActivity app) {
        this.app = app;
        saved = app.getSharedPreferences("liens", Context.MODE_PRIVATE);
        if (!saved.contains("moi")) saved.edit().putString("moi", Crypt.text(Crypt.random(9)).replace('+', 'a').replace('/', 'b')).apply();
    }

    String me() { return saved.getString("moi", ""); }

    String name() {
        String given = Build.VERSION.SDK_INT >= 25 ? Settings.Global.getString(app.getContentResolver(), "device_name") : null;
        return given == null || given.isEmpty() ? Build.MODEL : given;
    }

    // --- Appareils reliés ---
    synchronized JSONObject peers() {
        try {
            return new JSONObject(saved.getString("appareils", "{}"));
        } catch (JSONException broken) {
            return new JSONObject();
        }
    }

    /** Ce que l'interface peut savoir : jamais les clés. */
    String list() {
        JSONArray found = new JSONArray();
        JSONObject all = peers();
        for (java.util.Iterator<String> i = all.keys(); i.hasNext(); ) {
            String id = i.next();
            JSONObject one = all.optJSONObject(id);
            if (one != null) found.put(MainActivity.pack("id", id, "nom", one.optString("nom"), "genre", one.optString("genre"), "quand", one.optLong("quand")));
        }
        return found.toString();
    }

    private synchronized void keep(String id, JSONObject peer) {
        JSONObject all = peers();
        try {
            if (peer == null) all.remove(id);
            else all.put(id, peer);
        } catch (JSONException impossible) {
            return;
        }
        saved.edit().putString("appareils", all.toString()).apply();
    }

    private synchronized void met(String id, String address) {
        JSONObject peer = peers().optJSONObject(id);
        if (peer == null) return;                      // oublié entre-temps
        try {
            peer.put("quand", System.currentTimeMillis());
            if (address != null) peer.put("ip", address);
        } catch (JSONException impossible) {
            return;
        }
        keep(id, peer);
    }

    void forget(String id) {
        keep(id, null);
        refresh();
    }

    // --- Le code affiché sur la télé ---
    String invite() {
        StringBuilder made = new StringBuilder();
        java.security.SecureRandom random = new java.security.SecureRandom();
        for (int i = 0; i < 8; i++) made.append(LETTERS.charAt(random.nextInt(LETTERS.length())));
        salt = Crypt.random(16);
        tries = 0;
        code = made.toString();
        refresh();
        return code;
    }

    void uninvite() {
        code = "";
        refresh();
    }

    /** La télé n'écoute que si elle est reliée à quelqu'un, ou pendant que le code est affiché. */
    synchronized void refresh() {
        boolean wanted = !code.isEmpty() || peers().length() > 0;
        if (!wanted) close();
        else if (server == null) open();
    }

    /** Depuis l'écran : jamais de réseau dans son fil, et toujours dans l'ordre. */
    void wake(final boolean on) {
        order.execute(new Runnable() {
            @Override
            public void run() {
                if (on) refresh();
                else close();
            }
        });
    }

    private void open() {
        try {
            server = new ServerSocket();
            server.setReuseAddress(true);
            server.bind(new InetSocketAddress(PORT));
        } catch (IOException taken) {
            server = null;
            return;
        }
        final ServerSocket mine = server;
        thread(new Runnable() {
            @Override
            public void run() { welcome(mine); }
        });
        try {
            ear = new DatagramSocket(null);
            ear.setReuseAddress(true);
            ear.bind(new InetSocketAddress(PORT));
            WifiManager wifi = (WifiManager) app.getApplicationContext().getSystemService(Context.WIFI_SERVICE);
            if (wifi != null) {
                lock = wifi.createMulticastLock("eclatv");
                lock.setReferenceCounted(false);
                lock.acquire();
            }
        } catch (IOException silent) {
            return;                                    // l'adresse affichée suffit
        } catch (SecurityException silent) {
            lock = null;
        }
        final DatagramSocket heard = ear;
        thread(new Runnable() {
            @Override
            public void run() { listen(heard); }
        });
    }

    synchronized void close() {
        try {
            if (server != null) server.close();
        } catch (IOException ignored) {
            // déjà fermé
        }
        if (ear != null) ear.close();
        if (lock != null && lock.isHeld()) lock.release();
        server = null;
        ear = null;
        lock = null;
    }

    private static void thread(Runnable work) {
        Thread made = new Thread(work, "lien");
        made.setDaemon(true);
        made.start();
    }

    private void listen(DatagramSocket heard) {
        byte[] room = new byte[64];
        while (!heard.isClosed()) {
            try {
                DatagramPacket call = new DatagramPacket(room, room.length);
                heard.receive(call);
                if (!"ECLATV?".equals(new String(call.getData(), 0, call.getLength(), "UTF-8"))) continue;
                byte[] answer = card().toString().getBytes("UTF-8");
                heard.send(new DatagramPacket(answer, answer.length, call.getAddress(), call.getPort()));
            } catch (IOException closed) {
                if (heard.isClosed()) return;
            }
        }
    }

    private JSONObject card() {
        return MainActivity.pack("id", me(), "nom", name(), "genre", "tele", "sel", code.isEmpty() ? "" : Crypt.text(salt));
    }

    private void welcome(ServerSocket mine) {
        while (!mine.isClosed()) {
            try {
                final Socket visitor = mine.accept();
                if (visitors.incrementAndGet() > 8 || !visitor.getInetAddress().isSiteLocalAddress() && !visitor.getInetAddress().isLoopbackAddress() && !visitor.getInetAddress().isLinkLocalAddress()) {
                    visitors.decrementAndGet();
                    visitor.close();
                    continue;
                }
                thread(new Runnable() {
                    @Override
                    public void run() {
                        try {
                            visitor.setSoTimeout(8000);
                            serve(visitor);
                        } catch (IOException gone) {
                            // l'autre a coupé
                        } catch (RuntimeException broken) {
                            // demande mal formée
                        } finally {
                            visitors.decrementAndGet();
                            try {
                                visitor.close();
                            } catch (IOException ignored) {
                                // déjà fermé
                            }
                        }
                    }
                });
            } catch (IOException closed) {
                if (mine.isClosed()) return;
            }
        }
    }

    private void serve(Socket visitor) throws IOException {
        InputStream in = new BufferedInputStream(visitor.getInputStream());
        String[] first = PhoneServer.line(in).split(" ");
        int size = 0;
        String header;
        for (int i = 0; i < 100 && !(header = PhoneServer.line(in)).isEmpty(); i++)
            if (header.toLowerCase(Locale.ROOT).startsWith("content-length:")) size = Integer.parseInt(header.substring(15).trim());
        if (first.length < 2 || size < 0 || size > MOST) {
            reply(visitor, 400, new byte[0]);
            return;
        }
        if (first[1].equals("/eclatv/qui")) {
            reply(visitor, 200, card().toString().getBytes("UTF-8"));
            return;
        }
        byte[] given = PhoneServer.body(in, size);
        try {
            if (first[1].equals("/eclatv/lie")) pair(visitor, given);
            else if (first[1].startsWith("/eclatv/synchro?de=")) exchange(visitor, first[1].substring(19), given);
            else reply(visitor, 404, new byte[0]);
        } catch (GeneralSecurityException wrong) {
            reply(visitor, 403, new byte[0]);
        } catch (JSONException broken) {
            reply(visitor, 400, new byte[0]);
        }
    }

    private void pair(Socket visitor, byte[] given) throws IOException, GeneralSecurityException, JSONException {
        String now = code;
        byte[] own;
        synchronized (this) {
            if (now.isEmpty() || tries >= 5) {
                reply(visitor, 410, new byte[0]);
                return;
            }
            tries++;                                   // compté avant de vérifier : cinq essais en tout, même en même temps
            own = Crypt.key(now, salt);
        }
        JSONObject other = new JSONObject(Crypt.open(own, "lie", given));
        String id = other.getString("id"), key = Crypt.text(Crypt.random(32));
        code = "";
        keep(id, MainActivity.pack("nom", other.optString("nom"), "genre", other.optString("genre"), "cle", key, "quand", 0, "ip", visitor.getInetAddress().getHostAddress()));
        reply(visitor, 200, Crypt.seal(own, "relie", MainActivity.pack("id", me(), "nom", name(), "genre", "tele", "cle", key).toString()));
        app.tell("relie", MainActivity.pack("id", id, "nom", other.optString("nom")));
    }

    private void exchange(Socket visitor, String id, byte[] given) throws IOException, GeneralSecurityException {
        JSONObject peer = peers().optJSONObject(id);
        if (peer == null) {
            reply(visitor, 403, new byte[0]);
            return;
        }
        byte[] key = Crypt.bytes(peer.optString("cle"));
        String told = Crypt.open(key, "demande", given), answer = question(told);
        if (answer == null) {
            reply(visitor, 503, new byte[0]);
            return;
        }
        met(id, visitor.getInetAddress().getHostAddress());
        reply(visitor, 200, Crypt.seal(key, "reponse", answer));
    }

    /** L'interface fusionne et rend l'état complet. */
    private String question(String told) {
        int id = number.incrementAndGet();
        String[] box = new String[1];
        CountDownLatch wait = new CountDownLatch(1);
        synchronized (answers) {
            answers.put(id, box);
            waits.put(id, wait);
        }
        app.tell("synchro", MainActivity.pack("id", id, "texte", told));
        try {
            wait.await(12, TimeUnit.SECONDS);
        } catch (InterruptedException stop) {
            Thread.currentThread().interrupt();
        }
        synchronized (answers) {
            answers.remove(id);
            waits.remove(id);
        }
        return box[0];
    }

    void answer(int id, String text) {
        synchronized (answers) {
            if (!answers.containsKey(id)) return;
            answers.get(id)[0] = text;
            waits.get(id).countDown();
        }
    }

    private static void reply(Socket visitor, int status, byte[] data) throws IOException {
        visitor.getOutputStream().write(("HTTP/1.1 " + status + " OK\r\nContent-Type: application/octet-stream\r\nContent-Length: " + data.length
                + "\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n").getBytes("UTF-8"));
        visitor.getOutputStream().write(data);
        visitor.getOutputStream().flush();
    }

    // --- Cette télé appelle une autre télé ---
    /** Les EclaTV allumés dans la maison : adresse et carte de chacun. */
    JSONObject search() {
        JSONArray found = new JSONArray();
        try {
            DatagramSocket call = new DatagramSocket();
            try {
                call.setBroadcast(true);
                call.setSoTimeout(400);
                byte[] ask = "ECLATV?".getBytes("UTF-8"), room = new byte[1024];
                java.util.Set<String> seen = new java.util.HashSet<String>();
                long end = System.currentTimeMillis() + 1800;
                call.send(new DatagramPacket(ask, ask.length, InetAddress.getByName("255.255.255.255"), PORT));
                while (System.currentTimeMillis() < end) {
                    try {
                        DatagramPacket back = new DatagramPacket(room, room.length);
                        call.receive(back);
                        JSONObject one = new JSONObject(new String(back.getData(), 0, back.getLength(), "UTF-8"));
                        if (one.optString("id").equals(me()) || !seen.add(one.optString("id"))) continue;
                        one.put("ip", back.getAddress().getHostAddress());
                        found.put(one);
                    } catch (SocketTimeoutException quiet) {
                        // on attend encore un peu
                    } catch (JSONException stranger) {
                        // pas un EclaTV
                    }
                }
            } finally {
                call.close();
            }
        } catch (IOException none) {
            // pas de réseau
        }
        return MainActivity.pack("vus", found);
    }

    private static byte[] ask(String address, String path, byte[] data) throws IOException {
        HttpURLConnection line = (HttpURLConnection) new URL("http://" + address + ":" + PORT + path).openConnection();
        line.setConnectTimeout(2500);
        line.setReadTimeout(15000);
        line.setInstanceFollowRedirects(false);
        try {
            if (data != null) {
                line.setDoOutput(true);
                line.setFixedLengthStreamingMode(data.length);
                line.setRequestProperty("Content-Type", "application/octet-stream");
                line.getOutputStream().write(data);
            }
            int status = line.getResponseCode();
            if (status != 200) throw new IOException("" + status);
            InputStream in = line.getInputStream();
            ByteArrayOutputStream got = new ByteArrayOutputStream();
            byte[] block = new byte[16384];
            int n;
            while ((n = in.read(block)) > 0) {
                got.write(block, 0, n);
                if (got.size() > MOST) throw new IOException("trop gros");
            }
            return got.toByteArray();
        } finally {
            line.disconnect();
        }
    }

    /** Relie cette télé à celle qui affiche « typed ». Renvoie son nom, ou un refus. */
    JSONObject join(String address, String typed) {
        try {
            JSONObject other = new JSONObject(new String(ask(address, "/eclatv/qui", null), "UTF-8"));
            if (other.optString("sel").isEmpty()) return MainActivity.pack("erreur", "ferme");
            byte[] own = Crypt.key(typed, Crypt.bytes(other.getString("sel")));
            JSONObject given = new JSONObject(Crypt.open(own, "relie", ask(address, "/eclatv/lie",
                    Crypt.seal(own, "lie", MainActivity.pack("id", me(), "nom", name(), "genre", "tele").toString()))));
            keep(given.getString("id"), MainActivity.pack("nom", given.optString("nom"), "genre", "tele", "cle", given.getString("cle"), "quand", 0, "ip", address));
            refresh();
            return MainActivity.pack("nom", given.optString("nom"), "id", given.getString("id"));
        } catch (IOException no) {
            return MainActivity.pack("erreur", "403".equals(no.getMessage()) ? "code" : "410".equals(no.getMessage()) ? "ferme" : "absent");
        } catch (GeneralSecurityException no) {
            return MainActivity.pack("erreur", "code");
        } catch (JSONException no) {
            return MainActivity.pack("erreur", "absent");
        }
    }

    /** Envoie l'état à une télé reliée et rapporte le sien. */
    JSONObject call(String id, String state) {
        JSONObject peer = peers().optJSONObject(id);
        if (peer == null || !"tele".equals(peer.optString("genre"))) return MainActivity.pack("id", id, "erreur", "absent");
        byte[] key = Crypt.bytes(peer.optString("cle"));
        String address = peer.optString("ip");
        for (int turn = 0; turn < 2; turn++) {
            try {
                String text = Crypt.open(key, "reponse", ask(address, "/eclatv/synchro?de=" + me(), Crypt.seal(key, "demande", state)));
                met(id, address);
                return MainActivity.pack("id", id, "texte", text);
            } catch (GeneralSecurityException other) {
                // une autre télé a pris cette adresse
            } catch (IOException away) {
                if ("403".equals(away.getMessage()) && turn == 1) return MainActivity.pack("id", id, "erreur", "oublie");
            }
            if (turn == 1) break;
            JSONArray seen = search().optJSONArray("vus");
            String found = "";
            for (int i = 0; seen != null && i < seen.length(); i++)
                if (id.equals(seen.optJSONObject(i).optString("id"))) found = seen.optJSONObject(i).optString("ip");
            if (found.isEmpty()) break;
            address = found;
        }
        return MainActivity.pack("id", id, "erreur", "absent");
    }
}
