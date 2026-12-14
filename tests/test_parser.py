import unittest
from pathlib import Path

from parse_yaml import Document, ParseError, ParseOptions, SourceSpan, loads, parse


FIXTURES = Path(__file__).parent / "fixtures"


class ParserTests(unittest.TestCase):
    def test_block_document_and_source_are_preserved(self) -> None:
        source = (FIXTURES / "config.yaml").read_text()

        document = parse(source)

        assert isinstance(document, Document)
        assert document.value == {
            "service": {
                "name": "parse-yaml",
                "enabled": True,
                "retries": 3,
                "timeout": 1.25,
                "labels": ["parser", "yaml 1.2"],
            }
        }
        assert document.source == source
        assert document.to_yaml() == source
        assert document.span == SourceSpan(0, len(source), 1, 1, source.count("\n") + 1, 1)

    def test_flow_collections_and_yaml_12_core_scalars(self) -> None:
        value = loads(
            '{quoted: "line\\nnext", single: \'it\'\'s\', flow: [true, null, 0x10, 0o10, 0b10, 1e2], '
            'legacy_yes: yes, plain_date: 2025-01-02}'
        )

        assert value == {
            "quoted": "line\nnext",
            "single": "it's",
            "flow": [True, None, 16, 8, 2, 100.0],
            "legacy_yes": "yes",
            "plain_date": "2025-01-02",
        }

    def test_decimal_integers_allow_leading_zeroes(self) -> None:
        assert loads("[012, 0012, -012, +012]") == [12, 12, -12, 12]

    def test_sequence_of_mappings_and_comments(self) -> None:
        assert loads(
            "people:\n"
            "  - name: Ada # comment\n"
            "    active: true\n"
            "  - name: Grace\n"
            "    active: false\n"
        ) == {
            "people": [
                {"name": "Ada", "active": True},
                {"name": "Grace", "active": False},
            ]
        }

    def test_nested_block_sequences(self) -> None:
        assert loads(
            "matrix:\n"
            "  - - red\n"
            "    - blue\n"
            "  - - green\n"
            "    - yellow\n"
        ) == {"matrix": [["red", "blue"], ["green", "yellow"]]}

    def _invalid_or_unsupported_yaml_fails_explicitly(self, source, message) -> None:
        with self.assertRaisesRegex(ParseError, message):
            parse(source)

    def test_duplicate_key(self) -> None:
        self._invalid_or_unsupported_yaml_fails_explicitly('key: one\nkey: two\n', 'duplicate mapping key')

    def test_unterminated_flow(self) -> None:
        self._invalid_or_unsupported_yaml_fails_explicitly('items: [one, two\n', "expected ',' or ']'")

    def test_unterminated_quote(self) -> None:
        self._invalid_or_unsupported_yaml_fails_explicitly('key: "unterminated\n', 'unterminated quoted scalar')

    def test_unsupported_anchor(self) -> None:
        self._invalid_or_unsupported_yaml_fails_explicitly('key: &anchor value\n', 'unsupported')

    def test_merge_key(self) -> None:
        self._invalid_or_unsupported_yaml_fails_explicitly('<<: {defaults: true}\n', 'merge keys are unsupported')

    def test_infinite_number(self) -> None:
        self._invalid_or_unsupported_yaml_fails_explicitly('key: 1e9999\n', 'outside the supported range')

    def test_block_scalar(self) -> None:
        self._invalid_or_unsupported_yaml_fails_explicitly('value: |\n  block\n', 'block scalar styles are unsupported')

    def test_explicit_key(self) -> None:
        self._invalid_or_unsupported_yaml_fails_explicitly('? complex\n: key\n', 'explicit')

    def test_tab_indentation(self) -> None:
        self._invalid_or_unsupported_yaml_fails_explicitly('a:\n\tb: c\n', 'tabs are not allowed')

    def test_limits_and_error_location(self) -> None:
        with self.assertRaises(ParseError) as error:
            parse("a: [one, two]\n", options=ParseOptions(max_nodes=2))

        assert error.exception.code == "limit-exceeded"
        assert error.exception.line == 1
        assert error.exception.column > 0

        with self.assertRaisesRegex(ParseError, "nesting limit"):
            parse("[[[0]]]", options=ParseOptions(max_depth=2))

    def test_empty_stream_and_document_markers(self) -> None:
        assert loads("") is None
        assert loads("---\n...\n") is None
        assert loads("---\nvalue: yes\n...\n") == {"value": "yes"}
        assert loads("\ufeffvalue: yes\n") == {"value": "yes"}

    def test_source_and_depth_limits_are_enforced(self) -> None:
        with self.assertRaisesRegex(ParseError, "character limit"):
            parse("too long", options=ParseOptions(max_characters=4))
