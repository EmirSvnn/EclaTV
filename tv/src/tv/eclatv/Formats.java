package tv.eclatv;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.math.BigInteger;
import java.net.HttpURLConnection;
import java.nio.charset.Charset;
import java.util.Arrays;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;

/** HDR et Dolby lus dans la vidéo elle-même, et non dans son nom. Même méthode que formats.py de la version Windows. */
class Formats {
    static final int ENOUGH = 3 * 1024 * 1024;
    String hdr = "";
    int width, height;
    final JSONArray sounds = new JSONArray(), texts = new JSONArray();      // langues, « fre », « eng », ou "" si non précisée
    private static final Charset LATIN = Charset.forName("ISO-8859-1");
    boolean atmos, video;            // « video » : l'image a pu être examinée

    private static class End extends RuntimeException { }

    private static class Bits {
        private final byte[] data;
        private int place;

        Bits(byte[] data) { this.data = data; }

        long get(int count) {
            if (place + count > data.length * 8) throw new End();
            long value = 0;
            for (int i = 0; i < count; i++, place++) value = value << 1 | data[place >> 3] >> (7 - (place & 7)) & 1;
            return value;
        }

        boolean on() { return get(1) == 1; }

        long golomb() {
            int zeros = 0;
            while (!on()) if (++zeros > 32) throw new End();
            return (1L << zeros) - 1 + get(zeros);
        }

        void golombs(int count) { for (int i = 0; i < count; i++) golomb(); }
    }

    // --- Lecture ---
    private static volatile int turn;
    private static volatile HttpURLConnection current;

    /** Rend tout de suite la connexion : la lecture passe avant. */
    static void stop() {
        turn++;
        HttpURLConnection link = current;
        current = null;
        if (link != null) link.disconnect();
    }

    static int next() {
        stop();
        return turn;
    }

    private long size;

    private byte[] bytes(String address, String agent, int mine, long from) throws IOException {
        InputStream in = null;
        HttpURLConnection link = null;
        try {
            if (mine != turn) throw new IOException("annulé");
            if (address.startsWith("/")) {
                File file = new File(address);
                size = file.length();
                FileInputStream own = new FileInputStream(file);
                in = own;
                own.getChannel().position(from);
            } else {
                link = Http.open(address, MainActivity.pack("User-Agent", agent == null || agent.isEmpty() ? Http.AGENT : agent, "Accept-Encoding", "identity",
                        "Range", "bytes=" + from + "-" + (from + ENOUGH - 1)).toString(), null, 0);
                current = link;
                if (mine != turn) throw new IOException("annulé");
                boolean part = link.getResponseCode() == 206;
                if (from > 0 && !part) return new byte[0];
                String range = link.getHeaderField("Content-Range"), total = part ? range == null ? "" : range.substring(range.lastIndexOf('/') + 1) : link.getHeaderField("Content-Length");
                if (total != null && total.matches("\\d{1,17}")) size = Long.parseLong(total);
                in = link.getInputStream();
            }
            ByteArrayOutputStream all = new ByteArrayOutputStream();
            byte[] block = new byte[1 << 16];
            long end = System.currentTimeMillis() + 12000;
            int n;
            while (all.size() < ENOUGH && mine == turn && System.currentTimeMillis() < end && (n = in.read(block)) > 0) all.write(block, 0, n);
            return all.toByteArray();
        } finally {
            Http.close(in, link);
        }
    }

    static Formats read(String address, String agent, int mine) {
        Formats found = new Formats();
        try {
            byte[] d = found.bytes(address, agent, mine, 0);
            long size = found.size, place = index(d);
            if (place > 0) {                   // la description de ce MP4 est à la fin
                byte[] tail = found.bytes(address, agent, mine, place);
                if (text(tail, 4, "moov")) d = tail;
            }
            found = examine(d);
            found.size = size;
        } catch (IOException e) {
            return found;
        } catch (RuntimeException e) {
            return found;
        }
        return found;
    }

    // --- Langues, taille de l'image ---
    private static long number(byte[] d, int from, int count) {
        long value = 0;
        for (int i = 0; i < count; i++) value = value << 8 | d[from + i] & 255;
        return value;
    }

    private static class Box {
        String name;
        int from;
        long end, next;
    }

    /** La boîte d'un MP4 qui commence là, ou null. */
    private static Box box(byte[] d, long start, long end) {
        if (start + 8 > Math.min(end, d.length)) return null;
        Box b = new Box();
        int p = (int) start, head = 8;
        long size = number(d, p, 4);
        b.name = new String(d, p + 4, 4, LATIN);
        if (size == 1 && p + 16 <= d.length) {
            size = number(d, p + 8, 8);
            head = 16;
        }
        if (size < head) size = end - start;
        b.from = p + head;
        b.next = start + size;
        b.end = Math.min(b.next, d.length);
        return b;
    }

    static long index(byte[] d) {
        if (!text(d, 4, "ftyp") && !text(d, 4, "styp")) return 0;
        long place = 0;
        for (Box b; (b = box(d, place, Long.MAX_VALUE)) != null; place = b.next) if (b.name.equals("moov")) return 0;
        return place > d.length ? place : 0;
    }

    private void mp4Tracks(byte[] d) {
        Box m, t, x, y;
        for (long i = 0; (m = box(d, i, d.length)) != null; i = m.next) {
            if (!m.name.equals("moov")) continue;
            for (long j = m.from; (t = box(d, j, m.end)) != null; j = t.next) {
                if (!t.name.equals("trak")) continue;
                String language = "", kind = "";
                int w = 0, h = 0;
                for (long k = t.from; (x = box(d, k, t.end)) != null; k = x.next) {
                    if (x.name.equals("tkhd")) {
                        w = (int) number(d, (int) x.end - 8, 2);
                        h = (int) number(d, (int) x.end - 4, 2);
                    } else if (x.name.equals("mdia"))
                        for (long l = x.from; (y = box(d, l, x.end)) != null; l = y.next) {
                            if (y.name.equals("mdhd")) {
                                int code = (int) number(d, y.from + (d[y.from] == 1 ? 32 : 20), 2);
                                if (code >= 0x400) language = "" + (char) ((code >> 10 & 31) + 96) + (char) ((code >> 5 & 31) + 96) + (char) ((code & 31) + 96);
                            } else if (y.name.equals("hdlr")) kind = new String(d, y.from + 8, 4, LATIN);
                        }
                }
                if (kind.equals("vide")) {
                    width = w;
                    height = h;
                } else if (kind.equals("soun")) sounds.put(language);
                else if (kind.equals("sbtl") || kind.equals("subt") || kind.equals("text")) texts.put(language);
            }
        }
    }

    /** L'élément d'un MKV qui commence là : {identifiant, début, fin, suivant}, ou null. */
    private static long[] element(byte[] d, long start, long end) {
        end = Math.min(end, d.length);
        if (start + 2 > end) return null;
        int p = (int) start, size = Integer.numberOfLeadingZeros(d[p] & 255) - 23;
        if (size > 4 || p + size >= end) return null;
        long ident = number(d, p, size);
        p += size;
        size = Integer.numberOfLeadingZeros(d[p] & 255) - 23;
        if (size > 8 || p + size > end) return null;
        long length = number(d, p, size) & (1L << 7 * size) - 1;
        p += size;
        return new long[]{ident, p, Math.min(end, p + length), p + length};
    }

    private void mkvTracks(byte[] d, int from, int to) {
        long[] tracks = element(d, from, to), t, x, y;
        if (tracks == null || tracks[0] != 0x1654AE6B) return;
        for (long i = tracks[1]; (t = element(d, i, tracks[2])) != null; i = t[3]) {
            if (t[0] != 0xAE) continue;
            int kind = 0;
            String language = "";
            for (long j = t[1]; (x = element(d, j, t[2])) != null; j = x[3]) {
                if (x[0] == 0x83) kind = d[(int) x[1]];
                else if (x[0] == 0x22B59C || x[0] == 0x22B59D) language = new String(d, (int) x[1], (int) (x[2] - x[1]), LATIN).replace("\0", "");
                else if (x[0] == 0xE0)
                    for (long k = x[1]; (y = element(d, k, x[2])) != null; k = y[3]) {
                        if (y[0] == 0xB0) width = (int) number(d, (int) y[1], (int) (y[2] - y[1]));
                        if (y[0] == 0xBA) height = (int) number(d, (int) y[1], (int) (y[2] - y[1]));
                    }
            }
            if (kind == 2) sounds.put(language);
            else if (kind == 17) texts.put(language);
        }
    }

    static Formats examine(byte[] d) {
        Formats found = new Formats();
        try {
            if (at(d, 0, 0x1a, 0x45, 0xdf, 0xa3)) found.matroska(d);
            else if (d.length > 8 && (text(d, 4, "ftyp") || text(d, 4, "moov") || text(d, 4, "styp"))) found.boxes(d);
            else for (int s = 0; s < 376 && s + 376 < d.length; s++)
                if (d[s] == 'G' && d[s + 188] == 'G' && d[s + 376] == 'G') {
                    found.transport(d, s);
                    break;
                }
        } catch (End broken) {
            return found;
        } catch (IndexOutOfBoundsException broken) {
            return found;
        }
        return found;
    }

    JSONObject json(int id) {
        return MainActivity.pack("id", id, "hdr", hdr, "atmos", atmos, "video", video, "l", width, "h", height, "sons", sounds, "textes", texts, "octets", size);
    }

    // --- Outils ---
    private static boolean at(byte[] d, int place, int... wanted) {
        if (place < 0 || place + wanted.length > d.length) return false;
        for (int i = 0; i < wanted.length; i++) if ((d[place + i] & 255) != wanted[i]) return false;
        return true;
    }

    private static int[] codes(String name) {
        int[] c = new int[name.length()];
        for (int i = 0; i < c.length; i++) c[i] = name.charAt(i);
        return c;
    }

    private static boolean text(byte[] d, int place, String name) { return at(d, place, codes(name)); }

    private static int find(byte[] d, int from, int to, int... wanted) {
        for (int i = Math.max(0, from); i <= Math.min(to, d.length) - wanted.length; i++) if (at(d, i, wanted)) return i;
        return -1;
    }

    private static int find(byte[] d, int from, int to, String name) { return find(d, from, to, codes(name)); }

    private static byte[] part(byte[] d, int from, int to) { return Arrays.copyOfRange(d, Math.min(from, d.length), Math.min(to, d.length)); }

    private static String curve(long code) { return code == 16 ? "HDR10" : code == 18 ? "HLG" : ""; }

    // --- HEVC ---
    static int hevcCurve(byte[] nal) {
        ByteArrayOutputStream clean = new ByteArrayOutputStream();
        for (int i = 2, zeros = 0; i < Math.min(400, nal.length); i++) {
            if (zeros >= 2 && nal[i] == 3) {
                zeros = 0;
                continue;
            }
            zeros = nal[i] == 0 ? zeros + 1 : 0;
            clean.write(nal[i]);
        }
        Bits b = new Bits(clean.toByteArray());
        b.get(4);
        int layers = (int) b.get(3);
        b.get(1 + 88 + 8);
        int skip = 0;
        for (int i = 0; i < layers; i++) skip += (b.on() ? 88 : 0) + (b.on() ? 8 : 0);
        if (layers > 0) b.get(2 * (8 - layers));
        b.get(skip);
        b.golomb();
        if (b.golomb() == 3) b.get(1);
        b.golombs(2);
        if (b.on()) b.golombs(4);
        b.golombs(2);
        int poc = (int) b.golomb() + 4;
        b.golombs(3 * (b.on() ? layers + 1 : 1));
        b.golombs(6);
        if (b.on() && b.on())
            for (int size = 0; size < 4; size++)
                for (int m = 0; m < 6; m += size == 3 ? 3 : 1) {
                    if (!b.on()) b.golomb();
                    else b.golombs((size > 1 ? 1 : 0) + Math.min(64, 1 << 4 + 2 * size));
                }
        b.get(2);
        if (b.on()) {
            b.get(8);
            b.golombs(2);
            b.get(1);
        }
        long before = 0, sets = b.golomb();
        for (int i = 0; i < sets; i++) {
            if (i > 0 && b.on()) {
                b.get(1);
                b.golomb();
                int count = 0;
                for (int j = 0; j <= before; j++) if (b.on() || b.on()) count++;
                before = count;
            } else {
                before = b.golomb() + b.golomb();
                for (int j = 0; j < before; j++) {
                    b.golomb();
                    b.get(1);
                }
            }
        }
        if (b.on()) for (long i = b.golomb(); i > 0; i--) b.get(poc + 1);
        b.get(2);
        if (!b.on()) return 0;
        if (b.on() && b.get(8) == 255) b.get(32);
        if (b.on()) b.get(1);
        if (b.on()) {
            b.get(4);
            if (b.on()) {
                b.get(8);
                return (int) b.get(8);
            }
        }
        return 0;
    }

    private void sps(byte[] nal) {
        int code;
        try {
            code = hevcCurve(nal);
        } catch (End broken) {
            return;
        }
        video = true;
        if (hdr.isEmpty()) hdr = curve(code);
    }

    private void nals(byte[] v) {
        for (int i = 0; (i = find(v, i, v.length, 0, 0, 1)) >= 0 && i + 5 < v.length; i += 3) {
            int kind = v[i + 3] >> 1 & 63;
            if (kind == 33 && !video) sps(part(v, i + 3, i + 403));
            else if (kind == 62 && v[i + 4] == 1 && v[i + 5] == 0x19) {
                hdr = "Dolby Vision";
                return;
            }
        }
    }

    // --- Dolby Digital Plus : 1 avec Atmos, 0 sans, -1 si ce n'en est pas ---
    static int atmos(byte[] frame) {
        if (!at(frame, 0, 0x0b, 0x77)) return -1;
        try {
            Bits b = new Bits(part(frame, 2, 120));
            int kind = (int) b.get(2);
            b.get(14);
            int rate = (int) b.get(2), code = (int) b.get(2), blocks = rate == 3 ? 6 : new int[]{1, 2, 3, 6}[code];
            int mode = (int) b.get(3), mono = mode > 0 ? 1 : 2;
            boolean bass = b.on();
            if (b.get(5) != 16 || kind == 3) return -1;
            for (int i = 0; i < mono; i++) {
                b.get(5);
                if (b.on()) b.get(8);
            }
            if (kind == 1 && b.on()) b.get(16);
            if (b.on()) {
                if (mode > 2) b.get(2 + 6 * (mode & 1) + 6 * (mode >> 2 & 1));
                if (bass && b.on()) b.get(5);
                if (kind == 0) {
                    for (int i = 0; i < mono; i++) if (b.on()) b.get(6);
                    if (b.on()) b.get(6);
                    int more = (int) b.get(2);
                    b.get(more == 0 ? 0 : more == 1 ? 5 : more == 2 ? 12 : (int) (b.get(5) + 2 << 3));
                    if (mode < 2) for (int i = 0; i < mono; i++) if (b.on()) b.get(14);
                    if (b.on()) for (int i = 0; i < blocks; i++) if (blocks == 1 || b.on()) b.get(5);
                }
            }
            if (b.on()) {
                b.get(5);
                if (mode == 2) b.get(4);
                if (mode >= 6) b.get(2);
                for (int i = 0; i < mono; i++) if (b.on()) b.get(8);
                if (rate != 3) b.get(1);
            }
            if (kind == 0 && blocks != 6) b.get(1);
            if (kind == 2 && (blocks == 6 || b.on())) b.get(6);
            if (b.on() && b.get(6) >= 1) {
                b.get(7);
                return (int) b.get(1);
            }
            return 0;
        } catch (End broken) {
            return -1;
        }
    }

    private static boolean anyAtmos(byte[] sound, int from) {
        int yes = 0;
        for (int i = from; (i = find(sound, i, sound.length, 0x0b, 0x77)) >= 0 && yes < 3; i += 2) if (atmos(part(sound, i, i + 120)) == 1) yes++;
        return yes >= 3;
    }

    // --- Fichiers ---
    private void transport(byte[] d, int start) {
        Set<Integer> tables = new HashSet<Integer>(), plus = new HashSet<Integer>();
        Map<Integer, Integer> streams = new HashMap<Integer, Integer>();
        ByteArrayOutputStream image = new ByteArrayOutputStream(), sound = new ByteArrayOutputStream();
        for (int p = start; p + 188 <= d.length; p += 188) {
            if (d[p] != 'G') continue;
            int pid = (d[p + 1] & 31) << 8 | d[p + 2] & 255, control = d[p + 3] >> 4 & 3;
            boolean begins = (d[p + 1] & 64) != 0;
            int from = p + 4 + ((control & 2) != 0 ? 1 + (d[p + 4] & 255) : 0), size = p + 188 - from;
            if ((control & 1) == 0 || size <= 0) continue;
            if (begins && (pid == 0 || tables.contains(pid) && streams.isEmpty())) {
                byte[] t = part(d, from + 1 + (d[from] & 255), p + 188);
                if (t.length < 12) continue;
                int end = Math.min(t.length, 3 + ((t[1] & 15) << 8 | t[2] & 255) - 4);
                if (pid == 0) {
                    for (int i = 8; i + 3 < end; i += 4) if ((t[i] | t[i + 1]) != 0) tables.add((t[i + 2] & 31) << 8 | t[i + 3] & 255);
                    continue;
                }
                for (int i = 12 + ((t[10] & 15) << 8 | t[11] & 255); i + 5 <= end; ) {
                    int own = (t[i + 1] & 31) << 8 | t[i + 2] & 255, length = (t[i + 3] & 15) << 8 | t[i + 4] & 255, type = t[i] & 255;
                    streams.put(own, type);
                    if (find(t, i + 5, i + 5 + length, "DOVI") >= 0) hdr = "Dolby Vision";
                    if (type == 0x87 || type == 0xc2 || find(t, i + 5, i + 5 + length, "EAC3") >= 0) plus.add(own);
                    String language = "";
                    boolean words = false, dolby = false;
                    for (int j = i + 5; j + 1 < Math.min(t.length, i + 5 + length); j += 2 + (t[j + 1] & 255)) {
                        if (t[j] == 0x7a) plus.add(own);
                        dolby |= t[j] == 0x6a || t[j] == 0x7a || t[j] == 0x7b || t[j] == 0x7c;
                        words |= t[j] == 0x59;
                        if ((t[j] == 0x0a || t[j] == 0x59) && j + 5 <= t.length) language = new String(t, j + 2, 3, LATIN);
                    }
                    if (words) texts.put(language);
                    else if (dolby || type == 3 || type == 4 || type == 0x0f || type == 0x11 || type == 0x81 || type == 0x87 || type == 0xc1 || type == 0xc2) sounds.put(language);
                    i += 5 + length;
                }
            } else if (streams.containsKey(pid) && streams.get(pid) == 0x24 && image.size() < 1500000) image.write(d, from, size);
            else if (plus.contains(pid) && sound.size() < 200000) {
                int skip = begins && size > 9 ? Math.min(size, 9 + (d[from + 8] & 255)) : 0;
                sound.write(d, from + skip, size - skip);
            }
        }
        nals(image.toByteArray());
        if (!streams.isEmpty() && !streams.containsValue(0x24)) video = true;
        atmos = anyAtmos(sound.toByteArray(), 0);
    }

    private boolean vision(byte[] d, int from, int to) {
        if (find(d, from, to, "dvcC") < 0 && find(d, from, to, "dvvC") < 0 && find(d, from, to, "dvwC") < 0) return false;
        hdr = "Dolby Vision";
        return video = true;
    }

    private void light(int code) {
        video = true;
        if (hdr.isEmpty()) hdr = curve(code);
    }

    private void hidden(byte[] d, int from, int to) {
        int i = find(d, from, to, 0x42, 0x01);
        if (i >= 0) sps(part(d, i, i + 400));
    }

    private void boxes(byte[] d) {
        mp4Tracks(d);
        vision(d, 0, d.length);
        int i = find(d, 0, d.length, "colrnclx");
        if (i >= 0) light((d[i + 10] & 255) << 8 | d[i + 11] & 255);
        i = find(d, 0, d.length, "hvcC");
        if (i >= 0) hidden(d, i + 4, i + 1500);
        if (find(d, 0, d.length, "avcC") >= 0) video = true;
        i = find(d, 0, d.length, "dec3");
        if (i < 4) return;
        int size = new BigInteger(1, part(d, i - 4, i)).intValue() - 8;
        if (size < 5 || size > 63) return;
        Bits b = new Bits(part(d, i + 4, i + 4 + size));
        b.get(13);
        for (long n = b.get(3); n >= 0; n--) {
            b.get(19);
            b.get(b.get(4) > 0 ? 9 : 1);
        }
        b.get(7);
        atmos = b.on();
    }

    private void matroska(byte[] d) {
        int from = Math.max(0, find(d, 0, d.length, 0x16, 0x54, 0xae, 0x6b));
        if (from > 2 && at(d, from - 3, 0x53, 0xab)) from = Math.max(from, find(d, from + 4, d.length, 0x16, 0x54, 0xae, 0x6b));      // le premier n'était que le sommaire
        int end = find(d, from, d.length, 0x1f, 0x43, 0xb6, 0x75), to = end > 0 ? end : d.length;
        mkvTracks(d, from, to);
        vision(d, from, to);
        int i = find(d, from, to, 0x55, 0xba, 0x81);
        if (i >= 0) light(d[i + 3]);
        i = find(d, from, to, "V_MPEGH/ISO/HEVC");
        if (i >= 0) hidden(d, i, Math.min(to, i + 3000));
        else if (find(d, from, to, "V_") >= 0) video = true;
        if (end > 0 && find(d, from, to, "A_EAC3") >= 0) atmos = anyAtmos(d, end);
    }
}
