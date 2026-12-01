"""Madplan (FamilyLog 0.6.0, Søren): the family's dinner plan.

- **The week**: one dinner per day - a dish from the list, or free text -
  with a note. The phone page shows the rest of the week; everyone in the
  family can change it.
- **Dishes**: 170+ built-in Danish dishes (dishes.py) with ingredients for 4,
  plus the family's own. Built-in ones can be edited (then a later catalogue
  update leaves them alone) or hidden.
- **Favourites**: each person's own. "Foreslå" fills the empty days of a week
  from the family's favourites (the most liked first), not repeating what
  was eaten the two weeks before, quick dishes on weekdays.
- **Shopping list** for the planned days, grouped as in the shop, scaled to
  the household's number of people.
- **Nutrition** per portion from Frida (frida.py), once the administrator
  has imported it - until then the page says so. A dish says how many of its
  ingredients have a Frida match. Each catalogue ingredient names its Frida
  food (0.7.0); what is bought but not eaten - a chicken's bones, mussel
  shells - is taken off (ingredients.EATEN).
- **Pictures** (0.7.0): one per dish - the family's own photo, or the
  recipe's from the page the dish was imported from (photos.py).

Who: the family accounts and the administrator. A user account is not part
of the household and is refused.
"""
from __future__ import annotations

import json
import random
import re
import sqlite3
from datetime import date, timedelta

from app.core import db

from . import frida, photos
from .dishes import CATEGORIES, DISHES, TAGS
from .ingredients import INGREDIENTS, SHOP_GROUPS
from .words import key as name_key

FAMILY_ROLES = ("admin", "family")
WEEKDAYS = ["Mandag", "Tirsdag", "Onsdag", "Torsdag", "Fredag", "Lørdag", "Søndag"]
MAX_NAME = 120
MAX_NOTE = 300
MAX_ITEMS = 40
NO_REPEAT_DAYS = 14


class Invalid(ValueError):
    pass


class NotFound(LookupError):
    pass


class Forbidden(PermissionError):
    pass


def require_family(user: dict) -> None:
    if user.get("role") not in FAMILY_ROLES:
        raise Forbidden("Madplanen er familiens - din konto er ikke en del af den.")


def _day(s: str) -> str:
    try:
        return date.fromisoformat(str(s)).isoformat()
    except ValueError:
        raise Invalid("Ugyldig dato.") from None


def monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


# ---- seeding the catalogue -----------------------------------------------------------------------

def seed(con: sqlite3.Connection) -> dict:
    """The built-in ingredients and dishes. New ones are added; a built-in
    dish nobody has edited gets the catalogue's current version; an edited or
    hidden one, and the family's own, are left as they are."""
    now = db.utcnow()
    for ing in INGREDIENTS.values():
        con.execute(
            "INSERT INTO madplan_ingredients (key, name, grp, piece, hint, builtin) VALUES (?,?,?,?,?,1)"
            " ON CONFLICT(key) DO UPDATE SET name=excluded.name, grp=excluded.grp, piece=excluded.piece,"
            " hint=excluded.hint, builtin=1",
            (ing["key"], ing["name"], ing["group"], ing["piece"], ing["hint"]))
        # The family made this ingredient themselves before the catalogue had it
        # (Sødmælk, 0.7.0): their dishes move to the catalogue's one.
        for own in con.execute("SELECT key FROM madplan_ingredients WHERE builtin = 0 AND key <> ?"
                               " AND name = ? COLLATE NOCASE", (ing["key"], ing["name"])).fetchall():
            con.execute("UPDATE madplan_items SET ingredient = ? WHERE ingredient = ?", (ing["key"], own["key"]))
            con.execute("DELETE FROM madplan_ingredients WHERE key = ?", (own["key"],))
    added = 0
    for d in DISHES:
        r = con.execute("SELECT id, edited FROM madplan_dishes WHERE slug = ?", (d["slug"],)).fetchone()
        if r is None:
            cur = con.execute(
                "INSERT INTO madplan_dishes (slug, name, category, minutes, tags, servings, note, url,"
                " builtin, edited, hidden, created_at, updated_at) VALUES (?,?,?,?,?,?, '', '', 1, 0, 0, ?, ?)",
                (d["slug"], d["name"], d["category"], d["minutes"], json.dumps(d["tags"], ensure_ascii=False),
                 d["servings"], now, now))
            dish_id = cur.lastrowid
            added += 1
        elif r["edited"]:
            continue
        else:
            dish_id = r["id"]
            con.execute("UPDATE madplan_dishes SET name=?, category=?, minutes=?, tags=?, servings=? WHERE id=?",
                        (d["name"], d["category"], d["minutes"], json.dumps(d["tags"], ensure_ascii=False),
                         d["servings"], dish_id))
            con.execute("DELETE FROM madplan_items WHERE dish_id = ?", (dish_id,))
        for pos, (key, grams) in enumerate(d["items"]):
            con.execute("INSERT INTO madplan_items (dish_id, pos, ingredient, grams) VALUES (?,?,?,?)",
                        (dish_id, pos, key, grams))
    return {"dishes": added}


# ---- settings ------------------------------------------------------------------------------------

def _meta(con, key: str, default=None):
    r = con.execute("SELECT value FROM madplan_meta WHERE key = ?", (key,)).fetchone()
    return json.loads(r[0]) if r else default


def _set_meta(con, key: str, value) -> None:
    con.execute("INSERT INTO madplan_meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET"
                " value = excluded.value", (key, json.dumps(value, ensure_ascii=False)))


def persons() -> int:
    with db.connect() as con:
        return int(_meta(con, "persons", 4))


def set_persons(n) -> int:
    try:
        n = int(n)
    except (TypeError, ValueError):
        raise Invalid("Antal personer skal være et tal.") from None
    if not 1 <= n <= 20:
        raise Invalid("Antal personer skal være mellem 1 og 20.")
    with db.connect() as con:
        _set_meta(con, "persons", n)
    return n


# ---- nutrition -----------------------------------------------------------------------------------

def _foods_by_key(con) -> dict[str, sqlite3.Row]:
    """ingredient key -> its Frida food row (only matched ones)."""
    rows = con.execute(
        "SELECT i.key, f.* FROM madplan_ingredients i JOIN madplan_foods f ON f.id = i.frida_id").fetchall()
    return {r["key"]: r for r in rows}


def _eaten(key: str) -> float:
    """The share of the bought weight that is eaten (a whole chicken: 65 %)."""
    ing = INGREDIENTS.get(key)
    return ing["eaten"] if ing else 1.0


def _nutrition(items: list[dict], servings: int, foods: dict, have_frida: bool) -> dict | None:
    if not have_frida or not items:
        return None
    total = {k: 0.0 for k in frida.NUTRIENTS}
    known = 0
    for it in items:
        f = foods.get(it["ingredient"])
        if f is None:
            continue
        known += 1
        eaten = _eaten(it["ingredient"])
        for k in frida.NUTRIENTS:
            if f[k] is not None:
                total[k] += it["grams"] * eaten * f[k] / 100
    s = max(1, servings)
    return {**{k: round(v / s, 1) for k, v in total.items()}, "matched": known, "items": len(items)}


# ---- dishes --------------------------------------------------------------------------------------

def _items(con, dish_ids: list[int]) -> dict[int, list[dict]]:
    if not dish_ids:
        return {}
    marks = ",".join("?" * len(dish_ids))
    rows = con.execute(
        f"SELECT it.dish_id, it.ingredient, it.grams, i.name, i.grp, i.piece FROM madplan_items it"
        f" JOIN madplan_ingredients i ON i.key = it.ingredient WHERE it.dish_id IN ({marks})"
        " ORDER BY it.dish_id, it.pos", dish_ids).fetchall()
    out: dict[int, list[dict]] = {}
    for r in rows:
        out.setdefault(r["dish_id"], []).append(
            {"ingredient": r["ingredient"], "name": r["name"], "grams": r["grams"], "group": r["grp"],
             "piece": r["piece"]})
    return out


def _favs(con) -> dict[int, list[dict]]:
    rows = con.execute(
        "SELECT f.dish_id, u.id, u.username, u.name FROM madplan_favorites f JOIN users u ON u.id = f.user_id"
        " ORDER BY u.username").fetchall()
    out: dict[int, list[dict]] = {}
    for r in rows:
        out.setdefault(r["dish_id"], []).append({"id": r["id"], "name": r["name"] or r["username"]})
    return out


def _dish_dto(r, items: list[dict], favs: list[dict], me: int, foods: dict, have_frida: bool,
              full: bool = False) -> dict:
    out = {"id": r["id"], "name": r["name"], "category": r["category"], "minutes": r["minutes"],
           "tags": json.loads(r["tags"] or "[]"), "servings": r["servings"], "builtin": bool(r["builtin"]),
           "own": not r["builtin"], "hidden": bool(r["hidden"]),
           "favorite": any(f["id"] == me for f in favs), "favoredBy": [f["name"] for f in favs],
           "nutrition": _nutrition(items, r["servings"], foods, have_frida),
           "photo": _photo_dto(r)}
    if full:
        out.update(note=r["note"] or "", url=r["url"] or "", edited=bool(r["edited"]),
                   items=[{**it, "food": foods[it["ingredient"]]["name"] if it["ingredient"] in foods else None,
                           # 0.6.3: what each ingredient adds, so a wrong Frida match shows itself
                           "kcal": round(it["grams"] * _eaten(it["ingredient"]) * foods[it["ingredient"]]["kcal"] / 100)
                           if it["ingredient"] in foods and foods[it["ingredient"]]["kcal"] is not None else None,
                           "eaten": _eaten(it["ingredient"])}
                          for it in items])
    return out


def _photo_dto(r) -> dict | None:
    """Where the dish's picture is - the name is in the address, so a new
    picture is a new address and the old one can be cached for good."""
    name = r["photo"]
    if not name:
        return None
    base = f"/api/madplan/dishes/{r['id']}/photo?v={name}"
    return {"url": base, "thumb": base + "&thumb=1", "from": r["photo_from"] or ""}


def _have_frida(con) -> bool:
    return con.execute("SELECT 1 FROM madplan_foods LIMIT 1").fetchone() is not None


def dishes(user: dict, q: str = "", category: str = "", favorites: str = "", hidden: bool = False) -> dict:
    """The dish list. favorites: "" all, "mine", "family" (liked by anyone)."""
    require_family(user)
    with db.connect() as con:
        where, params = ["1=1"], []
        if not hidden:
            where.append("hidden = 0")
        if category:
            where.append("category = ?")
            params.append(category)
        if q.strip():
            for w in q.strip().split()[:5]:
                where.append("(name LIKE ? OR id IN (SELECT dish_id FROM madplan_items it JOIN"
                             " madplan_ingredients i ON i.key = it.ingredient WHERE i.name LIKE ?))")
                params += [f"%{w}%", f"%{w}%"]
        rows = con.execute(f"SELECT * FROM madplan_dishes WHERE {' AND '.join(where)}"
                           " ORDER BY name COLLATE NOCASE", params).fetchall()
        favs = _favs(con)
        if favorites == "mine":
            rows = [r for r in rows if any(f["id"] == user["id"] for f in favs.get(r["id"], []))]
        elif favorites == "family":
            rows = [r for r in rows if favs.get(r["id"])]
        items = _items(con, [r["id"] for r in rows])
        foods, have = _foods_by_key(con), _have_frida(con)
        out = [_dish_dto(r, items.get(r["id"], []), favs.get(r["id"], []), user["id"], foods, have) for r in rows]
    if favorites == "family":
        out.sort(key=lambda d: (-len(d["favoredBy"]), d["name"].lower()))
    return {"dishes": out, "categories": CATEGORIES, "tags": TAGS, "frida": have}


def frida_credit() -> str:
    """The source line the CC BY 4.0 licence asks for, where the numbers are shown."""
    with db.connect() as con:
        info = _meta(con, "frida", None) or {}
    return info.get("credit") or ""


def dish(user: dict, dish_id: int) -> dict:
    require_family(user)
    with db.connect() as con:
        r = con.execute("SELECT * FROM madplan_dishes WHERE id = ?", (dish_id,)).fetchone()
        if r is None:
            raise NotFound("Retten findes ikke.")
        favs = _favs(con).get(dish_id, [])
        out = _dish_dto(r, _items(con, [dish_id]).get(dish_id, []), favs, user["id"],
                        _foods_by_key(con), _have_frida(con), full=True)
        last = con.execute("SELECT MAX(day) FROM madplan_plan WHERE dish_id = ? AND day <= ?",
                           (dish_id, date.today().isoformat())).fetchone()[0]
    out["lastEaten"] = last
    out["credit"] = frida_credit() if out["nutrition"] else ""
    return out


def ingredient_options() -> list[dict]:
    with db.connect() as con:
        rows = con.execute("SELECT key, name, grp, piece FROM madplan_ingredients ORDER BY name COLLATE NOCASE").fetchall()
    return [{"key": r["key"], "name": r["name"], "group": r["grp"], "piece": r["piece"]} for r in rows]


def _clean_dish(body: dict) -> dict:
    name = " ".join(str(body.get("name") or "").split())
    if not name:
        raise Invalid("Retten skal have et navn.")
    if len(name) > MAX_NAME:
        raise Invalid(f"Navnet er for langt (højst {MAX_NAME} tegn).")
    category = body.get("category") or "Danske klassikere"
    if category not in CATEGORIES:
        raise Invalid("Ukendt kategori.")
    try:
        minutes = int(body.get("minutes") or 30)
        servings = int(body.get("servings") or 4)
    except (TypeError, ValueError):
        raise Invalid("Tid og antal personer skal være tal.") from None
    if not 1 <= minutes <= 600 or not 1 <= servings <= 20:
        raise Invalid("Tid skal være 1-600 minutter og antal personer 1-20.")
    tags = [t for t in body.get("tags") or [] if t in TAGS]
    if category == "Vegetar" and "vegetar" not in tags:
        tags.append("vegetar")
    items = body.get("items") or []
    if not isinstance(items, list) or len(items) > MAX_ITEMS:
        raise Invalid(f"Højst {MAX_ITEMS} ingredienser.")
    clean = []
    for it in items:
        key = str(it.get("ingredient") or "").strip()
        new = " ".join(str(it.get("name") or "").split())[:80]
        try:
            grams = int(it.get("grams") or 0)
        except (TypeError, ValueError):
            raise Invalid("Mængden skal være et tal (gram).") from None
        if grams <= 0 or grams > 20000:
            raise Invalid("Mængden skal være 1-20.000 gram.")
        if not key and not new:
            raise Invalid("En ingrediens mangler et navn.")
        group = it.get("group") if it.get("group") in SHOP_GROUPS else ""
        clean.append({"ingredient": key, "name": new, "grams": grams, "group": group})
    note = str(body.get("note") or "").strip()[:2000]
    url = str(body.get("url") or "").strip()[:500]
    if url and not url.startswith(("http://", "https://")):
        raise Invalid("Linket skal starte med http:// eller https://.")
    return {"name": name, "category": category, "minutes": minutes, "servings": servings,
            "tags": tags, "items": clean, "note": note, "url": url,
            "imageToken": str(body.get("imageToken") or "").strip()}


def _ingredient_key(con, it: dict) -> str:
    """An ingredient of the list, or a new one the family typed."""
    if it["ingredient"]:
        if con.execute("SELECT 1 FROM madplan_ingredients WHERE key = ?", (it["ingredient"],)).fetchone() is None:
            raise Invalid("Ukendt ingrediens.")
        return it["ingredient"]
    r = con.execute("SELECT key FROM madplan_ingredients WHERE name = ? COLLATE NOCASE", (it["name"],)).fetchone()
    if r:
        return r["key"]
    from . import recipe_import
    from .dishes import slug
    # Another way of writing one that is there ("Kyllingefilet", "hakket okse") is that one.
    known, _name = recipe_import.match_ingredient(it["name"], own_ingredients(con))
    if known:
        return known["key"]
    key = "egen-" + slug(it["name"])
    foods = [dict(f) for f in con.execute("SELECT * FROM madplan_foods").fetchall()]
    match = frida.best_match(it["name"], foods, whole=True) if foods else None
    con.execute("INSERT OR IGNORE INTO madplan_ingredients (key, name, grp, piece, hint, builtin, frida_id)"
                " VALUES (?,?,?,0,?,0,?)", (key, it["name"], it["group"] or recipe_import.guess_group(it["name"]),
                                            it["name"].lower(), match["id"] if match else None))
    return key


def own_ingredients(con=None) -> dict:
    """The family's own ingredients by their name's key - for the recipe
    import, so a recipe finds "Kaffefløde" the second time."""
    def read(c):
        return {name_key(r["name"]): {"key": r["key"], "name": r["name"], "group": r["grp"], "piece": r["piece"]}
                for r in c.execute("SELECT key, name, grp, piece FROM madplan_ingredients WHERE builtin = 0")}
    if con is not None:
        return read(con)
    with db.connect() as c:
        return read(c)


def _drop_unused_ingredients(con) -> None:
    """A family-made ingredient no dish uses any more is gone from the list."""
    con.execute("DELETE FROM madplan_ingredients WHERE builtin = 0 AND key NOT IN"
                " (SELECT ingredient FROM madplan_items)")


def save_dish(user: dict, body: dict, dish_id: int | None = None) -> dict:
    require_family(user)
    d = _clean_dish(body)
    now = db.utcnow()
    with db.connect() as con:
        clash = con.execute("SELECT id FROM madplan_dishes WHERE name = ? COLLATE NOCASE AND id IS NOT ?",
                            (d["name"], dish_id)).fetchone()
        if clash:
            raise Invalid("Der er allerede en ret med det navn.")
        keys = [_ingredient_key(con, it) for it in d["items"]]
        if dish_id is None:
            cur = con.execute(
                "INSERT INTO madplan_dishes (slug, name, category, minutes, tags, servings, note, url, builtin,"
                " edited, hidden, created_by, created_at, updated_at) VALUES (NULL,?,?,?,?,?,?,?,0,0,0,?,?,?)",
                (d["name"], d["category"], d["minutes"], json.dumps(d["tags"], ensure_ascii=False),
                 d["servings"], d["note"], d["url"], user["id"], now, now))
            dish_id = cur.lastrowid
        else:
            if con.execute("SELECT 1 FROM madplan_dishes WHERE id = ?", (dish_id,)).fetchone() is None:
                raise NotFound("Retten findes ikke.")
            # A built-in dish edited by the family is theirs from now on: a
            # later catalogue update leaves it alone.
            con.execute("UPDATE madplan_dishes SET name=?, category=?, minutes=?, tags=?, servings=?, note=?,"
                        " url=?, edited=1, updated_at=? WHERE id=?",
                        (d["name"], d["category"], d["minutes"], json.dumps(d["tags"], ensure_ascii=False),
                         d["servings"], d["note"], d["url"], now, dish_id))
            con.execute("DELETE FROM madplan_items WHERE dish_id = ?", (dish_id,))
        for pos, (key, it) in enumerate(zip(keys, d["items"])):
            con.execute("INSERT INTO madplan_items (dish_id, pos, ingredient, grams) VALUES (?,?,?,?)",
                        (dish_id, pos, key, it["grams"]))
        _drop_unused_ingredients(con)
    out = dish(user, dish_id)
    if d["imageToken"]:
        # The recipe's picture, shown in the import form (0.7.0). The dish is saved
        # either way; a picture that could not be kept is said, not swallowed.
        try:
            _set_photo_name(dish_id, photos.adopt(d["imageToken"], dish_id), _host(d["url"]))
            out = dish(user, dish_id)
        except photos.NotFound as exc:
            out["photoError"] = str(exc)
    return out


def delete_dish(user: dict, dish_id: int) -> dict:
    """A family dish goes; a built-in one is hidden (it can be shown again)."""
    require_family(user)
    with db.connect() as con:
        r = con.execute("SELECT builtin, photo FROM madplan_dishes WHERE id = ?", (dish_id,)).fetchone()
        if r is None:
            raise NotFound("Retten findes ikke.")
        if r["builtin"]:
            con.execute("UPDATE madplan_dishes SET hidden = 1 WHERE id = ?", (dish_id,))
            return {"hidden": True}
        con.execute("DELETE FROM madplan_dishes WHERE id = ?", (dish_id,))
        _drop_unused_ingredients(con)
    photos.remove(r["photo"])
    return {"deleted": True}


# ---- pictures (0.7.0) -----------------------------------------------------------------------------

def _host(url: str) -> str:
    return re.sub(r"^https?://(www\.)?", "", url or "").split("/")[0][:80]


def _set_photo_name(dish_id: int, name: str | None, source: str = "") -> None:
    with db.connect() as con:
        old = con.execute("SELECT photo FROM madplan_dishes WHERE id = ?", (dish_id,)).fetchone()
        if old is None:
            photos.remove(name)
            raise NotFound("Retten findes ikke.")
        con.execute("UPDATE madplan_dishes SET photo = ?, photo_from = ? WHERE id = ?", (name, source, dish_id))
    if old["photo"] and old["photo"] != name:
        photos.remove(old["photo"])


def set_photo(user: dict, dish_id: int, data: bytes) -> dict:
    """The family's own picture of a dish (a built-in one too)."""
    require_family(user)
    with db.connect() as con:
        if con.execute("SELECT 1 FROM madplan_dishes WHERE id = ?", (dish_id,)).fetchone() is None:
            raise NotFound("Retten findes ikke.")
    try:
        name = photos.store(dish_id, data)
    except photos.Invalid as exc:
        raise Invalid(str(exc)) from None
    _set_photo_name(dish_id, name)
    return dish(user, dish_id)


def remove_photo(user: dict, dish_id: int) -> dict:
    require_family(user)
    _set_photo_name(dish_id, None)
    return dish(user, dish_id)


def photo_file(user: dict, dish_id: int, thumb: bool = False):
    require_family(user)
    with db.connect() as con:
        r = con.execute("SELECT photo FROM madplan_dishes WHERE id = ?", (dish_id,)).fetchone()
    if r is None or not r["photo"]:
        raise NotFound("Intet billede.")
    try:
        return photos.path(r["photo"], thumb)
    except photos.NotFound as exc:
        raise NotFound(str(exc)) from None


def pending_photo(user: dict, token: str, thumb: bool = False):
    """An imported picture before its dish is saved."""
    require_family(user)
    try:
        return photos.pending_file(token, thumb)
    except photos.NotFound as exc:
        raise NotFound(str(exc)) from None


def unhide_dish(user: dict, dish_id: int) -> dict:
    require_family(user)
    with db.connect() as con:
        con.execute("UPDATE madplan_dishes SET hidden = 0 WHERE id = ?", (dish_id,))
    return dish(user, dish_id)


def set_favorite(user: dict, dish_id: int, on: bool) -> dict:
    require_family(user)
    with db.connect() as con:
        if con.execute("SELECT 1 FROM madplan_dishes WHERE id = ?", (dish_id,)).fetchone() is None:
            raise NotFound("Retten findes ikke.")
        if on:
            con.execute("INSERT OR IGNORE INTO madplan_favorites (user_id, dish_id, created_at) VALUES (?,?,?)",
                        (user["id"], dish_id, db.utcnow()))
        else:
            con.execute("DELETE FROM madplan_favorites WHERE user_id = ? AND dish_id = ?", (user["id"], dish_id))
    return {"favorite": bool(on)}


# ---- the week ------------------------------------------------------------------------------------

def week(user: dict, start: str | None = None) -> dict:
    """Monday to Sunday of the week holding `start` (default: this week)."""
    require_family(user)
    first = monday(date.fromisoformat(_day(start)) if start else date.today())
    days = [(first + timedelta(days=i)).isoformat() for i in range(7)]
    with db.connect() as con:
        plan = {r["day"]: r for r in con.execute(
            "SELECT p.*, u.username, u.name AS uname FROM madplan_plan p LEFT JOIN users u ON u.id = p.updated_by"
            " WHERE day BETWEEN ? AND ?", (days[0], days[-1])).fetchall()}
        ids = [p["dish_id"] for p in plan.values() if p["dish_id"]]
        rows = {r["id"]: r for r in con.execute(
            f"SELECT * FROM madplan_dishes WHERE id IN ({','.join('?' * len(ids))})", ids).fetchall()} if ids else {}
        items = _items(con, ids)
        favs = _favs(con)
        foods, have = _foods_by_key(con), _have_frida(con)
    out = []
    for i, d in enumerate(days):
        p = plan.get(d)
        dish_dto = None
        if p is not None and p["dish_id"] in rows:
            dish_dto = _dish_dto(rows[p["dish_id"]], items.get(p["dish_id"], []), favs.get(p["dish_id"], []),
                                 user["id"], foods, have)
        out.append({"day": d, "weekday": WEEKDAYS[i], "dish": dish_dto,
                    "text": (p["text"] if p else "") or "", "note": (p["note"] if p else "") or "",
                    "by": ((p["uname"] or p["username"]) if p and p["username"] else None)})
    return {"start": days[0], "end": days[-1], "today": date.today().isoformat(), "days": out,
            "persons": persons(), "frida": have}


def set_day(user: dict, body: dict) -> dict:
    require_family(user)
    day = _day(body.get("day"))
    dish_id = body.get("dishId")
    text = " ".join(str(body.get("text") or "").split())[:MAX_NAME]
    note = str(body.get("note") or "").strip()[:MAX_NOTE]
    with db.connect() as con:
        if dish_id is not None:
            r = con.execute("SELECT name FROM madplan_dishes WHERE id = ?", (dish_id,)).fetchone()
            if r is None:
                raise NotFound("Retten findes ikke.")
            text = r["name"]               # kept, so the day still reads if the dish is deleted
        if dish_id is None and not text and not note:
            con.execute("DELETE FROM madplan_plan WHERE day = ?", (day,))
        else:
            con.execute(
                "INSERT INTO madplan_plan (day, dish_id, text, note, updated_by, updated_at) VALUES (?,?,?,?,?,?)"
                " ON CONFLICT(day) DO UPDATE SET dish_id=excluded.dish_id, text=excluded.text, note=excluded.note,"
                " updated_by=excluded.updated_by, updated_at=excluded.updated_at",
                (day, dish_id, text, note, user["id"], db.utcnow()))
    return week(user, day)


def suggest(user: dict, start: str | None = None, seed_value: int | None = None) -> dict:
    """Fill the empty days of the week (from today on) from the family's
    favourites - the most liked first, never one eaten in the two weeks
    before or already this week, quick on weekdays, not the same category two
    days in a row. Too few favourites: the rest from the whole list."""
    require_family(user)
    first = monday(date.fromisoformat(_day(start)) if start else date.today())
    today = date.today()
    days = [first + timedelta(days=i) for i in range(7)]
    rng = random.Random(seed_value if seed_value is not None else first.toordinal())
    with db.connect() as con:
        plan = {r["day"]: r for r in con.execute(
            "SELECT * FROM madplan_plan WHERE day BETWEEN ? AND ?",
            ((first - timedelta(days=NO_REPEAT_DAYS)).isoformat(), days[-1].isoformat())).fetchall()}
        used = {p["dish_id"] for p in plan.values() if p["dish_id"]}
        rows = con.execute("SELECT * FROM madplan_dishes WHERE hidden = 0").fetchall()
        favs = _favs(con)
        filled, from_fav = 0, 0
        prev_cat = None
        for d in days:
            iso = d.isoformat()
            if iso in plan:
                prev_cat = None
                continue
            if d < today:
                continue
            weekend = d.weekday() >= 5 or d.weekday() == 4

            def fits(r) -> bool:
                tags = json.loads(r["tags"] or "[]")
                if r["id"] in used or r["category"] == prev_cat:
                    return False
                if not weekend and (r["minutes"] > 50 or "fest" in tags and "hverdag" not in tags):
                    return False
                return True
            liked = [r for r in rows if favs.get(r["id"]) and fits(r)]
            pick = None
            if liked:
                weights = [len(favs[r["id"]]) ** 2 for r in liked]
                pick = rng.choices(liked, weights=weights, k=1)[0]
                from_fav += 1
            else:
                pool = [r for r in rows if fits(r) and
                        ("weekend" if weekend else "hverdag") in json.loads(r["tags"] or "[]")]
                if pool:
                    pick = rng.choice(pool)
            if pick is None:
                continue
            con.execute("INSERT INTO madplan_plan (day, dish_id, text, note, updated_by, updated_at)"
                        " VALUES (?,?,?,'',?,?)", (iso, pick["id"], pick["name"], user["id"], db.utcnow()))
            used.add(pick["id"])
            prev_cat = pick["category"]
            filled += 1
    return {**week(user, first.isoformat()), "filled": filled, "fromFavorites": from_fav}


# ---- shopping list -------------------------------------------------------------------------------

def shopping(user: dict, start: str | None = None, from_day: str | None = None) -> dict:
    """Everything the planned dishes of the week need - from `from_day`
    (default today, or the week's Monday for a later week) - scaled to the
    household's number of people, grouped as in the shop."""
    require_family(user)
    first = monday(date.fromisoformat(_day(start)) if start else date.today())
    last = first + timedelta(days=6)
    frm = date.fromisoformat(_day(from_day)) if from_day else max(first, date.today())
    n = persons()
    with db.connect() as con:
        rows = con.execute(
            "SELECT p.day, p.dish_id, d.name, d.servings FROM madplan_plan p JOIN madplan_dishes d ON d.id = p.dish_id"
            " WHERE p.day BETWEEN ? AND ? ORDER BY p.day", (frm.isoformat(), last.isoformat())).fetchall()
        items = _items(con, list({r["dish_id"] for r in rows}))
    need: dict[str, dict] = {}
    for r in rows:
        factor = n / max(1, r["servings"])
        for it in items.get(r["dish_id"], []):
            e = need.setdefault(it["ingredient"], {"name": it["name"], "group": it["group"], "grams": 0.0,
                                                   "piece": it["piece"], "dishes": []})
            e["grams"] += it["grams"] * factor
            if r["name"] not in e["dishes"]:
                e["dishes"].append(r["name"])
    groups = []
    for g in SHOP_GROUPS:
        lines = []
        for e in sorted((e for e in need.values() if e["group"] == g), key=lambda e: e["name"].lower()):
            grams = int(round(e["grams"] / 10) * 10) or int(round(e["grams"]))
            lines.append({"name": e["name"], "grams": grams,
                          "pieces": round(e["grams"] / e["piece"], 1) if e["piece"] else None,
                          "dishes": e["dishes"]})
        if lines:
            groups.append({"group": g, "items": lines})
    return {"from": frm.isoformat(), "to": last.isoformat(), "persons": n,
            "days": [{"day": r["day"], "dish": r["name"]} for r in rows], "groups": groups}


# ---- Frida (administrator) ------------------------------------------------------------------------

def frida_status() -> dict:
    with db.connect() as con:
        n = con.execute("SELECT COUNT(*) FROM madplan_foods").fetchone()[0]
        info = _meta(con, "frida", None)
        total = con.execute("SELECT COUNT(*) FROM madplan_ingredients").fetchone()[0]
        matched = con.execute("SELECT COUNT(*) FROM madplan_ingredients i JOIN madplan_foods f"
                              " ON f.id = i.frida_id").fetchone()[0]
    return {"foods": n, "import": info, "ingredients": total, "matched": matched}


def import_frida(data: bytes, filename: str) -> dict:
    try:
        parsed = frida.parse(data, filename)
    except frida.Invalid as exc:
        raise Invalid(str(exc)) from None
    foods = parsed["foods"]
    with db.connect() as con:
        con.execute("DELETE FROM madplan_foods")
        con.executemany(
            "INSERT OR REPLACE INTO madplan_foods (id, name, grp, kcal, protein, fat, carbs, fiber)"
            " VALUES (:id, :name, :group, :kcal, :protein, :fat, :carbs, :fiber)", foods)
        matched = _auto_match(con)
        info = {"file": filename[:200], "foods": len(foods), "layout": parsed["layout"],
                "columns": parsed["columns"], "credit": parsed.get("credit", ""), "at": db.utcnow()}
        _set_meta(con, "frida", info)
    return {**frida_status(), "autoMatched": matched}


def _frida_for(ing, foods: list[dict], by_name: dict) -> dict | None:
    """The Frida food of one ingredient. A catalogue ingredient names its
    food (ingredients.py): that food when the file has it, else the nearest
    by that name - and none at all for one the catalogue says Frida has
    nothing for. The family's own ingredient: a food that begins with its
    name and has all its words."""
    if ing["builtin"]:
        pin = ing["hint"]
        if not pin:
            return None
        return by_name.get(frida.name_key(pin)) or frida.best_match(pin, foods)
    return frida.best_match(ing["name"], foods, whole=True)


def _auto_match(con) -> int:
    """Every ingredient not matched by hand gets its Frida food."""
    foods = [dict(f) for f in con.execute("SELECT * FROM madplan_foods").fetchall()]
    by_name = {}
    for f in foods:
        by_name.setdefault(frida.name_key(f["name"]), f)
    n = 0
    for ing in con.execute("SELECT key, hint, name, builtin FROM madplan_ingredients"
                           " WHERE frida_manual = 0").fetchall():
        m = _frida_for(ing, foods, by_name) if foods else None
        con.execute("UPDATE madplan_ingredients SET frida_id = ? WHERE key = ?", (m["id"] if m else None, ing["key"]))
        n += bool(m)
    return n


def ingredients_admin(only: str = "") -> list[dict]:
    with db.connect() as con:
        rows = con.execute(
            "SELECT i.*, f.name AS food, f.kcal, (SELECT COUNT(*) FROM madplan_items it WHERE it.ingredient = i.key)"
            " AS used FROM madplan_ingredients i LEFT JOIN madplan_foods f ON f.id = i.frida_id"
            " ORDER BY i.name COLLATE NOCASE").fetchall()
    out = [{"key": r["key"], "name": r["name"], "group": r["grp"], "builtin": bool(r["builtin"]),
            # A catalogue ingredient's hint is the Frida food it names; the family's own have none.
            "hint": r["hint"] if r["builtin"] else "", "fridaId": r["frida_id"],
            "food": r["food"], "kcal": r["kcal"], "manual": bool(r["frida_manual"]), "used": r["used"]}
           for r in rows]
    if only == "unmatched":
        out = [x for x in out if not x["food"]]
    return out


def set_match(key: str, food_id: int | None) -> dict:
    with db.connect() as con:
        if con.execute("SELECT 1 FROM madplan_ingredients WHERE key = ?", (key,)).fetchone() is None:
            raise NotFound("Ukendt ingrediens.")
        if food_id is not None and con.execute("SELECT 1 FROM madplan_foods WHERE id = ?",
                                               (food_id,)).fetchone() is None:
            raise NotFound("Den Frida-fødevare findes ikke.")
        # None by hand = "no match" on purpose; a re-import leaves it alone.
        con.execute("UPDATE madplan_ingredients SET frida_id = ?, frida_manual = 1 WHERE key = ?", (food_id, key))
    return next(x for x in ingredients_admin() if x["key"] == key)


def reset_match(key: str) -> dict:
    """Back to the automatic match."""
    with db.connect() as con:
        con.execute("UPDATE madplan_ingredients SET frida_manual = 0 WHERE key = ?", (key,))
        r = con.execute("SELECT hint, name, builtin FROM madplan_ingredients WHERE key = ?", (key,)).fetchone()
        if r is None:
            raise NotFound("Ukendt ingrediens.")
        foods = [dict(f) for f in con.execute("SELECT * FROM madplan_foods").fetchall()]
        by_name = {}
        for f in foods:
            by_name.setdefault(frida.name_key(f["name"]), f)
        m = _frida_for(r, foods, by_name) if foods else None
        con.execute("UPDATE madplan_ingredients SET frida_id = ? WHERE key = ?", (m["id"] if m else None, key))
    return next(x for x in ingredients_admin() if x["key"] == key)


def search_foods(q: str, limit: int = 30) -> list[dict]:
    words = [w for w in q.strip().split()[:5] if w]
    if not words:
        return []
    with db.connect() as con:
        rows = con.execute(
            "SELECT * FROM madplan_foods WHERE " + " AND ".join("name LIKE ?" for _ in words)
            + " ORDER BY LENGTH(name) LIMIT ?", [f"%{w}%" for w in words] + [limit]).fetchall()
    return [{"id": r["id"], "name": r["name"], "group": r["grp"], "kcal": r["kcal"], "protein": r["protein"],
             "fat": r["fat"], "carbs": r["carbs"], "fiber": r["fiber"]} for r in rows]


def today_dish() -> dict | None:
    """For the front page tile: tonight's dinner."""
    with db.connect() as con:
        r = con.execute("SELECT text FROM madplan_plan WHERE day = ?", (date.today().isoformat(),)).fetchone()
    return {"text": r["text"]} if r and r["text"] else None
