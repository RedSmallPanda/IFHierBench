from __future__ import annotations
import json
import re
from typing import Any
from . import Extractor, ExtractResult, check_expected_kind, register_extractor

def _serialize(val: Any) -> str:
    if isinstance(val, str):
        return val
    return json.dumps(val, ensure_ascii=False)

def _strip_json_fences(text: str) -> str:
    text = text.strip()
    for prefix in ('```json', '```Json', '```JSON', '```'):
        if text.startswith(prefix):
            text = text[len(prefix):]
            break
    if text.endswith('```'):
        text = text[:-3]
    return text.strip()

def _parse_json(text: str, strip_fences: bool=True) -> tuple[Any, str | None]:
    raw = _strip_json_fences(text) if strip_fences else text.strip()
    try:
        return (json.loads(raw), None)
    except (json.JSONDecodeError, ValueError) as e:
        return (None, f'Invalid JSON: {e}')

class JsonParseExtractor(Extractor):

    def extract(self, text: str, strip_fences: bool=True, **kw) -> ExtractResult:
        (obj, err) = _parse_json(text, strip_fences)
        if err:
            return ExtractResult(success=False, error=err)
        return ExtractResult(success=True, values=[json.dumps(obj, ensure_ascii=False)])

class JsonKeyExtractor(Extractor):

    def extract(self, text: str, key: str='', expected_kind: str | None=None, **kw) -> ExtractResult:
        (obj, err) = _parse_json(text)
        if err:
            return ExtractResult(success=False, error=err)
        if not isinstance(obj, dict):
            return ExtractResult(success=False, error='JSON is not an object')
        if key not in obj:
            return ExtractResult(success=False, error=f"Key '{key}' not found")
        val = obj[key]
        kind_err = check_expected_kind(val, expected_kind)
        if kind_err is not None:
            return ExtractResult(success=False, error=f"key '{key}': {kind_err}")
        return ExtractResult(success=True, values=[_serialize(val)])

class JsonIndexExtractor(Extractor):

    def extract(self, text: str, index: int=0, expected_kind: str | None=None, **kw) -> ExtractResult:
        (obj, err) = _parse_json(text)
        if err:
            return ExtractResult(success=False, error=err)
        if not isinstance(obj, list):
            return ExtractResult(success=False, error='JSON is not an array')
        if index < 0 or index >= len(obj):
            return ExtractResult(success=False, error=f'Index {index} out of range (array length {len(obj)})')
        val = obj[index]
        kind_err = check_expected_kind(val, expected_kind)
        if kind_err is not None:
            return ExtractResult(success=False, error=f'index {index}: {kind_err}')
        return ExtractResult(success=True, values=[_serialize(val)])

class JsonKeysExtractor(Extractor):

    def extract(self, text: str, **kw) -> ExtractResult:
        (obj, err) = _parse_json(text)
        if err:
            return ExtractResult(success=False, error=err)
        if not isinstance(obj, dict):
            return ExtractResult(success=False, error='JSON is not an object')
        return ExtractResult(success=True, values=[json.dumps(list(obj.keys()), ensure_ascii=False)])

class JsonKeyNamesExtractor(Extractor):

    def extract(self, text: str, **kw) -> ExtractResult:
        (obj, err) = _parse_json(text)
        if err:
            return ExtractResult(success=False, error=err)
        if not isinstance(obj, dict):
            return ExtractResult(success=False, error='JSON is not an object')
        return ExtractResult(success=True, values=list(obj.keys()))

class JsonValuesExtractor(Extractor):

    def extract(self, text: str, **kw) -> ExtractResult:
        (obj, err) = _parse_json(text)
        if err:
            return ExtractResult(success=False, error=err)
        if not isinstance(obj, dict):
            return ExtractResult(success=False, error='JSON is not an object')
        return ExtractResult(success=True, values=[json.dumps(list(obj.values()), ensure_ascii=False)])

class JsonItemsExtractor(Extractor):

    def extract(self, text: str, **kw) -> ExtractResult:
        (obj, err) = _parse_json(text)
        if err:
            return ExtractResult(success=False, error=err)
        if not isinstance(obj, list):
            return ExtractResult(success=False, error='JSON is not an array')
        return ExtractResult(success=True, values=[_serialize(item) for item in obj])

class JsonPathExtractor(Extractor):

    def extract(self, text: str, path: str='', expected_kind: str | None=None, **kw) -> ExtractResult:
        (obj, err) = _parse_json(text)
        if err:
            return ExtractResult(success=False, error=err)
        tokens = self._tokenize(path)
        current = obj
        for tok in tokens:
            if isinstance(tok, str):
                if not isinstance(current, dict):
                    return ExtractResult(success=False, error=f"Cannot access key '{tok}' on non-object")
                if tok not in current:
                    return ExtractResult(success=False, error=f"Key '{tok}' not found at path")
                current = current[tok]
            elif isinstance(tok, int):
                if not isinstance(current, list):
                    return ExtractResult(success=False, error=f'Cannot access index {tok} on non-array')
                if tok < 0 or tok >= len(current):
                    return ExtractResult(success=False, error=f'Index {tok} out of range')
                current = current[tok]
        kind_err = check_expected_kind(current, expected_kind)
        if kind_err is not None:
            return ExtractResult(success=False, error=f"path '{path}': {kind_err}")
        return ExtractResult(success=True, values=[_serialize(current)])

    @staticmethod
    def _tokenize(path: str) -> list[str | int]:
        tokens: list[str | int] = []
        path = path.strip().lstrip('$').lstrip('.')
        for part in re.split('\\.(?![^\\[]*\\])', path):
            if not part:
                continue
            m = re.match('^([^\\[]+)?(\\[\\d+\\])*$', part)
            if m:
                key = m.group(1)
                if key:
                    tokens.append(key)
                for idx_match in re.finditer('\\[(\\d+)\\]', part):
                    tokens.append(int(idx_match.group(1)))
            else:
                tokens.append(part)
        return tokens
register_extractor('json.parse', JsonParseExtractor())
register_extractor('json.key', JsonKeyExtractor())
register_extractor('json.index', JsonIndexExtractor())
register_extractor('json.keys', JsonKeysExtractor())
register_extractor('json.key_names', JsonKeyNamesExtractor())
register_extractor('json.values', JsonValuesExtractor())
register_extractor('json.items', JsonItemsExtractor())
register_extractor('json.path', JsonPathExtractor())
