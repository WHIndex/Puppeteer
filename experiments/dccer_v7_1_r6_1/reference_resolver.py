from experiments.dccer_v7_1_r6.reference_resolver import UnicodeSpanReferenceResolver
from . import VERSION


class CorrectedUnicodeSpanReferenceResolver(UnicodeSpanReferenceResolver):
    """R6 with the development-found born-date overlap correction."""

    def execute(self, ir):
        result = super().execute(ir)
        result["resolver_version"] = VERSION
        return result
