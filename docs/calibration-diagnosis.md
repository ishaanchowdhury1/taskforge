# Calibration Run #9 Failure Diagnosis

Diagnosis of saved attempt files and pytest failure logs from calibration workflow run #9 (20 December 2026, commit `c7ac646`, model `openai/gpt-oss-20b`, 10 attempts per task, `temperature=0.8`, low reasoning effort) for the four tasks that scored `0/10` or `2/10`: `spreadsheet-eval`, `json-patch`, `semver-sort`, and `cron-next-run`.

## Categories

- **A**: Model mistake on a rule already stated clearly in `prompt.md` (no task change).
- **B**: Rule checked by tests but missing or unclear in `prompt.md` (fix `prompt.md`).
- **C**: Incorrect or unrequested test (fix `test_solution.py`).
- **D**: Systematic harness, output, or signature problem (empty/truncated file, wrong function name, unreasonable runner timeout).

## Summary by Task

| Task | Outcome | Category counts (distinct tests / runs) | Summary |
| --- | --- | --- | --- |
| `spreadsheet-eval` | 0/10 fail | 18 A, 0 B, 0 C, 0 D | All 10 attempts parsed cleanly and defined `evaluate_sheet`; every failure is an implementation bug on clearly stated grammar, lexer, or range rules. This task is genuinely hard at this model size and reasoning budget. |
| `json-patch` | 2/10 pass, 8/10 fail | 16 A, 0 B, 0 C, 0 D | All failures violate rules explicitly documented in `prompt.md` (such as self-move as a no-op and rejecting leading zeros like `"01"`). |
| `semver-sort` | 0/10 fail | 18 A, 4 B (fixed in PR #36), 0 C, 0 D | `1.0.0\t2.0.0` (10/10) and `"   "`/`""`/`==1.0.0` ambiguity were Category B prompt gaps already fixed in PR #36. All remaining failures are Category A model bugs. |
| `cron-next-run` | 0/10 (6 fail, 4 timeout) | 27 A (+4 A timeouts), 0 B, 0 C, 0 D | All 4 timeouts come from minute-by-minute loops over 10-year spans exceeding the 10 s runner limit; the other 6 failures are weekday-numbering (`weekday()` vs Sunday=0), `.isdigit()`, and restricted-field bugs. |

### Specific Investigation Notes

1. **`spreadsheet-eval` (0/10) — real logic errors vs. broken files:** All 10 attempt `.py` files (6,257 to 10,453 bytes) pass `ast.parse` with zero syntax errors and define `evaluate_sheet`. None were truncated or misnamed. Five attempts (`01`, `03`, `04`, `06`, `07`) wrote lexers that read only `.isalpha()` characters when scanning identifiers, breaking every cell reference (`A1` -> `Invalid token A` / `Invalid cell reference: A`). Others used `str.isdigit()` (accepting Unicode `\u0661`), hit `RecursionError` in recursive-descent parsers (`02`, `05`), popped empty stacks on unary `-` (`08`, `09`), swapped row/col coordinates (`03`), or failed to parse `CELL1:CELL2` range arguments (`02`, `06`, `08`, `09`, `10`). All of these rules are stated explicitly in `tasks/spreadsheet-eval/prompt.md`; no prompt or test change is warranted.
2. **`cron-next-run` (4/10 timeouts) — model efficiency vs. harness timeout:** Attempts `02`, `05`, `06`, and `09` step `timedelta(minutes=1)` across up to 10 years (~5.26 million iterations per long search) across the leap-day, non-leap century (`2096` to `2104`), and impossible-schedule (`0 0 30 2 *`, `0 0 31 4 *`) tests. A calendar-aware solution advances by month/day/hour and finishes well within the 10-second `DEFAULT_TIMEOUT` (as attempts `01`, `03`, `04`, `07`, `08`, `10` and the golden solution do without timing out). Note also that attempts `02`, `05`, and `09` had additional weekday-offset or ASCII-digit bugs even ignoring speed. The 10 s limit is appropriate.
3. **`semver-sort`:** Measured at commit `c7ac646`, before PR #36 added explicit ASCII-space-only, no-other-whitespace, non-empty-`spec`, and valid-operator rules. No additional prompt or test gaps remain after PR #36.

## Per-Test Diagnosis Table

### `spreadsheet-eval`

| Task | Failing test | Failures | Category | Evidence | What was changed |
| --- | --- | --- | --- | --- | --- |
| `spreadsheet-eval` | `test_sum_and_avg_with_reverse_range_and_missing_cells` | 10/10 | A | Lexer stopped on `.isalpha()` (`01`, `03`, `04`, `06`, `07`), range parser failed (`02`, `08`, `09`, `10`), or recursion bug (`05`); prompt states reverse ranges, `0` fill, and `//`. | Nothing |
| `spreadsheet-eval` | `test_multi_letter_columns_across_z_boundary` | 9/10 | A | Same lexer split `Z1`/`AB1` (`01`, `03`, `04`, `07`), range arg error (`02`, `06`), recursion (`05`), unknown `:` (`09`), or leftover token (`10`). | Nothing |
| `spreadsheet-eval` | `test_unary_plus_and_minus` | 9/10 | A | Lexer split `A1` (`01`, `03`, `04`, `06`, `07`), recursion (`05`), empty-stack/tuple error (`08`, `09`), or number-token prefix eating binary `-` (`10`). | Nothing |
| `spreadsheet-eval` | `test_nested_functions_and_expressions` | 9/10 | A | Same lexer/range-arg/recursion/tokenizer bugs on nested `SUM`/`AVG`. | Nothing |
| `spreadsheet-eval` | `test_invalid_values_and_formulas_raise[=\u0661]` | 7/10 | A | Attempts called `str.isdigit()` despite prompt specifying ASCII digits `0-9`. | Nothing |
| `spreadsheet-eval` | `test_cell_references_and_dependency_chains` | 7/10 | A | Lexer split `A1` (`01`, `03`, `04`, `06`, `07`), recursion (`05`), or tokenizer bug (`10`). | Nothing |
| `spreadsheet-eval` | `test_floor_division_with_negatives` | 4/10 | A | Parser/evaluator bugs on unary `-` (`08`, `09`), recursion (`05`), or tokenizer (`10`), not floor-division semantics. | Nothing |
| `spreadsheet-eval` | `test_operator_precedence_and_parentheses` | 3/10 | A | Parser bugs (`01` mis-parsed `+`/`*`, `05` `RecursionError`, `10` leftover token). | Nothing |
| `spreadsheet-eval` | `test_invalid_values_and_formulas_raise[=1 +]` | 3/10 | A | `02` and `05` hit `RecursionError`; `09` raised `IndexError` instead of `ValueError`. | Nothing |
| `spreadsheet-eval` | `test_invalid_values_and_formulas_raise[\u0661]` | 2/10 | A | `02` and `07` accepted `\u0661` via `int()`/`.isdigit()` instead of ASCII `0-9`. | Nothing |
| `spreadsheet-eval` | `test_invalid_values_and_formulas_raise[=1 + 2)]` | 2/10 | A | `03` and `04` ignored trailing `)` after `expr()`. | Nothing |
| `spreadsheet-eval` | `test_invalid_values_and_formulas_raise[=1 / 2]` | 2/10 | A | `03` and `04` parsed `//` via single `/` or stopped before trailing tokens. | Nothing |
| `spreadsheet-eval` | `test_invalid_values_and_formulas_raise[=(1 + 2]` | 2/10 | A | `04` failed to check closing `)` and `05` hit `RecursionError`. | Nothing |
| `spreadsheet-eval` | `test_division_by_zero_raises` | 1/10 | A | `01` missed zero-divisor check in its evaluator branch. | Nothing |
| `spreadsheet-eval` | `test_invalid_values_and_formulas_raise[=SUM(A1 : B2)]` | 1/10 | A | `08` stripped whitespace before detecting spaces around `:`, violating explicit prompt rule. | Nothing |
| `spreadsheet-eval` | `test_invalid_values_and_formulas_raise[=A0]` | 1/10 | A | `08` accepted row `0` even though prompt lists `"A0"` as invalid. | Nothing |
| `spreadsheet-eval` | `test_invalid_values_and_formulas_raise[True]` | 1/10 | A | `09` checked `isinstance(val, int)` without excluding `bool`. | Nothing |
| `spreadsheet-eval` | `test_invalid_values_and_formulas_raise[False]` | 1/10 | A | `09` checked `isinstance(val, int)` without excluding `bool`. | Nothing |

### `json-patch`

| Task | Failing test | Failures | Category | Evidence | What was changed |
| --- | --- | --- | --- | --- | --- |
| `json-patch` | `test_move_and_self_move` | 4/10 | A | `05`, `07`, `08` rejected `from == path` despite prompt stating self-move is a valid no-op; `02` had wrong container lookup. | Nothing |
| `json-patch` | `test_invalid_operations_raise[bad_ops4]` (`/items/01`) | 3/10 | A | `02`, `04`, `09` used `isdigit()`/`int()` on final `add` index despite prompt listing `"01"` as invalid. | Nothing |
| `json-patch` | `test_replace_existing_values` | 3/10 | A | `02`, `07`, `10` broke list replacement (`insert` instead of assign or wrong parent key). | Nothing |
| `json-patch` | `test_pointer_escaping_order` | 2/10 | A | `02`, `10` broke `~0`/`~1` unescaping or key assignment. | Nothing |
| `json-patch` | `test_copy_creates_independent_deep_copy` | 2/10 | A | `02`, `10` failed container traversal on `copy`. | Nothing |
| `json-patch` | `test_remove_dict_and_list_elements` | 2/10 | A | `02`, `10` broke dict/list deletion logic. | Nothing |
| `json-patch` | `test_add_to_list_index_and_dash_append` | 1/10 | A | `02` mis-indexed list insertions. | Nothing |
| `json-patch` | `test_invalid_operations_raise[bad_ops5]` (`/items/5`) | 1/10 | A | `02` allowed out-of-bounds list add index (`len` = 2) instead of raising `ValueError`. | Nothing |
| `json-patch` | `test_invalid_operations_raise[bad_ops6]` (`remove /items/-`) | 1/10 | A | `03` raised `IndexError` instead of `ValueError`. | Nothing |
| `json-patch` | `test_invalid_operations_raise[bad_ops8]` (`replace /missing`) | 1/10 | A | `03` inserted missing key on `replace` instead of raising `ValueError`. | Nothing |
| `json-patch` | `test_invalid_operations_raise[bad_ops9]` (`replace /items/2`) | 1/10 | A | `03` raised `IndexError` instead of `ValueError`. | Nothing |
| `json-patch` | `test_invalid_operations_raise[bad_ops10]` (`/missing/child`) | 1/10 | A | `08` auto-created missing parent dict on `add` instead of raising `ValueError`. | Nothing |
| `json-patch` | `test_invalid_operations_raise[bad_ops14]` (`copy /missing`) | 1/10 | A | `03` raised `KeyError` instead of `ValueError`. | Nothing |
| `json-patch` | `test_failure_does_not_mutate_input_document` | 1/10 | A | `03` raised `KeyError` instead of `ValueError`. | Nothing |
| `json-patch` | `test_test_strict_json_equality` | 1/10 | A | `10` treated `True == 1` or `False == 0` as equal. | Nothing |
| `json-patch` | `test_add_dict_key_and_overwrite` | 1/10 | A | `10` mutated a copy or returned unpatched dict on dict `add`. | Nothing |

### `semver-sort`

| Task | Failing test | Failures | Category | Evidence | What was changed |
| --- | --- | --- | --- | --- | --- |
| `semver-sort` | `test_invalid_specs_raise[1.0.0\t2.0.0]` | 10/10 | B | Models used `str.split()` because prompt did not forbid tabs or non-space whitespace. | Fixed in PR #36 (added space-only & no-other-whitespace rules to `prompt.md`) |
| `semver-sort` | `test_invalid_specs_raise[   ]` | 4/10 | B | `01`, `04`, `07`, `08` returned empty clause list or ignored whitespace-only specs. | Fixed in PR #36 (explicit empty/space-only `spec` rule in `prompt.md`) |
| `semver-sort` | `test_invalid_specs_raise[]` | 3/10 | B | `01`, `04`, `08` accepted empty `spec` even though prompt required "one or more clauses". | Clarified in PR #36 |
| `semver-sort` | `test_invalid_specs_raise[==1.0.0]` | 1/10 | B | `04` crashed (`NameError`), and prompt lacked explicit invalid-operator example. | Clarified in PR #36 (`==` example added) |
| `semver-sort` | `test_latest_matching_with_prerelease_opt_in` | 5/10 | A | `02`/`09` checked `<` before `<=`; `04` `NameError`; `07` returned tuple; `10` used stale loop variable in opt-in check. | Nothing |
| `semver-sort` | `test_latest_matching_returns_none_when_empty_or_unmatched` | 4/10 | A | `02`/`09` operator prefix order bug; `04` `NameError`; `07` `AttributeError`. | Nothing |
| `semver-sort` | `test_normal_release_beats_prerelease` | 4/10 | A | `02`/`09` operator order bug; `04` `NameError`; `07` prerelease comparison bug. | Nothing |
| `semver-sort` | `test_prerelease_precedence_and_numeric_vs_alpha` | 4/10 | A | `02`/`09` operator order bug; `04` `NameError`; `07` `TypeError` comparing `str` and `int`. | Nothing |
| `semver-sort` | `test_comparison_operators` | 3/10 | A | `02`/`09` matched `<`/`>` before `<=`/`>=`; `04` `NameError`. | Nothing |
| `semver-sort` | `test_prerelease_opt_in_rule` | 3/10 | A | `02`/`09` operator order bug; `04` `NameError`. | Nothing |
| `semver-sort` | `test_build_metadata_ignored_in_comparison` | 3/10 | A | `02`/`09` operator order bug; `04` `NameError`. | Nothing |
| `semver-sort` | `test_invalid_versions_raise[1.2.3+]` | 2/10 | A | `01` and `07` failed to reject empty build metadata after `+`. | Nothing |
| `semver-sort` | `test_invalid_versions_raise[1.2.3+build!]` | 1/10 | A | `01` allowed `!` in build metadata. | Nothing |
| `semver-sort` | `test_invalid_versions_raise[1.2.3-01]` | 1/10 | A | `06` allowed leading zero in numeric prerelease identifier. | Nothing |
| `semver-sort` | `test_invalid_versions_raise[1.2.3-]` | 1/10 | A | `07` allowed trailing `-` with no prerelease identifier. | Nothing |
| `semver-sort` | `test_tilde_range_behavior` | 2/10 | A | `04` `NameError`; `07` `KeyError` on operator map. | Nothing |
| `semver-sort` | `test_caret_range_major_minor_patch` | 2/10 | A | `04` `NameError`; `07` `KeyError` on operator map. | Nothing |
| `semver-sort` | `test_latest_matching_picks_highest_and_preserves_first_build_tie` | 2/10 | A | `04` `NameError`; `07` `KeyError` on operator map. | Nothing |
| `semver-sort` | `test_exact_and_bare_equality`, `test_latest_matching_validates_all_versions`, `test_invalid_specs_raise[>= 1.0.0]`, `test_invalid_specs_raise[^bad]` | 1/10 each | A | `04` crashed with `NameError: __OPERATOR_RE is not defined`. | Nothing |

### `cron-next-run`

| Task | Failing test | Failures | Category | Evidence | What was changed |
| --- | --- | --- | --- | --- | --- |
| `cron-next-run` | `timeout` (`attempt-02`, `05`, `06`, `09`) | 4/10 | A | Naive `timedelta(minutes=1)` scan over 10-year ranges exceeds 10 s runner timeout; 6 attempts and golden solution finish within timeout. | Nothing |
| `cron-next-run` | `test_day_of_week_monday` | 6/10 | A | `01`, `03`, `04`, `07`, `08`, `10` used `datetime.weekday()` (Monday=0) instead of cron `0`=Sunday. | Nothing |
| `cron-next-run` | `test_sunday_is_zero_and_saturday_is_six` | 6/10 | A | Same `weekday()` offset bug on all 6 non-timeout attempts. | Nothing |
| `cron-next-run` | `test_day_of_week_range` | 6/10 | A | Same `weekday()` offset bug on all 6 non-timeout attempts. | Nothing |
| `cron-next-run` | `test_star_with_step_counts_as_restricted` | 5/10 | A | Models treated `*/2` as unrestricted despite explicit prompt example ("So `*/2` is restricted"), plus weekday bug. | Nothing |
| `cron-next-run` | `test_invalid_expressions[\u0662 * * * *]` | 5/10 | A | Models used `str.isdigit()` despite prompt stating "Numbers use the ASCII digits 0-9 only." | Nothing |
| `cron-next-run` | `test_invalid_expressions[*/\u0662 * * * *]` | 4/10 | A | Same `str.isdigit()` acceptance of `\u0662`. | Nothing |
| `cron-next-run` | `test_day_of_month_or_day_of_week_when_both_are_restricted` | 4/10 | A | `03`, `04`, `10` failed due to weekday offset; `08` rejected valid expressions. | Nothing |
| `cron-next-run` | `test_leap_day`, `test_leap_day_across_a_non_leap_century`, `test_months_without_day_31_are_skipped`, `test_ten_year_boundary`, `test_day_of_month_step_starts_at_one`, `test_month_rollover` | 3/10 each | A | `01` and `07` inverted day-of-month/day-of-week restriction logic; `08` rejected `"0"` in `minute` parser. | Nothing |
| `cron-next-run` | `test_step_values`, `test_impossible_schedules_raise` | 2/10 each | A | `01`/`07` failed step parsing or returned a bogus date on `0 0 30 2 *`; `08` parser bug. | Nothing |
| `cron-next-run` | Remaining 11 tests (`test_invalid_expressions[5/10 * * * *]`, `[ * * * * *]`, `test_every_minute`, `test_month_restriction`, etc.) | 1/10 each | A | `01` allowed `5/10` step syntax; `07` stripped spaces; `08` rejected `"0"` and `"*"` in `parse_field`. | Nothing |
