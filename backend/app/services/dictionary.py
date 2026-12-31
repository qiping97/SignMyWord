"""Looks up words in the ASL Signbank GIFs.

Files are named by gloss: DOG-NOSE.gif. When a word has several signs, a lowercase or
number suffix tells them apart: DOGsnap.gif, CAT8.gif. Those are listed as variants.
"""

import re
from collections import defaultdict
from pathlib import Path

from pydantic import BaseModel

# Words people use whose sign is filed under another gloss.
SYNONYMS = {
    "mom": "mother", "mommy": "mother", "mum": "mother", "mama": "mother",
    "dad": "father", "daddy": "father", "papa": "father",
    "grandma": "grandmother", "granny": "grandmother", "grandpa": "grandfather",
    "kid": "child", "toddler": "child", "puppy": "dog", "kitten": "cat", "bunny": "rabbit",
    "sea": "ocean", "automobile": "car", "bike": "bicycle", "plane": "airplane",
    "sofa": "couch", "cooking": "cook", "woods": "forest", "photo": "picture",
    "glad": "happy", "big": "large", "television": "tv", "blossom": "flower",
}  # fmt: skip

GLOSS = re.compile(r"([A-Z0-9'&-]*[A-Z'])(?:[a-z]*[0-9]*|_[0-9]+)")


class Sign(BaseModel):
    id: str  # the file name without .gif
    gloss: str


class LookupResult(BaseModel):
    word: str
    signs: list[Sign]


class Dictionary:
    def __init__(self, folder: Path):
        self.folder = folder
        self._by_gloss: dict[str, list[Sign]] = defaultdict(list)
        self._files: dict[str, Path] = {}
        for path in sorted(folder.glob("*.gif")) if folder.is_dir() else []:
            self._files[path.stem] = path
            # Gestures and descriptions, such as "i(nah)" and "DS_a(description)", aren't words.
            if match := GLOSS.fullmatch(path.stem):
                self._by_gloss[match[1]].append(Sign(id=path.stem, gloss=match[1]))

    def __len__(self) -> int:
        return len(self._files)

    def path(self, sign_id: str) -> Path | None:
        return self._files.get(sign_id)

    def lookup(self, word: str, exact: bool = False) -> LookupResult:
        """The signs for a word. Unless `exact`, "red kite" may find "kite"."""
        for form in _forms(word, exact):
            if signs := self._by_gloss.get(form):
                return LookupResult(word=word, signs=signs)
        return LookupResult(word=word, signs=[])


def _forms(phrase: str, exact: bool) -> list[str]:
    """Glosses to try, best first: the phrase, its base forms, then its last word unless `exact`."""
    words = re.findall(r"[a-z0-9']+", phrase.lower().replace("\u2019", "'"))
    if words and words[0] in ("a", "an", "the"):
        words = words[1:]
    if not words:
        return []
    forms = []
    for start in dict.fromkeys((0,) if exact else (0, len(words) - 1)):
        head, last = words[start:-1], words[-1]
        for base in _base_forms(last):
            forms.append("-".join([*head, base]).upper())
    return list(dict.fromkeys(forms))


def _base_forms(word: str) -> list[str]:
    forms = [word]
    if word.endswith("ies"):
        forms.append(word[:-3] + "y")
    if word.endswith("es"):
        forms.append(word[:-2])
    if word.endswith("s") and not word.endswith("ss"):
        forms.append(word[:-1])
    for ending in ("ing", "ed"):
        stem = word.removesuffix(ending)
        if stem != word and len(stem) > 2:
            forms += [stem, stem + "e"]
            if stem[-1] == stem[-2]:
                forms.append(stem[:-1])
    return [f for form in forms for f in ([form, SYNONYMS[form]] if form in SYNONYMS else [form])]
