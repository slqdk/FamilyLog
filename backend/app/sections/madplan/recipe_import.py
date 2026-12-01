"""A recipe from a link into Madplan (0.6.1, Søren: "kan vi importere
opskrifter fra valdemarsro?"; 0.7.0: the right ingredients, and the picture).

One recipe at a time, from a link someone in the family pastes - not a copy
of a whole site. The page's own recipe data (schema.org/Recipe, the JSON-LD
that Valdemarsro, DK-kogebogen and most recipe sites put in their pages for
search engines) gives the name, time, number of people and the ingredient
lines; a page without any (Arla) is read from its text - the rows under
"Ingredienser", and never the method below them. Those become a dish form
the family checks before saving:

- each ingredient line ("500 g hakket oksekød", "2 dl mel", "1 løg") is
  turned into grams and matched to Madplan's own ingredients by name - a
  whole name, so "sødmælk" stays Sødmælk and is not made into Letmælk
  (0.6.5 did that); a line that matches none becomes a new ingredient,
  named as on the page;
- salt, pepper and water are left out, like in the built-in dishes;
- the recipe's picture comes along (0.7.0, Søren: "og måske også med
  billede?") - fetched once, made small, and kept with the dish when the
  family saves it;
- the method stays on the recipe's own site - the dish keeps the link
  ("Opskriften ↗"), so the site gets the visit and its text is not copied.

Nothing is saved here: `preview()` returns the form's contents (the picture
waits in photos.py's pending folder until the dish is saved).
"""
from __future__ import annotations

import html as htmlmod
import json
import re
from fractions import Fraction
from urllib.parse import urljoin

import httpx

from app.core import settings as app_settings
from app.core import websearch

from . import photos
from .dishes import CATEGORIES
from .ingredients import ALIASES, BUNCH, INGREDIENTS, JAR, PACKET, SHOP_GROUPS, SLICE, SOME, TIN
from .words import fold, key as name_key, stem, tokens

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

_META_CHARSET = re.compile(rb'<meta[^>]+charset\s*=\s*["\']?\s*([\w-]+)', re.I)


def _decode(data: bytes, content_type: str = "") -> str:
    """The page as text. Older Danish recipe sites are not UTF-8: the charset
    the server or the page names is used, else UTF-8, else Windows-1252 - so
    æ, ø and å survive."""
    named = []
    m = re.search(r"charset\s*=\s*[\"']?([\w-]+)", content_type or "", re.I)
    if m:
        named.append(m.group(1))
    m = _META_CHARSET.search(data[:4096])
    if m:
        named.append(m.group(1).decode("ascii", "replace"))
    for enc in [*named, "utf-8", "cp1252"]:
        try:
            return data.decode("cp1252" if enc.lower() in ("iso-8859-1", "latin1", "latin-1") else enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return data.decode("utf-8", errors="replace")


async def _get(url: str, headers: dict, limit: int, what: str) -> tuple[bytes, str]:
    """(body, content type) of a public address - never one on the house's own net."""
    url = (url or "").strip()
    if not url.startswith(("http://", "https://")):
        raise ImportError_("Linket skal starte med http:// eller https://.")
    s = app_settings.load()
    if not websearch.safe_url(url, s):
        raise ImportError_(f"{what} kan ikke hentes (ukendt adresse, eller en adresse på husets eget net).")
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_S, follow_redirects=True, max_redirects=4,
                                     headers=headers) as client:
            async with client.stream("GET", url) as resp:
                if resp.status_code >= 400:
                    raise ImportError_(f"{what} svarede {resp.status_code}.")
                if not websearch.safe_url(str(resp.url), s):
                    raise ImportError_(f"{what} sendte videre til en adresse, der ikke må hentes.")
                chunks, total = [], 0
                async for chunk in resp.aiter_bytes():
                    chunks.append(chunk)
                    total += len(chunk)
                    if total > limit:
                        if what == "Billedet":
                            raise ImportError_(f"Billedet er større end {limit // 1024 // 1024} MB.")
                        break
                ctype = resp.headers.get("content-type", "")
    except httpx.HTTPError as exc:
        raise ImportError_(f"{what} kunne ikke hentes ({exc.__class__.__name__}).") from None
    return b"".join(chunks), ctype


async def fetch(url: str) -> str:
    data, ctype = await _get(url, HEADERS, MAX_BYTES, "Siden")
    return _decode(data, ctype)


async def fetch_image(url: str) -> bytes:
    """The recipe's picture, as the site serves it (made small in photos.py)."""
    headers = {**HEADERS, "Accept": "image/webp,image/jpeg,image/png,image/*;q=0.5"}
    data, _ctype = await _get(url, headers, photos.MAX_BYTES, "Billedet")
    return data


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
_VOID_ITEMPROP = re.compile(r'<(?:meta|link|img)\b([^>]*\bitemprop\s*=\s*["\']([\w]+)["\'][^>]*)/?>', re.I)
_CONTENT = re.compile(r'\b(?:content|src|href)\s*=\s*["\']([^"\']*)["\']', re.I)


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
        elif prop in ("name", "recipeYield", "totalTime", "prepTime", "cookTime", "recipeCategory", "keywords",
                      "image") and prop not in out:
            out[prop] = value
    return out if out["recipeIngredient"] else None


# ---- a recipe written as plain HTML ----------------------------------------------------------------

_ENTITY = re.compile(r"&(?:#x[0-9a-f]+|#\d+|[a-z][a-z0-9]+);", re.I)
_AMOUNT_START = re.compile(r"^\s*(?:ca\.?\s*)?(\d|½|¼|¾|⅓|⅔)")
# "2 minutter senere …", "200 grader varmluft …": a number that is a time or a heat, not an amount.
_TIME_FIRST = re.compile(r"^\s*(?:ca\.?\s*)?[\d½¼¾⅓⅔][\d\s.,/½¼¾⅓⅔-]*\s*(?:minut|min\b|time|sekund|grader|°|gang|dag|døgn|uge)",
                         re.I)
_NUMBERED = re.compile(r"^\d{1,2}[.)]\s+[A-Za-zÆØÅæøå]")
_STEP_VERB = re.compile(r"^(?:kom|bland|tilsæt|rør|kog|steg|bag|skær|hak|pisk|server|smag|varm|tænd|lad|læg|hæld|"
                        r"vend|smelt|svits|fordel|dæk|anret|skyl|skræl|riv|bring|forvarm|opvarm|imens|herefter|"
                        r"derefter|pensl|mariner|ælt|afkøl|blend)\b", re.I)
_SECTION_START = re.compile(r">\s*(?:ingredienser|ingrediensliste|du skal bruge|det skal du bruge|dette skal du bruge)"
                            r"\b[^<>]{0,40}<", re.I)
_SECTION_END = re.compile(r">\s*(?:fremgangsmåde|fremgangsmaade|sådan gør du|sådan gør man|sådan laver du|"
                          r"gør sådan|tilberedning|metode|instruktioner|vejledning|trin for trin|næringsindhold)"
                          r"\b[^<>]{0,40}<", re.I)
_HEADING = re.compile(r"<h([1-6])\b", re.I)
_ROW = re.compile(r"<(li|tr)\b[^>]*>(.*?)</\1>", re.S | re.I)
_OG_TITLE = re.compile(r'<meta[^>]+property\s*=\s*["\']og:title["\'][^>]*content\s*=\s*["\']([^"\']+)', re.I)
_H1 = re.compile(r"<h1\b[^>]*>(.*?)</h1>", re.S | re.I)
_TABLE_HEAD = {"mængde ingrediens", "antal ingrediens", "mængde vare", "ingrediens mængde", "mængde enhed ingrediens"}


def _letters(page: str) -> str:
    """Entities written out, except the ones that are markup (&lt; &gt; &amp;
    and the quotes). ASP.NET sites write every æ, ø and å as an entity, so a
    heading reads "S&#xE5;dan g&#xF8;r du" - and 0.6.5 did not see where the
    method began."""
    def one(m):
        ch = htmlmod.unescape(m.group(0))
        return ch if len(ch) == 1 and ch not in "<>&\"'" else m.group(0)
    return _ENTITY.sub(one, page)


def _step_like(text: str) -> bool:
    """A sentence of the method - not an ingredient. A line that begins with
    an amount is an ingredient however long its note is ("500 g rodfrugter,
    pastinak, knoldselleri og gulerødder, skrællet og skåret i tern.") -
    unless the number is a time or a heat, or the step's own number."""
    words = text.split()
    if len(text) > 200 or _NUMBERED.match(text):
        return True
    if _AMOUNT_START.match(text):
        return bool(_TIME_FIRST.match(text))
    if len(text) > 140 or re.search(r"[a-zæøå]{2}[.!?]\s+[A-ZÆØÅ]", text):          # long, or two sentences
        return True
    if re.search(r"[.!?…]$", text) and len(words) >= 3:
        return True
    return bool(_STEP_VERB.match(text)) and len(words) >= 4


def _rows(section: str, in_section: bool) -> list[str]:
    """The ingredient rows (li or tr) of a stretch of the page, in order -
    ending where the method's sentences begin."""
    lines: list[str] = []
    for _tag, inner in _ROW.findall(section):
        if re.search(r"<(li|tr)\b", inner, re.I):
            continue                                   # a row holding rows: take the inner ones
        text = _text(re.sub(r"<[^>]+>", " ", inner))
        twice = re.fullmatch(r"(.{3,}?)\s+\1", text)             # a row's text and its hidden label
        if twice:
            text = twice.group(1)
        if not text or not re.search(r"[a-zæøå]", text, re.I) or text.lower() in _TABLE_HEAD:
            continue
        if _step_like(text):
            if len(lines) >= 2:
                break                                  # the list is over: this is the method
            continue
        if _AMOUNT_START.match(text) or (in_section and len(text) <= 80 and len(text.split()) <= 7):
            lines.append(text)
    if len(lines) < 2 and in_section:
        # No list rows: the section's text, one line per block (div, p, br), the ones with an amount.
        blocks = re.sub(r"</(div|p|dd|dt|h[1-6])>|<br\s*/?>", "\n", section, flags=re.I)
        lines = []
        for s in (_text(re.sub(r"<[^>]+>", " ", x)) for x in blocks.split("\n")):
            if not s or not re.search(r"[a-zæøå]", s, re.I):
                continue
            if _step_like(s):
                if len(lines) >= 2:
                    break
                continue
            if _AMOUNT_START.match(s):
                lines.append(s)
    half = len(lines) // 2
    if half >= 2 and len(lines) % 2 == 0:
        if lines[:half] == lines[half:]:
            lines = lines[:half]                       # the same list twice (a print or mobile copy)
        elif lines[0::2] == lines[1::2]:
            lines = lines[0::2]                        # ... or every line twice
    return lines


def _section(body: str, start: re.Match) -> str:
    """From the heading "Ingredienser" to where the ingredients end: the next
    heading of the same level or above (the method), a heading that names
    the method, or 40 000 characters."""
    stop = min(len(body), start.end() + 40000)
    end = _SECTION_END.search(body, start.end(), stop)
    if end:
        stop = end.start()
    before = body[max(0, start.start() - 300): start.start() + 1]
    opened = list(_HEADING.finditer(before))
    if opened and "</h" not in before[opened[-1].end():].lower():
        level = int(opened[-1].group(1))
        for h in _HEADING.finditer(body, start.end(), stop):
            if int(h.group(1)) <= level:
                stop = h.start()
                break
    return body[start.end(): stop]


def _plain_html(page: str) -> dict | None:
    """A recipe without any recipe data: the rows (li or tr) under the
    heading "Ingredienser" - up to the method, whatever its heading is called
    - or, without such a heading, rows that start with an amount. Name from
    the h1 or og:title, time from "45 min", people from "4 personer" when
    the page says so."""
    body = re.sub(r"<!--.*?-->", " ", page, flags=re.S)
    body = re.sub(r"<(script|style|noscript|template|svg)\b.*?</\1>", " ", body, flags=re.S | re.I)
    body = _letters(body)
    best, best_score, best_start = [], (0, 0), None
    for start in _SECTION_START.finditer(body):
        lines = _rows(_section(body, start), True)
        score = (sum(bool(_AMOUNT_START.match(x)) for x in lines), len(lines))
        if len(lines) >= 2 and score > best_score:
            best, best_score, best_start = lines, score, start
    if not best:
        best = [x for x in _rows(body, False) if _AMOUNT_START.match(x)]
    if len(best) < 2:
        return None
    m = _H1.search(body)
    name = _text(m.group(1)) if m else ""
    if not name:
        m = _OG_TITLE.search(page)
        name = _text(m.group(1)).split(" | ")[0] if m else ""
    if not name:
        m = _TITLE.search(page)
        name = _text(m.group(1)).split(" | ")[0] if m else ""
    text = _text(re.sub(r"<[^>]+>", " ", body[: best_start.start() if best_start else 60000]))
    total = re.search(r"(?:samlet tid|tid i alt|i alt|total tid|totaltid)\D{0,15}(\d{1,3})\s*min", text, re.I)
    mins = total or re.search(r"\b(\d{1,3})\s*min(?:utter|\.)?(?![a-zæøå])", text, re.I)
    hours = None if total else re.search(r"\b(\d{1,2})\s*(?:t|timer|time)\b", text)
    people = (re.search(r"\b(\d{1,2})\s*(?:personer|pers\.?|portioner|port\.?)\b", text, re.I)
              or re.search(r"\b(?:antal personer|personer|portioner|antal)\s*:?\s*(\d{1,2})\b", text, re.I))
    out: dict = {"name": name, "recipeIngredient": best, "_plain": True}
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


# ---- the recipe's picture ----------------------------------------------------------------------------

_META_IMAGE = re.compile(r'<meta\b[^>]*(?:property|name)\s*=\s*["\'](?:og:image(?::secure_url|:url)?|twitter:image'
                         r'(?::src)?)["\'][^>]*>', re.I)


def _image_url(v) -> str:
    """schema.org's image: an address, a list of them, or an ImageObject."""
    if isinstance(v, list):
        for x in v:
            u = _image_url(x)
            if u:
                return u
        return ""
    if isinstance(v, dict):
        return _image_url(v.get("url") or v.get("contentUrl") or v.get("@id") or v.get("src"))
    return v.strip() if isinstance(v, str) else ""


def find_image(recipe: dict, page: str, base: str) -> str | None:
    """The address of the recipe's picture: the recipe data's own image, else
    the page's sharing image (og:image)."""
    found = ""
    for k in ("image", "imageUrl", "thumbnailUrl", "photo", "primaryImage"):
        found = _image_url(recipe.get(k))
        if found:
            break
    if not found:
        for tag in _META_IMAGE.findall(page):
            m = re.search(r'\bcontent\s*=\s*["\']([^"\']+)["\']', tag, re.I)
            if m:
                found = htmlmod.unescape(m.group(1)).strip()
                break
    if not found or found.startswith("data:"):
        return None
    url = urljoin(base, htmlmod.unescape(found))
    return url if url.startswith(("http://", "https://")) else None


# ---- ingredient lines ------------------------------------------------------------------------------

WEIGHT = {"g": 1, "gr": 1, "gram": 1, "kg": 1000, "kilo": 1000}
VOLUME = {"ml": 1, "cl": 10, "dl": 100, "l": 1000, "liter": 1000, "spsk": 15, "spiseske": 15, "spiseskefuld": 15,
          "spiseskeer": 15, "tsk": 5, "teske": 5, "teskefuld": 5, "teskeer": 5, "kop": 240, "kopper": 240}
PINCH = {"knsp", "knivspids", "nip", "drys", "stænk", "sjat", "smule", "anelse"}       # too little to count
COUNT = {"stk", "styk", "stykke", "stykker", "fed", "stilk", "stilke", "stang", "stænger", "hoved", "hoveder",
         "kolbe", "kolber"}                                                             # the ingredient's own piece
PACK = {"dåse": (400, TIN), "glas": (350, JAR), "pakke": (250, PACKET), "bundt": (30, BUNCH), "skive": (25, SLICE)}
LOOSE = {"håndfuld": 30, "pose": 200, "bakke": 250, "bæger": 200, "brev": 10, "potte": 20, "rulle": 275,
         "karton": 250, "flaske": 330, "blad": 2, "kvist": 2, "klat": 15, "terning": 10, "cm": 10}
_ONE_FORM = {"dåser": "dåse", "ds": "dåse", "pakker": "pakke", "pk": "pakke", "pkt": "pakke", "bundter": "bundt",
             "håndfulde": "håndfuld", "poser": "pose", "bakker": "bakke", "bægre": "bæger", "breve": "brev",
             "potter": "potte", "ruller": "rulle", "kartoner": "karton", "flasker": "flaske", "skiver": "skive",
             "blade": "blad", "kviste": "kvist", "terninger": "terning"}
UNITS = set(WEIGHT) | set(VOLUME) | PINCH | COUNT | set(PACK) | set(LOOSE) | set(_ONE_FORM)
# "1 glas rødkål" is the jar, "1 dåse tomater" the tin, "1 terning bouillon" the cube.
_BY_UNIT = {("glas", "kål_rød"): "rødkål_glas", ("glas", "rødbeder"): "rødbeder_syltede",
            ("dåse", "tomater"): "hakkede_tomater", ("terning", "bouillon"): "bouillonterning"}

SKIP = re.compile(r"^(salt|peber|groft salt|fint salt|flagesalt|havsalt|vand|kogende vand|koldt vand|lunkent vand|"
                  r"salt og peber|salt & peber|friskkværnet peber|friskkværnet sort peber|sort peber|hvid peber|"
                  r"peberkorn|hele peberkorn|isterninger|kulør|madkulør|sovsekulør|bagepapir|tandstikker|"
                  r"grillspyd|træspyd|kødsnor|køkkensnor)\b(?!\S)", re.I)
_HEADINGS = {"dressing", "marinade", "sovs", "sauce", "fyld", "bund", "dej", "pynt", "topping", "tilbehør",
             "servering", "garniture", "glasur", "creme", "lage", "desuden", "derudover", "ellers", "andet",
             "ingrediens", "ingredienser", "mængde"}
# Words that say how it is cut or how big it is - not what it is.
DROP = {
    "frisk", "friske", "friskhakket", "finthakket", "finthakkede", "grofthakket", "grofthakkede", "hakket",
    "hakkede", "revet", "revne", "fintrevet", "groftrevet", "friskrevet", "skåret", "snittet", "fintsnittet",
    "groftsnittet", "presset", "pressede", "knust", "knuste", "smeltet", "blødt", "blød", "bløde", "koldt",
    "kold", "kolde", "lunkent", "lunken", "lun", "varm", "varmt", "kogt", "kogte", "skrællet", "skrællede",
    "renset", "rensede", "pillet", "pillede", "optøet", "optøede", "afdryppet", "afdryppede", "skyllet",
    "skyllede", "stor", "stort", "store", "lille", "små", "mellemstor", "mellemstore", "hel", "hele", "helt",
    "halv", "halve", "god", "godt", "gode", "gerne", "evt", "eventuelt", "ca", "cirka", "økologisk",
    "økologiske", "øko", "dansk", "danske", "moden", "modne", "fersk", "ferske", "tynd", "tynde", "tyk",
    "tykke", "usprøjtet", "usprøjtede", "plukket", "plukkede", "sigtet", "stuetempereret", "tempereret",
    "friskkværnet", "ekstra", "lidt", "fin", "fine", "fint", "grov", "groft", "grove", "udkernet", "udkernede",
    "udstenet", "udstenede", "frossen", "frosne", "frossent", "dybfrossen", "dybfrosne", "mager", "magert",
    "magre", "saltet", "saltede", "usaltet", "usaltede", "hjemmelavet", "færdiglavet", "naturel", "light",
    "syrlig", "syrlige",
}
_MEAT = {"okse", "svin", "gris", "kalv", "lam", "kylling", "kalkun", "flæsk", "and", "vildt"}
# "laksefileter" is laks, "æbletern" æble: the same thing in another cut.
_FORMS = ("fileter", "filet", "skiver", "tern", "strimler", "både", "buketter", "blade", "kviste", "stilke",
          "stykker", "ringe", "hoveder", "hoved")
_CONNECT = re.compile(r"\s+(?:i|til|uden|med|fra|på|à|á|eller|efter|fx|f\.eks\.?)\s+|\s+[-–+]\s+", re.I)
_UNICODE_FRACTIONS = {"½": "1/2", "¼": "1/4", "¾": "3/4", "⅓": "1/3", "⅔": "2/3", "⅛": "1/8"}
_NUM = r"(?:\d+\s+\d/\d|\d/\d|\d+(?:[.,]\d+)?)"
_AMOUNT = re.compile(rf"^\s*({_NUM})(?:\s*(?:-|–|til)\s*({_NUM}))?\s*")
_TIMES = re.compile(r"^\s*(\d{1,2})\s*[x×]\s*(?=\d)", re.I)
_WORD_AMOUNTS = [(re.compile(r"^(?:en|et|én|ét)\s+halv[te]?\b", re.I), 0.5),
                 (re.compile(r"^(?:halv|halvt|halve)\b", re.I), 0.5),
                 (re.compile(r"^et\s+par\b", re.I), 2.0),
                 (re.compile(r"^(?:en|et|én|ét)\b", re.I), 1.0),
                 (re.compile(r"^to\b", re.I), 2.0), (re.compile(r"^tre\b", re.I), 3.0),
                 (re.compile(r"^fire\b", re.I), 4.0)]
_LEAD = re.compile(r"^(?:(?:ca|evt|eventuelt|cirka|omkring|knap|godt|lidt|rigeligt?)\b\.?\s*)+", re.I)
_OF = re.compile(r"^(?:(?:fint)?revet\s+)?(?:saft(?:en)?|skal(?:len)?|juice(?:n)?|skal og saft|saft og skal)\s+"
                 r"(?:af|fra)\s+", re.I)
_SIZE = re.compile(r"^(?:stor|store|stort|lille|små|god|gode|strøget|strøgne|toppet|toppede|hel|hele|knap|"
                   r"rigelig|mellemstor|mellemstore)\s+", re.I)
_PAREN = re.compile(r"\(([^()]*)\)")
_EGG_SIZE = re.compile(r"\s+(?:str\.?|størrelse)\s*[smlx/ -]{1,6}$", re.I)
_WEIGHT_IN = re.compile(r"(à|á|a)?\s*(?:ca\.?\s*)?(\d+(?:[.,]\d+)?)\s*(g|gr|gram|kg|ml|dl|l)\b", re.I)
_EACH = re.compile(r"\s+(?:à|á)\s+(?:ca\.?\s*)?(\d+(?:[.,]\d+)?)\s*(g|gr|gram|kg|ml|dl|l)\b", re.I)
_GROUP_ENDS = [("kød", 1), ("bøf", 1), ("steg", 1), ("pølse", 1), ("filet", 1), ("fisk", 1), ("skinke", 1),
               ("ost", 2), ("mælk", 2), ("yoghurt", 2), ("fløde", 2), ("brød", 3), ("bolle", 3), ("boller", 3),
               ("sauce", 7), ("sovs", 7), ("dressing", 7), ("krydderi", 7), ("eddike", 7), ("pulver", 7),
               ("bær", 0), ("kål", 0), ("løg", 0), ("salat", 0), ("svampe", 0), ("frugt", 0), ("urter", 0),
               ("makrel", 1), ("laks", 1), ("sild", 1), ("lår", 1), ("vinger", 1), ("koteletter", 1), ("peber", 7)]
_GROUP_STARTS = [("kylling", 1), ("okse", 1), ("svine", 1), ("lamme", 1), ("kalve", 1), ("kalkun", 1),
                 ("ande", 1), ("laks", 1), ("torsk", 1)]


def _float(s: str) -> float:
    s = s.replace(",", ".")
    if " " in s:
        whole, frac = s.split()
        return float(whole) + float(Fraction(frac))
    return float(Fraction(s)) if "/" in s else float(s)


def _amount(s: str) -> tuple[float | None, str]:
    """(the amount, the rest of the line): "1½ kg kartofler" -> (1.5, "kg kartofler")."""
    for k, v in _UNICODE_FRACTIONS.items():
        s = s.replace(k, f" {v}")
    s = s.strip()
    times = 1.0
    m = _TIMES.match(s)
    if m:                                  # "2 x 125 g mozzarella"
        times, s = float(m.group(1)), s[m.end():]
    m = _AMOUNT.match(s)
    if not m:
        for pattern, value in _WORD_AMOUNTS:
            w = pattern.match(s)
            if w:
                return value, s[w.end():].strip()
        return None, s
    val = _float(m.group(1))
    if m.group(2):                         # "2-3" -> the middle
        val = (val + _float(m.group(2))) / 2
    return val * times, s[m.end():].strip()


def _to_grams(number: str, unit: str) -> float:
    unit = unit.lower()
    return float(number.replace(",", ".")) * (WEIGHT.get(unit) or VOLUME.get(unit) or 1)


def _own(extra: dict | None, phrase: str) -> dict | None:
    k = ALIASES.get(name_key(phrase))
    if k:
        return INGREDIENTS[k]
    return (extra or {}).get(name_key(phrase))


def _without_cut_words(phrase: str) -> str:
    """"finthakket løg" -> "løg" - but "hakket lammekød" keeps its "hakket"."""
    words = phrase.split()
    folded = [fold(w).strip(".,;:") for w in words]
    meat = any(f.endswith("kød") or f in _MEAT or f.endswith("fars") for f in folded)
    keep = [w for w, f in zip(words, folded)
            if f not in DROP or (meat and f in ("hakket", "hakkede"))]
    return " ".join(keep)


def match_ingredient(name: str, extra: dict | None = None) -> tuple[dict | None, str]:
    """(Madplan's ingredient for the name - or None, the name to give a new one).

    Only a whole name counts: the ingredient's own or one of its other names
    (ingredients.py), in any plural or cut ("laksefileter" is laks). A kind
    Madplan does not have - sødmælk before 0.7.0, kaffefløde, røget paprika -
    is nobody's: it becomes a new ingredient under its own name, instead of
    the nearest one that sounds alike."""
    name = " ".join(name.split()).strip(" .;:-")
    cut = _CONNECT.split(name, maxsplit=1)[0].strip(" .;:-") or name
    tried: list[str] = []
    for phrase in (name, cut, _without_cut_words(name), _without_cut_words(cut)):
        if not phrase or phrase in tried:
            continue
        tried.append(phrase)
        ing = _own(extra, phrase)
        if ing:
            return ing, phrase
        words = tokens(phrase)
        if len(words) == 1:
            w = words[0]
            for form in _FORMS:
                if w.endswith(form) and len(w) > len(form) + 2:
                    base = w[: -len(form)]
                    for b in (base, base.rstrip("s"), base.rstrip("e")):
                        ing = _own(extra, b) if len(b) > 2 else None
                        if ing:
                            return ing, phrase
    clean = _without_cut_words(cut) or cut
    return None, clean[:1].upper() + clean[1:]


def guess_group(name: str) -> str:
    """The shop group of an ingredient Madplan does not know: the group of the
    thing its last word is a kind of (kaffefløde: fløde; røget paprika:
    paprika), else by a few word endings, else Kolonial."""
    words = tokens(name)
    words = [w for w in words if not w[0].isdigit()]
    if not words:
        return "Kolonial"
    last = stem(words[-1])
    best = ""
    for alias, k in ALIASES.items():
        if " " not in alias and len(alias) >= 3 and last.endswith(alias) and len(alias) > len(best):
            best = alias
    if best:
        return INGREDIENTS[ALIASES[best]]["group"]
    for end, g in _GROUP_ENDS:
        if words[-1].endswith(end) or last.endswith(stem(end)):
            return SHOP_GROUPS[g]
    for start, g in _GROUP_STARTS:
        if words[0].startswith(start):
            return SHOP_GROUPS[g]
    return "Kolonial"


def parse_line(line: str, extra: dict | None = None) -> dict | None:
    """{line, name, grams, ingredient (key or None), matched (name), group,
    guessed} - or None for a line that is left out (salt, pepper, water, a
    pinch, a heading). guessed: the line gave no amount that could be turned
    into grams, so the grams are a guess to check."""
    line = _text(line)
    if not line or len(line) > 200 or line.endswith(":"):
        return None
    s = re.sub(r"^[\s•·*\-–—]+", "", line.replace(" ", " "))
    s = _LEAD.sub("", s)
    s = _OF.sub("", s)
    amount, rest = _amount(s)
    rest = _SIZE.sub("", rest) if amount is not None else rest
    unit = None
    m = re.match(r"^([a-zæøå]+)\.?(?:\s+|$)(.*)$", rest, re.I)
    if m and amount is not None and m.group(1).lower() in UNITS:
        unit, rest = m.group(1).lower(), m.group(2)
        unit = _ONE_FORM.get(unit, unit)
        rest = re.sub(r"^af\s+", "", rest, flags=re.I)
    # A weight in brackets ("2 kyllingebryster (ca. 300 g)", "1 dåse (400 g) tomater") or "à 400 g".
    each = total = None

    def weigh(mm) -> str:
        nonlocal each, total
        w = _WEIGHT_IN.search(mm.group(1))
        if w and each is None and total is None:
            grams = _to_grams(w.group(2), w.group(3))
            if w.group(1):
                each = grams
            else:
                total = grams
        return " "
    rest = _PAREN.sub(weigh, rest)
    e = _EACH.search(rest)
    if e:
        each, rest = _to_grams(e.group(1), e.group(2)), rest[: e.start()] + rest[e.end():]
    name = re.split(r"\s*,(?!\d)", rest, maxsplit=1)[0].strip(" .;:-") or rest.strip(" .;:-")
    name = _EGG_SIZE.sub("", name)             # "æg str. M/L"
    if not name:
        return None
    cut = _CONNECT.split(name, maxsplit=1)[0].strip() or name
    if SKIP.match(fold(_without_cut_words(cut) or cut)) or SKIP.match(fold(name)):
        return None
    if unit in PINCH:
        return None                        # a pinch of something
    ing, new_name = match_ingredient(name, extra)
    if amount is None and ing is None and (fold(new_name) in _HEADINGS or fold(name).startswith("til ")):
        return None                        # "Dressing", "Til servering": a heading
    if ing is None and _step_like(line):
        return None                        # a sentence of the method that came along as an ingredient
    if ing and unit in (None, *COUNT) and amount is not None and amount <= 3 \
            and name_key(_without_cut_words(cut)) == name_key("kylling"):
        ing = INGREDIENTS["kylling_hel"]   # "1 kylling" is the whole bird; "400 g kylling" is the meat
    if ing and (unit, ing["key"]) in _BY_UNIT:
        ing = INGREDIENTS[_BY_UNIT[(unit, ing["key"])]]
    group = ing["group"] if ing else guess_group(new_name)
    spice = group == "Krydderier & sovse"
    piece = ing.get("piece") if ing else 0
    density = (ing.get("dl", 100) if ing else 100) / 100
    guessed = False
    if amount is None:
        grams = (SOME.get(ing["key"]) if ing else None) or piece or (5 if spice else 15 if density < 0.3 else 50)
        guessed = True
    elif unit in WEIGHT:
        grams = amount * WEIGHT[unit]
    elif unit in VOLUME:
        grams = amount * VOLUME[unit] * density
    elif each is not None:
        grams = amount * each
    elif total is not None:
        grams = total
    elif unit in PACK:
        default, table = PACK[unit]
        grams = amount * (table.get(ing["key"], default) if ing else default)
    elif unit in LOOSE:
        grams = amount * LOOSE[unit]
    else:                                  # a count: "2 løg", "1 stk peberfrugt", "2 fed hvidløg"
        if not piece:
            piece, guessed = (5 if unit == "fed" else 2 if spice else 100), unit != "fed"
        grams = amount * piece
    grams = max(1, int(round(grams)))
    return {"line": line, "name": (ing["name"] if ing else new_name)[:80], "grams": grams,
            "ingredient": ing["key"] if ing else None, "matched": ing["name"] if ing else None,
            "group": group, "guessed": guessed}


def _category(name: str, keys: list[str], recipe: dict) -> str:
    text = " ".join([name, _text(recipe.get("recipeCategory")), _text(recipe.get("keywords"))]).lower()
    meat = {"hakket_okse", "hakket_svinekalv", "hakket_svin", "oksesteg", "oksebryst", "oksegullasch", "bøf",
            "flæskesteg", "svinekam", "koteletter", "mørbrad", "stegeflæsk", "bacon", "medister", "pølser",
            "lammekølle", "hamburgerryg", "skinke", "nakkefilet", "svinekød_tern", "skinkeschnitzel",
            "lufttørret_skinke", "spegepølse", "leverpostej"}
    fish = {"torsk", "laks", "rødspætte", "sej", "fiskefars", "rejer", "tun", "sild", "makrel", "røget_laks",
            "muslinger", "ørred", "tigerrejer", "fiskefrikadeller", "fiskefilet_pane"}
    chicken = {"kylling_hel", "kyllingebryst", "kyllingelår", "hakket_kylling", "kalkun", "and", "andebryst"}
    ks = set(keys)
    if "vegetar" in text or "vegansk" in text or not (ks & (meat | fish | chicken)) and keys:
        return "Vegetar"
    if "suppe" in text or "gryde" in text:
        return "Supper & gryder"
    if ks & {"spaghetti", "pasta", "lasagneplader", "fuldkornspasta"}:
        return "Pasta"
    if ks & chicken:
        return "Kylling"
    if ks & fish:
        return "Fisk"
    return "Kød"


async def preview(url: str, extra: dict | None = None) -> dict:
    """The dish form for the recipe at `url`. extra: the family's own
    ingredients ({words.key(name): {key, name, group, piece}}), so a recipe
    finds them too."""
    url = (url or "").strip()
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
        p = parse_line(raw, extra)
        if p is None:
            skipped.append(_text(raw))
        else:
            items.append(p)
    total = (minutes(r.get("totalTime")) or ((minutes(r.get("prepTime")) or 0) + (minutes(r.get("cookTime")) or 0))
             or minutes(r.get("cookingTime")) or minutes(r.get("time")) or 30)
    cat = _category(name, [i["ingredient"] for i in items if i["ingredient"]], r)
    assert cat in CATEGORIES
    source = re.sub(r"^https?://(www\.)?", "", url).split("/")[0]
    # The picture: fetched now, so the form shows what will be kept - and says why when it cannot be.
    image, image_error = None, ""
    image_url = find_image(r, page, url)
    if image_url:
        try:
            image = {"token": photos.stash(await fetch_image(image_url)), "from": source}
        except (ImportError_, photos.Invalid) as exc:
            image_error = str(exc)
    return {"name": name, "minutes": max(1, min(600, total)),
            "servings": servings(r.get("recipeYield") or r.get("servings") or r.get("portions")
                                 or r.get("numberOfServings")),
            "category": cat, "url": url, "items": items, "skipped": [s for s in skipped if s][:20],
            "source": source, "image": image, "imageError": image_error,
            # Read from the page's text, not recipe data: the form says so, and that the
            # number of people was a guess when the page did not give it.
            "plain": bool(r.get("_plain")), "servingsGuessed": bool(r.get("_servingsGuessed"))}
