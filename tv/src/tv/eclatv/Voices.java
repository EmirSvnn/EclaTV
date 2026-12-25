package tv.eclatv;

import android.media.audiofx.AudioEffect;
import android.media.audiofx.DynamicsProcessing;
import android.media.audiofx.Equalizer;
import android.media.audiofx.LoudnessEnhancer;
import android.os.Build;

/** Voix claires : les voix montent, la musique et les basses baissent. S'applique à la vidéo en cours, sans coupure. */
class Voices {
    private static final int AHEAD = 1000;
    private Object[] effects = {};

    /** Vrai si la télé a accepté le réglage. */
    boolean apply(int session, int level) {
        release();
        if (level <= 0) return true;
        try {
            effects = Build.VERSION.SDK_INT >= 28 ? Modern.make(session, level > 1) : classic(session, level > 1);
            return true;
        } catch (RuntimeException refused) {
            // certaines télés n'offrent pas cet effet : on essaie l'ancien
        }
        try {
            effects = classic(session, level > 1);
            return true;
        } catch (RuntimeException refused) {
            effects = new Object[0];
            return false;
        }
    }

    void release() {
        for (Object effect : effects) {
            try {
                if (effect instanceof AudioEffect) ((AudioEffect) effect).release();      // tous en sont, sur la télé
            } catch (RuntimeException ignored) {
                // déjà fermé avec la vidéo
            }
        }
        effects = new Object[0];
    }

    /** Classe à part : elle n'est chargée que sur Android 9 et plus. */
    private static class Modern {
        static Object[] make(int session, boolean strong) {
            float more = strong ? 1.5f : 1;
            DynamicsProcessing.Mbc bands = new DynamicsProcessing.Mbc(true, true, 3);
            // jusqu'à (Hz), attaque et retour (ms), taux, seuil (dB), genou, porte, expansion, gain avant, gain après
            bands.setBand(0, new DynamicsProcessing.MbcBand(true, 220, 10, 250, strong ? 8 : 5, -32, 6, -90, 1, 0, strong ? 0 : 3));
            bands.setBand(1, new DynamicsProcessing.MbcBand(true, 5000, 8, 250, strong ? 6 : 4, -30, 6, -90, 1, 0, 11 * more));
            bands.setBand(2, new DynamicsProcessing.MbcBand(true, 20000, 8, 250, strong ? 6 : 4, -34, 6, -90, 1, 0, 5));
            DynamicsProcessing.Config config = new DynamicsProcessing.Config.Builder(DynamicsProcessing.VARIANT_FAVOR_FREQUENCY_RESOLUTION, 2, false, 0, true, 3, false, 0, true)
                    .setMbcAllChannelsTo(bands).setLimiterAllChannelsTo(new DynamicsProcessing.Limiter(true, true, 0, 1, 60, 10, -2, 0)).build();
            DynamicsProcessing effect = new DynamicsProcessing(AHEAD, session, config);
            effect.setEnabled(true);
            return new Object[]{effect};
        }
    }

    /** Avant Android 9 : un égaliseur centré sur la voix, et un peu plus de volume. */
    private static Object[] classic(int session, boolean strong) {
        Equalizer bands = new Equalizer(AHEAD, session);
        short[] range = bands.getBandLevelRange();
        for (short i = 0; i < bands.getNumberOfBands(); i++) {
            int hertz = bands.getCenterFreq(i) / 1000, level = hertz < 250 ? -700 : hertz < 700 ? 0 : hertz < 4500 ? 600 : -100;
            if (strong) level = level * 3 / 2;
            bands.setBandLevel(i, (short) Math.max(range[0], Math.min(range[1], level)));
        }
        bands.setEnabled(true);
        LoudnessEnhancer louder = new LoudnessEnhancer(session);
        louder.setTargetGain(strong ? 600 : 300);
        louder.setEnabled(true);
        return new Object[]{bands, louder};
    }
}
