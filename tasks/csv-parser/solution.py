def parse_csv(text: str, delimiter: str = ",") -> list[list[str]]:
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    if not isinstance(delimiter, str) or len(delimiter) != 1 or delimiter in {'"', "\r", "\n"}:
        raise ValueError("delimiter must be a single non-quote, non-newline character")
    if text == "":
        return []

    rows: list[list[str]] = []
    row: list[str] = []
    i = 0
    n = len(text)

    while True:
        if i < n and text[i] == '"':
            i += 1
            chars: list[str] = []
            closed = False
            while i < n:
                ch = text[i]
                if ch == '"':
                    if i + 1 < n and text[i + 1] == '"':
                        chars.append('"')
                        i += 2
                    else:
                        i += 1
                        closed = True
                        break
                else:
                    chars.append(ch)
                    i += 1
            if not closed:
                raise ValueError("unterminated quoted field")
            row.append("".join(chars))
        else:
            chars = []
            while i < n and text[i] != delimiter and text[i] not in ("\r", "\n"):
                if text[i] == '"':
                    raise ValueError("quote inside unquoted field")
                chars.append(text[i])
                i += 1
            row.append("".join(chars))

        if i == n:
            rows.append(row)
            break

        ch = text[i]
        if ch == delimiter:
            i += 1
        elif ch in ("\r", "\n"):
            if ch == "\r" and i + 1 < n and text[i + 1] == "\n":
                i += 2
            else:
                i += 1
            rows.append(row)
            if i == n:
                break
            row = []
        else:
            raise ValueError("unexpected character after closing quote")

    return rows
