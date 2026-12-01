"""A recipe from a link into Madplan (0.6.1, Søren: "kan vi importere
opskrifter fra valdemarsro?").

One recipe at a time, from a link someone in the family pastes - not a copy
of a whole site. The page's own recipe data (schema.org/Recipe, the JSON-LD
that Valdemarsro, Arla, DK-kogebogen and most recipe sites put in their
pages for search engines) gives the name, time, number of people and the
ingredient lines. Those become a dish form the family checks before saving:

- each ingredient line ("500 g hakket oksekød", "2 dl fløde", "1 løg") is
  turned into grams and matched to Madplan's own ingredients (so the
  shopping list and Frida know it); a line that matches none becomes a new
  ingredient;
- salt, pepper and water are left out, like in the built-in dishes;
- the method and the photos stay on the recipe's own site - the dish keeps
  the link ("Opskriften ↗"), so the site gets the visit and its text is not
  copied.

Nothing is saved here: `preview()` returns the form's contents.
"""
from __future__ import annotations

import html as htmlmod
import json
import re
from fractions import Fraction

import httpx

from app.core import settings as app_settings
from app.core import websearch

from .dishes import CATEGORIES
from .ingredients import INGREDIENTS

MAX_BYTES = 3 * 1024 * 1024
TIMEOUT_S = 12
USER_AGENT = "FamilyLog/0.6 (family meal planner; one recipe at a time)"


class ImportError_(ValueError):
    pass


# ---- fetching ------------------------------------------------------------------------------------

async def fetch(url: str) -> str:
    url = (url or "").strip()
    if not url.startswith(("http://", "https://")):
        raise ImportError_("Linket skal starte med http:// eller https://.")
    s = app_settings.load()
    if not websearch.safe_url(url, s):
        raise ImportError_("Det link kan ikke hentes (ukendt adresse, eller en adresse på husets eget net).")
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_S, follow_redirects=True, max_redirects=4,
                                     headers={"User-Agent": USER_AGENT, "Accept": "text/html"}) as client:
            async with client.stream("GET", url) as resp:
                if resp.status_code >= 400:
                    raise ImportError_(f"Siden svarede {resp.status_code} - findes opskriften stadig?")
                if not websearch.safe_url(str(resp.url), s):
                    raise ImportError_("Siden sendte videre til en adresse, der ikke må hentes.")
                chunks, total = [], 0
                async for chunk in resp.aiter_bytes():
                    chunks.append(chunk)
                    total += len(chunk)
                    if total >= MAX_BYTES:
                        break
    except httpx.HTTPError as exc:
        raise ImportError_(f"Siden kunne ikke hentes ({exc.__class__.__name__}).") from None
    return b"".join(chunks).decode("utf-8", errors="replace")


# ---- the page's recipe data ----------------------------------------------------------------------

_LD = re.compile(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', re.S | re.I)


def _recipes(node) -> list[dict]:
    out = []
    if isinstance(node, list):
        for n in node:
            out += _recipes(n)
    elif isinstance(node, dict):
        t = node.get("@type")
        types = t if isinstance(t, list) else [t]
        if "Recipe" in types:
            out.append(node)
        for key in ("@graph", "mainEntity", "itemListElement"):
            if key in node:
                out += _recipes(node[key])
    return out


def find_recipe(page: str) -> dict:
    for block in _LD.findall(page):
        text = htmlmod.unescape(block.strip()) if "&quot;" in block else block.strip()
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            try:
                data = json.loads(re.sub(r",\s*([}\]])", r"\1", text))    # a trailing comma
            except json.JSONDecodeError:
                continue
        found = _recipes(data)
        if found:
            return found[0]
    raise ImportError_("Siden har ingen opskriftsdata (schema.org/Recipe), som kan læses. "
                       "Skriv retten ind selv og sæt linket på.")


def _text(v) -> str:
    if isinstance(v, list):
        v = v[0] if v else ""
    if isinstance(v, dict):
        v = v.get("name") or v.get("text") or ""
    return " ".join(htmlmod.unescape(re.sub(r"<[^>]+>", " ", str(v or ""))).split())


def minutes(iso: str | None) -> int | None:
    """"PT1H30M" -> 90."""
    m = re.match(r"^P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?", str(iso or "").strip(), re.I)
    if not m or not any(m.groups()):
        return None
    d, h, mi = (int(x or 0) for x in m.groups())
    return d * 1440 + h * 60 + mi


def servings(v) -> int:
    for x in (v if isinstance(v, list) else [v]):
        m = re.search(r"\d+", str(x or ""))
        if m and 0 < int(m.group()) <= 20:
            return int(m.group())
    return 4


# ---- ingredient lines ------------------------------------------------------------------------------

UNITS = {  # unit -> grams per unit (ml taken as g); None: a count, 0: too little to matter
    "g": 1, "gram": 1, "kg": 1000, "ml": 1, "cl": 10, "dl": 100, "l": 1000, "liter": 1000,
    "spsk": 15, "spiseske": 15, "spiseskefuld": 15, "tsk": 5, "teske": 5, "teskefuld": 5,
    "knsp": 0, "knivspids": 0, "nip": 0, "drys": 0,
    "fed": 5, "bundt": 30, "håndfuld": 30, "dåse": 400, "ds": 400, "glas": 350, "pakke": 250, "pk": 250,
    "stk": None, "stk.": None, "styk": None, "skiver": 25, "skive": 25,
}
SKIP = re.compile(r"^(salt|peber|groft salt|flagesalt|havsalt|vand|kogende vand|koldt vand|salt og peber|"
                  r"friskkværnet peber|sort peber|hvid peber)\b", re.I)
_UNICODE_FRACTIONS = {"½": "1/2", "¼": "1/4", "¾": "3/4", "⅓": "1/3", "⅔": "2/3"}
_AMOUNT = re.compile(r"^\s*(\d+\s+\d/\d|\d/\d|\d+(?:[.,]\d+)?)(?:\s*-\s*(\d+(?:[.,]\d+)?))?\s*")


def _amount(s: str) -> tuple[float | None, str]:
    for k, v in _UNICODE_FRACTIONS.items():
        s = s.replace(k, f" {v}")
    m = _AMOUNT.match(s)
    if not m:
        return None, s.strip()
    a = m.group(1).replace(",", ".")
    if " " in a:
        whole, frac = a.split()
        val = float(whole) + float(Fraction(frac))
    elif "/" in a:
        val = float(Fraction(a))
    else:
        val = float(a)
    if m.group(2):                         # "2-3" -> the middle
        val = (val + float(m.group(2).replace(",", "."))) / 2
    return val, s[m.end():].strip()


def _words(s: str) -> list[str]:
    return re.findall(r"[a-zæøå0-9]+", s.lower())


def match_ingredient(name: str) -> dict | None:
    """The Madplan ingredient that fits the line's words best."""
    want = [w for w in _words(name) if w not in ("af", "og", "i", "til", "eller", "evt", "fx", "frisk", "friske",
                                                 "finthakket", "groft", "store", "stor",
                                                 "små", "lille", "skåret", "revet", "fintrevet", "god", "gerne")]
    if not want:
        return None
    best, best_score = None, 0.0
    for ing in INGREDIENTS.values():
        names, keys = _words(ing["name"]), _words(ing["key"].replace("_", " "))

        def fit(w: str) -> float:
            # Exact, or a Danish compound: "olivenolie" is an "olie", "piskefløde" a "fløde".
            # The ingredient's name counts a little more than its key.
            best = 0.0
            for words, exact, part in ((names, 1.0, 0.8), (keys, 0.9, 0.7)):
                for h in words:
                    if h == w:
                        best = max(best, exact)
                    elif len(w) >= 4 and len(h) >= 4 and (w.endswith(h) or h.endswith(w) or h.startswith(w)
                                                          or w.startswith(h)):
                        best = max(best, part)
            return best
        if not fit(want[-1]):              # the last word is the thing itself: "røget paprika" is a paprika
            continue
        hit = sum(fit(w) for w in want)
        score = hit / len(want) + hit / max(1, len(_words(ing["name"]))) * 0.5
        if score > best_score:
            best, best_score = ing, score
    return best if best_score >= 0.6 else None


def parse_line(line: str) -> dict | None:
    """{line, name, grams, ingredient (key or None), matched (name)} - or None
    for a line that is left out (salt, pepper, water, a heading)."""
    line = _text(line)
    if not line or len(line) > 200 or line.endswith(":"):
        return None
    amount, rest = _amount(line)
    unit = None
    m = re.match(r"^([a-zæøå.]+)\s+(.*)$", rest, re.I)
    if m and m.group(1).lower() in UNITS:
        unit, rest = m.group(1).lower(), m.group(2)
    name = re.split(r"\s*[,(]", rest, maxsplit=1)[0].strip() or rest.strip()
    name = re.sub(r"\s+(i|til|uden|med|à|a)\s+.*$", "", name, flags=re.I).strip() or name   # "bacon i tern"
    if not name or SKIP.match(name):
        return None
    ing = match_ingredient(name)
    grams = None
    if amount is not None:
        per = UNITS.get(unit) if unit else None
        if unit and per == 0:
            return None                    # a pinch of something
        if per:
            grams = amount * per
        else:                              # a count: "2 løg", "1 stk peberfrugt"
            piece = ing["piece"] if ing and ing["piece"] else 100
            grams = amount * piece
    if grams is None:
        grams = (ing["piece"] if ing and ing["piece"] else 50)
    grams = max(1, int(round(grams)))
    return {"line": line, "name": name[:80], "grams": grams,
            "ingredient": ing["key"] if ing else None, "matched": ing["name"] if ing else None,
            "group": ing["group"] if ing else "Kolonial"}


def _category(name: str, keys: list[str], recipe: dict) -> str:
    text = " ".join([name, _text(recipe.get("recipeCategory")), _text(recipe.get("keywords"))]).lower()
    meat = {"hakket_okse", "hakket_svinekalv", "hakket_svin", "oksesteg", "oksebryst", "oksegullasch", "bøf",
            "flæskesteg", "svinekam", "koteletter", "mørbrad", "stegeflæsk", "bacon", "medister", "pølser",
            "lammekølle", "hamburgerryg", "skinke"}
    fish = {"torsk", "laks", "rødspætte", "sej", "fiskefars", "rejer", "tun", "sild", "makrel", "røget_laks", "muslinger"}
    chicken = {"kylling_hel", "kyllingebryst", "kyllingelår", "hakket_kylling", "kalkun", "and", "andebryst"}
    ks = set(keys)
    if "vegetar" in text or "vegansk" in text or not (ks & (meat | fish | chicken)) and keys:
        return "Vegetar"
    if "suppe" in text or "gryde" in text:
        return "Supper & gryder"
    if ks & {"spaghetti", "pasta", "lasagneplader"}:
        return "Pasta"
    if ks & chicken:
        return "Kylling"
    if ks & fish:
        return "Fisk"
    return "Kød"


async def preview(url: str) -> dict:
    page = await fetch(url)
    r = find_recipe(page)
    name = _text(r.get("name"))[:120]
    if not name:
        raise ImportError_("Opskriften på siden har intet navn.")
    lines = r.get("recipeIngredient") or r.get("ingredients") or []
    if isinstance(lines, str):
        lines = [x for x in re.split(r"\n|\r", lines) if x.strip()]
    items, skipped = [], []
    for raw in lines[:60]:
        p = parse_line(raw)
        if p is None:
            skipped.append(_text(raw))
        else:
            items.append(p)
    total = minutes(r.get("totalTime")) or ((minutes(r.get("prepTime")) or 0) + (minutes(r.get("cookTime")) or 0)) or 30
    cat = _category(name, [i["ingredient"] for i in items if i["ingredient"]], r)
    assert cat in CATEGORIES
    return {"name": name, "minutes": max(1, min(600, total)), "servings": servings(r.get("recipeYield")),
            "category": cat, "url": url.strip(), "items": items, "skipped": [s for s in skipped if s][:20],
            "source": re.sub(r"^https?://(www\.)?", "", url.strip()).split("/")[0]}
