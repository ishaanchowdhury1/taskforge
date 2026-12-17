import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

GOOD_SOLUTION = "def reverse(s):\n    return s[::-1]\n"

TESTS = (
    "from solution import reverse\n\n\n"
    "def test_basic():\n    assert reverse('abc') == 'cba'\n"
)


@pytest.fixture
def make_task_folder(tmp_path):
    """Create a task folder inside a temporary directory and return its path."""

    def make(
        name="reverse-string",
        solution=GOOD_SOLUTION,
        title="Reverse a string",
        skip=(),
    ):
        folder = tmp_path / name
        folder.mkdir()
        files = {
            "task.json": json.dumps({"title": title, "tags": ["strings"]}),
            "prompt.md": "Write a function reverse(s) that returns the string s reversed.\n",
            "solution.py": solution,
            "test_solution.py": TESTS,
        }
        for filename, content in files.items():
            if filename not in skip:
                (folder / filename).write_text(content, encoding="utf-8")
        return folder

    return make


class FakeServer:
    """A tiny local server that pretends to be a chat completions API.

    Give it a list of answers. A plain string becomes a normal reply with that
    text. A (status, dict) pair is sent as it is, for example (429, {}).
    """

    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []
        self.closed = False
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", 0))
                owner.requests.append(
                    {
                        "path": self.path,
                        "authorization": self.headers.get("Authorization"),
                        "user_agent": self.headers.get("User-Agent"),
                        "body": json.loads(self.rfile.read(length)),
                    }
                )
                if owner.responses:
                    item = owner.responses.pop(0)
                else:
                    item = (500, {"error": "no more responses"})
                if isinstance(item, str):
                    item = (200, {"choices": [{"message": {"content": item}}]})
                status, payload = item
                data = json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.httpd = HTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    @property
    def base_url(self):
        return f"http://127.0.0.1:{self.httpd.server_port}"

    def close(self):
        if not self.closed:
            self.closed = True
            self.httpd.shutdown()
            self.httpd.server_close()


@pytest.fixture
def fake_server():
    """Start fake model servers. They are shut down after the test."""
    servers = []

    def start(responses):
        server = FakeServer(responses)
        servers.append(server)
        return server

    yield start

    for server in servers:
        server.close()
