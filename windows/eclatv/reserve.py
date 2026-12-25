"""Clés TMDB, OMDb, football-data.org et OpenSubtitles de l'application, brouillées : illisibles au premier regard, mais pas un vrai secret."""
import base64
import hashlib

_BLOBS = {"tmdb": 'I8AB*28N$u)GWjWkFkw|ukX-A(b(r4dvTk@xS;&Y;nS%5Y|Pi!BDsN=',
          "omdb": 'WGk&=1l_^l1#QK9oGrwz4HP9I',
          "football": 'N6jVC3RO-QY0UjiUGII1)4)ou$lW1|ZJHU%Sa$hA97E?3qZ2_KuY{{n',
          "subtitles": 'M4Xix_^)S4c9oND?NQ^TS?y9{)ohz(_<g~bNxcc~lgfP(i1P}YcR~ny'}


def key(name: str) -> str:
    data = base64.b85decode(_BLOBS[name])
    mask = hashlib.sha256(data[:12] + b"EclaTV").digest()
    return bytes(a ^ b for a, b in zip(data[12:], mask)).decode("ascii", "ignore")
