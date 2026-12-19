<table>
  <tr>
    <td valign="middle">
      <img src="https://raw.githubusercontent.com/wispsy/parse-yaml/main/docs/assets/parse-yaml-avatar.png" width="75" alt="parse-yaml mark" />
    </td>
    <td valign="middle">
      <h1>parse-yaml</h1>
      <a href="https://github.com/wispsy/parse-yaml/actions/workflows/checks.yaml"><img src="https://img.shields.io/badge/CI%20%F0%9F%8D%91-private-blue" alt="CI 🍑 | private" /></a>
      <a href="https://pypi.org/project/parse-yaml/"><img src="https://img.shields.io/pypi/v/parse-yaml" alt="pypi | version" /></a>
      <a href="#quickstart"><img src="https://img.shields.io/badge/python-3.14%2B-blue" alt="python | 3.14+" /></a>
    </td>
  </tr>
</table>

Bounded YAML 1.2 core-schema subset parsing for Python 3.14+, with no runtime
dependencies.

## Quickstart

```sh
python -m pip install parse-yaml
```

In a compatible [Evok](https://github.com/wispsy/evok) project, run
`ev add parse-yaml` followed by `ev install`.

```python
from parse_yaml import parse

document = parse("""
name: Ada
active: true
roles:
  - admin
  - editor
""")

assert document.value == {
    "name": "Ada",
    "active": True,
    "roles": ["admin", "editor"],
}
assert document.to_yaml().startswith("\nname: Ada")
```

`parse()` returns a typed `Document` with the parsed Python value, original
source, and a source span. `loads()` returns only the value. Mapping keys are
strings, and duplicate keys, invalid input, and unsupported YAML constructs
raise `ParseError` with a line and column.

The parser supports block mappings and sequences, flow mappings and sequences,
single- and double-quoted scalars, comments, and YAML 1.2 core null, boolean,
integer, and finite floating-point values. It intentionally does not implement
all of YAML; see the [supported syntax and API contract](https://github.com/wispsy/parse-yaml/blob/main/docs/api.md).

## Development

Install [Evok 0.7.0 or later](https://pypi.org/project/evok/), then run
the [local verification commands](https://github.com/wispsy/parse-yaml/blob/main/docs/manual-verification.md#local-verification).
Peaches runs the standard-library unittest suite; pytest is an optional
local comparison only. The package has no runtime dependencies.
