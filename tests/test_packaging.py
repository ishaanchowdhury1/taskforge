from pathlib import Path

import taskforge

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_package_version_and_metadata():
    assert taskforge.__version__ == "0.2.2"

    pyproject = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'version = "0.2.2"' in pyproject
    assert "classifiers = [" in pyproject
    assert "[project.urls]" in pyproject
    assert 'file = "README.md"' in pyproject


def test_community_and_security_docs_exist():
    contributing = (REPO_ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    assert "taskforge verify tasks" in contributing
    assert "prompt.md" in contributing

    security = (REPO_ROOT / "SECURITY.md").read_text(encoding="utf-8")
    lower_sec = security.lower()
    assert "not a security sandbox" in lower_sec
    assert "fake a pass" in lower_sec
    assert "only stops simple cheats" in lower_sec
    assert "real" in lower_sec and "sandbox is planned" in lower_sec

    changelog = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "[0.2.2]" in changelog

    template = (REPO_ROOT / ".github" / "ISSUE_TEMPLATE" / "new-task-proposal.md").read_text(
        encoding="utf-8"
    )
    assert "New task proposal" in template

    card = (REPO_ROOT / "docs" / "dataset-card.md").read_text(encoding="utf-8")
    assert "license: mit" in card
    assert "golden_solution" in card
