"""Holds back health and insurance sentences before a note is sent to Aivana for extraction.

Code, not AI, decides: any sentence with a word such as injury, medical, trainer or insurance stays on this
computer. The coach still sees the whole note and can add a record for those sentences by hand."""
import re

from .vocabulary import SENSITIVE_TAGS

_SENTENCE = re.compile(r'[^.!?\n]+(?:[.!?]+|$)', re.M)


def hold_back(text):
    """Return (text without health/insurance sentences, the sentences held back). Other sentences keep their exact words,
    so quotes from the AI still match the coach's original note."""
    kept, held = [], []
    for match in _SENTENCE.finditer(text or ''):
        sentence = match.group(0).strip()
        if not sentence:
            continue
        (held if is_health_or_insurance(sentence) else kept).append(sentence)
    if not held:
        return text, []
    return '\n'.join(kept), held


def is_health_or_insurance(sentence):
    return bool(SENSITIVE_TAGS.search(sentence))
