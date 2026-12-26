"use strict";
/* Fait à partir de la version Windows : mots du sport, genres, ambiances. */
const MOTS = {
"SPORTS": [
[
"combat",
"Boxe, MMA et combat",
"mma|ufc(?: ?\\d+)?|ksw|bellator|pfl|oktagon|cage warriors|arts martiaux|free ?fight|boxe|boxing|boks|boxen|boxeo|pugilato|kick ?-?boxing|muay ?-?thai|glory kick\\w*|catch|wwe|aew|wrestling|judo|karate|lutte|gures|sports? de combat"
],
[
"basket",
"Basket",
"basket(?: ?-?ball)?|basketbol|baloncesto|w?nba|euroleague|euroligue|eurocup|betclic elite|ncaa"
],
[
"rugby",
"Rugby",
"rugby|top ?14|pro ?d2|six nations|tournoi des (?:6|six) nations"
],
[
"hand",
"Handball",
"hand ?-?ball|hentbol|balonmano|starligue"
],
[
"volley",
"Volley",
"volley(?: ?-?ball)?|voleybol"
],
[
"hockey",
"Hockey",
"hockey|nhl|eishockey"
],
[
"us",
"Foot US et baseball",
"nfl|football americain|american football|super ?bowl|mlb|baseball"
],
[
"tennis",
"Tennis et padel",
"tennis|tenis|atp|wta|roland[- ]garros|wimbledon|padel"
],
[
"moteur",
"Sports mécaniques",
"formule ?[1-4e]|formula ?[1-4e]|f1|moto ?gp|moto ?[23]|superbike|motocross|rallye|wrc|nascar|indycar|24 heures du mans|grand prix d\\w*"
],
[
"velo",
"Cyclisme",
"cyclisme|cycling|ciclismo|bisiklet|tour de france|giro|vuelta"
],
[
"autre",
"Autres sports",
"golf|pga|biathlon|ski(?: alpin| de fond)?|snowboard|patinage|athletisme|athletics|natation|snooker|darts|flechettes|cricket|badminton|equitation|escrime|gymnastique|surf|triathlon|petanque"
],
[
"foot",
"Football",
"foot(?: ?-?ball)?|soccer|futbol|futebol|fussball|calcio|ligue ?[12]\\+?|premier league|la ?liga|bundesliga|serie a|champions league|ligue des champions|sampiyonlar ligi|europa league|ligue europa|conference league|ligue conference|coupe de france|coupe du monde|world cup|dunya kupasi|super ?lig|eredivisie|primeira liga|liga portugal|pro league|euro ?20\\d\\d|copa \\w+|fa cup|carabao cup|league cup|championship|mls|uefa|fifa|can ?20\\d\\d|coupe d'afrique|afcon|supercoupe|super cup|1\\. lig"
]
],
"CHAINE": "sport|bein|dazn|espn|ligue ?1|rmc|foot|futbol|ufc|fight|golf|equipe|tivibu|eleven|setanta|(?<!\\w)ppv|(?<!\\w)nba|(?<!\\w)f1|(?<!\\w)wwe|combat",
"PAS_DIRECT": "magazine|(?<!\\w)(?:resumes?|highlights?|best of|(?:avant|apres|pre|post)[- ]?match|pregame|debrief|documentaire|documentary|podcast|journal|news|haberleri|ozetleri|top buts|goals|preview|review|classics?|retro|les buts|tous les buts|talk ?show|l'avant|l'apres|countdown|weigh[- ]in|pesee|embedded|conference de presse|press conference|hors[- ]serie|emission)(?!\\w)",
"ENCORE": "(?<!\\w)(?:rediff\\w*|rerun|replay|differe|tekrar|wiederholung|wdh|repeticion)(?!\\w)|\\(r\\)",
"DIRECT": "(?<!\\w)(?:en direct|direct|live|canli|en vivo|en directo|diretta)(?!\\w)",
"PPV": "(?<!\\w)(?:ppv ?#?\\d*|pay[- ]?per[- ]?view)(?!\\w)",
"SPECIAL": "(?<!\\w)(?:events?|evenements?|etkinlik(?:ler)?|special)(?!\\w)",
"VIDE": "no (?:event|stream|game|match|signal)|off ?air|offline|aucun|pas d'evenement|coming soon|(?<!\\w)tb[ad](?!\\w)|to be announced|not started|stand ?by",
"SOIREE": "(?<!\\w)(?:fight night|royal rumble|summer ?slam|wrestlemania|survivor series|money in the bank|elimination chamber|backlash|clash (?:at|in|of) \\w+|night of champions|bad blood|crown jewel|power slap|bkfc|misfits|rizin|one championship|premier boxing|top rank|contender series|hexagone|glory \\d+|cage warriors)(?!\\w)",
"GENERAL": ["4k", "8k", "aew", "all", "ar", "backup", "be", "boks", "box", "boxe", "boxing", "ca", "card", "catch", "chaine", "channel", "combat", "dazn", "de", "direct", "en", "eng", "es", "espn", "evenement", "evenements", "event", "events", "feed", "fhd", "fight", "fights", "fps", "fr", "h264", "h265", "hd", "hevc", "it", "live", "main", "mma", "multi", "network", "nl", "official", "on", "only", "pass", "pay", "per", "plus", "ppv", "pt", "raw", "sd", "special", "sport", "sports", "stream", "the", "tr", "tv", "ufc", "uhd", "uk", "us", "usa", "view", "vip", "vs", "wrestling", "wwe"],
"LIGUES": {"basket": ["76ers", "blazers", "bucks", "bulls", "cavaliers", "celtics", "clippers", "grizzlies", "hawks", "heat", "hornets", "jazz", "kings", "knicks", "lakers", "magic", "mavericks", "nets", "nuggets", "pacers", "pelicans", "pistons", "raptors", "rockets", "sixers", "spurs", "suns", "thunder", "timberwolves", "warriors", "wizards"], "us": ["49ers", "angels", "astros", "athletics", "bears", "bengals", "bills", "braves", "brewers", "broncos", "browns", "buccaneers", "cardinals", "chargers", "chiefs", "colts", "commanders", "cowboys", "cubs", "diamondbacks", "dodgers", "dolphins", "eagles", "falcons", "giants", "guardians", "jaguars", "jets", "lions", "mariners", "marlins", "mets", "nationals", "orioles", "packers", "padres", "panthers", "patriots", "phillies", "pirates", "raiders", "rams", "rangers", "ravens", "rays", "reds", "rockies", "royals", "saints", "seahawks", "sox", "steelers", "texans", "tigers", "titans", "twins", "vikings", "yankees"], "hockey": ["avalanche", "blackhawks", "blues", "bruins", "canadiens", "canucks", "capitals", "devils", "ducks", "flames", "flyers", "hurricanes", "islanders", "jets", "kings", "knights", "kraken", "leafs", "lightning", "oilers", "panthers", "penguins", "predators", "rangers", "sabres", "senators", "sharks", "stars", "wild", "wings"]},
"NATIONS": ["algeria", "argentina", "belgium", "brazil", "croatia", "england", "france", "germany", "ireland", "italy", "japan", "mexico", "morocco", "netherlands", "portugal", "scotland", "spain", "switzerland", "tunisia", "turkey", "usa", "wales"],
"CLUBS": ["ajax", "angers", "arsenal", "atalanta", "athletic bilbao", "atletico madrid", "auxerre", "barcelona", "basaksehir", "bayer leverkusen", "bayern", "benfica", "besiktas", "betis", "bologna", "brentford", "brighton", "burnley", "celtic", "chelsea", "dortmund", "everton", "fenerbahce", "feyenoord", "fiorentina", "fulham", "galatasaray", "getafe", "girona", "inter", "juventus", "koln", "konyaspor", "lazio", "leeds", "lens", "lille", "liverpool", "lorient", "lyon", "manchester city", "manchester united", "marseille", "metz", "milan", "monaco", "nantes", "napoli", "newcastle", "nice", "osasuna", "paris", "parisfc", "porto", "rennes", "roma", "saint etienne", "samsunspor", "sevilla", "sporting", "strasbourg", "sunderland", "torino", "tottenham", "toulouse", "trabzonspor", "valencia", "villa", "wolverhampton"],
"MOIS": {"jan": 1, "fev": 2, "feb": 2, "mar": 3, "avr": 4, "apr": 4, "mai": 5, "may": 5, "jun": 6, "juin": 6, "jul": 7, "juil": 7, "aou": 8, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12},
"FUSEAUX": {"et": "America/New_York", "est": "America/New_York", "edt": "America/New_York", "ct": "America/Chicago", "pt": "America/Los_Angeles", "pst": "America/Los_Angeles", "pdt": "America/Los_Angeles", "uk": "Europe/London", "bst": "Europe/London", "gmt": "UTC", "utc": "UTC", "cet": "Europe/Paris", "cest": "Europe/Paris", "paris": "Europe/Paris", "trt": "Europe/Istanbul"},
"NUIT": "(?<!\\w)(?:ufc|ksw|bellator|oktagon|pfl|wrestlemania) ?\\d+(?!\\w)",
"ETIQUETTE": "^(?:journee|jour|day|matchday|week|semaine|round|groupe|group|finale?s?|demi|quart|huitiemes?|8emes?|saison|season|partie|part|episode|ep|match|multiplex|main card|prelims?|early|undercard|stage|etape|manche|qualifications?|qualif|essais|course|hafta|spieltag|j\\d+|s\\d+|e\\d+|\\d+\\w{0,3})(?!\\w)",
"BRUIT": [
"04",
"05",
"09",
"1",
"ac",
"afc",
"aj",
"and",
"as",
"bk",
"ca",
"calcio",
"cd",
"cf",
"club",
"de",
"du",
"et",
"fc",
"fk",
"hotspur",
"la",
"le",
"les",
"of",
"ogc",
"olympique",
"rc",
"sc",
"sk",
"ssc",
"stade",
"sv",
"the",
"tsg",
"ud",
"us",
"vfb",
"vfl"
],
"VARIANTE": [
"b",
"espoirs",
"f",
"feminin",
"feminine",
"feminines",
"femmes",
"frauen",
"ii",
"jeunes",
"kadin",
"ladies",
"reserve",
"u17",
"u18",
"u19",
"u20",
"u21",
"u23",
"w",
"women",
"womens"
],
"ALIAS": {
"psg": "paris",
"paris sg": "paris",
"paris-sg": "paris",
"paris saint germain": "paris",
"paris saint-germain": "paris",
"om": "marseille",
"ol": "lyon",
"lyonnais": "lyon",
"losc": "lille",
"asse": "saint etienne",
"asm": "monaco",
"st etienne": "saint etienne",
"saint-etienne": "saint etienne",
"ogcn": "nice",
"rcl": "lens",
"rcsa": "strasbourg",
"paris fc": "parisfc",
"paris football club": "parisfc",
"rennais": "rennes",
"stade rennais": "rennes",
"wolves": "wolverhampton",
"wolverhampton wanderers": "wolverhampton",
"internazionale milano": "inter",
"cologne": "koln",
"leverkusen": "bayer leverkusen",
"atleti": "atletico madrid",
"bilbao": "athletic bilbao",
"athletic": "athletic bilbao",
"athletic club": "athletic bilbao",
"sporting cp": "sporting",
"sporting portugal": "sporting",
"sporting clube portugal": "sporting",
"man utd": "manchester united",
"man united": "manchester united",
"man city": "manchester city",
"spurs": "tottenham",
"barca": "barcelona",
"barcelone": "barcelona",
"fcb": "barcelona",
"atletico": "atletico madrid",
"atl madrid": "atletico madrid",
"seville": "sevilla",
"valence": "valencia",
"juve": "juventus",
"inter milan": "inter",
"internazionale": "inter",
"ac milan": "milan",
"milan ac": "milan",
"naples": "napoli",
"as rome": "roma",
"rome": "roma",
"bayern munich": "bayern",
"bayern munchen": "bayern",
"fc bayern": "bayern",
"bvb": "dortmund",
"borussia dortmund": "dortmund",
"gala": "galatasaray",
"gs": "galatasaray",
"fb": "fenerbahce",
"bjk": "besiktas",
"allemagne": "germany",
"almanya": "germany",
"deutschland": "germany",
"angleterre": "england",
"ingiltere": "england",
"espagne": "spain",
"ispanya": "spain",
"italie": "italy",
"italya": "italy",
"turquie": "turkey",
"turkiye": "turkey",
"pays-bas": "netherlands",
"hollanda": "netherlands",
"belgique": "belgium",
"belcika": "belgium",
"fransa": "france",
"bresil": "brazil",
"brezilya": "brazil",
"argentine": "argentina",
"arjantin": "argentina",
"portekiz": "portugal",
"maroc": "morocco",
"fas": "morocco",
"algerie": "algeria",
"cezayir": "algeria",
"tunisie": "tunisia",
"etats-unis": "usa",
"croatie": "croatia",
"suisse": "switzerland",
"ecosse": "scotland",
"pays de galles": "wales",
"irlande": "ireland",
"japon": "japan",
"mexique": "mexico"
},
"PAIRES": [
"basket",
"foot",
"hand",
"hockey",
"rugby",
"us",
"volley"
],
"COMPETITIONS": [
[
"FL1",
"Ligue 1",
"France"
],
[
"PL",
"Premier League",
"Angleterre"
],
[
"PD",
"La Liga",
"Espagne"
],
[
"SA",
"Serie A",
"Italie"
],
[
"BL1",
"Bundesliga",
"Allemagne"
],
[
"CL",
"Ligue des champions",
"Europe"
],
[
"PPL",
"Liga Portugal",
"Portugal"
],
[
"DED",
"Eredivisie",
"Pays-Bas"
],
[
"ELC",
"Championship",
"Angleterre"
],
[
"BSA",
"Brasileirão",
"Brésil"
],
[
"WC",
"Coupe du monde",
"Monde"
],
[
"EC",
"Euro",
"Europe"
]
],
"GENRES": {
"film": [
[
28,
"Action",
"action"
],
[
12,
"Aventure",
"aventures?|adventures?"
],
[
16,
"Animation",
"animations?|animes?|mangas?|dessins? animes?|cartoons?"
],
[
35,
"Comédie",
"comedies?|comedy|humou?r"
],
[
80,
"Crime",
"crimes?|policiers?|gangsters?"
],
[
99,
"Documentaire",
"documentaires?|documentar(?:y|ies)|docus?"
],
[
18,
"Drame",
"drames?|dramas?"
],
[
10751,
"Famille",
"famil(?:le|ial|iaux|y)|enfants?|kids"
],
[
14,
"Fantastique",
"fantasti(?:que|c)|fantasy"
],
[
36,
"Histoire",
"histoire|historiques?|history"
],
[
27,
"Horreur",
"horreurs?|horror|epouvante"
],
[
10402,
"Musique",
"musiques?|musicals?|music|concerts?"
],
[
9648,
"Mystère",
"mysteres?|mystery"
],
[
10749,
"Romance",
"romances?|romantiques?|romance"
],
[
878,
"Science-fiction",
"science[- ]?fiction|sci[- ]?fi|sf"
],
[
53,
"Thriller",
"thrillers?|suspense"
],
[
10752,
"Guerre",
"guerres?|war"
],
[
37,
"Western",
"westerns?"
]
],
"serie": [
[
10759,
"Action et aventure",
"action|aventures?|adventures?"
],
[
16,
"Animation",
"animations?|animes?|mangas?|dessins? animes?|cartoons?"
],
[
35,
"Comédie",
"comedies?|comedy|humou?r|sitcoms?"
],
[
80,
"Crime",
"crimes?|policiers?|polar"
],
[
99,
"Documentaire",
"documentaires?|documentar(?:y|ies)|docus?"
],
[
18,
"Drame",
"drames?|dramas?"
],
[
10751,
"Famille",
"famil(?:le|ial|iaux|y)"
],
[
10762,
"Enfants",
"enfants?|kids|jeunesse"
],
[
9648,
"Mystère",
"mysteres?|mystery|thrillers?"
],
[
10765,
"Science-fiction et fantastique",
"science[- ]?fiction|sci[- ]?fi|sf|fantasti(?:que|c)|fantasy"
],
[
10768,
"Guerre et politique",
"guerres?|war|politiques?"
],
[
37,
"Western",
"westerns?"
],
[
10764,
"Téléréalité",
"tele[- ]?realite|reality|emissions?"
]
]
},
"AMBIANCES": {
"eclat": [
"Éclat",
"#12060f",
"#33102a",
"#b02a68",
"#1d0c19",
"#301628",
"#4d2a42",
"#fff3f8",
"#c4a3b5",
"#ff5c9a",
"#2b0217",
"#5c1f42"
],
"horizon": [
"Horizon",
"#07131a",
"#0d2a2f",
"#1f6f68",
"#0d1f26",
"#15303a",
"#24464f",
"#f0f5f0",
"#96b0b1",
"#d9ef6c",
"#142005",
"#1b4a45"
],
"minuit": [
"Minuit",
"#070b1c",
"#10204a",
"#2f63c9",
"#0e1733",
"#18254b",
"#2b3c6c",
"#eef2ff",
"#9aa8d0",
"#8fc4ff",
"#04142e",
"#1d3f7d"
],
"prune": [
"Prune",
"#150a1c",
"#361a3d",
"#a23b72",
"#20122a",
"#321d3f",
"#4d3059",
"#fbf1f7",
"#bfa3c0",
"#ff9fbe",
"#33071b",
"#5e2750"
],
"graphite": [
"Graphite",
"#0b0c0e",
"#1a1c20",
"#4c5058",
"#15171a",
"#212429",
"#363a41",
"#f4f4f2",
"#a3a7ad",
"#f2f0e8",
"#17181a",
"#3a3e45"
],
"noir": [
"Noir pur",
"#000000",
"#000000",
"#3a3a3c",
"#111112",
"#1f1f21",
"#3a3a3d",
"#ffffff",
"#a6a6ab",
"#ffffff",
"#101011",
"#242426"
],
"ardoise": [
"Ardoise",
"#0c1014",
"#18202a",
"#46586c",
"#141b22",
"#1f2a35",
"#354352",
"#eef3f7",
"#9dadbb",
"#cfe0ee",
"#10202e",
"#2b3a49"
],
"nuit": [
"Nuit",
"#070a12",
"#0f1626",
"#33466e",
"#0f1521",
"#1a2234",
"#2f3b55",
"#eef2fa",
"#98a4bd",
"#b9cdf2",
"#0a1730",
"#222f4c"
],
"sable": [
"Sable",
"#110f0c",
"#201c17",
"#6a5d4b",
"#1a1713",
"#29241d",
"#443c31",
"#f7f2e9",
"#b3a896",
"#ead9b8",
"#241c0f",
"#443a2c"
],
"sapin": [
"Sapin",
"#080e0b",
"#13201a",
"#3f6151",
"#101814",
"#1b2721",
"#314339",
"#eef5f0",
"#9cb1a5",
"#c3e3cf",
"#0c2417",
"#27402f"
]
}
};
