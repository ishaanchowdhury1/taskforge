Write a function `schedule_tasks(tasks, dependencies)`.

Inputs:
- `tasks`: a list of `(name, duration)` pairs.
  - `name` must be a non-empty string (`len(name) > 0`), and all task names must be unique.
  - `duration` must be an integer (`int`, not `bool`) of at least `1`.
- `dependencies`: a list of `(task, prerequisite)` pairs, meaning `prerequisite` must finish before `task` can start.
  - Both `task` and `prerequisite` must exist in `tasks`.
  - Duplicate dependency pairs are allowed and ignored after the first.

Rules:
- There are unlimited parallel workers.
- A task with no prerequisites starts at time `0`.
- A task with prerequisites starts as soon as all of its prerequisites have finished: its start time is the maximum finish time among its prerequisites.
- A task that starts at `start` finishes at `end = start + duration`.
- If `tasks` is empty (and `dependencies` is empty), return `{"makespan": 0, "order": [], "schedule": {}}`.

Return value:
Return a dictionary with three keys:
- `"makespan"`: integer equal to the maximum finish time across all tasks (`0` when empty).
- `"order"`: list of all task names sorted by `(start_time, name)` ascending.
- `"schedule"`: dictionary mapping each `name` to `(start_time, end_time)`.

Errors:
Raise `ValueError` if any task name is empty or duplicated, if any duration is not an `int` (or is a `bool`) or is less than `1`, if any dependency references an unknown task, if a task depends on itself, or if `dependencies` contains a cycle.
