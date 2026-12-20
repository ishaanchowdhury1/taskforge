---
name: New task proposal
about: Propose a new self-contained Python coding task for TaskForge
title: "[Task] <task-id>: <short title>"
labels: new-task
---

## Task Metadata
- **Task ID (`kebab-case`, 3-64 chars):**
- **Title:**
- **Intended difficulty (`easy` / `medium` / `hard`):**
- **Topic tags:**

## Problem Specification (`prompt.md`)
Describe the exact function or class signature, input/output types, edge cases, and error conditions.
Every rule that tests will check must be stated unambiguously here.

## Golden Solution Outline (`solution.py`)
Briefly summarize the algorithm or data structures used and confirm it runs in well under 1 second.

## Test Plan (`test_solution.py`)
List at least 12 deterministic test cases (no real clock, no randomness, no network) and confirm each maps to a rule in the specification:
- `test_...` -> rule stated in prompt
- `test_...` -> rule stated in prompt

## Quality Checklist
- [ ] Passes `taskforge verify`
- [ ] Passes `taskforge strength --min-score 0.8`
- [ ] Passes `taskforge flaky`
- [ ] Passes `taskforge hacks`
- [ ] Passes `taskforge lint`
