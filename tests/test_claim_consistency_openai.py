from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import MagicMock

import pytest

pytest.importorskip("openai")
pytest.importorskip("dotenv")
pytest.importorskip("pydantic")

from insurance_pipeline.claim.consistency import ConsistencyRequest  # noqa: E402
from insurance_pipeline.claim.consistency_openai import (  # noqa: E402
    OpenAIConsistencyClient,
    _AgreementFlag,
    _ConsistencyResponse,
    _require_citation,
)

MINI_DATA = Path(__file__).parent / "fixtures" / "mini_data"


def _sample_image() -> str:
    return str(MINI_DATA / "data3a" / "training" / "01-minor" / "m1.jpg")


def _request(n_photos: int = 1) -> ConsistencyRequest:
    return ConsistencyRequest(
        policy_number="POL-1",
        incident_date="2026-06-30",
        location="Karachi",
        description="Scratch on the front door.",
        damage_type_claimed="scratch",
        claimed_amount=250.0,
        documents=[("repair_estimate", "Repaint door: $250.")],
        detected_damage_types=["scratch"],
        image_paths=[_sample_image()] * n_photos,
    )


def test_require_citation_demotes_uncited_true():
    flag = _AgreementFlag(value=True, cited_photo_index=None)
    assert _require_citation(flag, num_photos=2) is None


def test_require_citation_demotes_out_of_range_citation():
    flag = _AgreementFlag(value=True, cited_photo_index=5)
    assert _require_citation(flag, num_photos=2) is None


def test_require_citation_keeps_valid_citation():
    flag = _AgreementFlag(value=True, cited_photo_index=0)
    assert _require_citation(flag, num_photos=2) is True


def test_require_citation_passes_through_false_and_none():
    assert _require_citation(_AgreementFlag(value=False), num_photos=2) is False
    assert _require_citation(_AgreementFlag(value=None), num_photos=2) is None


def test_check_assembles_request_with_image_and_text_blocks(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key-not-real")
    client = OpenAIConsistencyClient()

    fake_parsed = _ConsistencyResponse(
        damage_type=_AgreementFlag(value=True, cited_photo_index=0),
        damage_location=_AgreementFlag(value=None),
        severity_plausible=_AgreementFlag(value=True, cited_photo_index=0),
        rationale="the scratch is visible on the door",
        overall_consistent=True,
    )
    fake_message = MagicMock(parsed=fake_parsed)
    fake_choice = MagicMock(message=fake_message)
    fake_completion = MagicMock(choices=[fake_choice])
    client._client.beta.chat.completions.parse = MagicMock(return_value=fake_completion)  # type: ignore[attr-defined]

    result = client.check(_request(n_photos=1))

    call_kwargs = client._client.beta.chat.completions.parse.call_args.kwargs  # type: ignore[attr-defined]
    messages = call_kwargs["messages"]
    user_content = messages[1]["content"]
    assert user_content[0]["type"] == "text"
    assert user_content[1]["type"] == "image_url"
    assert user_content[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert call_kwargs["response_format"] is _ConsistencyResponse

    assert result.agreement_flags["damage_type"] is True
    assert result.agreement_flags["damage_location"] is None
    # damage_location is undecided (None), so a model-claimed
    # overall_consistent=True is demoted to None — an incomplete basis for
    # confidence is fail-safe, not a pass (SCOPE §6).
    assert result.overall_consistent is None


@pytest.mark.live_vlm
@pytest.mark.skipif(
    not os.environ.get("OPENAI_API_KEY"), reason="OPENAI_API_KEY not set"
)
def test_live_smoke_single_image():
    client = OpenAIConsistencyClient()
    result = client.check(_request(n_photos=1))
    assert result.overall_consistent in (True, False, None)
    assert isinstance(result.rationale, str) and result.rationale
