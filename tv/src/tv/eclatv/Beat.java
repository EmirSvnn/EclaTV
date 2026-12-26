package tv.eclatv;

/** Le rythme d'une vidéo, et le mode de la télé qui lui va : 24 images sur 60 Hz saccadent, sur 24 Hz non. */
class Beat {
    private static final float[] KNOWN = {24000 / 1001f, 24, 25, 30000 / 1001f, 30, 48, 50, 60000 / 1001f, 60};

    private final long[] seen = new long[60];
    private int count;

    /** Le rythme connu le plus proche, ou 0 s'il ne ressemble à rien. */
    static float snap(double fps) {
        float best = 0;
        for (float known : KNOWN) if (Math.abs(known - fps) < Math.abs(best - fps)) best = known;
        return Math.abs(best - fps) <= best * .008 ? best : 0;
    }

    /** Ajoute l'heure d'une image, en microsecondes. Rend le rythme une fois mesuré, 0 en attendant. */
    float add(long time) {
        if (count > 0 && (time <= seen[count - 1] || time - seen[count - 1] > 150000)) count = 0;      // saut ou trou : on recommence
        seen[count++] = time;
        if (count < seen.length) return 0;
        count = 0;
        return snap((seen.length - 1) * 1000000.0 / (seen[seen.length - 1] - seen[0]));
    }

    private static double off(float rate, float fps) {
        double times = rate / fps, whole = Math.max(1, Math.round(times));
        return Math.abs(times - whole) / whole;
    }

    /** Position du mode à prendre, ou -1 si aucun ne va mieux. « at » : le mode actuel ; seuls les modes de même taille comptent. */
    static int pick(float fps, int at, float[] rates, int[] widths, int[] heights) {
        if (fps <= 0 || at < 0 || off(rates[at], fps) < .0015) return at;
        int best = -1;
        double least = .0015;
        for (int i = 0; i < rates.length; i++) {
            if (widths[i] != widths[at] || heights[i] != heights[at]) continue;
            double score = off(rates[i], fps) + (fps > 24.5 && rates[i] < 47 ? .0002 : 0) + rates[i] * 1e-7;      // 25 images : 50 Hz plutôt que 25
            if (score < least) {
                least = score;
                best = i;
            }
        }
        return best;
    }
}
