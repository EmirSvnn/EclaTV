package tv.eclatv;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetAddress;
import java.util.HashSet;
import java.util.Set;

/** Trouve les serveurs Jellyfin de la maison, avec la question que Jellyfin prévoit pour cela. */
final class Jellyfin {
    private static final int PORT = 7359;

    private Jellyfin() { }

    static JSONObject search(int patience) {
        JSONArray found = new JSONArray();
        Set<String> seen = new HashSet<String>();
        DatagramSocket socket = null;
        try {
            socket = new DatagramSocket();
            socket.setBroadcast(true);
            byte[] question = "who is JellyfinServer?".getBytes("UTF-8");
            socket.send(new DatagramPacket(question, question.length, InetAddress.getByName("255.255.255.255"), PORT));
            long end = System.currentTimeMillis() + patience, left;
            while ((left = end - System.currentTimeMillis()) > 0 && found.length() < 8) {
                socket.setSoTimeout((int) left);
                DatagramPacket answer = new DatagramPacket(new byte[4096], 4096);
                socket.receive(answer);
                add(new String(answer.getData(), 0, answer.getLength(), "UTF-8"), seen, found);
            }
        } catch (IOException silence) {
            // personne d'autre ne répond, ou pas de réseau
        } finally {
            if (socket != null) socket.close();
        }
        JSONObject result = new JSONObject();
        try {
            result.put("serveurs", found);
        } catch (JSONException impossible) {
            // jamais avec une liste
        }
        return result;
    }

    private static void add(String text, Set<String> seen, JSONArray found) {
        try {
            JSONObject given = new JSONObject(text);
            String address = given.optString("Address").replaceAll("/+$", "");
            if (!address.matches("(?i)https?://.+") || !seen.add(given.optString("Id", address))) return;
            found.put(new JSONObject().put("nom", given.optString("Name", "Jellyfin")).put("adresse", address));
        } catch (JSONException stranger) {
            // ce n'est pas une réponse de Jellyfin
        }
    }
}
