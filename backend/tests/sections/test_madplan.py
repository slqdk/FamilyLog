"""Madplan (0.6.0): the week's dinners, the built-in Danish dishes, each
person's favourites, suggestions, the shopping list and nutrition from a
(synthetic) Frida file. 0.7.0: ingredients matched by whole names, each
catalogue ingredient's own Frida food, and pictures."""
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

FOODS = [  # Frida's own names for the foods the catalogue names; the values are synthetic
    (1, "Oksekød, hakket, 8-12% fedt, rå", "Oksekød", 180, 20.0, 10.5, 0.0, 0.0),
    (2, "Kartoffel, uspec., rå", "Rod- og knoldgrøntsager", 77, 2.0, 0.1, 16.0, 1.5),
    (3, "Løg, rå", "Rod- og knoldgrøntsager", 40, 1.2, 0.1, 8.0, 1.6),
    (4, "Kartoffel, chips (franske kartofler)", "Chips og snacks", 500, 6.0, 30.0, 50.0, 4.0),
    (5, "Kalv- og svinekød, hakket kalv og flæsk, 15-20% fedt, råt", "Andet kød", 200, 18.0, 14.0, 0.0, 0.0),
    (6, "Æg, høne, skrabehøns, rå", "Friske æg", 140, 12.5, 10.0, 0.5, 0.0),
    (7, "Hvedemel", "Mel og klid", 345, 11.0, 1.5, 70.0, 3.5),
    (8, "Letmælk, konventionel (ikke-økologisk)", "Usyrnede mælkeprodukter", 46, 3.5, 1.5, 4.7, 0.0),
    (9, "Porre, rå", "Blad- og stængelgrøntsager", 31, 1.5, 0.3, 4.5, 2.2),
]


def _frida_xlsx(header_row: int = 2, foods=None) -> bytes:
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
    for fid, name, grp, kcal, prot, fat, carb, fib in (foods or FOODS):
        data.append([fid, name, grp, kcal, round(kcal * 4.184), prot, fat, 1.0, carb, 0.5, fib])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _upload(client, foods=None):
    r = client.post("/api/madplan/admin/frida",
                    files={"file": ("Frida.xlsx", _frida_xlsx(foods=foods), "application/octet-stream")})
    assert r.status_code == 200, r.text
    return r.json()


def _frida_long_csv() -> bytes:
    lines = ["FoodID;FoodName;ParameterName;ResVal"]
    for fid, name, _g, kcal, prot, fat, carb, fib in FOODS:
        for p, v in (("Energy (kJ)", round(kcal * 4.184)), ("Protein", prot), ("Fat, total", fat),
                     ("Carbohydrate, available", carb), ("Dietary fibre", fib)):
            lines.append(f"{fid};{name};{p};{str(v).replace('.', ',')}")
    return ("\n".join(lines)).encode("utf-8")


def test_frida_import_matches_and_counts(client):
    assert client.get("/api/madplan/admin/frida").json()["foods"] == 0
    st = _upload(client)
    assert st["foods"] == 9 and st["import"]["layout"] == "wide" and st["autoMatched"] >= 7
    assert st["import"]["columns"] == ["carbs", "fat", "fiber", "kcal", "kj", "protein"]
    ing = {i["key"]: i for i in client.get("/api/madplan/admin/ingredients").json()}
    # 0.7.0: each ingredient names its Frida food. Before, any shared word counted -
    # and on the real database kartofler became the chips ("franske kartofler").
    assert ing["kartofler"]["food"] == "Kartoffel, uspec., rå" and ing["løg"]["food"] == "Løg, rå"
    assert ing["hakket_okse"]["food"] == "Oksekød, hakket, 8-12% fedt, rå"
    assert ing["hakket_svinekalv"]["food"] == "Kalv- og svinekød, hakket kalv og flæsk, 15-20% fedt, råt"
    assert ing["rødløg"]["food"] == "Løg, rå"                              # Frida has no red onion: the nearest
    assert ing["laks"]["food"] is None and ing["kokosmælk"]["food"] is None
    # Nutrition per portion of a dish, and how much of it is known.
    d = client.get(f"/api/madplan/dishes/{_dish(client, 'Boller i karry')['id']}").json()
    n = d["nutrition"]
    assert n["matched"] == 6 and n["items"] == 10
    # An egg is bought with its shell: 88 % of it is eaten.
    expected = (500 * 200 + 150 * 40 + 55 * 0.88 * 140 + 70 * 345 + 100 * 46 + 200 * 31) / 100 / 4
    assert abs(n["kcal"] - expected) < 0.2
    porre = next(i for i in d["items"] if i["ingredient"] == "porre")
    assert porre["food"] == "Porre, rå" and porre["kcal"] == 62                         # 200 g × 31 kcal/100 g
    assert next(i for i in d["items"] if i["ingredient"] == "bouillon")["kcal"] is None
    # A match by hand stays through a re-import; "auto" gives the named food back.
    client.put("/api/madplan/admin/ingredients/løg", json={"fridaId": 4})
    _upload(client)
    ing = {i["key"]: i for i in client.get("/api/madplan/admin/ingredients").json()}
    assert ing["løg"]["food"] == "Kartoffel, chips (franske kartofler)" and ing["løg"]["manual"]
    assert client.put("/api/madplan/admin/ingredients/løg", json={"auto": True}).json()["food"] == "Løg, rå"
    assert client.put("/api/madplan/admin/ingredients/løg", json={"fridaId": 999}).status_code == 404
    assert [f["name"] for f in client.get("/api/madplan/admin/foods", params={"q": "kartoffel"}).json()] \
        == ["Kartoffel, uspec., rå", "Kartoffel, chips (franske kartofler)"]
    unmatched = client.get("/api/madplan/admin/ingredients", params={"only": "unmatched"}).json()
    assert unmatched and all(i["food"] is None for i in unmatched)


def test_frida_long_format_and_bad_files(client):
    r = client.post("/api/madplan/admin/frida", files={"file": ("frida.csv", _frida_long_csv(), "text/csv")})
    assert r.status_code == 200, r.text
    st = r.json()
    assert st["foods"] == 9 and st["import"]["layout"] == "long"
    from app.sections.madplan import madplan
    potato = next(f for f in madplan.search_foods("uspec"))
    assert potato["kcal"] == round(round(77 * 4.184) / 4.184, 1) and potato["carbs"] == 16.0
    for name, data, why in (("x.csv", b"a;b;c\n1;2;3\n", "food name"),
                            ("x.csv", "Fødevarenavn;Farve\nKartofler;gul\n".encode(), "nutrient"),
                            ("x.xlsx", b"PK\x03\x04garbage", "Excel")):
        r = client.post("/api/madplan/admin/frida", files={"file": (name, data, "text/csv")})
        assert r.status_code == 400 and why in r.json()["detail"], (name, r.text)
    assert client.get("/api/madplan/admin/frida").json()["foods"] == 9            # a refused file changes nothing


def test_another_frida_file_and_the_familys_own_ingredients(client):
    """A file where the catalogue's named food is missing (another version,
    another table): the nearest food that begins with the same word - never
    one that merely shares a word. The family's own ingredient: a food that
    begins with its name and has all its words, or none."""
    other = [
        (11, "Kartoffel, rå", "x", 80, 2.0, 0.1, 17.0, 1.4),
        (12, "Kartoffel, chips (franske kartofler)", "x", 500, 6.0, 30.0, 50.0, 4.0),
        (13, "Æg, høne, hele, rå", "x", 140, 12.5, 10.0, 0.5, 0.0),
        (14, "Mælkebøtte, blade, rå", "x", 45, 2.7, 0.7, 9.0, 3.5),
        (15, "Pad Thai med rejer, takeaway", "x", 146, 8.0, 5.0, 16.0, 1.0),
        (16, "Rygeost, 1 % fedt", "x", 68, 12.0, 1.0, 3.0, 0.0),
        (17, "Tomat, soltørret", "x", 258, 14.0, 3.0, 43.0, 12.0),
        (18, "Paprikachips", "x", 520, 6.0, 31.0, 52.0, 4.0),
    ]
    _upload(client, other)
    ing = {i["key"]: i for i in client.get("/api/madplan/admin/ingredients").json()}
    assert ing["kartofler"]["food"] == "Kartoffel, rå" and ing["æg"]["food"] == "Æg, høne, hele, rå"
    assert ing["mælk"]["food"] is None and ing["rejer"]["food"] is None        # 0.6.x: Mælkebøtte and Pad Thai
    assert ing["soltørrede_tomater"]["food"] == "Tomat, soltørret"
    mor = _login(client, "mor", "familie-kode-1")
    d = mor.post("/api/madplan/dishes", json={
        "name": "Ostemad", "category": "Vegetar", "minutes": 5, "servings": 1,
        "items": [{"name": "Rygeost", "grams": 100}, {"name": "Røget paprika", "grams": 5},
                  {"name": "Kaffefløde", "grams": 50}]}).json()
    got = {i["name"]: i["food"] for i in d["items"]}
    assert got == {"Rygeost": "Rygeost, 1 % fedt", "Røget paprika": None, "Kaffefløde": None}
    groups = {i["name"]: i["group"] for i in d["items"]}
    assert groups == {"Rygeost": "Mejeri & æg", "Røget paprika": "Krydderier & sovse", "Kaffefløde": "Mejeri & æg"}
    assert d["nutrition"]["kcal"] == 68 and d["nutrition"]["matched"] == 1


def test_what_is_bought_but_not_eaten(client):
    """A whole chicken is bought with its bones: the shopping list has all of
    it, the nutrition 65 % (ingredients.EATEN)."""
    _upload(client, [(21, "Kylling, kød og skind, rå", "x", 200, 18.0, 14.0, 0.0, 0.0)])
    d = client.post("/api/madplan/dishes", json={"name": "Kylling og intet andet", "category": "Kylling",
                                                 "minutes": 60, "servings": 4,
                                                 "items": [{"ingredient": "kylling_hel", "grams": 1400}]}).json()
    assert d["nutrition"]["kcal"] == round(1400 * 0.65 * 200 / 100 / 4, 1)
    assert d["items"][0]["kcal"] == round(1400 * 0.65 * 2) and d["items"][0]["eaten"] == 0.65


def test_the_catalogue_update_corrects_what_was_there(client):
    """Migration 3 (0.7.0) on a database from 0.6.x: an ingredient the family
    made themselves that the catalogue now has is merged into it, the wrong
    automatic Frida matches are replaced, and a match set by hand is kept."""
    from app.core import db
    from app.sections.madplan import _m003_catalogue
    _upload(client)
    mor = _login(client, "mor", "familie-kode-1")
    with db.connect() as con:
        # As 0.6.5 left it: the family's own "Sødmælk", and potatoes matched to the chips.
        con.execute("INSERT INTO madplan_ingredients (key, name, grp, piece, hint, builtin) VALUES"
                    " ('egen-soedmaelk', 'sødmælk', 'Kolonial', 0, 'sødmælk', 0)")
        con.execute("UPDATE madplan_ingredients SET frida_id = 4, hint = 'kartofler rå' WHERE key = 'kartofler'")
        con.execute("UPDATE madplan_ingredients SET frida_id = 4, frida_manual = 1 WHERE key = 'porre'")
        dish_id = con.execute(
            "INSERT INTO madplan_dishes (name, category, minutes, tags, servings, created_at, updated_at)"
            " VALUES ('Gammel grød', 'Vegetar', 60, '[]', 4, 'x', 'x')").lastrowid
        con.execute("INSERT INTO madplan_items (dish_id, pos, ingredient, grams) VALUES (?, 0, 'egen-soedmaelk', 1000)",
                    (dish_id,))
        _m003_catalogue(con)
    d = mor.get(f"/api/madplan/dishes/{dish_id}").json()
    assert [(i["ingredient"], i["name"], i["group"]) for i in d["items"]] == [("sødmælk", "Sødmælk", "Mejeri & æg")]
    ing = {i["key"]: i for i in client.get("/api/madplan/admin/ingredients").json()}
    assert "egen-soedmaelk" not in ing
    assert ing["kartofler"]["food"] == "Kartoffel, uspec., rå"
    assert ing["porre"]["food"] == "Kartoffel, chips (franske kartofler)" and ing["porre"]["manual"]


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
  "image": {"@type": "ImageObject", "url": "/billeder/gryde.jpg"}}]}
</script></head><body><h1>Testgryde</h1></body></html>"""


def _jpeg(size=(800, 600), color=(200, 120, 40), fmt="JPEG") -> bytes:
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, fmt)
    return buf.getvalue()


def _site(monkeypatch, page, image=None, expect_image=None):
    """The recipe site, without the net: its page and its picture."""
    from app.sections.madplan import recipe_import
    asked = []

    async def fake_fetch(url):
        return page

    async def fake_image(url):
        asked.append(url)
        if isinstance(image, Exception):
            raise image
        return image
    monkeypatch.setattr(recipe_import, "fetch", fake_fetch)
    monkeypatch.setattr(recipe_import, "fetch_image", fake_image)
    return asked


def _save(c, p, **more):
    return c.post("/api/madplan/dishes", json={
        "name": p["name"], "category": p["category"], "minutes": p["minutes"], "servings": p["servings"],
        "tags": ["hverdag"], "note": "", "url": p["url"],
        "items": [{"ingredient": i["ingredient"], "grams": i["grams"]} if i["ingredient"]
                  else {"name": i["name"], "grams": i["grams"], "group": i["group"]} for i in p["items"]], **more})


def test_a_recipe_from_a_link_becomes_a_dish_form(client, monkeypatch):
    asked = _site(monkeypatch, PAGE, _jpeg())
    mor = _login(client, "mor", "familie-kode-1")
    r = mor.post("/api/madplan/import", json={"url": "https://opskrifter.example/mad/testgryde"})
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
    assert got["1 spsk olivenolie"] == (14, "olivenolie")                   # its own ingredient, 0.92 g per ml
    assert got["2 tsk røget paprika"] == (10, None)                         # a new ingredient when saved
    new = next(i for i in p["items"] if i["ingredient"] is None)
    assert (new["name"], new["group"]) == ("Røget paprika", "Krydderier & sovse")
    assert set(p["skipped"]) == {"½ tsk salt", "Friskkværnet peber", "1 knsp kanel", "Til servering:"}
    # The method stays on the site; the picture comes along (0.7.0), fetched from the page's own address.
    assert "Hemmelig fremgangsmåde" not in r.text
    assert asked == ["https://opskrifter.example/billeder/gryde.jpg"]
    assert p["image"]["from"] == "opskrifter.example" and p["imageError"] == ""
    # Saved through the ordinary dish form.
    d = _save(mor, p).json()
    assert d["url"] == "https://opskrifter.example/mad/testgryde" and len(d["items"]) == 9
    assert d["photo"] is None                                               # the picture was not asked for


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
    potato = madplan.search_foods("uspec")[0]
    assert (potato["kcal"], potato["protein"], potato["carbs"], potato["fiber"], potato["fat"]) == (77, 2.0, 16.0, 1.5, 0.1)
    assert potato["group"] == "Rod- og knoldgrøntsager (gruppe)"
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
             '<meta itemprop="totalTime" content="PT1H"><img itemprop="image" src="/b/groed.jpg">'
             '<ul><li itemprop="recipeIngredient">1 l mælk</li>'
             '<li itemprop="recipeIngredient">200 g grødris</li></ul></div>')
    r = find_recipe(micro)
    assert r["name"] == "Grød" and r["totalTime"] == "PT1H" and r["recipeIngredient"] == lines
    assert r["image"] == "/b/groed.jpg"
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
    props = ('{"recipe": {"title": "Grød", "portions": 6, "cookingTime": 60, "ingredients": ['
             '{"amount": "1", "unit": "l", "name": "mælk"}, {"amount": 200, "unit": "g", "name": "grødris"}]}}')
    _site(monkeypatch, f'<html><head><title>Grød</title></head><body><div data-props="{html.escape(props)}"></div></body></html>')
    p = client.post("/api/madplan/import", json={"url": "https://opskrifter.example/g"}).json()
    assert (p["name"], p["servings"], p["minutes"]) == ("Grød", 6, 60)
    assert [(i["grams"], i["ingredient"]) for i in p["items"]] == [(1000, "mælk"), (200, "risengrød_ris")]
    assert p["image"] is None and p["imageError"] == ""                     # the page names no picture


# A recipe page as Arla writes them - no recipe data, every æ, ø and å as an
# entity (ASP.NET), each ingredient in a table of its own under group
# headings, the method as a plain list under "Sådan gør du", more lists after.
ARLA_LIKE = """<html><head><title>Testgr&#xF8;d med kanel | Testsite</title>
<meta property="og:title" content="Testgr&#xF8;d med kanel | Testsite">
<meta content="/billeder/groed.jpg?width=1200&amp;height=630" property="og:image">
<script>var x = {"ingredients": 1};</script></head>
<body><nav><ul><li>Opskrifter</li><li>2 nyheder</li><li>Log ind</li></ul></nav>
<h1>Testgr&#xF8;d med kanel</h1><div><span>45 min</span></div>
<p>Tilf&#xF8;j ingredienser til din indk&#xF8;bsliste</p>
<h2>Ingredienser</h2><h3>Gr&#xF8;d</h3>
<table><tr><th>2 dl</th><td>Vand</td></tr></table>
<table><tr><th>180 g</th><td>Gr&#xF8;dris (ca. 2&#xBC; dl)</td></tr></table>
<table><tr><th>1 liter</th><td>S&#xF8;dm&#xE6;lk</td></tr></table>
<table><tr><th>&#xBC; tsk</th><td>Groft salt</td></tr></table>
<h3>Kanelsukker</h3>
<table><tr><th>4 spsk</th><td>Sukker</td></tr></table>
<table><tr><th>2 tsk</th><td>St&#xF8;dt kanel</td></tr></table>
<h3>Sm&#xF8;rklat</h3>
<table><tr><th>50 g</th><td>Sm&#xF8;r</td></tr></table>
<h2>S&#xE5;dan g&#xF8;r du</h2><h3>Gr&#xF8;d</h3>
<ul><li>Bring vand i kog i en tykbundet gryde. Tils&#xE6;t ris og kog dem under omr&#xF8;ring i ca. 2 min.</li>
<li>Tils&#xE6;t m&#xE6;lk og bring gr&#xF8;den i kog under omr&#xF8;ring.</li>
<li>Tils&#xE6;t salt og smag til.</li><li>Bland sukker og kanel.</li>
<li>Kom gr&#xF8;den i en varm sk&#xE5;l. Server den med kanelsukker og sm&#xF8;r.</li></ul>
<h2>Tips til opskriften</h2><ul><li>Brug rester af gr&#xF8;den</li><li>Drikkevarer til gr&#xF8;d</li></ul>
<h2>Sp&#xF8;rgsm&#xE5;l og svar</h2><h3>Hvor mange r&#xE6;kker opskriften til?</h3></body></html>"""
ARLA_ITEMS = {"180 g Grødris (ca. 2¼ dl)": (180, "risengrød_ris", "Grødris"),
              "1 liter Sødmælk": (1000, "sødmælk", "Sødmælk"),
              "4 spsk Sukker": (51, "sukker", "Sukker"),
              "2 tsk Stødt kanel": (5, "kanel", "Kanel"),
              "50 g Smør": (50, "smør", "Smør")}


def test_a_recipe_written_as_plain_html(client, monkeypatch):
    """0.6.5 read Søren's Arla link from the page's text - and 0.7.0 reads it
    right: sødmælk is Sødmælk (it had become Letmælk), and the method's
    sentences are not ingredients (three of them were: the heading "Sådan
    gør du" is written with entities, so the list never ended)."""
    asked = _site(monkeypatch, ARLA_LIKE, _jpeg())
    p = client.post("/api/madplan/import", json={"url": "https://opskrifter.example/opskrifter/testgrod/"}).json()
    assert (p["name"], p["minutes"], p["servings"], p["plain"], p["servingsGuessed"]) == \
        ("Testgrød med kanel", 45, 4, True, True)
    assert {i["line"]: (i["grams"], i["ingredient"], i["name"]) for i in p["items"]} == ARLA_ITEMS
    assert set(p["skipped"]) == {"2 dl Vand", "¼ tsk Groft salt"}
    assert not any(i["guessed"] for i in p["items"])
    assert asked == ["https://opskrifter.example/billeder/groed.jpg?width=1200&height=630"]   # og:image


def test_the_method_is_never_read_as_ingredients():
    from app.sections.madplan.recipe_import import find_recipe, parse_line
    want = [x for x in ARLA_ITEMS] + ["2 dl Vand", "¼ tsk Groft salt"]
    # The same page with nothing to go by but the rows themselves: no heading levels, no "Sådan gør du".
    bare = (ARLA_LIKE.replace("<h2>S&#xE5;dan g&#xF8;r du</h2>", "<div>Trin</div>")
            .replace("<h2>Ingredienser</h2>", "<div><span>Ingredienser</span></div>"))
    for page in (ARLA_LIKE, bare):
        assert sorted(find_recipe(page)["recipeIngredient"]) == sorted(want)
    # The list twice on the page (a print copy): once.
    twice = ARLA_LIKE.replace("<h2>S&#xE5;dan", "<table><tr><th>2 dl</th><td>Vand</td></tr></table>" * 0 + "<h2>S&#xE5;dan")
    assert len(find_recipe(twice)["recipeIngredient"]) == 7
    doubled = ("<h1>Grød</h1><h2>Ingredienser</h2><ul><li>1 l mælk</li><li>200 g grødris</li></ul>"
               "<ul><li>1 l mælk</li><li>200 g grødris</li></ul><h2>Fremgangsmåde</h2><ol><li>Kog det.</li></ol>")
    assert find_recipe(doubled)["recipeIngredient"] == ["1 l mælk", "200 g grødris"]
    # Numbered steps, and sentences that came along in a site's recipe data.
    steps = ("<h1>Grød</h1><div>Ingredienser</div><ul><li>1 l mælk</li><li>200 g grødris</li><li>Smør</li></ul>"
             "<ol><li>1. Kog mælken</li><li>2 minutter senere kommes risene i.</li><li>Server</li></ol>")
    assert find_recipe(steps)["recipeIngredient"] == ["1 l mælk", "200 g grødris", "Smør"]
    for sentence in ("Tilsæt salt og smag til.", "Bland sukker og kanel.",
                     "Kom grøden i en varm skål. Server den med kanelsukker og smør."):
        assert parse_line(sentence) is None, sentence
    assert parse_line("1 dl mælk.")["ingredient"] == "mælk"                 # an ingredient with a full stop


def test_plain_html_without_list_rows():
    from app.sections.madplan.recipe_import import find_recipe
    page = ("<h1>Grød</h1><h2>Ingredienser</h2><div class='g'><div>Grød</div>"
            "<div><span>1 liter</span> <span>Sødmælk</span></div><div><span>180 g</span> <span>Grødris</span></div></div>"
            "<h2>Fremgangsmåde</h2><p>3 minutter ...</p>")
    r = find_recipe(page)
    assert r["recipeIngredient"] == ["1 liter Sødmælk", "180 g Grødris"] and r["name"] == "Grød"


def test_a_page_in_another_charset():
    """An older site answers in Windows-1252 / ISO-8859-1: æ, ø and å survive."""
    from app.sections.madplan.recipe_import import _decode
    page = "<html><head><meta charset=\"iso-8859-1\"></head><body>Rødgrød med fløde på</body></html>"
    assert "Rødgrød med fløde på" in _decode(page.encode("cp1252"))
    assert "Rødgrød" in _decode("Rødgrød".encode("cp1252"), "text/html; charset=ISO-8859-1")
    assert "Rødgrød" in _decode("Rødgrød".encode("utf-8"), "text/html")
    assert "Rødgrød" in _decode("Rødgrød".encode("cp1252"), "text/html")    # says nothing, and is not UTF-8


# ---- 0.7.0: ingredients by their whole name --------------------------------------------------------

def _line(text):
    from app.sections.madplan.recipe_import import parse_line
    p = parse_line(text)
    return None if p is None else (p["ingredient"] or "ny: " + p["name"], p["grams"])


def test_an_ingredient_is_matched_on_its_whole_name():
    """Søren, 0.6.5: "Den fik ikke med at der var tale om sødmælk i stedet for
    letmælk." A part of a word is no match: a kind Madplan does not have is a
    new ingredient under its own name."""
    for text, want in {
        "1 liter Sødmælk": ("sødmælk", 1000), "5 dl letmælk": ("mælk", 500), "2 dl mælk": ("mælk", 200),
        "5 dl mælk 1,5 %": ("mælk", 500), "1 dl minimælk": ("minimælk", 100), "2 dl kærnemælk": ("kærnemælk", 200),
        "2½ dl piskefløde": ("fløde", 250), "1,5 dl piskefløde 38%": ("fløde", 150),
        "1 dl kaffefløde": ("ny: Kaffefløde", 100), "2 dl fløde 13 %": ("ny: Fløde 13 %", 200),
        "2 dl havremælk": ("ny: Havremælk", 200), "2 dl mælkechokolade": ("ny: Mælkechokolade", 200),
        "1 rulle smørdej": ("ny: Smørdej", 275), "1 dl rugmel": ("rugmel", 55), "3 spsk mel": ("mel", 27),
        "2 spsk olivenolie": ("olivenolie", 28), "1 spsk rapsolie": ("olie", 14),
        "1 dl cremefraiche 18%": ("creme_fraiche", 100), "2 dl creme fraiche 38 %": ("creme_fraiche_38", 200),
        "2 dl græsk yoghurt": ("skyr", 200), "2 dl græsk yoghurt 10 %": ("ny: Græsk yoghurt 10 %", 200),
        "400 g hakket oksekød": ("hakket_okse", 400), "500 g hakket lammekød": ("ny: Hakket lammekød", 500),
        "500 g hakket kalv og flæsk": ("hakket_svinekalv", 500), "4 lammekoteletter": ("ny: Lammekoteletter", 400),
        "200 g røget makrel": ("ny: Røget makrel", 200), "1 dåse makrel i tomat": ("makrel", 125),
        "2 tsk røget paprika": ("ny: Røget paprika", 10), "1 tsk paprika": ("paprika", 2),
        "1 tsk stødt koriander": ("korianderfrø", 5), "1 potte koriander": ("koriander", 20),
        "100 g blåskimmelost": ("ny: Blåskimmelost", 100), "100 g revet mozzarella": ("ost", 100),
        "2 x 125 g mozzarella": ("mozzarella", 250),
    }.items():
        assert _line(text) == want, text


def test_the_same_thing_in_other_words():
    for text, want in {
        "600 g kyllingebrystfilet": ("kyllingebryst", 600), "2 kyllingebrystfileter": ("kyllingebryst", 300),
        "400 g kylling": ("kyllingebryst", 400), "1 kylling": ("kylling_hel", 1400),
        "1 hel kylling (ca. 1,4 kg)": ("kylling_hel", 1400),
        "800 g kyllingeoverlår uden skind og ben": ("kyllingelår", 800),
        "200 g laksefileter": ("laks", 200), "150 g baconstrimler": ("bacon", 150), "200 g bacon i tern": ("bacon", 200),
        "1 kg oksekød i tern": ("oksegullasch", 1000), "1 gulerod": ("gulerødder", 80),
        "2 store gulerødder": ("gulerødder", 160), "8 små kartofler": ("kartofler", 800),
        "1 rød peberfrugt": ("peberfrugt", 150), "2 skalotteløg, finthakkede": ("skalotteløg", 60),
        "3 fed hvidløg, pressede": ("hvidløg", 15), "1 hvidløgsfed": ("hvidløg", 5),
        "1 stort hvidkålshoved": ("kål_hvid", 1000), "250 g champignoner": ("champignon", 250),
        "2 spsk hakket purløg": ("purløg", 4), "50 g friskrevet parmesan": ("parmesan", 50),
        "1 spsk dijonsennep": ("sennep", 15), "5 dl grøntsagsbouillon": ("bouillon", 500),
        "1 terning hønsebouillon": ("bouillonterning", 10), "2 dl bulgur": ("couscous", 160),
        "300 g basmatiris": ("ris", 300), "200 g frosne hindbær": ("hindbær", 200),
        "saft af 1 citron": ("citron", 100), "1 spsk citronsaft": ("citron", 15),
        "1 glas rødkål": ("rødkål_glas", 700), "1 glas rødbeder": ("rødbeder_syltede", 400),
        "1 dåse tomater": ("hakkede_tomater", 400), "4 tomater": ("tomater", 400),
        "4 æg str. M/L": ("æg", 220), "2 æggeblommer": ("æggeblommer", 36),
        "1 spsk smør eller olie": ("smør", 15), "100 g soltørrede tomater i olie": ("soltørrede_tomater", 100),
        "1 dåse kokosmælk light": ("kokosmælk", 400),
    }.items():
        assert _line(text) == want, text


def test_amounts_become_grams():
    """A dl is not 100 g of everything; a tin, a slice and a bunch weigh what
    that ingredient's usually do; a weight in brackets counts."""
    from app.sections.madplan.recipe_import import parse_line
    for text, want in {
        "2 dl hvedemel": ("mel", 120), "1 dl sukker": ("sukker", 85), "4 spsk sukker": ("sukker", 51),
        "1 dl havregryn": ("havregryn", 35), "3 dl ris": ("ris", 255), "1 dl revet ost": ("ost", 40),
        "2 tsk stødt kanel": ("kanel", 5), "1 stang kanel": ("kanel", 3), "1 spsk honning": ("honning", 21),
        "1 dåse tun": ("tun", 185), "2 dåser tun i vand": ("tun", 370), "1 dåse majs": ("majs", 300),
        "1 dåse hakkede tomater": ("hakkede_tomater", 400),
        "2 dåser flåede tomater (à 400 g)": ("hakkede_tomater", 800),
        "2 kyllingebryster (ca. 300 g)": ("kyllingebryst", 300), "1 dåse (240 g) kikærter": ("kikærter", 240),
        "4 skiver rugbrød": ("rugbrød", 180), "6 skiver parmaskinke": ("lufttørret_skinke", 72),
        "1 pk. bacon i tern": ("bacon", 150), "1 pakke flødeost": ("flødeost", 200), "50 g gær": ("gær", 50),
        "1 bundt dild": ("dild", 30), "1 bundt gulerødder": ("gulerødder", 500),
        "12 lasagneplader": ("lasagneplader", 216), "8 tortillas": ("tortillas", 320),
        "2 cm frisk ingefær": ("ingefær", 20), "1 rød chili": ("chili", 10), "2 nelliker": ("nelliker", 2),
        "ca. 500 g kartofler": ("kartofler", 500), "½ blomkål": ("blomkål", 300), "en halv agurk": ("agurk", 175),
        "1-2 spsk olie": ("olie", 21), "1½ kg kartofler": ("kartofler", 1500), "0,5 l fløde": ("fløde", 500),
    }.items():
        assert _line(text) == want, text
    # No amount on the line: a guess, and it says so.
    for text, want in {"Olie til stegning": ("olie", 15), "Frisk persille": ("persille", 15),
                       "lidt muskatnød": ("muskatnød", 5), "Persille til pynt": ("persille", 15)}.items():
        p = parse_line(text)
        assert (p["ingredient"], p["grams"], p["guessed"]) == (*want, True), text
    assert parse_line("4 lammekoteletter")["guessed"] and not parse_line("4 svinekoteletter")["guessed"]
    # Left out: salt, pepper, water, a pinch, a heading.
    for text in ("¼ tsk Groft salt", "2 dl Vand", "1 knivspids kanel", "Salt og peber", "Friskkværnet peber",
                 "Dressing", "Til servering", "Salt til pastavandet"):
        assert parse_line(text) is None, text


def test_the_catalogue_is_consistent():
    """Every dish is made of ingredients that exist; no name belongs to two
    ingredients (the module refuses that when it loads); and the tables of
    weights only name ingredients that exist."""
    from app.sections.madplan import ingredients as ing
    from app.sections.madplan.dishes import DISHES
    from app.sections.madplan.words import key
    assert len(ing.INGREDIENTS) >= 270 and len(DISHES) >= 170
    for d in DISHES:
        assert all(k in ing.INGREDIENTS for k, _g in d["items"]), d["name"]
    for k, i in ing.INGREDIENTS.items():
        assert ing.ALIASES[key(i["name"])] == k and i["group"] in ing.SHOP_GROUPS
        assert 0 < i["eaten"] <= 1 and 5 <= i["dl"] <= 150
    assert ing.ALIASES[key("Hakkede tomater")] == ing.ALIASES[key("hakket tomat")] == "hakkede_tomater"
    assert key("Kartofler") == key("kartoffel") and key("mandler") == key("Mandel") and key("æble") == key("Æbler")
    assert key("sødmælk") != key("mælk")


def test_the_familys_own_ingredient_is_found_again(client, monkeypatch):
    """An ingredient the family made ("Kaffefløde") is a known one the next
    time a recipe has it; one no dish uses any more is gone from the list."""
    page = ('<script type="application/ld+json">{"@type": "Recipe", "name": "Kaffesovs",'
            ' "recipeIngredient": ["1 dl kaffefløde", "2 spsk mel"]}</script>')
    _site(monkeypatch, page)
    mor = _login(client, "mor", "familie-kode-1")
    p = mor.post("/api/madplan/import", json={"url": "https://opskrifter.example/k"}).json()
    assert [(i["ingredient"], i["name"], i["group"]) for i in p["items"]] == \
        [(None, "Kaffefløde", "Mejeri & æg"), ("mel", "Hvedemel", "Kolonial")]
    d = _save(mor, p).json()
    assert [(i["name"], i["group"]) for i in d["items"]] == [("Kaffefløde", "Mejeri & æg"), ("Hvedemel", "Kolonial")]
    again = mor.post("/api/madplan/import", json={"url": "https://opskrifter.example/k"}).json()
    assert again["items"][0]["ingredient"] == "egen-kaffefloede" and again["items"][0]["matched"] == "Kaffefløde"
    # Typed by hand in other words: the ingredient that is there, not a new one.
    e = mor.post("/api/madplan/dishes", json={"name": "Filet", "category": "Kylling", "minutes": 20, "servings": 2,
                                              "items": [{"name": "kyllingefilet", "grams": 300}]}).json()
    assert [(i["ingredient"], i["name"]) for i in e["items"]] == [("kyllingebryst", "Kyllingebryst")]
    assert mor.delete(f"/api/madplan/dishes/{d['id']}").json() == {"deleted": True}
    assert not any(i["key"] == "egen-kaffefloede" for i in mor.get("/api/madplan/ingredients").json())


# ---- 0.7.0: pictures -------------------------------------------------------------------------------

def test_the_recipes_picture_comes_along(client, monkeypatch):
    """Søren: "og måske også med billede?" - the picture is fetched with the
    recipe, shown in the form, and kept when the dish is saved with it."""
    from PIL import Image
    _site(monkeypatch, PAGE, _jpeg((2400, 1800)))
    mor = _login(client, "mor", "familie-kode-1")
    p = mor.post("/api/madplan/import", json={"url": "https://www.opskrifter.example/mad/testgryde"}).json()
    token = p["image"]["token"]
    shown = mor.get(f"/api/madplan/import/picture/{token}")
    assert shown.status_code == 200 and shown.headers["content-type"] == "image/jpeg"
    assert max(Image.open(io.BytesIO(shown.content)).size) == 1400                      # made small
    d = _save(mor, p, imageToken=token).json()
    assert d["photo"]["from"] == "opskrifter.example" and "photoError" not in d
    full, thumb = mor.get(d["photo"]["url"]), mor.get(d["photo"]["thumb"])
    assert full.status_code == 200 and "immutable" in full.headers["cache-control"]
    assert Image.open(io.BytesIO(full.content)).size == (1400, 1050)
    assert max(Image.open(io.BytesIO(thumb.content)).size) == 360
    assert mor.get(f"/api/madplan/import/picture/{token}").status_code == 404           # no longer pending
    # In the list and on the week too.
    assert _dish(mor, d["name"])["photo"]["thumb"] == d["photo"]["thumb"]
    w = mor.put("/api/madplan/day", json={"day": _d(0), "dishId": d["id"]}).json()
    assert w["days"][0]["dish"]["photo"]["url"] == d["photo"]["url"]
    # Only the family; a made-up token is nothing.
    sanne = _login(client, "sanne", "pw-sanne-12345", role="user")
    assert sanne.get(d["photo"]["url"]).status_code == 403
    assert mor.get("/api/madplan/import/picture/../../etc/passwd").status_code == 404
    assert mor.get("/api/madplan/import/picture/" + "a" * 24).status_code == 404
    # A picture that is gone when the dish is saved: the dish is saved, and says so.
    late = _save(mor, {**p, "name": "Samme ret igen"}, imageToken=token).json()
    assert late["photo"] is None and "hent opskriften igen" in late["photoError"]
    # Deleting the dish takes its files along.
    from app.sections.madplan import photos
    assert len(list(photos.folder().iterdir())) == 2
    mor.delete(f"/api/madplan/dishes/{d['id']}")
    assert list(photos.folder().iterdir()) == []


def test_a_picture_that_cannot_be_fetched_says_why(client, monkeypatch):
    from app.sections.madplan import recipe_import
    for image, why in ((recipe_import.ImportError_("Billedet svarede 404."), "404"),
                       (b"<html>ikke et billede</html>", "kunne ikke læses"),
                       (b"", "tomt")):
        _site(monkeypatch, PAGE, image)
        p = client.post("/api/madplan/import", json={"url": "https://opskrifter.example/mad/testgryde"}).json()
        assert p["image"] is None and why in p["imageError"], p["imageError"]
        assert len(p["items"]) == 9                                                     # the recipe itself came
    # A picture on the house's own net is not fetched (the page may name any address).
    page = PAGE.replace("/billeder/gryde.jpg", "http://192.168.1.10/kamera.jpg")

    async def fake_fetch(url):
        return page
    monkeypatch.undo()
    monkeypatch.setattr(recipe_import, "fetch", fake_fetch)
    p = client.post("/api/madplan/import", json={"url": "https://opskrifter.example/mad/testgryde"}).json()
    assert p["image"] is None and "husets eget net" in p["imageError"]


def test_the_familys_own_picture_of_a_dish(client):
    from PIL import Image
    mor = _login(client, "mor", "familie-kode-1")
    b = _dish(client, "Boller i karry")
    assert b["photo"] is None and mor.get(f"/api/madplan/dishes/{b['id']}/photo").status_code == 404
    # A phone's photo, lying on its side with its GPS position: upright and without it afterwards.
    img = Image.new("RGB", (1600, 1200), (30, 140, 90))
    exif = Image.Exif()
    exif[0x0112] = 6
    exif[0x010F] = "Testkamera"
    buf = io.BytesIO()
    img.save(buf, "JPEG", exif=exif)
    d = mor.post(f"/api/madplan/dishes/{b['id']}/photo", files={"file": ("ret.jpg", buf.getvalue(), "image/jpeg")}).json()
    assert d["photo"]["from"] == "" and d["builtin"] and not d["edited"]                # the dish itself is unchanged
    got = Image.open(io.BytesIO(mor.get(d["photo"]["url"]).content))
    assert got.size == (1050, 1400) and not got.getexif()
    # A PNG with see-through parts; a new picture replaces the old one's files.
    png = io.BytesIO()
    Image.new("RGBA", (300, 200), (0, 0, 0, 0)).save(png, "PNG")
    d2 = mor.post(f"/api/madplan/dishes/{b['id']}/photo", files={"file": ("ret.png", png.getvalue(), "image/png")}).json()
    assert d2["photo"]["url"] != d["photo"]["url"]
    assert Image.open(io.BytesIO(mor.get(d2["photo"]["url"]).content)).getpixel((5, 5)) == (255, 255, 255)
    assert mor.get(d["photo"]["url"]).headers["cache-control"] == "private, no-cache"   # an old address: not for keeps
    from app.sections.madplan import photos
    assert len(list(photos.folder().iterdir())) == 2
    # A catalogue update leaves the picture.
    from app.core import db
    from app.sections.madplan import madplan
    with db.connect() as con:
        madplan.seed(con)
    assert _dish(client, "Boller i karry")["photo"]["url"] == d2["photo"]["url"]
    for name, data, why in (("x.jpg", b"ikke et billede", "kunne ikke læses"), ("x.svg", b"<svg/>", "kunne ikke læses"),
                            ("x.jpg", b"", "tomt")):
        r = mor.post(f"/api/madplan/dishes/{b['id']}/photo", files={"file": (name, data, "image/jpeg")})
        assert r.status_code == 400 and why in r.json()["detail"], r.text
    assert mor.post("/api/madplan/dishes/99999/photo", files={"file": ("x.jpg", _jpeg(), "image/jpeg")}).status_code == 404
    sanne = _login(client, "sanne", "pw-sanne-12345", role="user")
    assert sanne.post(f"/api/madplan/dishes/{b['id']}/photo",
                      files={"file": ("x.jpg", _jpeg(), "image/jpeg")}).status_code == 403
    gone = mor.delete(f"/api/madplan/dishes/{b['id']}/photo").json()
    assert gone["photo"] is None and list(photos.folder().iterdir()) == []


def test_fetching_for_real_from_a_site(client, monkeypatch):
    """The fetching itself, against a small site on this machine (the guard
    against the house's own net is taken off for it): a page in ISO-8859-1,
    the picture behind a redirect, a missing page, a picture too large."""
    import http.server
    import threading
    from app.core import websearch
    from app.sections.madplan import photos
    page = ('<html><head><meta charset="iso-8859-1"><script type="application/ld+json">'
            '{"@type": "Recipe", "name": "Rødgrød med fløde", "recipeYield": "6 personer", "totalTime": "PT40M",'
            ' "image": ["/billede.jpg"], "recipeIngredient": ["500 g jordbær", "2 dl piskefløde", "1 dl sukker"]}'
            '</script></head><body>æøå</body></html>')
    picture = _jpeg((640, 480))

    class Site(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path == "/opskrift":
                body, ctype = page.encode("cp1252"), "text/html; charset=ISO-8859-1"
            elif self.path == "/billede.jpg":
                self.send_response(302)
                self.send_header("Location", "/b/stor.jpg")
                self.end_headers()
                return
            elif self.path == "/b/stor.jpg":
                body, ctype = picture, "image/jpeg"
            else:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        assert client.post("/api/madplan/import", json={"url": base + "/opskrift"}).status_code == 400   # guarded
        monkeypatch.setattr(websearch, "safe_url", lambda url, settings=None: url)
        p = client.post("/api/madplan/import", json={"url": base + "/opskrift"}).json()
        assert (p["name"], p["servings"], p["minutes"]) == ("Rødgrød med fløde", 6, 40)
        assert [(i["ingredient"], i["grams"]) for i in p["items"]] == [("jordbær", 500), ("fløde", 200), ("sukker", 85)]
        assert p["imageError"] == "" and client.get(f"/api/madplan/import/picture/{p['image']['token']}").status_code == 200
        r = client.post("/api/madplan/import", json={"url": base + "/findes-ikke"})
        assert r.status_code == 400 and "404" in r.json()["detail"]
        monkeypatch.setattr(photos, "MAX_BYTES", 1000)
        p = client.post("/api/madplan/import", json={"url": base + "/opskrift"}).json()
        assert p["image"] is None and "større end" in p["imageError"] and len(p["items"]) == 3
    finally:
        server.shutdown()


def test_lines_the_way_recipe_sites_write_them():
    """Shapes seen on Danish recipe pages: units with a full stop, a long note
    after the name, a bracket that is not a weight, a fraction after a space."""
    from app.sections.madplan.recipe_import import find_recipe, parse_line
    for text, want in {
        "1 spsk. olivenolie": ("olivenolie", 14), "1 ½ spsk. god karry": ("karry", 10),
        "2 stk. porre, skyllet og snittet groft": ("porre", 400), "1 ds kokosmælk": ("kokosmælk", 400),
        "220 g aubergine (cirka en halv)": ("aubergine", 220), "1,5 dl grønne linser (tørrede)": ("grønne_linser", 128),
        "500 ml syrlig æblemost": ("æblejuice", 500), "1 stort løg, hakket fint.": ("løg", 100), "2 æg.": ("æg", 110),
        "500 g rodfrugter, pastinak, knoldselleri og gulerødder, skrællet og skåret i tern.": ("ny: Rodfrugter", 500),
    }.items():
        assert _line(text) == want, text
    assert parse_line("500 g rodfrugter, pastinak og gulerødder, skåret i tern.")["group"] == "Frugt & grønt"
    for step in ("2 minutter senere kommes risene i.", "200 grader varmluft i 20 minutter.", "1. Kog mælken"):
        assert parse_line(step) is None, step
    # A page without recipe data where each row's text is there twice (a hidden label), the time is
    # written "55 minutter", and a list of equipment follows the ingredients.
    page = ("<h1>Gryde</h1><div><span>Antal: 6 personer</span><span>Forb. tid: 10 minutter min</span>"
            "<span>Samlet tid: 55 minutter min</span></div><h2>Ingredienser</h2>"
            "<ul><li><span>450 g hakket svinekød</span> <label>450 g hakket svinekød</label></li>"
            "<li>500 g rodfrugter, pastinak og gulerødder, skrællet og skåret i tern.</li>"
            "<li>2 stk. porre, skyllet og snittet groft</li><li>Olie til stegning</li></ul>"
            "<h2>Specialudstyr</h2><ul><li>Støbejernsgryde</li></ul>"
            "<h2>Fremgangsmåde</h2><p>Bland svinekød, æg og løg sammen i en skål.</p>")
    r = find_recipe(page)
    assert r["recipeIngredient"] == ["450 g hakket svinekød", "500 g rodfrugter, pastinak og gulerødder, skrællet og skåret i tern.",
                                     "2 stk. porre, skyllet og snittet groft", "Olie til stegning"]
    assert (r["cookingTime"], r["recipeYield"]) == (55, "6")
    every_line_twice = ("<h2>Ingredienser</h2><ul><li>1 l mælk</li><li>1 l mælk</li><li>200 g grødris</li><li>200 g grødris</li></ul>"
                        "<h2>Fremgangsmåde</h2>")
    assert find_recipe("<h1>Grød</h1>" + every_line_twice)["recipeIngredient"] == ["1 l mælk", "200 g grødris"]
