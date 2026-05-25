from __future__ import annotations
import json
from typing import Any
from . import Extractor, ExtractResult, check_expected_kind, register_extractor

def _parse_json_array(text: str) -> tuple[list | None, str | None]:
    text = text.strip()
    if not text:
        return (None, 'Empty text')
    for prefix in ('```json', '```JSON', '```'):
        if text.startswith(prefix):
            text = text[len(prefix):]
            break
    if text.endswith('```'):
        text = text[:-3]
    text = text.strip()
    try:
        obj = json.loads(text)
    except (json.JSONDecodeError, ValueError) as e:
        return (None, f'Not valid JSON: {e}')
    if not isinstance(obj, list):
        return (None, f'Top-level value is {type(obj).__name__}, not a JSON array')
    return (obj, None)

def _item_to_text(v: Any) -> str:
    if isinstance(v, str):
        return v
    return json.dumps(v, ensure_ascii=False)

class ListParseExtractor(Extractor):

    def extract(self, text: str, **kw) -> ExtractResult:
        (items, err) = _parse_json_array(text)
        if err:
            return ExtractResult(success=False, error=err)
        return ExtractResult(success=True, values=[text.strip()])

class ListItemExtractor(Extractor):

    def extract(self, text: str, index: int=0, expected_kind: str | None=None, **kw) -> ExtractResult:
        (items, err) = _parse_json_array(text)
        if err:
            return ExtractResult(success=False, error=err)
        if index < 0 or index >= len(items):
            return ExtractResult(success=False, error=f'Index {index} out of range (list has {len(items)} items)')
        val = items[index]
        kind_err = check_expected_kind(val, expected_kind)
        if kind_err is not None:
            return ExtractResult(success=False, error=f'index {index}: {kind_err}')
        return ExtractResult(success=True, values=[_item_to_text(val)])

class ListItemsExtractor(Extractor):

    def extract(self, text: str, **kw) -> ExtractResult:
        (items, err) = _parse_json_array(text)
        if err:
            return ExtractResult(success=False, error=err)
        return ExtractResult(success=True, values=[_item_to_text(v) for v in items])
register_extractor('list.parse', ListParseExtractor())
register_extractor('list.item', ListItemExtractor())
register_extractor('list.items', ListItemsExtractor())
