#!/usr/bin/env python3
"""Build lightweight CSV and static HTML comparisons from native run artifacts."""

from __future__ import annotations

import argparse
import csv
import html
import json
import math
import re
import statistics
import sys
from pathlib import Path
from typing import Any, Sequence


ROOT = Path(__file__).resolve().parents[1]
NUMBER = re.compile(r"[-+]?(?:\d[\d,]*(?:\.\d+)?|\.\d+)")
CATEGORIES = [
    ("A", "Tool selection"),
    ("B", "Parameter precision"),
    ("C", "Multi-step chains"),
    ("D", "Restraint & refusal"),
    ("E", "Error recovery"),
    ("P", "Hard mode"),
]
COLORS = ["#4263eb", "#e8590c", "#2b8a3e", "#9c36b5", "#0b7285", "#d6336c"]
INDEX_FIELDS = [
    "recipe", "benchmark_profile", "benchmark_tool", "engine", "model", "source",
    "git_commit", "recipe_hash", "original_recipe",
    "tool_eval_run_id", "timestamp", "result_path",
]
SUMMARY_FIELDS = [
    "recipe", "benchmark_profile", "benchmark_suite", "benchmark_tool", "engine",
    "engine_version", "model", "source", "recipe_hash", "git_commit", "original_recipe",
    "tool_eval_run_id", "timestamp", "tool_score", "deployability",
    "primary_metric", "primary_score", "evaluated_items", "gsm8k_accuracy",
    "mmlu_accuracy", "ifeval_prompt_accuracy", "ifeval_instruction_accuracy",
    "spec_effective_tps", "spec_acceptance_rate", "spec_speedup",
    "passes", "partials", "fails", "scenario_count", "total_tokens",
    "token_efficiency", "median_turn_ms", "category_a", "category_b", "category_c",
    "category_d", "category_e", "category_p", "interactive_prefill_tps",
    "interactive_generation_tps", "interactive_ttft_ms", "max_aggregate_generation_tps",
    "max_aggregate_concurrency", "best_prefill_tps", "best_generation_tps", "ttft_ms",
    "concurrency", "result_path",
]
THROUGHPUT_FIELDS = [
    "recipe", "benchmark_profile", "recipe_hash", "tool_eval_run_id", "test",
    "depth", "requested_prompt_tokens", "requested_generation_tokens", "concurrency",
    "prompt_tokens", "generated_tokens", "prefill_tps",
    "generation_tps", "ttft_ms", "total_ms",
]
COMPARISON_FIELDS = [
    "recipe", "engine", "model", "recipe_hash", "profiles_measured", "last_tested",
    "privacy_routing_score", "tool_agent_score", "instruction_score", "reasoning_score",
    "interactive_c1_generation_tps", "interactive_c1_prefill_tps",
    "interactive_c1_ttft_ms", "interactive_max_aggregate_tps",
    "interactive_max_concurrency", "document_c1_generation_tps",
    "document_c1_prefill_tps", "document_c1_ttft_ms",
    "document_max_aggregate_tps", "document_max_concurrency",
    "spec_effective_tps", "spec_acceptance_rate", "spec_speedup",
]


class ReportError(RuntimeError):
    pass


def number(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        result = float(value)
    elif isinstance(value, str) and (match := NUMBER.search(value)):
        result = float(match.group().replace(",", ""))
    else:
        return None
    return result if math.isfinite(result) else None


def read_index(path: Path) -> list[dict[str, str]]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as exc:
        raise ReportError(f"cannot read index {path}: {exc}") from exc
    records = []
    for line_no, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ReportError(f"index line {line_no}: invalid JSON ({exc.msg})") from exc
        if not isinstance(item, dict):
            raise ReportError(f"index line {line_no}: expected an object")
        record = {}
        for key in INDEX_FIELDS:
            value = item.get(key, "")
            if value is None:
                value = ""
            if isinstance(value, bool) or not isinstance(value, (str, int, float)):
                raise ReportError(f"index line {line_no}: {key!r} must be scalar")
            record[key] = str(value)
        record["benchmark_profile"] = record["benchmark_profile"] or "privacy-routing"
        record["benchmark_tool"] = record["benchmark_tool"] or "tool-eval-bench"
        if not record["recipe"].strip():
            raise ReportError(f"index line {line_no}: missing recipe")
        records.append(record)
    return records


def find_report(value: str, index: Path, raw_dir: Path) -> Path | None:
    if not value:
        return None
    supplied = Path(value).expanduser()
    candidates = [supplied] if supplied.is_absolute() else [
        index.parent.parent / supplied, raw_dir / supplied, index.parent / supplied,
    ]
    return next((path.resolve() for path in candidates if path.is_file()), None)


def find_export(report: Path, raw_dir: Path) -> Path | None:
    raw_root = raw_dir.resolve()
    for parent in report.parents:
        candidate = parent / "tool-eval-export.json"
        if candidate.is_file():
            return candidate
        if parent == raw_root:
            break
    return None


def read_export(path: Path) -> dict[str, dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ReportError(f"cannot read export snapshot {path}: {exc}") from exc
    if not isinstance(data, list) or not all(isinstance(row, dict) for row in data):
        raise ReportError(f"export snapshot must be a JSON array: {path}")
    return {str(row["run_id"]): row for row in data if row.get("run_id") is not None}


def cells(line: str) -> list[str]:
    line = line.strip()
    return [part.strip() for part in line.strip("|").split("|")] if line.startswith("|") else []


def markdown_table(text: str, heading: str) -> tuple[list[str], list[list[str]]]:
    match = re.search(rf"(?im)^## {re.escape(heading)}\s*$", text)
    if not match:
        return [], []
    section = re.split(r"(?m)^#{1,6}\s+", text[match.end():], maxsplit=1)[0]
    rows = [row for line in section.splitlines() if (row := cells(line))]
    if not rows:
        return [], []
    header = [value.lower() for value in rows[0]]
    body = [
        row for row in rows[1:] if len(row) >= len(header)
        and not all(re.fullmatch(r":?-{3,}:?", value) for value in row)
    ]
    return header, body


def scalar(text: str, label: str) -> float | None:
    match = re.search(
        rf"(?im)^\s*-?\s*\*\*{re.escape(label)}:?\*\*:?\s*\**\s*~?\s*({NUMBER.pattern})",
        text,
    )
    return number(match.group(1)) if match else None


def parse_throughput(text: str) -> list[dict[str, Any]]:
    header, rows = markdown_table(text, "Throughput Metrics")
    if not header:
        header, rows = markdown_table(text, "Results")
    header = [name.replace("(t/s)", "t/s") for name in header]
    positions = {name: index for index, name in enumerate(header)}
    if not {"test", "pp t/s", "tg t/s", "ttft (ms)"}.issubset(positions):
        return []
    samples = []
    for row in rows:
        test = row[positions["test"]]
        concurrency = re.search(r"(?:^|\s)c(\d+)(?:\s|$)", test, re.I)
        depth = re.search(r"(?:^|\s)d(\d+)(?:\s|$)", test, re.I)
        requested = re.search(r"pp(\d+)\s+tg(\d+)", test, re.I)
        tokens = (
            re.search(r"([\d,]+)\s*\+\s*([\d,]+)", row[positions["tokens"]])
            if "tokens" in positions else None
        )
        samples.append({
            "test": test,
            "concurrency": int(concurrency.group(1)) if concurrency else 1,
            "depth": int(depth.group(1)) if depth else 0,
            "requested_prompt_tokens": int(requested.group(1)) if requested else None,
            "requested_generation_tokens": int(requested.group(2)) if requested else None,
            "prompt_tokens": int(tokens.group(1).replace(",", "")) if tokens else None,
            "generated_tokens": int(tokens.group(2).replace(",", "")) if tokens else None,
            "prefill_tps": number(row[positions["pp t/s"]]),
            "generation_tps": number(row[positions["tg t/s"]]),
            "ttft_ms": number(row[positions["ttft (ms)"]]),
            "total_ms": number(row[positions["total (ms)"]]) if "total (ms)" in positions else None,
        })
    return samples


def ratio_count(text: str, label: str) -> int | None:
    match = re.search(
        rf"(?im)^\s*-?\s*\*\*{re.escape(label)}:?\*\*:?\s*.*?\((\d[\d,]*)/(\d[\d,]*)\)",
        text,
    )
    return int(match.group(2).replace(",", "")) if match else None


def parse_spec(text: str) -> dict[str, float | None]:
    header, rows = markdown_table(text, "Results")
    positions = {name: index for index, name in enumerate(header)}
    values = lambda key: [
        parsed for row in rows if key in positions
        and (parsed := number(row[positions[key]])) is not None
    ]
    effective, acceptance, speedup = values("eff t/s"), values("α (accept)"), values("speedup")
    return {
        "spec_effective_tps": statistics.median(effective) if effective else None,
        "spec_acceptance_rate": statistics.median(acceptance) if acceptance else None,
        "spec_speedup": statistics.median(speedup) if speedup else None,
    }


def parse_markdown(path: Path) -> dict[str, Any]:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise ReportError(f"cannot read native report {path}: {exc}") from exc
    mode = re.search(r"(?im)^- \*\*Mode\*\*:\s*([^\n]+)", text)
    suite = mode.group(1).strip().lower() if mode else ""
    if not suite:
        if "# Speculative Decoding Benchmark" in text:
            suite = "spec"
        elif "## Throughput Metrics" in text and "Final Score" not in text:
            suite = "speed"
        else:
            suite = "tool"
    suite = {
        "spec-bench": "spec",
        "perf-legacy": "speed",
        "perf-legacy-only": "speed",
        "perf": "speed",
        "throughput-only": "speed",
    }.get(suite, suite)
    metrics: dict[str, Any] = {
        "artifact_failed": "No successful measurements recorded." in text,
        "benchmark_suite": suite,
        "tool_score": scalar(text, "Final Score"),
        "deployability": scalar(text, "Deployability"),
        "median_turn_ms": None,
        "passes": None, "partials": None, "fails": None, "scenario_count": None,
        "total_tokens": None, "token_efficiency": None, "engine_version": "",
        "categories": {}, "difficulty": {},
        "gsm8k_accuracy": None, "mmlu_accuracy": None,
        "ifeval_prompt_accuracy": None, "ifeval_instruction_accuracy": None,
        "evaluated_items": None, "primary_metric": "", "primary_score": None,
    }
    if suite == "gsm8k":
        metrics["gsm8k_accuracy"] = scalar(text, "Accuracy")
        metrics["evaluated_items"] = ratio_count(text, "Accuracy")
        metrics["primary_metric"], metrics["primary_score"] = "GSM8K accuracy (%)", metrics["gsm8k_accuracy"]
    elif suite == "mmlu":
        metrics["mmlu_accuracy"] = scalar(text, "Accuracy")
        metrics["evaluated_items"] = ratio_count(text, "Accuracy")
        metrics["primary_metric"], metrics["primary_score"] = "MMLU accuracy (%)", metrics["mmlu_accuracy"]
    elif suite == "ifeval":
        metrics["ifeval_prompt_accuracy"] = scalar(text, "Prompt-level Accuracy")
        metrics["ifeval_instruction_accuracy"] = scalar(text, "Instruction-level Accuracy")
        metrics["evaluated_items"] = ratio_count(text, "Prompt-level Accuracy")
        metrics["primary_metric"], metrics["primary_score"] = "IFEval prompt accuracy (%)", metrics["ifeval_prompt_accuracy"]
    median = re.search(r"(?i)median turn:\s*(" + NUMBER.pattern + r")\s*(ms|s)", text)
    if median:
        value = number(median.group(1))
        metrics["median_turn_ms"] = value * 1000 if value is not None and median.group(2).lower() == "s" else value

    header, rows = markdown_table(text, "Category Scores")
    if {"category", "percent"}.issubset(header):
        pos = {name: header.index(name) for name in ("category", "percent")}
        names = {label.lower(): key for key, label in CATEGORIES}
        for row in rows:
            key = names.get(row[pos["category"]].lower())
            value = number(row[pos["percent"]])
            if key and value is not None:
                metrics["categories"][key] = value

    header, rows = markdown_table(text, "Performance by Difficulty")
    if {"tier", "rate"}.issubset(header):
        pos = {name: header.index(name) for name in ("tier", "rate")}
        for row in rows:
            tier = re.search(r"\(([1-5])\)", row[pos["tier"]])
            value = number(row[pos["rate"]])
            if tier and value is not None:
                metrics["difficulty"][tier.group(1)] = value

    header, rows = markdown_table(text, "Scenario Results")
    if "status" in header:
        statuses = [row[header.index("status")].lower() for row in rows]
        metrics.update(
            passes=sum("pass" in value for value in statuses),
            partials=sum("partial" in value for value in statuses),
            fails=sum("fail" in value for value in statuses),
            scenario_count=len(statuses),
        )

    samples = parse_throughput(text)
    metrics["throughput_samples"] = samples
    prefill = [sample["prefill_tps"] for sample in samples if sample["prefill_tps"] is not None]
    generation = [sample for sample in samples if sample["generation_tps"] is not None]
    ttft = [sample["ttft_ms"] for sample in samples if sample["ttft_ms"] is not None]
    metrics["best_prefill_tps"] = max(prefill) if prefill else None
    if generation:
        best = max(generation, key=lambda sample: sample["generation_tps"])
        metrics["best_generation_tps"], metrics["concurrency"] = best["generation_tps"], best["concurrency"]
    else:
        metrics["best_generation_tps"], metrics["concurrency"] = None, None
    metrics["ttft_ms"] = min(ttft) if ttft else None
    interactive = [sample for sample in samples if sample["concurrency"] == 1 and sample["depth"] == 0]
    point = interactive[0] if interactive else None
    metrics["interactive_prefill_tps"] = point["prefill_tps"] if point else None
    metrics["interactive_generation_tps"] = point["generation_tps"] if point else None
    metrics["interactive_ttft_ms"] = point["ttft_ms"] if point else None
    metrics["max_aggregate_generation_tps"] = metrics["best_generation_tps"]
    metrics["max_aggregate_concurrency"] = metrics["concurrency"]
    metrics.update(parse_spec(text) if suite == "spec" else {
        "spec_effective_tps": None, "spec_acceptance_rate": None, "spec_speedup": None,
    })
    if suite == "tool":
        metrics["primary_metric"], metrics["primary_score"] = "Tool score", metrics["tool_score"]
        metrics["evaluated_items"] = metrics["scenario_count"]
    elif suite == "speed":
        metrics["primary_metric"] = "Interactive generation t/s"
        metrics["primary_score"] = metrics["interactive_generation_tps"]
    elif suite == "spec":
        metrics["primary_metric"] = "Median effective generation t/s"
        metrics["primary_score"] = metrics["spec_effective_tps"]
    return metrics


def merge_export(metrics: dict[str, Any], row: dict[str, Any]) -> None:
    mapping = {
        "final_score": "tool_score", "deployability": "deployability",
        "passes": "passes", "partials": "partials", "fails": "fails",
        "scenario_count": "scenario_count", "total_tokens": "total_tokens",
        "token_efficiency": "token_efficiency", "median_turn_ms": "median_turn_ms",
    }
    for source, target in mapping.items():
        value = number(row.get(source))
        if value is not None:
            metrics[target] = value
    engine = " ".join(
        str(row.get(key) or "").strip() for key in ("engine_name", "engine_version")
    ).strip()
    if engine:
        metrics["engine_version"] = engine
    categories = row.get("categories")
    if isinstance(categories, dict):
        for key, value in categories.items():
            parsed = number(value)
            if str(key).upper() in {name for name, _ in CATEGORIES} and parsed is not None:
                metrics["categories"][str(key).upper()] = parsed
    if metrics.get("benchmark_suite") in {"tool", "privacy"}:
        metrics["primary_score"] = metrics.get("tool_score")
        metrics["evaluated_items"] = metrics.get("scenario_count")


def summarize(records: Sequence[dict[str, str]], index: Path, raw_dir: Path) -> list[dict[str, Any]]:
    result, cache = [], {}
    for record in records:
        report = find_report(record["result_path"], index, raw_dir)
        if report is None:
            continue
        metrics = parse_markdown(report)
        if metrics.pop("artifact_failed"):
            continue
        if record["benchmark_profile"] == "privacy-routing":
            metrics["benchmark_suite"] = "privacy"
            metrics["primary_metric"] = "Privacy routing score"
        export = find_export(report, raw_dir)
        if export is not None:
            if export not in cache:
                cache[export] = read_export(export)
            if row := cache[export].get(record["tool_eval_run_id"]):
                merge_export(metrics, row)
        for key, _ in CATEGORIES:
            metrics[f"category_{key.lower()}"] = metrics["categories"].get(key)
        result.append({**record, **metrics})
    return result


def csv_value(value: Any) -> Any:
    return f"{value:g}" if isinstance(value, float) else value


def write_csv(path: Path, fields: Sequence[str], rows: Sequence[dict[str, Any]]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            for row in rows:
                writer.writerow({key: csv_value(row.get(key)) for key in fields})
    except OSError as exc:
        raise ReportError(f"cannot write CSV {path}: {exc}") from exc


def throughput_rows(rows: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    result = []
    for row in rows:
        identity = {key: row.get(key) for key in THROUGHPUT_FIELDS[:4]}
        result.extend({**identity, **sample} for sample in row["throughput_samples"])
    return result


def comparison_rows(rows: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault((row["recipe"], row["recipe_hash"]), []).append(row)

    def median(group: Sequence[dict[str, Any]], key: str) -> float | None:
        values = [value for row in group if (value := number(row.get(key))) is not None]
        return statistics.median(values) if values else None

    result = []
    for (recipe, recipe_hash), group in groups.items():
        latest = max(group, key=lambda row: row.get("timestamp", ""))
        profiles: dict[str, list[dict[str, Any]]] = {}
        for row in group:
            profiles.setdefault(row["benchmark_profile"], []).append(row)

        def latest_value(profile: str, key: str = "primary_score") -> float | None:
            candidates = profiles.get(profile, [])
            if not candidates:
                return None
            return number(max(candidates, key=lambda row: row.get("timestamp", "")).get(key))

        def profile_median(profile: str, key: str) -> float | None:
            return median(profiles.get(profile, []), key)

        def profile_concurrency(profile: str) -> int | None:
            values = [
                int(value) for row in profiles.get(profile, [])
                if (value := number(row.get("max_aggregate_concurrency"))) is not None
            ]
            return statistics.multimode(values)[0] if values else None

        result.append({
            "recipe": recipe,
            "engine": latest["engine"],
            "model": latest["model"],
            "recipe_hash": recipe_hash,
            "profiles_measured": len(profiles),
            "last_tested": max(row.get("timestamp", "") for row in group),
            "privacy_routing_score": latest_value("privacy-routing"),
            "tool_agent_score": latest_value("tool-agent"),
            "instruction_score": latest_value("instruction"),
            "reasoning_score": latest_value("reasoning"),
            "interactive_c1_generation_tps": profile_median("speed-interactive", "interactive_generation_tps"),
            "interactive_c1_prefill_tps": profile_median("speed-interactive", "interactive_prefill_tps"),
            "interactive_c1_ttft_ms": profile_median("speed-interactive", "interactive_ttft_ms"),
            "interactive_max_aggregate_tps": profile_median("speed-interactive", "max_aggregate_generation_tps"),
            "interactive_max_concurrency": profile_concurrency("speed-interactive"),
            "document_c1_generation_tps": profile_median("speed-document", "interactive_generation_tps"),
            "document_c1_prefill_tps": profile_median("speed-document", "interactive_prefill_tps"),
            "document_c1_ttft_ms": profile_median("speed-document", "interactive_ttft_ms"),
            "document_max_aggregate_tps": profile_median("speed-document", "max_aggregate_generation_tps"),
            "document_max_concurrency": profile_concurrency("speed-document"),
            "spec_effective_tps": latest_value("spec", "spec_effective_tps"),
            "spec_acceptance_rate": latest_value("spec", "spec_acceptance_rate"),
            "spec_speedup": latest_value("spec", "spec_speedup"),
        })
    return sorted(result, key=lambda row: (row["model"], row["recipe"], row["recipe_hash"]))


def display(value: Any) -> str:
    parsed = number(value)
    if parsed is None:
        return "—"
    return f"{int(parsed):,}" if parsed.is_integer() else f"{parsed:,.1f}"


def label(row: dict[str, Any]) -> str:
    suffix = f"@{row['recipe_hash'][:8]}" if row.get("recipe_hash") else ""
    profile = row.get("benchmark_profile", "default")
    return f"{row['recipe']}{suffix}{f' [{profile}]' if profile != 'default' else ''}"


def color(index: int) -> str:
    return COLORS[index % len(COLORS)]


def bar_svg(rows: Sequence[dict[str, Any]], key: str, title: str, percent: bool = False) -> str:
    data = [(index, row, number(row.get(key))) for index, row in enumerate(rows)]
    data = [item for item in data if item[2] is not None]
    if not data:
        return '<p class="empty">No data.</p>'
    maximum = max(100 if percent else 1, max(value for _, _, value in data))
    parts = [f'<svg viewBox="0 0 820 {42 + len(data) * 32}" aria-label="{html.escape(title)}">']
    for line, (index, row, value) in enumerate(data):
        y, width = 14 + line * 32, value / maximum * 500
        parts.append(
            f'<text x="225" y="{y + 15}" text-anchor="end">{html.escape(label(row)[:35])}</text>'
            f'<rect x="235" y="{y}" width="{width:.1f}" height="21" rx="3" style="fill:{color(index)}">'
            f'<title>{display(value)}</title></rect><text x="{243 + width:.1f}" y="{y + 15}">{display(value)}</text>'
        )
    return "".join(parts) + "</svg>"


def line_svg(rows: Sequence[dict[str, Any]], key: str, title: str, unit: str) -> str:
    series, x_values, y_values = [], set(), []
    for index, row in enumerate(rows):
        points = sorted(
            (int(sample["concurrency"]), number(sample.get(key)))
            for sample in row["throughput_samples"] if number(sample.get(key)) is not None
        )
        if points:
            series.append((index, row, points))
            x_values.update(x for x, _ in points)
            y_values.extend(y for _, y in points)
    if not series:
        return '<p class="empty">No sweep data.</p>'
    x_values = sorted(x_values)
    maximum, left, right, top, bottom = max(y_values) * 1.08 or 1, 62, 800, 24, 270
    x_at = lambda value: (left + right) / 2 if len(x_values) == 1 else left + x_values.index(value) / (len(x_values) - 1) * (right - left)
    y_at = lambda value: bottom - value / maximum * (bottom - top)
    height = 325 + len(series) * 18
    parts = [
        f'<svg viewBox="0 0 820 {height}" aria-label="{html.escape(title)}">',
        f'<path class="axis" d="M{left} {top}V{bottom}H{right}"/>',
        f'<text x="{left - 8}" y="{top + 4}" text-anchor="end">{display(maximum)}</text>',
        f'<text x="{left - 8}" y="{bottom + 4}" text-anchor="end">0</text>',
        f'<text x="430" y="305" text-anchor="middle">Concurrency · {html.escape(unit)}</text>',
    ]
    for value in x_values:
        parts.append(f'<text x="{x_at(value):.1f}" y="{bottom + 19}" text-anchor="middle">{value}</text>')
    for order, (index, row, points) in enumerate(series):
        shade = color(index)
        coords = " ".join(f"{x_at(x):.1f},{y_at(y):.1f}" for x, y in points)
        if len(points) > 1:
            parts.append(f'<polyline points="{coords}" style="stroke:{shade}"/>')
        for concurrency, value in points:
            parts.append(
                f'<circle cx="{x_at(concurrency):.1f}" cy="{y_at(value):.1f}" r="5" style="fill:{shade}">'
                f'<title>{html.escape(label(row))}, c{concurrency}: {display(value)}</title></circle>'
            )
        y = 326 + order * 18
        parts.append(
            f'<rect x="70" y="{y - 10}" width="11" height="11" style="fill:{shade}"/>'
            f'<text x="87" y="{y}">{html.escape(label(row)[:55])}</text>'
        )
    return "".join(parts) + "</svg>"


def scatter_svg(
    rows: Sequence[dict[str, Any]], x_key: str, y_key: str, x_title: str, y_title: str
) -> str:
    data = [
        (index, row, number(row.get(x_key)), number(row.get(y_key)))
        for index, row in enumerate(rows)
    ]
    data = [item for item in data if item[2] is not None and item[3] is not None]
    if not data:
        return '<p class="empty">No paired data.</p>'
    maximum = max(speed for _, _, _, speed in data) * 1.1 or 1
    parts = [
        f'<svg viewBox="0 0 820 350" aria-label="{html.escape(x_title)} versus {html.escape(y_title)}">',
        '<path class="axis" d="M58 20V305H800"/>',
        f'<text x="430" y="340" text-anchor="middle">{html.escape(x_title)}</text>',
        f'<text transform="translate(16 165) rotate(-90)" text-anchor="middle">{html.escape(y_title)}</text>',
    ]
    for index, row, score, speed in data:
        x, y = 58 + score / 100 * 742, 20 + (1 - speed / maximum) * 285
        parts.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="6" style="fill:{color(index)}">'
            f'<title>{html.escape(label(row))}: {display(score)}, {display(speed)} t/s</title></circle>'
            f'<text class="muted" x="{x + 9:.1f}" y="{y - 7:.1f}">{html.escape(label(row)[:26])}</text>'
        )
    return "".join(parts) + "</svg>"


def table(headers: Sequence[str], rows: Sequence[Sequence[str]], empty: str) -> str:
    body = ["<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows]
    if not body:
        body = [f'<tr><td class="empty" colspan="{len(headers)}">{html.escape(empty)}</td></tr>']
    return (
        '<div class="scroll"><table><thead><tr>'
        + "".join(f"<th>{html.escape(header)}</th>" for header in headers)
        + "</tr></thead><tbody>" + "".join(body) + "</tbody></table></div>"
    )


def heat(value: Any) -> str:
    parsed = number(value)
    if parsed is None:
        return "—"
    alpha = 0.08 + min(max(parsed, 0), 100) / 100 * 0.74
    foreground = "white" if parsed >= 68 else "#18212f"
    return f'<span class="heat" style="background:rgba(66,99,235,{alpha:.2f});color:{foreground}">{display(parsed)}</span>'


def summary_table(rows: Sequence[dict[str, Any]]) -> str:
    body = []
    for row in rows:
        path = str(row["result_path"])
        href = path[len("results/"):] if path.startswith("results/") else path
        body.append([
            html.escape(label(row)), html.escape(row["benchmark_suite"]), html.escape(row["engine"]),
            html.escape(row["primary_metric"] or "—"), display(row["primary_score"]),
            display(row["evaluated_items"]), display(row["interactive_generation_tps"]),
            display(row["max_aggregate_generation_tps"]),
            f'<a href="{html.escape(href, quote=True)}">native</a>',
        ])
    return table(
        ["Recipe", "Suite", "Engine", "Primary metric", "Score", "Items",
         "C1 generation t/s", "Max aggregate t/s", "Artifact"],
        body, "No benchmark records yet.",
    )


def comparison_table(rows: Sequence[dict[str, Any]]) -> str:
    body = [[
        html.escape(label(row)), html.escape(row["engine"]), html.escape(row["model"]),
        heat(row["privacy_routing_score"]), heat(row["tool_agent_score"]),
        heat(row["instruction_score"]), heat(row["reasoning_score"]),
        display(row["interactive_c1_generation_tps"]), display(row["interactive_c1_ttft_ms"]),
        display(row["document_c1_generation_tps"]), display(row["document_c1_ttft_ms"]),
        display(row["profiles_measured"]), html.escape(row["last_tested"]),
    ] for row in rows]
    return table(
        ["Recipe configuration", "Engine", "Model", "Privacy", "Tool agent",
         "Instruction", "Reasoning", "Interactive C1 t/s", "Interactive TTFT ms",
         "Document C1 t/s", "Document TTFT ms", "Profiles", "Last tested"],
        body, "No benchmark records yet.",
    )


def capability_table(rows: Sequence[dict[str, Any]]) -> str:
    return table(
        ["Recipe configuration", "Privacy routing", "Tool agent", "Instruction", "Reasoning"],
        [[html.escape(label(row)), heat(row["privacy_routing_score"]),
          heat(row["tool_agent_score"]), heat(row["instruction_score"]),
          heat(row["reasoning_score"])] for row in rows],
        "No capability results yet.",
    )


def speed_comparison_table(rows: Sequence[dict[str, Any]]) -> str:
    return table(
        ["Recipe configuration", "Interactive C1 generation t/s", "Interactive TTFT ms",
         "Interactive max aggregate t/s", "At c", "Document C1 prefill t/s",
         "Document C1 generation t/s", "Document TTFT ms", "Document max aggregate t/s", "At c"],
        [[html.escape(label(row)), display(row["interactive_c1_generation_tps"]),
          display(row["interactive_c1_ttft_ms"]), display(row["interactive_max_aggregate_tps"]),
          display(row["interactive_max_concurrency"]), display(row["document_c1_prefill_tps"]),
          display(row["document_c1_generation_tps"]), display(row["document_c1_ttft_ms"]),
          display(row["document_max_aggregate_tps"]), display(row["document_max_concurrency"])]
         for row in rows],
        "No speed results yet.",
    )


def spec_table(rows: Sequence[dict[str, Any]]) -> str:
    body = [[
        html.escape(label(row)), display(row["spec_effective_tps"]),
        display(row["spec_acceptance_rate"]), display(row["spec_speedup"]),
    ] for row in rows if number(row.get("spec_effective_tps")) is not None]
    return table(
        ["Recipe", "Median effective t/s", "Median acceptance %", "Median speedup"],
        body, "No speculative-decoding runs.",
    )


def heatmap(rows: Sequence[dict[str, Any]], key: str, columns: Sequence[tuple[str, str]]) -> str:
    body = [
        [html.escape(label(row))] + [heat(row[key].get(name)) for name, _ in columns]
        for row in rows if row.get(key)
    ]
    return table(["Recipe"] + [title for _, title in columns], body, f"No {key} data.")


def throughput_table(rows: Sequence[dict[str, Any]]) -> str:
    body = []
    for row in rows:
        for sample in row["throughput_samples"]:
            body.append([
                html.escape(label(row)), html.escape(sample["test"]),
                display(sample["concurrency"]),
                f'{display(sample["prompt_tokens"])} + {display(sample["generated_tokens"])}',
                display(sample["prefill_tps"]), display(sample["generation_tps"]),
                display(sample["ttft_ms"]), display(sample["total_ms"]),
            ])
    return table(
        ["Recipe", "Test", "Concurrency", "Prompt + generated tokens", "Prefill t/s",
         "Generation t/s", "TTFT ms", "Total ms"],
        body, "No throughput samples.",
    )


def provenance_table(rows: Sequence[dict[str, Any]]) -> str:
    return table(
        ["Recipe", "Original recipe", "Benchmark", "Runtime", "Model", "Timestamp", "Run ID"],
        [[html.escape(label(row)), html.escape(row.get("original_recipe") or "—"),
          html.escape(row["benchmark_tool"] or "—"),
          html.escape(row["engine_version"] or "—"),
          html.escape(row["model"]), html.escape(row["timestamp"]),
          html.escape(row["tool_eval_run_id"])] for row in rows],
        "No benchmark records yet.",
    )


def panel(title: str, content: str, full: bool = False) -> str:
    return f'<section class="panel{" full" if full else ""}"><h2>{html.escape(title)}</h2>{content}</section>'


def page_path(path: Path, name: str) -> Path:
    return path.with_name(f"{path.stem}-{name}{path.suffix}")


def write_document(
    path: Path, title: str, lede: str, content: str, links: Sequence[Path]
) -> None:
    css = """
body{margin:0;background:#f3f5f9;color:#18212f;font:14px/1.45 system-ui,sans-serif}
main{max-width:1380px;margin:auto;padding:32px 20px 56px}h1{margin:0}.lede,.empty,.muted{color:#667085}
nav{display:flex;gap:9px;flex-wrap:wrap;margin:18px 0}nav a{padding:7px 11px;background:#fff;border:1px solid #d8dee8;border-radius:7px;color:#274690;text-decoration:none}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;margin-top:16px}
.panel{margin-top:16px;padding:18px;background:#fff;border:1px solid #d8dee8;border-radius:11px}
.grid .panel{margin-top:0}.full{grid-column:1/-1}.panel h2{margin:0 0 14px;font-size:17px}
.scroll{overflow:auto}table{border-collapse:collapse;width:100%;white-space:nowrap}
th,td{padding:9px 10px;border-bottom:1px solid #e8ebf0;text-align:left}th{background:#f8f9fb;font-size:12px}
svg{display:block;width:100%;height:auto;min-width:560px}svg text{fill:#18212f;font:12px system-ui}
polyline{fill:none;stroke-width:2.5}.axis{fill:none;stroke:#98a2b3}
.heat{display:inline-block;min-width:42px;padding:4px 8px;border-radius:5px;text-align:right}
summary{cursor:pointer;font-weight:650}@media(max-width:900px){.grid{grid-template-columns:1fr}.full{grid-column:auto}}
"""
    names = ("Overview", "Capabilities", "Speed", "Runs")
    nav = "<nav>" + "".join(
        '<a href="' + html.escape(link.name, quote=True) + '"'
        + (' target="_blank"' if index else '') + f'>{name}</a>'
        for index, (name, link) in enumerate(zip(names, links))
    ) + "</nav>"
    document = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{html.escape(title)}</title><style>{css}</style></head><body><main>"
        f'<h1>{html.escape(title)}</h1><p class="lede">{html.escape(lede)}</p>'
        + nav + content + "</main></body></html>"
    )
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(document, encoding="utf-8")
    except OSError as exc:
        raise ReportError(f"cannot write HTML {path}: {exc}") from exc


def write_html(
    path: Path, rows: Sequence[dict[str, Any]], comparisons: Sequence[dict[str, Any]]
) -> list[Path]:
    samples = sum(len(row["throughput_samples"]) for row in rows)
    tool_rows = [row for row in rows if row["benchmark_suite"] in {"privacy", "tool"}]
    speed_runs = [row for row in rows if row["benchmark_profile"].startswith("speed-")]

    overview = (
        '<p class="lede">One row is one recipe content hash. Empty cells are unmeasured, not failures. Scores from different profiles are not averaged.</p>'
        + panel("Model comparison", comparison_table(comparisons), True)
        + '<div class="grid">'
        + panel("Role coverage", capability_table(comparisons))
        + panel("Interactive generation", bar_svg(comparisons, "interactive_c1_generation_tps", "Interactive C1 generation t/s"))
        + "</div>"
    )
    capabilities = (
        '<p class="lede">Each column keeps its own upstream score. No composite score is synthesized.</p>'
        + panel("Capability matrix", capability_table(comparisons), True)
        + '<div class="grid">'
        + panel("Privacy routing", bar_svg(comparisons, "privacy_routing_score", "Privacy routing", True))
        + panel("Tool agent", bar_svg(comparisons, "tool_agent_score", "Tool agent", True))
        + panel("Instruction following", bar_svg(comparisons, "instruction_score", "Instruction", True))
        + panel("Reasoning sample", bar_svg(comparisons, "reasoning_score", "Reasoning", True))
        + panel("Tool score vs interactive speed", scatter_svg(
            comparisons, "tool_agent_score", "interactive_c1_generation_tps",
            "Tool-agent score", "Interactive C1 generation t/s"), True)
        + "</div>"
        + panel("Tool category detail", heatmap(tool_rows, "categories", CATEGORIES), True)
    )
    speed = (
        '<p class="lede">C1 describes one user request. C&gt;1 is aggregate output throughput. Matching repeated runs use the median.</p>'
        + panel("Speed matrix", speed_comparison_table(comparisons), True)
        + '<div class="grid">'
        + panel("Interactive C1 generation", bar_svg(comparisons, "interactive_c1_generation_tps", "Interactive C1 generation t/s"))
        + panel("Interactive TTFT · lower is better", bar_svg(comparisons, "interactive_c1_ttft_ms", "Interactive C1 TTFT ms"))
        + panel("Document prefill", bar_svg(comparisons, "document_c1_prefill_tps", "Document C1 prefill t/s"))
        + panel("Document generation", bar_svg(comparisons, "document_c1_generation_tps", "Document C1 generation t/s"))
        + panel("Generation throughput vs concurrency", line_svg(speed_runs, "generation_tps", "Generation throughput", "generation t/s"), True)
        + panel("TTFT vs concurrency", line_svg(speed_runs, "ttft_ms", "TTFT", "ms · lower is better"), True)
        + "</div>"
        + panel("Speculative decoding", spec_table(comparisons), True)
        + panel("Throughput samples", throughput_table(speed_runs), True)
    )
    runs = (
        panel("All indexed runs", summary_table(rows), True)
        + panel("Run provenance", provenance_table(rows), True)
        + panel("All throughput samples", throughput_table(rows), True)
    )
    paths = [path, page_path(path, "capabilities"), page_path(path, "speed"), page_path(path, "runs")]
    lede = f"{len(comparisons)} configuration(s) · {len(rows)} run(s) · {samples} throughput sample(s)"
    write_document(paths[0], "Local LLM Model Comparison", lede, overview, paths)
    write_document(paths[1], "Model Capabilities", lede, capabilities, paths)
    write_document(paths[2], "Model Speed", lede, speed, paths)
    write_document(paths[3], "Benchmark Runs", lede, runs, paths)
    return paths


def arguments(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Compare indexed benchmark artifacts")
    parser.add_argument("--index", type=Path, default=ROOT / "results/index.jsonl")
    parser.add_argument("--raw-dir", type=Path, default=ROOT / "results/raw")
    parser.add_argument("--comparison-csv", type=Path, default=ROOT / "results/comparison.csv")
    parser.add_argument("--runs-csv", type=Path, default=ROOT / "results/runs.csv")
    parser.add_argument("--throughput-csv", type=Path, default=ROOT / "results/throughput.csv")
    parser.add_argument("--html", type=Path, default=ROOT / "results/report.html")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = arguments(argv)
    try:
        records = read_index(args.index)
        rows = summarize(records, args.index, args.raw_dir)
        comparisons = comparison_rows(rows)
        write_csv(args.comparison_csv, COMPARISON_FIELDS, comparisons)
        write_csv(args.runs_csv, SUMMARY_FIELDS, rows)
        samples = throughput_rows(rows)
        write_csv(args.throughput_csv, THROUGHPUT_FIELDS, samples)
        pages = write_html(args.html, rows, comparisons)
    except ReportError as exc:
        print(f"report: error: {exc}", file=sys.stderr)
        return 2
    skipped = len(records) - len(rows)
    if skipped:
        print(f"Skipped {skipped} indexed run(s) without a usable native result")
    print(f"Wrote {len(comparisons)} model configuration(s) to {args.comparison_csv}")
    print(f"Wrote {len(rows)} run row(s) to {args.runs_csv}")
    print(f"Wrote {len(samples)} throughput sample(s) to {args.throughput_csv}")
    print(f"Wrote static reports: {', '.join(str(page) for page in pages)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
