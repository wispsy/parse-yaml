import pytest

from parse_yaml import ParseError, ParseOptions, loads


def test_decimal_schema_retains_identifiers():
    data = "id: 0025\nhex: 0x10\nscale: 1e3\ncount: 25\nflag: true"
    assert loads(data, options=ParseOptions(scalar_schema="decimal")) == {
        "id": "0025", "hex": "0x10", "scale": 1000.0, "count": 25, "flag": True,
    }
    assert loads(data)["id"] == 25


@pytest.mark.parametrize(("source", "limits"), [
    ("a: 'abcd'", {"max_scalar_characters": 3}),
    ("a: 1234", {"max_numeric_characters": 3}),
    ("long: x", {"max_key_characters": 3}),
    ("a: x\nb: y", {"max_mapping_keys": 1}),
    ("{a: x, b: y}", {"max_mapping_keys": 1}),
])
def test_optional_scalar_and_mapping_limits_are_positioned(source, limits):
    with pytest.raises(ParseError) as caught:
        loads(source, options=ParseOptions(**limits))
    assert caught.value.code == "limit-exceeded"
    assert caught.value.line >= 1 and caught.value.column >= 1
