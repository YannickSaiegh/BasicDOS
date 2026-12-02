import argparse
import base64
import csv
import html
import itertools
import json
import math
import os
import re
import signal
import ssl
import sys
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import urllib3
from rich.align import Align
from rich.console import Console
from rich.layout import Layout
from rich.live import Live
from rich.panel import Panel
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn
from rich.table import Table

try:
    import resource
except ImportError:  # Windows
    resource = None  # type: ignore[assignment]

console = Console()
MAX_LATENCY_SAMPLES = 50_000
LIVE_PERCENTILE_WINDOW = 2_048
MAX_CONCURRENCY = 1000


def clear_screen() -> None:
    os.system("cls" if os.name == "nt" else "clear")


def print_banner() -> None:
    banner = """[bold white]
⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢀⣀⣀⣀⣀⠀⠀⠀⠀⠀⠀  [bright_yellow]╔══════════════════════════════╗[/]
⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣀⣴⣾⣿⣿⣿⣿⣿⣿⣶⣄⠀⠀⠀  [bright_yellow]║[/]       [bold cyan]BasicDOS Framework[/]     [bright_yellow]║[/]
⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣠⣾⣿⣿⣿⣿⣿⠿⢿⣿⣿⣿⣿⣆⠀⠀  [bright_yellow]║[/]      [bold red]Made by TrionixDev[/]      [bright_yellow]║[/]
⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢀⣴⣿⣿⣿⣿⣿⣿⠁⠀⠿⢿⣿⡿⣿⣿⡆⠀  [bright_yellow]╚══════════════════════════════╝[/]
⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢀⣴⣿⣿⣿⣿⣿⣿⣿⣿⣦⣤⣴⣿⠃⠀⠿⣿⡇⠀  [bright_yellow][[/][bold red]WARNING[/][bright_yellow]][/] [bold white]Authorized Testing Only[/]
⠀⠀⠀⠀⠀⠀⠀⠀⣠⣾⣿⣿⣿⣿⣿⣿⡿⠋⠁⣿⠟⣿⣿⢿⣧⣤⣴⣿⡇⠀  [bright_yellow][[/][bold cyan]INFO[/][bright_yellow]][/] [bold white]Press Ctrl+C to Stop[/]
⠀⠀⠀⠀⢀⣠⣴⣿⣿⣿⣿⣿⣿⣿⣿⣿⣷⠀⠀⠀⠀⠘⠁⢸⠟⢻⣿⡿⠀⠀  [bright_yellow][[/][bold green]MODE[/][bright_yellow]][/] [bold white]HTTP/HTTPS Keep-Alive Pool[/]
⠀⠀⠙⠻⢿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣴⣇⢀⣤⠀⠀⠀⠀⠘⣿⠃⠀⠀
⠀⠀⠀⠀⠀⢈⣽⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣴⣿⢀⣴⣾⠇⠀⠀⠀
⠀⠀⣀⣤⣶⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⠏⠀⠀⠀⠀
⠀⠀⠉⠉⠉⠉⣡⣾⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⡿⠃⠀⠀⠀⠀⠀
⠀⠀⠀⠀⣠⣾⣿⣿⣿⣿⡿⠟⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⠟⠁⠀⠀⠀⠀⠀⠀
⠀⠀⣴⡾⠿⠿⠿⠛⠋⠉⠀⢸⣿⣿⣿⣿⠿⠋⢸⣿⡿⠋⠀⠀⠀⠀⠀⠀⠀⠀
⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢠⣿⡿⠟⠋⠁⠀⠀⡿⠋⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀
⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠉⠀⠀⠀⠀⠀⠀⠈⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀[/]"""
    console.print(Align.center(banner))


def prompt_choice(title: str, options: list[tuple[str, str]], default_idx: int = 1) -> str:
    table = Table(title=f"[bold cyan]{title}[/]", border_style="bright_yellow", show_header=True)
    table.add_column("Opção", style="bold bright_yellow", justify="center", width=8)
    table.add_column("Escolha", style="bold white")
    table.add_column("Detalhe", style="dim white")

    for idx, (label, detail) in enumerate(options, start=1):
        marker = " (padrão)" if idx == default_idx else ""
        table.add_row(str(idx), f"{label}{marker}", detail)

    console.print()
    console.print(table)

    valid_numbers = {str(i): options[i - 1][0] for i in range(1, len(options) + 1)}
    default_value = options[default_idx - 1][0]

    while True:
        raw = console.input(
            f"[bright_yellow][[/][bold white]1-{len(options)}[/][bright_yellow]][/] "
            f"[bold cyan]Escolhe o número (Enter = {default_idx}):[/] "
        ).strip()
        if raw == "":
            return default_value
        if raw in valid_numbers:
            return valid_numbers[raw]
        console.print(f"[bold red]Opção inválida. Escolhe um número de 1 a {len(options)}.[/]")


def interactive_wizard() -> argparse.Namespace:
    console.print()
    raw_url = console.input(
        "[bright_yellow][[/][bold white]TARGET[/][bright_yellow]][/] "
        "[bold cyan]Cola ou escreve o URL alvo (HTTP/HTTPS):[/] "
    ).strip()

    method = prompt_choice(
        "Método HTTP",
        [
            ("GET", "Pedido padrão de leitura"),
            ("POST", "Envio de dados / formulário / JSON"),
            ("PUT", "Atualização completa de recurso"),
            ("DELETE", "Remoção de recurso"),
            ("HEAD", "Apenas cabeçalhos HTTP/HTTPS sem corpo"),
        ],
        default_idx=1,
    )

    concurrency_str = prompt_choice(
        "Nível de Concorrência (Workers Keep-Alive)",
        [
            ("25", "Leve (25 workers)"),
            ("50", "Médio (50 workers)"),
            ("100", "Alto (100 workers)"),
            ("200", "Elevado (200 workers)"),
            ("500", "Muito elevado (500 workers)"),
            ("1000", "Máximo (1000 workers)"),
        ],
        default_idx=2,
    )

    requests_str = prompt_choice(
        "Quantidade de Pedidos (-n)",
        [
            ("0", "Sem limite fixo (corre até duração ou Ctrl+C)"),
            ("1000", "1.000 pedidos"),
            ("5000", "5.000 pedidos"),
            ("20000", "20.000 pedidos"),
        ],
        default_idx=1,
    )

    duration_str = prompt_choice(
        "Duração Máxima",
        [
            ("0", "Sem limite de tempo (até terminar pedidos ou Ctrl+C)"),
            ("15", "15 segundos"),
            ("30", "30 segundos"),
            ("60", "60 segundos"),
        ],
        default_idx=3,
    )

    warmup_str = prompt_choice(
        "Fase de Warmup (Aquecimento TLS/Pool)",
        [
            ("0", "Sem warmup"),
            ("3", "3 segundos de warmup"),
            ("5", "5 segundos de warmup"),
        ],
        default_idx=1,
    )

    timeout_str = prompt_choice(
        "Timeout por Pedido",
        [
            ("2.0", "2.0 segundos"),
            ("5.0", "5.0 segundos"),
            ("10.0", "10.0 segundos"),
        ],
        default_idx=2,
    )

    max_rps_str = prompt_choice(
        "Limite Global de RPS",
        [
            ("0", "Sem limite (máximo do pool)"),
            ("100", "Até ~100 req/s"),
            ("500", "Até ~500 req/s"),
            ("1000", "Até ~1.000 req/s"),
        ],
        default_idx=1,
    )

    preset_choice = prompt_choice(
        "Cabeçalhos e Corpo Extra",
        [
            ("none", "Sem headers extra nem corpo"),
            ("json_ping", 'Content-Type: application/json + corpo {"ping":1}'),
            ("browser_ua", "User-Agent padrão de navegador"),
        ],
        default_idx=1,
    )

    headers: list[str] = []
    data: str | None = None
    if preset_choice == "json_ping":
        headers = ["Content-Type: application/json"]
        data = '{"ping":1}'
    elif preset_choice == "browser_ua":
        headers = [
            "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        ]

    follow_redirects_str = prompt_choice(
        "Seguir Redirecionamentos (301/302/307)",
        [
            ("false", "Não seguir"),
            ("true", "Seguir redirecionamentos"),
        ],
        default_idx=1,
    )

    insecure_str = prompt_choice(
        "Validação TLS / SSL",
        [
            ("false", "Validar certificado SSL/TLS (recomendado)"),
            ("true", "Ignorar validação SSL/TLS (apenas testes locais)"),
        ],
        default_idx=1,
    )

    output_choice = prompt_choice(
        "Guardar Relatório",
        [
            ("none", "Não guardar ficheiro"),
            ("json", "Guardar em load_report.json"),
            ("csv", "Guardar em load_report.csv"),
            ("html", "Guardar em load_report.html"),
            ("md", "Guardar em load_report.md"),
            ("all", "Guardar em JSON, CSV, HTML e Markdown"),
        ],
        default_idx=1,
    )

    return argparse.Namespace(
        config=None,
        url=raw_url,
        method=method,
        concurrency=int(concurrency_str),
        requests=int(requests_str),
        timeout=float(timeout_str),
        connect_timeout=None,
        duration=float(duration_str),
        warmup=float(warmup_str),
        ramp_up=0.0,
        max_rps=float(max_rps_str),
        apdex_t=200.0,
        expect_status=None,
        expect_text=None,
        skip_preflight=False,
        respect_retry_after=False,
        max_error_rate=None,
        header=headers,
        cookie=[],
        bearer=None,
        basic_auth=None,
        data=data,
        data_file=None,
        follow_redirects=(follow_redirects_str == "true"),
        insecure=(insecure_str == "true"),
        quiet=False,
        compare=None,
        output="load_report.json" if output_choice in {"json", "all"} else None,
        csv="load_report.csv" if output_choice in {"csv", "all"} else None,
        html="load_report.html" if output_choice in {"html", "all"} else None,
        markdown="load_report.md" if output_choice in {"md", "all"} else None,
    )


class TokenBucketRateLimiter:
    """Rate limiter thread-safe para limitar RPS aproximado."""

    def __init__(self, rate_per_sec: float) -> None:
        self.rate = rate_per_sec
        self.capacity = max(1.0, rate_per_sec)
        self.tokens = self.capacity
        self.updated_at = time.perf_counter()
        self._lock = threading.Lock()

    def acquire(self, stop_event: threading.Event) -> bool:
        while not stop_event.is_set():
            with self._lock:
                now = time.perf_counter()
                elapsed = max(0.0, now - self.updated_at)
                self.updated_at = now
                self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)

                if self.tokens >= 1.0:
                    self.tokens -= 1.0
                    return True

                wait_time = (1.0 - self.tokens) / self.rate

            if stop_event.wait(timeout=min(wait_time, 0.1)):
                return False
        return False


class BackoffController:
    """Coordena pausas respeitosas quando o servidor envia HTTP 429/503 com Retry-After."""

    __slots__ = ("_until", "_lock")

    def __init__(self) -> None:
        self._until = 0.0
        self._lock = threading.Lock()

    def trigger(self, delay_sec: float) -> None:
        clamped = min(max(delay_sec, 0.0), 60.0)
        target = time.perf_counter() + clamped
        with self._lock:
            if target > self._until:
                self._until = target

    def wait_if_needed(self, stop_event: threading.Event) -> None:
        while not stop_event.is_set():
            with self._lock:
                remaining = self._until - time.perf_counter()
            if remaining <= 0.0:
                return
            if stop_event.wait(timeout=min(remaining, 0.1)):
                return


def parse_retry_after(header_val: str | None, default_sec: float = 1.0) -> float:
    """Interpreta o cabeçalho Retry-After (segundos ou data HTTP RFC 7231)."""
    if not header_val:
        return default_sec
    raw = header_val.strip()
    if not raw:
        return default_sec
    try:
        return max(0.0, float(raw))
    except ValueError:
        pass
    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        delta = (dt - datetime.now(timezone.utc)).total_seconds()
        return max(0.0, delta)
    except (TypeError, ValueError):
        return default_sec


class RequestBudget:
    """Contador thread-safe para garantir número exato de pedidos (-n) sem overshoot."""

    __slots__ = ("remaining", "_lock")

    def __init__(self, total: int) -> None:
        self.remaining = total
        self._lock = threading.Lock()

    def claim(self) -> bool:
        with self._lock:
            if self.remaining <= 0:
                return False
            self.remaining -= 1
            return True


@dataclass(slots=True)
class Metrics:
    apdex_t_ms: float = 200.0
    total_requests: int = 0
    success_2xx: int = 0
    redirect_3xx: int = 0
    client_4xx: int = 0
    server_5xx: int = 0
    timeouts: int = 0
    conn_errors: int = 0
    other_errors: int = 0
    assertion_failures: int = 0
    bytes_received: int = 0
    status_codes: dict[int, int] = field(default_factory=dict)
    min_latency_ms: float | None = None
    max_latency_ms: float | None = None
    _latency_sum_ms: float = 0.0
    _ttfb_sum_ms: float = 0.0
    _latency_count: int = 0
    _apdex_satisfied: int = 0
    _apdex_tolerating: int = 0
    _welford_mean: float = 0.0
    _welford_m2: float = 0.0
    _cached_pct_key: tuple[int, bool] = (-1, False)
    _cached_pct: tuple[float, float, float] = (0.0, 0.0, 0.0)
    latencies_ms: deque[float] = field(default_factory=lambda: deque(maxlen=MAX_LATENCY_SAMPLES))
    start_perf: float = field(default_factory=time.perf_counter)
    last_http_version: str = "-"
    last_event_code: str = "init"
    last_event_detail: str = "A iniciar..."
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def reset(self) -> None:
        with self._lock:
            self.total_requests = 0
            self.success_2xx = 0
            self.redirect_3xx = 0
            self.client_4xx = 0
            self.server_5xx = 0
            self.timeouts = 0
            self.conn_errors = 0
            self.other_errors = 0
            self.assertion_failures = 0
            self.bytes_received = 0
            self.status_codes.clear()
            self.min_latency_ms = None
            self.max_latency_ms = None
            self._latency_sum_ms = 0.0
            self._ttfb_sum_ms = 0.0
            self._latency_count = 0
            self._apdex_satisfied = 0
            self._apdex_tolerating = 0
            self._welford_mean = 0.0
            self._welford_m2 = 0.0
            self._cached_pct_key = (-1, False)
            self._cached_pct = (0.0, 0.0, 0.0)
            self.latencies_ms.clear()
            self.start_perf = time.perf_counter()
            self.last_event_code = "init"
            self.last_event_detail = "Medição iniciada"

    def record_response(
        self,
        status_code: int,
        elapsed_ms: float,
        num_bytes: int,
        http_version: str,
        assertion_ok: bool = True,
        ttfb_ms: float | None = None,
    ) -> None:
        with self._lock:
            self.total_requests += 1
            self._latency_sum_ms += elapsed_ms
            self._ttfb_sum_ms += elapsed_ms if ttfb_ms is None else ttfb_ms
            self._latency_count += 1
            delta = elapsed_ms - self._welford_mean
            self._welford_mean += delta / self._latency_count
            self._welford_m2 += delta * (elapsed_ms - self._welford_mean)
            self.latencies_ms.append(elapsed_ms)
            self.bytes_received += num_bytes
            self.status_codes[status_code] = self.status_codes.get(status_code, 0) + 1

            if not assertion_ok:
                self.assertion_failures += 1
            elif status_code < 500:
                if elapsed_ms <= self.apdex_t_ms:
                    self._apdex_satisfied += 1
                elif elapsed_ms <= self.apdex_t_ms * 4.0:
                    self._apdex_tolerating += 1

            if self.min_latency_ms is None or elapsed_ms < self.min_latency_ms:
                self.min_latency_ms = elapsed_ms
            if self.max_latency_ms is None or elapsed_ms > self.max_latency_ms:
                self.max_latency_ms = elapsed_ms

            if http_version:
                self.last_http_version = http_version

            if 200 <= status_code < 300:
                self.success_2xx += 1
            elif 300 <= status_code < 400:
                self.redirect_3xx += 1
            elif 400 <= status_code < 500:
                self.client_4xx += 1
            elif 500 <= status_code < 600:
                self.server_5xx += 1

            self.last_event_code = "ok" if 200 <= status_code < 400 else "http_err"
            self.last_event_detail = f"{http_version} {status_code} ({elapsed_ms:.1f} ms)"

    def record_timeout(self) -> None:
        with self._lock:
            self.total_requests += 1
            self.timeouts += 1
            self.last_event_code = "timeout"
            self.last_event_detail = "Timeout"

    def record_conn_error(self) -> None:
        with self._lock:
            self.total_requests += 1
            self.conn_errors += 1
            self.last_event_code = "conn_err"
            self.last_event_detail = "Erro de ligação / TLS"

    def record_other_error(self, msg: str) -> None:
        with self._lock:
            self.total_requests += 1
            self.other_errors += 1
            self.last_event_code = "other_err"
            self.last_event_detail = msg.strip().splitlines()[0][:45] if msg.strip() else "Erro desconhecido"

    def summary(self, fast: bool = False) -> dict[str, Any]:
        with self._lock:
            total = self.total_requests
            s2 = self.success_2xx
            s3 = self.redirect_3xx
            s4 = self.client_4xx
            s5 = self.server_5xx
            timeouts = self.timeouts
            conn_err = self.conn_errors
            other_err = self.other_errors
            assert_err = self.assertion_failures
            bytes_rx = self.bytes_received
            status_snapshot = dict(sorted(self.status_codes.items()))
            min_ms = self.min_latency_ms if self.min_latency_ms is not None else 0.0
            max_ms = self.max_latency_ms if self.max_latency_ms is not None else 0.0
            lat_sum = self._latency_sum_ms
            ttfb_sum = self._ttfb_sum_ms
            lat_cnt = self._latency_count
            apdex_sat = self._apdex_satisfied
            apdex_tol = self._apdex_tolerating
            welford_m2 = self._welford_m2
            start_perf = self.start_perf
            http_ver = self.last_http_version
            ev_code = self.last_event_code
            ev_detail = self.last_event_detail

            cache_key = (lat_cnt, fast)
            if cache_key == self._cached_pct_key:
                samples: list[float] | None = None
                p50_ms, p95_ms, p99_ms = self._cached_pct
            else:
                n_total = len(self.latencies_ms)
                if n_total == 0:
                    samples = None
                    p50_ms = p95_ms = p99_ms = 0.0
                elif fast and n_total > LIVE_PERCENTILE_WINDOW:
                    samples = list(itertools.islice(self.latencies_ms, n_total - LIVE_PERCENTILE_WINDOW, n_total))
                else:
                    samples = list(self.latencies_ms)

            hist_samples = list(self.latencies_ms) if not fast else None

        if samples is not None:
            samples.sort()
            last_idx = len(samples) - 1
            p50_ms = samples[int(0.50 * last_idx)]
            p95_ms = samples[int(0.95 * last_idx)]
            p99_ms = samples[int(0.99 * last_idx)]
            with self._lock:
                self._cached_pct_key = cache_key
                self._cached_pct = (p50_ms, p95_ms, p99_ms)

        histogram = build_histogram_buckets(hist_samples, bins=8) if hist_samples is not None else None

        elapsed = max(time.perf_counter() - start_perf, 1e-6)
        rps = total / elapsed
        mb_received = bytes_rx / (1024 * 1024)
        mb_per_sec = mb_received / elapsed
        success_rate = (s2 / total * 100.0) if total else 0.0
        avg_ms = (lat_sum / lat_cnt) if lat_cnt else 0.0
        ttfb_avg_ms = (ttfb_sum / lat_cnt) if lat_cnt else 0.0
        stdev_ms = math.sqrt(welford_m2 / lat_cnt) if lat_cnt >= 2 else 0.0
        apdex_score = ((apdex_sat + 0.5 * apdex_tol) / total) if total else 0.0

        return {
            "total_requests": total,
            "success_2xx": s2,
            "redirect_3xx": s3,
            "client_4xx": s4,
            "server_5xx": s5,
            "timeouts": timeouts,
            "conn_errors": conn_err,
            "other_errors": other_err,
            "assertion_failures": assert_err,
            "status_codes": status_snapshot,
            "elapsed_sec": round(elapsed, 2),
            "rps": round(rps, 2),
            "data_mb": round(mb_received, 2),
            "throughput_mb_s": round(mb_per_sec, 2),
            "success_rate_pct": round(success_rate, 2),
            "apdex_score": round(apdex_score, 3),
            "ttfb_avg_ms": round(ttfb_avg_ms, 2),
            "min_ms": round(min_ms, 2),
            "avg_ms": round(avg_ms, 2),
            "stdev_ms": round(stdev_ms, 2),
            "max_ms": round(max_ms, 2),
            "p50_ms": round(p50_ms, 2),
            "p95_ms": round(p95_ms, 2),
            "p99_ms": round(p99_ms, 2),
            "http_version": http_ver,
            "last_event_code": ev_code,
            "last_event": ev_detail,
            **({"latency_histogram": histogram} if histogram is not None else {}),
        }


def normalize_url(raw_url: str) -> str:
    url = raw_url.strip()
    if not url:
        raise ValueError("URL vazio.")
    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"
    parsed = urlparse(url)
    if not parsed.netloc:
        raise ValueError("URL inválido.")
    return url


def parse_headers(raw_headers: list[str]) -> dict[str, str]:
    headers: dict[str, str] = {}
    for item in raw_headers:
        if ":" not in item:
            raise ValueError(f"Header inválido (usa Chave:Valor): {item}")
        key, value = item.split(":", 1)
        key = key.strip()
        if not key:
            raise ValueError(f"Nome de header vazio em: {item}")
        headers[key] = value.strip()
    return headers


def apply_auth_headers(
    headers: dict[str, str],
    bearer: str | None = None,
    basic_auth: str | None = None,
) -> dict[str, str]:
    if bearer and basic_auth:
        raise ValueError("Usa apenas --bearer ou --basic-auth, não ambos em simultâneo.")
    result = dict(headers)
    if bearer:
        token = bearer.strip()
        if not token:
            raise ValueError("Token --bearer vazio.")
        result["Authorization"] = f"Bearer {token}"
    elif basic_auth:
        if ":" not in basic_auth:
            raise ValueError("--basic-auth deve estar no formato 'utilizador:password'.")
        encoded = base64.b64encode(basic_auth.encode("utf-8")).decode("ascii")
        result["Authorization"] = f"Basic {encoded}"
    return result


def load_request_body(data: str | None, data_file: str | None) -> str | None:
    if data is not None and data_file is not None:
        raise ValueError("Usa apenas --data ou --data-file, não ambos em simultâneo.")
    if data_file is not None:
        path = Path(data_file)
        if not path.is_file():
            raise ValueError(f"Ficheiro --data-file não encontrado: {data_file}")
        return path.read_text(encoding="utf-8")
    return data


def build_histogram_buckets(samples: list[float], bins: int = 8) -> list[dict[str, Any]]:
    """Agrupa amostras de latência (ms) em intervalos uniformes para visualização."""
    if not samples or bins < 1:
        return []
    lo = min(samples)
    hi = max(samples)
    if math.isclose(lo, hi):
        return [{"range_ms": f"{lo:.1f}-{hi:.1f}", "count": len(samples)}]

    width = (hi - lo) / bins
    counts = [0] * bins
    for val in samples:
        idx = int((val - lo) / width)
        if idx >= bins:
            idx = bins - 1
        counts[idx] += 1

    buckets: list[dict[str, Any]] = []
    for i, count in enumerate(counts):
        b_lo = lo + i * width
        b_hi = lo + (i + 1) * width
        buckets.append({"range_ms": f"{b_lo:.1f}-{b_hi:.1f}", "count": count})
    return buckets


def export_csv(path: Path, result: dict[str, Any]) -> None:
    row: dict[str, Any] = {}
    for key, value in result.items():
        if isinstance(value, (dict, list)):
            row[key] = json.dumps(value, ensure_ascii=False)
        else:
            row[key] = value

    file_exists = path.exists() and path.stat().st_size > 0
    with path.open("a", newline="", encoding="utf-8") as fp:
        writer = csv.DictWriter(fp, fieldnames=list(row.keys()))
        if not file_exists:
            writer.writeheader()
        writer.writerow(row)


def export_html(path: Path, result: dict[str, Any]) -> None:
    """Gera um relatório HTML autónomo (dark mode) com KPIs e histograma de latência."""
    target = html.escape(str(result.get("target", "-")))
    method = html.escape(str(result.get("method", "GET")))
    timestamp = html.escape(str(result.get("timestamp_utc", "-")))
    status_codes = result.get("status_codes", {})
    status_rows = "".join(
        f"<tr><td>HTTP {html.escape(str(k))}</td><td>{int(v):,}</td></tr>"
        for k, v in (status_codes.items() if isinstance(status_codes, dict) else [])
    ) or "<tr><td colspan='2'>Sem respostas HTTP registadas</td></tr>"

    hist = result.get("latency_histogram", [])
    max_bucket = max((int(b["count"]) for b in hist), default=1) if isinstance(hist, list) else 1
    hist_rows = ""
    if isinstance(hist, list) and hist:
        for b in hist:
            cnt = int(b["count"])
            pct_w = (cnt / max_bucket) * 100.0 if max_bucket else 0.0
            rng = html.escape(str(b["range_ms"]))
            hist_rows += (
                f"<tr><td>{rng} ms</td><td>{cnt:,}</td>"
                f"<td><div class='bar' style='width:{pct_w:.1f}%'></div></td></tr>"
            )
    else:
        hist_rows = "<tr><td colspan='3'>Sem amostras de latência</td></tr>"

    doc = f"""<!DOCTYPE html>
<html lang="pt">
<head>
<meta charset="utf-8">
<title>Relatório de Benchmark — BasicDOS</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; background: #0d1117; color: #e6edf3; margin: 2rem; }}
  h1 {{ color: #58a6ff; margin-bottom: 0.25rem; }}
  .meta {{ color: #8b949e; margin-bottom: 1.5rem; font-size: 0.9rem; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 1rem; margin-bottom: 2rem; }}
  .card {{ background: #161b22; border: 1px solid #30363d; border-radius: 8px; padding: 1rem; }}
  .card .label {{ color: #8b949e; font-size: 0.8rem; text-transform: uppercase; }}
  .card .val {{ font-size: 1.5rem; font-weight: 700; margin-top: 0.35rem; color: #f0f6fc; }}
  table {{ width: 100%; border-collapse: collapse; background: #161b22; border: 1px solid #30363d; border-radius: 8px; overflow: hidden; margin-bottom: 1.5rem; }}
  th, td {{ padding: 0.65rem 1rem; border-bottom: 1px solid #21262d; text-align: left; }}
  th {{ background: #21262d; color: #58a6ff; font-size: 0.85rem; }}
  .bar {{ height: 12px; background: linear-gradient(90deg, #238636, #58a6ff); border-radius: 4px; }}
  footer {{ color: #8b949e; font-size: 0.8rem; margin-top: 2rem; }}
</style>
</head>
<body>
  <h1>Relatório de Benchmark HTTP/HTTPS</h1>
  <div class="meta">Alvo: <strong>{method} {target}</strong> &bull; Gerado em {timestamp}</div>
  <div class="grid">
    <div class="card"><div class="label">Total Pedidos</div><div class="val">{int(result.get("total_requests", 0)):,}</div></div>
    <div class="card"><div class="label">RPS Médio</div><div class="val">{result.get("rps", 0)}</div></div>
    <div class="card"><div class="label">Taxa 2xx</div><div class="val">{result.get("success_rate_pct", 0)}%</div></div>
    <div class="card"><div class="label">Apdex</div><div class="val">{result.get("apdex_score", 0)}</div></div>
    <div class="card"><div class="label">TTFB Médio</div><div class="val">{result.get("ttfb_avg_ms", 0)} ms</div></div>
    <div class="card"><div class="label">Latência Média</div><div class="val">{result.get("avg_ms", 0)} ms</div></div>
    <div class="card"><div class="label">Desvio Padrão</div><div class="val">{result.get("stdev_ms", 0)} ms</div></div>
    <div class="card"><div class="label">p50 / p95 / p99</div><div class="val">{result.get("p50_ms", 0)} / {result.get("p95_ms", 0)} / {result.get("p99_ms", 0)} ms</div></div>
  </div>
  <h2>Códigos HTTP</h2>
  <table><thead><tr><th>Código</th><th>Contagem</th></tr></thead><tbody>{status_rows}</tbody></table>
  <h2>Distribuição de Latência</h2>
  <table><thead><tr><th>Intervalo</th><th>Pedidos</th><th>Proporção</th></tr></thead><tbody>{hist_rows}</tbody></table>
  <footer>BasicDOS Benchmark Report &mdash; Made by TrionixDev</footer>
</body>
</html>
"""
    path.write_text(doc, encoding="utf-8")


def export_markdown(path: Path, result: dict[str, Any]) -> None:
    """Gera um relatório em GitHub-Flavored Markdown pronto para PRs/Issues."""
    lines = [
        "# Relatório de Benchmark HTTP/HTTPS",
        "",
        f"- **Alvo:** `{result.get('method', 'GET')} {result.get('target', '-')}`",
        f"- **Concorrência:** `{result.get('concurrency', '-')}` workers",
        f"- **Timestamp (UTC):** `{result.get('timestamp_utc', '-')}`",
        "",
        "## Métricas Principais",
        "",
        "| Métrica | Valor |",
        "| :--- | :--- |",
        f"| Total de Pedidos | `{int(result.get('total_requests', 0)):,}` |",
        f"| RPS Médio | `{result.get('rps', 0)}` |",
        f"| Taxa de Sucesso (2xx) | `{result.get('success_rate_pct', 0)}%` |",
        f"| Índice Apdex | `{result.get('apdex_score', 0)}` |",
        f"| TTFB Médio | `{result.get('ttfb_avg_ms', 0)} ms` |",
        f"| Latência (Min / Méd / Máx) | `{result.get('min_ms', 0)} / {result.get('avg_ms', 0)} / {result.get('max_ms', 0)} ms` |",
        f"| Desvio Padrão (`stdev`) | `{result.get('stdev_ms', 0)} ms` |",
        f"| Percentis (`p50 / p95 / p99`) | `{result.get('p50_ms', 0)} / {result.get('p95_ms', 0)} / {result.get('p99_ms', 0)} ms` |",
        f"| Dados Transferidos | `{result.get('data_mb', 0)} MB` (`{result.get('throughput_mb_s', 0)} MB/s`) |",
    ]
    status_codes = result.get("status_codes", {})
    if isinstance(status_codes, dict) and status_codes:
        lines.extend(["", "## Códigos HTTP", "", "| Código | Contagem |", "| :--- | :--- |"])
        for code, count in status_codes.items():
            lines.append(f"| `{code}` | `{int(count):,}` |")

    hist = result.get("latency_histogram", [])
    if isinstance(hist, list) and hist:
        max_cnt = max((int(b["count"]) for b in hist), default=1)
        lines.extend(["", "## Distribuição de Latência", "", "```text"])
        for b in hist:
            cnt = int(b["count"])
            bar = "█" * (int(round((cnt / max_cnt) * 24)) if max_cnt > 0 else 0)
            lines.append(f"{str(b['range_ms']):>15} ms | {cnt:>8,} | {bar}")
        lines.append("```")

    lines.extend(["", "---", "*Made by TrionixDev*", ""])
    path.write_text("\n".join(lines), encoding="utf-8")


_ENV_PATTERN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


def expand_env_vars(value: Any) -> Any:
    """Expande placeholders ${VAR} recursivamente usando variáveis de ambiente."""
    if isinstance(value, str):
        def _repl(match: re.Match[str]) -> str:
            var_name = match.group(1)
            if var_name not in os.environ:
                raise ValueError(f"Variável de ambiente não definida em --config: {var_name}")
            return os.environ[var_name]

        return _ENV_PATTERN.sub(_repl, value)
    if isinstance(value, list):
        return [expand_env_vars(item) for item in value]
    if isinstance(value, dict):
        return {k: expand_env_vars(v) for k, v in value.items()}
    return value


def compare_reports(current: dict[str, Any], baseline: dict[str, Any]) -> list[dict[str, Any]]:
    """Calcula diferenças absolutas e percentuais face a um relatório JSON de referência."""
    specs = [
        ("rps", "higher"),
        ("success_rate_pct", "higher"),
        ("apdex_score", "higher"),
        ("ttfb_avg_ms", "lower"),
        ("avg_ms", "lower"),
        ("p95_ms", "lower"),
        ("p99_ms", "lower"),
    ]
    rows: list[dict[str, Any]] = []
    for key, better in specs:
        if key not in current or key not in baseline:
            continue
        cur_val = float(current[key])
        base_val = float(baseline[key])
        delta = cur_val - base_val
        pct = ((delta / base_val) * 100.0) if base_val != 0.0 else 0.0
        if abs(delta) < 1e-9:
            verdict = "same"
        elif (better == "higher" and delta > 0) or (better == "lower" and delta < 0):
            verdict = "improved"
        else:
            verdict = "regressed"
        rows.append(
            {
                "metric": key,
                "baseline": round(base_val, 3),
                "current": round(cur_val, 3),
                "delta": round(delta, 3),
                "delta_pct": round(pct, 2),
                "verdict": verdict,
            }
        )
    return rows


def load_config_overrides(
    config_path: str,
    args: argparse.Namespace,
    parser: argparse.ArgumentParser,
) -> argparse.Namespace:
    """Aplica parâmetros de um ficheiro JSON quando não foram sobrescritos na CLI."""
    path = Path(config_path)
    if not path.is_file():
        raise ValueError(f"Ficheiro --config não encontrado: {config_path}")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON inválido em --config: {exc}") from exc
    if not isinstance(raw, dict):
        raise ValueError("O ficheiro --config deve conter um objeto JSON.")

    expanded = expand_env_vars(raw)
    defaults = vars(parser.parse_args([]))
    merged = vars(args).copy()
    for key, val in expanded.items():
        if key not in defaults or key == "config":
            raise ValueError(f"Chave desconhecida em --config: {key}")
        if merged.get(key) == defaults.get(key):
            merged[key] = val
    return argparse.Namespace(**merged)


def _format_last_event(data: dict[str, Any]) -> str:
    code = str(data.get("last_event_code", ""))
    detail = str(data.get("last_event", ""))
    if code == "timeout":
        return f"[yellow]{detail}[/]"
    if code in {"conn_err", "other_err"}:
        return f"[red]{detail}[/]"
    if code == "http_err":
        return f"[cyan]{detail}[/]"
    return f"[white]{detail}[/]"


def build_ui(data: dict[str, Any], progress: Progress) -> Layout:
    left = Table.grid(padding=1)
    left.add_column(style="bright_yellow", justify="right")
    left.add_column(style="bold white")
    left.add_row("Total Pedidos:", f"{int(data['total_requests']):,}")
    left.add_row("Sucesso (2xx):", f"[bold green]{int(data['success_2xx']):,}[/]")
    left.add_row(
        "3xx / 4xx / 5xx:",
        f"[cyan]{int(data['redirect_3xx']):,}[/] / [yellow]{int(data['client_4xx']):,}[/] / [red]{int(data['server_5xx']):,}[/]",
    )
    left.add_row("Timeouts:", f"[bold yellow]{int(data['timeouts']):,}[/]")
    left.add_row("Falhas Lig./TLS:", f"[bold red]{int(data['conn_errors']):,}[/]")
    left.add_row("Outros Erros:", f"[bold red]{int(data['other_errors']):,}[/]")
    left.add_row(
        "Transferido:",
        f"[bold cyan]{float(data['data_mb']):.2f} MB[/] ([white]{float(data['throughput_mb_s']):.2f} MB/s[/])",
    )

    right = Table.grid(padding=1)
    right.add_column(style="bright_yellow", justify="right")
    right.add_column(style="bold white")
    right.add_row("RPS Atual:", f"[bold cyan]{float(data['rps']):.2f}[/]")
    right.add_row("Taxa 2xx / Apdex:", f"[bold green]{float(data['success_rate_pct']):.1f}%[/] / [bold yellow]{float(data['apdex_score']):.3f}[/]")
    right.add_row(
        "Min / Méd / Máx:",
        f"[bold blue]{float(data['min_ms']):.1f} / {float(data['avg_ms']):.1f} / {float(data['max_ms']):.1f} ms[/]",
    )
    right.add_row(
        "p50 / p95 / p99:",
        f"[bold magenta]{float(data['p50_ms']):.1f} / {float(data['p95_ms']):.1f} / {float(data['p99_ms']):.1f} ms[/]",
    )
    right.add_row("Protocolo:", f"[bold white]{data['http_version']}[/]")
    right.add_row("Tempo:", f"[bold white]{float(data['elapsed_sec']):.1f}s[/]")
    right.add_row("Último Evento:", _format_last_event(data))

    layout = Layout()
    layout.split_column(
        Layout(name="main", size=14),
        Layout(name="footer", size=3),
    )
    layout["main"].split_row(
        Panel(left, title="[bold red]Contadores[/]", border_style="bright_yellow", padding=(1, 2)),
        Panel(right, title="[bold red]Latência & Throughput[/]", border_style="bright_yellow", padding=(1, 2)),
    )
    layout["footer"].update(Panel(progress, border_style="bright_yellow", padding=(0, 1)))
    return layout


def _http_version_str(resp: urllib3.BaseHTTPResponse) -> str:
    ver = getattr(resp, "version", None)
    if ver == 11:
        return "HTTP/1.1"
    if ver == 10:
        return "HTTP/1.0"
    if ver == 20:
        return "HTTP/2"
    return "HTTP/1.1"


def _check_fd_limit(concurrency: int) -> str | None:
    if resource is None or not hasattr(resource, "RLIMIT_NOFILE"):
        return None
    try:
        soft_limit, _ = resource.getrlimit(resource.RLIMIT_NOFILE)
        needed = concurrency * 2 + 256
        if soft_limit > 0 and soft_limit < needed:
            return (
                f"Limite de descritores baixo ({soft_limit} nofile) para {concurrency} workers. "
                f"Aumenta com 'ulimit -n {max(4096, needed)}' se ocorrerem erros de socket."
            )
    except (OSError, ValueError):
        return None
    return None


def preflight_check(
    pool: urllib3.PoolManager,
    method: str,
    url: str,
    headers: dict[str, str],
    body: bytes | None,
    timeout: urllib3.Timeout,
    follow_redirects: bool,
) -> dict[str, Any]:
    """Executa uma sonda rápida antes do benchmark para diagnosticar DNS/TLS/status inicial."""
    retries = urllib3.Retry(total=False, redirect=5 if follow_redirects else False)
    t0 = time.perf_counter()
    resp = None
    try:
        resp = pool.request(
            method,
            url,
            body=body,
            headers=headers,
            timeout=timeout,
            retries=retries,
            preload_content=False,
            decode_content=False,
        )
        for _ in resp.stream(16384, decode_content=False):
            break
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return {
            "ok": True,
            "status": resp.status,
            "server": resp.headers.get("Server", "-"),
            "http_version": _http_version_str(resp),
            "latency_ms": round(elapsed_ms, 2),
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    finally:
        if resp is not None:
            try:
                resp.release_conn()
            except Exception:
                pass


def worker_loop(
    pool: urllib3.PoolManager,
    stop_event: threading.Event,
    warmup_done_event: threading.Event,
    metrics: Metrics,
    method: str,
    url: str,
    headers: dict[str, str],
    body: bytes | None,
    timeout: urllib3.Timeout,
    follow_redirects: bool,
    rate_limiter: TokenBucketRateLimiter | None,
    budget: RequestBudget | None,
    backoff: BackoffController | None,
    start_delay: float,
    expect_status: int | None = None,
    expect_bytes: bytes | None = None,
) -> None:
    perf_counter = time.perf_counter
    is_stopped = stop_event.is_set
    is_warmed = warmup_done_event.is_set
    retries = urllib3.Retry(total=False, redirect=5 if follow_redirects else False)

    if start_delay > 0.0 and stop_event.wait(timeout=start_delay):
        return

    while not is_stopped():
        if backoff is not None:
            backoff.wait_if_needed(stop_event)
            if is_stopped():
                break

        if rate_limiter is not None:
            if not rate_limiter.acquire(stop_event):
                break

        warmed_now = is_warmed()
        if budget is not None and warmed_now:
            if not budget.claim():
                break

        t0 = perf_counter()
        resp = None
        try:
            resp = pool.request(
                method,
                url,
                body=body,
                headers=headers,
                timeout=timeout,
                retries=retries,
                preload_content=False,
                decode_content=False,
            )
            ttfb_ms = (perf_counter() - t0) * 1000.0
            num_bytes = 0
            captured = bytearray() if expect_bytes is not None else None
            decode_flag = expect_bytes is not None
            for chunk in resp.stream(65536, decode_content=decode_flag):
                num_bytes += len(chunk)
                if captured is not None and len(captured) < 262_144:
                    captured.extend(chunk[: 262_144 - len(captured)])
            elapsed_ms = (perf_counter() - t0) * 1000.0

            assertion_ok = True
            if expect_status is not None and resp.status != expect_status:
                assertion_ok = False
            if assertion_ok and expect_bytes is not None and captured is not None:
                if expect_bytes not in captured:
                    assertion_ok = False

            if backoff is not None and resp.status in {429, 503}:
                delay = parse_retry_after(resp.headers.get("Retry-After"), default_sec=1.0)
                backoff.trigger(delay)

            if warmed_now:
                metrics.record_response(
                    resp.status,
                    elapsed_ms,
                    num_bytes,
                    _http_version_str(resp),
                    assertion_ok=assertion_ok,
                    ttfb_ms=ttfb_ms,
                )
        except urllib3.exceptions.TimeoutError:
            if warmed_now:
                metrics.record_timeout()
        except (
            urllib3.exceptions.NewConnectionError,
            urllib3.exceptions.SSLError,
            urllib3.exceptions.MaxRetryError,
            OSError,
        ) as exc:
            if warmed_now:
                if isinstance(exc, urllib3.exceptions.MaxRetryError) and isinstance(
                    exc.reason, urllib3.exceptions.TimeoutError
                ):
                    metrics.record_timeout()
                else:
                    metrics.record_conn_error()
        except Exception as exc:
            if warmed_now:
                metrics.record_other_error(str(exc))
        finally:
            if resp is not None:
                try:
                    resp.release_conn()
                except Exception:
                    pass


def run_load_test(args: argparse.Namespace) -> dict[str, Any]:
    if not (1 <= args.concurrency <= MAX_CONCURRENCY):
        raise ValueError(f"A concorrência (-c) deve estar entre 1 e {MAX_CONCURRENCY}.")
    if args.timeout <= 0:
        raise ValueError("O timeout (-t) deve ser > 0.")
    if args.max_rps < 0:
        raise ValueError("--max-rps não pode ser negativo.")
    if args.requests < 0:
        raise ValueError("--requests (-n) não pode ser negativo.")
    if args.warmup < 0:
        raise ValueError("--warmup não pode ser negativo.")
    ramp_up = float(getattr(args, "ramp_up", 0.0))
    if ramp_up < 0:
        raise ValueError("--ramp-up não pode ser negativo.")
    max_error_rate = getattr(args, "max_error_rate", None)
    if max_error_rate is not None and not (0.0 <= max_error_rate <= 100.0):
        raise ValueError("--max-error-rate deve estar entre 0 e 100.")
    connect_timeout_val = getattr(args, "connect_timeout", None)
    connect_timeout = float(connect_timeout_val) if connect_timeout_val is not None else args.timeout
    if connect_timeout <= 0:
        raise ValueError("--connect-timeout deve ser > 0.")
    apdex_t = float(getattr(args, "apdex_t", 200.0))
    if apdex_t <= 0:
        raise ValueError("--apdex-t deve ser > 0.")
    expect_status = getattr(args, "expect_status", None)
    expect_text = getattr(args, "expect_text", None)
    expect_bytes = expect_text.encode("utf-8") if expect_text is not None else None
    skip_preflight = bool(getattr(args, "skip_preflight", False))

    url = normalize_url(args.url)
    headers = apply_auth_headers(
        parse_headers(args.header),
        bearer=getattr(args, "bearer", None),
        basic_auth=getattr(args, "basic_auth", None),
    )
    cookies = getattr(args, "cookie", None) or []
    if cookies:
        cookie_str = "; ".join(c.strip() for c in cookies if c.strip())
        if cookie_str:
            existing = headers.get("Cookie")
            headers["Cookie"] = f"{existing}; {cookie_str}" if existing else cookie_str
    if "Connection" not in headers and "connection" not in headers:
        headers["Connection"] = "keep-alive"

    raw_body = load_request_body(args.data, getattr(args, "data_file", None))
    body_bytes = raw_body.encode("utf-8") if raw_body is not None else None
    method = args.method.upper()
    concurrency = args.concurrency
    quiet = bool(getattr(args, "quiet", False))
    respect_retry_after = bool(getattr(args, "respect_retry_after", False))
    rate_limiter = TokenBucketRateLimiter(args.max_rps) if args.max_rps > 0 else None
    budget = RequestBudget(args.requests) if args.requests > 0 else None
    backoff = BackoffController() if respect_retry_after else None

    if not quiet:
        fd_warn = _check_fd_limit(concurrency)
        if fd_warn:
            console.print(f"[bold yellow]Aviso OS:[/] {fd_warn}")

    if args.insecure:
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    ssl_context = ssl.create_default_context()
    if args.insecure:
        ssl_context.check_hostname = False
        ssl_context.verify_mode = ssl.CERT_NONE

    pool = urllib3.PoolManager(
        num_pools=8,
        maxsize=concurrency,
        block=True,
        ssl_context=ssl_context,
    )
    req_timeout = urllib3.Timeout(connect=connect_timeout, read=args.timeout)

    if not quiet and not skip_preflight:
        probe = preflight_check(pool, method, url, headers, body_bytes, req_timeout, args.follow_redirects)
        if probe.get("ok"):
            console.print(
                f"[bold green]Pre-flight OK:[/] {probe['http_version']} {probe['status']} "
                f"({probe['latency_ms']} ms, Server: {probe['server']})"
            )
        else:
            console.print(f"[bold yellow]Aviso Pre-flight:[/] {probe.get('error')}")

    stop_event = threading.Event()
    warmup_done_event = threading.Event()
    if args.warmup == 0:
        warmup_done_event.set()

    prev_sigint = signal.getsignal(signal.SIGINT)

    def _on_sigint(_signum: int, _frame: Any) -> None:
        stop_event.set()

    try:
        signal.signal(signal.SIGINT, _on_sigint)
    except ValueError:
        pass

    metrics = Metrics(apdex_t_ms=apdex_t)
    scheme = urlparse(url).scheme.upper()
    progress = Progress(
        SpinnerColumn(),
        TextColumn("{task.description}"),
        BarColumn(pulse_style="red"),
        console=console,
    )
    warmup_desc = f"[bold yellow]A aquecer ligações ({args.warmup:.1f}s warmup)...[/]"
    active_desc = f"[bold cyan]A executar carga {scheme} ({concurrency} workers)... (Ctrl+C para parar)[/]"
    progress_task_id = progress.add_task(warmup_desc if args.warmup > 0 else active_desc, total=None)

    def lifecycle_timer() -> None:
        if args.warmup > 0:
            if stop_event.wait(timeout=args.warmup):
                return
            metrics.reset()
            warmup_done_event.set()
        if args.duration and args.duration > 0:
            stop_event.wait(timeout=args.duration)
            stop_event.set()

    timer_thread: threading.Thread | None = None
    if args.warmup > 0 or (args.duration and args.duration > 0):
        timer_thread = threading.Thread(target=lifecycle_timer, daemon=True)
        timer_thread.start()

    executor: ThreadPoolExecutor | None = None
    try:
        executor = ThreadPoolExecutor(max_workers=concurrency)
        futures = [
            executor.submit(
                worker_loop,
                pool,
                stop_event,
                warmup_done_event,
                metrics,
                method,
                url,
                headers,
                body_bytes,
                req_timeout,
                args.follow_redirects,
                rate_limiter,
                budget,
                backoff,
                (idx / concurrency) * ramp_up if ramp_up > 0 else 0.0,
                expect_status,
                expect_bytes,
            )
            for idx in range(concurrency)
        ]

        if quiet:
            while not stop_event.is_set() and not all(f.done() for f in futures):
                stop_event.wait(timeout=0.05)
        else:
            updated_after_warmup = args.warmup == 0
            with Live(build_ui(metrics.summary(fast=True), progress), console=console, refresh_per_second=6) as live:
                while not stop_event.is_set() and not all(f.done() for f in futures):
                    if not updated_after_warmup and warmup_done_event.is_set():
                        progress.update(progress_task_id, description=active_desc)
                        updated_after_warmup = True
                    live.update(build_ui(metrics.summary(fast=True), progress))
                    stop_event.wait(timeout=0.15)
                if not updated_after_warmup and warmup_done_event.is_set():
                    progress.update(progress_task_id, description=active_desc)
                live.update(build_ui(metrics.summary(fast=False), progress))

        stop_event.set()
    except KeyboardInterrupt:
        stop_event.set()
    finally:
        stop_event.set()
        if executor is not None:
            try:
                executor.shutdown(wait=False, cancel_futures=True)
            except TypeError:
                executor.shutdown(wait=False)
        try:
            pool.clear()
        except Exception:
            pass
        if timer_thread is not None:
            timer_thread.join(timeout=1.0)
        try:
            signal.signal(signal.SIGINT, prev_sigint)
        except ValueError:
            pass

    final_data = metrics.summary(fast=False)
    final_data.pop("last_event_code", None)
    final_data["target"] = url
    final_data["method"] = method
    final_data["concurrency"] = concurrency
    final_data["warmup_sec"] = args.warmup
    final_data["ramp_up_sec"] = ramp_up
    final_data["respect_retry_after"] = respect_retry_after
    final_data["author"] = "TrionixDev"
    final_data["timestamp_utc"] = datetime.now(timezone.utc).isoformat()
    return final_data


def build_comparison_table(rows: list[dict[str, Any]]) -> Table:
    table = Table(title="Comparação com Baseline", border_style="bright_yellow")
    table.add_column("Métrica", style="bright_yellow")
    table.add_column("Baseline", style="white", justify="right")
    table.add_column("Atual", style="bold white", justify="right")
    table.add_column("Delta", justify="right")

    for r in rows:
        verdict = r["verdict"]
        sign = "+" if r["delta"] > 0 else ""
        delta_txt = f"{sign}{r['delta']} ({sign}{r['delta_pct']}%)"
        if verdict == "improved":
            styled = f"[bold green]{delta_txt}[/]"
        elif verdict == "regressed":
            styled = f"[bold red]{delta_txt}[/]"
        else:
            styled = f"[dim]{delta_txt}[/]"
        table.add_row(str(r["metric"]), str(r["baseline"]), str(r["current"]), styled)
    return table


def build_histogram_table(hist: list[dict[str, Any]]) -> Table:
    table = Table(title="Histograma de Latência", border_style="bright_yellow")
    table.add_column("Intervalo (ms)", style="cyan", justify="right")
    table.add_column("Pedidos", style="bold white", justify="right")
    table.add_column("Distribuição", style="green")

    max_count = max((int(b["count"]) for b in hist), default=1)
    for bucket in hist:
        cnt = int(bucket["count"])
        bar_len = int(round((cnt / max_count) * 28)) if max_count > 0 else 0
        bar = "█" * bar_len
        table.add_row(str(bucket["range_ms"]), f"{cnt:,}", bar)
    return table


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="BasicDOS — Motor de testes de carga HTTP/HTTPS com pool keep-alive — Made by TrionixDev."
    )
    parser.add_argument("url", nargs="?", help="URL alvo (ex.: https://exemplo.local/health)")
    parser.add_argument("--config", default=None, help="Carregar perfil de benchmark a partir de ficheiro JSON")
    parser.add_argument("-m", "--method", default="GET", help="Método HTTP (GET, POST, PUT, DELETE, HEAD)")
    parser.add_argument(
        "-c",
        "--concurrency",
        type=int,
        default=50,
        help=f"Concorrência máxima 1-{MAX_CONCURRENCY} (padrão: 50)",
    )
    parser.add_argument("-n", "--requests", type=int, default=0, help="Número total de pedidos (0 = sem limite)")
    parser.add_argument("-t", "--timeout", type=float, default=5.0, help="Timeout de leitura por pedido em seg (padrão: 5.0)")
    parser.add_argument("--connect-timeout", type=float, default=None, help="Timeout de ligação TCP/TLS em seg (padrão: igual a -t)")
    parser.add_argument("-d", "--duration", type=float, default=0.0, help="Duração máxima em seg (0 = até Ctrl+C)")
    parser.add_argument("--warmup", type=float, default=0.0, help="Duração de aquecimento em seg antes de medir (padrão: 0)")
    parser.add_argument("--ramp-up", type=float, default=0.0, help="Arranque gradual dos workers em seg (padrão: 0)")
    parser.add_argument("--max-rps", type=float, default=0.0, help="Limite global aproximado de RPS (0 = sem limite)")
    parser.add_argument("--apdex-t", type=float, default=200.0, help="Limiar T do índice Apdex em ms (padrão: 200.0)")
    parser.add_argument("--expect-status", type=int, default=None, help="Código HTTP esperado para validação funcional (ex.: 200)")
    parser.add_argument("--expect-text", default=None, help="Texto obrigatório esperado no corpo da resposta")
    parser.add_argument("--skip-preflight", action="store_true", help="Ignorar sonda inicial de conectividade pre-flight")
    parser.add_argument(
        "--respect-retry-after",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Pausar automaticamente em HTTP 429/503 com Retry-After (padrão: desativado)",
    )
    parser.add_argument(
        "--max-error-rate",
        type=float,
        default=None,
        help="Limite de taxa de erro (0-100%%) para CI; sai com código 2 se exceder",
    )
    parser.add_argument("-H", "--header", action="append", default=[], help="Cabeçalho extra 'Chave:Valor' (repetível)")
    parser.add_argument("-b", "--cookie", action="append", default=[], help="Cookie 'nome=valor' para cabeçalho Cookie (repetível)")
    parser.add_argument("--bearer", default=None, help="Token Bearer para cabeçalho Authorization")
    parser.add_argument("--basic-auth", default=None, help="Credenciais Basic Auth no formato 'utilizador:password'")
    parser.add_argument("--data", default=None, help="Corpo do pedido (ex.: '{\"ping\":1}')")
    parser.add_argument("--data-file", default=None, help="Caminho de ficheiro para carregar o corpo do pedido")
    parser.add_argument("--follow-redirects", action="store_true", help="Seguir redirecionamentos HTTP/HTTPS")
    parser.add_argument("--insecure", action="store_true", help="Desativar validação TLS/SSL (apenas testes locais)")
    parser.add_argument("-q", "--quiet", action="store_true", help="Modo silencioso sem painel interativo (ideal para CI)")
    parser.add_argument("--compare", default=None, help="Comparar resultados com um ficheiro JSON de referência (baseline)")
    parser.add_argument("-o", "--output", default=None, help="Guardar resumo em ficheiro JSON")
    parser.add_argument("--csv", default=None, help="Guardar/anexar resumo em ficheiro CSV")
    parser.add_argument("--html", default=None, help="Guardar relatório visual autónomo em HTML")
    parser.add_argument("--markdown", default=None, help="Guardar relatório em formato Markdown (.md)")
    return parser


def main() -> None:
    parser = build_arg_parser()
    args = parser.parse_args()

    try:
        if args.config:
            args = load_config_overrides(args.config, args, parser)
    except ValueError as exc:
        console.print(f"\n[bold red]Erro de configuração: {exc}[/]")
        sys.exit(1)

    if not args.quiet:
        clear_screen()
        print_banner()

    has_cli_flags = any(
        [
            args.config is not None,
            args.url is not None,
            args.method != "GET",
            args.concurrency != 50,
            args.requests != 0,
            args.timeout != 5.0,
            args.connect_timeout is not None,
            args.duration != 0.0,
            args.warmup != 0.0,
            args.ramp_up != 0.0,
            args.max_rps != 0.0,
            args.apdex_t != 200.0,
            args.expect_status is not None,
            args.expect_text is not None,
            args.skip_preflight,
            args.respect_retry_after is True,
            args.max_error_rate is not None,
            bool(args.header),
            bool(args.cookie),
            args.bearer is not None,
            args.basic_auth is not None,
            args.data is not None,
            args.data_file is not None,
            args.follow_redirects,
            args.insecure,
            args.quiet,
            args.compare is not None,
            args.output is not None,
            args.csv is not None,
            args.html is not None,
            args.markdown is not None,
        ]
    )

    try:
        if not has_cli_flags:
            args = interactive_wizard()

        result = run_load_test(args)
    except KeyboardInterrupt:
        if not args.quiet:
            console.print("\n[bold yellow]Interrompido pelo utilizador (Ctrl+C).[/]")
        sys.exit(0)
    except ValueError as exc:
        console.print(f"\n[bold red]Erro de configuração: {exc}[/]")
        sys.exit(1)
    except OSError as exc:
        console.print(f"\n[bold red]Erro de I/O: {exc}[/]")
        sys.exit(1)

    comparison_rows: list[dict[str, Any]] | None = None
    if getattr(args, "compare", None):
        base_path = Path(args.compare)
        if not base_path.is_file():
            console.print(f"\n[bold red]Erro: ficheiro --compare não encontrado: {args.compare}[/]")
            sys.exit(1)
        try:
            baseline_data = json.loads(base_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            console.print(f"\n[bold red]Erro: JSON inválido em --compare: {exc}[/]")
            sys.exit(1)
        comparison_rows = compare_reports(result, baseline_data)
        result["baseline_comparison"] = comparison_rows

    if args.quiet:
        print(json.dumps(result, ensure_ascii=False))
    else:
        console.print("\n[bold yellow]Teste concluído — Made by TrionixDev.[/]\n")
        summary_table = Table(title="Resumo Final (BasicDOS — TrionixDev)", border_style="bright_yellow")
        summary_table.add_column("Métrica", style="bright_yellow")
        summary_table.add_column("Valor", style="bold white")

        for key, val in result.items():
            if key in {"latency_histogram", "baseline_comparison"}:
                continue
            if key == "status_codes" and isinstance(val, dict):
                formatted = ", ".join(f"{k}: {v}" for k, v in val.items()) or "-"
                summary_table.add_row(key, formatted)
            else:
                summary_table.add_row(key, str(val))
        console.print(summary_table)

        hist = result.get("latency_histogram")
        if isinstance(hist, list) and hist:
            console.print()
            console.print(build_histogram_table(hist))

        if comparison_rows:
            console.print()
            console.print(build_comparison_table(comparison_rows))

    if args.output:
        out_path = Path(args.output)
        out_path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
        if not args.quiet:
            console.print(f"\n[bold green]Relatório JSON guardado em:[/] {out_path.resolve()}")

    if args.csv:
        csv_path = Path(args.csv)
        export_csv(csv_path, result)
        if not args.quiet:
            console.print(f"[bold green]Relatório CSV guardado em:[/] {csv_path.resolve()}")

    if getattr(args, "html", None):
        html_path = Path(args.html)
        export_html(html_path, result)
        if not args.quiet:
            console.print(f"[bold green]Relatório HTML guardado em:[/] {html_path.resolve()}")

    if getattr(args, "markdown", None):
        md_path = Path(args.markdown)
        export_markdown(md_path, result)
        if not args.quiet:
            console.print(f"[bold green]Relatório Markdown guardado em:[/] {md_path.resolve()}")

    if args.max_error_rate is not None and result["total_requests"] > 0:
        non_ok = int(result["total_requests"]) - int(result["success_2xx"]) - int(result["redirect_3xx"])
        error_rate_pct = (non_ok / int(result["total_requests"])) * 100.0
        if error_rate_pct > args.max_error_rate:
            if not args.quiet:
                console.print(
                    f"\n[bold red]SLO falhou:[/] taxa de erro {error_rate_pct:.2f}% > limite {args.max_error_rate:.2f}%"
                )
            sys.exit(2)


if __name__ == "__main__":
    main()
