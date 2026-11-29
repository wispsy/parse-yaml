"""Public result types for YAML parsing."""

from dataclasses import dataclass
from typing import TypeAlias

YamlValue: TypeAlias = (
    None
    | bool
    | int
    | float
    | str
    | list["YamlValue"]
    | dict[str, "YamlValue"]
)


@dataclass(frozen=True, slots=True)
class SourceSpan:
    """A half-open range in the original source, measured in code points."""

    start: int
    end: int
    line: int
    column: int
    end_line: int
    end_column: int


@dataclass(frozen=True, slots=True)
class Document:
    """Parsed value together with the exact source that produced it."""

    value: YamlValue
    source: str
    span: SourceSpan

    def to_yaml(self) -> str:
        """Return the original source without normalizing or re-serializing it."""
        return self.source
