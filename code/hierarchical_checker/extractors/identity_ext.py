from . import Extractor, ExtractResult, register_extractor

class IdentityExtractor(Extractor):

    def extract(self, text: str, **params) -> ExtractResult:
        return ExtractResult(success=True, values=[text])
register_extractor('identity', IdentityExtractor())
