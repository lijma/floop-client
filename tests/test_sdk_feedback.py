"""Feedback SDK owner API and normal CLI command coverage."""
from io import BytesIO
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from click.testing import CliRunner
import pytest

from floop.cli import main
from floop.review import ReviewError, download_sdk_feedback_attachment, sdk_feedback_request, update_sdk_feedback_status


def test_sdk_feedback_query():
    with patch("floop.review._request_json", return_value={"items": []}) as request:
        assert sdk_feedback_request(server_url="https://floop.test", project_key="p /", version_id="v", api_key="key") == {"items": []}
        assert request.call_args.kwargs["path"] == "/api/v1/me/projects/p%20%2F/versions/v/feedback"
        assert request.call_args.kwargs["method"] == "GET"
        sdk_feedback_request(server_url="https://floop.test", project_key="p", version_id="v", api_key="key", issue_key=True)
        assert request.call_args.kwargs["method"] == "POST"
        assert request.call_args.kwargs["payload"] == {}


def test_download_feedback():
    args = dict(server_url="https://floop.test", project_key="p", version_id="v", api_key="key",
                feedback_id="f", attachment_id="image")
    with patch("floop.review._credential_opener") as opener:
        opener.return_value.return_value = BytesIO(b"image")
        assert download_sdk_feedback_attachment(**args) == b"image"
        req = opener.return_value.call_args.args[0]
        assert req.full_url.endswith("/feedback?feedbackId=f&attachmentId=image")
        opener.return_value.side_effect = HTTPError("", 404, "missing", {}, BytesIO())
        with pytest.raises(ReviewError, match="404"):
            download_sdk_feedback_attachment(**args)
        opener.return_value.side_effect = URLError("unavailable")
        with pytest.raises(ReviewError, match="unavailable"):
            download_sdk_feedback_attachment(**args)


def test_cli_feedback_commands(tmp_path):
    runner = CliRunner()
    settings = ("https://floop.test", "project", "key")
    with patch("floop.cli._resolve_review_settings", return_value=settings), \
         patch("floop.cli.sdk_feedback_request", return_value={"feedbackKey": "submit-key", "items": []}) as request, \
         patch("floop.cli.download_sdk_feedback_attachment", return_value=b"image"):
        common = ["--project", "demo", "--version-id", "v", "--project-dir", str(tmp_path)]
        result = runner.invoke(main, ["feedback", "key", *common])
        assert result.exit_code == 0 and result.output.strip() == "submit-key"
        assert request.call_args.kwargs["issue_key"]
        result = runner.invoke(main, ["feedback", "list", *common])
        assert result.exit_code == 0 and '"items"' in result.output
        output = tmp_path / "image.png"
        download = ["feedback", "download", *common, "--feedback-id", "f", "--attachment-id", "a", "--output", str(output)]
        assert runner.invoke(main, download).exit_code == 0
        assert output.read_bytes() == b"image"
        with patch("floop.cli.download_sdk_feedback_attachment", return_value=b"png") as fetch:
            result = runner.invoke(main, ["comments", "download", *common, "--id", "sdk:f",
                                          "--attachment-id", "a", "--output", str(tmp_path / "test.png")])
            assert result.exit_code == 0
            assert fetch.call_args.kwargs["feedback_id"] == "f"
        assert runner.invoke(main, download).exit_code == 1
        request.side_effect = ReviewError("failure")
        assert runner.invoke(main, ["feedback", "key", *common]).exit_code == 1
        assert runner.invoke(main, ["feedback", "list", *common]).exit_code == 1
    with patch("floop.cli._resolve_review_settings", side_effect=ReviewError("not configured")):
        assert runner.invoke(main, download).exit_code == 1


def test_sdk_feedback_status():
    with patch("floop.review._request_json", return_value={"status": "resolved"}) as request:
        assert update_sdk_feedback_status(server_url="https://floop.test", project_key="p", version_id="v",
                                          api_key="key", feedback_id="f", status="resolved") == {"status": "resolved"}
        assert request.call_args.kwargs["method"] == "PATCH"
    runner = CliRunner()
    settings = ("https://floop.test", "project", "key")
    args = ["feedback", "resolve", "f", "--project", "demo", "--version-id", "v"]
    with patch("floop.cli._resolve_review_settings", return_value=settings),          patch("floop.cli.update_sdk_feedback_status", return_value={"status":"resolved"}) as resolve:
        assert runner.invoke(main, args).exit_code == 0
        assert resolve.call_args.kwargs["status"] == "resolved"
        resolve.side_effect = ReviewError("failure")
        assert runner.invoke(main, args).exit_code == 1


def test_ui_and_sdk_reports_can_share_a_version_and_keep_independent_status(tmp_path):
    import json
    from urllib.error import HTTPError
    from floop.project import FloopProjectError

    runner = CliRunner()
    common = ["--project", "demo", "--version-id", "v", "--project-dir", str(tmp_path)]
    base = "/api/v1/me/projects/p/versions/v/"
    ui = {"id": "c1", "status": "open", "anchor": {"x": 0.25, "y": 0.5}}
    sdk = {"feedbackId": "f1", "status": "open", "selection": {"element": "gate"}}

    def request(*, path, method, payload=None, **kwargs):
        if method == "GET":
            return {"items": {base + "comments": [ui], base + "feedback": [sdk]}[path.partition("?")[0]]}
        assert method == "PATCH"
        if path == base + "comments/c1/status":
            assert payload == {"status": "resolved"}
            ui.update(payload)
            return ui
        if path == base + "comments/sdk%3Af1/status":
            raise ReviewError("old server") from HTTPError(path, 404, "missing", {}, None)
        assert path == base + "feedback"
        assert payload == {"feedbackId": "f1", "status": "in_review"}
        sdk["status"] = payload["status"]
        return sdk

    def run(*args):
        result = runner.invoke(main, [*args, *common])
        assert result.exit_code == 0, result.output
        return json.loads(result.output)

    with patch("floop.cli._resolve_review_settings", return_value=("https://floop.test", "p", "key")), \
         patch("floop.cli.resolve_project_id", return_value="demo"), \
         patch("floop.cli.resolve_version_id", side_effect=FloopProjectError("remote only")), \
         patch("floop.review._request_json", side_effect=request):
        common_fields = dict(body="", createdAt=None, attachments=[], exception=None, context={}, parentId=None)
        normalized_ui = dict(ui, source="ui", type="comment", **common_fields)
        assert run("comments", "--json-output") == {"comments": [
            normalized_ui, dict(sdk, id="sdk:f1", source="sdk", type="feedback", anchor=sdk["selection"], **common_fields)]}
        assert run("comments", "list", "--source", "ui", "--json-output")["comments"] == [normalized_ui]
        assert run("comments", "--source", "sdk", "--json-output")["comments"][0]["id"] == "sdk:f1"
        assert run("feedback", "list") == {"items": [sdk]}
        run("comments", "resolve", "c1", "--json-output")
        assert run("feedback", "list")["items"][0]["status"] == "open"
        assert run("comments", "resolve", "sdk:f1", "--status", "in_review", "--json-output")["comment"]["id"] == "sdk:f1"
        assert run("comments", "--json-output")["comments"][0]["status"] == "resolved"
        assert run("feedback", "list")["items"][0]["status"] == "in_review"


def test_unified_comments_partial_results(tmp_path):
    import json
    runner = CliRunner()
    common = ["--server-project", "p", "--version-id", "v", "--project-dir", str(tmp_path)]
    with patch("floop.cli._resolve_review_settings", return_value=("https://floop.test", "p", "key")), \
         patch("floop.cli.get_review_comments", return_value=[{"id": "c1"}]) as ui, \
         patch("floop.cli.sdk_feedback_request", side_effect=ReviewError("404")) as sdk:
        def invoke(*args):
            return runner.invoke(main, ["comments", *args, *common])
        result = json.loads(invoke("--json-output").output)
        assert result["comments"][0]["id"] == "c1"
        assert result["warnings"] == {"sdk": "404"}
        ui.return_value = []
        assert "sdk unavailable" in invoke().output
        assert invoke("--source", "sdk").exit_code == 1
        ui.side_effect = ReviewError("UI offline")
        assert invoke().exit_code == 1
        sdk.side_effect = None
        sdk.return_value = {"items": [{}]}
        assert "Invalid SDK" in invoke("--source", "sdk").output
        sdk.return_value = {"items": [{"feedbackId": "f"}]}
        assert json.loads(invoke("--json-output").output)["warnings"] == {"ui": "UI offline"}
        assert invoke("resolve", "sdk:").exit_code == 1


def test_unified_server_single_request_and_resolve():
    import json
    from urllib.error import HTTPError
    runner = CliRunner()
    common = ["--server-project", "p", "--version-id", "v", "--json-output"]
    error = {"id": "sdk:f", "source": "sdk", "type": "error", "exception": {"message": "oops"}}
    with patch("floop.cli._resolve_review_settings", return_value=("https://floop.test", "p", "key")), \
         patch("floop.review._request_json") as request:
        request.return_value = {"model": "unified", "items": [error], "warnings": {"ui": "offline"}}
        assert json.loads(runner.invoke(main, ["comments", *common]).output) == {
            "comments": [error], "warnings": {"ui": "offline"}}
        request.assert_called_once()
        assert request.call_args.kwargs["path"].endswith("/comments?model=unified")
        args = ["comments", "resolve", "sdk:f", *common]
        request.return_value = dict(error, status="resolved")
        assert json.loads(runner.invoke(main, args).output)["comment"] == request.return_value
        assert request.call_args.kwargs["path"].endswith("/comments/sdk%3Af/status")
        request.reset_mock()
        exc = ReviewError("forbidden")
        exc.__cause__ = HTTPError("", 403, "forbidden", {}, None)
        request.side_effect = exc
        assert runner.invoke(main, args).exit_code == 1
        request.assert_called_once()
