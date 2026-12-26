import asyncio
from types import SimpleNamespace

import pytest

from app.config import get_settings
from app.schemas import AIInvoice
from app.services import ai_engine
from app.services.errors import ExtractionError
from app.services.mock_engine import SAMPLES


class FakeModels:
    def __init__(self, *outcomes):
        self.outcomes, self.calls = list(outcomes), 0

    def generate_content(self, **_):
        self.calls += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return SimpleNamespace(parsed=None, text=outcome)


def api_error(code, message="boom"):
    from google.genai import errors

    cls = errors.ServerError if code >= 500 else errors.ClientError
    return cls(code, {"error": {"code": code, "message": message, "status": "X"}})


@pytest.fixture
def run(settings, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    get_settings.cache_clear()
    monkeypatch.setattr(ai_engine, "BUSY_DELAYS", (0, 0, 0))

    def go(*outcomes):
        models = FakeModels(*outcomes)
        monkeypatch.setattr(ai_engine, "_gemini_client", lambda *_: SimpleNamespace(models=models))
        try:
            return asyncio.run(ai_engine.extract_invoice(b"img", "image/png")), models.calls
        except ExtractionError as exc:
            return exc.code, models.calls

    return go


GOOD = AIInvoice(**SAMPLES[0].model_dump(), date_text="১৪/১২/২০২৬").model_dump_json()


def test_parses_fenced_json(run):
    assert run(f"```json\n{GOOD}\n```") == (SAMPLES[0], 1)


def test_malformed_json_is_retried_once(run):
    assert run("{oops", GOOD) == (SAMPLES[0], 2)
    assert run("{oops", "") == ("malformed", 2)


def test_busy_model_is_retried_three_times(run):
    assert run(*[api_error(503)] * 3, GOOD) == (SAMPLES[0], 4)
    assert run(*[api_error(503)] * 4) == ("overloaded", 4)


def test_slow_server_errors_are_retried_once(run):
    assert run(api_error(504), GOOD) == (SAMPLES[0], 2)
    assert run(api_error(504), api_error(504)) == ("overloaded", 2)


@pytest.mark.parametrize(
    "error, code",
    [
        # Regression: "generateContent" contains "rate", which used to be reported as a rate limit
        (api_error(404, "model not found or not supported for generateContent"), "model_not_found"),
        (api_error(429), "rate_limit"),
        (api_error(429, "Quota exceeded: GenerateRequestsPerDayPerProjectPerModel-FreeTier"), "daily_quota"),
        (api_error(403), "auth"),
        (api_error(400, "API key not valid"), "auth"),
        (api_error(400, "bad image"), "provider"),
        (TimeoutError(), "timeout"),
    ],
)
def test_error_mapping(run, error, code):
    assert run(error) == (code, 1)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("23-12-26 19:42", "2026-12-23"),  # regression: Gemini answered 2023-12-26
        ("১৫/১২/২৬", "2026-12-15"),
        ("৮-১২-২০২৬", "2026-12-08"),
        ("5.12.2026", "2026-12-05"),
        ("2026-12-05", "2026-12-05"),
        ("12/23/2026", "2026-12-23"),
        ("31/02/2026", None),
        ("14 Dec 2026", None),
        (None, None),
    ],
)
def test_printed_dates_are_day_first(text, expected):
    assert ai_engine.parse_printed_date(text) == expected


def test_our_date_rule_beats_the_ai(run):
    wrong = AIInvoice(**SAMPLES[0].model_dump(exclude={"date"}), date="2023-12-26", date_text="23-12-26")
    assert run(wrong.model_dump_json())[0].date == "2026-12-23"
    words = wrong.model_copy(update={"date": "2026-12-14", "date_text": "14 Dec 2026"})
    assert run(words.model_dump_json())[0].date == "2026-12-14"


def test_internal_and_invented_paths_are_dropped():
    paths = ["date_text", "date", "line_items[0].unit_price", "line_items[1]", "line_items[0].colour", "footer", "unreadable_fields"]
    assert ai_engine.clean_paths(paths) == ["date", "line_items[0].unit_price", "line_items[1]"]
