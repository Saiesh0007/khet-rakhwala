"""Plain keyword reading of what the farmer said, in Devanagari or Roman Hindi.

This does not replace the agent. It checks the model's tool arguments against words that were
actually spoken, and it keeps the app usable when Ollama is not running.
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

TOWNS: dict[str, str] = json.loads((Path(__file__).parent / "data" / "places_hi.json").read_text(encoding="utf-8"))

# Order matters: the first match wins.
CROP_WORDS = {
    "mustard": r"सरसों|सरसो|राई|sarson?|sarso|mustard|\brai\b",
    "potato": r"आलू|आलु|aa?loo|\baa?lu\b|potato",
    "chickpea": r"चना|चने|\bchan[ae]\b|chickpea|\bgram\b",
    "pea": r"मटर|mat+ar|\bpeas?\b",
    "wheat": r"गेहूँ|गेहूं|गेंहू|गेहू|gehu|gehoo|wheat",
    "tomato": r"टमाटर|tamatar|tomato",
    "vegetables": r"सब्ज|सब्ज़|गोभी|मिर्च|बैंगन|पालक|sab[zj]i|gobh?i|mirch|baingan|palak|vegetable",
}
STAGE_WORDS = {
    "seedling": r"छोटे पौध|छोटी है|नर्सरी|अभी बो|बुवाई|chh?ot[ei]|nursery|\bboya|seedling",
    "flowering": r"फूल|\bph?ool|\bphul|flower",
    "podding": r"फली|फलियाँ|फलियां|दाना|दाने|कंद|आलू बन|फल लग|फल बन|\bphal[iy]|\bfal[iy]|\bdan[ae]\b|\bpods?\b",
    "mature": r"पक रह|पकने|पक गई|कटाई|\bpak(?:ne|\s)|katai|matur|harvest",
    "vegetative": r"बढ़ रह|बढ़ रह|हरी है|badh|vegetative",
}
TOPIC_WORDS = {
    "smoke": r"धुआँ|धुआं|धुंआ|धुएँ|धुएं|dhua|dhuen|smoke",
    "sulphur": r"गंधक|सल्फर|छिड़क|छिड़क|दवा|स्प्रे|gandhak|sulph|sulf|spray|chh?id[ak]|dawa",
    "cover": r"ढक|ढँक|ढंक|\bdhak|cover",
    "no_digging": r"गुड़ाई|गुड़ाई|निराई|gudai|nirai",
    "irrigate": r"सिंचाई|सिचाई|पानी|sinchai|\bpaa?ni\b|irrigat",
}
NIGHT_WORDS = {
    2: r"परसों|परसो|\bparson?\b",
    1: r"कल|\bkal\b|tomorrow",
    0: r"आज|\baa?j\b|tonight|today",
}


_LOOSE = str.maketrans({"ू": "ु", "ी": "ि", "ऊ": "उ", "ई": "इ", "ँ": "ं", "\u093c": None})


def loose(text: str) -> str:
    """Ignore the spelling differences speech recognition makes: फूल/फुल, गेहूँ/गेहूं, बढ़/बढ."""
    return unicodedata.normalize("NFD", text).translate(_LOOSE)


def _first(words: dict, text: str):
    text = loose(text)
    for value, pattern in words.items():
        if re.search(loose(pattern), text, re.IGNORECASE):
            return value
    return None


def crop_in(text: str) -> str | None:
    return _first(CROP_WORDS, text)


def stage_in(text: str) -> str | None:
    return _first(STAGE_WORDS, text)


def topic_in(text: str) -> str | None:
    return _first(TOPIC_WORDS, text)


def night_in(text: str) -> int | None:
    return _first(NIGHT_WORDS, text)


def town_in(text: str) -> str | None:
    """A known town, in the English spelling the geocoder expects. Longest name wins."""
    plain = loose(text)
    for hindi, english in sorted(TOWNS.items(), key=lambda kv: -len(kv[0])):
        # Devanagari vowel signs are not word characters to \b, so check neighbours directly.
        if re.search(rf"(?<![\u0900-\u097f]){loose(hindi)}(?![\u0900-\u097f])", plain):
            return english
        if re.search(rf"\b{re.escape(english)}\b", text, re.IGNORECASE):
            return english
    return None


_PLACE_BEFORE = re.compile(
    r"([\u0900-\u097fA-Za-z]+(?:\s+(?:गढ़|गढ़|नगर|पुर|कलां|खुर्द|nagar|garh|pur|kalan|khurd))?)\s+"
    r"(?:के\s+पास|के\s+नज़?दीक|में|से\s+हूँ|से\s+हूं|गाँव|गांव|जिला|ke\s+paas|ke\s+pass|mein|me|se\s+h[ou]+n?|gaon|near)\b",
    re.IGNORECASE,
)
_NOT_A_PLACE = {"खेत", "एकड़", "एकड़", "फूल", "khet", "acre", "हमारे", "मेरे", "mere", "hamare", "गाँव", "गांव", "gaon"}


def town_hindi(english: str) -> str | None:
    """Our own Hindi name for a town the geocoder only knows in Latin script."""
    return next((h for h, e in TOWNS.items() if e.lower() == english.lower()), None)


def place_phrase(text: str) -> str | None:
    """A place we do not know by name, taken from 'X ke paas' and similar."""
    match = re.search(r"(?:near)\s+([A-Za-z]+)", text, re.IGNORECASE) or _PLACE_BEFORE.search(text + " ")
    if not match or match[1].lower() in _NOT_A_PLACE:
        return None
    return match[1].strip()


_CONSONANTS = dict(zip(
    "कखगघचछजझटठडढतथदधनपफबभमयरलवशषसहणङञ",
    "k kh g gh ch chh j jh t th d dh t th d dh n p ph b bh m y r l w sh sh s h n n n".split(),
))
_VOWELS = dict(zip("अआइईउऊएऐओऔऋ", "a a i i u u e ai o au ri".split()))
_SIGNS = dict(zip("ािीुूेैोौृ", "a i i u u e ai o au ri".split()))


def romanise(word: str) -> str:
    """Rough Devanagari to the usual map spelling: भिवानी -> bhiwani, मोहनपुर -> mohanpur."""
    word = word.replace("ड़", "ड़").replace("ढ़", "ढ़")
    units: list[list[str]] = []  # consonant, vowel ("" = silent, None-like "*" = inherent a)
    for c in word:
        if c in _CONSONANTS:
            units.append([_CONSONANTS[c], "*"])
        elif c in _VOWELS:
            units.append(["", _VOWELS[c]])
        elif c in _SIGNS and units:
            units[-1][1] = _SIGNS[c]
        elif c == "्" and units:
            units[-1][1] = ""
        elif c == "़" and units:
            units[-1][0] = {"d": "r", "dh": "rh"}.get(units[-1][0], units[-1][0])
        elif c in "ंँ":
            units.append(["n", ""])
        elif c == " ":
            units.append([" ", ""])
    # Hindi drops the inherent 'a' at the end, and between two voiced syllables.
    for i in range(len(units) - 1, -1, -1):
        if units[i][1] != "*":
            continue
        last = i == len(units) - 1 or units[i + 1][0] == " "
        middle = 0 < i < len(units) - 1 and units[i - 1][1] not in ("",) and units[i + 1][1] not in ("", "*")
        units[i][1] = "" if last or middle else "a"
    return "".join(a + b for a, b in units)
