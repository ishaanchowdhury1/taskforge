"""Ask a language model to solve tasks.

Works with any server that speaks the OpenAI chat completions format:
Groq, OpenRouter, OpenAI, a local Ollama server and many others.
Only the Python standard library is used, so nothing extra is needed.

Free API plans have tight rate limits. When the API answers "too many
requests" and says how long to wait, the solver waits exactly that long
and tries again. If the wait is very long (for example a daily limit), it
stops with a clear message instead of hanging.

Reasoning models think before they answer. On a hard task they can use up
their whole budget thinking and send back an empty reply. The solver limits
the answer length, can ask the model to think less, and asks again when a
reply is empty.

Warning: calibration runs code written by a model. The runner is not a
secure sandbox yet, so run it on a throwaway machine (for example
GitHub Actions), not on a computer with private files.
"""

import json
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping

from taskforge.schema import Task

DEFAULT_BASE_URL = "https://api.groq.com/openai/v1"
RETRY_STATUS_CODES = {429, 500, 502, 503, 504}
USER_AGENT = "taskforge/0.2.1"

SYSTEM_PROMPT = (
    "You are an expert Python programmer. Reply with the complete contents of "
    "solution.py inside a single ```python code block. "
    "Do not add explanations or example usage."
)

FENCE = re.compile(r"```[a-zA-Z0-9_+-]*[ \t]*\n(.*?)```", re.DOTALL)
RETRY_HINT = re.compile(r"try again in ([0-9hms.]+)", re.IGNORECASE)
WAIT_UNIT = re.compile(r"(\d+(?:\.\d+)?)(ms|h|m|s)")
WAIT_FACTORS = {"ms": 0.001, "s": 1.0, "m": 60.0, "h": 3600.0}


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


def parse_wait_hint(headers: Mapping[str, str] | None, text: str) -> float | None:
    """Seconds the API asks us to wait, or None if it does not say.

    Looks at a Retry-After header first, then at text like
    "Please try again in 5.03s" (also understands 250ms, 1m27.2s and 2h3m).
    """
    if headers is not None:
        value = headers.get("Retry-After")
        if value:
            try:
                return max(0.0, float(value))
            except ValueError:
                pass
    match = RETRY_HINT.search(text)
    if not match:
        return None
    parts = WAIT_UNIT.findall(match.group(1))
    if not parts:
        return None
    return sum(float(number) * WAIT_FACTORS[unit] for number, unit in parts)


class OpenAICompatibleSolver:
    """A solver that asks a chat model. Call it with a Task to get solution code."""

    def __init__(
        self,
        model: str,
        base_url: str = DEFAULT_BASE_URL,
        api_key: str | None = None,
        temperature: float = 0.8,
        max_tokens: int = 3000,
        reasoning_effort: str | None = None,
        empty_retries: int = 2,
        request_timeout: float = 120.0,
        max_retries: int = 8,
        retry_delay: float = 2.0,
        max_wait: float = 120.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.model = model
        self.base_url = base_url
        self.api_key = api_key
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.reasoning_effort = reasoning_effort
        self.empty_retries = empty_retries
        self.request_timeout = request_timeout
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self.max_wait = max_wait
        self._sleep = sleep

    def chat(self, messages: list[dict[str, str]]) -> str:
        """Send chat messages and return the raw text response."""
        return self._chat(messages)

    def __call__(self, task: Task) -> str:
        messages = build_messages(task)
        reply = ""
        # Reasoning models sometimes spend their whole budget thinking and send
        # back no answer at all. Ask again a few times before giving up.
        for _ in range(self.empty_retries + 1):
            reply = self._chat(messages)
            if reply.strip():
                break
        return extract_code(reply)

    def _chat(self, messages: list[dict[str, str]]) -> str:
        url = self.base_url.rstrip("/") + "/chat/completions"
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        if self.reasoning_effort:
            payload["reasoning_effort"] = self.reasoning_effort
        data = json.dumps(payload).encode("utf-8")
        headers = {"Content-Type": "application/json", "User-Agent": USER_AGENT}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        last_error = "unknown error"
        for attempt in range(self.max_retries + 1):
            request = urllib.request.Request(url, data=data, headers=headers, method="POST")
            delay = self.retry_delay * 2**attempt
            try:
                with urllib.request.urlopen(request, timeout=self.request_timeout) as response:
                    raw = response.read().decode("utf-8")
                return self._read_reply(raw)
            except urllib.error.HTTPError as error:
                body = error.read().decode("utf-8", errors="replace")
                last_error = f"HTTP {error.code}: {body[:300]}"
                if error.code not in RETRY_STATUS_CODES:
                    raise ModelError(last_error) from error
                hint = parse_wait_hint(error.headers, body)
                if hint is not None:
                    if hint > self.max_wait:
                        raise ModelError(
                            f"the API asks us to wait {hint:.0f}s, more than the allowed "
                            f"{self.max_wait:.0f}s (daily limit reached?). {last_error}"
                        ) from error
                    delay = hint + 1.0
            except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
                last_error = f"could not reach {url}: {error}"

            if attempt < self.max_retries:
                self._sleep(delay)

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
