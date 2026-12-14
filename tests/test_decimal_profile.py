import unittest

from parse_yaml import ParseError, ParseOptions, loads


class DecimalProfileTests(unittest.TestCase):
    def test_decimal_schema_retains_identifiers(self) -> None:
        data = "id: 0025\nhex: 0x10\nscale: 1e3\ncount: 25\nflag: true"
        assert loads(data, options=ParseOptions(scalar_schema="decimal")) == {
            "id": "0025", "hex": "0x10", "scale": 1000.0, "count": 25, "flag": True,
        }
        assert loads(data)["id"] == 25

    def _optional_scalar_and_mapping_limits_are_positioned(self, source, limits) -> None:
        with self.assertRaises(ParseError) as caught:
            loads(source, options=ParseOptions(**limits))
        assert caught.exception.code == "limit-exceeded"
        assert caught.exception.line >= 1 and caught.exception.column >= 1

    def test_scalar_length(self) -> None:
        self._optional_scalar_and_mapping_limits_are_positioned("a: 'abcd'", {'max_scalar_characters': 3})

    def test_number_length(self) -> None:
        self._optional_scalar_and_mapping_limits_are_positioned('a: 1234', {'max_numeric_characters': 3})

    def test_key_length(self) -> None:
        self._optional_scalar_and_mapping_limits_are_positioned('long: x', {'max_key_characters': 3})

    def test_mapping_length(self) -> None:
        self._optional_scalar_and_mapping_limits_are_positioned('a: x\nb: y', {'max_mapping_keys': 1})

    def test_flow_mapping_length(self) -> None:
        self._optional_scalar_and_mapping_limits_are_positioned('{a: x, b: y}', {'max_mapping_keys': 1})
