package tv.eclatv;

import android.app.Activity;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageInstaller;
import android.net.Uri;
import android.os.Build;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;

/** Télécharge la nouvelle version, la contrôle, puis la confie à Android. La télé demande toujours l'accord. */
class Updater {
    static final String FILES = "https://github.com/EmirSvnn/EclaTV/releases/download/";
    private static final String DONE = "tv.eclatv.INSTALLE";
    private final MainActivity app;
    private volatile boolean busy;
    private BroadcastReceiver ears;

    Updater(MainActivity app) { this.app = app; }

    /** Avant Android 8, le réglage est commun à toute la télé et Android le demande lui-même. */
    boolean allowed() {
        if (Build.VERSION.SDK_INT < 26) return true;
        try {
            return (Boolean) android.content.pm.PackageManager.class.getMethod("canRequestPackageInstalls").invoke(app.getPackageManager());
        } catch (Exception unknown) {
            return true;
        }
    }

    boolean askAllowed() {
        for (Intent page : new Intent[]{new Intent("android.settings.MANAGE_UNKNOWN_APP_SOURCES", Uri.parse("package:" + app.getPackageName())),
                new Intent("android.settings.MANAGE_UNKNOWN_APP_SOURCES"), new Intent("android.settings.SECURITY_SETTINGS")}) {
            try {
                app.startActivity(page);
                return true;
            } catch (RuntimeException missing) {
                // cette télé range ce réglage ailleurs
            }
        }
        return false;
    }

    void start(final String url, final String sha256) {
        if (busy || !url.startsWith(FILES) || !sha256.matches("[0-9a-f]{64}")) return;
        busy = true;
        new Thread("mise à jour") {
            @Override
            public void run() {
                String problem = "";
                File file = new File(app.getCacheDir(), "EclaTV-maj.apk");
                try {
                    fetch(url, sha256, file);
                    install(file);
                } catch (Damaged broken) {
                    problem = "Le téléchargement est abîmé. Réessaie.";
                } catch (IOException e) {
                    problem = file.getUsableSpace() < 20000000 ? "Il n'y a plus assez de place sur la télé." : Http.explain(e);
                } catch (RuntimeException refused) {
                    problem = "Cette télé a refusé l'installation.";
                } finally {
                    file.delete();
                    busy = false;
                }
                if (!problem.isEmpty()) app.tell("maj", MainActivity.pack("erreur", problem));
            }
        }.start();
    }

    static class Damaged extends IOException { }

    private void fetch(String url, String sha256, File file) throws IOException {
        InputStream in = null;
        HttpURLConnection link = null;
        OutputStream out = null;
        try {
            MessageDigest print = MessageDigest.getInstance("SHA-256");
            link = Http.open(url, null, null, 0);
            in = link.getInputStream();
            out = new FileOutputStream(file);
            byte[] block = new byte[1 << 16];
            long done = 0, all = Math.max(1, link.getContentLength()), told = 0;
            int n;
            while ((n = in.read(block)) > 0) {
                out.write(block, 0, n);
                print.update(block, 0, n);
                done += n;
                if (System.currentTimeMillis() - told > 300) {
                    told = System.currentTimeMillis();
                    app.tell("maj", MainActivity.pack("part", (int) Math.min(100, done * 100 / all)));
                }
            }
            StringBuilder found = new StringBuilder();
            for (byte b : print.digest()) found.append(String.format("%02x", b));
            if (!found.toString().equals(sha256)) throw new Damaged();
        } catch (NoSuchAlgorithmException impossible) {
            throw new Damaged();
        } finally {
            if (out != null) out.close();
            Http.close(in, link);
        }
    }

    private void install(File file) throws IOException {
        PackageInstaller installer = app.getPackageManager().getPackageInstaller();
        PackageInstaller.SessionParams wanted = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        wanted.setAppPackageName(app.getPackageName());
        int number = installer.createSession(wanted);
        PackageInstaller.Session session = installer.openSession(number);
        try {
            InputStream in = new FileInputStream(file);
            OutputStream out = session.openWrite("eclatv", 0, file.length());
            try {
                byte[] block = new byte[1 << 16];
                int n;
                while ((n = in.read(block)) > 0) out.write(block, 0, n);
                session.fsync(out);
            } finally {
                out.close();
                in.close();
            }
            listen();
            app.tell("maj", MainActivity.pack("pret", true));
            Intent back = new Intent(DONE).setPackage(app.getPackageName());
            session.commit(PendingIntent.getBroadcast(app, number, back, PendingIntent.FLAG_UPDATE_CURRENT).getIntentSender());
        } catch (IOException broken) {
            session.abandon();
            throw broken;
        } finally {
            session.close();
        }
    }

    private synchronized void listen() {
        if (ears != null) return;
        ears = new BroadcastReceiver() {
            @Override
            public void onReceive(Context context, Intent said) {
                int state = said.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
                if (state == PackageInstaller.STATUS_PENDING_USER_ACTION) {
                    Intent ask = said.getParcelableExtra(Intent.EXTRA_INTENT);
                    try {
                        if (ask != null) app.startActivity(ask);
                    } catch (RuntimeException missing) {
                        app.tell("maj", MainActivity.pack("erreur", "Cette télé a refusé l'installation."));
                    }
                } else if (state == PackageInstaller.STATUS_FAILURE_ABORTED) app.tell("maj", MainActivity.pack("annule", true));
                else if (state != PackageInstaller.STATUS_SUCCESS)
                    app.tell("maj", MainActivity.pack("erreur", state == PackageInstaller.STATUS_FAILURE_CONFLICT || state == PackageInstaller.STATUS_FAILURE_INCOMPATIBLE
                            ? "Cette version ne peut pas remplacer la tienne." : state == PackageInstaller.STATUS_FAILURE_STORAGE
                            ? "Il n'y a plus assez de place sur la télé." : "Cette télé a refusé l'installation."));
            }
        };
        app.registerReceiver(ears, new IntentFilter(DONE), null, null);
    }

    void close() {
        if (ears != null) app.unregisterReceiver(ears);
        ears = null;
    }
}
