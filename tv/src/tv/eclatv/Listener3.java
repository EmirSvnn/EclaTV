package tv.eclatv;

import android.content.Context;
import android.os.Handler;
import android.os.HandlerThread;

import androidx.media3.common.AudioAttributes;
import androidx.media3.common.AuxEffectInfo;
import androidx.media3.common.C;
import androidx.media3.common.Format;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.PlaybackException;
import androidx.media3.common.PlaybackParameters;
import androidx.media3.datasource.DataSource;
import androidx.media3.datasource.DataSpec;
import androidx.media3.datasource.TransferListener;
import androidx.media3.exoplayer.DefaultLoadControl;
import androidx.media3.exoplayer.DefaultRenderersFactory;
import androidx.media3.exoplayer.ExoPlayer;
import androidx.media3.exoplayer.audio.AudioSink;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/** Écoute un passage de chaque film sans rien faire entendre, aussi vite que la connexion le permet, pour les caler. */
class Listener3 implements Align.Ear {
    interface Steps { void at(int done, int count); }

    private final Context context;
    private final String[] urls, agents;
    private final Steps steps;
    private final double[] lengths = {0, 0};
    private volatile boolean stopped;
    private volatile CountDownLatch over;

    Listener3(Context context, String[] urls, String[] agents, Steps steps) {
        this.context = context;
        this.urls = urls;
        this.agents = agents;
        this.steps = steps;
    }

    void stop() {
        stopped = true;
        CountDownLatch now = over;
        if (now != null) now.countDown();
    }

    boolean stopped() { return stopped; }

    @Override
    public void step(int done, int count) { steps.at(done, count); }

    @Override
    public double length(int which) throws Exception {
        if (lengths[which] == 0) listen(which, 0, 0);
        return lengths[which];
    }

    @Override
    public short[] listen(final int which, final double at, final double seconds) throws Exception {
        if (stopped) throw new Align.Unmatched("");
        final Basket basket = new Basket(at, seconds);
        final CountDownLatch end = over = new CountDownLatch(1);
        final java.util.concurrent.atomic.AtomicInteger links = new java.util.concurrent.atomic.AtomicInteger();
        basket.full = end;
        HandlerThread thread = new HandlerThread("calage");
        thread.start();
        final Handler handler = new Handler(thread.getLooper());
        final ExoPlayer[] made = {null};
        handler.post(new Runnable() {
            @Override
            public void run() {
                try {
                    made[0] = open(which, at, seconds, basket, end, links, handler);
                } catch (RuntimeException e) {
                    end.countDown();
                }
            }
        });
        // Tant que le son arrive, on attend ; après vingt-cinq secondes sans rien, on renonce.
        int last = -1;
        long since = System.currentTimeMillis();
        while (!end.await(500, TimeUnit.MILLISECONDS)) {
            if (basket.heard != last) {
                last = basket.heard;
                since = System.currentTimeMillis();
            }
            if (System.currentTimeMillis() - since > 25000) break;
        }
        final CountDownLatch closed = new CountDownLatch(1);
        handler.post(new Runnable() {
            @Override
            public void run() {
                try {
                    if (made[0] != null) made[0].release();
                } finally {
                    closed.countDown();
                }
            }
        });
        closed.await(6, TimeUnit.SECONDS);
        for (int i = 0; i < 100 && links.get() > 0; i++) Thread.sleep(20);
        thread.quitSafely();
        Thread.sleep(300);                                          // le temps que le serveur libère la connexion
        if (stopped) throw new Align.Unmatched("");
        return seconds > 0 && basket.heard > Align.RATE * seconds * .7 ? basket.sound() : null;
    }

    private ExoPlayer open(final int which, double at, final double seconds, final Basket basket, final CountDownLatch end,
                           final java.util.concurrent.atomic.AtomicInteger links, Handler handler) {
        DefaultRenderersFactory parts = new DefaultRenderersFactory(context) {
            @Override
            protected AudioSink buildAudioSink(Context context, boolean floats, boolean params) { return basket; }
        }.setEnableDecoderFallback(true).setExtensionRendererMode(DefaultRenderersFactory.EXTENSION_RENDERER_MODE_PREFER);
        final ExoPlayer exo = new ExoPlayer.Builder(context, parts).setLooper(handler.getLooper())
                .setLoadControl(new DefaultLoadControl.Builder().setBufferDurationsMs(8000, 15000, 500, 500).build()).build();
        exo.setTrackSelectionParameters(exo.getTrackSelectionParameters().buildUpon().setTrackTypeDisabled(C.TRACK_TYPE_VIDEO, true).setTrackTypeDisabled(C.TRACK_TYPE_TEXT, true).build());
        exo.addListener(new androidx.media3.common.Player.Listener() {
            @Override
            public void onPlaybackStateChanged(int state) {
                if (state == androidx.media3.common.Player.STATE_READY && exo.getDuration() != C.TIME_UNSET) lengths[which] = exo.getDuration() / 1000.0;
                if (state == androidx.media3.common.Player.STATE_ENDED || state == androidx.media3.common.Player.STATE_READY && seconds == 0) end.countDown();
            }

            @Override
            public void onPlayerError(PlaybackException error) { end.countDown(); }
        });
        exo.setMediaSource(MediaPlayer3.source(context, urls[which], agents[which], false, false, new TransferListener() {
            @Override
            public void onTransferInitializing(DataSource source, DataSpec what, boolean network) { }

            @Override
            public void onTransferStart(DataSource source, DataSpec what, boolean network) { links.incrementAndGet(); }

            @Override
            public void onBytesTransferred(DataSource source, DataSpec what, boolean network, int size) { }

            @Override
            public void onTransferEnd(DataSource source, DataSpec what, boolean network) { links.decrementAndGet(); }
        }), Math.round(at * 1000));
        exo.setPlayWhenReady(true);
        exo.prepare();
        return exo;
    }

    /** À la place du haut-parleur : range le son à sa place exacte, en 8 kHz mono. */
    static class Basket implements AudioSink {
        private static final long ORIGIN = 1000000000000L;          // Media3 ajoute ce nombre à ses heures
        private final double at;
        private final long[] sums;
        private final int[] counts;
        CountDownLatch full;
        volatile int heard;
        private Format format;
        private PlaybackParameters rate = PlaybackParameters.DEFAULT;
        private long place = CURRENT_POSITION_NOT_SET;
        private boolean ended;

        Basket(double at, double seconds) {
            this.at = at;
            sums = new long[(int) (seconds * Align.RATE)];
            counts = new int[sums.length];
        }

        short[] sound() {
            short[] all = new short[sums.length];
            for (int i = 0; i < all.length; i++) all[i] = counts[i] > 0 ? (short) (sums[i] / counts[i]) : 0;
            return all;
        }

        void add(ByteBuffer data, long timeUs, int channels, int hertz, boolean floats) {
            ByteBuffer from = data.order(ByteOrder.nativeOrder());
            int size = floats ? 4 : 2, frames = from.remaining() / size / channels, start = from.position();
            double first = (timeUs / 1e6 - at) * Align.RATE;
            for (int i = 0; i < frames; i++) {
                int to = (int) Math.floor(first + (double) i * Align.RATE / hertz);
                if (to < 0) continue;
                if (to >= sums.length) {
                    full.countDown();
                    break;
                }
                double sum = 0;
                for (int c = 0; c < channels; c++) {
                    int where = start + (i * channels + c) * size;
                    sum += floats ? from.getFloat(where) * 32767 : from.getShort(where);
                }
                if (counts[to]++ == 0) heard++;
                sums[to] += Math.round(sum / channels);
            }
        }

        @Override
        public boolean handleBuffer(ByteBuffer buffer, long timeUs, int units) {
            if (format != null && sums.length > 0) add(buffer, timeUs % ORIGIN, format.channelCount, format.sampleRate, format.pcmEncoding == C.ENCODING_PCM_FLOAT);
            int size = format == null ? 0 : (format.pcmEncoding == C.ENCODING_PCM_FLOAT ? 4 : 2) * format.channelCount;
            place = timeUs + (size == 0 ? 0 : buffer.remaining() / size * 1000000L / format.sampleRate);
            buffer.position(buffer.limit());
            return true;
        }

        @Override
        public int getFormatSupport(Format format) {
            return MimeTypes.AUDIO_RAW.equals(format.sampleMimeType) && (format.pcmEncoding == C.ENCODING_PCM_16BIT || format.pcmEncoding == C.ENCODING_PCM_FLOAT)
                    ? SINK_FORMAT_SUPPORTED_DIRECTLY : SINK_FORMAT_UNSUPPORTED;
        }

        @Override
        public boolean supportsFormat(Format format) { return getFormatSupport(format) != SINK_FORMAT_UNSUPPORTED; }

        @Override
        public void configure(Format input, int size, int[] channels) { format = input; }

        @Override
        public void configure(AudioSinkConfig config) { format = config.format; }

        @Override
        public long getCurrentPositionUs(boolean sourceEnded) { return place; }

        @Override
        public void playToEndOfStream() { ended = true; }

        @Override
        public boolean isEnded() { return ended; }

        @Override
        public boolean hasPendingData() { return place != CURRENT_POSITION_NOT_SET && !ended; }

        @Override
        public void setListener(Listener listener) { }

        @Override
        public void play() { }

        @Override
        public void pause() { }

        @Override
        public void handleDiscontinuity() { }

        @Override
        public void setPlaybackParameters(PlaybackParameters now) { rate = now; }

        @Override
        public PlaybackParameters getPlaybackParameters() { return rate; }

        @Override
        public void setSkipSilenceEnabled(boolean on) { }

        @Override
        public boolean getSkipSilenceEnabled() { return false; }

        @Override
        public void setAudioAttributes(AudioAttributes attributes) { }

        @Override
        public AudioAttributes getAudioAttributes() { return AudioAttributes.DEFAULT; }

        @Override
        public void setAudioSessionId(int id) { }

        @Override
        public void setAuxEffectInfo(AuxEffectInfo info) { }

        @Override
        public long getAudioTrackBufferSizeUs() { return C.TIME_UNSET; }

        @Override
        public void enableTunnelingV21() { }

        @Override
        public void disableTunneling() { }

        @Override
        public void setVolume(float volume) { }

        @Override
        public void flush() {
            place = CURRENT_POSITION_NOT_SET;
            ended = false;
        }

        @Override
        public void reset() { flush(); }
    }
}
