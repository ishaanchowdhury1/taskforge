"""FastAPI HTTP service for verifying tasks and scoring test strength.

Security warning:
    ``taskforge.runner.run_task`` executes untrusted Python code without an
    OS-level sandbox. Any public deployment of this service MUST run inside an
    isolated container with no network access (``--network=none``), no secret
    environment variables, and a read-only root filesystem (with only ``/tmp``
    writable). This service never makes any LLM or model API calls.
"""

import json
from typing import Any

from taskforge.mutation import evaluate_strength
from taskforge.runner import DEFAULT_TIMEOUT, verify_golden
from taskforge.schema import Task

MAX_BODY_BYTES = 200 * 1024  # 200 KB


class _MaxBodySizeMiddleware:
    """ASGI middleware that rejects HTTP request bodies larger than MAX_BODY_BYTES."""

    def __init__(self, app: Any, max_bytes: int = MAX_BODY_BYTES) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        for key, value in scope.get("headers", ()):
            if key.lower() == b"content-length":
                try:
                    if int(value.decode("ascii")) > self.max_bytes:
                        await self._send_too_large(send)
                        return
                except ValueError:
                    pass

        chunks: list[dict[str, Any]] = []
        total = 0
        more_body = True
        while more_body:
            message = await receive()
            if message["type"] != "http.request":
                chunks.append(message)
                break
            body = message.get("body", b"")
            total += len(body)
            if total > self.max_bytes:
                await self._send_too_large(send)
                return
            chunks.append(message)
            more_body = message.get("more_body", False)

        index = 0

        async def replay_receive() -> dict[str, Any]:
            nonlocal index
            if index < len(chunks):
                msg = chunks[index]
                index += 1
                return msg
            return {"type": "http.disconnect"}

        await self.app(scope, replay_receive, send)

    async def _send_too_large(self, send: Any) -> None:
        payload = json.dumps(
            {"detail": f"request body exceeds {self.max_bytes // 1024} KB limit"}
        ).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(payload)).encode("ascii")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": payload})


def create_app() -> Any:
    """Create and configure the FastAPI application (imports FastAPI lazily)."""
    from fastapi import FastAPI, HTTPException, Query

    app = FastAPI(
        title="TaskForge API",
        version="0.2.2",
        description=(
            "Verify TaskForge tasks and measure test strength. "
            "Must only be deployed in an isolated container with no network access and no secrets."
        ),
    )
    app.add_middleware(_MaxBodySizeMiddleware, max_bytes=MAX_BODY_BYTES)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/verify")
    def verify_endpoint(
        task: Task,
        timeout: float = Query(default=DEFAULT_TIMEOUT, gt=0.0, le=60.0),
    ) -> dict[str, Any]:
        result = verify_golden(task, timeout=timeout)
        return {
            "task_id": task.id,
            "passed": result.passed,
            "timed_out": result.timed_out,
            "returncode": result.returncode,
            "duration": result.duration,
            "stdout": result.stdout,
            "stderr": result.stderr,
        }

    @app.post("/strength")
    def strength_endpoint(
        task: Task,
        max_mutants: int = Query(default=40, ge=1, le=200),
        seed: int = Query(default=0),
        min_score: float = Query(default=0.8, ge=0.0, le=1.0),
        timeout: float = Query(default=DEFAULT_TIMEOUT, gt=0.0, le=60.0),
    ) -> dict[str, Any]:
        try:
            result = evaluate_strength(
                task,
                max_mutants=max_mutants,
                seed=seed,
                min_score=min_score,
                timeout=timeout,
            )
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        return {
            "task_id": result.task_id,
            "total": result.total,
            "killed": result.killed,
            "score": result.score,
            "strong": result.strong,
            "possible_mutants": result.possible_mutants,
            "survivors": [
                {
                    "index": m.index,
                    "lineno": m.lineno,
                    "description": m.description,
                }
                for m in result.survivors
            ],
        }

    return app


def __getattr__(name: str) -> Any:
    if name == "app":
        return create_app()
    raise AttributeError(name)
