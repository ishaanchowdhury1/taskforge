import json
from pathlib import Path

from taskforge.schema import Task
from training.data import build_grpo_prompts, format_sft_example, load_jsonl_examples
from training.eval_before_after import compare_solvers, format_comparison_table
from training.grpo_train import compute_task_rewards

GOOD_CODE = "def reverse(s):\n    return s[::-1]\n"
WRONG_CODE = "def reverse(s):\n    return s\n"


def _make_sample_task():
    return Task(
        id="reverse-string",
        title="Reverse a string",
        prompt="Write a function reverse(s) that returns the string s reversed.",
        golden_solution=GOOD_CODE,
        tests=(
            "from solution import reverse\n\n"
            "def test_reverse():\n"
            "    assert reverse('abc') == 'cba'\n"
            "    assert reverse('') == ''\n"
        ),
    )


def test_load_and_format_sft_jsonl(tmp_path):
    jsonl_file = tmp_path / "train.jsonl"
    row = {
        "task_id": "reverse-string",
        "prompt": "Write reverse(s).",
        "golden_solution": GOOD_CODE,
    }
    jsonl_file.write_text(json.dumps(row) + "\n", encoding="utf-8")

    records = load_jsonl_examples(jsonl_file)
    assert len(records) == 1
    formatted = format_sft_example(records[0])
    assert formatted["task_id"] == "reverse-string"
    assert [m["role"] for m in formatted["messages"]] == ["system", "user", "assistant"]
    assert "```python" in formatted["completion"]


def test_build_grpo_prompts_from_task_folder(make_task_folder, tmp_path):
    make_task_folder(name="alpha-task")
    make_task_folder(name="beta-task")
    prompts = build_grpo_prompts(tmp_path, allowed_ids={"beta-task"})
    assert len(prompts) == 1
    assert prompts[0]["task_id"] == "beta-task"
    assert prompts[0]["prompt"][0]["role"] == "system"


def test_grpo_reward_function_uses_run_task_on_cpu():
    task = _make_sample_task()
    tasks_by_id = {task.id: task}
    completions = [
        f"```python\n{GOOD_CODE}```",
        [{"role": "assistant", "content": WRONG_CODE}],
        "",
    ]
    rewards = compute_task_rewards(
        completions,
        [task.id, task.id, task.id],
        tasks_by_id,
    )
    assert rewards == [1.0, 0.0, 0.0]


def test_before_after_eval_with_fake_cpu_solvers():
    task = _make_sample_task()

    def fake_before(t):
        return WRONG_CODE

    calls = {"n": 0}

    def fake_after(t):
        calls["n"] += 1
        return GOOD_CODE if calls["n"] % 2 == 1 else WRONG_CODE

    comparisons = compare_solvers([task], fake_before, fake_after, attempts=4)
    assert len(comparisons) == 1
    comp = comparisons[0]
    assert comp.before.solve_rate == 0.0
    assert comp.after.solve_rate == 0.5
    assert comp.delta_solve_rate == 0.5
    assert 0.0 <= comp.after.ci_low < comp.after.solve_rate < comp.after.ci_high <= 1.0

    table = format_comparison_table(comparisons)
    assert "reverse-string" in table
    assert "+50%" in table


def test_notebook_is_valid_json_and_readme_states_unmeasured():
    root = Path(__file__).resolve().parent.parent
    nb = json.loads((root / "training" / "colab_pipeline.ipynb").read_text(encoding="utf-8"))
    assert nb["nbformat"] == 4
    assert len(nb["cells"]) >= 4

    joined_sources = "\n".join(
        "".join(cell.get("source", [])) for cell in nb["cells"]
    )
    assert "git+https://github.com/ishaanchowdhury1/taskforge.git" in joined_sources
    assert "Qwen/Qwen2.5-0.5B-Instruct" in joined_sources
    assert "/Users/" not in joined_sources
    for cell in nb["cells"]:
        if cell.get("cell_type") == "code":
            assert cell.get("outputs") == []
            assert cell.get("execution_count") is None

    readme = (root / "training" / "README.md").read_text(encoding="utf-8")
    assert "no training result has been measured yet" in readme.lower()

    colab_guide = (root / "training" / "RUN_ON_COLAB.md").read_text(encoding="utf-8")
    assert "t4 gpu" in colab_guide.lower()
    assert "no training run has been executed" in colab_guide.lower()
