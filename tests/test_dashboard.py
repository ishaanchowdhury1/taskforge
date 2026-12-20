import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_sample_calibration_json_is_clearly_marked_sample():
    sample_path = REPO_ROOT / "docs" / "sample-calibration.json"
    data = json.loads(sample_path.read_text(encoding="utf-8"))

    assert data["sample_data"] is True
    assert "sample" in data["note"].lower()
    assert data["target_band"] == [0.1, 0.3]
    assert len(data["results"]) >= 3
    assert any(item["confident"] is False for item in data["results"])
    assert any(item["failed_tests"] for item in data["results"])


def test_dashboard_html_has_inline_js_and_required_features():
    html = (REPO_ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    assert "<script>" in html
    assert "<script src=" not in html
    assert "sample-calibration.json" in html
    assert "not sure yet" in html
    assert "failed_tests" in html
    assert "target-band" in html


def test_pages_workflow_publishes_docs():
    workflow = (REPO_ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
    assert "upload-pages-artifact" in workflow
    assert "deploy-pages" in workflow
    assert "path: docs" in workflow
