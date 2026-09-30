"""Extracts a car's brand from its Marktplaats title.

Used by parse_features.py (writes the 'brand' column to the processed CSV) and by the
model notebook, so there is one definition instead of two that can drift apart.

Titles are free text written by sellers, not a structured field, so this is a set of
heuristics, not a lookup: strip a handful of common Dutch dealer-ad prefixes that are not
part of the car's name (NIEUW, DEMO, "Private lease overname", ...), fold accented
characters so the same brand is not split into two categories by spelling (Citroën /
Citroen, Škoda / Skoda), then take the first word and apply known aliases. It will not
catch every malformed or unusual title; rows it cannot resolve keep whatever word it found,
and very rare resulting "brands" are grouped into 'Other' downstream (see MIN_BRAND_COUNT
in the notebook).
"""
import re
import unicodedata

# Sale-type / marketing words dealers put before the actual car name.
_NOISE_PREFIX = re.compile(
    r'^(nieuw|demo|occasion|showroom|topstaat|koopje|gratis|nu|direct|uitgebreide|'
    r'private\s+lease\s+overname|zakelijke\s+lease\s+overname|lease\s+overname)'
    r'[:\-\s]*',
    re.IGNORECASE,
)

# First-word -> canonical brand. Lower-cased keys; matched after accent-folding.
BRAND_ALIASES = {
    'vw': 'Volkswagen', 'v.w': 'Volkswagen', 'v.w.': 'Volkswagen', 'golf': 'Volkswagen',
    'mb': 'Mercedes-Benz', 'mercedes': 'Mercedes-Benz', 'mercedes-benz': 'Mercedes-Benz',
    'mercedes-amg': 'Mercedes-Benz', 'amg': 'Mercedes-Benz',
    'mini,': 'Mini', 'peugot': 'Peugeot', 'bmw': 'BMW', 'mg': 'MG', 'ds': 'DS',
    # BMW's "i" sub-brand is often listed with just the model name, no "BMW" in the title
    'ix': 'BMW', 'i3': 'BMW', 'i4': 'BMW', 'i5': 'BMW', 'i7': 'BMW', 'i8': 'BMW', 'ix1': 'BMW',
    'ix2': 'BMW', 'ix3': 'BMW',
}
TWO_WORD = {
    ('land', 'rover'): 'Land Rover', ('range', 'rover'): 'Land Rover',
    ('alfa', 'romeo'): 'Alfa Romeo', ('ds', 'automobiles'): 'DS',
    ('mercedes', 'amg'): 'Mercedes-Benz', ('mercedes', 'benz'): 'Mercedes-Benz',
}


def _fold_accents(word: str) -> str:
    """'Škoda' -> 'Skoda', 'Citroën' -> 'Citroen', so spelling does not fragment a brand."""
    return unicodedata.normalize('NFKD', word).encode('ascii', 'ignore').decode('ascii')


def clean_brand(title: str) -> str:
    cleaned = _NOISE_PREFIX.sub('', str(title)).strip()
    words = cleaned.split()
    if not words:
        return 'Other'
    if len(words) > 1 and (words[0].lower(), words[1].lower()) in TWO_WORD:
        return TWO_WORD[(words[0].lower(), words[1].lower())]
    folded = _fold_accents(words[0])
    key = folded.lower()
    if key in BRAND_ALIASES:
        return BRAND_ALIASES[key]
    return folded.title() if folded.isupper() else folded.capitalize()
