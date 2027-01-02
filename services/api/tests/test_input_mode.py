"""The caller says whether the file is one tree or a plot, and that reaches the CLI.

Uploading one tree used to return nothing: the plot path reported 0 of 16 real
single-tree scans, and the path that measures them had no way in.
"""

from __future__ import annotations

import copy
import json
import subprocess

import pytest

import app.api.v1.upload as upload_mod
from app.schemas.analyze import AnalyzeResponse
from app.services.pipeline_runner import run_pipeline
from tests.test_upload_analyze import FAKE_RESULT


async def _post(client, **data):
    return await client.post(
        "/api/v1/upload/analyze",
        files={"file": ("tree.las", b"dummy-point-cloud-bytes", "application/octet-stream")},
        data=data,
    )


@pytest.fixture
def seen(monkeypatch) -> dict[str, object]:
    """What the route handed to the runner; empty if it was never called."""
    calls: dict[str, object] = {}

    def capture(path, **kwargs):
        calls.update(kwargs)
        result = copy.deepcopy(FAKE_RESULT)
        result["metadata"]["input_mode"] = kwargs["input_mode"]
        return result

    monkeypatch.setattr(upload_mod, "run_pipeline", capture)
    return calls


@pytest.mark.asyncio
class TestUploadRoute:
    @pytest.mark.parametrize("mode", ["plot", "single_tree"])
    async def test_the_choice_reaches_the_pipeline_and_comes_back(self, client, seen, mode):
        response = await _post(client, input_mode=mode)

        assert response.status_code == 200, response.text
        assert seen["input_mode"] == mode
        assert response.json()["metadata"]["input_mode"] == mode

    async def test_a_caller_from_before_the_field_still_gets_a_plot(self, client, seen):
        response = await _post(client)

        assert response.status_code == 200, response.text
        assert seen["input_mode"] == "plot"

    async def test_an_unknown_mode_is_refused_before_anything_starts(
        self, client, seen, monkeypatch
    ):
        class NoSlots:
            limit = 0

            def try_acquire(self):
                raise AssertionError("an analysis slot was taken for a refused request")

        monkeypatch.setattr(upload_mod.analysis_slots, "slots", NoSlots())

        response = await _post(client, input_mode="auto")

        assert response.status_code == 422
        assert "single_tree" in response.text, "the refusal should name what is accepted"
        assert seen == {}


def test_the_runner_puts_the_mode_on_the_command_line(tmp_path, monkeypatch):
    commands: list[list[str]] = []

    def completed_run(cmd, **kwargs):
        commands.append(cmd)
        with open(cmd[cmd.index("--output") + 1], "w", encoding="utf-8") as output_file:
            json.dump({}, output_file)
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr("app.services.pipeline_runner.subprocess.run", completed_run)
    run_pipeline(tmp_path / "tree.ply", input_mode="single_tree")
    run_pipeline(tmp_path / "plot.ply")

    assert [cmd[cmd.index("--input-mode") + 1] for cmd in commands] == ["single_tree", "plot"]


def test_a_result_stored_before_the_field_stays_unknown():
    """Older runs were all plots, but their reports do not say so."""
    assert "input_mode" not in FAKE_RESULT["metadata"]
    assert AnalyzeResponse.model_validate(FAKE_RESULT).metadata.input_mode is None
