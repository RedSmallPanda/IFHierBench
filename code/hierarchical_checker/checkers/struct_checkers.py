from __future__ import annotations
import json
import re
from . import Checker, register_checker
from ._common import _compare

def _strip_md_fence(text: str) -> str:
    text = text.strip()
    for prefix in ('```json', '```JSON', '```'):
        if text.startswith(prefix):
            text = text[len(prefix):]
            break
    if text.endswith('```'):
        text = text[:-3]
    return text.strip()

def _parse_json(text: str):
    try:
        return json.loads(_strip_md_fence(text))
    except (json.JSONDecodeError, ValueError):
        return None

class IsValidJson(Checker):

    def check(self, text: str, allow_array: bool=True, **kw) -> bool:
        obj = _parse_json(text)
        if obj is None:
            return False
        if not allow_array and isinstance(obj, list):
            return False
        return True

class JsonHasKeys(Checker):

    def check(self, text: str, keys: list[str] | None=None, exact: bool=False, **kw) -> bool:
        if keys is None:
            return True
        obj = _parse_json(text)
        if not isinstance(obj, dict):
            return False
        obj_keys = set(obj.keys())
        required = set(keys)
        if exact:
            return obj_keys == required
        return required.issubset(obj_keys)

class JsonKeyCount(Checker):

    def check(self, text: str, count: int, relation: str, **kw) -> bool:
        obj = _parse_json(text)
        if not isinstance(obj, dict):
            return False
        return _compare(len(obj), count, relation)

class JsonArrayLength(Checker):

    def check(self, text: str, count: int, relation: str, **kw) -> bool:
        obj = _parse_json(text)
        if not isinstance(obj, list):
            return False
        return _compare(len(obj), count, relation)

class JsonValueType(Checker):
    _TYPE_MAP = {'string': str, 'str': str, 'int': int, 'integer': int, 'float': float, 'number': (int, float), 'bool': bool, 'boolean': bool, 'list': list, 'array': list, 'dict': dict, 'object': dict, 'null': type(None), 'none': type(None)}

    def check(self, text: str, key: str='', expected_type: str='string', **kw) -> bool:
        obj = _parse_json(text)
        if not isinstance(obj, dict) or key not in obj:
            return False
        py_type = self._TYPE_MAP.get(expected_type.lower())
        if py_type is None:
            return False
        return isinstance(obj[key], py_type)

def _parse_json_array(text: str) -> list | None:
    obj = _parse_json(text)
    return obj if isinstance(obj, list) else None

class IsValidList(Checker):

    def check(self, text: str, **kw) -> bool:
        return _parse_json_array(text) is not None

class ListItemCount(Checker):

    def check(self, text: str, count: int, relation: str, **kw) -> bool:
        items = _parse_json_array(text)
        if items is None:
            return False
        return _compare(len(items), count, relation)

class ListItemsUnique(Checker):

    def check(self, text: str, **kw) -> bool:
        items = _parse_json_array(text)
        if items is None:
            return False
        seen = [json.dumps(it, ensure_ascii=False, sort_keys=True) for it in items]
        return len(seen) == len(set(seen))

class IsValidMarkdown(Checker):

    def check(self, text: str, **kw) -> bool:
        md_indicators = ['^#{1,6}\\s+', '\\*\\*[^*]+\\*\\*', '\\*[^*]+\\*', '```', '^\\s*[\\*\\-\\+]\\s+', '^\\s*\\d+[\\.\\)]\\s+', '\\[.+\\]\\(.+\\)']
        for pat in md_indicators:
            if re.search(pat, text, re.MULTILINE):
                return True
        return False

class MarkdownHeadingCount(Checker):

    def check(self, text: str, count: int, relation: str, level: int | None=None, **kw) -> bool:
        if level is not None:
            pattern = re.compile(f"^[ ]{{0,3}}{'#' * level}(?!#)\\s+.+$", re.MULTILINE)
        else:
            pattern = re.compile('^[ ]{0,3}#{1,6}\\s+.+$', re.MULTILINE)
        actual = len(pattern.findall(text))
        return _compare(actual, count, relation)

class MarkdownHasHeading(Checker):

    def check(self, text: str, headings: list | None=None, heading_text: str='', level: int | None=None, **kw) -> bool:
        reqs: list[tuple[str, int | None]] = []
        if headings:
            for h in headings:
                if isinstance(h, (list, tuple)) and len(h) >= 2:
                    reqs.append((str(h[0]), h[1]))
                elif isinstance(h, dict):
                    reqs.append((str(h.get('text', '')), h.get('level')))
        elif heading_text:
            reqs.append((heading_text, level))
        if not reqs:
            return True
        pattern = re.compile('^[ ]{0,3}(#{1,6})\\s+(.+?)(?:\\s+#+)?\\s*$', re.MULTILINE)
        found = [(len(m.group(1)), m.group(2).strip().lower()) for m in pattern.finditer(text)]
        for (req_text, req_level) in reqs:
            target = req_text.lower()
            if not any(((req_level is None or h_level == req_level) and h_text == target for (h_level, h_text) in found)):
                return False
        return True

class MarkdownHasCodeBlock(Checker):

    def check(self, text: str, count: int, relation: str, language: str | None=None, **kw) -> bool:
        if language:
            pattern = re.compile(f'```{re.escape(language)}\\s*\\n.*?```', re.DOTALL | re.IGNORECASE)
        else:
            pattern = re.compile('```(\\w+)?\\s*\\n.*?```', re.DOTALL)
        matches = pattern.findall(text)
        return _compare(len(matches), count, relation)
_LABEL_PAT = re.compile('^\\*{0,2}([A-Za-z][A-Za-z0-9 _/&-]{0,60})\\*{0,2}\\s*:', re.MULTILINE)

class HasLabeledSections(Checker):

    def check(self, text: str, labels: list[str] | None=None, **kw) -> bool:
        found = [m.group(1).strip().lower() for m in _LABEL_PAT.finditer(text)]
        if labels is None:
            return len(found) > 0
        return all((lb.lower().rstrip(':') in found for lb in labels))

class LabeledSectionCount(Checker):

    def check(self, text: str, count: int, relation: str, **kw) -> bool:
        found = _LABEL_PAT.findall(text)
        return _compare(len(found), count, relation)
register_checker('struct.is_valid_json', IsValidJson())
register_checker('struct.json_has_keys', JsonHasKeys())
register_checker('struct.json_key_count', JsonKeyCount())
register_checker('struct.json_array_length', JsonArrayLength())
register_checker('struct.json_value_type', JsonValueType())
register_checker('struct.is_valid_list', IsValidList())
register_checker('struct.list_item_count', ListItemCount())
register_checker('struct.list_items_unique', ListItemsUnique())
register_checker('struct.is_valid_markdown', IsValidMarkdown())
register_checker('struct.markdown_heading_count', MarkdownHeadingCount())
register_checker('struct.markdown_has_heading', MarkdownHasHeading())
register_checker('struct.markdown_has_code_block', MarkdownHasCodeBlock())
register_checker('struct.has_labeled_sections', HasLabeledSections())
register_checker('struct.labeled_section_count', LabeledSectionCount())
