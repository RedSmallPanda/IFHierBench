from __future__ import annotations
import json
import re
from . import Checker, register_checker
from ._common import _compare
from ..sent_utils import count_sentences_punkt

class KeywordChecker(Checker):

    def check(self, text: str, keywords: list[str] | None=None, **kw) -> bool:
        if not keywords:
            return True
        text_lower = text.lower()
        return all((kw_item.lower() in text_lower for kw_item in keywords))

class KeywordFrequencyChecker(Checker):
    _SPEC_REL_MAP = {'eq': 'exactly', 'at_least': 'at least', 'at_most': 'at most'}

    def check(self, text: str, keyword: str='', count: int | None=None, relation: str | None=None, specs: list | None=None, **kw) -> bool:
        if specs:
            text_lower = text.lower()
            for entry in specs:
                (w, rel, n) = (entry[0], entry[1], entry[2])
                rel_norm = self._SPEC_REL_MAP.get(rel, rel)
                if not _compare(text_lower.count(w.lower()), n, rel_norm):
                    return False
            return True
        if count is None or relation is None:
            raise TypeError('KeywordFrequencyChecker requires (keyword, count, relation) or specs=[...]')
        actual = text.lower().count(keyword.lower())
        return _compare(actual, count, relation)

class ForbiddenWordsChecker(Checker):

    def check(self, text: str, forbidden_words: list[str] | None=None, **kw) -> bool:
        if not forbidden_words:
            return True
        text_lower = text.lower()
        return not any((w.lower() in text_lower for w in forbidden_words))

class NumberOfWords(Checker):

    def check(self, text: str, count: int, relation: str, **kw) -> bool:
        actual = len(text.split())
        return _compare(actual, count, relation)

class NumberOfSentences(Checker):

    def check(self, text: str, count: int, relation: str, **kw) -> bool:
        return _compare(count_sentences_punkt(text), count, relation)

class ParagraphChecker(Checker):

    def check(self, text: str, count: int, relation: str, **kw) -> bool:
        paragraphs = [p.strip() for p in re.split('\\n\\s*\\n', text) if p.strip()]
        return _compare(len(paragraphs), count, relation)

class JsonFormatChecker(Checker):

    def check(self, text: str, **kw) -> bool:
        text = text.strip()
        for prefix in ('```json', '```JSON', '```'):
            if text.startswith(prefix):
                text = text[len(prefix):]
                break
        if text.endswith('```'):
            text = text[:-3]
        try:
            json.loads(text.strip())
            return True
        except (json.JSONDecodeError, ValueError):
            return False

class BulletListChecker(Checker):

    def check(self, text: str, count: int, relation: str, **kw) -> bool:
        bullets = re.findall('^\\s*[\\*\\-\\+]\\s+.+$', text, re.MULTILINE)
        if not bullets:
            bullets = re.findall('^\\s*\\d+[\\.\\)]\\s+.+$', text, re.MULTILINE)
        return _compare(len(bullets), count, relation)

class SectionChecker(Checker):

    def check(self, text: str, count: int, relation: str, section_spliter: str='##', **kw) -> bool:
        pattern = re.compile('^' + re.escape(section_spliter) + '\\s+', re.MULTILINE)
        sections = pattern.findall(text)
        return _compare(len(sections), count, relation)

class HighlightSectionChecker(Checker):

    def check(self, text: str, count: int, relation: str, **kw) -> bool:
        highlights = re.findall('\\*[^*\\n]+\\*', text)
        return _compare(len(highlights), count, relation)

class TitleChecker(Checker):

    def check(self, text: str, **kw) -> bool:
        if re.search('<<[^>]+>>', text):
            return True
        if re.match('^#\\s+.+', text.strip()):
            return True
        return False

class PlaceholderChecker(Checker):

    def check(self, text: str, count: int, relation: str, **kw) -> bool:
        placeholders = re.findall('\\[[A-Z][A-Z _]{0,30}\\]', text)
        return _compare(len(placeholders), count, relation)

class EndChecker(Checker):

    def check(self, text: str, end_phrase: str='', **kw) -> bool:
        return text.strip().lower().endswith(end_phrase.lower())

class PostscriptChecker(Checker):

    def check(self, text: str, postscript_marker: str='P.S.', **kw) -> bool:
        return postscript_marker.lower() in text.lower()

class CapitalLettersChecker(Checker):

    def check(self, text: str, **kw) -> bool:
        alpha_chars = [c for c in text if c.isalpha()]
        return all((c.isupper() for c in alpha_chars)) if alpha_chars else False

class LowercaseLettersChecker(Checker):

    def check(self, text: str, **kw) -> bool:
        alpha_chars = [c for c in text if c.isalpha()]
        return all((c.islower() for c in alpha_chars)) if alpha_chars else False

class CommaChecker(Checker):

    def check(self, text: str, **kw) -> bool:
        return ',' not in text

class LetterFrequencyChecker(Checker):
    _SPEC_REL_MAP = {'eq': 'exactly', 'at_least': 'at least', 'at_most': 'at most'}

    def check(self, text: str, letter: str='e', count: int | None=None, relation: str | None=None, specs: list | None=None, **kw) -> bool:
        if specs:
            text_lower = text.lower()
            for entry in specs:
                (L, rel, n) = (entry[0], entry[1], entry[2])
                rel_norm = self._SPEC_REL_MAP.get(rel, rel)
                if not _compare(text_lower.count(L.lower()), n, rel_norm):
                    return False
            return True
        if count is None or relation is None:
            raise TypeError('LetterFrequencyChecker requires (letter, count, relation) or specs=[...]')
        actual = text.lower().count(letter.lower())
        return _compare(actual, count, relation)

class QuotationChecker(Checker):

    def check(self, text: str, **kw) -> bool:
        text = text.strip()
        return text.startswith('"') and text.endswith('"') or (text.startswith('“') and text.endswith('”'))

class RepeatPromptChecker(Checker):

    def check(self, text: str, prompt_to_repeat: str='', **kw) -> bool:
        if not prompt_to_repeat:
            return True
        return text.strip().lower().startswith(prompt_to_repeat.strip().lower())

class TwoResponsesChecker(Checker):

    def check(self, text: str, **kw) -> bool:
        return bool(re.search('\\*{5,}', text))

class ParagraphFirstWordCheck(Checker):
    _STRIP_CHARS = '\'"'
    _STOP_PUNCT = set('.,?!\'":;')

    def check(self, text: str, count: int, nth_paragraph: int, first_word: str, **kw) -> bool:
        paragraphs = re.split('\\n\\n', text)
        non_empty = [p for p in paragraphs if p.strip()]
        if nth_paragraph > len(non_empty):
            return False
        paragraph = non_empty[nth_paragraph - 1].strip()
        if not paragraph:
            return False
        word = paragraph.split()[0].strip().lstrip(self._STRIP_CHARS)
        extracted = ''
        for ch in word:
            if ch in self._STOP_PUNCT:
                break
            extracted += ch.lower()
        return len(non_empty) == count and extracted == first_word.lower()

class ConstrainedResponseChecker(Checker):
    _DEFAULT_RESPONSES = ('My answer is yes.', 'My answer is no.', 'My answer is maybe.')

    def check(self, text: str, responses: list[str] | None=None, **kw) -> bool:
        allowed = responses or self._DEFAULT_RESPONSES
        text = text.strip()
        return any((option in text for option in allowed))

class CapitalWordFrequencyChecker(Checker):

    def check(self, text: str, count: int, relation: str, **kw) -> bool:
        words = re.findall('\\b\\w+\\b', text)
        capital_words = sum((1 for w in words if w.isupper()))
        return _compare(capital_words, count, relation)
register_checker('ifeval.keyword', KeywordChecker())
register_checker('ifeval.keyword_frequency', KeywordFrequencyChecker())
register_checker('ifeval.forbidden_words', ForbiddenWordsChecker())
register_checker('ifeval.num_words', NumberOfWords())
register_checker('ifeval.num_sentences', NumberOfSentences())
register_checker('ifeval.json_format', JsonFormatChecker())
register_checker('ifeval.bullet_list', BulletListChecker())
register_checker('ifeval.section_checker', SectionChecker())
register_checker('ifeval.paragraph', ParagraphChecker())
register_checker('ifeval.highlight_section', HighlightSectionChecker())
register_checker('ifeval.title', TitleChecker())
register_checker('ifeval.placeholder', PlaceholderChecker())
register_checker('ifeval.end_checker', EndChecker())
register_checker('ifeval.postscript', PostscriptChecker())
register_checker('ifeval.capital_letters', CapitalLettersChecker())
register_checker('ifeval.lowercase_letters', LowercaseLettersChecker())
register_checker('ifeval.comma', CommaChecker())
register_checker('ifeval.letter_frequency', LetterFrequencyChecker())
register_checker('ifeval.quotation', QuotationChecker())
register_checker('ifeval.repeat_prompt', RepeatPromptChecker())
register_checker('ifeval.two_responses', TwoResponsesChecker())
register_checker('ifeval.nth_paragraph_first_word', ParagraphFirstWordCheck())
register_checker('ifeval.constrained_response', ConstrainedResponseChecker())
register_checker('ifeval.capital_word_frequency', CapitalWordFrequencyChecker())
