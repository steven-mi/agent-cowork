"""Settings → Usage analytics: day buckets + overview/detail façades."""

from __future__ import annotations

from pathlib import Path

import pytest

from agent_cowork import sessions, store, usage_analytics


@pytest.fixture()
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("UAD_DATA_DIR", str(tmp_path))
    return tmp_path


def test_analytics_overview_empty(data_dir: Path) -> None:
    overview = usage_analytics.usage_analytics_overview("cycle")
    assert overview["window"] == "cycle"
    assert overview["rows"] == []
    assert len(overview["series"]) == 30


def test_analytics_overview_active_only(data_dir: Path) -> None:
    store.upsert_configuration(store.create_blank_configuration("claude-code"))
    off = store.create_blank_configuration("codex")
    off["enabled"] = False
    store.upsert_configuration(off)

    overview = usage_analytics.usage_analytics_overview("7d")
    providers = [row["provider"] for row in overview["rows"]]
    assert providers == ["claude-code"]
    assert overview["window"] == "7d"
    assert len(overview["series"]) == 7
    row = overview["rows"][0]
    assert row["source"] in {"stub", "deep_link_only", "session_stream"}
    assert row["confidence"] in {"high", "low"}
    assert row["deepLinkUrl"]


def test_record_turn_usage_fills_series(data_dir: Path) -> None:
    usage_analytics.record_turn_usage(
        provider="cursor",
        tokens_in=100,
        tokens_out=50,
        spent=0.12,
        currency="USD",
        day="2026-03-01",
    )
    usage_analytics.record_turn_usage(
        provider="cursor",
        tokens_in=10,
        tokens_out=5,
        day="2026-03-01",
    )
    buckets = usage_analytics.load_day_buckets()
    day = buckets["days"]["2026-03-01"]
    assert day["tokensIn"] == 110
    assert day["tokensOut"] == 55
    assert day["byProvider"]["cursor"]["tokensIn"] == 110
    assert abs(day["spent"] - 0.12) < 1e-9


def test_detail_includes_session_tokens(data_dir: Path) -> None:
    cfg = store.create_blank_configuration("antigravity")
    cfg["authMode"] = "subscription_login"
    cfg = store.upsert_configuration(cfg)
    sessions.append_message(
        cfg["id"],
        role="user",
        content="hi",
        provider="antigravity",
    )
    sessions.append_message(
        cfg["id"],
        role="assistant",
        content="hello",
        provider="antigravity",
        tokens_in=12,
        tokens_out=34,
        spent=0.01,
        currency="USD",
    )
    usage_analytics.record_turn_usage(
        provider="antigravity", tokens_in=12, tokens_out=34, spent=0.01
    )

    detail = usage_analytics.usage_analytics_detail("antigravity", "30d")
    assert detail["provider"] == "antigravity"
    assert detail["snapshot"]["tokensIn"] == 12
    assert detail["snapshot"]["tokensOut"] == 34
    # Personal subscription → keep deep_link_only honesty while showing tokens.
    assert detail["snapshot"]["source"] == "deep_link_only"
    assert detail["sessions"]
    assert detail["sessions"][0]["tokensIn"] == 12
    assert detail["capabilities"]["sessionReadable"] is True


def test_normalize_usage_fields_claude_shape() -> None:
    fields = usage_analytics.normalize_usage_fields(
        {
            "input_tokens": 10,
            "output_tokens": 20,
            "cache_read_input_tokens": 5,
            "total_cost_usd": 0.002,
        }
    )
    assert fields["tokensIn"] == 15
    assert fields["tokensOut"] == 20
    assert fields["spent"] == 0.002
    assert fields["currency"] == "USD"
