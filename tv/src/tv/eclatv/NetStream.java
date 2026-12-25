package tv.eclatv;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.util.concurrent.Callable;

/**
 * Une réponse préparée seulement quand la page commence à la lire.
 * La première ligne dit « OK », ou « ERR » et l'erreur.
 */
class NetStream extends InputStream {
    private static final long MOST = 200L * 1024 * 1024;
    private final String address, headers, body;
    private final Callable<String> work;
    private HttpURLConnection link;
    private InputStream head, stream;
    private long size;

    NetStream(String address, String headers, String body) {
        this.address = address;
        this.headers = headers;
        this.body = body;
        this.work = null;
    }

    /** Un calcul fait sur la télé, par exemple une question au guide. */
    NetStream(Callable<String> work) {
        this.address = this.headers = this.body = null;
        this.work = work;
    }

    private void open() throws IOException {
        String first = "OK\n";
        try {
            if (work != null) stream = new ByteArrayInputStream(work.call().getBytes("UTF-8"));
            else {
                link = Http.open(address, headers, body, 0);
                stream = link.getInputStream();
            }
        } catch (Exception e) {
            first = "ERR " + (work != null ? "Le guide n'est pas lisible." : Http.explain(e));
        }
        head = new ByteArrayInputStream(first.getBytes("UTF-8"));
    }

    @Override
    public int read() throws IOException {
        byte[] one = new byte[1];
        int n = read(one, 0, 1);
        return n < 0 ? -1 : one[0] & 255;
    }

    @Override
    public int read(byte[] into, int from, int most) throws IOException {
        if (head == null) open();
        int n = head.read(into, from, most);
        if (n > 0) return n;
        if (stream == null) return -1;
        n = stream.read(into, from, most);
        size += Math.max(0, n);
        return size > MOST ? -1 : n;
    }

    @Override
    public void close() {
        Http.close(stream, link);
    }
}
