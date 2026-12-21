# Security Policy

## Honest Limits of the Current Runner

**TaskForge's Python runner (`taskforge.runner.run_task`) is NOT a security sandbox.**

- Solutions (including LLM-generated code during `calibrate`, `author`, and GRPO training) run directly inside a local Python subprocess with the same filesystem and OS permissions as the user running TaskForge.
- The runner strips environment variables whose names start with `TASKFORGE_` or contain `KEY`, `TOKEN`, `SECRET`, or `PASSWORD`, and sets a process timeout, **but this does not isolate the filesystem, network, or host processes**.
- **Pass-verification limits:** `run_task` checks pytest's summary line and a JUnit XML file written next to the working folder so simple cheats like `raise SystemExit(0)` or `os._exit(0)` do not pass. However, a deliberately malicious solution could still fake a pass (for example by writing its own results file next to the working folder before exiting), because the pass check only stops simple cheats.
- A real sandbox is planned for a future release (for example using Rust/seccomp/container isolation).

## Safe Deployment Guidelines

- **Container isolation (optional):** `verify`, `calibrate`, `strength`, `flaky`, and `hacks` accept `--isolation container` (default: `process`). This runs each pytest invocation inside a Docker container (`taskforge-runner` by default) with `--network none`, `--read-only`, `--tmpfs /tmp`, `--memory 512m`, `--cpus 1`, `--pids-limit 128`, `--cap-drop ALL`, `--security-opt no-new-privileges`, a non-root user, and task files mounted read-only. Build the default runner image with:
  ```bash
  docker build -f Dockerfile.runner -t taskforge-runner .
  ```
  Container isolation is much stronger than the default `process` runner, but it is not a security audit or a full sandbox — a real sandbox (for example in Rust with seccomp/microVM isolation) remains planned.
- **Calibration & RL training:** Only run `taskforge calibrate`, `taskforge author`, or `training/grpo_train.py` with `--isolation container` or on a throwaway machine / ephemeral CI runner (such as the repository's GitHub Actions `calibrate` workflow) with no private files.
- **FastAPI verification service (`taskforge.api`):** Never expose the HTTP service directly on a host with secrets or network access. Run the provided `Dockerfile` (non-root user `taskforge`) with strict container isolation:
  ```bash
  docker run --rm --network=none --read-only --tmpfs /tmp:rw,noexec,nosuid,size=64m -p 127.0.0.1:8000:8000 taskforge-api
  ```
- **API keys:** Never commit `TASKFORGE_API_KEY` or other credentials. Pass keys only via environment variables or GitHub repository secrets.

## Reporting a Vulnerability

Please report security issues privately by opening a security advisory on GitHub or contacting the repository maintainer rather than posting exploit details in a public issue.
