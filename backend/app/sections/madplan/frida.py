"""Frida - DTU's Danish food composition database - into Madplan (0.6.0).

The administrator downloads Frida's data from fooddata.dk and uploads the
file in the admin app (Madplan → Frida). The importer takes what Frida's
export looks like, without knowing its exact layout in advance:

- Excel (.xlsx) or CSV (; , or tab, Danish or English decimals).
- **Wide**: one row per food, a column per nutrient ("Energi (kcal)",
  "Protein", "Fedt", "Kulhydrat", "Kostfibre" - or the English names).
- **Long**: one row per food and nutrient (food id, food name, parameter
  name, value) - turned into the wide form here.
- The header may be a few rows down; columns are found by their names.
- **DTU's own dataset file** (`FCDB_x.y_Dataset.xlsx` from DTU Data,
  https://doi.org/10.11583/DTU.32312844): the sheet Data_Table with four
  header rows (Danish name, English name, unit, ParameterID) is read by its
  ParameterIDs - the declaration values first (kcal 359, protein 317,
  carbohydrate 318), then the plain ones (356, 218, 172), fat 141 - and the
  food groups come from the sheet Food. Its version (sheet Readme) goes into
  the credit line: the data is CC BY 4.0, so the source is named where the
  numbers are shown.

Only five values per 100 g are kept: kcal, protein, fat, carbohydrate and
fibre (kJ is turned into kcal when kcal is missing). A file without a food
name column or without any of the five is refused, and says what it found.
"""
from __future__ import annotations

import csv
import io
import re

from .words import stem as _stem, tokens

MAX_BYTES = 60 * 1024 * 1024
NUTRIENTS = ("kcal", "protein", "fat", "carbs", "fiber")


class Invalid(ValueError):
    pass


def _norm(s) -> str:
    return " ".join(str(s or "").strip().lower().replace(" ", " ").split())


_ID = re.compile(r"^(f(ø|oe)devare\s?id|f(ø|oe)devarenummer|f(ø|oe)devare nr\.?|food\s?id|foodid|id|nr\.?)$")
_NAME = re.compile(r"^(f(ø|oe)devare\s?navn|f(ø|oe)devarenavn|navn|f(ø|oe)devare|food\s?name|foodname|"
                   r"name|danish name|dansk navn|f(ø|oe)devarenavn \(dansk\))$")
_GROUP = re.compile(r"^(f(ø|oe)devaregruppe|gruppe|food\s?group|foodgroup|group)$")
_PARAM = re.compile(r"^(parameter|parameternavn|parameter\s?name|n(æ|ae)ringsstof|nutrient|component|komponent)$")
_VALUE = re.compile(r"^(v(æ|ae)rdi|value|resval|res\.?\s?val|indhold|content|resultat|result|"
                    r"gennemsnit|mean|v(æ|ae)rdi pr\.? 100 ?g)$")


def _which(name: str) -> str | None:
    """A nutrient column (or parameter name) as one of NUTRIENTS - or kJ."""
    n = _norm(name)
    if "syre" in n or "acid" in n:                       # fedtsyrer, aminosyrer
        return None
    if ("sukker" in n or "sugar" in n) and "kulhydrat" not in n and "carbohydrate" not in n:
        return None
    if ("energi" in n or "energy" in n) and "kcal" in n:
        return "kcal"
    if ("energi" in n or "energy" in n) and "kj" in n:
        return "kj"
    if n.startswith("protein"):
        return "protein"
    if (n.startswith("fedt") or n.startswith("fat") or n.startswith("total fedt") or n == "lipid"
            or n.startswith("fedt, total")):
        return "fat"
    if ("kulhydrat" in n or "carbohydrate" in n) and "fiber" not in n:
        return "carbs"
    if "kostfib" in n or "dietary fib" in n or n.startswith("fiber") or n.startswith("fibre"):
        return "fiber"
    return None


def _num(v) -> float | None:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(" ", "").replace(" ", "")
    if not s or s in ("-", "–", "n.d.", "nd", "NA", "na"):
        return None
    s = s.lstrip("<>~")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    else:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _rows(data: bytes, filename: str) -> list[list]:
    if len(data) > MAX_BYTES:
        raise Invalid("The file is larger than 60 MB.")
    if data[:2] == b"PK" or filename.lower().endswith((".xlsx", ".xlsm")):
        from openpyxl import load_workbook
        try:
            wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        except Exception as exc:
            raise Invalid(f"The Excel file could not be read: {exc}") from None
        try:
            # The sheet with a food-name column and the most rows.
            best: list[list] = []
            for ws in wb.worksheets:
                rows = [list(r) for r in ws.iter_rows(values_only=True)]
                rows = [r for r in rows if any(c not in (None, "") for c in r)]
                if _header_at(rows) is not None and len(rows) > len(best):
                    best = rows
            if not best:
                raise Invalid("No sheet in the Excel file has a food name column "
                              "(Fødevarenavn / FoodName).")
            return best
        finally:
            wb.close()
    for enc in ("utf-8-sig", "cp1252"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    lines = [ln for ln in text[:20_000].splitlines() if ln.strip()][:30]
    return [r for r in csv.reader(io.StringIO(text), delimiter=_delimiter(lines)) if any(c.strip() for c in r)]


def _delimiter(lines: list[str]) -> str:
    """The separator most lines agree on. Not simply the most frequent
    character: Frida's own food names are full of commas ("Oksekød, hakket,
    8-12% fedt, rå"), and a semicolon file was read as a comma file."""
    best, best_score = ";", -1
    for d in (";", "\t", ","):
        counts = [c for c in (ln.count(d) for ln in lines) if c]
        if not counts:
            continue
        mode = max(set(counts), key=counts.count)
        score = counts.count(mode) * 1000 + mode
        if score > best_score:
            best, best_score = d, score
    return best


def _header_at(rows: list[list]) -> int | None:
    for i, r in enumerate(rows[:15]):
        if any(_NAME.match(_norm(c)) for c in r):
            return i
    return None


FCDB_PARAMS = {"kcal": (359, 356), "protein": (317, 218), "carbs": (318, 172), "fat": (141,)}


def _fcdb(data: bytes) -> dict | None:
    """DTU's dataset workbook (sheet Data_Table) - or None when it is not one."""
    from openpyxl import load_workbook
    try:
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception:
        return None
    try:
        if "Data_Table" not in wb.sheetnames:
            return None
        rows = [list(r) for r in wb["Data_Table"].iter_rows(values_only=True)]
        groups: dict[str, str] = {}
        if "Food" in wb.sheetnames:
            food = [list(r) for r in wb["Food"].iter_rows(values_only=True)]
            if food:
                head = [_norm(c) for c in food[0]]
                fi = next((i for i, h in enumerate(head) if h == "foodid"), None)
                gi = next((i for i, h in enumerate(head) if h in ("fødevaregruppe", "foodgroup", "food group")), None)
                if fi is not None and gi is not None:
                    for r in food[1:]:
                        if len(r) > max(fi, gi) and r[fi] is not None:
                            groups[str(r[fi]).strip()] = str(r[gi] or "").strip()
        version = ""
        if "Readme" in wb.sheetnames:
            for r in wb["Readme"].iter_rows(values_only=True):
                m = re.search(r"version\s+([\d.]+),?\s*([A-Za-zæøåÆØÅ]+\s+\d{4})?", " ".join(str(c or "") for c in r), re.I)
                if m:
                    version = m.group(1) + (f", {m.group(2).lower()}" if m.group(2) else "")
                    break
    finally:
        wb.close()
    if len(rows) < 5:
        raise Invalid("The sheet Data_Table has no foods.")
    width = max(len(r) for r in rows)
    rows = [r + [None] * (width - len(r)) for r in rows]
    param_row = rows[3]

    def pid(v):
        try:
            return int(float(v))
        except (TypeError, ValueError):
            return None
    by_id = {pid(v): i for i, v in enumerate(param_row) if pid(v) is not None}
    cols: dict[str, list[int]] = {k: [by_id[p] for p in ids if p in by_id] for k, ids in FCDB_PARAMS.items()}
    # Fibre - and anything the ParameterIDs did not give - by the header names.
    for i in range(width):
        w = _which(f"{rows[0][i] or ''}") or _which(f"{rows[1][i] or ''}")
        if w == "kj":
            continue
        if w and not cols.get(w):
            cols[w] = [i]
    found = sorted(k for k, v in cols.items() if v)
    if not found:
        raise Invalid("Data_Table was found, but none of its columns could be read as energy, protein, fat, "
                      "carbohydrate or fibre.")
    foods = []
    for r in rows[4:]:
        name, fid = r[0], pid(r[2])
        if not name or fid is None:
            continue
        f = {"id": fid, "name": str(name).strip()[:200], "group": groups.get(str(r[2]).strip(), "")[:120]}
        for k in NUTRIENTS:
            f[k] = next((v for v in (_num(r[c]) for c in cols.get(k, [])) if v is not None), None)
        if any(f[k] is not None for k in NUTRIENTS):
            foods.append(f)
    if not foods:
        raise Invalid("Data_Table was found, but no food in it had values that could be read.")
    credit = ("Den Danske Fødevaredatabase (fcdb.fooddata.dk)" + (f", version {version}" if version else "")
              + ", DTU Fødevareinstituttet - CC BY 4.0")
    return {"foods": foods, "layout": "fcdb", "columns": found, "credit": credit, "version": version}


def parse(data: bytes, filename: str = "") -> dict:
    """{"foods": [{id, name, group, kcal, protein, fat, carbs, fiber}], "layout",
    "columns", "credit"} - or Invalid with what was found."""
    if len(data) > MAX_BYTES:
        raise Invalid("The file is larger than 60 MB.")
    if data[:2] == b"PK":
        fcdb = _fcdb(data)
        if fcdb is not None:
            return fcdb
    rows = _rows(data, filename)
    at = _header_at(rows)
    if at is None:
        raise Invalid("No food name column was found (Fødevarenavn / FoodName) in the first rows.")
    head = [_norm(c) for c in rows[at]]
    body = rows[at + 1:]

    def col(pat):
        return next((i for i, h in enumerate(head) if pat.match(h)), None)
    c_id, c_name, c_group = col(_ID), col(_NAME), col(_GROUP)
    c_param, c_value = col(_PARAM), col(_VALUE)
    foods: dict = {}
    if c_param is not None and c_value is not None:
        layout = "long"
        for r in body:
            r = list(r) + [None] * (len(head) - len(r))
            name = str(r[c_name] or "").strip()
            which = _which(r[c_param])
            if not name or not which:
                continue
            fid = r[c_id] if c_id is not None else name
            f = foods.setdefault(str(fid), {"name": name, "group": str(r[c_group] or "").strip()
                                            if c_group is not None else "", "id": fid})
            v = _num(r[c_value])
            if v is not None and which not in f:
                f[which] = v
        found = sorted({k for f in foods.values() for k in f if k in NUTRIENTS or k == "kj"})
    else:
        layout = "wide"
        cols = {}
        for i, h in enumerate(head):
            w = _which(h)
            if w and w not in cols:
                cols[w] = i
        if not cols:
            raise Invalid("No nutrient columns were found - expected e.g. Energi (kcal), Protein, Fedt, "
                          f"Kulhydrat, Kostfibre. The header has: {', '.join(h for h in head if h)[:300]}")
        found = sorted(cols)
        for n, r in enumerate(body):
            r = list(r) + [None] * (len(head) - len(r))
            name = str(r[c_name] or "").strip()
            if not name:
                continue
            fid = r[c_id] if c_id is not None else n + 1
            f = {"id": fid, "name": name,
                 "group": str(r[c_group] or "").strip() if c_group is not None else ""}
            for w, i in cols.items():
                f[w] = _num(r[i])
            foods[str(fid)] = f
    out = []
    for f in foods.values():
        if f.get("kcal") is None and f.get("kj") is not None:
            f["kcal"] = round(f["kj"] / 4.184, 1)
        try:
            fid = int(float(str(f["id"]).strip()))
        except ValueError:
            fid = None
        out.append({"id": fid, "name": f["name"][:200], "group": f["group"][:120],
                    **{k: f.get(k) for k in NUTRIENTS}})
    out = [f for f in out if any(f[k] is not None for k in NUTRIENTS)]
    if not out:
        raise Invalid("The file has food names but no nutrient values that could be read.")
    # Foods without a number in the file get one after the highest.
    top = max([f["id"] for f in out if f["id"] is not None] or [0])
    for f in out:
        if f["id"] is None:
            top += 1
            f["id"] = top
    return {"foods": out, "layout": layout, "columns": found,
            "credit": "Den Danske Fødevaredatabase (Frida), DTU Fødevareinstituttet - CC BY 4.0"}


# ---- matching ingredients to Frida foods ---------------------------------------------------------

# Words in a Frida name that say the food is not the plain, raw thing.
_PROCESSED = {_stem(w) for w in (
    "kogt", "stegt", "friturestegt", "grillstegt", "konserves", "dybfrost", "tørret", "pulver", "chips", "saft",
    "juice", "fastfood", "takeaway", "paneret", "røget", "saltet", "marineret", "syltet", "gravad",
    "koncentreret", "ristet", "pålæg", "frossen", "olieristet", "tørristet", "mix", "varmrøget", "koldrøget")}


_GENERIC = {"uspec", "uspecificeret", "gennemsnit"}


def name_key(name: str) -> tuple:
    """A food's name as its words: "Oksekød, hakket, 8-12% fedt, rå" and
    "Oksekød, hakket, 8-12 % fedt, rå" are the same food."""
    return tuple(tokens(name))


def _stems_of(food: dict) -> list[str]:
    if "_stems" not in food:
        food["_stems"] = [_stem(t) for t in tokens(food["name"])]
    return food["_stems"]


def best_match(name: str, foods: list[dict], whole: bool = False) -> dict | None:
    """The Frida food that fits a name, or None when nothing fits well
    enough (then the administrator picks by hand).

    Two uses. An ingredient of the catalogue names its Frida food exactly
    (ingredients.py); when that name is not in the imported file - another
    version of Frida, or another table - the nearest is found here: the
    food must begin with the same word ("Kartoffel, …") and have most of the
    name's words. And the family's own ingredient ("Sødmælk", "Soltørrede
    tomater") is looked up with whole=True: the food must begin with the
    thing itself and have every word of the name.

    Either way the plain food wins over a processed one - 0.6.x matched on
    any shared word, and kartofler became "Kartoffel, chips (franske
    kartofler)" at 495 kcal."""
    want = [_stem(t) for t in tokens(name)]
    words = [w for w in want if not w[0].isdigit()]
    if not words:
        return None
    heads = [words[-1], words[0]] if whole else [words[0]]      # "røget paprika": paprika is the thing
    best, best_score = None, 0.0
    for head in dict.fromkeys(heads):
        for f in foods:
            have = _stems_of(f)
            if not have or have[0] != head:
                continue
            has = set(have)
            hit = sum(w in has for w in want)
            if whole and hit < len(want):
                continue
            if hit / len(want) < 0.6:
                continue
            extra = [h for h in have if h not in want]
            score = (hit / len(want) - 0.02 * len(extra)
                     + (0.1 if "rå" in has and "rå" not in want else 0)
                     + (0.06 if has & _GENERIC else 0)               # "uspec.", "alle typer": the general one
                     - 0.15 * sum(h in _PROCESSED for h in extra))
            if score > best_score or (score == best_score and best is not None and len(f["name"]) < len(best["name"])):
                best, best_score = f, score
        if best is not None:
            break
    return best
