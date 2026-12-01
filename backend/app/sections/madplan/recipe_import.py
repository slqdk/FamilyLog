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
# A browser's own header: several recipe sites hand an unknown client a page
# without its recipe data (0.6.3, an Arla link came back without any).
USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/131.0.0.0 Safari/537.36")
HEADERS = {"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
           "Accept-Language": "da-DK,da;q=0.9,en;q=0.8"}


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
                                     headers=HEADERS) as client:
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

_LD = re.compile(r'<script[^>]*\btype\s*=\s*["\']?application/ld\+json[^>]*>(.*?)</script>', re.S | re.I)
_JSON_SCRIPT = re.compile(r'<script[^>]*(?:type\s*=\s*["\']?application/json|id\s*=\s*["\']__NEXT_DATA__)[^>]*>(.*?)</script>',
                          re.S | re.I)
_JSON_ATTR = re.compile(r'\bdata-[\w-]+\s*=\s*\'(\{.*?\})\'|\bdata-[\w-]+\s*=\s*"(\{[^"]*\})"', re.S)
_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.S | re.I)


def _recipes(node) -> list[dict]:
    out = []
    if isinstance(node, list):
        for n in node:
            out += _recipes(n)
    elif isinstance(node, dict):
        t = node.get("@type")
        types = t if isinstance(t, list) else [t]
        if any(str(x).rsplit("/", 1)[-1].rsplit(":", 1)[-1] == "Recipe" for x in types if x):
            out.append(node)
        for key in ("@graph", "mainEntity", "itemListElement"):
            if key in node:
                out += _recipes(node[key])
    return out


def _json(block: str):
    text = block.strip()
    text = re.sub(r"^(<!--|//\s*<!\[CDATA\[|<!\[CDATA\[)", "", text).strip()
    text = re.sub(r"(-->|//\s*\]\]>|\]\]>)$", "", text).strip()
    if "&quot;" in text and '"' not in text:
        text = htmlmod.unescape(text)
    for attempt in (text, re.sub(r",\s*([}\]])", r"\1", text)):      # a trailing comma
        try:
            # strict=False: line breaks inside strings, which many CMSs write (0.6.4).
            return json.loads(attempt, strict=False)
        except json.JSONDecodeError:
            continue
    return None


def _line_of(item) -> str:
    """An ingredient given as an object ({amount, unit, name} and the like) as one line."""
    if isinstance(item, str):
        return item
    if not isinstance(item, dict):
        return ""
    parts = []
    for keys in (("amount", "quantity", "qty", "value", "antal", "maengde", "mængde"),
                 ("unit", "unitName", "enhed", "measure"),
                 ("name", "ingredient", "ingredientName", "text", "title", "navn", "description")):
        for k in keys:
            v = item.get(k)
            if isinstance(v, dict):
                v = v.get("name") or v.get("text") or v.get("value")
            if v not in (None, "") and not isinstance(v, (list, dict)):
                parts.append(str(v))
                break
    return " ".join(parts)


def _with_ingredients(node, depth: int = 0):
    """A recipe-like object anywhere in a site's own page data (Next.js, React
    props and the like): one with a list of ingredient lines - strings, or
    objects with an amount, unit and name."""
    if depth > 40:
        return None
    if isinstance(node, dict):
        lines = (node.get("recipeIngredient") or node.get("recipeIngredients") or node.get("ingredients")
                 or node.get("ingredientList"))
        if isinstance(lines, list) and lines:
            flat = []
            for x in lines:
                # Groups: {"title": "Til sovs", "ingredients": [...]}
                inner = x.get("ingredients") or x.get("items") if isinstance(x, dict) else None
                flat += inner if isinstance(inner, list) else [x]
            texts = [s for s in (_line_of(x).strip() for x in flat) if s]
            if len(texts) >= 2 and sum(bool(re.search(r"[a-zæøå]", s, re.I)) for s in texts) >= 2:
                return {**node, "recipeIngredient": texts}
        for v in node.values():
            if isinstance(v, (dict, list)):
                found = _with_ingredients(v, depth + 1)
                if found is not None:
                    return found
    elif isinstance(node, list):
        for v in node[:500]:
            found = _with_ingredients(v, depth + 1)
            if found is not None:
                return found
    return None


_ITEMPROP = re.compile(r'<(\w+)([^>]*\bitemprop\s*=\s*["\']([\w]+)["\'][^>]*)>(.*?)</\1>', re.S | re.I)
_VOID_ITEMPROP = re.compile(r'<(?:meta|link)\b([^>]*\bitemprop\s*=\s*["\']([\w]+)["\'][^>]*)/?>', re.I)
_CONTENT = re.compile(r'\bcontent\s*=\s*["\']([^"\']*)["\']', re.I)


def _microdata(page: str) -> dict | None:
    """schema.org/Recipe written as microdata (itemprop=...) instead of JSON-LD."""
    if not re.search(r'itemtype\s*=\s*["\'][^"\']*schema\.org/Recipe', page, re.I):
        return None
    out: dict = {"recipeIngredient": []}
    found = [(attrs, prop, "") for attrs, prop in _VOID_ITEMPROP.findall(page)]
    found += [(attrs, prop, inner) for _tag, attrs, prop, inner in _ITEMPROP.findall(page)]
    for attrs, prop, inner in found:
        m = _CONTENT.search(attrs)
        value = m.group(1) if m else _text(inner)
        if prop in ("recipeIngredient", "ingredients"):
            out["recipeIngredient"].append(value)
        elif prop in ("name", "recipeYield", "totalTime", "prepTime", "cookTime", "recipeCategory", "keywords") \
                and prop not in out:
            out[prop] = value
    return out if out["recipeIngredient"] else None


_AMOUNT_START = re.compile(r"^\s*(\d|½|¼|¾|⅓|⅔)")
_SECTION_START = re.compile(r">\s*(ingredienser|ingrediens|du skal bruge|det skal du bruge)\s*:?\s*<", re.I)
_SECTION_END = re.compile(r">\s*(fremgangsmåde|fremgangsmaade|sådan gør du|tilberedning|metode|sådan laver du)\s*:?\s*<", re.I)
_ROW = re.compile(r"<(li|tr)\b[^>]*>(.*?)</\1>", re.S | re.I)
_OG_TITLE = re.compile(r'<meta[^>]+property\s*=\s*["\']og:title["\'][^>]*content\s*=\s*["\']([^"\']+)', re.I)
_H1 = re.compile(r"<h1\b[^>]*>(.*?)</h1>", re.S | re.I)


def _plain_html(page: str) -> dict | None:
    """A recipe without any recipe data: the rows (li or tr) under the
    heading "Ingredienser", up to "Fremgangsmåde" - or, without such a
    heading, rows that start with an amount. Name from the h1 or og:title,
    time from "45 min", people from "4 personer" when the page says so."""
    body = re.sub(r"<(script|style|noscript)\b.*?</\1>", " ", page, flags=re.S | re.I)
    start = _SECTION_START.search(body)
    section, in_section = body, False
    if start:
        end = _SECTION_END.search(body, start.end())
        section, in_section = body[start.end(): end.start() if end else start.end() + 40000], True
    lines = []
    for _tag, inner in _ROW.findall(section):
        if re.search(r"<(li|tr)\b", inner, re.I):
            continue                                   # a row holding rows: take the inner ones
        text = _text(re.sub(r"<[^>]+>", " ", inner))
        if not text or len(text) > 140 or not re.search(r"[a-zæøå]", text, re.I):
            continue
        if _AMOUNT_START.match(text) or (in_section and len(text) <= 80):
            lines.append(text)
    if not in_section:
        lines = [x for x in lines if _AMOUNT_START.match(x)]
    if len(lines) < 2 and in_section:
        # No list rows: the section's text, one line per block (div, p, br), the ones with an amount.
        blocks = re.sub(r"</(div|p|dd|dt|h[1-6])>|<br\s*/?>", "\n", section, flags=re.I)
        lines = [s for s in (_text(re.sub(r"<[^>]+>", " ", x)) for x in blocks.split("\n"))
                 if s and len(s) <= 140 and _AMOUNT_START.match(s) and re.search(r"[a-zæøå]", s, re.I)]
    if len(lines) < 2:
        return None
    m = _H1.search(body)
    name = _text(m.group(1)) if m else ""
    if not name:
        m = _OG_TITLE.search(page)
        name = _text(m.group(1)).split(" | ")[0] if m else ""
    if not name:
        m = _TITLE.search(page)
        name = _text(m.group(1)).split(" | ")[0] if m else ""
    text = _text(re.sub(r"<[^>]+>", " ", body[: start.start() if start else 60000]))
    mins = re.search(r"\b(\d{1,3})\s*min\b", text, re.I)
    hours = re.search(r"\b(\d{1,2})\s*(?:t|timer|time)\b", text)
    people = re.search(r"\b(\d{1,2})\s*(?:personer|pers\.?|portioner|port\.?)\b", text, re.I)
    out: dict = {"name": name, "recipeIngredient": lines, "_plain": True}
    if mins or hours:
        out["cookingTime"] = (int(hours.group(1)) * 60 if hours else 0) + (int(mins.group(1)) if mins else 0)
    if people:
        out["recipeYield"] = people.group(1)
    else:
        out["_servingsGuessed"] = True
    return out


def find_recipe(page: str) -> dict:
    # 1. JSON-LD, as recipe sites write it for search engines.
    for block in _LD.findall(page):
        found = _recipes(_json(block))
        if found:
            return found[0]
    # 2. Microdata.
    md = _microdata(page)
    if md:
        return md
    # 3. The site's own page data (a Next.js page that builds the recipe in the browser).
    for block in _JSON_SCRIPT.findall(page):
        found = _with_ingredients(_json(block))
        if found is not None:
            return found
    # 4. JSON in an attribute (React components: data-react-props='{...}').
    for a, b in _JSON_ATTR.findall(page):
        attr = a or b
        if "ngredien" not in attr:
            continue
        found = _with_ingredients(_json(htmlmod.unescape(attr)))
        if found is not None:
            return found
    # 5. Plain HTML: the list under "Ingredienser" (Arla writes its recipes so, 0.6.5).
    plain = _plain_html(page)
    if plain is not None:
        return plain
    # Nothing: say what the page had, so the next fix can be aimed.
    ld = [_json(b) for b in _LD.findall(page)]
    types = sorted({str(x.get("@type")) for d in ld for x in (d.get("@graph", [d]) if isinstance(d, dict) else
                                                               d if isinstance(d, list) else []) if isinstance(x, dict)})
    found_what = (f" Den har {len(ld)} JSON-LD-blok(ke)" + (f" ({', '.join(types)[:120]})" if types else "")
                  + (f", {sum(x is None for x in ld)} kunne ikke læses" if any(x is None for x in ld) else "")
                  + "." if ld else " Den har ingen JSON-LD.")
    title = _text(_TITLE.search(page).group(1)) if _TITLE.search(page) else ""
    blocked = re.search(r"captcha|just a moment|cloudflare|enable javascript|access denied|attention required",
                        page[:20000], re.I)
    what = (f' Siden FamilyLog fik hed "{title[:80]}" ({len(page) // 1024} kB)' if title
            else f" Siden FamilyLog fik var {len(page) // 1024} kB uden titel")
    if blocked:
        raise ImportError_("Siden afviste FamilyLog (en robot-kontrol)." + what + ". Skriv retten ind selv og sæt linket på.")
    raise ImportError_("Siden har ingen opskriftsdata (schema.org/Recipe), som kan læses." + what + "."
                       + found_what + " Skriv retten ind selv og sæt linket på.")


def _text(v) -> str:
    if isinstance(v, list):
        v = v[0] if v else ""
    if isinstance(v, dict):
        v = v.get("name") or v.get("text") or ""
    return " ".join(htmlmod.unescape(re.sub(r"<[^>]+>", " ", str(v or ""))).split())


def minutes(iso) -> int | None:
    """"PT1H30M" -> 90 (a plain number is minutes)."""
    if isinstance(iso, (int, float)) and not isinstance(iso, bool):
        return int(iso) if 0 < iso < 2000 else None
    if isinstance(iso, str) and iso.strip().isdigit():
        return int(iso.strip())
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
    name = _text(r.get("name") or r.get("title") or r.get("headline"))[:120]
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
    total = (minutes(r.get("totalTime")) or ((minutes(r.get("prepTime")) or 0) + (minutes(r.get("cookTime")) or 0))
             or minutes(r.get("cookingTime")) or minutes(r.get("time")) or 30)
    cat = _category(name, [i["ingredient"] for i in items if i["ingredient"]], r)
    assert cat in CATEGORIES
    return {"name": name, "minutes": max(1, min(600, total)), "servings": servings(r.get("recipeYield") or r.get("servings") or r.get("portions")
                                                 or r.get("numberOfServings")),
            "category": cat, "url": url.strip(), "items": items, "skipped": [s for s in skipped if s][:20],
            "source": re.sub(r"^https?://(www\.)?", "", url.strip()).split("/")[0],
            # Read from the page's text, not recipe data: the form says so, and that the
            # number of people was a guess when the page did not give it.
            "plain": bool(r.get("_plain")), "servingsGuessed": bool(r.get("_servingsGuessed"))}
