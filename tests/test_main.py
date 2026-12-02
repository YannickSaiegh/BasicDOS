import csv
import json
import threading
from pathlib import Path

import pytest

import main


def test_normalize_url_defaults_to_https() -> None:
    assert main.normalize_url("example.com/health") == "https://example.com/health"
    assert main.normalize_url("http://localhost:8000/ping") == "http://localhost:8000/ping"
    assert main.normalize_url("https://api.example.com") == "https://api.example.com"


def test_normalize_url_rejects_empty_or_invalid() -> None:
    with pytest.raises(ValueError):
        main.normalize_url("   ")
    with pytest.raises(ValueError):
        main.normalize_url("https://")


def test_parse_headers_valid_and_invalid() -> None:
    parsed = main.parse_headers(["Content-Type: application/json", "X-Custom: a:b"])
    assert parsed == {"Content-Type": "application/json", "X-Custom": "a:b"}

    with pytest.raises(ValueError):
        main.parse_headers(["InvalidHeaderWithoutColon"])
    with pytest.raises(ValueError):
        main.parse_headers([": missing-key"])


def test_apply_auth_headers_bearer_and_basic() -> None:
    h_bearer = main.apply_auth_headers({"Accept": "*/*"}, bearer="secret-token")
    assert h_bearer["Authorization"] == "Bearer secret-token"

    h_basic = main.apply_auth_headers({}, basic_auth="user:pass")
    assert h_basic["Authorization"] == "Basic dXNlcjpwYXNz"

    with pytest.raises(ValueError):
        main.apply_auth_headers({}, bearer="tok", basic_auth="user:pass")
    with pytest.raises(ValueError):
        main.apply_auth_headers({}, basic_auth="missing-colon")


def test_load_request_body(tmp_path: Path) -> None:
    assert main.load_request_body('{"ping":1}', None) == '{"ping":1}'

    payload_file = tmp_path / "payload.json"
    payload_file.write_text('{"hello":"world"}', encoding="utf-8")
    assert main.load_request_body(None, str(payload_file)) == '{"hello":"world"}'

    with pytest.raises(ValueError):
        main.load_request_body("inline", str(payload_file))
    with pytest.raises(ValueError):
        main.load_request_body(None, str(tmp_path / "missing.json"))


def test_metrics_status_codes_min_max_percentiles_and_reset() -> None:
    m = main.Metrics()
    m.record_response(200, 10.0, 100, "HTTP/1.1")
    m.record_response(200, 20.0, 200, "HTTP/1.1")
    m.record_response(404, 50.0, 50, "HTTP/1.1")
    m.record_response(503, 100.0, 10, "HTTP/1.1")
    m.record_timeout()

    summary = m.summary()
    assert summary["total_requests"] == 5
    assert summary["success_2xx"] == 2
    assert summary["client_4xx"] == 1
    assert summary["server_5xx"] == 1
    assert summary["timeouts"] == 1
    assert summary["status_codes"] == {200: 2, 404: 1, 503: 1}
    assert summary["min_ms"] == 10.0
    assert summary["max_ms"] == 100.0
    assert summary["avg_ms"] == 45.0
    assert summary["http_version"] == "HTTP/1.1"

    m.reset()
    after_reset = m.summary()
    assert after_reset["total_requests"] == 0
    assert after_reset["status_codes"] == {}
    assert after_reset["min_ms"] == 0.0
    assert after_reset["max_ms"] == 0.0


def test_export_csv_creates_and_appends(tmp_path: Path) -> None:
    csv_file = tmp_path / "report.csv"
    row1 = {"total_requests": 10, "status_codes": {200: 10}, "rps": 50.0}
    row2 = {"total_requests": 20, "status_codes": {200: 19, 500: 1}, "rps": 75.0}

    main.export_csv(csv_file, row1)
    main.export_csv(csv_file, row2)

    with csv_file.open("r", encoding="utf-8", newline="") as fp:
        rows = list(csv.DictReader(fp))

    assert len(rows) == 2
    assert rows[0]["total_requests"] == "10"
    assert json.loads(rows[1]["status_codes"]) == {"200": 19, "500": 1}


def test_token_bucket_rate_limiter() -> None:
    limiter = main.TokenBucketRateLimiter(100.0)
    stop_event = threading.Event()
    for _ in range(3):
        assert limiter.acquire(stop_event) is True


def test_request_budget_exact_claiming() -> None:
    budget = main.RequestBudget(3)
    assert budget.claim() is True
    assert budget.claim() is True
    assert budget.claim() is True
    assert budget.claim() is False
    assert budget.remaining == 0


def test_metrics_fast_percentiles_and_cached_summary() -> None:
    m = main.Metrics()
    for i in range(1, 101):
        m.record_response(200, float(i), 10, "HTTP/1.1")

    s_fast = m.summary(fast=True)
    s_full = m.summary(fast=False)
    assert s_fast["p50_ms"] == s_full["p50_ms"]
    assert s_full["p95_ms"] >= 94.0
    assert s_full["p99_ms"] >= 98.0
    assert s_full["avg_ms"] == 50.5


def test_parse_retry_after_and_backoff() -> None:
    assert main.parse_retry_after("2.5") == 2.5
    assert main.parse_retry_after(None, default_sec=1.5) == 1.5
    assert main.parse_retry_after("invalid", default_sec=3.0) == 3.0

    ctrl = main.BackoffController()
    ctrl.trigger(0.02)
    ctrl.wait_if_needed(threading.Event())


def test_ttfb_and_markdown_export(tmp_path: Path) -> None:
    m = main.Metrics()
    m.record_response(200, 40.0, 128, "HTTP/1.1", ttfb_ms=12.0)
    m.record_response(200, 60.0, 128, "HTTP/1.1", ttfb_ms=18.0)
    summary = m.summary(fast=False)
    assert summary["ttfb_avg_ms"] == 15.0
    assert summary["avg_ms"] == 50.0

    md_path = tmp_path / "report.md"
    main.export_markdown(md_path, {**summary, "target": "https://example.com", "method": "GET", "concurrency": 10})
    md_text = md_path.read_text(encoding="utf-8")
    assert "# Relatório de Benchmark HTTP/HTTPS" in md_text
    assert "| TTFB Médio | `15.0 ms` |" in md_text


def test_histogram_stdev_config_and_html_export(tmp_path: Path) -> None:
    m = main.Metrics()
    for lat in (10.0, 20.0, 30.0, 40.0):
        m.record_response(200, lat, 50, "HTTP/1.1")
    summary = m.summary(fast=False)
    assert summary["stdev_ms"] > 0.0
    assert "latency_histogram" in summary
    assert sum(b["count"] for b in summary["latency_histogram"]) == 4

    html_path = tmp_path / "report.html"
    main.export_html(html_path, {**summary, "target": "https://example.com", "method": "GET"})
    content = html_path.read_text(encoding="utf-8")
    assert "Relatório de Benchmark HTTP/HTTPS" in content
    assert "https://example.com" in content

    cfg_path = tmp_path / "bench.json"
    cfg_path.write_text(json.dumps({"url": "https://cfg.local", "concurrency": 25}), encoding="utf-8")
    parser = main.build_arg_parser()
    cli_args = parser.parse_args(["--config", str(cfg_path), "-m", "POST"])
    merged = main.load_config_overrides(str(cfg_path), cli_args, parser)
    assert merged.url == "https://cfg.local"
    assert merged.concurrency == 25
    assert merged.method == "POST"


def test_concurrency_upper_bound_validation() -> None:
    parser = main.build_arg_parser()
    bad_args = parser.parse_args(["https://example.com", "-c", str(main.MAX_CONCURRENCY + 1)])
    with pytest.raises(ValueError):
        main.run_load_test(bad_args)


def test_apdex_and_assertion_failures() -> None:
    m = main.Metrics(apdex_t_ms=100.0)
    m.record_response(200, 50.0, 20, "HTTP/1.1", assertion_ok=True)    # satisfied (1.0)
    m.record_response(200, 250.0, 20, "HTTP/1.1", assertion_ok=True)   # tolerating (0.5)
    m.record_response(200, 600.0, 20, "HTTP/1.1", assertion_ok=True)   # frustrated (0.0)
    m.record_response(200, 40.0, 20, "HTTP/1.1", assertion_ok=False)   # assertion failed (0.0)

    s = m.summary()
    assert s["assertion_failures"] == 1
    assert s["apdex_score"] == round((1 + 0.5) / 4, 3)


def test_env_expansion_and_compare_reports(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEST_API_TOKEN", "tok-999")
    cfg = tmp_path / "env_cfg.json"
    cfg.write_text(json.dumps({"url": "https://api.local", "bearer": "${TEST_API_TOKEN}"}), encoding="utf-8")

    parser = main.build_arg_parser()
    cli_args = parser.parse_args(["--config", str(cfg)])
    merged = main.load_config_overrides(str(cfg), cli_args, parser)
    assert merged.bearer == "tok-999"

    with pytest.raises(ValueError):
        main.expand_env_vars("${MISSING_ENV_VAR_XYZ}")

    baseline = {"rps": 100.0, "avg_ms": 50.0, "p95_ms": 80.0}
    current = {"rps": 125.0, "avg_ms": 40.0, "p95_ms": 90.0}
    rows = {r["metric"]: r for r in main.compare_reports(current, baseline)}
    assert rows["rps"]["verdict"] == "improved"
    assert rows["avg_ms"]["verdict"] == "improved"
    assert rows["p95_ms"]["verdict"] == "regressed"
    table = main.build_comparison_table(list(rows.values()))
    assert table.row_count == 3


def test_build_arg_parser_flags() -> None:
    parser = main.build_arg_parser()
    args = parser.parse_args(
        [
            "https://example.com",
            "-m",
            "POST",
            "-c",
            "50",
            "--connect-timeout",
            "2.0",
            "--apdex-t",
            "150",
            "--expect-status",
            "201",
            "--expect-text",
            "created",
            "--skip-preflight",
            "--warmup",
            "2.5",
            "--ramp-up",
            "5",
            "--respect-retry-after",
            "--max-error-rate",
            "5.0",
            "--bearer",
            "abc",
            "--quiet",
            "--csv",
            "out.csv",
            "--markdown",
            "out.md",
        ]
    )
    assert args.url == "https://example.com"
    assert args.method == "POST"
    assert args.concurrency == 50
    assert args.connect_timeout == 2.0
    assert args.apdex_t == 150.0
    assert args.expect_status == 201
    assert args.expect_text == "created"
    assert args.skip_preflight is True
    assert args.warmup == 2.5
    assert args.ramp_up == 5.0
    assert args.respect_retry_after is True
    assert args.max_error_rate == 5.0
    assert args.bearer == "abc"
    assert args.quiet is True
    assert args.csv == "out.csv"
    assert args.markdown == "out.md"
