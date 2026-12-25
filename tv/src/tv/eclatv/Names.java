package tv.eclatv;

import java.text.Normalizer;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Rapproche « FR| TF1 FHD » et « TF1.fr ». */
final class Names {
    private static final Pattern MARKS = Pattern.compile("[\\u0300-\\u036f]");
    private static final Pattern PREFIX = Pattern.compile("^\\s*(?:[|\\[(]\\s*)?[A-Z]{2,3}\\s*[|\\])]?\\s*[:|\\-•▎┃ ]\\s*(?=\\S)");
    private static final Pattern QUALITY = Pattern.compile(
            "\\b(4k|uhd|2160p|fhd|full ?hd|1080[pi]|hd|720p|sd|480p|576[pi]|hevc|h\\.?265|h\\.?264|50 ?fps|60 ?fps|raw)\\b", Pattern.CASE_INSENSITIVE);
    private static final Pattern COUNTRY = Pattern.compile("\\.[a-z]{2}$");
    private static final Pattern OTHER = Pattern.compile("[^a-z0-9+]");

    private Names() { }

    static String fold(String text) {
        return MARKS.matcher(Normalizer.normalize(text, Normalizer.Form.NFD)).replaceAll("").toLowerCase(Locale.ROOT).replace('ı', 'i').trim();
    }

    static String simple(String name) {
        Matcher found = PREFIX.matcher(name);
        if (found.find()) {
            String head = found.group().trim();
            if (!Character.isLetter(head.charAt(head.length() - 1))) name = name.substring(found.end());   // « TV Breizh » n'est pas un pays
        }
        name = COUNTRY.matcher(name.trim()).replaceAll("");
        return OTHER.matcher(fold(QUALITY.matcher(name).replaceAll(" "))).replaceAll("");
    }
}
