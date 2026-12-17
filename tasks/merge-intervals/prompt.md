Write a function `merge_intervals(intervals)`.

`intervals` is a list of `[start, end]` pairs (lists of two integers, with `start <= end`), in any order. Merge all intervals that overlap and return the result as a list of `[start, end]` lists, sorted by start.

Rules:
- Intervals that only touch count as overlapping. For example `[1, 2]` and `[2, 3]` merge into `[1, 3]`.
- Return `[]` for an empty input.
- Do not change the input list or the lists inside it.
