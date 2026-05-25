from __future__ import annotations
import json
import re
from . import Extractor, ExtractResult, register_extractor
_LABEL_PATTERNS = [re.compile('^\\*{0,2}([A-Za-z][A-Za-z0-9 _/&-]{0,60})\\*{0,2}\\s*:\\s*', re.MULTILINE), re.compile('^\\[([A-Za-z][A-Za-z0-9 _/&-]{0,60})\\]\\s*', re.MULTILINE)]

def _find_sections(text: str) -> list[tuple[str, str]]:
    label_matches: list[tuple[int, int, str]] = []
    for pat in _LABEL_PATTERNS:
        for m in pat.finditer(text):
            label_matches.append((m.start(), m.end(), m.group(1).strip()))
    if not label_matches:
        return []
    label_matches.sort(key=lambda x: x[0])
    deduped: list[tuple[int, int, str]] = []
    for (start, end, label) in label_matches:
        if deduped and start < deduped[-1][1]:
            continue
        deduped.append((start, end, label))
    sections: list[tuple[str, str]] = []
    for (i, (start, end, label)) in enumerate(deduped):
        body_end = deduped[i + 1][0] if i + 1 < len(deduped) else len(text)
        body = text[end:body_end].strip()
        sections.append((label, body))
    return sections

class LabeledSectionExtractor(Extractor):

    def extract(self, text: str, label: str='', **kw) -> ExtractResult:
        sections = _find_sections(text)
        for (sec_label, body) in sections:
            if sec_label == label or sec_label.rstrip(':') == label.rstrip(':'):
                return ExtractResult(success=True, values=[body])
        for (sec_label, body) in sections:
            if sec_label.lower().rstrip(':') == label.lower().rstrip(':'):
                return ExtractResult(success=True, values=[body])
        return ExtractResult(success=False, error=f"Label '{label}' not found")

class LabeledSectionsExtractor(Extractor):

    def extract(self, text: str, **kw) -> ExtractResult:
        sections = _find_sections(text)
        if not sections:
            return ExtractResult(success=False, error='No labeled sections found')
        return ExtractResult(success=True, values=[body for (_, body) in sections])

class LabeledLabelsExtractor(Extractor):

    def extract(self, text: str, **kw) -> ExtractResult:
        sections = _find_sections(text)
        if not sections:
            return ExtractResult(success=False, error='No labeled sections found')
        labels = [label for (label, _) in sections]
        return ExtractResult(success=True, values=[json.dumps(labels, ensure_ascii=False)])

class LabeledLabelNamesExtractor(Extractor):

    def extract(self, text: str, **kw) -> ExtractResult:
        sections = _find_sections(text)
        if not sections:
            return ExtractResult(success=False, error='No labeled sections found')
        return ExtractResult(success=True, values=[label for (label, _) in sections])
register_extractor('labeled.section', LabeledSectionExtractor())
register_extractor('labeled.sections', LabeledSectionsExtractor())
register_extractor('labeled.labels', LabeledLabelsExtractor())
register_extractor('labeled.label_names', LabeledLabelNamesExtractor())
