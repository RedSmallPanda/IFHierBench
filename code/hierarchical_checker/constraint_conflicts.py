from __future__ import annotations
STRING_CONSTRAINTS: set[str] = {'string.string_length', 'string.value_in_set', 'string.contains', 'string.not_contains', 'string.starts_with', 'string.num_words', 'string.num_sentences', 'string.nth_paragraph_first_word', 'string.keyword_frequency', 'string.letter_frequency', 'string.capital_letters', 'string.lowercase_letters', 'string.capital_word_frequency', 'string.comma', 'string.quotation', 'string.end_checker', 'string.title', 'string.bullet_list', 'string.section_checker', 'string.highlight_section', 'string.postscript', 'string.placeholder', 'string.two_responses', 'string.repeat_prompt', 'string.constrained_response'}
CONTAINER_CONSTRAINTS: set[str] = {'json.has_keys', 'json.key_count', 'array.length', 'list.items_unique', 'markdown.heading_count', 'markdown.has_heading', 'markdown.has_code_block', 'labeled.has_labels', 'labeled.section_count'}
_CASE_GROUP: set[str] = {'string.capital_word_frequency', 'string.title'}
_PARAGRAPH_GROUP: set[str] = {'string.nth_paragraph_first_word'}
_FORMAT_MARKERS: set[str] = {'string.bullet_list', 'string.section_checker', 'string.highlight_section', 'string.placeholder', 'string.postscript', 'string.title'}
_ALL_CONSTRAINTS = STRING_CONSTRAINTS | CONTAINER_CONSTRAINTS

def _init_self_conflicts() -> dict[str, set[str]]:
    return {cid: {cid} for cid in _ALL_CONSTRAINTS}
CONSTRAINT_CONFLICTS: dict[str, set[str]] = _init_self_conflicts()
for _excl in ('string.value_in_set', 'string.two_responses', 'string.repeat_prompt', 'string.constrained_response', 'string.capital_letters', 'string.lowercase_letters'):
    CONSTRAINT_CONFLICTS[_excl] |= STRING_CONSTRAINTS
for _a in _CASE_GROUP:
    CONSTRAINT_CONFLICTS[_a] |= _CASE_GROUP
for _a in _FORMAT_MARKERS:
    CONSTRAINT_CONFLICTS[_a] |= _FORMAT_MARKERS
_SECTION_STRUCTURAL = {'string.num_sentences', 'string.nth_paragraph_first_word', 'string.bullet_list', 'string.highlight_section'}
CONSTRAINT_CONFLICTS['string.section_checker'] |= _SECTION_STRUCTURAL
CONSTRAINT_CONFLICTS['string.bullet_list'] |= {'string.num_sentences', 'string.nth_paragraph_first_word'}
CONSTRAINT_CONFLICTS['string.quotation'] |= {'string.starts_with', 'string.end_checker'}
CONSTRAINT_CONFLICTS['string.postscript'].add('string.nth_paragraph_first_word')
CONSTRAINT_CONFLICTS['string.title'].add('string.nth_paragraph_first_word')
for _a in ('string.two_responses', 'string.repeat_prompt', 'string.constrained_response'):
    for _b in ('string.two_responses', 'string.repeat_prompt', 'string.constrained_response'):
        CONSTRAINT_CONFLICTS[_a].add(_b)

def conflict_make(conflicts: dict[str, set[str]]) -> dict[str, set[str]]:
    for key in list(conflicts):
        for k in list(conflicts[key]):
            conflicts.setdefault(k, {k}).add(key)
        conflicts[key].add(key)
    return conflicts
CONSTRAINT_CONFLICTS = conflict_make(CONSTRAINT_CONFLICTS)

def conflicts_with(constraint_id: str, applied: set[str]) -> str | None:
    forbidden = CONSTRAINT_CONFLICTS.get(constraint_id, {constraint_id})
    hit = forbidden & applied
    hit.discard(constraint_id)
    if not hit:
        return None
    return f'conflicts with already-applied {sorted(hit)[0]}'
