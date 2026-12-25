package android.media.audiofx;

/** Forme de la classe d'Android 9, pour compiler avec un Android plus ancien. N'entre pas dans l'APK. */
public class DynamicsProcessing {
    public static final int VARIANT_FAVOR_FREQUENCY_RESOLUTION = 0;
    public DynamicsProcessing(int priority, int session, Config config) { }
    public int setEnabled(boolean on) { return 0; }
    public void release() { }

    public static final class Config {
        public static final class Builder {
            public Builder(int variant, int channels, boolean preEq, int preBands, boolean mbc, int mbcBands, boolean postEq, int postBands, boolean limiter) { }
            public Builder setMbcAllChannelsTo(Mbc mbc) { return this; }
            public Builder setLimiterAllChannelsTo(Limiter limiter) { return this; }
            public Config build() { return null; }
        }
    }

    public static final class Mbc {
        public Mbc(boolean inUse, boolean enabled, int bands) { }
        public void setBand(int band, MbcBand value) { }
    }

    public static final class MbcBand {
        public MbcBand(boolean enabled, float cutoff, float attack, float release, float ratio, float threshold, float knee, float gate, float expander, float before, float after) { }
    }

    public static final class Limiter {
        public Limiter(boolean inUse, boolean enabled, int group, float attack, float release, float ratio, float threshold, float after) { }
    }
}
