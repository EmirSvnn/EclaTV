package tv.eclatv;

/** Un lecteur vidéo. Les réponses partent par MainActivity.tell. */
interface Player {
    void play(String url, String agent, long start, boolean direct);

    /** L'image d'un film, avec le son ou les sous-titres d'autres versions : [{url, agent, son, texte, ms}]. Faux : ce lecteur ne sait pas. */
    boolean blend(String url, String agent, long start, org.json.JSONArray others);

    /** Remet l'image à sa place, en grand ou dans le cadre de MainActivity.frame. */
    void arrange();

    void stop();

    /** Attend que le flux soit vraiment fermé : beaucoup d'abonnements n'acceptent qu'une connexion. */
    void settle();

    void pause(boolean on);

    void seek(long to);

    /** « number » vient de la liste donnée avec l'événement « lecture » ; -1 : aucun sous-titre. */
    void track(int number, String kind);

    /** Voix claires : 0, 1 ou 2. */
    void voices(int level);

    void shape(String mode);

    /** Ce qui se passe vraiment : formats, décodeurs, images perdues. */
    String facts();

    void close();
}
