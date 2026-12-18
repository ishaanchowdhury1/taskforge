Write a function `apply_patch(document, operations)` that applies a list of RFC 6902 JSON Patch operations and returns the updated document.

Immutability and atomicity:
- Never mutate `document` or `operations` (or values inside `operations`). Return a new copy of the resulting document.
- Apply operations sequentially. If any operation is invalid or fails, raise `ValueError`.

JSON Pointer syntax (`path` and `from`):
- `""` (empty string) refers to the root document itself.
- Any non-empty pointer must start with `"/"`; the tokens are the `/`-separated segments after the leading slash.
- Escape sequences inside each token: `~1` becomes `/` and `~0` becomes `~`, applied so `~01` becomes `~1` (not `/`). Any `~` not followed by `0` or `1` is invalid and must raise `ValueError`.
- When indexing into a `list`:
  - A token must be either `"-"` (only valid as the final token when adding to a list, meaning append) or an ASCII non-negative integer with no leading zeros (so `"0"` is valid, `"01"` and `"-1"` are invalid).
  - For adding at the final token of a `list`, integer `i` must satisfy `0 <= i <= len(lst)` (inserts before index `i`; `i == len(lst)` appends).
  - For traversing, reading, removing, or replacing inside a `list`, `"-"` is invalid and `i` must satisfy `0 <= i < len(lst)`.

Operations (each item in `operations` must be a `dict` with `"op"` and `"path"`):
- `"add"` (requires `"value"`): if `path == ""`, replace the root document; otherwise the parent must exist and be a `dict` or `list`. On a `dict`, set or overwrite the key. On a `list`, insert at index or append for `"-"`.
- `"remove"` (cannot target `""`): the target must exist and is deleted from its parent `dict` or `list`.
- `"replace"` (requires `"value"`): if `path == ""`, replace the root document; otherwise the target must already exist and its value is replaced.
- `"move"` (requires `"from"`): `"from"` must exist, and `"from"` must not be a proper ancestor of `"path"` (you cannot move a container into one of its own descendants; moving a path onto itself is a valid no-op if the target exists). Removes the value from `"from"` and adds it at `"path"`.
- `"copy"` (requires `"from"`): `"from"` must exist; copies its value (deep copy) and adds it at `"path"`.
- `"test"` (requires `"value"`): target at `"path"` must exist and match `"value"` using strict JSON equality:
  - `bool` values (`True`, `False`) only equal the exact same `bool` (`True != 1` and `False != 0`).
  - Non-bool `int` and `float` compare by numeric value (`1 == 1.0`).
  - `list`s match if they have the same length and matching elements in order; `dict`s match if they have the same keys and matching values recursively.

Raise `ValueError` for any unknown `"op"`, missing required field, invalid pointer, out-of-bounds index, missing target/parent, invalid `"move"` into descendant, or failed `"test"`.
