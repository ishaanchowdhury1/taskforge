Write a function `evaluate_sheet(cells)` that evaluates a dictionary of spreadsheet cells and returns a `dict[str, int]` with the same keys.

Cell names:
- Every key in `cells` and every cell reference in a formula must be a valid cell name: one or more uppercase ASCII letters `A-Z` followed immediately by a positive integer row using ASCII digits `0-9` with no leading zero (for example `"A1"`, `"Z9"`, `"AA10"`; `"a1"`, `"A0"`, `"A01"`, and `"1A"` are invalid).
- Column order uses spreadsheet base-26 (`A` = 1, ..., `Z` = 26, `AA` = 27, `AB` = 28, ...).

Cell values:
- Each value in `cells` is either an `int` (not `bool`), a plain integer string (optional leading `+` or `-` followed by ASCII digits `0-9`, surrounding spaces allowed), or a formula string starting with `"="`.
- Raise `ValueError` for any other value type (including `bool`), empty formula `"="`, or invalid literal.

Formula grammar and rules:
- Spaces between tokens are ignored.
- Supported integer expressions:
  - Non-negative integer literals using ASCII digits `0-9`.
  - Cell references (must be valid cell names that exist in `cells`; referencing a missing cell directly outside a range raises `ValueError`).
  - Unary `+` and `-` (highest precedence, right-associative, e.g. `--5` or `-(1+2)`).
  - Binary `*` and `//` (Python floor division, left-associative, higher precedence than `+` and `-`). Dividing by zero raises `ValueError`.
  - Binary `+` and `-` (left-associative).
  - Parentheses `(...)`.
- Supported functions (exact uppercase names `SUM` and `AVG`):
  - `SUM(arg1, arg2, ...)` and `AVG(arg1, arg2, ...)` take one or more comma-separated arguments (0 arguments raises `ValueError`).
  - Each argument is either a scalar expression or a cell range `CELL1:CELL2` (spaces around `:` are not allowed inside a range token; `CELL1` and `CELL2` must both be valid cell names).
  - A range `CELL1:CELL2` covers the inclusive rectangle between the two corners even if given in reverse order (for example `B3:A1` covers the same cells as `A1:B3`).
  - Inside a range, every cell coordinate in the rectangle is included: if a cell exists in `cells`, its evaluated integer value is used; if a cell is missing from `cells`, its value is `0` (and it still counts as 1 item in `AVG`).
  - `SUM` returns the sum of all items across its arguments. `AVG` returns `total_sum // total_count` using Python floor division (`//`).
  - Cell ranges are only valid as direct arguments to `SUM` and `AVG` (using a range anywhere else raises `ValueError`).

Errors:
- Raise `ValueError` on any invalid cell name, missing standalone cell reference, syntax error, unknown function name, division by zero, or circular dependency (direct, indirect, or via a range).
