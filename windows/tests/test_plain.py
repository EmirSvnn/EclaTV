"""Calendrier de la Süper Lig."""
from datetime import datetime

from eclatv import scores, sport

TEXT = """= Turkey | Süper Lig 2026/27

# Dates    Fri Aug 14 2026 - Sun May 23 2027 (282d)

▪ Regular Season - 1
Fri Aug 14 2026
  21:30   Galatasaray  2-2 (0-0)  Çorum   
                  (Victor OSIMHEN 53', 90';
                   Alexandros Kyziridis 59', Jesus RAMIREZ 61')
Sat Aug 15
  19:00   Atiker Konyaspor  0-1  Çaykur Rizespor   
          Kasimpasa   v   Trabzonspor   

▪ Regular Season - 18
Sun Jan 24
          Çorum   v   Galatasaray   
          Fenerbahçe   v   Beşiktaş   
"""


def test_plain():
    found = scores.read_plain(TEXT)
    assert [(f.home.name, f.away.name, f.tbd, f.score) for f in found] == [
        ("Galatasaray", "Çorum FK", False, ()), ("Konyaspor", "Rizespor", False, ()), ("Kasımpaşa", "Trabzonspor", False, ()),
        ("Çorum FK", "Galatasaray", True, ()), ("Fenerbahçe", "Beşiktaş", True, ())]
    assert datetime.fromtimestamp(found[0].start, scores.TURKEY).strftime("%Y-%m-%d %H:%M") == "2026-08-14 21:30"
    assert datetime.fromtimestamp(found[3].start, scores.TURKEY).strftime("%Y-%m-%d") == "2027-01-24"
    # Le guide TV annonce le match la veille : son heure l'emporte, et la rencontre n'apparaît qu'une fois.
    event = sport.Event("foot", "Fenerbahce - Besiktas", ("Fenerbahce", "Besiktas"), "", found[4].start - 86400 + 5 * 3600, found[4].start - 86400 + 7 * 3600)
    rows = scores.join(found, [event])
    assert len(rows) == 5 and rows[4][1] is event and rows[4][0].start == event.start and not rows[4][0].tbd
    other = sport.Event("foot", "x", ("Fenerbahce U19", "Besiktas U19"), "", event.start, event.stop)
    assert not found[4].is_event(other)
    assert scores.read_plain("<html>rien</html>") == []


def test_old_night_setting(tmp_path):
    from eclatv.store import Store
    store = Store(tmp_path)
    assert store.settings["voices"] == 0
    store.settings["night"] = True          # comme l'écrivait la 1.3
    store.save()
    assert Store(tmp_path).settings["voices"] == 1 and "night" not in Store(tmp_path).settings
