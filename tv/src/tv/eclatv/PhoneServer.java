package tv.eclatv;

import org.json.JSONObject;

import java.io.BufferedInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.NetworkInterface;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.URLDecoder;
import java.security.SecureRandom;
import java.util.Collections;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;

/** Une page sur le réseau de la maison, pour taper les codes sur le téléphone. Un seul envoi, puis elle se ferme. */
class PhoneServer extends Thread {
    private static final int MOST = 16 * 1024;
    private final MainActivity app;
    private final ServerSocket server = new ServerSocket(0);
    private final String code;
    private final AtomicInteger wrong = new AtomicInteger(), visitors = new AtomicInteger();
    private final AtomicBoolean sent = new AtomicBoolean();
    private volatile boolean done;
    private final byte[] file;                 // la sauvegarde à prendre, ou null
    private final boolean wanted;              // la page sert à envoyer une sauvegarde

    PhoneServer(MainActivity app, byte[] file, boolean wanted) throws IOException {
        super("telephone");
        this.app = app;
        this.file = file;
        this.wanted = wanted;
        String letters = "abcdefghjkmnpqrstuvwxyz23456789";
        SecureRandom random = new SecureRandom();
        StringBuilder made = new StringBuilder();
        for (int i = 0; i < 10; i++) made.append(letters.charAt(random.nextInt(letters.length())));
        code = made.toString();
        setDaemon(true);
        start();
    }

    String address() {
        String found = home();
        return found.isEmpty() ? "" : "http://" + found + ":" + server.getLocalPort() + "/" + code;
    }

    /** L'adresse de la télé dans la maison. */
    static String home() {
        String found = "";
        try {
            for (NetworkInterface card : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                if (!card.isUp() || card.isLoopback()) continue;
                for (InetAddress own : Collections.list(card.getInetAddresses()))
                    if (own instanceof Inet4Address && own.isSiteLocalAddress()
                            && (found.isEmpty() || card.getName().startsWith("wlan") || card.getName().startsWith("eth")))
                        found = own.getHostAddress();
            }
        } catch (java.net.SocketException none) {
            return "";
        }
        return found;
    }

    void close() {
        done = true;
        try {
            server.close();
        } catch (IOException ignored) {
            // déjà fermé
        }
    }

    @Override
    public void run() {
        while (!done) {
            try {
                final Socket visitor = server.accept();
                if (visitors.incrementAndGet() > 16) {
                    visitors.decrementAndGet();
                    visitor.close();
                    continue;
                }
                new Thread("visiteur") {            // un téléphone ouvre souvent plusieurs connexions d'avance
                    @Override
                    public void run() { welcome(visitor); }
                }.start();
            } catch (IOException closed) {
                if (server.isClosed()) return;
            }
        }
    }

    private void welcome(Socket visitor) {
        try {
            visitor.setSoTimeout(8000);
            serve(visitor);
        } catch (IOException gone) {
            // le téléphone a coupé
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

    static String line(InputStream in) throws IOException {
        StringBuilder text = new StringBuilder();
        int c;
        while ((c = in.read()) >= 0 && c != '\n') {
            if (c != '\r') text.append((char) c);
            if (text.length() > MOST) throw new IOException("trop long");
        }
        return text.toString();
    }

    private void serve(Socket visitor) throws IOException {
        InputStream in = new BufferedInputStream(visitor.getInputStream());
        String[] first = line(in).split(" ");
        int size = 0;
        String header;
        for (int i = 0; i < 100 && !(header = line(in)).isEmpty(); i++)
            if (header.toLowerCase(java.util.Locale.ROOT).startsWith("content-length:"))
                size = Integer.parseInt(header.substring(15).trim());
        if (first.length < 2 || done || wrong.get() >= 10 || !first[1].equals("/" + code) && !first[1].startsWith("/" + code + "/")) {
            if (first.length < 2 || !first[1].equals("/favicon.ico")) wrong.incrementAndGet();
            reply(visitor, 404, "<h1>EclaTV</h1><p>Ce lien ne sert plus. Affiche un nouveau code sur la télé.</p>");
            return;
        }
        if (!first[0].equals("POST")) {
            String name = first[1].length() > code.length() + 2 ? first[1].substring(code.length() + 2) : "";
            if (name.equals("EclaTV-sauvegarde.eclatv") && file != null) {
                send(visitor, 200, "application/octet-stream\r\nContent-Disposition: attachment; filename=\"EclaTV-sauvegarde.eclatv\"", file);
                app.tell("sauvegarde", MainActivity.pack("prise", true));
            } else if (file != null || wanted) reply(visitor, name.isEmpty() ? 200 : 404, backup());
            else if (name.isEmpty()) reply(visitor, 200, new String(asset("telephone.html"), "UTF-8").replace("{code}", code));
            else if (name.equals("remplir.js") || name.equals("tesseract.js") || name.equals("worker.js") || name.equals("core.js"))
                send(visitor, 200, "text/javascript; charset=utf-8", asset("telephone/" + name));
            else if (name.equals("eng.traineddata.gz")) send(visitor, 200, "application/octet-stream", asset("telephone/eng.bin"));
            else send(visitor, 404, "text/plain", new byte[0]);
            return;
        }
        if (wanted) {
            if (size < 1 || size > 16 * 1024 * 1024) {
                send(visitor, 413, "text/plain", new byte[0]);
                return;
            }
            byte[] given = body(in, size);
            boolean good = Crypt.known(given);
            if (good && !sent.compareAndSet(false, true)) return;
            send(visitor, good ? 200 : 415, "text/plain", new byte[0]);
            if (!good) return;
            close();
            app.received(given);
            return;
        }
        if (file != null || size < 1 || size > MOST) {
            reply(visitor, 413, "<p>Envoi refusé.</p>");
            return;
        }
        byte[] given = body(in, size);
        JSONObject fields = new JSONObject();
        for (String pair : new String(given, "UTF-8").split("&")) {
            int cut = pair.indexOf('=');
            if (cut < 1) continue;
            try {
                fields.put(URLDecoder.decode(pair.substring(0, cut), "UTF-8"), URLDecoder.decode(pair.substring(cut + 1), "UTF-8").trim());
            } catch (org.json.JSONException impossible) {
                // jamais avec du texte
            }
        }
        if (!sent.compareAndSet(false, true)) return;
        reply(visitor, 200, "<h1>C'est envoyé</h1><p>La suite se passe sur ta télé. Tu peux fermer cette page.</p>");
        close();
        app.tell("telephone", fields);
    }

    static byte[] body(InputStream in, int size) throws IOException {
        byte[] given = new byte[size];
        int got = 0, n;
        while (got < size && (n = in.read(given, got, size - got)) > 0) got += n;
        if (got < size) throw new IOException("coupé");
        return given;
    }

    private String backup() {
        if (file != null) return "<h1>Ta sauvegarde</h1><p>Garde ce fichier : il est protégé par ton mot de passe. EclaTV sait le relire sur une télé ou un PC.</p>"
                + "<a class=\"bouton\" style=\"display:block;color:inherit;text-decoration:none\" href=\"/" + code + "/EclaTV-sauvegarde.eclatv\" download>Enregistrer le fichier</a>";
        return "<h1>Reprendre une sauvegarde</h1><p>Choisis le fichier « EclaTV-sauvegarde.eclatv ». Le mot de passe se tape ensuite sur la télé.</p>"
                + "<label class=\"bouton\">Choisir le fichier<input type=\"file\" id=\"f\"></label><p id=\"m\" style=\"margin-top:16px\"></p>"
                + "<script>f.onchange=function(){if(!f.files[0])return;m.textContent='Envoi…';var x=new XMLHttpRequest();x.open('POST','/" + code + "');"
                + "x.onload=function(){m.textContent=x.status==200?'C\\u2019est envoyé. La suite se passe sur ta télé.':x.status==415?'Ce fichier n\\u2019est pas une sauvegarde EclaTV.':'Envoi refusé.';f.value=''};"
                + "x.onerror=function(){m.textContent='La télé ne répond pas.'};x.send(f.files[0])}</script>";
    }

    private byte[] asset(String name) throws IOException {
        InputStream file = app.getAssets().open(name);
        ByteArrayOutputStream text = new ByteArrayOutputStream();
        byte[] block = new byte[8192];
        int n;
        while ((n = file.read(block)) > 0) text.write(block, 0, n);
        file.close();
        return text.toByteArray();
    }

    private void reply(Socket visitor, int status, String body) throws IOException {
        byte[] page = ("<!doctype html><html lang=\"fr\"><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
                + "<title>EclaTV</title><style>*{box-sizing:border-box}body{margin:0;background:#12060f;color:#fff3f8;font:17px system-ui,sans-serif;padding:26px 20px}"
                + "main{max-width:460px;margin:auto}h1{font-size:24px;margin:0 0 6px}p{color:#c4a3b5;margin:0 0 22px;line-height:1.45}label{display:block;margin:0 0 16px}"
                + "input,select,button{display:block;width:100%;font:inherit;border-radius:12px;padding:14px;margin-top:6px}input,select{background:#301628;color:inherit;border:1px solid #4d2a42}"
                + "button{border:0;background:#ff5c9a;color:#2b0217;font-weight:700}fieldset{border:0;padding:0;margin:0}fieldset[hidden]{display:none}"
                + "#remplir{background:#301628;border-radius:16px;padding:14px;margin:0 0 22px}textarea{display:block;width:100%;font:inherit;border-radius:12px;padding:14px;background:#12060f;color:inherit;border:1px solid #4d2a42}"
                + "small{display:block;color:#c4a3b5;margin:8px 2px 12px;line-height:1.4}.bouton{border:1px solid #ff5c9a;border-radius:12px;padding:13px;text-align:center;font-weight:700;margin:0}.bouton input{display:none}"
                + "#remplir div:not(:empty){margin-top:12px;line-height:1.4}.oui{color:#7be3b0}.non{color:#ffb357}#remplir img{display:block;max-width:100%;max-height:60vh;margin:12px auto 0;border-radius:10px}"
                + "#remplir img[hidden]{display:none}.plein{border-color:#7be3b0}.doute{border:2px solid #ffb357}</style><main>"
                + body + "</main></html>").getBytes("UTF-8");
        send(visitor, status, "text/html; charset=utf-8", page);
    }

    private void send(Socket visitor, int status, String kind, byte[] page) throws IOException {
        String head = "HTTP/1.1 " + status + " OK\r\nContent-Type: " + kind + "\r\nContent-Length: " + page.length
                + "\r\nCache-Control: no-store\r\nReferrer-Policy: no-referrer\r\nConnection: close\r\n\r\n";
        visitor.getOutputStream().write(head.getBytes("UTF-8"));
        visitor.getOutputStream().write(page);
        visitor.getOutputStream().flush();
    }
}
