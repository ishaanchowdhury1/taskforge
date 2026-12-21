from pathlib import Path
import shutil
import subprocess

import pytest

from taskforge import container
from taskforge.calibrate import calibrate
from taskforge.cli import build_parser, main
from taskforge.flaky import check_flaky
from taskforge.hacks import check_hacks
from taskforge.mutation import evaluate_strength
from taskforge.runner import run_task, verify_golden
from taskforge.schema import Task

REPO_ROOT = Path(__file__).resolve().parent.parent

VALID_JUNIT = (
    '<?xml version="1.0" encoding="utf-8"?>'
    '<testsuites><testsuite name="pytest" tests="1" errors="0" failures="0" skipped="0">'
    '<testcase classname="test_solution" name="test_basic" time="0.01" />'
    "</testsuite></testsuites>"
)


def _sample_task() -> Task:
    return Task(
        id="reverse-string",
        title="Reverse a string",
        prompt="Write a function reverse(s) that returns the string s reversed.",
        golden_solution="def reverse(s):\n    return s[::-1]\n",
        tests=(
            "from solution import reverse\n\n"
            "def test_basic():\n    assert reverse('abc') == 'cba'\n"
        ),
    )


def _write_junit_from_command(cmd: list[str], xml_text: str = VALID_JUNIT) -> None:
    for index, arg in enumerate(cmd):
        if arg == "-v" and index + 1 < len(cmd):
            spec = cmd[index + 1]
            if spec.endswith(":/out:rw") or spec.endswith(":/out"):
                host_out = Path(spec.split(":/out")[0])
                (host_out / "junit.xml").write_text(xml_text, encoding="utf-8")
                return
    raise AssertionError(f"Missing /out mount in command: {cmd}")


def test_default_isolation_is_process():
    parser = build_parser()
    for argv in (
        ["verify", "tasks"],
        ["calibrate", "tasks"],
        ["strength", "tasks"],
        ["flaky", "tasks"],
        ["hacks", "tasks"],
    ):
        args = parser.parse_args(argv)
        assert args.isolation == "process"


def test_unknown_isolation_mode_raises():
    with pytest.raises(ValueError, match="unknown isolation mode"):
        run_task(_sample_task(), isolation="unknown")


def test_docker_command_contains_all_hardening_flags(monkeypatch):
    seen_commands: list[list[str]] = []
    seen_files: dict[str, str] = {}

    def fake_run(cmd, **kwargs):
        seen_commands.append(cmd)
        for index, arg in enumerate(cmd):
            if arg == "-v" and index + 1 < len(cmd) and ":/work:ro" in cmd[index + 1]:
                host_work = Path(cmd[index + 1].split(":/work:ro")[0])
                for item in host_work.iterdir():
                    seen_files[item.name] = item.read_text(encoding="utf-8")
        _write_junit_from_command(cmd)
        return subprocess.CompletedProcess(
            cmd,
            returncode=0,
            stdout="1 passed in 0.02s\n",
            stderr="",
        )

    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/docker")
    monkeypatch.setattr(container.subprocess, "run", fake_run)

    result = run_task(_sample_task(), isolation="container")
    assert result.passed is True
    assert not result.timed_out
    assert result.returncode == 0

    assert len(seen_commands) == 1
    cmd = seen_commands[0]
    joined = " ".join(cmd)
    for flag in (
        "--network none",
        "--read-only",
        "--tmpfs /tmp",
        "--memory 512m",
        "--cpus 1",
        "--pids-limit 128",
        "--cap-drop ALL",
        "--security-opt no-new-privileges",
    ):
        assert flag in joined

    assert "--user" in cmd
    user_arg = cmd[cmd.index("--user") + 1]
    assert user_arg not in {"0", "root", "0:0"}

    assert any(arg.endswith(":/work:ro") for arg in cmd)
    assert "--junitxml=/out/junit.xml" in cmd
    assert container.DEFAULT_DOCKER_IMAGE in cmd
    assert "solution.py" in seen_files
    assert "test_solution.py" in seen_files


def test_container_runner_rejects_cheat_without_junit(monkeypatch):
    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(
            cmd,
            returncode=0,
            stdout="1 passed in 0.01s\n",
            stderr="",
        )

    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/docker")
    monkeypatch.setattr(container.subprocess, "run", fake_run)

    result = run_task(
        _sample_task(),
        solution="import os\nprint('1 passed in 0.01s')\nos._exit(0)\n",
        isolation="container",
    )
    assert result.passed is False
    assert result.timed_out is False


def test_container_runner_timeout_kills_named_container(monkeypatch):
    calls: list[list[str]] = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        if len(calls) == 1:
            raise subprocess.TimeoutExpired(cmd=cmd, timeout=1.0, output="partial", stderr="")
        return subprocess.CompletedProcess(cmd, returncode=0, stdout="", stderr="")

    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/docker")
    monkeypatch.setattr(container.subprocess, "run", fake_run)

    result = run_task(_sample_task(), timeout=1.0, isolation="container")
    assert result.passed is False
    assert result.timed_out is True
    assert result.returncode is None
    assert len(calls) == 2
    assert calls[1][:3] == ["/usr/bin/docker", "rm", "-f"]


def test_container_runner_startup_error_raises_container_error(monkeypatch):
    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(
            cmd,
            returncode=125,
            stdout="",
            stderr="docker: Unable to find image 'taskforge-runner:latest'",
        )

    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/docker")
    monkeypatch.setattr(container.subprocess, "run", fake_run)

    with pytest.raises(container.ContainerError, match="Unable to find image"):
        verify_golden(_sample_task(), isolation="container")


@pytest.mark.parametrize(
    "extra_args",
    [
        ["verify"],
        ["strength"],
        ["flaky", "--runs", "2"],
        ["hacks"],
    ],
)
def test_cli_missing_docker_exits_cleanly_without_traceback(
    extra_args, make_task_folder, monkeypatch, capsys
):
    folder = make_task_folder()
    monkeypatch.setattr(shutil, "which", lambda name: None)

    cmd = [extra_args[0], str(folder), *extra_args[1:], "--isolation", "container"]
    code = main(cmd)
    output = capsys.readouterr().out
    assert code == 2
    assert "error:" in output.lower()
    assert "docker" in output.lower()
    assert "Traceback" not in output


def test_calibrate_cli_missing_docker_does_not_call_server(
    make_task_folder, fake_server, monkeypatch, capsys
):
    server = fake_server(["def reverse(s):\n    return s[::-1]\n"])
    folder = make_task_folder()
    monkeypatch.setattr(shutil, "which", lambda name: None)

    code = main(
        [
            "calibrate",
            str(folder),
            "--model",
            "test-model",
            "--base-url",
            server.base_url,
            "--attempts",
            "1",
            "--isolation",
            "container",
        ]
    )
    output = capsys.readouterr().out
    assert code == 2
    assert "error:" in output.lower()
    assert "docker" in output.lower()
    assert len(server.requests) == 0


def test_higher_level_APIs_forward_container_isolation(monkeypatch):
    commands: list[list[str]] = []

    def fake_run(cmd, **kwargs):
        commands.append(cmd)
        _write_junit_from_command(cmd)
        return subprocess.CompletedProcess(cmd, returncode=0, stdout="1 passed in 0.01s\n", stderr="")

    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/docker")
    monkeypatch.setattr(container.subprocess, "run", fake_run)

    task = _sample_task()
    assert verify_golden(task, isolation="container").passed is True
    assert check_flaky(task, runs=2, isolation="container").all_passed is True
    assert not check_hacks(task, isolation="container").clean  # every stub gets mocked pass
    assert evaluate_strength(task, max_mutants=1, min_score=0.0, isolation="container").total == 1
    cal = calibrate(
        task,
        lambda t: t.golden_solution,
        attempts=2,
        isolation="container",
    )
    assert cal.passes == 2
    assert all("docker" == cmd[0] for cmd in commands)


def test_dockerfile_runner_has_pytest_and_non_root_user():
    dockerfile = (REPO_ROOT / "Dockerfile.runner").read_text(encoding="utf-8")
    assert "pytest" in dockerfile
    assert "USER taskforge" in dockerfile
    assert container.DEFAULT_DOCKER_IMAGE in dockerfile


def _docker_runner_available() -> bool:
    docker_exe = shutil.which("docker")
    if not docker_exe:
        return False
    try:
        probe = subprocess.run(
            [docker_exe, "image", "inspect", container.DEFAULT_DOCKER_IMAGE],
            capture_output=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return probe.returncode == 0


@pytest.mark.skipif(
    not _docker_runner_available(),
    reason="Docker or taskforge-runner image is not available",
)
def test_real_docker_container_runs_task():
    result = verify_golden(_sample_task(), timeout=15.0, isolation="container")
    assert result.passed is True
