from __future__ import annotations
from . import Checker, register_checker
from ._common import _compare

class ValueInSet(Checker):

    def check(self, text: str, values: list[str] | None=None, case_sensitive: bool=False, **kw) -> bool:
        if values is None:
            return True
        val = text.strip()
        if case_sensitive:
            return val in values
        return val.lower() in [str(a).lower() for a in values]

class ValueIsType(Checker):

    def check(self, text: str, expected_type: str='string', **kw) -> bool:
        val = text.strip()
        if val.startswith('"') and val.endswith('"'):
            val = val[1:-1]
        et = expected_type.lower()
        if et in ('string', 'str'):
            return True
        if et in ('int', 'integer'):
            try:
                int(val)
                return True
            except ValueError:
                return False
        if et in ('float', 'number'):
            try:
                float(val)
                return True
            except ValueError:
                return False
        if et in ('bool', 'boolean'):
            return val.lower() in ('true', 'false')
        return False

class NumericRange(Checker):

    def check(self, text: str, min: float | None=None, max: float | None=None, **kw) -> bool:
        val = text.strip()
        if val.startswith('"') and val.endswith('"'):
            val = val[1:-1]
        try:
            num = float(val)
        except ValueError:
            return False
        if min is not None and num < min:
            return False
        if max is not None and num > max:
            return False
        return True

class StringLength(Checker):

    def check(self, text: str, min: int | None=None, max: int | None=None, **kw) -> bool:
        length = len(text.strip())
        if min is not None and length < min:
            return False
        if max is not None and length > max:
            return False
        return True

class WordCount(Checker):

    def check(self, text: str, count: int, relation: str, **kw) -> bool:
        words = text.strip().split()
        return _compare(len(words), count, relation)

class NotEmpty(Checker):

    def check(self, text: str, **kw) -> bool:
        return bool(text.strip())

class Contains(Checker):

    def check(self, text: str, substring: str='', case_sensitive: bool=False, **kw) -> bool:
        if case_sensitive:
            return substring in text
        return substring.lower() in text.lower()

class NotContains(Checker):

    def check(self, text: str, substring: str='', case_sensitive: bool=False, **kw) -> bool:
        if case_sensitive:
            return substring not in text
        return substring.lower() not in text.lower()

class StartsWith(Checker):

    def check(self, text: str, prefix: str='', case_sensitive: bool=False, **kw) -> bool:
        if case_sensitive:
            return text.strip().startswith(prefix)
        return text.strip().lower().startswith(prefix.lower())

class EndsWith(Checker):

    def check(self, text: str, suffix: str='', case_sensitive: bool=False, **kw) -> bool:
        if case_sensitive:
            return text.strip().endswith(suffix)
        return text.strip().lower().endswith(suffix.lower())

class IntegerOnly(Checker):

    def check(self, text: str, **kw) -> bool:
        val = text.strip()
        if val.startswith('"') and val.endswith('"'):
            val = val[1:-1]
        try:
            int(val)
            return True
        except (ValueError, TypeError):
            return False
register_checker('prop.value_in_set', ValueInSet())
register_checker('prop.value_is_type', ValueIsType())
register_checker('prop.numeric_range', NumericRange())
register_checker('prop.string_length', StringLength())
register_checker('prop.word_count', WordCount())
register_checker('prop.not_empty', NotEmpty())
register_checker('prop.contains', Contains())
register_checker('prop.not_contains', NotContains())
register_checker('prop.starts_with', StartsWith())
register_checker('prop.ends_with', EndsWith())
register_checker('prop.integer_only', IntegerOnly())
