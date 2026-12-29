package tv.eclatv;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RectF;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.SurfaceView;
import android.view.View;
import android.widget.FrameLayout;

import androidx.media3.common.AudioAttributes;
import androidx.media3.common.C;
import androidx.media3.common.Format;
import androidx.media3.common.MediaItem;
import androidx.media3.common.PlaybackException;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.common.Tracks;
import androidx.media3.common.VideoSize;
import androidx.media3.common.text.Cue;
import androidx.media3.common.text.CueGroup;
import androidx.media3.common.util.Util;
import androidx.media3.datasource.DataSource;
import androidx.media3.datasource.DataSpec;
import androidx.media3.datasource.DefaultDataSource;
import androidx.media3.datasource.DefaultHttpDataSource;
import androidx.media3.datasource.HttpDataSource;
import androidx.media3.datasource.TransferListener;
import androidx.media3.exoplayer.DecoderCounters;
import androidx.media3.exoplayer.DecoderReuseEvaluation;
import androidx.media3.exoplayer.DefaultLoadControl;
import androidx.media3.exoplayer.DefaultRenderersFactory;
import androidx.media3.exoplayer.ExoPlayer;
import androidx.media3.exoplayer.analytics.AnalyticsListener;
import androidx.media3.exoplayer.hls.DefaultHlsExtractorFactory;
import androidx.media3.exoplayer.hls.HlsMediaSource;
import androidx.media3.exoplayer.rtsp.RtspMediaSource;
import androidx.media3.exoplayer.source.MediaSource;
import androidx.media3.exoplayer.source.ProgressiveMediaSource;
import androidx.media3.exoplayer.upstream.DefaultLoadErrorHandlingPolicy;
import androidx.media3.extractor.DefaultExtractorsFactory;
import androidx.media3.extractor.ts.DefaultTsPayloadReaderFactory;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;

/** Media3 (ExoPlayer), et FFmpeg pour les sons que la télé ne sait pas décoder : Dolby, DTS, TrueHD… Tout se passe sur le fil principal. */
class MediaPlayer3 implements Player, androidx.media3.common.Player.Listener, AnalyticsListener, View.OnLayoutChangeListener {
    private static final int TS = DefaultTsPayloadReaderFactory.FLAG_ALLOW_NON_IDR_KEYFRAMES | DefaultTsPayloadReaderFactory.FLAG_DETECT_ACCESS_UNITS;

    private final MainActivity app;
    private final SurfaceView video;
    private final FrameLayout root;
    private final Pictures pictures;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final AtomicInteger links = new AtomicInteger();       // connexions encore ouvertes vers la source
    private final Voices voices = new Voices();
    private ExoPlayer exo;
    private volatile int turn;
    private volatile boolean ownSound;                              // le son est toujours décodé par EclaTV
    private boolean builtOwn, builtBlend, forced, told, live, hls, seen, wantPause, waiting;
    private int mine, voiceLevel;
    private long start;
    private String url, agent, shape = "adapte", imageDecoder = "", soundDecoder = "";
    private VideoSize size = VideoSize.UNKNOWN;
    private List<int[]> list = new ArrayList<int[]>();              // numéro donné à l'écran -> groupe, piste

    MediaPlayer3(MainActivity app, SurfaceView video, FrameLayout root) {
        this.app = app;
        this.video = video;
        this.root = root;
        pictures = new Pictures(app);
        root.addView(pictures, new FrameLayout.LayoutParams(-1, -1, Gravity.CENTER));
        root.addOnLayoutChangeListener(this);
    }

    void ownSound(boolean on) { ownSound = on; }

    // --- La télé au rythme de l'image ---
    private volatile int rhythm;                                    // 0 : jamais, 1 : films et séries, 2 : aussi le direct
    private int changed;                                            // mode demandé à la télé, 0 : le sien

    void rhythm(int mode) { rhythm = mode; }

    private final Runnable calm = new Runnable() {
        @Override
        public void run() { ask(0); }
    };

    private void ask(int mode) {
        if (changed == mode) return;
        changed = mode;
        android.view.WindowManager.LayoutParams now = app.getWindow().getAttributes();
        now.preferredDisplayModeId = mode;
        app.getWindow().setAttributes(now);
    }

    /** Mesure les premières images, sur le fil du lecteur. */
    private androidx.media3.exoplayer.video.VideoFrameMetadataListener meter(final int wanted) {
        return new androidx.media3.exoplayer.video.VideoFrameMetadataListener() {
            private final Beat beat = new Beat();
            private boolean done;

            @Override
            public void onVideoFrameAboutToBeRendered(long time, long release, Format format, android.media.MediaFormat media) {
                if (done) return;
                final float fps = beat.add(time);
                if (fps == 0) return;
                done = true;
                main.post(new Runnable() {
                    @Override
                    public void run() { if (wanted == mine && told) follow(fps); }
                });
            }
        };
    }

    private void follow(float fps) {
        android.view.Display screen = app.getWindowManager().getDefaultDisplay();
        android.view.Display.Mode[] modes = screen.getSupportedModes();
        float[] rates = new float[modes.length];
        int[] w = new int[modes.length], h = new int[modes.length];
        int at = -1;
        for (int i = 0; i < modes.length; i++) {
            rates[i] = modes[i].getRefreshRate();
            w[i] = modes[i].getPhysicalWidth();
            h[i] = modes[i].getPhysicalHeight();
            if (modes[i].getModeId() == screen.getMode().getModeId()) at = i;
        }
        beatNow = fps;
        int best = Beat.pick(fps, at, rates, w, h);
        if (best < 0) ask(0);
        if (best < 0 || best == at) return;
        ask(modes[best].getModeId());
        final int now = mine;                                       // la télé devient noire un instant : la vidéo l'attend
        exo.setPlayWhenReady(false);
        main.postDelayed(new Runnable() {
            @Override
            public void run() { if (exo != null && now == mine && told && !wantPause) exo.setPlayWhenReady(true); }
        }, 1800);
    }

    private float beatNow;

    // --- Commandes ---
    @Override
    public void play(String address, String who, long from, boolean direct) { play(address, who, from, direct, null); }

    @Override
    public boolean blend(String address, String who, long from, JSONArray more) {
        play(address, who, from, false, more);
        return true;
    }

    private JSONArray others;                                       // film composé : les autres versions lues en même temps

    private void play(final String address, final String who, final long from, final boolean direct, final JSONArray more) {
        final int wanted = ++turn;
        main.post(new Runnable() {
            @Override
            public void run() {
                if (wanted != turn) return;
                halt();
                url = address;
                others = more;
                agent = who == null || who.isEmpty() ? Http.AGENT : who;
                start = from;
                live = direct;
                hls = forced = wantPause = false;
                app.tell("ouverture", MainActivity.pack("tour", wanted));
                openWhenFree(wanted, 75);
            }
        });
    }

    /** L'ancienne connexion doit être fermée avant d'ouvrir la suivante. */
    private void openWhenFree(final int wanted, final int tries) {
        if (wanted != turn) return;
        if (links.get() > 0 && tries > 0) {
            main.postDelayed(new Runnable() {
                @Override
                public void run() { openWhenFree(wanted, tries - 1); }
            }, 20);
            return;
        }
        open(wanted);
    }

    @Override
    public void stop() {
        final int wanted = ++turn;
        main.post(new Runnable() {
            @Override
            public void run() { if (wanted == turn) halt(); }
        });
    }

    @Override
    public void settle() {
        if (Looper.myLooper() == Looper.getMainLooper()) return;
        final java.util.concurrent.CountDownLatch over = new java.util.concurrent.CountDownLatch(1);
        main.post(new Runnable() {
            @Override
            public void run() { over.countDown(); }
        });
        try {
            over.await(4, java.util.concurrent.TimeUnit.SECONDS);
            for (int i = 0; i < 100 && links.get() > 0; i++) Thread.sleep(20);
        } catch (InterruptedException ignored) {
            // on continue
        }
    }

    @Override
    public void pause(final boolean on) {
        main.post(new Runnable() {
            @Override
            public void run() {
                wantPause = on;
                if (exo == null || !told) return;
                exo.setPlayWhenReady(!on);
                app.tell(on ? "pause" : "lecture", MainActivity.pack("tour", mine));
            }
        });
    }

    @Override
    public void seek(final long to) {
        main.post(new Runnable() {
            @Override
            public void run() { if (exo != null && told) exo.seekTo(Math.max(0, to)); }
        });
    }

    @Override
    public void track(final int number, final String kind) {
        main.post(new Runnable() {
            @Override
            public void run() {
                if (exo == null) return;
                int type = "son".equals(kind) ? C.TRACK_TYPE_AUDIO : C.TRACK_TYPE_TEXT;
                if (number < 0) {
                    exo.setTrackSelectionParameters(exo.getTrackSelectionParameters().buildUpon().setTrackTypeDisabled(C.TRACK_TYPE_TEXT, true).build());
                    onCues(CueGroup.EMPTY_TIME_ZERO);
                    return;
                }
                if (number >= list.size()) return;
                int[] at = list.get(number);
                List<Tracks.Group> groups = exo.getCurrentTracks().getGroups();
                if (at[0] >= groups.size()) return;
                exo.setTrackSelectionParameters(exo.getTrackSelectionParameters().buildUpon().setTrackTypeDisabled(type, false)
                        .setOverrideForType(new TrackSelectionOverride(groups.get(at[0]).getMediaTrackGroup(), at[1])).build());
            }
        });
    }

    @Override
    public void voices(final int level) {
        main.post(new Runnable() {
            @Override
            public void run() {
                voiceLevel = level;
                if (exo != null && told) clearVoices();
            }
        });
    }

    private void clearVoices() {
        if (!voices.apply(exo.getAudioSessionId(), voiceLevel)) app.tell("sansvoix", MainActivity.pack("tour", mine));
    }

    @Override
    public void shape(final String mode) {
        main.post(new Runnable() {
            @Override
            public void run() {
                shape = mode;
                arrange();
            }
        });
    }

    @Override
    public void close() {
        turn++;
        root.removeOnLayoutChangeListener(this);
        drop();
    }

    // --- Intérieur ---
    private void halt() {
        main.removeCallbacks(clock);
        main.removeCallbacks(blind);
        main.removeCallbacks(calm);
        main.postDelayed(calm, 3000);                               // un changement de chaîne garde le mode en cours
        voices.release();
        if (exo != null) {
            exo.stop();
            exo.clearMediaItems();
        }
        told = seen = waiting = false;
        imageDecoder = soundDecoder = "";
        size = VideoSize.UNKNOWN;
        pictures.show(null);
        video.setKeepScreenOn(false);
    }

    private void drop() {
        main.removeCallbacks(clock);
        main.removeCallbacks(blind);
        voices.release();
        if (exo != null) exo.release();
        exo = null;
    }

    private void build(boolean own) {
        drop();
        builtOwn = own;
        builtBlend = others != null;
        DefaultRenderersFactory parts = new DefaultRenderersFactory(app).setEnableDecoderFallback(true)
                .setExtensionRendererMode(own ? DefaultRenderersFactory.EXTENSION_RENDERER_MODE_PREFER : DefaultRenderersFactory.EXTENSION_RENDERER_MODE_ON);
        exo = new ExoPlayer.Builder(app, parts)
                .setLoadControl(new DefaultLoadControl.Builder().setBufferDurationsMs(builtBlend ? 12000 : 20000, builtBlend ? 20000 : 50000, 1000, 2500).build())
                .setAudioAttributes(new AudioAttributes.Builder().setUsage(C.USAGE_MEDIA).setContentType(C.AUDIO_CONTENT_TYPE_MOVIE).build(), true)
                .setReleaseTimeoutMs(1500)
                .build();
        exo.addListener(this);
        exo.addAnalyticsListener(this);
        exo.setVideoSurfaceView(video);
    }

    private void open(int wanted) {
        mine = wanted;
        boolean own = ownSound || forced;
        if (exo == null || own != builtOwn || builtBlend != (others != null)) build(own);
        exo.setTrackSelectionParameters(exo.getTrackSelectionParameters().buildUpon().clearOverrides().setTrackTypeDisabled(C.TRACK_TYPE_TEXT, false).build());
        main.removeCallbacks(calm);
        beatNow = 0;
        if (rhythm > (live ? 1 : 0)) exo.setVideoFrameMetadataListener(meter(wanted));
        else {
            exo.setVideoFrameMetadataListener(new androidx.media3.exoplayer.video.VideoFrameMetadataListener() {
                @Override
                public void onVideoFrameAboutToBeRendered(long time, long release, Format format, android.media.MediaFormat media) { }
            });
            ask(0);
        }
        exo.setPlayWhenReady(!wantPause);
        MediaSource source = source();
        if (start > 0 && !live) exo.setMediaSource(source, start);
        else exo.setMediaSource(source);
        exo.prepare();
        video.setKeepScreenOn(true);
    }

    private MediaSource source() {
        MediaSource first = source(app, url, agent, live, hls, new Links());
        if (others == null || others.length() == 0) return first;
        java.util.Set<Integer> kept = new java.util.HashSet<Integer>(java.util.Arrays.asList(C.TRACK_TYPE_VIDEO, C.TRACK_TYPE_AUDIO, C.TRACK_TYPE_TEXT));
        MediaSource[] all = new MediaSource[others.length() + 1];
        for (int i = 0; i < others.length(); i++) {
            JSONObject one = others.optJSONObject(i);
            java.util.Set<Integer> taken = new java.util.HashSet<Integer>();
            if (one.optBoolean("son")) taken.add(C.TRACK_TYPE_AUDIO);
            if (one.optBoolean("texte")) taken.add(C.TRACK_TYPE_TEXT);
            kept.removeAll(taken);
            String who = one.optString("agent");
            all[i + 1] = new androidx.media3.exoplayer.source.FilteringMediaSource(new androidx.media3.exoplayer.source.ShiftedSource(
                    source(app, one.optString("url"), who.isEmpty() ? Http.AGENT : who, false, false, new Links()), -one.optLong("ms") * 1000), taken);
        }
        all[0] = new androidx.media3.exoplayer.source.FilteringMediaSource(first, kept);
        return new androidx.media3.exoplayer.source.MergingMediaSource(all);
    }

    static MediaSource source(Context app, String url, String agent, boolean live, boolean hls, TransferListener links) {
        Uri address = url.startsWith("/") ? Uri.fromFile(new java.io.File(url)) : Uri.parse(url);
        MediaItem item = MediaItem.fromUri(address);
        int kind = Util.inferContentType(address);
        if (kind == C.CONTENT_TYPE_RTSP) return new RtspMediaSource.Factory().createMediaSource(item);
        DataSource.Factory data = new DefaultDataSource.Factory(app, new DefaultHttpDataSource.Factory().setUserAgent(agent)
                .setAllowCrossProtocolRedirects(true).setConnectTimeoutMs(15000).setReadTimeoutMs(20000).setTransferListener(links));
        if (hls || kind == C.CONTENT_TYPE_HLS)
            return new HlsMediaSource.Factory(data).setExtractorFactory(new DefaultHlsExtractorFactory(TS, true)).createMediaSource(item);
        int flags = live ? TS : TS | DefaultTsPayloadReaderFactory.FLAG_ENABLE_HDMV_DTS_AUDIO_STREAMS;
        return new ProgressiveMediaSource.Factory(data, new DefaultExtractorsFactory().setTsExtractorFlags(flags).setConstantBitrateSeekingEnabled(true))
                .setLoadErrorHandlingPolicy(new Refusal())
                .createMediaSource(item);
    }

    private final Runnable clock = new Runnable() {
        @Override
        public void run() {
            if (exo == null || !told) return;
            app.tell("temps", MainActivity.pack("tour", mine, "place", exo.getCurrentPosition() / 1000.0));
            main.postDelayed(this, 1000);
        }
    };

    /** Du son mais pas d'image : on le dit, avec le format en cause, au lieu de laisser un écran noir. */
    private final Runnable blind = new Runnable() {
        @Override
        public void run() {
            if (exo == null || !told || seen || !exo.isPlaying()) return;
            Format image = first(C.TRACK_TYPE_VIDEO);
            if (image != null) app.tell("sansimage", MainActivity.pack("tour", mine, "format", name(image)));
        }
    };

    private Format first(int type) {
        for (Tracks.Group group : exo.getCurrentTracks().getGroups()) if (group.getType() == type) return group.getTrackFormat(0);
        return null;
    }

    @Override
    public void onPlaybackStateChanged(int state) {
        if (exo == null) return;
        if (state == androidx.media3.common.Player.STATE_READY) {
            if (!told) {
                told = true;
                long length = exo.getDuration();
                if (voiceLevel > 0) clearVoices();
                app.tell("lecture", MainActivity.pack("tour", mine, "duree", live || length == C.TIME_UNSET ? 0 : length / 1000.0, "pistes", tracks()));
                if (wantPause) app.tell("pause", MainActivity.pack("tour", mine));
                codecs();
                deaf();
                main.postDelayed(clock, 500);
                main.postDelayed(blind, 6000);
            } else if (waiting) app.tell("attente", MainActivity.pack("tour", mine, "oui", false));
            waiting = false;
        } else if (state == androidx.media3.common.Player.STATE_BUFFERING && told && !waiting) {
            waiting = true;
            app.tell("attente", MainActivity.pack("tour", mine, "oui", true));
        } else if (state == androidx.media3.common.Player.STATE_ENDED && told) {
            int over = mine;
            halt();
            app.tell("fin", MainActivity.pack("tour", over));
        }
    }

    /** Une piste son existe, mais rien ne sait la lire. */
    private void deaf() {
        Format sound = first(C.TRACK_TYPE_AUDIO);
        if (sound != null && !exo.getCurrentTracks().isTypeSelected(C.TRACK_TYPE_AUDIO)) app.tell("sansson", MainActivity.pack("tour", mine, "format", name(sound)));
    }

    /** Android retire le son à EclaTV (assistant vocal, autre application) : l'écran doit montrer la pause. */
    @Override
    public void onPlayWhenReadyChanged(boolean play, int reason) {
        if (!play && told && reason == androidx.media3.common.Player.PLAY_WHEN_READY_CHANGE_REASON_AUDIO_FOCUS_LOSS)
            app.tell("pause", MainActivity.pack("tour", mine));
    }

    @Override
    public void onPlayerError(PlaybackException error) {
        if (exo == null) return;
        int code = error.errorCode, now = mine;
        long at = told && !live ? exo.getCurrentPosition() : start;
        if (code == PlaybackException.ERROR_CODE_BEHIND_LIVE_WINDOW) {
            exo.seekToDefaultPosition();
            exo.prepare();
            return;
        }
        boolean sound = code == PlaybackException.ERROR_CODE_AUDIO_TRACK_INIT_FAILED || code == PlaybackException.ERROR_CODE_AUDIO_TRACK_WRITE_FAILED;
        if (sound && !builtOwn) {                                   // la télé annonce un son qu'elle ne sait pas lire : EclaTV le décode
            forced = true;
            again(at);
            return;
        }
        if (code == PlaybackException.ERROR_CODE_PARSING_CONTAINER_UNSUPPORTED && !hls && !url.startsWith("/")) {
            hls = true;                                             // une liste HLS dont l'adresse ne finit pas par .m3u8
            again(at);
            return;
        }
        Throwable cause = error.getCause();
        String said = cause instanceof HttpDataSource.InvalidResponseCodeException ? "http " + ((HttpDataSource.InvalidResponseCodeException) cause).responseCode : error.getErrorCodeName();
        halt();
        app.tell("erreur", MainActivity.pack("tour", now, "code", said));
    }

    private void again(long at) {
        halt();
        start = at;
        openWhenFree(turn, 75);
    }

    @Override
    public void onTracksChanged(Tracks tracks) {
        if (told) app.tell("pistes", MainActivity.pack("tour", mine, "pistes", tracks()));
    }

    private JSONArray tracks() {
        JSONArray found = new JSONArray();
        List<int[]> fresh = new ArrayList<int[]>();
        List<Tracks.Group> groups = exo.getCurrentTracks().getGroups();
        for (int g = 0; g < groups.size(); g++) {
            Tracks.Group group = groups.get(g);
            boolean sound = group.getType() == C.TRACK_TYPE_AUDIO;
            if (!sound && group.getType() != C.TRACK_TYPE_TEXT) continue;
            for (int i = 0; i < group.length; i++) {
                Format format = group.getTrackFormat(i);
                if (!sound && !group.isTrackSupported(i)) continue;
                found.put(MainActivity.pack("numero", fresh.size(), "genre", sound ? "son" : "texte", "langue", format.language == null ? "und" : format.language,
                        "choisie", group.isTrackSelected(i)));
                fresh.add(new int[]{g, i});
            }
        }
        list = fresh;
        return found;
    }

    @Override
    public void onVideoSizeChanged(VideoSize now) {
        if (now.width == 0 || now.height == 0) return;
        size = now;
        arrange();
        app.tell("taille", MainActivity.pack("tour", mine, "l", now.width, "h", now.height));
    }

    @Override
    public void onRenderedFirstFrame() { seen = true; }

    @Override
    public void onCues(CueGroup group) {
        StringBuilder text = new StringBuilder();
        List<Cue> drawn = new ArrayList<Cue>();
        for (Cue cue : group.cues) {
            if (cue.bitmap != null) drawn.add(cue);
            else if (cue.text != null) text.append(text.length() > 0 ? "\n" : "").append(cue.text);
        }
        pictures.show(drawn);
        app.tell("texte", MainActivity.pack("tour", mine, "texte", text.toString()));
    }

    @Override
    public void onVideoDecoderInitialized(EventTime time, String decoder, long at, long spent) { imageDecoder = decoder; }

    @Override
    public void onAudioDecoderInitialized(EventTime time, String decoder, long at, long spent) { soundDecoder = decoder; }

    @Override
    public void onVideoInputFormatChanged(EventTime time, Format format, DecoderReuseEvaluation reuse) { codecs(); }

    @Override
    public void onAudioInputFormatChanged(EventTime time, Format format, DecoderReuseEvaluation reuse) { codecs(); }

    private void codecs() {
        if (exo == null || !told) return;
        Format image = exo.getVideoFormat(), sound = exo.getAudioFormat();
        app.tell("codecs", MainActivity.pack("tour", mine, "image", image == null || image.sampleMimeType == null ? "" : image.sampleMimeType,
                "son", sound == null || sound.sampleMimeType == null ? "" : sound.sampleMimeType));
    }

    private static String name(Format format) {
        String type = format.sampleMimeType == null ? "?" : format.sampleMimeType.replaceFirst("^(video|audio)/", "");
        return format.codecs == null ? type : type + " " + format.codecs;
    }

    @Override
    public String facts() {
        final String[] said = {""};
        final java.util.concurrent.CountDownLatch over = new java.util.concurrent.CountDownLatch(1);
        main.post(new Runnable() {
            @Override
            public void run() {
                try {
                    if (exo != null) said[0] = describe();
                } finally {
                    over.countDown();
                }
            }
        });
        try {
            over.await(2, java.util.concurrent.TimeUnit.SECONDS);
        } catch (InterruptedException ignored) {
            // on rend ce qu'on a
        }
        return said[0];
    }

    private String describe() {
        Format image = first(C.TRACK_TYPE_VIDEO), sound = exo.getAudioFormat() != null ? exo.getAudioFormat() : first(C.TRACK_TYPE_AUDIO);
        if (exo.getVideoFormat() != null) image = exo.getVideoFormat();
        StringBuilder all = new StringBuilder("Media3");
        if (image != null) all.append("\nImage : ").append(name(image)).append("  ").append(size.width).append("x").append(size.height)
                .append(image.frameRate > 0 ? "  " + Math.round(image.frameRate) + " i/s" : "")
                .append(image.colorInfo == null ? "" : "  couleurs " + image.colorInfo.colorSpace + "/" + image.colorInfo.colorTransfer + "/" + image.colorInfo.colorRange)
                .append("  par ").append(imageDecoder.isEmpty() ? "aucun décodeur" : imageDecoder).append(seen ? "" : "  (rien d'affiché)");
        if (sound != null) all.append("\nSon : ").append(name(sound)).append("  ").append(Math.max(0, sound.channelCount)).append(" voies  par ")
                .append(soundDecoder.isEmpty() ? exo.getCurrentTracks().isTypeSelected(C.TRACK_TYPE_AUDIO) ? "la télé (son envoyé tel quel)" : "aucun décodeur" : soundDecoder);
        if (beatNow > 0) all.append("\nRythme : ").append(Math.round(beatNow * 1000) / 1000f).append(" i/s, télé à ").append(Math.round(app.getWindowManager().getDefaultDisplay().getMode().getRefreshRate() * 100) / 100f).append(" Hz");
        DecoderCounters count = exo.getVideoDecoderCounters();
        if (count != null) all.append("\nImages perdues : ").append(count.droppedBufferCount);
        return all.toString();
    }

    /** Taille de l'image selon le format choisi. */
    @Override
    public void arrange() {
        final float[] frame = app.frame;
        int w = Math.round(root.getWidth() * frame[2]), h = Math.round(root.getHeight() * frame[3]);
        String shape = frame[2] < 1 ? "adapte" : this.shape;
        float vw = size.width * size.pixelWidthHeightRatio, vh = size.height;
        if (w == 0 || vw <= 0 || vh == 0) return;
        float scale = shape.equals("rempli") ? Math.max(w / vw, h / vh) : Math.min(w / vw, h / vh);
        int nw = shape.equals("etire") ? w : Math.round(vw * scale), nh = shape.equals("etire") ? h : Math.round(vh * scale);
        FrameLayout.LayoutParams now = (FrameLayout.LayoutParams) video.getLayoutParams();
        FrameLayout.LayoutParams next = app.placed(root, nw, nh);
        if (now.width == nw && now.height == nh && now.gravity == next.gravity && now.leftMargin == next.leftMargin && now.topMargin == next.topMargin) return;
        video.setLayoutParams(next);
        pictures.setLayoutParams(new FrameLayout.LayoutParams(next));
    }

    @Override
    public void onLayoutChange(View v, int l, int t, int r, int b, int ol, int ot, int or, int ob) {
        if (r - l != or - ol || b - t != ob - ot) main.post(new Runnable() {
            @Override
            public void run() { arrange(); }
        });
    }

    /** Un refus du serveur (403, 404…) est définitif : inutile d'insister quinze secondes. Une coupure, elle, est retentée. */
    private static class Refusal extends DefaultLoadErrorHandlingPolicy {
        @Override
        public long getRetryDelayMsFor(LoadErrorInfo info) {
            return info.exception instanceof HttpDataSource.InvalidResponseCodeException ? C.TIME_UNSET : super.getRetryDelayMsFor(info);
        }
    }

    /** Compte les connexions ouvertes. */
    private class Links implements TransferListener {
        @Override
        public void onTransferInitializing(DataSource source, DataSpec what, boolean network) { }

        @Override
        public void onTransferStart(DataSource source, DataSpec what, boolean network) { links.incrementAndGet(); }

        @Override
        public void onBytesTransferred(DataSource source, DataSpec what, boolean network, int size) { }

        @Override
        public void onTransferEnd(DataSource source, DataSpec what, boolean network) { links.decrementAndGet(); }
    }

    /** Sous-titres en images (Blu-ray, DVD, TNT). */
    private static class Pictures extends View {
        private final Paint paint = new Paint(Paint.FILTER_BITMAP_FLAG);
        private List<Cue> cues;

        Pictures(Context context) { super(context); }

        void show(List<Cue> now) {
            boolean none = now == null || now.isEmpty();
            if (none && cues == null) return;
            cues = none ? null : now;
            invalidate();
        }

        @Override
        protected void onDraw(Canvas canvas) {
            if (cues == null) return;
            for (Cue cue : cues) {
                Bitmap drawing = cue.bitmap;
                float w = getWidth() * (cue.size == Cue.DIMEN_UNSET ? 1 : cue.size);
                float h = cue.bitmapHeight == Cue.DIMEN_UNSET ? w * drawing.getHeight() / drawing.getWidth() : getHeight() * cue.bitmapHeight;
                float x = getWidth() * (cue.position == Cue.DIMEN_UNSET ? 0 : cue.position), y = getHeight() * (cue.line == Cue.DIMEN_UNSET ? .85f : cue.line);
                if (cue.positionAnchor == Cue.ANCHOR_TYPE_END) x -= w;
                else if (cue.positionAnchor == Cue.ANCHOR_TYPE_MIDDLE) x -= w / 2;
                if (cue.lineAnchor == Cue.ANCHOR_TYPE_END) y -= h;
                else if (cue.lineAnchor == Cue.ANCHOR_TYPE_MIDDLE) y -= h / 2;
                canvas.drawBitmap(drawing, null, new RectF(x, y, x + w, y + h), paint);
            }
        }
    }
}
