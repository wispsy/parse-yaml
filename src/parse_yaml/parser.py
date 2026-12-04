"""Parser for a deliberately bounded YAML 1.2 core-schema subset."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Literal, NoReturn

from .nodes import Document, SourceSpan, YamlValue

_INTEGER = re.compile(r"[-+]?[0-9](?:_?[0-9])*\Z")
_BASED_INTEGER = re.compile(
    r"(?:[-+]?0[xX][0-9a-fA-F](?:_?[0-9a-fA-F])*|"
    r"[-+]?0[oO][0-7](?:_?[0-7])*|"
    r"[-+]?0[bB][01](?:_?[01])*)\Z"
)
_FLOAT = re.compile(
    r"[-+]?(?:(?:[0-9](?:_?[0-9])*)?\.[0-9](?:_?[0-9])*|"
    r"[0-9](?:_?[0-9])*\.(?:[0-9](?:_?[0-9])*)?|"
    r"[0-9](?:_?[0-9])*)[eE][-+]?[0-9](?:_?[0-9])*\Z"
    r"|[-+]?(?:(?:[0-9](?:_?[0-9])*)?\.[0-9](?:_?[0-9])*|"
    r"[0-9](?:_?[0-9])*\.(?:[0-9](?:_?[0-9])*)?)\Z"
)


_DECIMAL_INTEGER = re.compile(r"[-+]?(?:0|[1-9][0-9]*)\Z")
_DECIMAL_FLOAT = re.compile(r"[-+]?(?:(?:[0-9]+\.[0-9]*|\.[0-9]+)(?:[eE][-+]?[0-9]+)?|[0-9]+[eE][-+]?[0-9]+)\Z")


class ParseError(ValueError):
    """Invalid or unsupported YAML syntax with a source location."""

    def __init__(self, message: str, line: int, column: int, code: str = "invalid-yaml") -> None:
        self.message = message
        self.line = line
        self.column = column
        self.code = code
        super().__init__(f"{message} at line {line}, column {column}")


@dataclass(frozen=True, slots=True)
class ParseOptions:
    """Resource limits applied to one parse operation."""

    max_characters: int = 1_000_000
    max_nodes: int = 100_000
    max_depth: int = 64
    scalar_schema: Literal["core", "decimal"] = "core"
    max_scalar_characters: int | None = None
    max_mapping_keys: int | None = None
    max_key_characters: int | None = None
    max_numeric_characters: int = 1024

    def __post_init__(self) -> None:
        if self.max_characters < 1:
            raise ValueError("max_characters must be at least 1")
        if self.max_nodes < 1:
            raise ValueError("max_nodes must be at least 1")
        if self.max_depth < 1:
            raise ValueError("max_depth must be at least 1")
        if self.scalar_schema not in ("core", "decimal"):
            raise ValueError("scalar_schema must be core or decimal")
        for limit in (self.max_scalar_characters, self.max_mapping_keys, self.max_key_characters):
            if limit is not None and (type(limit) is not int or limit < 1):
                raise ValueError("optional limits must be positive integers")
        if type(self.max_numeric_characters) is not int or not 1 <= self.max_numeric_characters <= 1024:
            raise ValueError("max_numeric_characters must be between 1 and 1024")


@dataclass(frozen=True, slots=True)
class _Line:
    number: int
    indent: int
    content: str
    column: int


def parse(source: str, *, options: ParseOptions = ParseOptions()) -> Document:
    """Parse *source* and retain it exactly on the returned document.

    The parser accepts block maps and sequences, quoted and plain scalars, and
    flow collections. It intentionally rejects YAML features outside that
    subset rather than silently treating them as ordinary data.
    """
    if not isinstance(source, str):
        raise TypeError("source must be str")
    if len(source) > options.max_characters:
        raise ParseError(
            f"source exceeds the {options.max_characters}-character limit",
            1,
            1,
            "limit-exceeded",
        )

    lines = _prepare_lines(source)
    if lines and lines[0].content == "---":
        lines.pop(0)
    if lines and lines[-1].content == "...":
        lines.pop()
    if any(line.content in {"---", "..."} for line in lines):
        line = next(line for line in lines if line.content in {"---", "..."})
        raise ParseError("multiple or misplaced document markers are unsupported", line.number, line.column + 1)

    parser = _Parser(lines, options)
    if not lines:
        value: YamlValue = None
    else:
        value, next_index = parser.parse_block(0, 0)
        if next_index < len(lines):
            line = lines[next_index]
            if line.indent > lines[0].indent:
                raise ParseError("unexpected indentation", line.number, line.column + 1)
            raise ParseError("unexpected content after the document value", line.number, line.column + 1)

    source_lines = source.splitlines()
    ends_with_line_break = source.endswith(("\n", "\r"))
    end_line = max(1, len(source_lines) + int(ends_with_line_break))
    end_column = 1 if ends_with_line_break else len(source_lines[-1]) + 1 if source_lines else 1
    return Document(
        value=value,
        source=source,
        span=SourceSpan(0, len(source), 1, 1, end_line, end_column),
    )


def loads(source: str, *, options: ParseOptions = ParseOptions()) -> YamlValue:
    """Parse *source* and return its Python value."""
    return parse(source, options=options).value


def _prepare_lines(source: str) -> list[_Line]:
    result: list[_Line] = []
    for number, raw in enumerate(source.splitlines(keepends=True), 1):
        text = raw.rstrip("\r\n")
        if number == 1 and text.startswith("\ufeff"):
            text = text[1:]
        indent = len(text) - len(text.lstrip(" "))
        if indent < len(text) and text[indent] == "\t":
            raise ParseError("tabs are not allowed for indentation", number, indent + 1)
        content = _strip_comment(text[indent:]).rstrip()
        if content:
            result.append(_Line(number, indent, content, indent))
    return result


def _strip_comment(text: str) -> str:
    quote: str | None = None
    index = 0
    while index < len(text):
        char = text[index]
        if quote == '"':
            if char == "\\":
                index += 2
                continue
            if char == '"':
                quote = None
        elif quote == "'":
            if char == "'" and index + 1 < len(text) and text[index + 1] == "'":
                index += 2
                continue
            if char == "'":
                quote = None
        elif char in "\"'":
            quote = char
        elif char == "#" and (index == 0 or text[index - 1].isspace()):
            return text[:index]
        index += 1
    return text


class _Parser:
    def __init__(self, lines: list[_Line], options: ParseOptions) -> None:
        self.lines = lines
        self.options = options
        self.nodes = 0

    def _count_node(self, line: int, column: int) -> None:
        self.nodes += 1
        if self.nodes > self.options.max_nodes:
            raise ParseError(
                f"document exceeds the {self.options.max_nodes}-node limit",
                line,
                column,
                "limit-exceeded",
            )

    def _check_depth(self, depth: int, line: _Line) -> None:
        if depth > self.options.max_depth:
            raise ParseError(
                f"document exceeds the {self.options.max_depth}-level nesting limit",
                line.number,
                line.column + 1,
                "limit-exceeded",
            )

    def parse_block(self, index: int, depth: int) -> tuple[YamlValue, int]:
        line = self.lines[index]
        self._check_depth(depth, line)
        content = line.content
        if content.startswith("? "):
            raise ParseError(
                "explicit complex mapping keys are unsupported",
                line.number,
                line.column + 1,
                "unsupported-syntax",
            )
        if _is_sequence_line(content):
            return self._parse_sequence(index, line.indent, depth)
        if _find_mapping_colon(content) is not None:
            return self._parse_mapping(index, line.indent, depth)
        if content.startswith(("|", ">")):
            raise ParseError("block scalar styles are unsupported", line.number, line.column + 1, "unsupported-syntax")
        value = self._inline(content, line, line.column + 1, depth)
        next_index = index + 1
        if next_index < len(self.lines) and self.lines[next_index].indent > line.indent:
            child = self.lines[next_index]
            raise ParseError("scalar values cannot have indented child nodes", child.number, child.column + 1)
        return value, next_index

    def _parse_sequence(
        self,
        index: int,
        indent: int,
        depth: int,
        *,
        first: tuple[str, _Line, int] | None = None,
    ) -> tuple[list[YamlValue], int]:
        line = first[1] if first else self.lines[index]
        self._check_depth(depth, line)
        self._count_node(line.number, line.column + 1)
        values: list[YamlValue] = []
        if first is not None:
            item, line, column = first
            value, index = self._parse_sequence_item(item, line, column, index, indent, depth)
            values.append(value)
        while index < len(self.lines):
            line = self.lines[index]
            if line.indent < indent:
                break
            if line.indent > indent:
                raise ParseError("unexpected indentation in sequence", line.number, line.column + 1)
            if not _is_sequence_line(line.content):
                break

            item = line.content[1:].strip()
            value, index = self._parse_sequence_item(item, line, line.column + 3, index + 1, indent, depth)
            values.append(value)
        return values, index

    def _parse_sequence_item(
        self,
        item: str,
        line: _Line,
        column: int,
        next_index: int,
        indent: int,
        depth: int,
    ) -> tuple[YamlValue, int]:
        if not item:
            if next_index < len(self.lines) and self.lines[next_index].indent > indent:
                return self.parse_block(next_index, depth + 1)
            self._count_node(line.number, column)
            return None, next_index

        if _is_sequence_line(item):
            return self._parse_sequence(
                next_index,
                indent + 2,
                depth + 1,
                first=(item[1:].strip(), line, column + 2),
            )

        mapping_colon = _find_mapping_colon(item)
        if mapping_colon is not None:
            key_text, value_text = item[:mapping_colon], item[mapping_colon + 1 :].strip()
            return self._parse_mapping(
                next_index,
                indent + 2,
                depth + 1,
                first=(key_text.strip(), value_text, line, column),
            )

        value = self._inline(item, line, column, depth + 1)
        if next_index < len(self.lines) and self.lines[next_index].indent > indent:
            child = self.lines[next_index]
            raise ParseError(
                "sequence scalar items cannot have indented child nodes",
                child.number,
                child.column + 1,
            )
        return value, next_index

    def _parse_mapping(
        self,
        index: int,
        indent: int,
        depth: int,
        *,
        first: tuple[str, str, _Line, int] | None = None,
    ) -> tuple[dict[str, YamlValue], int]:
        mapping: dict[str, YamlValue] = {}
        line = first[2] if first else self.lines[index]
        self._check_depth(depth, line)
        self._count_node(
            first[2].number if first else self.lines[index].number,
            first[3] if first else self.lines[index].column + 1,
        )

        if first is not None:
            key_text, value_text, line, column = first
            index = self._add_mapping_entry(mapping, key_text, value_text, line, column, indent, depth, index)

        while index < len(self.lines):
            line = self.lines[index]
            if line.indent < indent:
                break
            if line.indent > indent:
                raise ParseError("unexpected indentation in mapping", line.number, line.column + 1)
            split = _find_mapping_colon(line.content)
            if split is None:
                break
            key_text = line.content[:split].strip()
            value_text = line.content[split + 1 :].strip()
            index = self._add_mapping_entry(
                mapping,
                key_text,
                value_text,
                line,
                line.column + 1,
                indent,
                depth,
                index + 1,
            )
        return mapping, index

    def _add_mapping_entry(
        self,
        mapping: dict[str, YamlValue],
        key_text: str,
        value_text: str,
        line: _Line,
        column: int,
        indent: int,
        depth: int,
        value_index: int,
    ) -> int:
        if not key_text:
            raise ParseError("mapping keys cannot be empty", line.number, column)
        key = self._inline(key_text, line, column, depth + 1)
        self._check_key(mapping, key, line, column)
        value, next_index = self._parse_entry_value(
            value_text,
            value_index,
            line,
            indent,
            depth + 1,
        )
        mapping[key] = value
        return next_index

    def _check_key(self, mapping, key, line, column):
        if not isinstance(key, str):
            raise ParseError("only string mapping keys are supported", line.number, column)
        if key == "<<":
            raise ParseError("YAML merge keys are unsupported", line.number, column, "unsupported-syntax")
        if key in mapping:
            raise ParseError(f"duplicate mapping key {key!r}", line.number, column, "duplicate-key")
        if self.options.max_key_characters is not None and len(key) > self.options.max_key_characters:
            raise ParseError("mapping key exceeds its length limit", line.number, column, "limit-exceeded")
        if self.options.max_mapping_keys is not None and len(mapping) >= self.options.max_mapping_keys:
            raise ParseError("mapping exceeds its key limit", line.number, column, "limit-exceeded")

    def _parse_entry_value(
        self,
        value_text: str,
        index: int,
        line: _Line,
        indent: int,
        depth: int,
    ) -> tuple[YamlValue, int]:
        if value_text:
            if value_text.startswith(("|", ">")):
                raise ParseError(
                    "block scalar styles are unsupported",
                    line.number,
                    line.column + 1,
                    "unsupported-syntax",
                )
            value = self._inline(value_text, line, line.column + len(line.content) - len(value_text) + 1, depth)
            if index < len(self.lines) and self.lines[index].indent > indent:
                child = self.lines[index]
                raise ParseError("inline values cannot also have indented child nodes", child.number, child.column + 1)
            return value, index
        if index < len(self.lines) and self.lines[index].indent > indent:
            return self.parse_block(index, depth)
        self._count_node(line.number, line.column + len(line.content) + 1)
        return None, index

    def _inline(self, text: str, line: _Line, column: int, depth: int) -> YamlValue:
        self._check_depth(depth, line)
        inline = _InlineParser(self, text, line, column, depth)
        value = inline.parse_value()
        inline.skip_space()
        if inline.position != len(text):
            inline.fail("unexpected characters after value")
        return value


class _InlineParser:
    def __init__(self, parser: _Parser, text: str, line: _Line, column: int, depth: int) -> None:
        self.parser = parser
        self.text = text
        self.line = line
        self.column = column
        self.depth = depth
        self.position = 0

    def fail(self, message: str, code: str = "invalid-yaml") -> NoReturn:
        raise ParseError(message, self.line.number, self.column + self.position, code)

    def skip_space(self) -> None:
        while self.position < len(self.text) and self.text[self.position] in " \t":
            self.position += 1

    def parse_value(self, stops: frozenset[str] = frozenset()) -> YamlValue:
        self.skip_space()
        if self.position >= len(self.text):
            self.fail("expected a value")
        char = self.text[self.position]
        if char == "[":
            return self._parse_sequence()
        if char == "{":
            return self._parse_mapping()
        if char in "\"'":
            self.parser._count_node(self.line.number, self.column + self.position)
            value = self._parse_quoted()
            self._ensure_delimiter(stops)
            self._check_scalar_length(value)
            return value
        if char in "!&*%@`":
            self.fail("tags, anchors, aliases, directives, and reserved indicators are unsupported", "unsupported-syntax")
        if char == "?" and self.text[self.position : self.position + 2] == "? ":
            self.fail("explicit complex mapping keys are unsupported", "unsupported-syntax")
        if char == ":" and self.text[self.position : self.position + 2] == ": ":
            self.fail("a plain scalar cannot start with ': '")
        value = self._parse_plain(stops)
        self.parser._count_node(self.line.number, self.column + self.position)
        self._check_scalar_length(value)
        try:
            return _resolve_scalar(value, self.parser.options)
        except OverflowError:
            self.fail("numeric scalar exceeds its length limit", "limit-exceeded")
        except ValueError:
            self.fail("non-finite numeric scalar is outside the supported range")

    def _check_scalar_length(self, value):
        limit = self.parser.options.max_scalar_characters
        if limit is not None and len(value) > limit:
            self.fail("scalar exceeds its length limit", "limit-exceeded")

    def _ensure_delimiter(self, stops: frozenset[str]) -> None:
        self.skip_space()
        if self.position < len(self.text) and self.text[self.position] not in stops:
            self.fail("unexpected characters after quoted scalar")

    def _parse_sequence(self) -> list[YamlValue]:
        start = self.position
        self.parser._count_node(self.line.number, self.column + start)
        self.parser._check_depth(self.depth + 1, self.line)
        self.position += 1
        values: list[YamlValue] = []
        self.skip_space()
        if self._consume("]"):
            return values
        while True:
            values.append(self._parse_child_value(frozenset({",", "]"})))
            self.skip_space()
            if self._consume("]"):
                return values
            if not self._consume(","):
                self.fail("expected ',' or ']' in flow sequence")
            self.skip_space()
            if self._consume("]"):
                return values

    def _parse_mapping(self) -> dict[str, YamlValue]:
        start = self.position
        self.parser._count_node(self.line.number, self.column + start)
        self.parser._check_depth(self.depth + 1, self.line)
        self.position += 1
        result: dict[str, YamlValue] = {}
        self.skip_space()
        if self._consume("}"):
            return result
        while True:
            column = self.column + self.position
            key = self._parse_child_value(frozenset({":"}))
            self.parser._check_key(result, key, self.line, column)
            self.skip_space()
            if not self._consume(":"):
                self.fail("expected ':' after flow mapping key")
            value = self._parse_child_value(frozenset({",", "}"}))
            result[key] = value
            self.skip_space()
            if self._consume("}"):
                return result
            if not self._consume(","):
                self.fail("expected ',' or '}' in flow mapping")
            self.skip_space()
            if self._consume("}"):
                return result

    def _parse_child_value(self, stops: frozenset[str]) -> YamlValue:
        self.depth += 1
        try:
            return self.parse_value(stops)
        finally:
            self.depth -= 1

    def _parse_plain(self, stops: frozenset[str]) -> str:
        start = self.position
        while self.position < len(self.text):
            char = self.text[self.position]
            if char in stops:
                break
            if char == ":" and self.position + 1 < len(self.text) and self.text[self.position + 1].isspace():
                self.fail("a plain scalar cannot contain ': '")
            if stops and char in "[{":
                self.fail("flow scalars cannot contain collection delimiters")
            self.position += 1
        value = self.text[start : self.position].strip()
        if not value:
            self.fail("expected a scalar value")
        if value.startswith(("|", ">")):
            self.fail("block scalar styles are unsupported", "unsupported-syntax")
        if "\x00" in value or any(ord(char) < 0x20 for char in value if char not in "\t"):
            self.fail("control characters are not allowed in plain scalars")
        if value.lower() in {".nan", "+.nan", "-.nan", ".inf", "+.inf", "-.inf"}:
            self.fail("non-finite floating-point values are unsupported", "unsupported-syntax")
        return value

    def _parse_quoted(self) -> str:
        quote = self.text[self.position]
        self.position += 1
        chars: list[str] = []
        while self.position < len(self.text):
            char = self.text[self.position]
            self.position += 1
            if char == quote:
                if quote == "'" and self.position < len(self.text) and self.text[self.position] == "'":
                    chars.append("'")
                    self.position += 1
                    continue
                return "".join(chars)
            if quote == '"' and char == "\\":
                chars.append(self._parse_escape())
            else:
                if ord(char) < 0x20 and char not in "\t":
                    self.fail("control characters are not allowed in quoted scalars")
                chars.append(char)
        self.fail("unterminated quoted scalar")

    def _parse_escape(self) -> str:
        if self.position >= len(self.text):
            self.fail("incomplete escape sequence")
        char = self.text[self.position]
        self.position += 1
        escapes = {
            "0": "\0",
            "a": "\a",
            "b": "\b",
            "t": "\t",
            "n": "\n",
            "v": "\v",
            "f": "\f",
            "r": "\r",
            "e": "\x1b",
            " ": " ",
            '"': '"',
            "/": "/",
            "\\": "\\",
            "N": "\u0085",
            "_": "\u00a0",
            "L": "\u2028",
            "P": "\u2029",
        }
        if char in escapes:
            return escapes[char]
        digits = {"x": 2, "u": 4, "U": 8}.get(char)
        if digits is None:
            self.fail(f"unsupported escape sequence \\{char}", "unsupported-syntax")
        hex_digits = self.text[self.position : self.position + digits]
        if len(hex_digits) != digits or any(char not in "0123456789abcdefABCDEF" for char in hex_digits):
            self.fail("invalid hexadecimal escape sequence")
        self.position += digits
        codepoint = int(hex_digits, 16)
        if codepoint > 0x10FFFF or 0xD800 <= codepoint <= 0xDFFF:
            self.fail("escape sequence is not a Unicode scalar value")
        return chr(codepoint)

    def _consume(self, char: str) -> bool:
        if self.position < len(self.text) and self.text[self.position] == char:
            self.position += 1
            return True
        return False


def _is_sequence_line(content: str) -> bool:
    return content == "-" or content.startswith("- ")


def _find_mapping_colon(text: str) -> int | None:
    quote: str | None = None
    depth = 0
    index = 0
    while index < len(text):
        char = text[index]
        if quote == '"':
            if char == "\\":
                index += 2
                continue
            if char == '"':
                quote = None
        elif quote == "'":
            if char == "'" and index + 1 < len(text) and text[index + 1] == "'":
                index += 2
                continue
            if char == "'":
                quote = None
        elif char in "\"'":
            quote = char
        elif char in "[{":
            depth += 1
        elif char in "]}":
            depth -= 1
        elif char == ":" and depth == 0:
            if index + 1 == len(text) or text[index + 1].isspace():
                return index
        index += 1
    return None


def _resolve_scalar(value: str, options: ParseOptions) -> YamlValue:
    lowered = value.lower()
    if lowered in {"null", "~"}:
        return None
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    decimal = options.scalar_schema == "decimal"
    integer = _DECIMAL_INTEGER if decimal else _INTEGER
    floating = _DECIMAL_FLOAT if decimal else _FLOAT
    if integer.fullmatch(value):
        if len(value) > options.max_numeric_characters:
            raise OverflowError("integer exceeds supported length")
        return int(value.replace("_", ""), 10)
    if not decimal and _BASED_INTEGER.fullmatch(value):
        if len(value) > options.max_numeric_characters:
            raise OverflowError("integer exceeds supported length")
        sign = -1 if value.startswith("-") else 1
        unsigned = value.lstrip("+-").replace("_", "")
        base = 16 if unsigned[1].lower() == "x" else 8 if unsigned[1].lower() == "o" else 2
        return sign * int(unsigned[2:], base)
    if floating.fullmatch(value):
        if len(value) > options.max_numeric_characters:
            raise OverflowError("floating-point value exceeds supported length")
        result = float(value.replace("_", ""))
        if not math.isfinite(result):
            raise ValueError("floating-point value is outside the finite range")
        return result
    return value
