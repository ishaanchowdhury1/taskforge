from collections import defaultdict, deque


def schedule_tasks(tasks, dependencies):
    durations = {}
    for name, duration in tasks:
        if not isinstance(name, str) or len(name) == 0:
            raise ValueError("task name must be a non-empty string")
        if name in durations:
            raise ValueError(f"duplicate task name: {name!r}")
        if isinstance(duration, bool) or not isinstance(duration, int) or duration < 1:
            raise ValueError(f"invalid duration for {name!r}: {duration!r}")
        durations[name] = duration

    dependents = defaultdict(list)
    indegree = {name: 0 for name in durations}
    seen_edges = set()

    for task, prereq in dependencies:
        if task not in durations or prereq not in durations:
            raise ValueError(f"unknown task in dependency: {(task, prereq)!r}")
        if task == prereq:
            raise ValueError(f"self-dependency on {task!r}")
        edge = (task, prereq)
        if edge in seen_edges:
            continue
        seen_edges.add(edge)
        dependents[prereq].append(task)
        indegree[task] += 1

    if not durations:
        return {"makespan": 0, "order": [], "schedule": {}}

    ready = deque(name for name, deg in indegree.items() if deg == 0)
    starts = {name: 0 for name in durations}
    visited = 0

    while ready:
        current = ready.popleft()
        visited += 1
        finish = starts[current] + durations[current]
        for nxt in dependents[current]:
            if finish > starts[nxt]:
                starts[nxt] = finish
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                ready.append(nxt)

    if visited != len(durations):
        raise ValueError("dependency cycle detected")

    schedule = {name: (starts[name], starts[name] + durations[name]) for name in durations}
    order = sorted(durations, key=lambda name: (starts[name], name))
    makespan = max(end for _, end in schedule.values())
    return {"makespan": makespan, "order": order, "schedule": schedule}
