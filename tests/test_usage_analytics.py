"""Usage analytics: day buckets + overview/detail façades."""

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


def test_session_usage_single_harness_omits_by_harness(data_dir: Path) -> None:
    cfg = store.upsert_configuration(store.create_blank_configuration("cursor"))
    sessions.append_message(cfg["id"], role="user", content="hi", provider="cursor")
    sessions.append_message(
        cfg["id"],
        role="assistant",
        content="yo",
        provider="cursor",
        tokens_in=5,
        tokens_out=7,
    )
    snap = usage_analytics.session_usage_snapshot(cfg["id"])
    assert "byHarness" not in snap
    assert snap["tokensIn"] == 5
    assert snap["tokensOut"] == 7


def test_session_usage_multi_harness_breakdown(data_dir: Path) -> None:
    cfg = store.upsert_configuration(
        store.create_blank_configuration("claude-code")
    )
    store.upsert_configuration(store.create_blank_configuration("codex"))
    sessions.append_message(
        cfg["id"], role="user", content="a", provider="claude-code"
    )
    sessions.append_message(
        cfg["id"],
        role="assistant",
        content="b",
        provider="claude-code",
        tokens_in=10,
        tokens_out=20,
        spent=0.02,
        currency="USD",
    )
    sessions.switch_harness(
        cfg["id"], to_provider="codex", from_provider="claude-code"
    )
    sessions.append_message(cfg["id"], role="user", content="c", provider="codex")
    sessions.append_message(
        cfg["id"],
        role="assistant",
        content="d",
        provider="codex",
        tokens_in=3,
        tokens_out=4,
        spent=0.01,
        currency="USD",
    )

    snap = usage_analytics.session_usage_snapshot(cfg["id"])
    rows = snap.get("byHarness") or []
    assert len(rows) == 2
    by_provider = {row["provider"]: row for row in rows}
    assert by_provider["claude-code"]["tokensIn"] == 10
    assert by_provider["claude-code"]["tokensOut"] == 20
    assert by_provider["codex"]["tokensIn"] == 3
    assert by_provider["codex"]["tokensOut"] == 4
    assert snap["tokensIn"] == 13
    assert snap["tokensOut"] == 24
    assert abs(float(snap["sessionSpent"]) - 0.03) < 1e-9


def test_providers_used_in_session_from_switches(data_dir: Path) -> None:
    cfg = store.upsert_configuration(
        store.create_blank_configuration("claude-code")
    )
    sessions.append_message(
        cfg["id"], role="user", content="start", provider="claude-code"
    )
    sessions.switch_harness(
        cfg["id"], to_provider="cursor", from_provider="claude-code"
    )
    session = sessions.load_session(cfg["id"])
    providers = usage_analytics.providers_used_in_session(session)
    assert providers == ["claude-code", "cursor"]
