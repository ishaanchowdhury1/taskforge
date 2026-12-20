Write two functions: `matches(version, spec)` and `latest_matching(versions, spec)`.

Version format:
- A version string has the form `MAJOR.MINOR.PATCH`, optionally followed by `-PRERELEASE` and/or `+BUILD` (in that order).
- `MAJOR`, `MINOR`, and `PATCH` are non-negative integers using ASCII digits `0-9` only, with no leading zeros unless the number is `"0"`.
- `PRERELEASE` is one or more dot-separated non-empty identifiers using only ASCII letters, digits, and `-`. Any pre-release identifier made solely of ASCII digits must not have leading zeros unless it is `"0"`.
- `BUILD` is one or more dot-separated non-empty identifiers using only ASCII letters, digits, and `-`. Build metadata is ignored when comparing version precedence.

Precedence:
- Compare `MAJOR`, then `MINOR`, then `PATCH` numerically.
- A normal version has higher precedence than a pre-release version with the same `MAJOR.MINOR.PATCH` (for example `1.0.0` > `1.0.0-alpha`).
- Pre-release versions with the same `MAJOR.MINOR.PATCH` are compared identifier by identifier from left to right:
  - Numeric-only identifiers compare as integers; non-numeric identifiers compare lexicographically by ASCII code point; a numeric identifier always has lower precedence than a non-numeric identifier.
  - If all compared identifiers are equal, the version with more pre-release identifiers has higher precedence (for example `1.0.0-alpha.1` > `1.0.0-alpha`).

Range specification (`spec`):
- `spec` is one or more clauses separated by ASCII spaces (the space character only). All clauses must be satisfied.
- No other whitespace character (a tab or a newline, for example) is allowed anywhere in `spec` or in `version`; it makes the string invalid.
- A `spec` with no clauses (an empty string, or one made only of spaces) is invalid.
- Each clause has an optional operator immediately followed by a valid version (no space between operator and version): `=`, `!=`, `<`, `<=`, `>`, `>=`, `^`, or `~`. A bare version without an operator means `=`. Any other operator text (for example `==`) is invalid.
- `^M.m.p...` means `>=` that version and:
  - `< (M+1).0.0` when `M > 0`,
  - `< 0.(m+1).0` when `M == 0` and `m > 0`,
  - `< 0.0.(p+1)` when `M == 0` and `m == 0`.
- `~M.m.p...` means `>=` that version and `< M.(m+1).0`.
- Pre-release matching rule: a version that has a pre-release tag can match `spec` ONLY if at least one clause in `spec` whose operator is not `!=` has the exact same `(MAJOR, MINOR, PATCH)` tuple AND itself includes a pre-release tag.

Functions:
- `matches(version, spec)`: return `True` if `version` satisfies `spec`, else `False`. Raise `ValueError` if `version` or `spec` is invalid.
- `latest_matching(versions, spec)`: validate `spec` and every string in `versions` (raising `ValueError` on any invalid entry), and return the matching version string with the highest precedence, or `None` if none match. If two matching versions tie in precedence (differing only in build metadata), return the one that appears earlier in `versions`.
