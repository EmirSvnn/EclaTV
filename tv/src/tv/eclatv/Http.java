package tv.eclatv;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.SocketTimeoutException;
import java.net.URL;
import java.net.UnknownHostException;
import java.util.Iterator;

import javax.net.ssl.SSLException;

/** Une connexion, avec les redirections de http vers https qu'Android ne suit pas seul. */
final class Http {
    static final String AGENT = "EclaTV";

    static class Refused extends IOException {
        final int code;
        Refused(int code) { this.code = code; }
    }

    private Http() { }

    static HttpURLConnection open(String address, String headers, String body, long from) throws IOException {
        URL url = new URL(address);
        for (int hop = 0; hop < 6; hop++) {
            if (!url.getProtocol().equals("http") && !url.getProtocol().equals("https")) throw new IllegalArgumentException();
            HttpURLConnection link = (HttpURLConnection) url.openConnection();
            link.setConnectTimeout(15000);
            link.setReadTimeout(45000);
            link.setInstanceFollowRedirects(false);
            link.setRequestProperty("User-Agent", AGENT);
            if (from > 0) link.setRequestProperty("Range", "bytes=" + from + "-");
            if (headers != null && !headers.isEmpty()) {
                try {
                    JSONObject all = new JSONObject(headers);
                    for (Iterator<String> names = all.keys(); names.hasNext(); ) {
                        String name = names.next();
                        link.setRequestProperty(name, all.getString(name));
                    }
                } catch (JSONException broken) {
                    throw new IllegalArgumentException();
                }
            }
            if (body != null) {
                link.setDoOutput(true);
                link.getOutputStream().write(body.getBytes("UTF-8"));
            }
            int code = link.getResponseCode();
            String next = link.getHeaderField("Location");
            if (code >= 300 && code < 400 && next != null) {
                link.disconnect();
                url = new URL(url, next);
                continue;
            }
            if (code >= 400) {
                link.disconnect();
                throw new Refused(code);
            }
            return link;
        }
        throw new IOException("boucle");
    }

    /** Un message clair, sans jamais citer l'adresse : elle contient les codes. Le code HTTP est entre parenthèses. */
    static String explain(Exception e) {
        if (e instanceof UnknownHostException) return "Serveur introuvable. Vérifie l'adresse et Internet.";
        if (e instanceof SocketTimeoutException) return "Le serveur met trop de temps à répondre.";
        if (e instanceof SSLException) return "Le certificat de sécurité du serveur n'est pas valide.";
        if (e instanceof Refused) {
            int code = ((Refused) e).code;
            return (code == 401 || code == 403 ? "Le serveur refuse l'accès" : "Le serveur a répondu par une erreur") + " (code " + code + ").";
        }
        if (e instanceof RuntimeException) return "L'adresse est mal écrite.";
        return "Connexion impossible au serveur.";
    }

    static void close(InputStream stream, HttpURLConnection link) {
        try {
            if (link != null) link.disconnect();
            if (stream != null) stream.close();
        } catch (IOException ignored) {
            // déjà coupé
        }
    }
}
