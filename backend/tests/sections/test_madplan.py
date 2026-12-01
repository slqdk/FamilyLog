"""Madplan (0.6.0): the week's dinners, the built-in Danish dishes, each
person's favourites, suggestions, the shopping list and nutrition from a
(synthetic) Frida file."""
from __future__ import annotations

import io
from datetime import date, timedelta

NEXT_MON = (date.today() - timedelta(days=date.today().weekday()) + timedelta(days=7))


def _d(i: int) -> str:
    return (NEXT_MON + timedelta(days=i)).isoformat()


def _login(client, name, pw, role="family"):
    from fastapi.testclient import TestClient
    from app.main import app
    assert client.post("/api/users", json={"username": name, "password": pw, "role": role}).status_code == 200
    c = TestClient(app)
    assert c.post("/api/auth/login", json={"username": name, "password": pw}).status_code == 200
    return c


def _dish(c, name):
    return next(d for d in c.get("/api/madplan/dishes", params={"q": name}).json()["dishes"] if d["name"] == name)


def test_the_built_in_danish_dishes(client):
    out = client.get("/api/madplan/dishes").json()
    assert len(out["dishes"]) >= 170 and out["frida"] is False
    names = {d["name"] for d in out["dishes"]}
    assert {"Frikadeller med kartofler og brun sovs", "Stegt flæsk med persillesovs", "Boller i karry"} <= names
    assert {d["category"] for d in out["dishes"]} == set(out["categories"])
    d = client.get(f"/api/madplan/dishes/{_dish(client, 'Boller i karry')['id']}").json()
    assert d["servings"] == 4 and any(i["name"] == "Porre" for i in d["items"]) and d["nutrition"] is None
    veg = client.get("/api/madplan/dishes", params={"category": "Vegetar"}).json()["dishes"]
    assert veg and all("vegetar" in x["tags"] for x in veg)
    # Search finds an ingredient too.
    assert any(x["name"] == "Boller i karry" for x in
               client.get("/api/madplan/dishes", params={"q": "porre"}).json()["dishes"])


def test_only_the_family(client):
    sanne = _login(client, "sanne", "pw-sanne-12345", role="user")
    for path in ("/api/madplan/week", "/api/madplan/dishes", "/api/madplan/shopping", "/api/madplan/ingredients"):
        assert sanne.get(path).status_code == 403, path
    mor = _login(client, "mor", "familie-kode-1")
    assert mor.get("/api/madplan/week").status_code == 200
    assert mor.get("/api/madplan/admin/frida").status_code == 403


def test_the_week_everyone_edits(client):
    mor = _login(client, "mor", "familie-kode-1")
    frik = _dish(client, "Frikadeller med kartofler og brun sovs")
    w = mor.put("/api/madplan/day", json={"day": _d(0), "dishId": frik["id"], "note": "Mormor kommer"}).json()
    assert w["start"] == _d(0) and w["days"][0]["dish"]["name"] == frik["name"]
    assert w["days"][0]["note"] == "Mormor kommer" and w["days"][0]["by"] == "mor"
    w = client.put("/api/madplan/day", json={"day": _d(2), "text": "Rester"}).json()
    assert w["days"][2]["dish"] is None and w["days"][2]["text"] == "Rester" and w["days"][2]["by"] == "admin"
    w = client.put("/api/madplan/day", json={"day": _d(2)}).json()          # cleared
    assert w["days"][2]["text"] == ""
    assert [d["weekday"] for d in w["days"]] == ["Mandag", "Tirsdag", "Onsdag", "Torsdag", "Fredag", "Lørdag", "Søndag"]
    # Any day of the week gives the week.
    assert client.get("/api/madplan/week", params={"start": _d(4)}).json()["start"] == _d(0)
    assert client.put("/api/madplan/day", json={"day": "i morgen"}).status_code == 400
    assert client.put("/api/madplan/day", json={"day": _d(1), "dishId": 99999}).status_code == 404


def test_favourites_per_person(client):
    mor = _login(client, "mor", "familie-kode-1")
    far = _login(client, "far", "familie-kode-2")
    a, b = _dish(client, "Lasagne"), _dish(client, "Tacos")
    for c in (mor, far):
        assert c.put(f"/api/madplan/favorites/{a['id']}", json={"on": True}).json() == {"favorite": True}
    mor.put(f"/api/madplan/favorites/{b['id']}", json={"on": True})
    mine = far.get("/api/madplan/dishes", params={"favorites": "mine"}).json()["dishes"]
    assert [d["name"] for d in mine] == ["Lasagne"] and mine[0]["favorite"]
    fam = client.get("/api/madplan/dishes", params={"favorites": "family"}).json()["dishes"]
    assert [d["name"] for d in fam] == ["Lasagne", "Tacos"] and fam[0]["favoredBy"] == ["far", "mor"]
    assert not fam[0]["favorite"]                                     # not the admin's own
    far.put(f"/api/madplan/favorites/{a['id']}", json={"on": False})
    assert _dish(client, "Lasagne")["favoredBy"] == ["mor"]


def test_suggest_fills_the_empty_days_from_favourites(client):
    mor = _login(client, "mor", "familie-kode-1")
    liked = ["Boller i karry", "Spaghetti bolognese", "Tacos", "Kylling i ovn med kartofler",
             "Laks med ris og broccoli", "Lasagne", "Hjemmelavet pizza", "Chili con carne"]
    for n in liked:
        mor.put(f"/api/madplan/favorites/{_dish(client, n)['id']}", json={"on": True})
    # Eaten last week: not again.
    client.put("/api/madplan/day", json={"day": (NEXT_MON - timedelta(days=3)).isoformat(),
                                         "dishId": _dish(client, "Tacos")["id"]})
    client.put("/api/madplan/day", json={"day": _d(1), "text": "Ude at spise"})
    w = client.post("/api/madplan/suggest", params={"start": _d(0)}).json()
    assert w["filled"] == 6 and w["fromFavorites"] == 6
    assert w["days"][1]["text"] == "Ude at spise" and w["days"][1]["dish"] is None        # left alone
    picked = [d["dish"] for d in w["days"] if d["dish"]]
    assert all(p["name"] in liked for p in picked) and "Tacos" not in [p["name"] for p in picked]
    assert len({p["name"] for p in picked}) == 6                                         # no repeats
    for d in w["days"][:4]:                                                               # Monday - Thursday
        if d["dish"]:
            assert d["dish"]["minutes"] <= 50, d
    again = client.post("/api/madplan/suggest", params={"start": _d(0)}).json()
    assert again["filled"] == 0


def test_suggest_without_favourites_uses_the_whole_list(client):
    w = client.post("/api/madplan/suggest", params={"start": _d(0)}).json()
    assert w["filled"] == 7 and w["fromFavorites"] == 0


def test_own_dishes_and_editing_built_in_ones(client):
    mor = _login(client, "mor", "familie-kode-1")
    body = {"name": "Mormors kålpølser", "category": "Danske klassikere", "minutes": 40, "servings": 4,
            "tags": ["hverdag", "rumfart"], "url": "https://example.org/kaal",
            "items": [{"ingredient": "kål_hvid", "grams": 600},
                      {"name": "Kålpølser", "grams": 500, "group": "Kød & fisk"}]}
    d = mor.post("/api/madplan/dishes", json=body).json()
    assert d["own"] and d["tags"] == ["hverdag"] and [i["name"] for i in d["items"]] == ["Hvidkål", "Kålpølser"]
    assert any(i["key"] == "egen-kaalpoelser" for i in mor.get("/api/madplan/ingredients").json())
    assert mor.post("/api/madplan/dishes", json=body).status_code == 400                 # same name
    for bad in ({**body, "name": "X", "items": [{"ingredient": "kål_hvid", "grams": 0}]},
                {**body, "name": "Y", "category": "Rumfart"},
                {**body, "name": "Z", "url": "ftp://x"},
                {**body, "name": ""}):
        assert mor.post("/api/madplan/dishes", json=bad).status_code == 400, bad
    # A built-in dish edited is the family's from then on.
    b = _dish(client, "Boller i karry")
    e = mor.put(f"/api/madplan/dishes/{b['id']}", json={**body, "name": "Boller i karry (mors)",
                                                         "items": [{"ingredient": "porre", "grams": 300}]}).json()
    assert e["edited"] and e["builtin"] and e["name"] == "Boller i karry (mors)"
    from app.core import db
    from app.sections.madplan import madplan
    with db.connect() as con:
        madplan.seed(con)                                                                # a catalogue update
    assert client.get(f"/api/madplan/dishes/{b['id']}").json()["name"] == "Boller i karry (mors)"
    # Hide a built-in one, show it again; delete an own one.
    assert mor.delete(f"/api/madplan/dishes/{b['id']}").json() == {"hidden": True}
    assert all(x["id"] != b["id"] for x in mor.get("/api/madplan/dishes").json()["dishes"])
    assert any(x["id"] == b["id"] for x in mor.get("/api/madplan/dishes", params={"hidden": True}).json()["dishes"])
    mor.post(f"/api/madplan/dishes/{b['id']}/unhide")
    client.put("/api/madplan/day", json={"day": _d(0), "dishId": d["id"]})
    assert mor.delete(f"/api/madplan/dishes/{d['id']}").json() == {"deleted": True}
    day = client.get("/api/madplan/week", params={"start": _d(0)}).json()["days"][0]
    assert day["dish"] is None and day["text"] == "Mormors kålpølser"                   # the day still reads


def test_shopping_list_for_the_planned_days(client):
    frik = _dish(client, "Frikadeller med kartofler og brun sovs")
    karry = _dish(client, "Boller i karry")
    client.put("/api/madplan/day", json={"day": _d(0), "dishId": frik["id"]})
    client.put("/api/madplan/day", json={"day": _d(1), "dishId": karry["id"]})
    client.put("/api/madplan/day", json={"day": _d(2), "text": "Rester"})
    s = client.get("/api/madplan/shopping", params={"start": _d(0)}).json()
    assert s["persons"] == 4 and [x["dish"] for x in s["days"]] == [frik["name"], karry["name"]]
    groups = {g["group"]: {i["name"]: i for i in g["items"]} for g in s["groups"]}
    assert groups["Kød & fisk"]["Hakket svine- og kalvekød"]["grams"] == 1000
    assert groups["Kød & fisk"]["Hakket svine- og kalvekød"]["dishes"] == [frik["name"], karry["name"]]
    assert groups["Mejeri & æg"]["Æg"]["pieces"] == 2.0
    assert [g["group"] for g in s["groups"]] == [g for g in
                                                 ["Frugt & grønt", "Kød & fisk", "Mejeri & æg", "Brød & bageri",
                                                  "Kolonial", "Frost", "Konserves", "Krydderier & sovse"]
                                                 if g in groups]
    assert client.put("/api/madplan/persons", json={"persons": 2}).json() == {"persons": 2}
    half = client.get("/api/madplan/shopping", params={"start": _d(0)}).json()
    meat = next(i for g in half["groups"] for i in g["items"] if i["name"] == "Hakket svine- og kalvekød")
    assert meat["grams"] == 500
    assert client.put("/api/madplan/persons", json={"persons": 0}).status_code == 400
    # From Wednesday: only what is left.
    later = client.get("/api/madplan/shopping", params={"start": _d(0), "frm": _d(1)}).json()
    assert [x["dish"] for x in later["days"]] == [karry["name"]]


# ---- Frida ------------------------------------------------------------------------------------------

FOODS = [  # synthetic values, in the shape of Frida's names
    (1, "Oksekød, hakket, 8-12 % fedt, rå", "Kød", 180, 20.0, 10.5, 0.0, 0.0),
    (2, "Kartofler, rå", "Grøntsager", 77, 2.0, 0.1, 16.0, 1.5),
    (3, "Løg, rå", "Grøntsager", 40, 1.2, 0.1, 8.0, 1.6),
    (4, "Rødløg, rå", "Grøntsager", 42, 1.3, 0.1, 8.5, 1.7),
    (5, "Svine- og kalvekød, hakket, rå", "Kød", 200, 18.0, 14.0, 0.0, 0.0),
    (6, "Æg, høne, hele, rå", "Æg", 140, 12.5, 10.0, 0.5, 0.0),
    (7, "Hvedemel", "Korn", 345, 11.0, 1.5, 70.0, 3.5),
    (8, "Mælk, letmælk, 1,5 % fedt", "Mejeri", 46, 3.5, 1.5, 4.7, 0.0),
    (9, "Porre, rå", "Grøntsager", 31, 1.5, 0.3, 4.5, 2.2),
]


def _frida_xlsx(header_row: int = 2) -> bytes:
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Om data"
    ws.append(["Frida - test"])
    data = wb.create_sheet("Data")
    for _ in range(header_row - 1):
        data.append(["Fødevaredata (syntetisk)"])
    data.append(["FødevareID", "FødevareNavn", "FødevareGruppe", "Energi (kcal)", "Energi (kJ)", "Protein",
                 "Fedt", "Fedtsyrer, mættede", "Kulhydrat, tilgængelig", "Sukkerarter, tilsatte", "Kostfibre"])
    for fid, name, grp, kcal, prot, fat, carb, fib in FOODS:
        data.append([fid, name, grp, kcal, round(kcal * 4.184), prot, fat, 1.0, carb, 0.5, fib])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _frida_long_csv() -> bytes:
    lines = ["FoodID;FoodName;ParameterName;ResVal"]
    for fid, name, _g, kcal, prot, fat, carb, fib in FOODS:
        for p, v in (("Energy (kJ)", round(kcal * 4.184)), ("Protein", prot), ("Fat, total", fat),
                     ("Carbohydrate, available", carb), ("Dietary fibre", fib)):
            lines.append(f"{fid};{name};{p};{str(v).replace('.', ',')}")
    return ("\n".join(lines)).encode("utf-8")


def test_frida_import_matches_and_counts(client):
    assert client.get("/api/madplan/admin/frida").json()["foods"] == 0
    r = client.post("/api/madplan/admin/frida", files={"file": ("Frida.xlsx", _frida_xlsx(), "application/octet-stream")})
    assert r.status_code == 200, r.text
    st = r.json()
    assert st["foods"] == 9 and st["import"]["layout"] == "wide" and st["autoMatched"] >= 7
    assert st["import"]["columns"] == ["carbs", "fat", "fiber", "kcal", "kj", "protein"]
    ing = {i["key"]: i for i in client.get("/api/madplan/admin/ingredients").json()}
    assert ing["kartofler"]["food"] == "Kartofler, rå" and ing["løg"]["food"] == "Løg, rå"
    assert ing["hakket_okse"]["food"] == "Oksekød, hakket, 8-12 % fedt, rå"
    assert ing["hakket_svinekalv"]["food"] == "Svine- og kalvekød, hakket, rå"
    assert ing["rødløg"]["food"] == "Rødløg, rå" and ing["laks"]["food"] is None
    # Nutrition per portion of a dish, and how much of it is known.
    d = client.get(f"/api/madplan/dishes/{_dish(client, 'Boller i karry')['id']}").json()
    n = d["nutrition"]
    assert n["matched"] == 6 and n["items"] == 10
    expected = (500 * 200 + 150 * 40 + 55 * 140 + 70 * 345 + 100 * 46 + 200 * 31) / 100 / 4
    assert abs(n["kcal"] - expected) < 0.2
    porre = next(i for i in d["items"] if i["ingredient"] == "porre")
    assert porre["food"] == "Porre, rå" and porre["kcal"] == 62                         # 200 g × 31 kcal/100 g
    assert next(i for i in d["items"] if i["ingredient"] == "bouillon")["kcal"] is None
    # A match by hand stays through a re-import; "auto" gives it back.
    client.put("/api/madplan/admin/ingredients/løg", json={"fridaId": 4})
    client.post("/api/madplan/admin/frida", files={"file": ("Frida.xlsx", _frida_xlsx(), "application/octet-stream")})
    ing = {i["key"]: i for i in client.get("/api/madplan/admin/ingredients").json()}
    assert ing["løg"]["food"] == "Rødløg, rå" and ing["løg"]["manual"]
    assert client.put("/api/madplan/admin/ingredients/løg", json={"auto": True}).json()["food"] == "Løg, rå"
    assert client.put("/api/madplan/admin/ingredients/løg", json={"fridaId": 999}).status_code == 404
    assert [f["name"] for f in client.get("/api/madplan/admin/foods", params={"q": "løg rå"}).json()] \
        == ["Løg, rå", "Rødløg, rå"]
    unmatched = client.get("/api/madplan/admin/ingredients", params={"only": "unmatched"}).json()
    assert unmatched and all(i["food"] is None for i in unmatched)


def test_frida_long_format_and_bad_files(client):
    r = client.post("/api/madplan/admin/frida", files={"file": ("frida.csv", _frida_long_csv(), "text/csv")})
    assert r.status_code == 200, r.text
    st = r.json()
    assert st["foods"] == 9 and st["import"]["layout"] == "long"
    from app.sections.madplan import madplan
    potato = next(f for f in madplan.search_foods("kartofler"))
    assert potato["kcal"] == round(round(77 * 4.184) / 4.184, 1) and potato["carbs"] == 16.0
    for name, data, why in (("x.csv", b"a;b;c\n1;2;3\n", "food name"),
                            ("x.csv", "Fødevarenavn;Farve\nKartofler;gul\n".encode(), "nutrient"),
                            ("x.xlsx", b"PK\x03\x04garbage", "Excel")):
        r = client.post("/api/madplan/admin/frida", files={"file": (name, data, "text/csv")})
        assert r.status_code == 400 and why in r.json()["detail"], (name, r.text)
    assert client.get("/api/madplan/admin/frida").json()["foods"] == 9            # a refused file changes nothing


# ---- 0.6.1: a recipe from a link -------------------------------------------------------------------

PAGE = """<html><head><title>Testkøkkenet</title>
<script type="application/ld+json">{"@context": "https://schema.org", "@graph": [
 {"@type": "WebPage", "name": "Testkøkkenet"},
 {"@type": ["Recipe"], "name": "Testgryde med kylling &amp; ris",
  "recipeYield": ["4", "4 personer"], "prepTime": "PT15M", "cookTime": "PT1H",
  "recipeCategory": "Aftensmad", "keywords": "gryderet, hverdag",
  "recipeIngredient": ["600 g kyllingebrystfilet", "1 løg, finthakket", "2 fed hvidløg", "1 dåse hakkede tomater",
                       "2 dl piskefløde", "½ tsk salt", "Friskkværnet peber", "3-4 gulerødder", "1 spsk olivenolie",
                       "1 knsp kanel", "Til servering:", "300 g ris", "2 tsk røget paprika"],
  "recipeInstructions": [{"@type": "HowToStep", "text": "Hemmelig fremgangsmåde fra siden"}],
  "image": "https://example.org/billede.jpg"}]}
</script></head><body><h1>Testgryde</h1></body></html>"""


def test_a_recipe_from_a_link_becomes_a_dish_form(client, monkeypatch):
    from app.sections.madplan import recipe_import

    async def fake_fetch(url):
        assert url == "https://opskrifter.example/testgryde"
        return PAGE
    monkeypatch.setattr(recipe_import, "fetch", fake_fetch)
    mor = _login(client, "mor", "familie-kode-1")
    r = mor.post("/api/madplan/import", json={"url": "https://opskrifter.example/testgryde"})
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["name"] == "Testgryde med kylling & ris" and p["minutes"] == 75 and p["servings"] == 4
    assert p["category"] == "Supper & gryder" and p["source"] == "opskrifter.example"
    got = {i["line"]: (i["grams"], i["ingredient"]) for i in p["items"]}
    assert got["600 g kyllingebrystfilet"] == (600, "kyllingebryst")
    assert got["1 løg, finthakket"] == (100, "løg")
    assert got["2 fed hvidløg"] == (10, "hvidløg")
    assert got["1 dåse hakkede tomater"] == (400, "hakkede_tomater")
    assert got["2 dl piskefløde"] == (200, "fløde")
    assert got["3-4 gulerødder"] == (280, "gulerødder")
    assert got["1 spsk olivenolie"] == (15, "olie")
    assert got["2 tsk røget paprika"] == (10, None)                         # a new ingredient when saved
    assert set(p["skipped"]) == {"½ tsk salt", "Friskkværnet peber", "1 knsp kanel", "Til servering:"}
    # The method and the photo stay on the site - only the link comes along.
    assert "Hemmelig fremgangsmåde" not in r.text and "billede.jpg" not in r.text
    # Saved through the ordinary dish form.
    d = mor.post("/api/madplan/dishes", json={
        "name": p["name"], "category": p["category"], "minutes": p["minutes"], "servings": p["servings"],
        "tags": ["hverdag"], "note": "", "url": p["url"],
        "items": [{"ingredient": i["ingredient"], "grams": i["grams"]} if i["ingredient"]
                  else {"name": i["name"], "grams": i["grams"]} for i in p["items"]]}).json()
    assert d["url"] == "https://opskrifter.example/testgryde" and len(d["items"]) == 9


def test_a_link_without_recipe_data_or_to_the_lan_says_why(client, monkeypatch):
    from app.sections.madplan import recipe_import

    async def no_recipe(url):
        return "<html><body>Bare en side</body></html>"
    for url, why in (("ftp://x", "http"), ("http://127.0.0.1:8080/x", "husets eget net"),
                     ("http://192.168.1.10/opskrift", "husets eget net")):
        r = client.post("/api/madplan/import", json={"url": url})
        assert r.status_code == 400 and why in r.json()["detail"], (url, r.text)
    monkeypatch.setattr(recipe_import, "fetch", no_recipe)
    r = client.post("/api/madplan/import", json={"url": "https://opskrifter.example/x"})
    assert r.status_code == 400 and "schema.org/Recipe" in r.json()["detail"]
    sanne = _login(client, "sanne", "pw-sanne-12345", role="user")
    assert sanne.post("/api/madplan/import", json={"url": "https://opskrifter.example/x"}).status_code == 403


def test_line_parsing():
    from app.sections.madplan.recipe_import import minutes, parse_line, servings
    assert minutes("PT1H30M") == 90 and minutes("PT45M") == 45 and minutes("") is None
    assert servings("6 personer") == 6 and servings(["2", "2 pers"]) == 2 and servings(None) == 4
    assert parse_line("1½ kg kartofler")["grams"] == 1500
    assert parse_line("1 bundt persille")["ingredient"] == "persille"
    assert parse_line("8 dl vand") is None and parse_line("Salt og peber") is None


def _fcdb_xlsx() -> bytes:
    """A synthetic workbook in the layout of DTU's FCDB_x.y_Dataset.xlsx."""
    from openpyxl import Workbook
    wb = Workbook()
    rd = wb.active
    rd.title = "Readme"
    rd.append(["Den Danske Fødevaredatabase, version 9.9, Maj 2026 (syntetisk testfil)"])
    food = wb.create_sheet("Food")
    food.append(["X", "Y", "FoodID", "FødevareNavn", "", "", "", "", "", "", "", "FødevareGruppe"])
    for fid, name, grp, *_ in FOODS:
        food.append([None, None, fid, name, None, None, None, None, None, None, None, grp + " (gruppe)"])
    dt = wb.create_sheet("Data_Table")
    dt.append(["FødevareNavn", "FoodName", "FoodID", "Energi (kJ)", "Energi, deklaration (kcal)", "Energi (kcal)",
               "Protein, deklaration", "Protein", "Tilgængelig kulhydrat, deklaration", "Kostfibre", "Fedt"])
    dt.append(["", "", "", "Energy (kJ)", "Energy, declaration (kcal)", "Energy (kcal)", "Protein, declaration",
               "Protein", "Carbohydrate, available, declaration", "Dietary fibre", "Fat"])
    dt.append(["", "", "", "kJ", "kcal", "kcal", "g", "g", "g", "g", "g"])
    dt.append(["", "", "", 355, 359, 356, 317, 218, 318, 999, 141])
    for fid, name, _g, kcal, prot, fat, carb, fib in FOODS:
        # The declaration value is what counts; the plain kcal column has something else on purpose.
        dt.append([name, name + " (en)", fid, round(kcal * 4.184), kcal, kcal + 1000, prot, prot + 50, carb, fib, fat])
    dt.append(["Fødevare uden værdier", "", 99, None, None, None, None, None, None, None, None])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_frida_from_dtus_own_dataset_file(client):
    """DTU Data's FCDB_x.y_Dataset.xlsx: read by ParameterID, groups from Food,
    the version into the credit line (CC BY 4.0) shown with the numbers."""
    r = client.post("/api/madplan/admin/frida", files={"file": ("FCDB_9.9_Dataset.xlsx", _fcdb_xlsx(), "application/octet-stream")})
    assert r.status_code == 200, r.text
    st = r.json()
    assert st["foods"] == 9 and st["import"]["layout"] == "fcdb"
    assert st["import"]["columns"] == ["carbs", "fat", "fiber", "kcal", "protein"]
    assert st["import"]["credit"] == ("Den Danske Fødevaredatabase (fcdb.fooddata.dk), version 9.9, maj 2026, "
                                      "DTU Fødevareinstituttet - CC BY 4.0")
    from app.sections.madplan import madplan
    potato = madplan.search_foods("kartofler")[0]
    assert (potato["kcal"], potato["protein"], potato["carbs"], potato["fiber"], potato["fat"]) == (77, 2.0, 16.0, 1.5, 0.1)
    assert potato["group"] == "Grøntsager (gruppe)"
    d = client.get(f"/api/madplan/dishes/{_dish(client, 'Boller i karry')['id']}").json()
    assert d["nutrition"]["matched"] == 6 and "version 9.9" in d["credit"]


def test_recipe_data_in_the_other_shapes_sites_use():
    """0.6.3 (an Arla link found no recipe): JSON-LD written loosely, microdata,
    a Next.js page's own data - and a page without any says what it got."""
    from app.sections.madplan.recipe_import import ImportError_, find_recipe
    lines = ["1 l mælk", "200 g grødris"]
    loose = ('<script type=application/ld+json; charset=utf-8>//<![CDATA[\n'
             '{"@type": "http://schema.org/Recipe", "name": "Grød", "recipeIngredient": ["1 l mælk"],}\n//]]></script>')
    assert find_recipe(loose)["name"] == "Grød"
    micro = ('<div itemscope itemtype="https://schema.org/Recipe"><h1 itemprop="name">Grød</h1>'
             '<meta itemprop="totalTime" content="PT1H"><ul><li itemprop="recipeIngredient">1 l mælk</li>'
             '<li itemprop="recipeIngredient">200 g grødris</li></ul></div>')
    r = find_recipe(micro)
    assert r["name"] == "Grød" and r["totalTime"] == "PT1H" and r["recipeIngredient"] == lines
    nxt = ('<script id="__NEXT_DATA__" type="application/json">{"props": {"pageProps": {"recipe": '
           '{"title": "Grød", "recipeIngredient": ["1 l mælk", "200 g grødris"]}}}}</script>')
    assert find_recipe(nxt)["recipeIngredient"] == lines
    for page, why in (("<html><head><title>Just a moment...</title></head></html>", "robot-kontrol"),
                      ("<html><head><title>Risengrød | Testsite</title></head><body>x</body></html>",
                       'hed "Risengrød | Testsite"')):
        try:
            find_recipe(page)
            raise AssertionError("no recipe expected")
        except ImportError_ as exc:
            assert why in str(exc), str(exc)


def test_recipe_data_in_cms_shapes():
    """0.6.4 (the Arla page came back whole - 228 kB, right title - but no
    recipe was read): line breaks inside JSON strings, ingredients as
    objects in groups, JSON in a React attribute; and the message says what
    JSON-LD the page had."""
    from app.sections.madplan.recipe_import import ImportError_, find_recipe
    broken = ('<script type="application/ld+json">{"@type": "Recipe", "name": "Grød",\n'
              '"description": "Linje et\nLinje to", "recipeIngredient": ["1 l mælk", "200 g grødris"]}</script>')
    assert find_recipe(broken)["name"] == "Grød"
    props = ('{"recipe": {"title": "Grød", "portions": 4, "cookingTime": 60, "ingredients": ['
             '{"title": "Grød", "ingredients": [{"amount": "1", "unit": "l", "name": "mælk"},'
             '{"amount": 200, "unit": "g", "name": "grødris"}]},'
             '{"title": "Servering", "ingredients": [{"amount": "50", "unit": "g", "name": "smør"}]}]}}')
    import html
    page = f'<div data-react-props="{html.escape(props)}"></div>'
    r = find_recipe(page)
    assert r["recipeIngredient"] == ["1 l mælk", "200 g grødris", "50 g smør"] and r["title"] == "Grød"
    try:
        find_recipe('<html><head><title>Grød | Test</title><script type="application/ld+json">'
                    '{"@type": "WebSite", "name": "Test"}</script></head></html>')
        raise AssertionError("no recipe expected")
    except ImportError_ as exc:
        assert "1 JSON-LD-blok(ke) (WebSite)" in str(exc), str(exc)


def test_cms_recipe_preview(client, monkeypatch):
    import html
    from app.sections.madplan import recipe_import
    props = ('{"recipe": {"title": "Grød", "portions": 6, "cookingTime": 60, "ingredients": ['
             '{"amount": "1", "unit": "l", "name": "mælk"}, {"amount": 200, "unit": "g", "name": "grødris"}]}}')

    async def fake(url):
        return f'<html><head><title>Grød</title></head><body><div data-props="{html.escape(props)}"></div></body></html>'
    monkeypatch.setattr(recipe_import, "fetch", fake)
    p = client.post("/api/madplan/import", json={"url": "https://opskrifter.example/g"}).json()
    assert (p["name"], p["servings"], p["minutes"]) == ("Grød", 6, 60)
    assert [(i["grams"], i["ingredient"]) for i in p["items"]] == [(1000, "mælk"), (200, "risengrød_ris")]


ARLA_LIKE = """<html><head><title>Testgrød | Testsite</title>
<meta property="og:title" content="Testgrød | Testsite"><script>var x = {"ingredients": 1};</script></head>
<body><nav><ul><li>Opskrifter</li><li>2 nyheder</li></ul></nav>
<h1>Testgrød med kanel</h1><div><span>45 min</span></div>
<h2>Ingredienser</h2><h3>Grød</h3>
<table><tr><th>2 dl</th><td>Vand</td></tr><tr><th>180 g</th><td>Grødris (ca. 2¼ dl)</td></tr>
<tr><th>1 liter</th><td>Sødmælk</td></tr><tr><th>¼ tsk</th><td>Groft salt</td></tr>
<tr><th>4 spsk</th><td>Sukker</td></tr><tr><th>2 tsk</th><td>Stødt kanel</td></tr><tr><th>50 g</th><td>Smør</td></tr></table>
<h2>Fremgangsmåde</h2><ol><li>Kog vandet med risene.</li><li>3 minutter senere ...</li></ol></body></html>"""


def test_a_recipe_written_as_plain_html(client, monkeypatch):
    """0.6.5 (Søren's Arla link): no recipe data at all - the rows under
    "Ingredienser" up to "Fremgangsmåde", the h1 as name, "45 min" as time."""
    from app.sections.madplan import recipe_import

    async def fake(url):
        return ARLA_LIKE
    monkeypatch.setattr(recipe_import, "fetch", fake)
    p = client.post("/api/madplan/import", json={"url": "https://opskrifter.example/testgrod"}).json()
    assert (p["name"], p["minutes"], p["servings"], p["plain"], p["servingsGuessed"]) == \
        ("Testgrød med kanel", 45, 4, True, True)
    got = {i["line"]: (i["grams"], i["ingredient"]) for i in p["items"]}
    assert got == {"180 g Grødris (ca. 2¼ dl)": (180, "risengrød_ris"), "1 liter Sødmælk": (1000, "mælk"),
                   "4 spsk Sukker": (60, "sukker"), "2 tsk Stødt kanel": (10, "kanel"), "50 g Smør": (50, "smør")}
    assert set(p["skipped"]) == {"2 dl Vand", "¼ tsk Groft salt"}
    assert not any("Kog vandet" in i["line"] for i in p["items"])                       # the method is not read


def test_plain_html_without_list_rows():
    from app.sections.madplan.recipe_import import find_recipe
    page = ("<h1>Grød</h1><h2>Ingredienser</h2><div class='g'><div>Grød</div>"
            "<div><span>1 liter</span> <span>Sødmælk</span></div><div><span>180 g</span> <span>Grødris</span></div></div>"
            "<h2>Fremgangsmåde</h2><p>3 minutter ...</p>")
    r = find_recipe(page)
    assert r["recipeIngredient"] == ["1 liter Sødmælk", "180 g Grødris"] and r["name"] == "Grød"
