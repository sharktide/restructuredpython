"""Generated-line source provenance. Unknown origins are explicit."""
from dataclasses import dataclass


@dataclass(frozen=True)
class SourceLocation:
    file: str
    line: int


@dataclass(frozen=True)
class SourceMapResult:
    source: str
    lines: tuple[SourceLocation | None, ...]

    def lookup(self, generated_line: int) -> SourceLocation | None:
        """Return the one-based line origin, or None if not known."""
        if type(generated_line) is not int or not 1 <= generated_line <= len(self.lines):
            raise IndexError("Generated line is outside the source map")
        return self.lines[generated_line - 1]

    def to_dict(self) -> dict:
        """Serializable line map, with no absolute filesystem paths."""
        return {
            "version": 1,
            "lines": [
                None if origin is None else {"file": origin.file, "line": origin.line}
                for origin in self.lines
            ],
        }
