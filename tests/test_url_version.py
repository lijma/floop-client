import json
from unittest.mock import patch

from click.testing import CliRunner
import pytest

from floop.cli import main
from floop.project import create_project, create_version, FloopProjectError, list_versions
from floop.review import publish_url_review, ReviewError


def test_url_version_creation_and_upload(tmp_path, monkeypatch):
    runner = CliRunner()
    root = ["--project-dir", str(tmp_path)]
    create_project(tmp_path, "demo", server_project="prj_demo")
    monkeypatch.setenv("FLOOP_API_KEY", "test-token")
    result = runner.invoke(main, ["versions", "create", "v2", "--project", "demo", "--url", "https://example.com/app", *root])
    assert result.exit_code == 0, result.output
    assert "review upload" in result.output
    versions = list_versions(tmp_path, "demo")
    assert versions[0].to_dict()["sourceUrl"] == "https://example.com/app"
    assert versions[0].entrypoint == ""
    assert json.loads((versions[0].path / "floop.version.json").read_text())["sourceType"] == "url"
    with patch("floop.cli.publish_url_review", return_value={"versionId": "ver_demo", "previewUrl": "https://floop.test/p/ver_demo", "shareUrl": "/s/legacy"}) as publish:
        result = runner.invoke(main, ["review", "upload", "--project", "demo", "--version", "v2", "--json-output", *root])
        assert result.exit_code == 0, result.output
        payload = json.loads(result.output)
        assert payload["previewUrl"].endswith("/p/ver_demo")
        assert "shareUrl" not in payload
        assert "shareUrl" not in json.loads((versions[0].path / "floop.upload.json").read_text())["result"]
        assert publish.call_args.kwargs["source_url"] == "https://example.com/app"
    result = runner.invoke(main, ["versions", "create", "v3", "--project", "demo", "--url", "https://example.com", "--entrypoint", "index.html", *root])
    assert result.exit_code == 1


@pytest.mark.parametrize("url", ["http://example.com", "https://", "https://name@example.com", "https://:password@example.com", "https://example.com/a b", "https://"+"a"*2048, "https://[broken", "https://example.com:bad"])
def test_invalid_url(tmp_path, url):
    create_project(tmp_path, "demo")
    with pytest.raises(FloopProjectError, match="HTTPS"):
        create_version(tmp_path, "demo", "v2", source_url=url)
    assert list_versions(tmp_path,"demo") == []


def test_publish_url_request():
    args = dict(server_url="https://floop.test",project_key="prj",api_key="key",source_url="https://example.com",version_label="v2")
    with patch("floop.review._request_json", return_value={"previewUrl":"/p/ver","shareUrl":"/s/project-link"}) as request:
        result = publish_url_review(**args)
        assert result["previewUrl"] == "https://floop.test/p/ver"
        assert "shareUrl" not in result
        assert request.call_args.kwargs["payload"] == {"sourceUrl":"https://example.com","versionLabel":"v2"}
        request.return_value = {}
        with pytest.raises(ReviewError,match="previewUrl"):
            publish_url_review(**args)
