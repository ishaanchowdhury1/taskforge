import copy


def _parse_pointer(pointer: str) -> list[str]:
    if not isinstance(pointer, str):
        raise ValueError(f"pointer must be a string: {pointer!r}")
    if pointer == "":
        return []
    if not pointer.startswith("/"):
        raise ValueError(f"pointer must start with '/': {pointer!r}")
    tokens: list[str] = []
    for raw in pointer[1:].split("/"):
        chars: list[str] = []
        i = 0
        while i < len(raw):
            ch = raw[i]
            if ch == "~":
                if i + 1 >= len(raw) or raw[i + 1] not in ("0", "1"):
                    raise ValueError(f"invalid escape in pointer: {pointer!r}")
                chars.append("~" if raw[i + 1] == "0" else "/")
                i += 2
            else:
                chars.append(ch)
                i += 1
        tokens.append("".join(chars))
    return tokens


def _parse_index(token: str, length: int, allow_end: bool = False) -> int:
    if token == "-":
        if allow_end:
            return length
        raise ValueError("'-' index is not allowed here")
    if not (token and token.isascii() and token.isdigit()):
        raise ValueError(f"invalid array index: {token!r}")
    if len(token) > 1 and token[0] == "0":
        raise ValueError(f"leading zero in array index: {token!r}")
    idx = int(token)
    limit = length if allow_end else length - 1
    if idx > limit:
        raise ValueError(f"array index {idx} out of bounds")
    return idx


def _resolve_parent(doc, tokens: list[str]):
    curr = doc
    for token in tokens[:-1]:
        if isinstance(curr, dict):
            if token not in curr:
                raise ValueError(f"missing key {token!r}")
            curr = curr[token]
        elif isinstance(curr, list):
            idx = _parse_index(token, len(curr), allow_end=False)
            curr = curr[idx]
        else:
            raise ValueError(f"cannot traverse non-container at {token!r}")
    return curr, tokens[-1]


def _get_value(doc, tokens: list[str]):
    curr = doc
    for token in tokens:
        if isinstance(curr, dict):
            if token not in curr:
                raise ValueError(f"missing key {token!r}")
            curr = curr[token]
        elif isinstance(curr, list):
            idx = _parse_index(token, len(curr), allow_end=False)
            curr = curr[idx]
        else:
            raise ValueError(f"cannot traverse non-container at {token!r}")
    return curr


def _add_at(doc, tokens: list[str], value):
    val = copy.deepcopy(value)
    if not tokens:
        return val
    parent, last = _resolve_parent(doc, tokens)
    if isinstance(parent, dict):
        parent[last] = val
    elif isinstance(parent, list):
        idx = _parse_index(last, len(parent), allow_end=True)
        parent.insert(idx, val)
    else:
        raise ValueError("parent is not a dict or list")
    return doc


def _remove_at(doc, tokens: list[str]):
    if not tokens:
        raise ValueError("cannot remove root document")
    parent, last = _resolve_parent(doc, tokens)
    if isinstance(parent, dict):
        if last not in parent:
            raise ValueError(f"missing key {last!r}")
        return doc, parent.pop(last)
    if isinstance(parent, list):
        idx = _parse_index(last, len(parent), allow_end=False)
        return doc, parent.pop(idx)
    raise ValueError("parent is not a dict or list")


def _json_equal(a, b) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    if type(a) is not type(b):
        return False
    if isinstance(a, list):
        return len(a) == len(b) and all(_json_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(_json_equal(a[k], b[k]) for k in a)
    return a == b


def apply_patch(document, operations):
    if not isinstance(operations, list):
        raise ValueError("operations must be a list")
    doc = copy.deepcopy(document)

    for op_obj in operations:
        if not isinstance(op_obj, dict) or "op" not in op_obj or "path" not in op_obj:
            raise ValueError("each operation must be a dict with 'op' and 'path'")
        op = op_obj["op"]
        tokens = _parse_pointer(op_obj["path"])

        if op == "add":
            if "value" not in op_obj:
                raise ValueError("'add' requires 'value'")
            doc = _add_at(doc, tokens, op_obj["value"])
        elif op == "remove":
            doc, _ = _remove_at(doc, tokens)
        elif op == "replace":
            if "value" not in op_obj:
                raise ValueError("'replace' requires 'value'")
            val = copy.deepcopy(op_obj["value"])
            if not tokens:
                doc = val
            else:
                parent, last = _resolve_parent(doc, tokens)
                if isinstance(parent, dict):
                    if last not in parent:
                        raise ValueError(f"missing key {last!r}")
                    parent[last] = val
                elif isinstance(parent, list):
                    idx = _parse_index(last, len(parent), allow_end=False)
                    parent[idx] = val
                else:
                    raise ValueError("parent is not a dict or list")
        elif op == "move":
            if "from" not in op_obj:
                raise ValueError("'move' requires 'from'")
            from_tokens = _parse_pointer(op_obj["from"])
            if len(tokens) > len(from_tokens) and tokens[: len(from_tokens)] == from_tokens:
                raise ValueError("cannot move a value into one of its descendants")
            if from_tokens == tokens:
                _get_value(doc, from_tokens)
            else:
                doc, moved = _remove_at(doc, from_tokens)
                doc = _add_at(doc, tokens, moved)
        elif op == "copy":
            if "from" not in op_obj:
                raise ValueError("'copy' requires 'from'")
            from_tokens = _parse_pointer(op_obj["from"])
            copied = _get_value(doc, from_tokens)
            doc = _add_at(doc, tokens, copied)
        elif op == "test":
            if "value" not in op_obj:
                raise ValueError("'test' requires 'value'")
            actual = _get_value(doc, tokens)
            if not _json_equal(actual, op_obj["value"]):
                raise ValueError("test operation failed")
        else:
            raise ValueError(f"unknown op: {op!r}")

    return doc
