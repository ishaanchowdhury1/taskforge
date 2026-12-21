Write a function `justify(words, width)` that formats a list of words into lines of exact width `width` using greedy packing and full justification, returning a `list[str]`.

Input validation:
- `width` must be an `int` (not `bool`) greater than or equal to `1`; otherwise raise `ValueError`.
- `words` must be a `list` of non-empty `str` values, and no word may contain any whitespace character (such as spaces, tabs, or newlines); otherwise raise `ValueError`.
- Every word in `words` must fit in `width` (`len(word) <= width`); otherwise raise `ValueError`.
- If `words` is empty (`[]`), return `[]` (after validating `width`).

Greedy line packing:
- Pack words onto each line from left to right.
- Add the next word to the current line if the words already on the line plus the next word, separated by at least one ASCII space (`" "`) between adjacent words, have total length at most `width`.
- Otherwise, finalize the current line and start a new line with the next word.

Line justification:
- Every returned line must have exact length `width`, using only ASCII spaces (`" "`) for spacing and padding.
- Full-justified lines (all lines except the last line when the line contains 2 or more words):
  - Distribute `width - sum(len(w) for w in line_words)` spaces across the `len(line_words) - 1` gaps between words as evenly as possible.
  - Extra remainder spaces are assigned to the leftmost gaps first (one extra space per gap from left to right). For example, distributing 5 spaces across 2 gaps puts 3 spaces in the left gap and 2 in the right gap.
- Single-word lines (any line with only 1 word, even if not the last line):
  - Left-justify the single word and pad on the right with ASCII spaces to length `width`.
- Last line:
  - Left-justify the words separated by a single ASCII space (`" "`), and pad on the right with ASCII spaces to length `width`.
