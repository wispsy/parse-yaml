# Parser and source contract

`parse(source, options=ParseOptions())` returns a `Document` containing the
converted Python value, the exact original source, and a half-open
code-point `SourceSpan`. `Document.to_yaml()` returns that original source;
this is not a serializer for modified Python values. `loads()` is a convenience
that returns only the converted value.

## Supported syntax

- One YAML document, optionally bounded by a standalone `---` and `...`.
- Block mappings with string keys and block sequences, including nested
  mappings/sequences and the common sequence-of-mappings form.
- Flow mappings and sequences, including empty collections and trailing flow
  commas.
- Plain and single-line single-quoted or double-quoted scalars. Double-quoted
  scalars accept YAML single-character escapes and `\\x`, `\\u`, and `\\U`
  Unicode scalar escapes.
- Comments outside quoted scalars.
- YAML 1.2 core null (`null`, case variants, `~`), booleans (`true`/`false`,
  case variants), decimal/hex/octal/binary integers, and finite decimal
  floating-point values. Other plain scalar values remain strings.
- A UTF-8 byte-order mark at the start of the source.

## Unsupported syntax and failures

This is not a complete YAML implementation. Directives, multiple documents,
tags, anchors, aliases, merge keys, explicit complex keys, block scalar styles,
non-finite numbers, non-string mapping keys, and other YAML features outside
the list above fail explicitly or are rejected by the grammar. No Python
objects are constructed from tags, and the parser performs no file, network,
or application callbacks.

Duplicate mapping keys are errors. Indentation uses spaces, not tabs. Errors
raise `ParseError`, which exposes `message`, `line`, `column`, and `code`.
Limits are configurable through immutable `ParseOptions`:

| Limit | Default |
| --- | ---: |
| Source characters | 1,000,000 |
| Parsed nodes | 100,000 |
| Nesting depth | 64 |

Limit failures raise `ParseError` and return no partial document. `YamlValue`
describes the output tree: `None`, booleans, integers, floats, strings, lists,
and string-keyed dictionaries.

## Decimal scalar profile and additional limits

Use `ParseOptions(scalar_schema="decimal")` to resolve unquoted plain scalars
with decimal integers and finite decimal floating-point values. Leading-zero
integer words, base-prefixed integers, and numbers with underscores remain
strings in this profile. Quoted scalars stay strings in both profiles.

Optional `max_scalar_characters`, `max_mapping_keys`, and `max_key_characters`
limit decoded scalar lengths and block or flow mapping sizes. The
`max_numeric_characters` option caps conversion before allocating a number.
