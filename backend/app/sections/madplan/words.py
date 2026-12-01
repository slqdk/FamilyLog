"""Danish food words, compared the way ingredient lists need (Madplan 0.7.0).

Two places compare names: a recipe's ingredient line against Madplan's
ingredients (recipe_import.py), and an ingredient against the foods of Frida
(frida.py). Both must see "tomater" and "tomat", "kartofler" and "kartoffel",
"hakkede" and "hakket" as the same word - and must NOT see "sødmælk" as
"mælk" (0.6.5 did, and a recipe's sødmælk became Letmælk). So words are
compared whole, after a light stemming; never by a part of a compound.
"""
from __future__ import annotations

import re

_FOLD = str.maketrans({
    "é": "e", "è": "e", "ê": "e", "ë": "e", "á": "a", "à": "a", "â": "a", "ä": "a", "í": "i", "ì": "i",
    "î": "i", "ï": "i", "ó": "o", "ò": "o", "ô": "o", "ö": "ø", "ú": "u", "ù": "u", "û": "u", "ü": "u",
    "ç": "c", "ñ": "n", "’": "", "'": "", "`": "", "´": "",
})
_TOKEN = re.compile(r"\d+(?:[.,]\d+)?|[a-zæøå]+")
_DOUBLE = re.compile(r"([b-df-hj-np-tv-xz])\1")
_VOWELS = "aeiouyæøå"

# Participles as recipes and Frida write them: one form each.
_PARTICIPLE = {
    "hakkede": "hakket", "revne": "revet", "tørrede": "tørret", "soltørrede": "soltørret", "syltede": "syltet",
    "røgede": "røget", "kogte": "kogt", "stegte": "stegt", "flåede": "flået", "marinerede": "marineret",
    "saltede": "saltet", "pillede": "pillet", "skrællede": "skrællet", "ristede": "ristet", "bagte": "bagt",
    "knuste": "knust", "pressede": "presset", "smeltede": "smeltet", "optøede": "optøet", "frosne": "frossen",
    "frossent": "frossen", "panerede": "paneret", "polerede": "poleret", "udstenede": "udstenet",
    "smuttede": "smuttet", "råt": "rå",
}


def fold(s: str) -> str:
    """Lower case, accents off, "cremefraiche" as two words."""
    s = str(s or "").lower().replace(" ", " ").translate(_FOLD)
    return s.replace("cremefraiche", "creme fraiche")


def tokens(s: str) -> list[str]:
    """The words and numbers of a name: "Fløde 38 %, piskefløde" ->
    ["fløde", "38", "piskefløde"]; "1,5 %" -> ["1.5"]."""
    return [t.replace(",", ".") for t in _TOKEN.findall(fold(s))]


def stem(w: str) -> str:
    """One form for a word's singular and plural: tomater/tomat, æbler/æble,
    kartofler/kartoffel, mandler/mandel, bønner/bønne. A number is itself.
    (gulerod/gulerødder and the like change their vowel - those are written
    as two aliases.)"""
    if not w or w[0].isdigit():
        return w
    w = _PARTICIPLE.get(w, w)
    s = w
    if len(s) >= 5 and s.endswith("er"):
        s = s[:-2]
    elif len(s) >= 4 and s.endswith("e"):
        s = s[:-1]
    elif len(s) >= 5 and s[-2] == "e" and s[-1] in "lrn" and s[-3] not in _VOWELS:
        s = s[:-2] + s[-1]                    # kartoffel -> kartoffl, mandel -> mandl
    return _DOUBLE.sub(r"\1", s)


def stems(s: str) -> list[str]:
    return [stem(t) for t in tokens(s)]


def key(s: str) -> str:
    """A name as one comparable string: key("Hakkede tomater") == key("hakket tomat")."""
    return " ".join(stems(s))
