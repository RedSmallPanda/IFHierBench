from __future__ import annotations
MERGEABLE_CHECKERS: frozenset[str] = frozenset({'ifeval.quotation', 'ifeval.keyword', 'ifeval.nth_paragraph_first_word', 'ifeval.comma', 'ifeval.forbidden_words', 'ifeval.keyword_frequency', 'ifeval.capital_word_frequency'})
CF_B_PARENT_CHECKERS: frozenset[str] = frozenset({'struct.markdown_has_heading', 'struct.json_has_keys', 'struct.has_labeled_sections'})

def _k(*checkers: str) -> tuple[str, ...]:
    return tuple(sorted(checkers))
MERGE_TEMPLATES_2TUPLE: dict[tuple[str, ...], str] = {_k('ifeval.quotation', 'ifeval.keyword'): 'Wrap {scope} in double quotation marks, and make sure {kw_phrase} appears inside.', _k('ifeval.quotation', 'ifeval.nth_paragraph_first_word'): 'Wrap {scope} in double quotation marks. Inside, it must have exactly {n_total} paragraphs, with the {nth_ord} paragraph beginning with the word "{w}".', _k('ifeval.quotation', 'ifeval.comma'): 'Wrap {scope} in double quotation marks, and use no commas anywhere inside.', _k('ifeval.quotation', 'ifeval.forbidden_words'): 'Wrap {scope} in double quotation marks, and never use {fw_phrase} inside.', _k('ifeval.keyword', 'ifeval.nth_paragraph_first_word'): '{scope} must have exactly {n_total} paragraphs, the {nth_ord} paragraph beginning with "{w}", and {kw_phrase} must appear somewhere in it.', _k('ifeval.comma', 'ifeval.nth_paragraph_first_word'): '{scope} must contain exactly {n_total} paragraphs, with the {nth_ord} paragraph beginning with "{w}", and no comma may appear anywhere.', _k('ifeval.comma', 'ifeval.keyword'): '{scope} must not contain any commas, and {kw_phrase} must appear in it.', _k('ifeval.forbidden_words', 'ifeval.nth_paragraph_first_word'): '{scope} must have exactly {n_total} paragraphs, the {nth_ord} beginning with "{w}", and {fw_phrase} must not appear.', _k('ifeval.forbidden_words', 'ifeval.keyword'): '{scope} must include {kw_phrase} but must never use {fw_phrase}.', _k('ifeval.comma', 'ifeval.forbidden_words'): '{scope} must contain no commas and must never use {fw_phrase}.', _k('ifeval.keyword_frequency', 'ifeval.quotation'): 'Wrap {scope} in double quotation marks, and {freq_phrase} inside.', _k('ifeval.capital_word_frequency', 'ifeval.quotation'): 'Wrap {scope} in double quotation marks, with {cap_rel} {cap_n} fully-capitalised words inside.', _k('ifeval.keyword_frequency', 'ifeval.nth_paragraph_first_word'): '{scope} must have exactly {n_total} paragraphs, the {nth_ord} beginning with "{w}", and {freq_phrase} in it.', _k('ifeval.capital_word_frequency', 'ifeval.comma'): '{scope} must use no commas, with {cap_rel} {cap_n} fully-capitalised words.', _k('ifeval.comma', 'ifeval.keyword_frequency'): '{scope} must use no commas, and {freq_phrase} in it.', _k('ifeval.keyword', 'ifeval.keyword_frequency'): '{scope} must include {kw_phrase}, and {freq_phrase} in it.', _k('ifeval.forbidden_words', 'ifeval.keyword_frequency'): 'In {scope}, {freq_phrase}, and {fw_phrase} must never appear.', _k('ifeval.capital_word_frequency', 'ifeval.nth_paragraph_first_word'): '{scope} must have exactly {n_total} paragraphs, the {nth_ord} beginning with "{w}", and use {cap_rel} {cap_n} fully-capitalised words.', _k('ifeval.capital_word_frequency', 'ifeval.keyword'): '{scope} must include {kw_phrase}, with {cap_rel} {cap_n} fully-capitalised words.', _k('ifeval.capital_word_frequency', 'ifeval.forbidden_words'): '{scope} must never use {fw_phrase}, and use {cap_rel} {cap_n} fully-capitalised words.'}
MERGE_TEMPLATES_3TUPLE: dict[tuple[str, ...], str] = {_k('ifeval.quotation', 'ifeval.keyword', 'ifeval.nth_paragraph_first_word'): 'Wrap {scope} in double quotation marks. Inside, it must have exactly {n_total} paragraphs with the {nth_ord} beginning with "{w}", and {kw_phrase} must appear.', _k('ifeval.quotation', 'ifeval.keyword', 'ifeval.comma'): 'Wrap {scope} in double quotation marks, include {kw_phrase} inside, and use no commas.', _k('ifeval.quotation', 'ifeval.comma', 'ifeval.nth_paragraph_first_word'): 'Wrap {scope} in double quotation marks with no commas inside. The content must consist of exactly {n_total} paragraphs, the {nth_ord} beginning with "{w}".', _k('ifeval.quotation', 'ifeval.forbidden_words', 'ifeval.nth_paragraph_first_word'): 'Wrap {scope} in double quotation marks. Inside, it must have exactly {n_total} paragraphs with the {nth_ord} beginning with "{w}", and {fw_phrase} must not appear.', _k('ifeval.quotation', 'ifeval.forbidden_words', 'ifeval.keyword'): 'Wrap {scope} in double quotation marks. Inside, include {kw_phrase} but never use {fw_phrase}.', _k('ifeval.quotation', 'ifeval.comma', 'ifeval.forbidden_words'): 'Wrap {scope} in double quotation marks, with no commas inside, and never use {fw_phrase}.', _k('ifeval.comma', 'ifeval.keyword', 'ifeval.nth_paragraph_first_word'): '{scope} must contain exactly {n_total} paragraphs, the {nth_ord} beginning with "{w}", with no commas anywhere and {kw_phrase} appearing somewhere.', _k('ifeval.forbidden_words', 'ifeval.keyword', 'ifeval.nth_paragraph_first_word'): '{scope} must have exactly {n_total} paragraphs, the {nth_ord} beginning with "{w}". Include {kw_phrase} and never use {fw_phrase}.', _k('ifeval.comma', 'ifeval.forbidden_words', 'ifeval.nth_paragraph_first_word'): '{scope} must have exactly {n_total} paragraphs, the {nth_ord} beginning with "{w}", with no commas, and {fw_phrase} must never appear.', _k('ifeval.comma', 'ifeval.forbidden_words', 'ifeval.keyword'): '{scope} must use no commas, include {kw_phrase}, and never use {fw_phrase}.', _k('ifeval.quotation', 'ifeval.comma', 'ifeval.capital_word_frequency'): 'Wrap {scope} in double quotation marks with no commas inside, and use {cap_rel} {cap_n} fully-capitalised words.', _k('ifeval.quotation', 'ifeval.keyword_frequency', 'ifeval.nth_paragraph_first_word'): 'Wrap {scope} in double quotation marks. Inside, it must have exactly {n_total} paragraphs with the {nth_ord} beginning with "{w}", and {freq_phrase}.', _k('ifeval.quotation', 'ifeval.keyword', 'ifeval.keyword_frequency'): 'Wrap {scope} in double quotation marks. Inside, include {kw_phrase}, and {freq_phrase}.', _k('ifeval.quotation', 'ifeval.comma', 'ifeval.keyword_frequency'): 'Wrap {scope} in double quotation marks with no commas inside, and {freq_phrase}.', _k('ifeval.quotation', 'ifeval.forbidden_words', 'ifeval.keyword_frequency'): 'Wrap {scope} in double quotation marks. Inside, {freq_phrase}, and {fw_phrase} must never appear.', _k('ifeval.quotation', 'ifeval.capital_word_frequency', 'ifeval.keyword'): 'Wrap {scope} in double quotation marks, include {kw_phrase} inside, and use {cap_rel} {cap_n} fully-capitalised words.', _k('ifeval.quotation', 'ifeval.capital_word_frequency', 'ifeval.nth_paragraph_first_word'): 'Wrap {scope} in double quotation marks. Inside, it must have exactly {n_total} paragraphs with the {nth_ord} beginning with "{w}", and use {cap_rel} {cap_n} fully-capitalised words.', _k('ifeval.quotation', 'ifeval.capital_word_frequency', 'ifeval.forbidden_words'): 'Wrap {scope} in double quotation marks. Never use {fw_phrase} inside, with {cap_rel} {cap_n} fully-capitalised words.'}
_ORDINALS = {1: 'first', 2: 'second', 3: 'third', 4: 'fourth', 5: 'fifth', 6: 'sixth', 7: 'seventh', 8: 'eighth', 9: 'ninth', 10: 'tenth'}

def ordinal(n: int) -> str:
    return _ORDINALS.get(n, f'{n}th')

def _join_and(items: list[str]) -> str:
    if not items:
        return ''
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f'{items[0]} and {items[1]}'
    return ', '.join(items[:-1]) + f', and {items[-1]}'

def keyword_phrase(keywords: list[str]) -> str:
    quoted = [f'"{w}"' for w in keywords]
    head = 'the word' if len(quoted) == 1 else 'the words'
    return f'{head} {_join_and(quoted)}'

def forbidden_phrase(forbidden: list[str]) -> str:
    quoted = [f'"{w}"' for w in forbidden]
    head = 'the word' if len(quoted) == 1 else 'the words'
    return f'{head} {_join_and(quoted)}'
_REL_TO_PHRASE = {'at_least': 'at least', 'at_most': 'at most', 'eq': 'exactly', 'exactly': 'exactly', 'at least': 'at least', 'at most': 'at most'}

def _rel_phrase(rel: str) -> str:
    return _REL_TO_PHRASE.get(rel, rel)

def freq_phrase(specs: list[list]) -> str:
    parts = []
    for (i, spec) in enumerate(specs):
        (word, rel, count) = (spec[0], spec[1], spec[2])
        verb = 'must appear' if i == 0 else ''
        unit = 'time' if count == 1 else 'times'
        if verb:
            parts.append(f'the word "{word}" {verb} {_rel_phrase(rel)} {count} {unit}')
        else:
            parts.append(f'the word "{word}" {_rel_phrase(rel)} {count} {unit}')
    return _join_and(parts)

def build_slots(scope_alias: str, children_by_checker: dict[str, dict]) -> dict:
    slots: dict[str, str] = {'scope': scope_alias}
    if 'ifeval.keyword' in children_by_checker:
        kws = children_by_checker['ifeval.keyword'].get('keywords', [])
        slots['kw_phrase'] = keyword_phrase(kws)
    if 'ifeval.forbidden_words' in children_by_checker:
        fws = children_by_checker['ifeval.forbidden_words'].get('forbidden_words', [])
        slots['fw_phrase'] = forbidden_phrase(fws)
    if 'ifeval.keyword_frequency' in children_by_checker:
        specs = children_by_checker['ifeval.keyword_frequency'].get('specs', [])
        slots['freq_phrase'] = freq_phrase(specs)
    if 'ifeval.nth_paragraph_first_word' in children_by_checker:
        p = children_by_checker['ifeval.nth_paragraph_first_word']
        slots['n_total'] = p.get('count')
        slots['nth_ord'] = ordinal(p.get('nth_paragraph'))
        slots['w'] = p.get('first_word', '')
    if 'ifeval.capital_word_frequency' in children_by_checker:
        p = children_by_checker['ifeval.capital_word_frequency']
        slots['cap_rel'] = _rel_phrase(p.get('relation', ''))
        slots['cap_n'] = p.get('count')
    return slots
