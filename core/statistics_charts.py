from __future__ import annotations

from pathlib import Path
from typing import Any


_AGENT_COLORS = {
    1: "#2878B5",
    2: "#E07A32",
}
_OUTCOME_COLORS = {
    "wins": "#2E9D63",
    "draws": "#E3B341",
    "losses": "#D65353",
}
_EXTRA_COLORS = (
    "#7B61A8",
    "#269B91",
    "#B66A8A",
    "#788B42",
)


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError, OverflowError):
        return default


def _safe_float(value: Any, default: float | None = None) -> float | None:
    try:
        number = float(value)
        if number != number or number in (float("inf"), float("-inf")):
            return default
        return number
    except (TypeError, ValueError, OverflowError):
        return default


def _agent_color(agent_id: Any, index: int) -> str:
    numeric_id = _safe_int(agent_id, index + 1)
    if numeric_id in _AGENT_COLORS:
        return _AGENT_COLORS[numeric_id]
    return _EXTRA_COLORS[(index - 2) % len(_EXTRA_COLORS)]


def normalize_agent_summary(agent_summary: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Normalize CSV/exporter rows into the fields required by the charts."""
    normalized: list[dict[str, Any]] = []
    for index, row in enumerate(agent_summary):
        agent_id = row.get("agent_id", row.get("player_id", index + 1))
        name = str(row.get("agent_name") or row.get("player_name") or f"Agent {agent_id}")
        wins = _safe_int(row.get("wins"))
        losses = _safe_int(row.get("losses"))
        draws = _safe_int(row.get("draws", row.get("ties", 0)))
        games = _safe_int(row.get("games"), wins + losses + draws)
        if games <= 0:
            games = wins + losses + draws

        score_rate = _safe_float(row.get("score_rate_percent"))
        if score_rate is None and games > 0:
            score_rate = 100.0 * (wins + 0.5 * draws) / games

        average_time = _safe_float(row.get("average_decision_time_seconds"))
        total_moves = _safe_int(row.get("total_moves", row.get("turns")))
        total_time = _safe_float(row.get("total_decision_time_seconds"))
        if average_time is None and total_time is not None and total_moves > 0:
            average_time = total_time / total_moves

        label = row.get("chart_label")
        normalized.append({
            "agent_id": agent_id,
            "agent_name": name,
            "chart_label": str(label) if label else f"Agent {agent_id} — {name}",
            "wins": wins,
            "losses": losses,
            "draws": draws,
            "games": games,
            "score_rate_percent": score_rate,
            "average_decision_time_seconds": average_time,
        })

    normalized.sort(key=lambda item: (_safe_int(item["agent_id"], 10**9), str(item["agent_id"])))
    return normalized


def create_agent_summary_charts(
    graph_dir: Path,
    agent_summary: list[dict[str, Any]],
) -> list[Path]:
    """Create small, fixed-size aggregate runtime and outcome/score-rate charts.

    The canvas dimensions do not depend on the number of matches. Only the
    plotted values change as more games are collected.
    """
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    graph_dir = Path(graph_dir)
    graph_dir.mkdir(parents=True, exist_ok=True)
    normalized = normalize_agent_summary(agent_summary)

    # Dashboards and obsolete per-match charts are no longer part of the report.
    for obsolete_name in ("summary_dashboard.png", "match_length_analysis.png"):
        obsolete_path = graph_dir / obsolete_name
        if obsolete_path.exists():
            obsolete_path.unlink()

    if not normalized:
        return []

    created: list[Path] = []
    count = len(normalized)
    y_positions = np.arange(count)
    labels = [item["chart_label"] for item in normalized]
    role_colors = [
        _agent_color(item["agent_id"], index)
        for index, item in enumerate(normalized)
    ]

    # 1) Match outcomes and score rate. Use a fixed canvas and a narrow gap so
    #    the score-rate panel sits close to the outcomes panel on slides.
    figure, (outcome_axis, score_axis) = plt.subplots(
        1,
        2,
        figsize=(6.8, 2.3),
        gridspec_kw={"width_ratios": (1.25, 0.9)},
    )

    left = np.zeros(count, dtype=float)
    for key, title in (("wins", "Wins"), ("draws", "Draws"), ("losses", "Losses")):
        values = np.array([item[key] for item in normalized], dtype=float)
        bars = outcome_axis.barh(
            y_positions,
            values,
            left=left,
            height=0.52,
            color=_OUTCOME_COLORS[key],
            label=title,
        )
        for index, (bar, value, summary) in enumerate(zip(bars, values, normalized)):
            if value <= 0:
                continue
            percentage = 100.0 * value / summary["games"] if summary["games"] else 0.0
            label = f"{int(value)} ({percentage:.0f}%)" if percentage >= 18 else f"{int(value)}"
            outcome_axis.text(
                left[index] + value / 2.0,
                bar.get_y() + bar.get_height() / 2.0,
                label,
                ha="center",
                va="center",
                fontsize=6.2,
                color="white",
                fontweight="bold",
            )
        left += values

    outcome_axis.set_yticks(y_positions, labels)
    outcome_axis.invert_yaxis()
    outcome_axis.set_xlabel("Matches", fontsize=7.2, labelpad=2)
    outcome_axis.set_title("Match outcomes", fontsize=8.5, fontweight="bold", pad=5)
    outcome_axis.tick_params(axis="y", labelsize=6.5, pad=2)
    outcome_axis.tick_params(axis="x", labelsize=6.2, pad=1)
    outcome_axis.grid(axis="x", alpha=0.2, linewidth=0.5)
    outcome_axis.set_axisbelow(True)
    outcome_axis.legend(
        frameon=False,
        ncols=3,
        loc="lower center",
        bbox_to_anchor=(0.5, -0.39),
        fontsize=6.2,
        handlelength=0.9,
        handletextpad=0.35,
        columnspacing=0.75,
        borderaxespad=0.0,
    )
    max_outcomes = max((item["games"] for item in normalized), default=0)
    if max_outcomes > 0:
        outcome_axis.set_xlim(0, max_outcomes * 1.08)
    else:
        outcome_axis.text(
            0.5, 0.5, "Outcome data unavailable",
            ha="center", va="center", transform=outcome_axis.transAxes,
            fontsize=7, color="#64748B",
        )

    score_rates = [item["score_rate_percent"] for item in normalized]
    if any(value is not None for value in score_rates):
        for index, (score_rate, color) in enumerate(zip(score_rates, role_colors)):
            if score_rate is None:
                score_axis.text(
                    2.0, index, "N/A", va="center", ha="left", fontsize=7,
                    color="#64748B",
                )
                continue
            score_axis.barh(
                index,
                score_rate,
                height=0.52,
                color=color,
                alpha=0.88,
            )
            high_score = score_rate >= 85
            score_axis.text(
                score_rate - 1.8 if high_score else score_rate + 1.8,
                index,
                f"{score_rate:.1f}%",
                va="center",
                ha="right" if high_score else "left",
                fontsize=7,
                fontweight="bold",
                color="white" if high_score else "#1F2937",
            )
        score_axis.set_xlim(0, 100)
        score_axis.set_xticks([0, 50, 100])
        score_axis.grid(axis="x", alpha=0.2, linewidth=0.5)
    else:
        score_axis.text(
            0.5, 0.5, "Score rate unavailable",
            ha="center", va="center", transform=score_axis.transAxes,
            fontsize=7, color="#64748B",
        )
        score_axis.set_xlim(0, 100)

    # Agent names appear only once, on the left-hand outcome chart.
    score_axis.set_yticks([])
    score_axis.spines["left"].set_visible(False)
    score_axis.invert_yaxis()
    score_axis.set_xlabel("Score rate (%)", fontsize=7.2, labelpad=2)
    score_axis.set_title("Score rate", fontsize=8.5, fontweight="bold", pad=5)
    score_axis.tick_params(axis="y", left=False, labelleft=False)
    score_axis.tick_params(axis="x", labelsize=6.2, pad=1)
    score_axis.set_axisbelow(True)

    figure.suptitle("Outcome Breakdown & Score Rate", fontsize=9.5, fontweight="bold", y=0.98)
    # Reduced wspace makes the score-rate panel visually connect to the left
    # chart. Fixed margins + no tight bounding box keep identical PNG sizes.
    figure.subplots_adjust(
        left=0.245,
        right=0.985,
        top=0.79,
        bottom=0.30,
        wspace=0.02,
    )
    outcome_path = graph_dir / "outcome_breakdown.png"
    figure.savefig(
        outcome_path,
        dpi=150,
        format="png",
        facecolor="white",
        metadata={"Software": "CaroProject"},
    )
    plt.close(figure)
    created.append(outcome_path)

    # 2) One aggregate average runtime per agent. Match count changes only the
    #    values; the canvas dimensions remain fixed for every simulation size.
    average_times_ms = [
        value * 1000.0 if value is not None else None
        for value in (item["average_decision_time_seconds"] for item in normalized)
    ]
    valid_values = [value for value in average_times_ms if value is not None]
    figure, time_axis = plt.subplots(figsize=(5.8, 2.0))

    for index, (value, color) in enumerate(zip(average_times_ms, role_colors)):
        if value is None:
            time_axis.text(
                0.02, index, "N/A", transform=time_axis.get_yaxis_transform(),
                va="center", ha="left", fontsize=7, color="#64748B",
            )
            continue
        time_axis.barh(index, value, height=0.48, color=color, alpha=0.9)
        offset = max(max(valid_values, default=0.0) * 0.025, 0.01)
        time_axis.text(
            value + offset,
            index,
            f"{value:.3f} ms",
            va="center",
            ha="left",
            fontsize=7,
            fontweight="bold",
            color="#1F2937",
        )

    time_axis.set_yticks(y_positions, labels)
    time_axis.invert_yaxis()
    time_axis.set_xlabel("Average decision time (ms per move)", fontsize=7.2, labelpad=2)
    time_axis.set_title("Overall Average Runtime by Agent", fontsize=8.5, fontweight="bold", pad=5)
    time_axis.tick_params(axis="y", labelsize=6.8, pad=2)
    time_axis.tick_params(axis="x", labelsize=6.2, pad=1)
    time_axis.grid(axis="x", alpha=0.2, linewidth=0.5)
    time_axis.set_axisbelow(True)
    if valid_values:
        max_value = max(valid_values)
        time_axis.set_xlim(0, max_value * 1.28 if max_value > 0 else 1.0)
    else:
        time_axis.set_xlim(0, 1)
        time_axis.text(
            0.5, 0.5, "No decision-time data",
            ha="center", va="center", transform=time_axis.transAxes,
            fontsize=7, color="#64748B",
        )
    figure.subplots_adjust(left=0.30, right=0.98, top=0.80, bottom=0.25)
    decision_time_path = graph_dir / "decision_time_analysis.png"
    figure.savefig(
        decision_time_path,
        dpi=150,
        format="png",
        facecolor="white",
        metadata={"Software": "CaroProject"},
    )
    plt.close(figure)
    created.append(decision_time_path)

    return created
