package tv.eclatv;

import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.database.sqlite.SQLiteStatement;
import android.net.Uri;
import android.util.Xml;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;
import org.xmlpull.v1.XmlPullParser;
import org.xmlpull.v1.XmlPullParserException;

import java.io.BufferedInputStream;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.util.ArrayList;
import java.util.Calendar;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TimeZone;
import java.util.regex.Pattern;
import java.util.zip.GZIPInputStream;

/**
 * Le guide des programmes, gardé sur la télé : un fichier par source.
 * Le nouveau guide se prépare dans un fichier à part, puis prend la place de l'ancien : l'écran n'attend jamais.
 */
class Guide {
    private static final long PAST = 4 * 86400, FUTURE = 4 * 86400;
    private final MainActivity app;
    private final File folder, old;
    private final Map<String, Copy> copies = new HashMap<String, Copy>();
    private Thread update;

    Guide(MainActivity app) {
        this.app = app;
        folder = new File(app.getFilesDir(), "guides");
        folder.mkdirs();
        old = app.getDatabasePath("guide.db");      // jusqu'à la 1.0.8 : un seul fichier pour tout
        File[] left = folder.listFiles();
        if (left != null) for (File f : left) if (f.getName().contains(".neuf")) f.delete();       // coupé en route
    }

    /** Un guide terminé, qu'on ne fait plus que lire. Chaque sorte de question a son accès : une longue recherche ne retient pas l'écran. */
    private static class Copy {
        final File file;
        private final Map<String, SQLiteDatabase> doors = new HashMap<String, SQLiteDatabase>();
        private int readers;
        private boolean finished;

        Copy(File file) { this.file = file; }

        synchronized SQLiteDatabase enter(String what) {
            SQLiteDatabase db = doors.get(what);
            if (db == null) doors.put(what, db = SQLiteDatabase.openDatabase(file.getPath(), null, SQLiteDatabase.OPEN_READWRITE | SQLiteDatabase.NO_LOCALIZED_COLLATORS));
            readers++;
            return db;
        }

        synchronized void leave() {
            readers--;
            if (finished && readers == 0) close();
        }

        /** Remplacé : il s'efface quand la dernière lecture est finie. */
        synchronized void finish() {
            finished = true;
            if (readers == 0) close();
        }

        private void close() {
            for (SQLiteDatabase db : doors.values()) db.close();
            doors.clear();
            SQLiteDatabase.deleteDatabase(file);
        }
    }

    private static String stem(String source) { return source.replaceAll("[^A-Za-z0-9_-]", "_") + "."; }

    /** Le guide d'une source, déjà ouvert à la lecture ; null s'il n'y en a pas. Finir par leave(). */
    private SQLiteDatabase enter(String source, String what, Copy[] taken) {
        synchronized (copies) {
            Copy copy = copies.get(source);
            if (copy == null) {
                File best = null;
                File[] all = folder.listFiles();
                if (all != null) for (File f : all)
                    if (f.getName().startsWith(stem(source)) && f.getName().endsWith(".db") && (best == null || f.getName().compareTo(best.getName()) > 0)) best = f;
                if (all != null && best != null) for (File f : all)
                    if (f != best && f.getName().startsWith(stem(source)) && f.getName().endsWith(".db")) SQLiteDatabase.deleteDatabase(f);
                if (best == null && old.exists()) best = old;
                if (best == null) return null;
                if (best == old) {                                             // partagé entre les sources : une seule ouverture
                    copy = copies.get("");
                    if (copy == null) copies.put("", copy = new Copy(old));
                } else copies.put(source, copy = new Copy(best));
            }
            taken[0] = copy;
            return copy.enter(what);
        }
    }

    private void replace(String source, File fresh) throws IOException {
        Copy before;
        synchronized (copies) {
            File last = new File(folder, stem(source) + System.currentTimeMillis() + ".db");
            if (!fresh.renameTo(last)) throw new IOException();
            before = copies.put(source, new Copy(last));
        }
        if (before != null) before.finish();
        else {                                                                 // celui d'une autre ouverture de l'appli, jamais lu cette fois
            File[] all = folder.listFiles();
            synchronized (copies) {
                if (all != null) for (File f : all)
                    if (f.getName().startsWith(stem(source)) && f.getName().endsWith(".db") && !f.equals(copies.get(source).file)) SQLiteDatabase.deleteDatabase(f);
            }
        }
        if (old.exists() && System.currentTimeMillis() - old.lastModified() > 5 * 86400000L) {      // ses émissions sont toutes passées
            Copy gone;
            synchronized (copies) { gone = copies.remove(""); }
            if (gone != null) gone.finish();
            else SQLiteDatabase.deleteDatabase(old);
        }
    }

    // --- Mise à jour ---
    /** « channels » : [[numéro, identifiant du guide, nom, groupe]…]. « own » et « backup » : adresses de guides XMLTV. */
    synchronized void update(final String source, final String own, final String backup, final String channels) {
        if (update != null && update.isAlive()) return;
        update = new Thread("guide") {
            @Override
            public void run() {
                String error = "";
                int total = 0;
                try {
                    total = fill(source, new JSONArray(own), new JSONArray(backup), new JSONArray(channels));
                    if (total == 0) error = "Le guide reçu ne contient aucune de tes chaînes.";
                } catch (IOException e) {
                    error = Http.explain(e);
                } catch (Exception e) {
                    error = "Le guide n'a pas pu être enregistré.";
                } catch (OutOfMemoryError e) {
                    error = "Le guide est trop gros pour cette télé.";
                }
                app.tell("guide", MainActivity.pack("source", source, "total", total, "erreur", error));
            }
        };
        update.setPriority(Thread.MIN_PRIORITY);
        update.start();
    }

    private int fill(String source, JSONArray own, JSONArray backup, JSONArray channels) throws IOException, JSONException {
        final Map<String, String> ids = new HashMap<String, String>();
        Map<String, List<String>> names = new HashMap<String, List<String>>(), simples = new HashMap<String, List<String>>();
        for (int i = 0; i < channels.length(); i++) {
            JSONArray c = channels.getJSONArray(i);
            String epg = c.getString(1).toLowerCase(java.util.Locale.ROOT);
            if (!epg.isEmpty()) ids.put(epg, epg);
            add(names, Names.fold(c.getString(2)), c.getString(0));
            add(simples, Names.simple(c.getString(2)), c.getString(0));
        }
        File fresh = new File(folder, stem(source) + "neuf");
        SQLiteDatabase.deleteDatabase(fresh);
        SQLiteDatabase db = SQLiteDatabase.openDatabase(fresh.getPath(), null, SQLiteDatabase.CREATE_IF_NECESSARY | SQLiteDatabase.NO_LOCALIZED_COLLATORS);
        IOException problem = null;
        boolean done = false;
        db.beginTransaction();
        try {
            db.execSQL("CREATE TABLE chaines(source TEXT, id TEXT, epg TEXT, nom TEXT)");
            db.execSQL("CREATE TABLE emissions(source TEXT, epg TEXT, debut INTEGER, fin INTEGER, titre TEXT, texte TEXT)");
            SQLiteStatement insert = db.compileStatement("INSERT INTO emissions VALUES(?,?,?,?,?,?)");
            Set<String> filled = new HashSet<String>();                       // identifiants qui ont des émissions
            Map<String, String> byName = new HashMap<String, String>();       // nom → identifiant
            int total = 0;
            for (int i = 0; i < own.length(); i++) {
                try {
                    total += read(own.getString(i), source, "", ids, names, false, byName, filled, insert);
                } catch (IOException e) {
                    problem = e;
                }
            }
            Map<String, String> chosen = new HashMap<String, String>();       // chaîne → identifiant
            for (int i = 0; i < channels.length(); i++) {
                JSONArray c = channels.getJSONArray(i);
                String epg = c.getString(1).toLowerCase(java.util.Locale.ROOT), named = byName.get(Names.fold(c.getString(2)));
                if (filled.contains(epg)) chosen.put(c.getString(0), epg);
                else if (named != null && filled.contains(named)) chosen.put(c.getString(0), named);
            }
            // Les guides de secours ne servent qu'aux chaînes restées vides.
            for (int g = 0; g < backup.length(); g++) {
                Map<String, List<String>> missing = new HashMap<String, List<String>>();
                for (Map.Entry<String, List<String>> e : simples.entrySet())
                    for (String id : e.getValue())
                        if (!chosen.containsKey(id) && !e.getKey().isEmpty()) add(missing, e.getKey(), id);
                if (missing.isEmpty()) break;
                Map<String, String> found = new HashMap<String, String>();
                Set<String> full = new HashSet<String>();
                try {
                    total += read(backup.getString(g), source, "+" + g + ":", new HashMap<String, String>(), missing, true, found, full, insert);
                } catch (IOException absent) {
                    continue;                                                  // un guide de secours absent n'est pas une panne
                }
                for (Map.Entry<String, String> e : found.entrySet())
                    if (full.contains(e.getValue())) for (String id : missing.get(e.getKey())) chosen.put(id, e.getValue());
            }
            if (total == 0) {
                if (problem != null) throw problem;
                return 0;                                                      // l'ancien guide reste
            }
            SQLiteStatement channel = db.compileStatement("INSERT INTO chaines VALUES(?,?,?,?)");
            for (int i = 0; i < channels.length(); i++) {
                JSONArray c = channels.getJSONArray(i);
                String epg = chosen.get(c.getString(0));
                if (epg == null) continue;
                channel.bindString(1, source);
                channel.bindString(2, c.getString(0));
                channel.bindString(3, epg);
                channel.bindString(4, Names.fold(c.getString(2) + " " + c.getString(3)));
                channel.executeInsert();
            }
            db.execSQL("CREATE INDEX par_chaine ON emissions(source, epg, debut)");
            db.execSQL("CREATE INDEX par_heure ON emissions(source, debut)");
            db.execSQL("CREATE INDEX par_id ON chaines(source, id)");
            db.setTransactionSuccessful();
            done = true;
            return total;
        } finally {
            try {
                db.endTransaction();
            } finally {
                db.close();
            }
            if (done) replace(source, fresh);
            else SQLiteDatabase.deleteDatabase(fresh);
        }
    }

    private static void add(Map<String, List<String>> map, String key, String value) {
        List<String> own = map.get(key);
        if (own == null) map.put(key, own = new ArrayList<String>());
        own.add(value);
    }

    private int read(String address, String source, String prefix, Map<String, String> ids, Map<String, List<String>> names, boolean simple,
                     Map<String, String> byName, Set<String> filled, SQLiteStatement insert) throws IOException {
        HttpURLConnection link = null;
        InputStream in = null;
        int total = 0;
        try {
            link = Http.open(address, null, null, 0);
            in = new BufferedInputStream(link.getInputStream(), 1 << 16);
            in.mark(4);
            int a = in.read(), b = in.read();
            in.reset();
            if (a == 0x1f && b == 0x8b) in = new BufferedInputStream(new GZIPInputStream(in, 1 << 16), 1 << 16);
            XmlPullParser xml = Xml.newPullParser();
            xml.setInput(in, null);
            Set<String> wanted = new HashSet<String>(ids.keySet());
            long now = System.currentTimeMillis() / 1000;
            String ident = "", title = "", text = "";
            long start = 0, stop = 0;
            boolean mine = false;
            for (int event = xml.next(); event != XmlPullParser.END_DOCUMENT; event = xml.next()) {
                String tag = xml.getName();
                if (event == XmlPullParser.START_TAG) {
                    if (tag.equals("channel")) ident = low(xml.getAttributeValue(null, "id"));
                    else if (tag.equals("display-name") && !ident.isEmpty()) {
                        String raw = xml.nextText(), name = simple ? Names.simple(raw) : Names.fold(raw);
                        if (names.containsKey(name) && !byName.containsKey(name)) {
                            byName.put(name, prefix + ident);
                            wanted.add(ident);
                        }
                    } else if (tag.equals("programme")) {
                        ident = low(xml.getAttributeValue(null, "channel"));
                        mine = wanted.contains(ident);
                        title = text = "";
                        if (mine) {
                            start = time(xml.getAttributeValue(null, "start"));
                            stop = time(xml.getAttributeValue(null, "stop"));
                            if (stop == 0) stop = start + 3600;
                            mine = start > 0 && stop > start && stop > now - PAST && start < now + FUTURE;
                        }
                    } else if (mine && tag.equals("title") && title.isEmpty()) title = xml.nextText().trim();
                    else if (mine && (tag.equals("desc") || tag.equals("sub-title"))) text = (text + "\n" + xml.nextText().trim()).trim();
                } else if (event == XmlPullParser.END_TAG && tag.equals("programme") && mine) {
                    insert.bindString(1, source);
                    insert.bindString(2, prefix + ident);
                    insert.bindLong(3, start);
                    insert.bindLong(4, stop);
                    insert.bindString(5, title.isEmpty() ? "Sans titre" : title);
                    insert.bindString(6, text.length() > 600 ? text.substring(0, 600) : text);
                    insert.executeInsert();
                    filled.add(prefix + ident);
                    total++;
                    mine = false;
                }
            }
        } catch (XmlPullParserException broken) {
            if (total == 0) throw new IOException("xml");                      // coupé en route : ce qui a été lu reste utile
        } finally {
            Http.close(in, link);
        }
        return total;
    }

    private static String low(String text) { return text == null ? "" : text.toLowerCase(java.util.Locale.ROOT); }

    /** « 20261224213000 +0100 » → secondes depuis 1970. */
    static long time(String value) {
        if (value == null || value.length() < 12) return 0;
        try {
            Calendar c = Calendar.getInstance(TimeZone.getTimeZone("UTC"));
            c.clear();
            c.set(Integer.parseInt(value.substring(0, 4)), Integer.parseInt(value.substring(4, 6)) - 1, Integer.parseInt(value.substring(6, 8)),
                    Integer.parseInt(value.substring(8, 10)), Integer.parseInt(value.substring(10, 12)));
            long moment = c.getTimeInMillis() / 1000;
            int space = value.indexOf(' ');
            if (space > 0 && value.length() >= space + 6) {
                String zone = value.substring(space + 1).trim();
                int shift = Integer.parseInt(zone.substring(1, 3)) * 3600 + Integer.parseInt(zone.substring(3, 5)) * 60;
                moment -= zone.charAt(0) == '-' ? -shift : shift;
            }
            return moment;
        } catch (RuntimeException broken) {
            return 0;
        }
    }

    // --- Questions de l'interface ---
    String ask(Uri url) throws JSONException {
        String what = url.getLastPathSegment(), source = url.getQueryParameter("s");
        Copy[] taken = new Copy[1];
        SQLiteDatabase db = enter(source, what, taken);
        if (db == null) return what.equals("cherche") ? "{\"lignes\":[],\"chaines\":{}}" : "{}";
        try {
            return answer(db, what, source, url);
        } finally {
            taken[0].leave();
        }
    }

    private static String answer(SQLiteDatabase db, String what, String source, Uri url) throws JSONException {
        long from = number(url, "a"), to = number(url, "b");
        if (what.equals("maintenant")) {                // chaque chaîne : [début, fin, titre]
            JSONObject found = new JSONObject();
            Cursor c = db.rawQuery("SELECT c.id, e.debut, e.fin, e.titre FROM emissions e JOIN chaines c ON c.source=e.source AND c.epg=e.epg "
                    + "WHERE e.source=? AND e.debut>? AND e.debut<=? AND e.fin>?", new String[]{source, "" + (from - 43200), "" + from, "" + from});
            try {
                while (c.moveToNext()) found.put(c.getString(0), new JSONArray().put(c.getLong(1)).put(c.getLong(2)).put(c.getString(3)));
            } finally {
                c.close();
            }
            return found.toString();
        }
        if (what.equals("chaines")) {                    // programmes de quelques chaînes
            JSONObject found = new JSONObject();
            for (String id : url.getQueryParameter("c").split(",")) {
                JSONArray rows = new JSONArray();
                Cursor c = db.rawQuery("SELECT DISTINCT e.debut, e.fin, e.titre, e.texte FROM chaines c JOIN emissions e ON e.source=c.source AND e.epg=c.epg "
                        + "WHERE c.source=? AND c.id=? AND e.debut<? AND e.debut>? AND e.fin>? ORDER BY e.debut LIMIT 300",
                        new String[]{source, id, "" + to, "" + (from - 43200), "" + from});
                try {
                    while (c.moveToNext())
                        rows.put(new JSONObject().put("de", c.getLong(0)).put("a", c.getLong(1)).put("nom", c.getString(2)).put("resume", c.getString(3)));
                } finally {
                    c.close();
                }
                found.put(id, rows);
            }
            return found.toString();
        }
        if (what.equals("cherche")) {                    // émissions dont le titre ou la chaîne correspond
            Pattern words = Pattern.compile(url.getQueryParameter("mots")), channel = url.getQueryParameter("chaine") == null ? null : Pattern.compile(url.getQueryParameter("chaine"));
            Map<String, List<String>> ids = new HashMap<String, List<String>>();
            Set<String> sporty = new HashSet<String>();
            Cursor c = db.rawQuery("SELECT id, epg, nom FROM chaines WHERE source=?", new String[]{source});
            try {
                while (c.moveToNext()) {
                    add(ids, c.getString(1), c.getString(0));
                    if (channel != null && channel.matcher(c.getString(2)).find()) sporty.add(c.getString(1));
                }
            } finally {
                c.close();
            }
            JSONArray rows = new JSONArray();
            JSONObject used = new JSONObject();
            Map<String, Boolean> known = new HashMap<String, Boolean>();        // les mêmes titres reviennent souvent
            c = db.rawQuery("SELECT epg, debut, fin, titre, substr(texte,1,400) FROM emissions WHERE source=? AND debut>? AND debut<? ORDER BY debut",
                    new String[]{source, "" + from, "" + to});
            try {
                while (c.moveToNext() && rows.length() < 12000) {
                    String epg = c.getString(0), title = c.getString(3), text = c.getString(4);
                    if (!ids.containsKey(epg)) continue;
                    if (!sporty.contains(epg)) {
                        String head = channel == null ? title : title + "\n" + text.substring(0, Math.min(160, text.length()));
                        Boolean yes = known.get(head);
                        if (yes == null) known.put(head, yes = words.matcher(Names.fold(head)).find());
                        if (!yes) continue;
                    }
                    rows.put(new JSONArray().put(epg).put(c.getLong(1)).put(c.getLong(2)).put(title).put(text).put(sporty.contains(epg)));
                    if (!used.has(epg)) used.put(epg, new JSONArray(ids.get(epg)));
                }
            } finally {
                c.close();
            }
            return new JSONObject().put("lignes", rows).put("chaines", used).toString();
        }
        return "{}";
    }

    private static long number(Uri url, String name) {
        try {
            return Long.parseLong(url.getQueryParameter(name));
        } catch (NumberFormatException absent) {
            return 0;
        }
    }

    void forget(String source) {
        Copy gone;
        synchronized (copies) {
            gone = copies.remove(source);
            File[] all = folder.listFiles();
            if (all != null) for (File f : all)
                if (f.getName().startsWith(stem(source)) && f.getName().endsWith(".db") && (gone == null || !f.equals(gone.file))) SQLiteDatabase.deleteDatabase(f);
        }
        if (gone != null) gone.finish();
        if (!old.exists()) return;
        Copy[] taken = new Copy[1];
        SQLiteDatabase db = enter(source, "oublie", taken);
        if (db == null) return;
        try {
            db.delete("emissions", "source=?", new String[]{source});
            db.delete("chaines", "source=?", new String[]{source});
        } finally {
            taken[0].leave();
        }
    }
}
