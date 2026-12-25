package tv.eclatv;

import org.json.JSONObject;

import java.io.BufferedInputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.io.RandomAccessFile;
import java.net.HttpURLConnection;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/** Écrit des vidéos sur la télé : enregistrements, téléchargements, et le direct mis en pause. */
class Recorder {
    static final long SPARE = 500L * 1024 * 1024, PAUSE_MOST = 3L * 1024 * 1024 * 1024;
    private final MainActivity app;
    private final Map<String, Job> jobs = new ConcurrentHashMap<String, Job>();
    private volatile Job held;                 // le direct en pause
    private Relay relay;

    Recorder(MainActivity app) { this.app = app; }

    class Job extends Thread {
        final String id, url, agent;
        final File file;
        final boolean live;
        final long until;                      // fin de l'enregistrement, en millisecondes
        volatile boolean stop;
        volatile long size, total;
        final List<long[]> marks = new ArrayList<long[]>();      // (heure, octets reçus)
        private volatile HttpURLConnection link;

        Job(String id, String url, String agent, File file, boolean live, long until) {
            super("video-" + id);
            this.id = id;
            this.url = url;
            this.agent = agent == null || agent.isEmpty() ? Http.AGENT : agent;
            this.file = file;
            this.live = live;
            this.until = until;
            setDaemon(true);
        }

        void halt() {
            stop = true;
            HttpURLConnection open = link;
            if (open != null) open.disconnect();
        }

        @Override
        public void run() {
            String error = "";
            size = live ? 0 : file.length();
            long moved = System.currentTimeMillis();
            boolean done = false;
            while (!stop && !done) {
                InputStream in = null;
                OutputStream out = null;
                try {
                    link = Http.open(url, MainActivity.pack("User-Agent", agent).toString(), null, live ? 0 : size);
                    if (!live && size > 0 && link.getResponseCode() != 206) size = 0;      // le serveur ne sait pas reprendre
                    String told0 = link.getHeaderField("Content-Length");       // un film dépasse souvent 2 Go
                    long rest = told0 == null ? 0 : Long.parseLong(told0.trim());
                    if (!live && rest > 0) total = size + rest;
                    in = new BufferedInputStream(link.getInputStream(), 1 << 16);
                    out = new FileOutputStream(file, size > 0);
                    byte[] block = new byte[1 << 16];
                    long told = 0;
                    boolean first = true;
                    int n;
                    while (!stop && (n = in.read(block)) >= 0) {
                        if (first && n > 0) {
                            if (block[0] == '<' || block[0] == '{' || block[0] == '#') throw new Unfit();
                            first = false;
                        }
                        out.write(block, 0, n);
                        long now = System.currentTimeMillis();
                        moved = now;
                        synchronized (this) {
                            if (marks.isEmpty() || now - marks.get(marks.size() - 1)[0] >= 500) marks.add(new long[]{now, size});
                            size += n;
                            notifyAll();
                        }
                        if (now - told > 1000) {
                            told = now;
                            if (file.getParentFile().getUsableSpace() < SPARE) throw new Full();
                            if (this == held && size > PAUSE_MOST) throw new Full();
                            if (this != held) app.tell("video", MainActivity.pack("id", id, "etat", "actif", "octets", size, "total", total));
                        }
                        if (live && until > 0 && now >= until) {
                            done = true;
                            break;
                        }
                    }
                    if (!live && !stop && (total <= 0 || size >= total)) done = true;
                } catch (Full e) {
                    error = "Il n'y a plus assez de place sur la télé.";
                    done = true;
                } catch (Unfit e) {
                    error = "Ce flux ne peut pas être enregistré.";
                    done = true;
                } catch (Http.Refused e) {
                    error = Http.explain(e);
                } catch (IOException e) {
                    error = Http.explain(e);
                } catch (RuntimeException e) {
                    error = Http.explain(e);
                    done = true;
                } finally {
                    Http.close(in, link);
                    link = null;
                    try {
                        if (out != null) out.close();
                    } catch (IOException ignored) {
                        // déjà signalé
                    }
                }
                if (done || stop) break;
                long now = System.currentTimeMillis();
                if (now - moved > 60000 || live && until > 0 && now >= until) break;
                try {
                    sleep(2000);
                } catch (InterruptedException e) {
                    break;
                }
            }
            jobs.remove(id);
            synchronized (this) {
                stop = true;
                notifyAll();
            }
            if (this == held) return;
            boolean good = size > 100000 && (live || total <= 0 || size >= total);
            app.tell("video", MainActivity.pack("id", id, "etat", good ? "fini" : "arrete", "octets", size, "total", total, "erreur", good && !live ? "" : error));
        }

        synchronized long at(long moment) {
            long place = 0;
            for (long[] mark : marks) {
                if (mark[0] > moment) break;
                place = mark[1];
            }
            return place;
        }

        /** Attend la suite du fichier. 0 : il n'y en aura plus. */
        synchronized int ready(long place) throws InterruptedException {
            long end = System.currentTimeMillis() + 20000;
            while (place >= size && !stop && System.currentTimeMillis() < end) wait(1000);
            return (int) Math.min(1 << 16, Math.max(0, size - place));
        }
    }

    private static class Full extends IOException { }

    private static class Unfit extends IOException { }

    /** Le dossier avec le plus de place : la mémoire de la télé ou une clé USB. */
    File folder() {
        File best = app.getFilesDir();
        for (File own : app.getExternalFilesDirs("Movies"))
            if (own != null && (own.exists() || own.mkdirs()) && own.canWrite() && own.getUsableSpace() > best.getUsableSpace()) best = own;
        return best;
    }

    String start(String id, String url, String agent, String ending, boolean live, long until, String path) {
        File file = path.isEmpty() ? new File(folder(), id.replaceAll("[^\\w-]", "") + "." + ending.replaceAll("\\W", "")) : new File(path);
        if (jobs.containsKey(id)) return file.getPath();
        Job job = new Job(id, url, agent, file, live, until);
        jobs.put(id, job);
        job.start();
        return file.getPath();
    }

    void stop(String id) {
        Job job = jobs.get(id);
        if (job != null) job.halt();
    }

    void delete(String id, String path) {
        Job job = jobs.get(id);
        if (job != null) {
            job.halt();
            try {
                job.join(3000);
            } catch (InterruptedException ignored) {
                // on efface quand même
            }
        }
        File file = new File(path);
        // Seuls nos propres fichiers peuvent être effacés.
        for (File own : app.getExternalFilesDirs("Movies")) if (own != null && own.equals(file.getParentFile())) file.delete();
        if (app.getFilesDir().equals(file.getParentFile())) file.delete();
    }

    // --- Direct en pause ---
    synchronized boolean hold(String url, String agent) {
        release();
        File folder = app.getExternalCacheDir() == null ? app.getCacheDir() : app.getExternalCacheDir();
        if (folder.getUsableSpace() < 2 * SPARE) return false;
        try {
            if (relay == null) relay = new Relay();
        } catch (IOException e) {
            return false;
        }
        held = new Job("pause", url, agent, new File(folder, "direct.ts"), true, 0);
        held.start();
        return true;
    }

    /** L'adresse locale du direct gardé, à partir de cette heure. */
    String heldAt(long moment) {
        Job job = held;
        return job == null || relay == null ? "" : "http://127.0.0.1:" + relay.server.getLocalPort() + "/" + relay.code + "/" + job.at(moment);
    }

    String heldFacts() {
        Job job = held;
        if (job == null) return "{}";
        synchronized (job) {
            JSONObject facts = MainActivity.pack("debut", job.marks.isEmpty() ? 0 : job.marks.get(0)[0], "fin",
                    job.marks.isEmpty() ? 0 : job.marks.get(job.marks.size() - 1)[0], "arrete", job.stop);
            return facts.toString();
        }
    }

    synchronized void release() {
        Job job = held;
        if (job == null) return;
        job.halt();
        try {
            job.join(2000);
        } catch (InterruptedException ignored) {
            // le fichier sera remplacé la prochaine fois
        }
        held = null;
        job.file.delete();
    }

    void close() {
        for (Job job : jobs.values()) job.halt();
        release();
        if (relay != null) relay.close();
        relay = null;
    }

    /** Redonne le direct gardé au lecteur. N'écoute que la télé elle-même. */
    private class Relay extends Thread {
        final ServerSocket server = new ServerSocket(0, 5, InetAddress.getByName("127.0.0.1"));
        final String code = Long.toHexString(new SecureRandom().nextLong());

        Relay() throws IOException {
            super("relais");
            setDaemon(true);
            start();
        }

        void close() {
            try {
                server.close();
            } catch (IOException ignored) {
                // déjà fermé
            }
        }

        @Override
        public void run() {
            while (!server.isClosed()) {
                try {
                    final Socket visitor = server.accept();
                    Thread one = new Thread("relais-lecture") {
                        @Override
                        public void run() { serve(visitor); }
                    };
                    one.setDaemon(true);
                    one.start();
                } catch (IOException closed) {
                    return;
                }
            }
        }

        private void serve(Socket visitor) {
            Job job = held;
            try {
                InputStream in = visitor.getInputStream();
                StringBuilder asked = new StringBuilder();
                int c;
                while ((c = in.read()) >= 0 && asked.indexOf("\r\n\r\n") < 0 && asked.length() < 8000) {
                    asked.append((char) c);
                    if (asked.length() > 4 && asked.substring(asked.length() - 4).equals("\r\n\r\n")) break;
                }
                String[] parts = asked.toString().split(" ")[1].split("/");
                if (job == null || parts.length < 3 || !parts[1].equals(code)) return;
                long place = Long.parseLong(parts[2]);
                OutputStream out = visitor.getOutputStream();
                out.write("HTTP/1.1 200 OK\r\nContent-Type: video/mp2t\r\nConnection: close\r\n\r\n".getBytes("UTF-8"));
                RandomAccessFile file = new RandomAccessFile(job.file, "r");
                try {
                    byte[] block = new byte[1 << 16];
                    int n;
                    while (job == held && (n = job.ready(place)) > 0) {
                        file.seek(place);
                        n = file.read(block, 0, n);
                        if (n <= 0) break;
                        out.write(block, 0, n);
                        place += n;
                    }
                } finally {
                    file.close();
                }
            } catch (IOException gone) {
                // le lecteur a changé de place
            } catch (InterruptedException stopped) {
                // fermeture
            } catch (RuntimeException broken) {
                // demande mal formée
            } finally {
                try {
                    visitor.close();
                } catch (IOException ignored) {
                    // déjà fermé
                }
            }
        }
    }
}
