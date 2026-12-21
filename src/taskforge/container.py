"""Optional Docker container isolation for running task tests.

Uses only the Python standard library to launch pytest inside a locked-down
Docker container (--network none, --read-only, --tmpfs /tmp, resource limits,
dropped capabilities, no-new-privileges, non-root user, and read-only task
mount). Container isolation is much stronger than the default process runner,
but it has not undergone a formal security audit and is not a full sandbox.
"""

from collections.abc import Mapping, Sequence
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import uuid

from taskforge.schema import Task

DEFAULT_ISOLATION = "process"
ISOLATION_MODES = ("process", "container")
DEFAULT_DOCKER_IMAGE = "taskforge-runner"
CONTAINER_USER = "10001:10001"


class ContainerError(RuntimeError):
    """Raised when container isolation cannot run (for example missing Docker)."""


def ensure_docker_available() -> str:
    """Return the path to the docker executable or raise ContainerError."""
    docker_path = shutil.which("docker")
    if not docker_path:
        raise ContainerError(
            "Docker is not installed or 'docker' is not on PATH. "
            "Install Docker and build the runner image with: "
            f"docker build -f Dockerfile.runner -t {DEFAULT_DOCKER_IMAGE} ."
        )
    return docker_path


def build_docker_command(
    *,
    work_dir: Path,
    out_dir: Path,
    image: str = DEFAULT_DOCKER_IMAGE,
    user: str = CONTAINER_USER,
    container_name: str | None = None,
    extra_pytest_args: Sequence[str] | None = None,
) -> list[str]:
    """Build the hardened `docker run` command that executes pytest on /work."""
    command = ["docker", "run", "--rm"]
    if container_name:
        command.extend(["--name", container_name])
    command.extend(
        [
            "--network",
            "none",
            "--read-only",
            "--tmpfs",
            "/tmp",
            "--memory",
            "512m",
            "--cpus",
            "1",
            "--pids-limit",
            "128",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--user",
            user,
            "-v",
            f"{work_dir}:/work:ro",
            "-v",
            f"{out_dir}:/out:rw",
            "-w",
            "/work",
            "-e",
            "PYTHONDONTWRITEBYTECODE=1",
            "-e",
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1",
            "-e",
            "HOME=/tmp",
            image,
            "python",
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            "--junitxml=/out/junit.xml",
            *(extra_pytest_args or ()),
            "test_solution.py",
        ]
    )
    return command


def run_task_in_container(
    task: Task,
    solution: str | None = None,
    timeout: float = 10.0,
    extra_files: Mapping[str, str] | None = None,
    extra_pytest_args: Sequence[str] | None = None,
    image: str = DEFAULT_DOCKER_IMAGE,
) -> "RunResult":  # noqa: F821
    """Run a task's tests against a solution inside an isolated Docker container."""
    from taskforge.runner import RunResult, _pytest_reported_pass, _to_text

    docker_path = ensure_docker_available()
    code = task.golden_solution if solution is None else solution

    with tempfile.TemporaryDirectory(prefix="taskforge-container-") as rootdir:
        root = Path(rootdir)
        work_dir = root / "work"
        out_dir = root / "out"
        work_dir.mkdir()
        out_dir.mkdir()
        os.chmod(work_dir, 0o755)
        os.chmod(out_dir, 0o777)

        junit_path = out_dir / "junit.xml"
        files_to_write: dict[str, str] = {
            "solution.py": code,
            "test_solution.py": task.tests,
        }
        if extra_files:
            files_to_write.update(extra_files)
        for filename, content in files_to_write.items():
            target = work_dir / filename
            target.write_text(content, encoding="utf-8")
            os.chmod(target, 0o644)

        container_name = f"taskforge-{uuid.uuid4().hex[:12]}"
        command = build_docker_command(
            work_dir=work_dir,
            out_dir=out_dir,
            image=image,
            container_name=container_name,
            extra_pytest_args=extra_pytest_args,
        )

        start = time.monotonic()
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=timeout,
                stdin=subprocess.DEVNULL,
            )
        except FileNotFoundError as error:
            raise ContainerError(
                "Docker executable was not found while starting container isolation."
            ) from error
        except subprocess.TimeoutExpired as error:
            try:
                subprocess.run(
                    [docker_path, "rm", "-f", container_name],
                    capture_output=True,
                    timeout=5,
                )
            except (OSError, subprocess.SubprocessError):
                pass
            return RunResult(
                passed=False,
                timed_out=True,
                returncode=None,
                stdout=_to_text(error.stdout),
                stderr=_to_text(error.stderr),
                duration=time.monotonic() - start,
            )

        stdout = _to_text(completed.stdout)
        stderr = _to_text(completed.stderr)
        if completed.returncode in (125, 126, 127) and not junit_path.is_file():
            detail = stderr.strip() or stdout.strip() or f"exit code {completed.returncode}"
            raise ContainerError(f"Docker container failed to start: {detail}")

        passed = completed.returncode == 0 and _pytest_reported_pass(stdout, junit_path)
        return RunResult(
            passed=passed,
            timed_out=False,
            returncode=completed.returncode,
            stdout=stdout,
            stderr=stderr,
            duration=time.monotonic() - start,
        )
