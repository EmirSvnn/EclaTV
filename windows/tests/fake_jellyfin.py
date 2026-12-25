"""Un Jellyfin d'essai : mêmes adresses et mêmes refus que le vrai (code source officiel, déc. 2026)."""
import json
import re
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

FILM = b"\x1aE\xdf\xa3" + bytes(range(256)) * 4000
ticks = lambda s: s * 10_000_000


class Fake:
    def __init__(self, port=0, films=620):
        self.tokens, self.calls, self.serial, self.password = {}, [], 0, "secret"
        fake = self
        self.views = [{"Id": "v1", "Name": "Mes films", "CollectionType": "movies"}, {"Id": "v2", "Name": "Mes séries", "CollectionType": "tvshows"},
                      {"Id": "v3", "Name": "Vidéos de famille", "CollectionType": "homevideos"}, {"Id": "v4", "Name": "Musique", "CollectionType": "music"},
                      {"Id": "v5", "Name": "Collections", "CollectionType": "boxsets"}]
        self.items = [{"Id": f"f{i}", "Name": f"Mon film {i}", "Type": "Movie", "ProductionYear": 2000 + i % 25, "CommunityRating": 7.5, "Container": "mkv" if i % 2 else "mov,mp4,m4a",
                       "DateCreated": "2026-12-20T10:00:00.0000000Z", "ProviderIds": {"Tmdb": str(500 + i)}, "ImageTags": {"Primary": f"t{i}"}, "BackdropImageTags": ["b"],
                       "Width": 3840 if i == 1 else 1920, "Height": 1600 if i == 1 else 800, "RunTimeTicks": ticks(6000), "Parent": "v1"} for i in range(1, films + 1)]
        self.items += [{"Id": "s1", "Name": "Ma série", "Type": "Series", "ProductionYear": 2020, "ProviderIds": {}, "ImageTags": {}, "Parent": "v2"},
                       {"Id": "h1", "Name": "Vacances à Trabzon", "Type": "Video", "Container": "mp4", "ImageTags": {}, "Parent": "v3"}]
        self.shows = [{"Id": f"e{s}{n}", "Name": f"Titre {n}", "Type": "Episode", "ParentIndexNumber": s, "IndexNumber": n, "Container": "mkv", "RunTimeTicks": ticks(2700),
                       "Overview": "Un résumé.", "LocationType": "FileSystem"} for s in (0, 1, 2) for n in (1, 2)] + [{"Id": "futur", "ParentIndexNumber": 3, "IndexNumber": 1, "LocationType": "Virtual"}]

        class Answer(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_):
                pass

            def say(self, body, code=200, kind="application/json", **more):
                body = body if isinstance(body, bytes) else json.dumps(body).encode()
                self.send_response(code)
                for name, value in {"Content-Type": kind, "Content-Length": str(len(body)), **more}.items():
                    self.send_header(name.replace("_", "-"), value)
                self.end_headers()
                self.wfile.write(body)

            def auth(self):
                """Seul l'en-tête « Authorization: MediaBrowser » compte : les anciennes façons sont refusées."""
                given = self.headers.get("Authorization") or ""
                return dict(re.findall(r'(\w+)="([^"]*)"', given)) if given.startswith("MediaBrowser ") else {}

            def do_POST(self):
                size = int(self.headers.get("Content-Length") or 0)
                body, auth = json.loads(self.rfile.read(size) or b"{}"), self.auth()
                if self.path.endswith("/Users/AuthenticateByName"):
                    if not auth.get("DeviceId") or not auth.get("Client") or "json" not in (self.headers.get("Content-Type") or ""):
                        return self.say(b"", 400)
                    if body.get("Username") != "emir" or body.get("Pw") != fake.password:
                        return self.say(b"", 401)
                    fake.serial += 1
                    for token in [t for t, d in fake.tokens.items() if d == auth["DeviceId"]]:
                        del fake.tokens[token]             # une nouvelle connexion du même appareil annule l'ancienne
                    token = f"jeton{fake.serial}"
                    fake.tokens[token] = auth["DeviceId"]
                    return self.say({"AccessToken": token, "User": {"Id": "u1", "Name": "emir"}})
                self.say(b"", 404)

            def do_GET(self):
                parts = urlsplit(self.path)
                path, query = parts.path, {k.lower(): v[0] for k, v in parse_qs(parts.query).items()}
                fake.calls.append(self.path)
                if path == "/System/Info/Public":
                    return self.say({"Id": "srv1", "ServerName": "PC du salon", "ProductName": "Jellyfin Server", "Version": "10.11.0"})
                if "/Images/" in path:
                    return self.say(b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 30"><rect width="20" height="30" fill="#357"/></svg>', kind="image/svg+xml")
                if (self.auth().get("Token") or query.get("apikey")) not in fake.tokens:
                    return self.say(b"", 401)
                if path.startswith("/Videos/"):
                    found = re.match(r"/Videos/(\w+)/stream\.(\w+)$", path)
                    if not found or query.get("static") != "true":
                        return self.say(b"", 404)
                    span = re.match(r"bytes=(\d+)-(\d*)", self.headers.get("Range") or "")
                    if span:
                        start, stop = int(span[1]), min(int(span[2] or len(FILM) - 1), len(FILM) - 1)
                        return self.say(FILM[start:stop + 1], 206, "video/x-matroska", Content_Range=f"bytes {start}-{stop}/{len(FILM)}", Accept_Ranges="bytes")
                    return self.say(FILM, 200, "video/x-matroska", Accept_Ranges="bytes")
                if query.get("userid") != "u1":
                    return self.say(b"", 400)
                if path == "/UserViews":
                    return self.say({"Items": fake.views, "TotalRecordCount": len(fake.views)})
                if path == "/Items":
                    kinds = query["includeitemtypes"].split(",")
                    rows = [i for i in fake.items if i["Parent"] == query["parentid"] and i["Type"] in kinds]
                    start = int(query.get("startindex", 0))
                    return self.say({"Items": rows[start:start + int(query["limit"])], "TotalRecordCount": len(rows), "StartIndex": start})
                if found := re.match(r"/Shows/(\w+)/Episodes$", path):
                    return self.say({"Items": fake.shows})
                if found := re.match(r"/Items/(\w+)$", path):
                    row = next((i for i in fake.items if i["Id"] == found[1]), None)
                    return self.say({**row, "Overview": "Mon résumé.", "Genres": ["Drame"], "People": [{"Name": "Ann Exemple", "Type": "Actor"}, {"Name": "Denis Démo", "Type": "Director"}]}) if row else self.say(b"", 404)
                self.say(b"", 404)
        self.server = ThreadingHTTPServer(("127.0.0.1", port), Answer)
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def announce(self, port=7359):
        """Répond à « who is JellyfinServer? », comme le vrai."""
        self.voice = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.voice.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.voice.bind(("0.0.0.0", port))

        def listen():
            while True:
                try:
                    text, who = self.voice.recvfrom(200)
                except OSError:
                    return
                if b"who is jellyfinserver?" in text.lower():
                    self.voice.sendto(json.dumps({"Address": self.url, "Id": "srv1", "Name": "PC du salon", "EndpointAddress": None}).encode(), who)
        threading.Thread(target=listen, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        if hasattr(self, "voice"):
            self.voice.close()


if __name__ == "__main__":
    import sys
    import time
    fake = Fake(int(sys.argv[1]))
    while True:
        time.sleep(1)
