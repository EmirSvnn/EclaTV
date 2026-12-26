package tv.eclatv;

import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.SurfaceView;
import android.view.View;
import android.widget.FrameLayout;

import androidx.media3.common.C;
import androidx.media3.common.PlaybackException;
import androidx.media3.common.VideoSize;
import androidx.media3.datasource.HttpDataSource;
import androidx.media3.exoplayer.DefaultLoadControl;
import androidx.media3.exoplayer.DefaultRenderersFactory;
import androidx.media3.exoplayer.ExoPlayer;

/** Multi-écran : jusqu'à quatre chaînes, une seule avec le son. L'interface choisit les places. Tout se passe sur le fil principal. */
class Mosaic {
    private final MainActivity app;
    private final FrameLayout wall;
    private final View single;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final Tile[] tiles = new Tile[4];
    private int loud = -1;

    Mosaic(MainActivity app, FrameLayout root, View single) {
        this.app = app;
        this.single = single;
        wall = new FrameLayout(app);
        wall.setBackgroundColor(0xff000000);
        wall.setVisibility(View.GONE);
        root.addView(wall, new FrameLayout.LayoutParams(-1, -1));
    }

    void play(final int at, final String url, final String agent, final int turn) {
        main.post(new Runnable() {
            @Override
            public void run() {
                wall.setVisibility(View.VISIBLE);
                single.setVisibility(View.INVISIBLE);
                if (tiles[at] == null) tiles[at] = new Tile(at);
                tiles[at].open(url, agent, turn);
            }
        });
    }

    /** Place d'une case, en parts de l'écran. */
    void put(final int at, final double x, final double y, final double w, final double h) {
        main.post(new Runnable() {
            @Override
            public void run() {
                if (tiles[at] == null) tiles[at] = new Tile(at);
                tiles[at].put(x, y, w, h);
            }
        });
    }

    void sound(final int at) {
        main.post(new Runnable() {
            @Override
            public void run() {
                loud = at;
                for (Tile tile : tiles) if (tile != null) tile.listen();
            }
        });
    }

    void stop(final int at) {
        main.post(new Runnable() {
            @Override
            public void run() {
                if (tiles[at] != null) tiles[at].close();
                tiles[at] = null;
            }
        });
    }

    void close() {
        main.post(new Runnable() {
            @Override
            public void run() {
                for (int i = 0; i < tiles.length; i++) {
                    if (tiles[i] != null) tiles[i].close();
                    tiles[i] = null;
                }
                loud = -1;
                wall.setVisibility(View.GONE);
                single.setVisibility(View.VISIBLE);
            }
        });
    }

    private class Tile implements androidx.media3.common.Player.Listener {
        private final int at;
        private final FrameLayout box = new FrameLayout(app);
        private final SurfaceView image = new SurfaceView(app);
        private final ExoPlayer exo;
        private String url, agent;
        private int turn;
        private boolean hls;
        private float shape;

        Tile(int at) {
            this.at = at;
            box.addView(image, new FrameLayout.LayoutParams(-1, -1, Gravity.CENTER));
            wall.addView(box, new FrameLayout.LayoutParams(1, 1));
            exo = new ExoPlayer.Builder(app, new DefaultRenderersFactory(app).setEnableDecoderFallback(true).setExtensionRendererMode(DefaultRenderersFactory.EXTENSION_RENDERER_MODE_PREFER))
                    .setLoadControl(new DefaultLoadControl.Builder().setBufferDurationsMs(8000, 20000, 1000, 2500).build())
                    .setReleaseTimeoutMs(1500).build();
            exo.setTrackSelectionParameters(exo.getTrackSelectionParameters().buildUpon().setMaxVideoSize(1280, 720).setTrackTypeDisabled(C.TRACK_TYPE_TEXT, true).build());
            exo.addListener(this);
            exo.setVideoSurfaceView(image);
        }

        void open(String address, String who, int now) {
            url = address;
            agent = who == null || who.isEmpty() ? Http.AGENT : who;
            turn = now;
            hls = false;
            start();
        }

        private void start() {
            exo.stop();
            exo.clearMediaItems();
            listen();
            exo.setMediaSource(MediaPlayer3.source(app, url, agent, true, hls, null));
            exo.setPlayWhenReady(true);
            exo.prepare();
            image.setKeepScreenOn(true);
        }

        /** Le son des autres cases n'est même pas décodé : un Dolby envoyé tel quel ne sait pas se taire. */
        void listen() {
            exo.setTrackSelectionParameters(exo.getTrackSelectionParameters().buildUpon().setTrackTypeDisabled(C.TRACK_TYPE_AUDIO, loud != at).build());
        }

        void put(double x, double y, double w, double h) {
            int all = wall.getRootView().getWidth(), high = wall.getRootView().getHeight();
            FrameLayout.LayoutParams p = new FrameLayout.LayoutParams((int) Math.round(all * w), (int) Math.round(high * h));
            p.leftMargin = (int) Math.round(all * x);
            p.topMargin = (int) Math.round(high * y);
            p.gravity = Gravity.TOP | Gravity.LEFT;
            box.setLayoutParams(p);
            fit(p.width, p.height);
        }

        private void fit(int w, int h) {
            if (shape <= 0 || w < 2 || h < 2) return;
            int nw = Math.min(w, Math.round(h * shape));
            image.setLayoutParams(new FrameLayout.LayoutParams(nw, Math.min(h, Math.round(nw / shape)), Gravity.CENTER));
        }

        void close() {
            exo.removeListener(this);
            exo.release();
            wall.removeView(box);
        }

        private void say(String state, String code) { app.tell("mosaique", MainActivity.pack("i", at, "tour", turn, "etat", state, "code", code)); }

        @Override
        public void onPlaybackStateChanged(int state) {
            if (state == androidx.media3.common.Player.STATE_READY) say("lecture", "");
            else if (state == androidx.media3.common.Player.STATE_BUFFERING) say("attente", "");
            else if (state == androidx.media3.common.Player.STATE_ENDED) say("erreur", "coupure");
        }

        @Override
        public void onVideoSizeChanged(VideoSize size) {
            if (size.width == 0 || size.height == 0) return;
            shape = size.width * size.pixelWidthHeightRatio / size.height;
            fit(box.getLayoutParams().width, box.getLayoutParams().height);
        }

        @Override
        public void onPlayerError(PlaybackException error) {
            if (error.errorCode == PlaybackException.ERROR_CODE_BEHIND_LIVE_WINDOW) {
                exo.seekToDefaultPosition();
                exo.prepare();
                return;
            }
            if (error.errorCode == PlaybackException.ERROR_CODE_PARSING_CONTAINER_UNSUPPORTED && !hls) {
                hls = true;
                start();
                return;
            }
            Throwable cause = error.getCause();
            boolean full = error.errorCode == PlaybackException.ERROR_CODE_DECODER_INIT_FAILED || error.errorCode == PlaybackException.ERROR_CODE_DECODING_RESOURCES_RECLAIMED;
            say("erreur", full ? "puissance" : cause instanceof HttpDataSource.InvalidResponseCodeException ? "http " + ((HttpDataSource.InvalidResponseCodeException) cause).responseCode : error.getErrorCodeName());
        }
    }
}
