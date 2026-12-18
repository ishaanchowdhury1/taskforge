import re

CELL_RE = re.compile(r"^([A-Z]+)([1-9][0-9]*)$")
TOKEN_RE = re.compile(
    r"\s*(?:(//)|([+\-*/(),:])|([A-Z]+[0-9]+:[A-Z]+[0-9]+)|([A-Z]+[0-9]+)|([A-Z]+)|([0-9]+)|(\S))"
)


def _col_to_index(col: str) -> int:
    value = 0
    for ch in col:
        value = value * 26 + (ord(ch) - ord("A") + 1)
    return value


def _index_to_col(index: int) -> str:
    chars = []
    while index > 0:
        index, rem = divmod(index - 1, 26)
        chars.append(chr(ord("A") + rem))
    return "".join(reversed(chars))


def _parse_cell_name(name: str) -> tuple[int, int]:
    if not isinstance(name, str):
        raise ValueError(f"invalid cell name: {name!r}")
    match = CELL_RE.match(name)
    if not match:
        raise ValueError(f"invalid cell name: {name!r}")
    col_str, row_str = match.groups()
    return _col_to_index(col_str), int(row_str)


def _tokenize_formula(expr: str) -> list[tuple[str, str]]:
    tokens: list[tuple[str, str]] = []
    pos = 0
    n = len(expr)
    while pos < n:
        if expr[pos].isspace():
            pos += 1
            continue
        match = TOKEN_RE.match(expr, pos)
        if not match:
            raise ValueError(f"unexpected character in formula at {pos}: {expr!r}")
        pos = match.end()
        dslash, op, rng, cell, ident, num, bad = match.groups()
        if bad is not None:
            raise ValueError(f"unexpected token {bad!r} in formula")
        if dslash is not None:
            tokens.append(("OP", "//"))
        elif op is not None:
            if op == "/":
                raise ValueError("single '/' is not supported; use '//'")
            tokens.append((op, op))
        elif rng is not None:
            tokens.append(("RANGE", rng))
        elif cell is not None:
            _parse_cell_name(cell)
            tokens.append(("CELL", cell))
        elif ident is not None:
            tokens.append(("FUNC", ident))
        elif num is not None:
            if not num.isascii():
                raise ValueError(f"non-ASCII digits not allowed: {num!r}")
            tokens.append(("NUM", num))
    return tokens


def _parse_plain_int(text: str) -> int:
    stripped = text.strip()
    if not stripped:
        raise ValueError("empty integer cell")
    digits = stripped[1:] if stripped[0] in "+-" else stripped
    if not (digits and digits.isascii() and digits.isdigit()):
        raise ValueError(f"invalid cell value: {text!r}")
    return int(stripped)


def evaluate_sheet(cells):
    for key in cells:
        _parse_cell_name(key)

    memo: dict[str, int] = {}
    visiting: set[str] = set()

    def eval_cell(name: str) -> int:
        if name in memo:
            return memo[name]
        if name in visiting:
            raise ValueError(f"cycle detected involving {name}")
        if name not in cells:
            raise ValueError(f"unknown cell reference: {name}")

        visiting.add(name)
        raw = cells[name]
        if isinstance(raw, bool):
            raise ValueError(f"boolean value not allowed in {name}")
        if isinstance(raw, int):
            value = raw
        elif isinstance(raw, str):
            if raw.startswith("="):
                body = raw[1:]
                if not body.strip():
                    raise ValueError(f"empty formula in {name}")
                tokens = _tokenize_formula(body)
                value = _eval_tokens(tokens)
            else:
                value = _parse_plain_int(raw)
        else:
            raise ValueError(f"unsupported cell value type in {name}")

        visiting.remove(name)
        memo[name] = value
        return value

    def _eval_tokens(tokens: list[tuple[str, str]]) -> int:
        idx = 0

        def peek() -> tuple[str, str] | None:
            return tokens[idx] if idx < len(tokens) else None

        def consume() -> tuple[str, str]:
            nonlocal idx
            tok = tokens[idx]
            idx += 1
            return tok

        def parse_expr() -> int:
            val = parse_term()
            while (tok := peek()) is not None and tok[0] in ("+", "-"):
                op = consume()[0]
                rhs = parse_term()
                val = val + rhs if op == "+" else val - rhs
            return val

        def parse_term() -> int:
            val = parse_unary()
            while (tok := peek()) is not None and tok[0] in ("*", "OP"):
                op = consume()[1]
                rhs = parse_unary()
                if op == "*":
                    val = val * rhs
                else:
                    if rhs == 0:
                        raise ValueError("division by zero")
                    val = val // rhs
            return val

        def parse_unary() -> int:
            tok = peek()
            if tok is not None and tok[0] in ("+", "-"):
                op = consume()[0]
                val = parse_unary()
                return val if op == "+" else -val
            return parse_primary()

        def parse_primary() -> int:
            tok = peek()
            if tok is None:
                raise ValueError("unexpected end of formula")
            kind, val = tok
            if kind == "NUM":
                consume()
                return int(val)
            if kind == "CELL":
                consume()
                return eval_cell(val)
            if kind == "(":
                consume()
                inner = parse_expr()
                closing = peek()
                if closing is None or closing[0] != ")":
                    raise ValueError("missing ')'")
                consume()
                return inner
            if kind == "FUNC":
                func_name = consume()[1]
                if func_name not in ("SUM", "AVG"):
                    raise ValueError(f"unknown function: {func_name}")
                open_paren = peek()
                if open_paren is None or open_paren[0] != "(":
                    raise ValueError(f"expected '(' after {func_name}")
                consume()
                if peek() is not None and peek()[0] == ")":
                    raise ValueError(f"{func_name} requires at least one argument")
                items: list[int] = []
                while True:
                    arg_tok = peek()
                    if arg_tok is not None and arg_tok[0] == "RANGE":
                        rng_text = consume()[1]
                        left, right = rng_text.split(":", 1)
                        c1, r1 = _parse_cell_name(left)
                        c2, r2 = _parse_cell_name(right)
                        for col in range(min(c1, c2), max(c1, c2) + 1):
                            col_name = _index_to_col(col)
                            for row in range(min(r1, r2), max(r1, r2) + 1):
                                coord = f"{col_name}{row}"
                                items.append(eval_cell(coord) if coord in cells else 0)
                    else:
                        items.append(parse_expr())
                    sep = peek()
                    if sep is not None and sep[0] == ",":
                        consume()
                        continue
                    if sep is not None and sep[0] == ")":
                        consume()
                        break
                    raise ValueError(f"expected ',' or ')' in {func_name}")
                total = sum(items)
                if func_name == "SUM":
                    return total
                return total // len(items)
            raise ValueError(f"unexpected token in expression: {val!r}")

        result = parse_expr()
        if idx != len(tokens):
            raise ValueError(f"unexpected trailing token: {tokens[idx][1]!r}")
        return result

    return {name: eval_cell(name) for name in cells}
