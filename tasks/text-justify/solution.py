def justify(words: list[str], width: int) -> list[str]:
    if isinstance(width, bool) or not isinstance(width, int) or width < 1:
        raise ValueError("width must be an int >= 1")
    if not isinstance(words, list):
        raise ValueError("words must be a list of strings")
    for word in words:
        if not isinstance(word, str) or word == "" or any(ch.isspace() for ch in word):
            raise ValueError("each word must be a non-empty string without whitespace")
        if len(word) > width:
            raise ValueError("word length cannot exceed width")
    if not words:
        return []

    lines: list[list[str]] = []
    current: list[str] = []
    letters = 0

    for word in words:
        if current and letters + len(word) + len(current) > width:
            lines.append(current)
            current = [word]
            letters = len(word)
        else:
            current.append(word)
            letters += len(word)
    lines.append(current)

    result: list[str] = []
    last_index = len(lines) - 1
    for idx, line_words in enumerate(lines):
        if idx == last_index or len(line_words) == 1:
            text = " ".join(line_words)
            result.append(text + " " * (width - len(text)))
        else:
            total_spaces = width - sum(len(w) for w in line_words)
            gaps = len(line_words) - 1
            base, extra = divmod(total_spaces, gaps)
            parts: list[str] = []
            for gap_idx, word in enumerate(line_words[:-1]):
                parts.append(word)
                spaces = base + (1 if gap_idx < extra else 0)
                parts.append(" " * spaces)
            parts.append(line_words[-1])
            result.append("".join(parts))

    return result
