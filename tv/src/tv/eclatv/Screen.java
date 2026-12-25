package tv.eclatv;

import android.app.Activity;
import android.content.Intent;
import android.content.IntentFilter;
import android.media.MediaCodecInfo;
import android.media.MediaCodecList;
import android.media.MediaPlayer;
import android.os.PersistableBundle;
import android.view.Display;

import org.json.JSONArray;
import org.json.JSONObject;

/** Ce que la télé dit savoir afficher et décoder. Plus récent que l'Android visé à la fabrication : appelé par son nom. */
final class Screen {
    private Screen() { }

    static JSONObject facts(Activity app) {
        JSONArray lights = new JSONArray(), sounds = new JSONArray();
        try {
            Display display = app.getWindowManager().getDefaultDisplay();
            Object able = Display.class.getMethod("getHdrCapabilities").invoke(display);
            int[] kinds = (int[]) able.getClass().getMethod("getSupportedHdrTypes").invoke(able);
            for (int kind : kinds) if (kind >= 1 && kind <= 4) lights.put(new String[]{"Dolby Vision", "HDR10", "HLG", "HDR10+"}[kind - 1]);
        } catch (Exception old) {
            // avant Android 7, la télé ne le dit pas
        }
        boolean plus = false, atmos = false, vision = false;
        try {
            for (MediaCodecInfo codec : new MediaCodecList(MediaCodecList.ALL_CODECS).getCodecInfos()) {
                if (codec.isEncoder()) continue;
                for (String type : codec.getSupportedTypes()) {
                    plus |= type.equalsIgnoreCase("audio/eac3");
                    atmos |= type.equalsIgnoreCase("audio/eac3-joc");
                    vision |= type.equalsIgnoreCase("video/dolby-vision");
                }
            }
        } catch (RuntimeException unknown) {
            // rien à dire
        }
        // Une barre de son ou un ampli branché en HDMI annonce ce qu'il accepte.
        Intent plug = app.registerReceiver(null, new IntentFilter("android.media.action.HDMI_AUDIO_PLUG"));
        int[] accepted = plug == null ? null : plug.getIntArrayExtra("android.media.extra.ENCODINGS");
        if (accepted != null) for (int code : accepted) {
            plus |= code == 6;
            atmos |= code == 18;
        }
        if (plus) sounds.put("Dolby Digital Plus");
        if (atmos) sounds.put("Dolby Atmos");
        return MainActivity.pack("image", lights, "son", sounds, "vision", vision);
    }

    /** Formats de l'image et du son en cours, d'après le lecteur d'Android 8 et suivants. */
    static JSONObject codecs(MediaPlayer media, int turn) {
        try {
            PersistableBundle all = (PersistableBundle) MediaPlayer.class.getMethod("getMetrics").invoke(media);
            if (all == null) return null;
            String image = all.getString("android.media.mediaplayer.video.mime"), sound = all.getString("android.media.mediaplayer.audio.mime");
            return MainActivity.pack("tour", turn, "image", image == null ? "" : image, "son", sound == null ? "" : sound);
        } catch (Exception old) {
            return null;
        }
    }
}
