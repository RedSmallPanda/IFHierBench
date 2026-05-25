from __future__ import annotations
import nltk

def count_sentences_punkt(text: str) -> int:
    return len(nltk.sent_tokenize(text))
