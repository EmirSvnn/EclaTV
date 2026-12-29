package tv.eclatv;

import android.content.Context;
import android.media.AudioManager;
import android.media.MediaPlayer;
import android.net.Uri;
import android.os.Handler;
import android.os.HandlerThread;
import android.view.Gravity;
import android.view.SurfaceHolder;
import android.view.SurfaceView;
import android.view.View;
import android.widget.FrameLayout;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.IOException;
import java.util.HashMap;
import java.util.Map;

/** L’ancien lecteur : celui d’Android, gardé pour dépanner. Tout se passe dans un fil à part : fermer un flux peut prendre du temps. */
class OldPlayer implements Player, SurfaceHolder.Callback, View.OnLayoutChangeListener {
    private final MainActivity app;
    private final SurfaceView video;
    private final FrameLayout root;
    private final HandlerThread thread = new HandlerThread("lecteur");
    private final Handler work;
    private MediaPlayer media;
    private volatile int turn;              // une demande plus récente annule les précédentes
    private boolean ready, live, wantPause;
    private final Voices voices = new Voices();
    private volatile int voiceLevel;
    private volatile SurfaceHolder surface;
    private volatile int width, height;
    private volatile String shape = "adapte";

    OldPlayer(MainActivity app, SurfaceView video, FrameLayout root) {
        this.app = app;
        this.video = video;
        this.root = root;
        thread.start();
        work = new Handler(thread.getLooper());
        video.getHolder().addCallback(this);
        root.addOnLayoutChangeListener(this);
    }

    // --- Commandes ---
    public void play(final String url, final String agent, final long start, final boolean direct) {
        final int mine = ++turn;
        work.post(new Runnable() {
            @Override
            public void run() {
                release();
                if (mine != turn) return;            // déjà une autre chaîne : inutile d'ouvrir celle-ci
                live = direct;
                wantPause = false;
                open(mine, url, agent, start);
            }
        });
    }

    @Override
    public boolean blend(String url, String agent, long start, org.json.JSONArray others) { return false; }

    public void stop() {
        turn++;
        work.post(new Runnable() {
            @Override
            public void run() { release(); }
        });
    }

    /** Attend que le flux soit vraiment fermé : beaucoup d'abonnements n'acceptent qu'une connexion. */
    public void settle() {
        final java.util.concurrent.CountDownLatch over = new java.util.concurrent.CountDownLatch(1);
        work.post(new Runnable() {
            @Override
            public void run() { over.countDown(); }
        });
        try {
            over.await(4, java.util.concurrent.TimeUnit.SECONDS);
        } catch (InterruptedException ignored) {
            // on continue
        }
    }

    public void pause(final boolean on) {
        work.post(new Runnable() {
            @Override
            public void run() {
                wantPause = on;
                if (media == null || !ready) return;
                if (on) media.pause();
                else media.start();
                app.tell(on ? "pause" : "lecture", MainActivity.pack("tour", turn));
            }
        });
    }

    public void seek(final long to) {
        work.post(new Runnable() {
            @Override
            public void run() {
                if (media != null && ready) media.seekTo((int) Math.max(0, to));
            }
        });
    }

    public void track(final int number, final String kind) {
        work.post(new Runnable() {
            @Override
            public void run() {
                if (media == null || !ready) return;
                try {
                    if (number >= 0) media.selectTrack(number);
                    else for (int type : new int[]{MediaPlayer.TrackInfo.MEDIA_TRACK_TYPE_SUBTITLE, MediaPlayer.TrackInfo.MEDIA_TRACK_TYPE_TIMEDTEXT}) {
                        int now = chosen(media, type);
                        if (now >= 0) media.deselectTrack(now);
                    }
                } catch (RuntimeException refused) {
                    // ce flux n'accepte pas ce choix : il garde sa piste
                }
            }
        });
    }

    /** 0, 1 ou 2. */
    public void voices(final int level) {
        voiceLevel = level;
        work.post(new Runnable() {
            @Override
            public void run() { clearVoices(); }
        });
    }

    private void clearVoices() {
        if (media != null && ready && !voices.apply(media.getAudioSessionId(), voiceLevel)) app.tell("sansvoix", MainActivity.pack("tour", turn));
    }

    public void shape(String mode) {
        shape = mode;
        arrange();
    }

    public void close() {
        stop();
        thread.quitSafely();
    }

    // --- Intérieur ---
    @Override
    public String facts() {
        return "Lecteur d'Android  ·  " + width + " x " + height;
    }

    private void open(final int mine, String url, String agent, final long start) {
        app.tell("ouverture", MainActivity.pack("tour", mine));
        media = new MediaPlayer();
        ready = false;
        final MediaPlayer own = media;
        media.setAudioStreamType(AudioManager.STREAM_MUSIC);
        media.setScreenOnWhilePlaying(true);
        if (surface != null) media.setDisplay(surface);
        media.setOnPreparedListener(new MediaPlayer.OnPreparedListener() {
            @Override
            public void onPrepared(MediaPlayer p) {
                if (p != media) return;
                ready = true;
                if (voiceLevel > 0) clearVoices();
                if (start > 0) p.seekTo((int) start);
                AudioManager sound = (AudioManager) app.getSystemService(Context.AUDIO_SERVICE);
                sound.requestAudioFocus(null, AudioManager.STREAM_MUSIC, AudioManager.AUDIOFOCUS_GAIN);
                if (!wantPause) p.start();
                app.tell("lecture", MainActivity.pack("tour", mine, "duree", live ? 0 : Math.max(0, p.getDuration()) / 1000.0, "pistes", tracks(p)));
                work.postDelayed(new Runnable() {
                    @Override
                    public void run() {
                        JSONObject codecs = own == media ? Screen.codecs(own, mine) : null;
                        if (codecs != null) app.tell("codecs", codecs);
                    }
                }, 2000);
                work.postDelayed(new Runnable() {
                    @Override
                    public void run() {
                        if (own != media) return;
                        place(mine);
                        work.postDelayed(this, 1000);
                    }
                }, 500);
            }
        });
        media.setOnErrorListener(new MediaPlayer.OnErrorListener() {
            @Override
            public boolean onError(MediaPlayer p, int what, int extra) {
                if (p != media) return true;
                release();
                app.tell("erreur", MainActivity.pack("tour", mine, "code", what + "/" + extra));
                return true;
            }
        });
        media.setOnCompletionListener(new MediaPlayer.OnCompletionListener() {
            @Override
            public void onCompletion(MediaPlayer p) {
                if (p != media) return;
                release();
                app.tell("fin", MainActivity.pack("tour", mine));
            }
        });
        media.setOnInfoListener(new MediaPlayer.OnInfoListener() {
            @Override
            public boolean onInfo(MediaPlayer p, int what, int extra) {
                if (p != media) return false;
                if (what == MediaPlayer.MEDIA_INFO_BUFFERING_START) app.tell("attente", MainActivity.pack("tour", mine, "oui", true));
                if (what == MediaPlayer.MEDIA_INFO_BUFFERING_END || what == MediaPlayer.MEDIA_INFO_VIDEO_RENDERING_START)
                    app.tell("attente", MainActivity.pack("tour", mine, "oui", false));
                return false;
            }
        });
        media.setOnTimedTextListener(new MediaPlayer.OnTimedTextListener() {
            @Override
            public void onTimedText(MediaPlayer p, android.media.TimedText text) {
                if (p == media) app.tell("texte", MainActivity.pack("tour", mine, "texte", text == null || text.getText() == null ? "" : text.getText()));
            }
        });
        media.setOnVideoSizeChangedListener(new MediaPlayer.OnVideoSizeChangedListener() {
            @Override
            public void onVideoSizeChanged(MediaPlayer p, int w, int h) {
                width = w;
                height = h;
                arrange();
                app.tell("taille", MainActivity.pack("tour", mine, "l", w, "h", h));
            }
        });
        try {
            Map<String, String> headers = new HashMap<String, String>();
            headers.put("User-Agent", agent == null || agent.isEmpty() ? Http.AGENT : agent);
            if (url.startsWith("/")) media.setDataSource(url);          // une vidéo gardée sur la télé
            else media.setDataSource(app, Uri.parse(url), headers);
            media.prepareAsync();
        } catch (IOException error) {
            refuse(mine);
        } catch (RuntimeException error) {
            refuse(mine);
        }
    }

    private void refuse(int mine) {
        release();
        app.tell("erreur", MainActivity.pack("tour", mine, "code", "adresse"));
    }

    private void place(int mine) {
        try {
            app.tell("temps", MainActivity.pack("tour", mine, "place", media.getCurrentPosition() / 1000.0));
        } catch (IllegalStateException over) {
            // fermé entre-temps
        }
    }

    private JSONArray tracks(MediaPlayer p) {
        JSONArray found = new JSONArray();
        try {
            MediaPlayer.TrackInfo[] all = p.getTrackInfo();
            for (int i = 0; i < all.length; i++) {
                int kind = all[i].getTrackType();
                boolean sound = kind == MediaPlayer.TrackInfo.MEDIA_TRACK_TYPE_AUDIO;
                if (sound || kind == MediaPlayer.TrackInfo.MEDIA_TRACK_TYPE_SUBTITLE || kind == MediaPlayer.TrackInfo.MEDIA_TRACK_TYPE_TIMEDTEXT)
                    found.put(MainActivity.pack("numero", i, "genre", sound ? "son" : "texte", "langue", all[i].getLanguage(),
                            "choisie", chosen(p, kind) == i));
            }
        } catch (RuntimeException unknown) {
            return found;                       // certains flux ne disent rien de leurs pistes
        }
        return found;
    }

    private static int chosen(MediaPlayer p, int kind) {
        try {
            return p.getSelectedTrack(kind);
        } catch (RuntimeException unknown) {
            return -1;
        }
    }

    private void release() {
        if (media == null) return;
        voices.release();
        MediaPlayer old = media;
        media = null;
        ready = false;
        try {
            old.setDisplay(null);
            old.reset();
        } catch (RuntimeException ignored) {
            // déjà en erreur
        }
        old.release();
        width = height = 0;
    }

    /** Taille de l'image selon le format choisi. */
    @Override
    public void arrange() {
        app.runOnUiThread(new Runnable() {
            @Override
            public void run() {
                float[] frame = app.frame;
                int w = Math.round(root.getWidth() * frame[2]), h = Math.round(root.getHeight() * frame[3]), vw = width, vh = height;
                String shape = frame[2] < 1 ? "adapte" : OldPlayer.this.shape;
                if (w == 0 || vw == 0 || vh == 0) return;
                float scale = shape.equals("rempli") ? Math.max((float) w / vw, (float) h / vh) : Math.min((float) w / vw, (float) h / vh);
                int nw = shape.equals("etire") ? w : Math.round(vw * scale), nh = shape.equals("etire") ? h : Math.round(vh * scale);
                FrameLayout.LayoutParams now = (FrameLayout.LayoutParams) video.getLayoutParams();
                FrameLayout.LayoutParams next = app.placed(root, nw, nh);
                if (now.width == nw && now.height == nh && now.gravity == next.gravity && now.leftMargin == next.leftMargin && now.topMargin == next.topMargin) return;
                video.setLayoutParams(next);
            }
        });
    }

    @Override
    public void onLayoutChange(View v, int l, int t, int r, int b, int ol, int ot, int or, int ob) {
        if (r - l != or - ol || b - t != ob - ot) arrange();
    }

    @Override
    public void surfaceCreated(SurfaceHolder holder) {
        surface = holder;
        work.post(new Runnable() {
            @Override
            public void run() {
                if (media != null && surface != null) media.setDisplay(surface);
            }
        });
    }

    @Override
    public void surfaceChanged(SurfaceHolder holder, int format, int w, int h) { }

    @Override
    public void surfaceDestroyed(SurfaceHolder holder) {
        surface = null;
        work.post(new Runnable() {
            @Override
            public void run() {
                if (media != null && surface == null) media.setDisplay(null);
            }
        });
    }
}
