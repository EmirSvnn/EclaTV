package tv.eclatv;

import java.util.ArrayList;
import java.util.List;

/**
 * Deux versions d'un même film ont la même musique et les mêmes bruits : de quoi trouver leur décalage tout seul.
 * Le même calcul que « align.py » sur Windows. Rien d'Android ici : ça s'essaie sur un ordinateur.
 */
class Align {
    static final int RATE = 8000, STEP = 80;                        // 100 mesures par seconde
    static final int SHORT = 40, MARGIN = 25;                       // secondes écoutées, et décalage cherché de chaque côté
    static final double[] PLACES = {.12, .5, .84};
    static final double SURE = 6.5, APART = .12;

    /** « vitesse », « montage », « introuvable » ou « muet ». */
    static class Unmatched extends Exception {
        Unmatched(String why) { super(why); }
    }

    /** D'où vient le son : la vraie télé, ou un essai. */
    interface Ear {
        /** 8 kHz mono, exactement à partir de « at » ; null si rien ne vient. */
        short[] listen(int which, double at, double seconds) throws Exception;

        double length(int which) throws Exception;

        void step(int done, int count);
    }

    /** Ce qui monte d'un coup dans les graves, dans les aigus et en tout : les voix y comptent peu. */
    static double[][] traces(short[] sound, int from, int to) {
        double low = 0, high = 0, a = 1 - Math.exp(-2 * Math.PI * 160 / RATE), b = 1 - Math.exp(-2 * Math.PI * 2600 / RATE);
        int n = (to - from) / STEP;
        double[][] rows = new double[3][n], found = new double[3][n];
        for (int i = 0; i < n; i++) {
            double e0 = 0, e1 = 0, e2 = 0;
            for (int k = from + i * STEP; k < from + (i + 1) * STEP; k++) {
                double x = sound[k];
                low += a * (x - low);
                high += b * (x - high);
                double y = x - high;
                e0 += low * low;
                e1 += y * y;
                e2 += x * x;
            }
            rows[0][i] = Math.log(e0 / STEP + 30);
            rows[1][i] = Math.log(e1 / STEP + 30);
            rows[2][i] = Math.log(e2 / STEP + 30);
        }
        for (int r = 0; r < 3; r++) {
            double mean = 0;
            for (int i = 5; i < n; i++) {
                double[] v = rows[r];
                found[r][i] = Math.max(0, v[i] - (v[i - 1] + v[i - 2] + v[i - 3] + v[i - 4] + v[i - 5]) / 5);
                mean += found[r][i] / n;
            }
            for (int i = 0; i < n; i++) found[r][i] -= mean;
        }
        return found;
    }

    /** Où « a » se trouve dans « b », en secondes, et à quel point c'est net. */
    static double[] match(short[] a, short[] b) {
        double[][] x = traces(a, 0, a.length), y = traces(b, 0, b.length);
        int n = x[0].length, m = y[0].length;
        if (n < 500 || m <= n) return new double[]{0, 0};
        double[] total = new double[m - n + 1], weights = {1, 1, .5};
        for (int r = 0; r < 3; r++) {
            double power = 0, heat = 0, all = 0;
            for (double v : x[r]) power += v * v;
            if (power == 0) continue;
            for (int i = 0; i < m; i++) {
                all += y[r][i] * y[r][i];
                if (i < n) heat += y[r][i] * y[r][i];
            }
            double floor = Math.max(1e-9, all * n / m * .3);        // un passage muet ne ressemble à rien
            for (int k = 0; k <= m - n; k++) {
                double sum = 0;
                for (int i = 0; i < n; i++) sum += x[r][i] * y[r][i + k];
                total[k] += weights[r] * sum / Math.sqrt(power) / Math.sqrt(Math.max(heat, floor));
                if (k + n < m) heat += y[r][k + n] * y[r][k + n] - y[r][k] * y[r][k];
            }
        }
        int top = 0;
        for (int k = 0; k < total.length; k++) if (total[k] > total[top]) top = k;
        double mean = 0, spread = 0;
        int count = 0;
        for (int k = 0; k < total.length; k++) if (Math.abs(k - top) > 30) { mean += total[k]; count++; }
        mean /= Math.max(1, count);
        for (int k = 0; k < total.length; k++) if (Math.abs(k - top) > 30) spread += (total[k] - mean) * (total[k] - mean);
        spread = Math.sqrt(spread / Math.max(1, count));
        double fine = 0;
        if (top > 0 && top < total.length - 1) {
            double bend = total[top - 1] - 2 * total[top] + total[top + 1];
            if (bend != 0) fine = (total[top - 1] - total[top + 1]) / (2 * bend);
        }
        return new double[]{(top + fine) * STEP / RATE, spread == 0 ? 0 : (total[top] - mean) / spread};
    }

    static double decide(List<double[]> found, double first, double second) throws Unmatched {
        List<Double> good = new ArrayList<Double>();
        for (double[] one : found) if (one[1] >= SURE) good.add(one[0]);
        for (double one : good) {
            List<Double> near = new ArrayList<Double>();
            for (double s : good) if (Math.abs(s - one) <= APART) near.add(s);
            if (near.size() < 2) continue;
            if (near.size() < good.size()) throw new Unmatched("montage");      // les autres passages sont nets, et disent autre chose
            java.util.Collections.sort(near);
            return near.get(near.size() / 2);
        }
        if (first > 0 && second > 0) for (double r : new double[]{24 / 25d, 25 / 24d, 23.976 / 25, 25 / 23.976})
            if (Math.abs(second / first - r) < .004) throw new Unmatched("vitesse");
        throw new Unmatched(good.size() > 1 ? "montage" : "introuvable");
    }

    /** De combien de secondes le film 1 est en retard sur le film 0. Une seule connexion à la fois. */
    static double offset(Ear ear) throws Exception {
        double first = ear.length(0), second = ear.length(1);
        if (Math.min(first, second) < 240) throw new Unmatched("introuvable");
        List<double[]> found = new ArrayList<double[]>();
        double around = 0, width = MARGIN;
        for (int i = 0; i < PLACES.length; i++) {
            double at = Math.round(first * PLACES[i]), from = Math.max(0, at + around - width);
            ear.step(i * 2, PLACES.length * 2);
            short[] a = ear.listen(0, at, SHORT);
            ear.step(i * 2 + 1, PLACES.length * 2);
            short[] b = ear.listen(1, from, SHORT + at + around + width - from);
            if (a == null || b == null) throw new Unmatched("muet");
            double[] here = match(a, b);
            here[0] += from - at;
            found.add(here);
            if (here[1] >= SURE) {                                  // les passages suivants n'ont plus qu'à confirmer
                around = here[0];
                width = 3;
            } else if (width < MARGIN) {                            // pas confirmé : on cherche large
                around = 0;
                width = MARGIN;
            }
        }
        return decide(found, first, second);
    }
}
