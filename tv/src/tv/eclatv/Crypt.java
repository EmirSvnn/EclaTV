package tv.eclatv;

import android.util.Base64;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.security.GeneralSecurityException;
import java.security.SecureRandom;
import java.util.Arrays;
import java.util.zip.GZIPInputStream;
import java.util.zip.GZIPOutputStream;

import javax.crypto.Cipher;
import javax.crypto.Mac;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;

/** Chiffrement des sauvegardes et des échanges entre appareils : AES-256-GCM, clé tirée du mot de passe par PBKDF2. */
final class Crypt {
    static final int TURNS = 200000;
    private static final int MOST = 64 * 1024 * 1024;
    private static final byte[] MARK = {'E', 'C', 'L', 'A', 'T', 'V', '1', '\n'};
    private static final SecureRandom RANDOM = new SecureRandom();

    private Crypt() { }

    static byte[] random(int size) {
        byte[] made = new byte[size];
        RANDOM.nextBytes(made);
        return made;
    }

    static String text(byte[] data) { return Base64.encodeToString(data, Base64.NO_WRAP); }

    static byte[] bytes(String text) { return Base64.decode(text, Base64.DEFAULT); }

    /** PBKDF2-HMAC-SHA256, un seul bloc de 32 octets. Android ne le fournit que depuis la version 8. */
    static byte[] key(String password, byte[] salt) throws GeneralSecurityException, IOException {
        Mac mac = Mac.getInstance("HmacSHA256");
        mac.init(new SecretKeySpec(password.getBytes("UTF-8"), "HmacSHA256"));
        mac.update(salt);
        mac.update(new byte[]{0, 0, 0, 1});
        byte[] turn = mac.doFinal(), sum = turn.clone();
        for (int i = 1; i < TURNS; i++) {
            turn = mac.doFinal(turn);
            for (int k = 0; k < sum.length; k++) sum[k] ^= turn[k];
        }
        return sum;
    }

    /** Numéro unique, puis texte compressé et chiffré. « role » empêche de renvoyer une question comme réponse. */
    static byte[] seal(byte[] key, String role, String text) throws GeneralSecurityException, IOException {
        ByteArrayOutputStream packed = new ByteArrayOutputStream();
        GZIPOutputStream zip = new GZIPOutputStream(packed);
        zip.write(text.getBytes("UTF-8"));
        zip.close();
        byte[] once = random(12);
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, new SecretKeySpec(key, "AES"), new GCMParameterSpec(128, once));
        cipher.updateAAD(role.getBytes("UTF-8"));
        return join(once, cipher.doFinal(packed.toByteArray()));
    }

    static String open(byte[] key, String role, byte[] data) throws GeneralSecurityException, IOException {
        if (data.length < 29) throw new GeneralSecurityException("trop court");
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.DECRYPT_MODE, new SecretKeySpec(key, "AES"), new GCMParameterSpec(128, data, 0, 12));
        cipher.updateAAD(role.getBytes("UTF-8"));
        InputStream zip = new GZIPInputStream(new ByteArrayInputStream(cipher.doFinal(data, 12, data.length - 12)));
        ByteArrayOutputStream text = new ByteArrayOutputStream();
        byte[] block = new byte[16384];
        int n;
        while ((n = zip.read(block)) > 0) {
            text.write(block, 0, n);
            if (text.size() > MOST) throw new IOException("trop gros");
        }
        return text.toString("UTF-8");
    }

    /** Le fichier de sauvegarde : marque, sel, puis le contenu chiffré. */
    static byte[] file(String password, String text) throws GeneralSecurityException, IOException {
        byte[] salt = random(16);
        return join(join(MARK, salt), seal(key(password, salt), "sauvegarde", text));
    }

    static boolean known(byte[] file) {
        return file.length > MARK.length + 16 + 28 && Arrays.equals(Arrays.copyOf(file, MARK.length), MARK);
    }

    static String unfile(String password, byte[] file) throws GeneralSecurityException, IOException {
        byte[] salt = Arrays.copyOfRange(file, MARK.length, MARK.length + 16);
        return open(key(password, salt), "sauvegarde", Arrays.copyOfRange(file, MARK.length + 16, file.length));
    }

    private static byte[] join(byte[] a, byte[] b) {
        byte[] both = Arrays.copyOf(a, a.length + b.length);
        System.arraycopy(b, 0, both, a.length, b.length);
        return both;
    }
}
