from __future__ import annotations
import re
from . import Extractor, ExtractResult, register_extractor

def _split_sections(text: str, level: int | None=None) -> list[tuple[str, int, str]]:
    pattern = re.compile('^(#{1,6})\\s+(.+?)(?:\\s+#+)?\\s*$', re.MULTILINE)
    matches = list(pattern.finditer(text))
    if not matches:
        return []
    sections: list[tuple[str, int, str]] = []
    for (i, m) in enumerate(matches):
        h_level = len(m.group(1))
        h_text = m.group(2).strip()
        start = m.end()
        end = len(text)
        for j in range(i + 1, len(matches)):
            if len(matches[j].group(1)) <= h_level:
                end = matches[j].start()
                break
        body = text[start:end].strip()
        sections.append((h_text, h_level, body))
    if level is not None:
        sections = [(h, lv, b) for (h, lv, b) in sections if lv == level]
    return sections

def _find_code_blocks(text: str) -> list[tuple[str | None, str]]:
    pattern = re.compile('```(\\w+)?\\s*\\n(.*?)```', re.DOTALL)
    results = []
    for m in pattern.finditer(text):
        lang = m.group(1)
        code = m.group(2).strip()
        results.append((lang, code))
    return results

class MarkdownSectionExtractor(Extractor):

    def extract(self, text: str, heading: str='', level: int | None=None, **kw) -> ExtractResult:
        sections = _split_sections(text, level)
        for (h_text, h_level, body) in sections:
            if h_text.lower() == heading.lower():
                return ExtractResult(success=True, values=[body])
        return ExtractResult(success=False, error=f"Heading '{heading}' not found")

class MarkdownSectionsExtractor(Extractor):

    def extract(self, text: str, level: int=2, **kw) -> ExtractResult:
        sections = _split_sections(text, level)
        if not sections:
            return ExtractResult(success=False, error=f'No level-{level} sections found')
        return ExtractResult(success=True, values=[body for (_, _, body) in sections])

class MarkdownCodeBlockExtractor(Extractor):

    def extract(self, text: str, index: int=0, language: str | None=None, **kw) -> ExtractResult:
        blocks = _find_code_blocks(text)
        if language is not None:
            blocks = [(lang, code) for (lang, code) in blocks if lang and lang.lower() == language.lower()]
        if not blocks:
            return ExtractResult(success=False, error='No code blocks found')
        if index < 0 or index >= len(blocks):
            return ExtractResult(success=False, error=f'Code block index {index} out of range ({len(blocks)} found)')
        return ExtractResult(success=True, values=[blocks[index][1]])

class MarkdownCodeBlocksExtractor(Extractor):

    def extract(self, text: str, language: str | None=None, **kw) -> ExtractResult:
        blocks = _find_code_blocks(text)
        if language is not None:
            blocks = [(lang, code) for (lang, code) in blocks if lang and lang.lower() == language.lower()]
        if not blocks:
            return ExtractResult(success=False, error='No code blocks found')
        return ExtractResult(success=True, values=[code for (_, code) in blocks])

class MarkdownHeadingsExtractor(Extractor):

    def extract(self, text: str, level: int | None=None, **kw) -> ExtractResult:
        sections = _split_sections(text, level)
        if not sections:
            return ExtractResult(success=False, error=f'No headings found' + (f' at level {level}' if level else ''))
        return ExtractResult(success=True, values=[h_text for (h_text, _, _) in sections])
register_extractor('markdown.section', MarkdownSectionExtractor())
register_extractor('markdown.sections', MarkdownSectionsExtractor())
register_extractor('markdown.code_block', MarkdownCodeBlockExtractor())
register_extractor('markdown.code_blocks', MarkdownCodeBlocksExtractor())
register_extractor('markdown.headings', MarkdownHeadingsExtractor())
