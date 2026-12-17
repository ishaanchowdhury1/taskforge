"""Task format for TaskForge.

A task has three main parts:
- prompt: what the model is asked to do
- golden_solution: a known-correct solution (saved as solution.py when run)
- tests: pytest code that decides pass or fail (saved as test_solution.py,
  and it imports the solution with: from solution import ...)
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Task(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{2,63}$")
    title: str = Field(min_length=3, max_length=120)
    prompt: str = Field(min_length=20)
    golden_solution: str = Field(min_length=1)
    tests: str = Field(min_length=1)
    language: Literal["python"] = "python"
    tags: list[str] = Field(default_factory=list)
    solve_rate: float | None = Field(default=None, ge=0.0, le=1.0)

    @field_validator("prompt", "golden_solution", "tests")
    @classmethod
    def must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be blank")
        return value

    @field_validator("tests")
    @classmethod
    def tests_must_have_a_test_function(cls, value: str) -> str:
        if "def test_" not in value:
            raise ValueError("tests must contain at least one 'def test_' function")
        return value
