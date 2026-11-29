from pathlib import Path

import pytest

from parse_yaml import Document, ParseError, ParseOptions, SourceSpan, loads, parse


FIXTURES = Path(__file__).parent / "fixtures"


def test_block_document_and_source_are_preserved() -> None:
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


def test_flow_collections_and_yaml_12_core_scalars() -> None:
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


def test_decimal_integers_allow_leading_zeroes() -> None:
    assert loads("[012, 0012, -012, +012]") == [12, 12, -12, 12]


def test_sequence_of_mappings_and_comments() -> None:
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


def test_nested_block_sequences() -> None:
    assert loads(
        "matrix:\n"
        "  - - red\n"
        "    - blue\n"
        "  - - green\n"
        "    - yellow\n"
    ) == {"matrix": [["red", "blue"], ["green", "yellow"]]}


@pytest.mark.parametrize(
    ("source", "message"),
    [
        ("key: one\nkey: two\n", "duplicate mapping key"),
        ("items: [one, two\n", "expected ',' or ']'"),
        ('key: "unterminated\n', "unterminated quoted scalar"),
        ("key: &anchor value\n", "unsupported"),
        ("<<: {defaults: true}\n", "merge keys are unsupported"),
        ("key: 1e9999\n", "outside the supported range"),
        ("value: |\n  block\n", "block scalar styles are unsupported"),
        ("? complex\n: key\n", "explicit"),
        ("a:\n\tb: c\n", "tabs are not allowed"),
    ],
)
def test_invalid_or_unsupported_yaml_fails_explicitly(source: str, message: str) -> None:
    with pytest.raises(ParseError, match=message):
        parse(source)


def test_limits_and_error_location() -> None:
    with pytest.raises(ParseError) as error:
        parse("a: [one, two]\n", options=ParseOptions(max_nodes=2))

    assert error.value.code == "limit-exceeded"
    assert error.value.line == 1
    assert error.value.column > 0

    with pytest.raises(ParseError, match="nesting limit"):
        parse("[[[0]]]", options=ParseOptions(max_depth=2))


def test_empty_stream_and_document_markers() -> None:
    assert loads("") is None
    assert loads("---\n...\n") is None
    assert loads("---\nvalue: yes\n...\n") == {"value": "yes"}
    assert loads("\ufeffvalue: yes\n") == {"value": "yes"}


def test_source_and_depth_limits_are_enforced() -> None:
    with pytest.raises(ParseError, match="character limit"):
        parse("too long", options=ParseOptions(max_characters=4))
