from __future__ import annotations
_VALID_RELATIONS = ('at least', 'at most', 'exactly')

def _compare(actual: int | float, expected: int | float, relation: str) -> bool:
    if relation == 'at least':
        return actual >= expected
    if relation == 'at most':
        return actual <= expected
    if relation == 'exactly':
        return actual == expected
    raise ValueError(f'unknown relation {relation!r}; expected one of {_VALID_RELATIONS}')
