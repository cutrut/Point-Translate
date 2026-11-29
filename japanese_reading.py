"""Local dictionary readings and readable Hepburn-style romaji for the popup.

GPL-3.0-or-later. Kana map derived from Yomitan's japanese-kana-romaji-dicts.js,
Copyright (C) 2024-2026 Yomitan Authors. No network or additional dependency.
"""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

_HAN = re.compile('[\u3400-\u9fff\uf900-\ufaff\U00020000-\U000323af]')


def to_hiragana(text):
    text = unicodedata.normalize('NFKC', text)
    return ''.join(chr(ord(c)-0x60) if '\u30a1' <= c <= '\u30f6' else c for c in text)


@lru_cache(maxsize=1)
def _kana_map():
    data = json.loads((Path(__file__).with_name('data')/'japanese-romaji.json').read_text(encoding='utf8'))
    # The original map also serves a romaji IME. For pronunciation display use
    # familiar spellings rather than input aliases such as cya / thi / twu.
    data.update({'ちゃ': 'cha', 'ちぃ': 'chi', 'ぢ': 'ji', 'づ': 'zu',
                 'ぢゃ': 'ja', 'ぢぃ': 'ji', 'ぢゅ': 'ju', 'ぢぇ': 'je', 'ぢょ': 'jo',
                 'てぃ': 'ti', 'でぃ': 'di', 'とぅ': 'tu', 'どぅ': 'du',
                 'うぁ': 'wa', 'うぉ': 'wo', 'ゕ': 'ka', 'ゖ': 'ke'})
    return {key: value for key, value in data.items() if key != 'っ' and not key.startswith('っ')}


def to_romaji(kana):
    """Preserve vowel spelling (ou/uu/oo), disambiguate n, handle small tsu/ー."""
    text = to_hiragana(kana)
    mapping = _kana_map()
    chunks = []
    i = 0
    while i < len(text):
        c = text[i]
        if c in ('っ', 'ん', 'ー'):
            chunks.append((c, c))
            i += 1
            continue
        key = text[i:i+2]
        # Handle ん in the streaming pass, including all vowels and y, not only
        # the upstream table's special-case pair んい.
        if key not in mapping:
            key = c
        chunks.append((key, mapping.get(key, key)))
        i += len(key)
    result = []
    for j, (key, roman) in enumerate(chunks):
        following = chunks[j+1][1] if j+1 < len(chunks) else ''
        if key == 'っ':
            if following.startswith('ch'):
                result.append('t')
            elif following and following[0].isascii() and following[0].isalpha() and following[0] not in 'aeioun':
                result.append(following[0])
        elif key == 'ん':
            result.append("n'" if following and following[0] in 'aeiouy' else 'n')
        elif key == 'ー':
            # Katakana long-vowel marks repeat the immediately preceding vowel.
            previous = ''.join(result)
            result.append(previous[-1] if previous and previous[-1] in 'aeiou' else '-')
        else:
            result.append(roman)
    return ''.join(result)


def surface_hiragana(surface, expression='', reading=''):
    """Attach the dictionary stem's reading to the *visible* kana inflection.

    Unknown kanji return None. A dictionary reading is required before changing
    kanji into kana; assigning a generic single-character reading is unreliable.
    """
    surface = to_hiragana(surface)
    expression, reading = to_hiragana(expression), to_hiragana(reading)
    if surface == expression and reading and not _HAN.search(reading):
        return reading
    if not _HAN.search(surface):
        return surface
    if not reading or _HAN.search(reading):
        return None
    shared = 0
    for a, b in zip(surface, expression):
        if a != b:
            break
        shared += 1
    if not shared or not _HAN.search(surface[:shared]):
        return None
    base_tail, visible_tail = expression[shared:], surface[shared:]
    if _HAN.search(base_tail) or _HAN.search(visible_tail):
        return None
    if base_tail and not reading.endswith(base_tail):
        return None
    stem = reading[:-len(base_tail)] if base_tail else reading
    # 来る is pronounced ku-/ki-/ko- depending on its visible inflection.
    # Restrict this to a dictionary reading ending in くる; 出来る (できる)
    # is a different verb and must keep its ordinary stem.
    if expression[:shared].endswith('来') and base_tail == 'る' and reading.endswith('くる'):
        first = visible_tail[:1]
        if first in ('ま', 'た', 'て'):
            stem = stem[:-1]+'き'
        elif first in ('な', 'さ', 'ら', 'れ', 'よ', 'い'):
            stem = stem[:-1]+'こ'
        else:
            return None
    return stem+visible_tail


@dataclass(frozen=True)
class Pronunciation:
    hiragana: str
    romaji: str

    def display(self):
        return f'ひらがな: {self.hiragana}\nRomaji: {self.romaji}'


def pronunciation(surface, expression='', reading=''):
    hiragana = surface_hiragana(surface, expression, reading)
    if not hiragana:
        return None
    return Pronunciation(hiragana, to_romaji(hiragana))
