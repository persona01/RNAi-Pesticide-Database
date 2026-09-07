from __future__ import annotations

from collections import Counter
from itertools import product
import math
import re


_SPLIT_RE = re.compile(r"[;,]")


def _clean_text(value) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    if not text or text.upper() == "N/A":
        return ""
    return text


def _split_values(value) -> list[str]:
    text = _clean_text(value)
    if not text:
        return []
    return [part.strip() for part in _SPLIT_RE.split(text) if part.strip() and part.strip().upper() != "N/A"]


def _sort_unique(values: set[str]) -> list[str]:
    def _key(value: str):
        m = re.search(r"(\d+(?:\.\d+)?)", value)
        if m:
            return (0, float(m.group(1)), value.lower())
        return (1, value.lower())

    return sorted(values, key=_key)


def _parse_numeric_value(value):
    text = _clean_text(value)
    if not text:
        return None
    match = re.search(r"-?\d+(?:\.\d+)?", text.replace(",", ""))
    if not match:
        return None
    try:
        return float(match.group(0))
    except ValueError:
        return None


def _format_numeric_label(value: float) -> str:
    if float(value).is_integer():
        return str(int(value))
    return f"{value:.1f}".rstrip("0").rstrip(".")


def _build_numeric_axis(values: list[float], *, max_labels: int = 20, target_labels: int = 15):
    unique_values = sorted(set(values))
    if len(unique_values) <= max_labels:
        labels = [_format_numeric_label(value) for value in unique_values]
        label_map = {value: label for value, label in zip(unique_values, labels)}
        return labels, lambda value: label_map[value]

    min_value = min(unique_values)
    max_value = max(unique_values)
    step = max(1.0, math.ceil((max_value - min_value) / max(target_labels - 1, 1)))
    start = math.floor(min_value / step) * step
    end = math.ceil(max_value / step) * step

    ranges: list[tuple[float, float, str]] = []
    cursor = start
    while cursor <= end + 1e-9:
        upper = min(cursor + step, end)
        label = f"{_format_numeric_label(cursor)}-{_format_numeric_label(upper)}"
        ranges.append((cursor, upper, label))
        cursor += step

    def _assign(value: float) -> str:
        if value <= start:
            return ranges[0][2]
        if value >= end:
            return ranges[-1][2]
        index = int((value - start) // step)
        index = max(0, min(index, len(ranges) - 1))
        return ranges[index][2]

    return [label for _, _, label in ranges], _assign


def _to_heatmap(x_labels: list[str], y_labels: list[str], counts: Counter[tuple[str, str]]) -> dict:
    x_index = {label: idx for idx, label in enumerate(x_labels)}
    y_index = {label: idx for idx, label in enumerate(y_labels)}
    series = []

    for x_label in x_labels:
        for y_label in y_labels:
            xi = x_index[x_label]
            yi = y_index[y_label]
            series.append([xi, yi, counts.get((x_label, y_label), 0)])

    return {
        "xData": x_labels,
        "yData": y_labels,
        "seriesData": series,
    }


def _normalize_efficiency(value) -> str:
    text = _clean_text(value).lower()
    if not text:
        return "Other"
    if text.startswith("high"):
        return "High"
    if text.startswith("medium"):
        return "Medium"
    if text.startswith("low"):
        return "Low"
    return _clean_text(value)


def build_gene_pest_heatmap_summary(records: list[dict]) -> dict:
    order_gene_counts: Counter[tuple[str, str]] = Counter()

    for record in records:
        orders = _split_values(record.get("Pest Order")) or ["Other"]
        gene_types = _split_values(record.get("Gene Type")) or ["Other"]
        for order in orders:
            for gene_type in gene_types:
                order_gene_counts[(gene_type, order)] += 1

    gene_labels = _sort_unique({gene for gene, _ in order_gene_counts.keys()}) or ["Other"]
    order_labels = _sort_unique({order for _, order in order_gene_counts.keys()}) or ["Other"]
    order_view = _to_heatmap(gene_labels, order_labels, order_gene_counts)

    pest_views: dict[str, dict] = {}
    for order in order_labels:
        filtered = [record for record in records if order in (_split_values(record.get("Pest Order")) or ["Other"])]
        pest_counts: Counter[tuple[str, str]] = Counter()
        pest_labels_set: set[str] = set()
        gene_labels_set: set[str] = set()

        for record in filtered:
            pests = _split_values(record.get("Target Pest")) or ["Other"]
            gene_types = _split_values(record.get("Gene Type")) or ["Other"]
            for pest_name, gene_type in product(pests, gene_types):
                pest_counts[(pest_name, gene_type)] += 1
                pest_labels_set.add(pest_name)
                gene_labels_set.add(gene_type)

        pest_views[order] = _to_heatmap(
            _sort_unique(pest_labels_set) or ["Other"],
            _sort_unique(gene_labels_set) or ["Other"],
            pest_counts,
        )

    return {
        "typeHeatmap": {
            "orderView": order_view,
            "pestViews": pest_views,
        }
    }


def build_gc_len_heatmap_summary(records: list[dict]) -> dict:
    efficiency_labels_set: set[str] = {"Low", "Medium", "High"}
    gc_labels_set: set[str] = set()
    len_labels_set: set[str] = set()
    gc_counts: Counter[tuple[str, str]] = Counter()
    len_counts: Counter[tuple[str, str]] = Counter()
    gc_numeric_values: list[float] = []
    len_numeric_values: list[float] = []
    gc_numeric_points: list[tuple[float, str]] = []
    len_numeric_points: list[tuple[float, str]] = []
    gc_other_points: list[tuple[str, str]] = []
    len_other_points: list[tuple[str, str]] = []

    for record in records:
        efficiency = _normalize_efficiency(record.get("Knockdown Efficiency"))
        gc_value = _clean_text(record.get("GC Content"))
        len_value = _clean_text(record.get("RNA Length"))

        if gc_value:
            gc_numeric = _parse_numeric_value(gc_value)
            if gc_numeric is None:
                # GC Content is a percentage axis; non-numeric labels would
                # pollute the heatmap x-axis and cannot be ordered reliably.
                pass
            elif 0 <= gc_numeric <= 100:
                gc_numeric_values.append(gc_numeric)
                gc_numeric_points.append((gc_numeric, efficiency))
            else:
                # Invalid GC percentages are excluded from the GC heatmap.
                pass
            efficiency_labels_set.add(efficiency)
        if len_value:
            len_numeric = _parse_numeric_value(len_value)
            if len_numeric is None:
                len_other_points.append((len_value, efficiency))
                len_labels_set.add(len_value)
            else:
                len_numeric_values.append(len_numeric)
                len_numeric_points.append((len_numeric, efficiency))
            efficiency_labels_set.add(efficiency)

    efficiency_labels = [label for label in ("Low", "Medium", "High") if label in efficiency_labels_set]
    efficiency_labels.extend(sorted(label for label in efficiency_labels_set if label not in {"Low", "Medium", "High"}))

    if gc_numeric_points:
        gc_x_labels, gc_assign = _build_numeric_axis(gc_numeric_values)
        for value, efficiency in gc_numeric_points:
            gc_counts[(gc_assign(value), efficiency)] += 1
        if gc_other_points:
            for value, efficiency in gc_other_points:
                gc_counts[(value, efficiency)] += 1
                if value not in gc_x_labels:
                    gc_x_labels.append(value)
    else:
        gc_x_labels = _sort_unique(gc_labels_set) or ["Other"]
        for value, efficiency in gc_other_points:
            gc_counts[(value, efficiency)] += 1

    if len_numeric_points:
        len_x_labels, len_assign = _build_numeric_axis(len_numeric_values)
        for value, efficiency in len_numeric_points:
            len_counts[(len_assign(value), efficiency)] += 1
        if len_other_points:
            for value, efficiency in len_other_points:
                len_counts[(value, efficiency)] += 1
                if value not in len_x_labels:
                    len_x_labels.append(value)
    else:
        len_x_labels = _sort_unique(len_labels_set) or ["Other"]
        for value, efficiency in len_other_points:
            len_counts[(value, efficiency)] += 1

    return {
        "gcLenHeatmap": {
            "efficiencyData": efficiency_labels or ["Low", "Medium", "High"],
            "gcHeatmap": _to_heatmap(
                gc_x_labels or ["Other"],
                efficiency_labels or ["Low", "Medium", "High"],
                gc_counts,
            ),
            "lenHeatmap": _to_heatmap(
                len_x_labels or ["Other"],
                efficiency_labels or ["Low", "Medium", "High"],
                len_counts,
            ),
        }
    }
