"""Ask a language model to solve tasks.

Works with any server that speaks the OpenAI chat completions format:
Groq, OpenRouter, OpenAI, a local Ollama server and many others.
Only the Python standard library is used, so nothing extra is needed.

Warning: calibration runs code written by a model. The runner is not a
secure sandbox yet, so run it on a throwaway machine (for example
GitHub Actions), not on a computer with private files.
"""

import json
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable

from taskforge.schema import Task

DEFAULT_BASE_URL = "https://api.groq.com/openai/v1"
RETRY_STATUS_CODES = {429, 500, 502, 503, 504}
USER_AGENT = "taskforge/0.0.1"

SYSTEM_PROMPT = (
    "You are an expert Python programmer. Reply with the complete contents of "
    "solution.py inside a single ```python code block. "
    "Do not add explanations or example usage."
)

FENCE = re.compile(r"```[a-zA-Z0-9_+-]*[ \t]*\n(.*?)```", re.DOTALL)


class ModelError(RuntimeError):
    """Raised when the model API cannot be reached or gives a bad answer."""


def build_messages(task: Task) -> list[dict[str, str]]:
    """Build the chat messages that ask the model to solve a task."""
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                f"{task.prompt}\n\n"
                "Your code will be saved as solution.py and tested with pytest."
            ),
        },
    ]


def extract_code(reply: str) -> str:
    """Take the code out of a model reply.

    Uses the first fenced code block if there is one, otherwise the whole reply.
    """
    match = FENCE.search(reply)
    if match:
        return match.group(1).strip() + "\n"
    return reply.strip() + "\n"


class OpenAICompatibleSolver:
    """A solver that asks a chat model. Call it with a Task to get solution code."""

    def __init__(
        self,
        model: str,
        base_url: str = DEFAULT_BASE_URL,
        api_key: str | None = None,
        temperature: float = 0.8,
        request_timeout: float = 60.0,
        max_retries: int = 3,
        retry_delay: float = 2.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.model = model
        self.base_url = base_url
        self.api_key = api_key
        self.temperature = temperature
        self.request_timeout = request_timeout
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self._sleep = sleep

    def __call__(self, task: Task) -> str:
        reply = self._chat(build_messages(task))
        return extract_code(reply)

    def _chat(self, messages: list[dict[str, str]]) -> str:
        url = self.base_url.rstrip("/") + "/chat/completions"
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
        }
        data = json.dumps(payload).encode("utf-8")
        headers = {"Content-Type": "application/json", "User-Agent": USER_AGENT}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        last_error = "unknown error"
        for attempt in range(self.max_retries + 1):
            request = urllib.request.Request(url, data=data, headers=headers, method="POST")
            try:
                with urllib.request.urlopen(request, timeout=self.request_timeout) as response:
                    raw = response.read().decode("utf-8")
                return self._read_reply(raw)
            except urllib.error.HTTPError as error:
                detail = error.read().decode("utf-8", errors="replace")[:300]
                last_error = f"HTTP {error.code}: {detail}"
                if error.code not in RETRY_STATUS_CODES:
                    raise ModelError(last_error) from error
            except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
                last_error = f"could not reach {url}: {error}"

            if attempt < self.max_retries:
                self._sleep(self.retry_delay * 2**attempt)

        raise ModelError(f"giving up after {self.max_retries + 1} attempts ({last_error})")

    @staticmethod
    def _read_reply(raw: str) -> str:
        try:
            body = json.loads(raw)
        except json.JSONDecodeError as error:
            raise ModelError("the model API did not return valid JSON") from error
        try:
            content = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as error:
            raise ModelError("unexpected response format from the model API") from error
        if not isinstance(content, str):
            raise ModelError("the model API returned no text")
        return content
