Write a function `parse_csv(text, delimiter=",")` that parses CSV-formatted text according to RFC 4180 quoting rules and returns a list of rows, where each row is a `list[str]`.

Input validation:
- `text` must be a `str`; otherwise raise `ValueError`.
- `delimiter` must be a `str` of length 1 and must not be `'"'`, `"\r"`, or `"\n"`; otherwise raise `ValueError`.
- If `text` is the empty string `""`, return `[]`.

Rows and line endings:
- Outside quoted fields, `"\r\n"`, `"\n"`, and lone `"\r"` all separate rows.
- A single trailing line ending at the very end of a non-empty `text` ends that final row without creating an extra empty row (for example, `"a,b\n"` returns `[["a", "b"]]`, `"\n"` returns `[[""]]`, and `"a\n\nb\n"` returns `[["a"], [""], ["b"]]`).
- A trailing delimiter on a row produces a trailing empty string field (for example, `"a,b,"` returns `[["a", "b", ""]]` and `","` returns `[["", ""]]`).
- Rows do not need to have the same number of fields.
- Leading and trailing spaces around fields or delimiters are preserved literally and are not stripped.

Quoting rules:
- A field that begins with `"` immediately at the start of the field is a quoted field. All other fields (including fields starting with whitespace before `"`) are unquoted.
- Inside a quoted field:
  - A doubled quote `""` represents a single literal `"` character.
  - `delimiter` characters and line endings (`"\n"`, `"\r\n"`, `"\r"`) are part of the field text and are preserved verbatim.
  - Reaching the end of `text` without a matching closing `"` (unterminated quote) raises `ValueError`.
  - Any character immediately after a closing `"` other than `delimiter`, `"\r"`, `"\n"`, or end of `text` raises `ValueError`.
- Inside an unquoted field, any `"` character anywhere in the field raises `ValueError`.
