from __future__ import annotations

import csv
from datetime import datetime
import json
from pathlib import Path
import re
import threading
from typing import Any


_CHART_LOCK = threading.Lock()


def _numbered_report_path(prefix: str, output_dir: str) -> Path:
    folder = Path(output_dir)
    folder.mkdir(parents=True, exist_ok=True)
    pattern = re.compile(rf"^{re.escape(prefix)}_(\d+)\.txt$")
    highest_index = -1
    for existing_path in folder.iterdir():
        match = pattern.match(existing_path.name)
        if match and existing_path.is_file():
            highest_index = max(highest_index, int(match.group(1)))
    candidate_index = highest_index + 1
    candidate = folder / f"{prefix}_{candidate_index}.txt"
    while candidate.exists():
        candidate_index += 1
        candidate = folder / f"{prefix}_{candidate_index}.txt"
    return candidate


def _numbered_simulation_folder(output_dir: str = "game_logs") -> Path:
    root = Path(output_dir)
    root.mkdir(parents=True, exist_ok=True)
    pattern = re.compile(r"^caro_simulation_(\d+)$")
    highest_index = -1
    for existing_path in root.iterdir():
        match = pattern.match(existing_path.name)
        if match and existing_path.is_dir():
            highest_index = max(highest_index, int(match.group(1)))
    next_index = highest_index + 1
    while True:
        candidate = root / f"caro_simulation_{next_index}"
        try:
            candidate.mkdir()
            return candidate
        except FileExistsError:
            next_index += 1


def _format_board_rows(board: list[list[int]], winning_line=None) -> list[str]:
    symbols = {0: ".", 1: "X", 2: "O"}
    winning_cells = set(winning_line or [])
    rows: list[str] = []
    for row_index, row in enumerate(board):
        formatted = []
        for col_index, value in enumerate(row):
            if winning_line is not None and (row_index, col_index) not in winning_cells:
                value = 0
            formatted.append(symbols.get(value, "?"))
        rows.append(" ".join(formatted))
    return rows


def _format_board_comparison(board: list[list[int]], winning_line=None) -> list[str]:
    winning_line = winning_line or []
    full_rows = _format_board_rows(board)
    winning_rows = _format_board_rows(board, winning_line=winning_line)
    column_width = max(len("FULL BOARD"), max((len(row) for row in full_rows), default=0))
    gap = "     "
    lines = [
        "FULL BOARD".ljust(column_width) + gap + "WINNING PIECES ONLY",
        "-" * column_width + gap + "-" * len("WINNING PIECES ONLY"),
    ]
    for full_row, winning_row in zip(full_rows, winning_rows):
        lines.append(full_row.ljust(column_width) + gap + winning_row)
    if not full_rows:
        lines.append("(No board recorded)")
    elif not winning_line:
        lines.append(" " * (column_width + len(gap)) + "(No winning sequence recorded)")
    return lines


def _json_default(value):
    if isinstance(value, (set, tuple)):
        return list(value)
    return repr(value)


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _safe_int(value, default=0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _safe_float(value, default=0.0) -> float:
    try:
        result = float(value)
        return result if result == result else default
    except (TypeError, ValueError):
        return default


def _duration_seconds(started_at: str, finished_at: str) -> float | None:
    try:
        start = datetime.fromisoformat(started_at)
        finish = datetime.fromisoformat(finished_at)
        return max(0.0, (finish - start).total_seconds())
    except (TypeError, ValueError):
        return None


def _agent_id_for_seat(match: dict[str, Any], seat: int) -> int:
    player_data = match.get("players", {}).get(str(seat), {})
    return _safe_int(player_data.get("agent_slot", seat), seat)


def _agent_name_for_id(agents: dict[str, Any], agent_id: int) -> str:
    agent_data = agents.get(str(agent_id), {})
    return str(agent_data.get("agent_name", f"Agent {agent_id}"))


def _build_report_rows(simulation_data: dict[str, Any]):
    """Build CSV rows. Player 1 is always the agent who made the first move."""
    agents = simulation_data.get("agents") or simulation_data.get("players", {})
    matches = simulation_data.get("matches", [])
    match_rows: list[dict[str, Any]] = []
    move_rows: list[dict[str, Any]] = []
    per_match_agent_metrics: list[dict[str, Any]] = []

    for match in matches:
        match_number = _safe_int(match.get("match_number"), len(match_rows) + 1)
        players = match.get("players", {})
        first_seat = _safe_int(match.get("starting_player"), 1)
        if first_seat not in (1, 2):
            first_seat = 1
        second_seat = 2 if first_seat == 1 else 1
        first_player = players.get(str(first_seat), {})
        second_player = players.get(str(second_seat), {})
        first_stats = first_player.get("statistics", {})
        second_stats = second_player.get("statistics", {})
        first_id = _agent_id_for_seat(match, first_seat)
        second_id = _agent_id_for_seat(match, second_seat)
        first_name = str(first_player.get("agent_name", _agent_name_for_id(agents, first_id)))
        second_name = str(second_player.get("agent_name", _agent_name_for_id(agents, second_id)))

        winner_player = match.get("winner_player")
        winner_agent_id = match.get("winner_agent_slot")
        if winner_player in (1, 2):
            winner_agent_id = _agent_id_for_seat(match, int(winner_player))
        elif winner_player == 0 or str(winner_agent_id).lower() == "draw":
            winner_agent_id = "draw"
        elif winner_agent_id is None:
            winner_agent_id = ""

        if winner_agent_id in (1, 2, "1", "2"):
            winner_agent_id = _safe_int(winner_agent_id)
            winner_agent_name = _agent_name_for_id(agents, winner_agent_id)
        elif str(winner_agent_id).lower() == "draw":
            winner_agent_id = "draw"
            winner_agent_name = "Draw"
        else:
            winner_agent_id = ""
            winner_agent_name = "Unfinished"

        move_count = _safe_int(match.get("move_count"), len(match.get("history", [])))
        duration = _duration_seconds(match.get("started_at", ""), match.get("finished_at", ""))
        first_turns = _safe_int(first_stats.get("turns"))
        second_turns = _safe_int(second_stats.get("turns"))
        first_total_time = _safe_float(first_stats.get("total_time_decide"))
        second_total_time = _safe_float(second_stats.get("total_time_decide"))

        row = {
            "match_number": match_number,
            "status": match.get("status", "unknown"),
            "winner_agent_name": winner_agent_name,
            "winner_agent_id": winner_agent_id,
            "start_first_agent_id": first_id,
            "total_moves_count": move_count,
            "duration_second": duration if duration is not None else "",
            "player_1_name": first_name,
            "player_1_id": first_id,
            "player_1_total_decision_time_second": first_total_time,
            "player_1_average_decision_time_second": first_total_time / first_turns if first_turns else 0.0,
            "player_2_name": second_name,
            "player_2_id": second_id,
            "player_2_total_decision_time_second": second_total_time,
            "player_2_average_decision_time_second": second_total_time / second_turns if second_turns else 0.0,
        }
        match_rows.append(row)

        role_metrics = {}
        for agent_id, player_data, stats in (
            (first_id, first_player, first_stats),
            (second_id, second_player, second_stats),
        ):
            turns = _safe_int(stats.get("turns"))
            total_time = _safe_float(stats.get("total_time_decide"))
            role_metrics[agent_id] = {
                "total_time": total_time,
                "turns": turns,
                "average_time": total_time / turns if turns else 0.0,
                "seat": first_seat if agent_id == first_id else second_seat,
            }
        per_match_agent_metrics.append({
            "match_number": match_number,
            "status": match.get("status", "unknown"),
            "winner_agent_id": winner_agent_id,
            "move_count": move_count,
            "agents": role_metrics,
        })

        # Move detail is unconditional: every legal move is preserved in this CSV.
        for move_index, move in enumerate(match.get("history", []), start=1):
            seat = _safe_int(move.get("player"), 0)
            agent_id = _agent_id_for_seat(match, seat) if seat in (1, 2) else ""
            player_data = players.get(str(seat), {}) if seat in (1, 2) else {}
            move_rows.append({
                "match_number": match_number,
                "move_number": move_index,
                "player": seat,
                "agent_id": agent_id,
                "agent_name": player_data.get("agent_name", "Unknown"),
                "row": _safe_int(move.get("row")) + 1,
                "column": _safe_int(move.get("col")) + 1,
                "decision_time_seconds": _safe_float(move.get("time_decide")),
                "statistics_json": json.dumps(move.get("stats", {}), ensure_ascii=False, default=_json_default),
            })

    return match_rows, move_rows, per_match_agent_metrics


def _build_agent_summary(simulation_data: dict[str, Any], match_rows: list[dict[str, Any]]):
    agents = simulation_data.get("agents") or simulation_data.get("players", {})
    scores = simulation_data.get("scores", {})
    summaries = []
    for agent_id in (1, 2):
        score = scores.get(str(agent_id), {})
        wins = _safe_int(score.get("wins"))
        losses = _safe_int(score.get("losses"))
        draws = _safe_int(score.get("ties", score.get("draws", 0)))
        games = wins + losses + draws
        total_turns = 0
        total_decision_time = 0.0
        for match in simulation_data.get("matches", []):
            for player_data in match.get("players", {}).values():
                if _safe_int(player_data.get("agent_slot")) == agent_id:
                    stats = player_data.get("statistics", {})
                    total_turns += _safe_int(stats.get("turns"))
                    total_decision_time += _safe_float(stats.get("total_time_decide"))

        agent_parameters = json.dumps(
            agents.get(str(agent_id), {}).get("parameters", {}),
            ensure_ascii=False,
            sort_keys=True,
            default=_json_default,
        )
        summaries.append({
            "agent_id": agent_id,
            "agent_name": _agent_name_for_id(agents, agent_id),
            "agent_key": agents.get(str(agent_id), {}).get("agent_key", ""),
            "agent_parameters": agent_parameters,
            "wins": wins,
            "losses": losses,
            "draws": draws,
            "games": games,
            "win_rate_percent": 100.0 * wins / games if games else 0.0,
            "score_rate_percent": 100.0 * (wins + 0.5 * draws) / games if games else 0.0,
            "total_moves": total_turns,
            "total_decision_time_seconds": total_decision_time,
            "average_decision_time_seconds": total_decision_time / total_turns if total_turns else 0.0,
        })
    return summaries


def _create_simulation_charts(
    simulation_data: dict[str, Any],
    graph_dir: Path,
    agent_summary: list[dict[str, Any]],
    match_rows: list[dict[str, Any]],
    per_match_metrics: list[dict[str, Any]],
) -> list[Path]:
    """Create outcome and per-match average decision-time charts."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    graph_dir.mkdir(parents=True, exist_ok=True)
    created: list[Path] = []
    role_colors = {1: "#2878B5", 2: "#E07A32"}
    outcome_colors = {"wins": "#2E9D63", "draws": "#E3B341", "losses": "#D65353"}
    labels = [f"Agent {item['agent_id']}\n{item['agent_name']}" for item in agent_summary]

    # Remove only charts that are no longer part of the report format.
    # summary_dashboard.png is now generated again below from the two charts.
    obsolete_path = graph_dir / "match_length_analysis.png"
    if obsolete_path.exists():
        obsolete_path.unlink()

    # Outcome chart: the legend is deliberately placed below the two agent rows.
    figure, ax = plt.subplots(figsize=(11, 6.2))
    y = np.arange(2)
    left = np.zeros(2)
    for key, title in (("wins", "Wins"), ("draws", "Draws"), ("losses", "Losses")):
        values = np.array([item[key] for item in agent_summary], dtype=float)
        bars = ax.barh(
            y,
            values,
            left=left,
            height=0.52,
            color=outcome_colors[key],
            label=title,
        )
        for index, (bar, value, summary) in enumerate(zip(bars, values, agent_summary)):
            if value > 0:
                percentage = 100.0 * value / summary["games"] if summary["games"] else 0.0
                ax.text(
                    left[index] + value / 2,
                    bar.get_y() + bar.get_height() / 2,
                    f"{int(value)} ({percentage:.1f}%)",
                    ha="center",
                    va="center",
                    fontsize=9,
                    color="white",
                    fontweight="bold",
                )
        left += values
    ax.set_yticks(y, labels)
    ax.invert_yaxis()
    ax.set_xlabel("Number of matches")
    ax.set_title("Outcome breakdown by agent identity")
    ax.legend(
        frameon=False,
        ncols=3,
        loc="upper center",
        bbox_to_anchor=(0.5, -0.17),
        borderaxespad=0.0,
    )
    ax.grid(axis="x", alpha=0.25)
    ax.set_axisbelow(True)
    figure.subplots_adjust(bottom=0.25, left=0.25)
    outcome_path = graph_dir / "outcome_breakdown.png"
    figure.savefig(outcome_path, dpi=190, bbox_inches="tight")
    plt.close(figure)
    created.append(outcome_path)

    # Decision-time chart: plot every match, but display only a small, evenly
    # spaced set of integer x-axis labels. This prevents overlap for long runs.
    figure, ax = plt.subplots(figsize=(14, 6.8))
    all_values: list[float] = []
    observed_match_numbers: set[int] = set()

    for agent_id in (1, 2):
        xs: list[int] = []
        ys: list[float] = []
        for item in per_match_metrics:
            metric = item["agents"].get(agent_id)
            if metric is not None and metric["turns"] > 0:
                match_number = _safe_int(item["match_number"])
                xs.append(match_number)
                ys.append(metric["average_time"] * 1000.0)
                observed_match_numbers.add(match_number)

        if xs:
            marker_interval = max(1, len(xs) // 35)
            ax.plot(
                xs,
                ys,
                marker="o",
                markevery=marker_interval,
                linewidth=1.8,
                markersize=4,
                color=role_colors[agent_id],
                label=f"Agent {agent_id} — {agent_summary[agent_id - 1]['agent_name']}",
            )
            all_values.extend(ys)
            mean_value = float(np.mean(ys))
            ax.axhline(
                mean_value,
                color=role_colors[agent_id],
                linestyle="--",
                alpha=0.45,
                label=f"Agent {agent_id} mean: {mean_value:.3f} ms",
            )

    # Prefer actual match numbers from the match table, falling back to the
    # recorded decision-time rows for incomplete or partially exported runs.
    match_numbers = sorted({
        _safe_int(row.get("match_number"))
        for row in match_rows
        if _safe_int(row.get("match_number")) > 0
    } or observed_match_numbers)
    if match_numbers:
        max_tick_labels = 11
        if len(match_numbers) <= max_tick_labels:
            tick_values = match_numbers
        else:
            tick_indices = np.linspace(
                0, len(match_numbers) - 1, num=max_tick_labels, dtype=int
            )
            tick_values = [match_numbers[index] for index in sorted(set(tick_indices))]
        ax.set_xticks(tick_values)
        ax.set_xticklabels([str(value) for value in tick_values], rotation=35, ha="right")
        if len(match_numbers) > 1:
            ax.set_xlim(match_numbers[0], match_numbers[-1])
        else:
            ax.set_xlim(match_numbers[0] - 0.5, match_numbers[0] + 0.5)

    ax.set_xlabel("Match number")
    ax.set_ylabel("Average decision time (milliseconds / move)")
    ax.set_title("Average decision time in each match")
    if all_values:
        ax.set_ylim(bottom=0)
        ax.legend(frameon=False, ncols=2, fontsize=9)
    else:
        ax.text(
            0.5,
            0.5,
            "No decision-time data",
            ha="center",
            va="center",
            transform=ax.transAxes,
        )
    ax.grid(alpha=0.25)
    ax.margins(x=0.02)
    figure.subplots_adjust(bottom=0.2, top=0.88, left=0.1, right=0.98)
    decision_time_path = graph_dir / "decision_time_analysis.png"
    figure.savefig(decision_time_path, dpi=190, bbox_inches="tight")
    plt.close(figure)
    created.append(decision_time_path)

    dashboard_path = _create_summary_dashboard(
        graph_dir,
        title="CARO SIMULATION SUMMARY",
    )
    if dashboard_path is not None:
        created.append(dashboard_path)

    return created


def _create_summary_dashboard(
    graph_dir: Path,
    title: str = "CARO GAME SUMMARY",
) -> Path | None:
    """Combine outcome_breakdown.png and decision_time_analysis.png vertically."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return None

    chart_files = (
        ("OUTCOME BREAKDOWN", graph_dir / "outcome_breakdown.png"),
        ("DECISION TIME ANALYSIS", graph_dir / "decision_time_analysis.png"),
    )
    if not all(path.is_file() for _label, path in chart_files):
        return None

    try:
        images = []
        for _label, path in chart_files:
            with Image.open(path) as source_image:
                images.append(source_image.convert("RGB"))
    except (OSError, ValueError):
        return None

    # Keep source charts readable and preserve their aspect ratios. A common
    # width makes the two panels align cleanly in the combined dashboard.
    target_width = min(max(image.width for image in images), 2400)
    resized_images = []
    for image in images:
        if image.width != target_width:
            target_height = max(1, round(image.height * target_width / image.width))
            image = image.resize(
                (target_width, target_height),
                Image.Resampling.LANCZOS,
            )
        resized_images.append(image)

    padding = 38
    title_height = 106
    section_height = 42
    panel_gap = 30
    panel_padding = 14
    panel_heights = [
        section_height + image.height + panel_padding * 2
        for image in resized_images
    ]
    canvas_width = target_width + padding * 2
    canvas_height = (
        title_height + sum(panel_heights) + panel_gap * (len(images) - 1) + padding
    )
    canvas = Image.new("RGB", (canvas_width, canvas_height), "#F2F4F8")
    draw = ImageDraw.Draw(canvas)

    try:
        from matplotlib import font_manager
        font_path = font_manager.findfont("DejaVu Sans")
        title_font = ImageFont.truetype(font_path, 34)
        section_font = ImageFont.truetype(font_path, 20)
    except (ImportError, OSError, RuntimeError):
        title_font = ImageFont.load_default()
        section_font = ImageFont.load_default()

    title_text = title
    title_bounds = draw.textbbox((0, 0), title_text, font=title_font)
    title_width = title_bounds[2] - title_bounds[0]
    draw.text(
        ((canvas_width - title_width) / 2, 28),
        title_text,
        fill="#1F2937",
        font=title_font,
    )

    current_y = title_height
    for (section_label, _path), image, panel_height in zip(
        chart_files, resized_images, panel_heights
    ):
        panel_x0 = padding - 5
        panel_y0 = current_y
        panel_x1 = canvas_width - padding + 5
        panel_y1 = current_y + panel_height
        draw.rounded_rectangle(
            (panel_x0, panel_y0, panel_x1, panel_y1),
            radius=18,
            fill="#FFFFFF",
            outline="#D8DEE8",
            width=2,
        )
        label_y = current_y + 10
        draw.text(
            (padding + 4, label_y),
            section_label,
            fill="#475569",
            font=section_font,
        )
        image_y = current_y + section_height + panel_padding
        canvas.paste(image, (padding, image_y))
        current_y += panel_height + panel_gap

    dashboard_path = graph_dir / "summary_dashboard.png"
    canvas.save(dashboard_path, format="PNG", optimize=True)
    for image in images:
        image.close()
    return dashboard_path


def _numbered_game_folder(output_dir: str = "game_logs") -> Path:
    """Create a numbered folder for a game involving at least one human player."""
    root = Path(output_dir)
    root.mkdir(parents=True, exist_ok=True)
    pattern = re.compile(r"^caro_game_(\d+)(?:\.txt)?$")
    highest_index = -1
    for existing_path in root.iterdir():
        match = pattern.match(existing_path.name)
        if match:
            highest_index = max(highest_index, int(match.group(1)))
    next_index = highest_index + 1
    while True:
        candidate = root / f"caro_game_{next_index}"
        try:
            candidate.mkdir()
            return candidate
        except FileExistsError:
            next_index += 1


def _game_player_decision_metrics(game_data: dict[str, Any], player_id: str):
    player = game_data.get("players", {}).get(player_id, {})
    statistics = player.get("statistics", {})
    history = game_data.get("history", [])
    player_moves = [
        move for move in history
        if str(move.get("player")) == player_id
    ]
    move_times = [
        _safe_float(move.get("time_decide"))
        for move in player_moves
        if move.get("time_decide") is not None
    ]
    total_time = _safe_float(statistics.get("total_time_decide"), sum(move_times))
    # Fall back to the move history when reading reports created by older builds.
    if total_time == 0.0 and move_times:
        total_time = sum(move_times)
    turns = _safe_int(statistics.get("turns"), len(player_moves))
    if turns == 0 and player_moves:
        turns = len(player_moves)
    average_time = total_time / turns if turns else 0.0
    return player, statistics, player_moves, turns, total_time, average_time


def _create_game_decision_chart(
    graph_dir: Path,
    game_data: dict[str, Any],
) -> Path | None:
    """Create a per-move decision-time chart for a human-involved game."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.ticker import FuncFormatter
    except ImportError:
        return None

    history = game_data.get("history", [])
    figure, axis = plt.subplots(figsize=(11.5, 5.4), constrained_layout=True)
    plotted = False
    player_names = {}
    for player_id in ("1", "2"):
        player = game_data.get("players", {}).get(player_id, {})
        player_names[player_id] = player.get("agent_name", f"Player {player_id}")
        x_values = []
        y_values = []
        for move_number, move in enumerate(history, start=1):
            if str(move.get("player")) != player_id:
                continue
            decision_time = move.get("time_decide")
            if decision_time is None:
                continue
            x_values.append(move_number)
            y_values.append(_safe_float(decision_time))
        if x_values:
            axis.plot(
                x_values,
                y_values,
                marker="o",
                markersize=5,
                linewidth=1.8,
                label=f"Player {player_id} — {player_names[player_id]}",
            )
            average = sum(y_values) / len(y_values)
            axis.axhline(average, linestyle="--", linewidth=1, alpha=0.65)
            axis.annotate(
                f"avg {average:.3f}s",
                xy=(x_values[-1], average),
                xytext=(-5, 5),
                textcoords="offset points",
                ha="right",
                fontsize=8,
            )
            plotted = True

    axis.set_title("Decision Time by Move", fontsize=14, fontweight="bold", pad=14)
    axis.set_xlabel("Move number")
    axis.set_ylabel("Decision time (seconds)")
    axis.yaxis.set_major_formatter(FuncFormatter(lambda value, _position: f"{value:.3f}"))
    axis.grid(axis="both", alpha=0.25)
    if plotted:
        axis.legend(loc="best", frameon=True)
        axis.margins(x=0.04)
    else:
        axis.text(
            0.5, 0.5, "No decision-time data recorded",
            ha="center", va="center", transform=axis.transAxes,
        )
    chart_path = graph_dir / "decision_time_analysis.png"
    figure.savefig(chart_path, dpi=190, bbox_inches="tight")
    plt.close(figure)
    return chart_path


def _create_game_outcome_chart(
    graph_dir: Path,
    game_data: dict[str, Any],
) -> Path | None:
    """Create a single-game outcome chart from each player's perspective."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.patches import Patch
    except ImportError:
        return None

    result = str(game_data.get("result", "Game unfinished")).strip().lower()
    if "draw" in result:
        outcomes = {"1": "Draw", "2": "Draw"}
    elif "player 1" in result and "win" in result:
        outcomes = {"1": "Win", "2": "Loss"}
    elif "player 2" in result and "win" in result:
        outcomes = {"1": "Loss", "2": "Win"}
    else:
        outcomes = {"1": "Unfinished", "2": "Unfinished"}

    colors = {
        "Win": "#2E9D63",
        "Draw": "#E3B341",
        "Loss": "#D65353",
        "Unfinished": "#8A94A6",
    }
    players = game_data.get("players", {})
    labels = [
        f"Player {player_id} — {players.get(player_id, {}).get('agent_name', f'Player {player_id}')}"
        for player_id in ("1", "2")
    ]

    figure, axis = plt.subplots(figsize=(11.5, 4.5))
    for y_position, player_id in enumerate(("1", "2")):
        outcome = outcomes[player_id]
        axis.barh(
            y_position,
            1,
            height=0.52,
            color=colors[outcome],
            edgecolor="white",
            linewidth=1.2,
        )
        axis.text(
            0.5,
            y_position,
            outcome.upper(),
            ha="center",
            va="center",
            color="white",
            fontsize=11,
            fontweight="bold",
        )

    axis.set_yticks([0, 1], labels)
    axis.invert_yaxis()
    axis.set_xlim(0, 1)
    axis.set_xticks([])
    axis.set_title("Outcome Breakdown — Single Game", fontsize=14, fontweight="bold", pad=14)
    axis.text(
        0.5,
        -0.18,
        "Outcome is shown from each player's perspective.",
        ha="center",
        va="top",
        transform=axis.transAxes,
        fontsize=9,
        color="#475569",
    )
    legend_handles = [
        Patch(facecolor=colors[name], label=name)
        for name in ("Win", "Draw", "Loss", "Unfinished")
    ]
    axis.legend(
        handles=legend_handles,
        frameon=False,
        ncols=4,
        loc="upper center",
        bbox_to_anchor=(0.5, -0.31),
    )
    axis.grid(False)
    figure.subplots_adjust(left=0.28, bottom=0.27, top=0.82)
    chart_path = graph_dir / "outcome_breakdown.png"
    figure.savefig(chart_path, dpi=190, bbox_inches="tight")
    plt.close(figure)
    return chart_path


def _save_human_game_report(game_data: dict[str, Any], output_dir: str) -> Path:
    """Write a polished report bundle for User-vs-User or User-vs-Agent games."""
    report_dir = _numbered_game_folder(output_dir)
    graph_dir = report_dir / "graphs"
    graph_dir.mkdir(parents=True, exist_ok=True)

    players = game_data.get("players", {})
    history = game_data.get("history", [])
    generated_at = datetime.now()
    started_at = game_data.get("started_at")
    finished_at = game_data.get("finished_at") or generated_at.isoformat(timespec="milliseconds")
    duration = _duration_seconds(started_at or "", finished_at)
    board_size = game_data.get("board_size", "N/A")

    player_metrics = {}
    for player_id in ("1", "2"):
        player, statistics, player_moves, turns, total_time, average_time = (
            _game_player_decision_metrics(game_data, player_id)
        )
        player_metrics[player_id] = {
            "player": player,
            "statistics": statistics,
            "moves": player_moves,
            "turns": turns,
            "total_time": total_time,
            "average_time": average_time,
        }

    # Keep the CSV focused on the full move-by-move record. All time values
    # are rounded to milliseconds so exported numeric values match the report.
    move_rows = []
    for move_number, move in enumerate(history, start=1):
        player_id = str(move.get("player", ""))
        player = players.get(player_id, {})
        decision_time = move.get("time_decide")
        move_rows.append({
            "move_number": move_number,
            "player_id": player_id,
            "player_name": player.get("agent_name", f"Player {player_id}"),
            "piece": "X" if player_id == "1" else "O" if player_id == "2" else "",
            "row": _safe_int(move.get("row")) + 1,
            "column": _safe_int(move.get("col")) + 1,
            "decision_time_seconds": (
                round(_safe_float(decision_time), 3) if decision_time is not None else ""
            ),
            "statistics_json": json.dumps(
                move.get("stats", {}), ensure_ascii=False, default=_json_default
            ),
        })
    _write_csv(
        report_dir / "move_history.csv",
        [
            "move_number", "player_id", "player_name", "piece", "row", "column",
            "decision_time_seconds", "statistics_json",
        ],
        move_rows,
    )

    # Serialize with simulation chart generation because Matplotlib keeps
    # process-global state and interrupted reports may be written in parallel.
    with _CHART_LOCK:
        _create_game_decision_chart(graph_dir, game_data)
        _create_game_outcome_chart(graph_dir, game_data)
        _create_summary_dashboard(graph_dir, title="CARO GAME SUMMARY")

    width = 88
    lines = [
        "CARO / GOMOKU GAME REPORT",
        "=" * width,
        f"Generated at: {generated_at.isoformat(timespec='milliseconds')}",
        f"Game status: {'Completed' if game_data.get('result') not in (None, 'Game unfinished') else 'Unfinished'}",
        "",
        "GAME OVERVIEW",
        "-" * width,
        f"Board size: {board_size} x {board_size}",
        f"Consecutive pieces to win: {game_data.get('win_length', 'N/A')}",
        f"Total moves: {len(history)}",
        f"Started at: {started_at or 'N/A'}",
        f"Finished at: {game_data.get('finished_at') or 'Not finished'}",
        f"Game duration: {duration:.3f}s" if duration is not None else "Game duration: N/A",
        "",
        "GAME RESULT",
        "-" * width,
        str(game_data.get("result", "Game unfinished")),
        "",
        "PLAYER PERFORMANCE",
        "-" * width,
    ]

    for player_id in ("1", "2"):
        metrics = player_metrics[player_id]
        player = metrics["player"]
        is_human = bool(player.get("is_human")) or player.get("agent_key") == "user"
        piece = "X" if player_id == "1" else "O"
        lines.extend([
            f"PLAYER {player_id} — {player.get('agent_name', f'Player {player_id}')} ({piece})",
            f"  Total decision time: {metrics['total_time']:.3f}s",
            f"  Average decision time: {metrics['average_time']:.3f}s/move",
        ])
        if not is_human:
            parameters = player.get("parameters", {})
            accumulated_stats = metrics["statistics"].get("accumulated_stats", {})
            lines.append(f"  Parameters: {parameters}")
            if accumulated_stats:
                lines.append(f"  Accumulated agent statistics: {accumulated_stats}")
        lines.append("")

    lines.extend([
        "MOVE HISTORY",
        "-" * width,
        f"{'Move':>4}  {'Player':<31} {'Piece':<5} {'Position':<14} {'Decision time':>16}",
        "-" * width,
    ])
    if not history:
        lines.append("No moves have been made.")
    else:
        for move_number, move in enumerate(history, start=1):
            player_id = str(move.get("player", ""))
            player = players.get(player_id, {})
            player_name = str(player.get("agent_name", f"Player {player_id}"))
            player_label = f"Player {player_id} — {player_name}"
            piece = "X" if player_id == "1" else "O" if player_id == "2" else "?"
            position = f"({ _safe_int(move.get('row')) + 1}, {_safe_int(move.get('col')) + 1})"
            decision_time = move.get("time_decide")
            time_label = f"{_safe_float(decision_time):.3f}s" if decision_time is not None else "N/A"
            lines.append(
                f"{move_number:>4}  {player_label:<31.31} {piece:<5} {position:<14} {time_label:>16}"
            )
            move_stats = move.get("stats", {})
            if move_stats:
                lines.append(f"      Agent statistics: {move_stats}")

    lines.extend([
        "",
        "FINAL BOARD COMPARISON",
        "-" * width,
    ])
    lines.extend(_format_board_comparison(
        game_data.get("board", []), game_data.get("winning_line", [])
    ))
    lines.extend([
        "",
        "GENERATED FILES",
        "-" * width,
        "game_report.txt       This report",
        "move_history.csv      Complete move-by-move history",
        "graphs/decision_time_analysis.png   Decision time for each move",
        "graphs/outcome_breakdown.png        Outcome from each player's perspective",
        "graphs/summary_dashboard.png        Combined outcome and decision-time charts",
    ])

    (report_dir / "game_report.txt").write_text("\n".join(lines), encoding="utf-8")
    return report_dir


def save_game(game_data: dict[str, Any], output_dir: str = "game_logs") -> Path:
    """Save one game, using a report bundle only when a human is participating."""
    players = game_data.get("players", {})
    has_human = any(
        bool(player.get("is_human"))
        or str(player.get("agent_key", "")).lower() == "user"
        or str(player.get("agent_name", "")).lower() == "user"
        for player in players.values()
    )
    if has_human:
        return _save_human_game_report(game_data, output_dir)

    # Preserve the previous single-file format for Agent-vs-Agent normal games.
    path = _numbered_report_path("caro_game", output_dir)
    lines = [
        "CARO / GOMOKU GAME REPORT",
        "=" * 72,
        f"Saved at: {datetime.now().isoformat(timespec='seconds')}",
        "",
        "BOARD",
        "-" * 72,
        f"Board size: {game_data['board_size']} x {game_data['board_size']}",
        f"Consecutive pieces to win: {game_data['win_length']}",
        "",
        "PLAYERS",
        "-" * 72,
    ]
    for player_id in ("1", "2"):
        player = players[player_id]
        lines.extend([
            f"Player {player_id}: {player['agent_name']}",
            f"Parameters: {player.get('parameters', {})}",
            f"Statistics: {player.get('statistics', {})}",
            "",
        ])
    lines.extend(["RESULT", "-" * 72, game_data.get("result", "Game unfinished"), ""])
    lines.extend(["MOVE HISTORY", "-" * 72])
    for index, move in enumerate(game_data.get("history", []), start=1):
        lines.append(
            f"{index:>3}. Player {move['player']} -> row={move['row'] + 1}, "
            f"col={move['col'] + 1} | time_decide={move.get('time_decide', 'N/A')} | "
            f"stats={move.get('stats', {})}"
        )
    if not game_data.get("history"):
        lines.append("No moves have been made.")
    lines.extend(["", "FINAL BOARD COMPARISON", "-" * 72])
    lines.extend(_format_board_comparison(
        game_data.get("board", []), game_data.get("winning_line", [])
    ))
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def save_simulation(simulation_data: dict[str, Any], output_dir: str = "game_logs") -> Path:
    """Write TXT, CSV and graph output for one simulation."""
    report_dir = _numbered_simulation_folder(output_dir)
    generated_at = datetime.now().isoformat(timespec="milliseconds")
    agents = simulation_data.get("agents") or simulation_data.get("players", {})
    match_rows, move_rows, per_match_metrics = _build_report_rows(simulation_data)
    agent_summary = _build_agent_summary(simulation_data, match_rows)
    graph_dir = report_dir / "graphs"

    # Matplotlib uses process-global state; serialize chart generation when two
    # interrupted simulations are exported concurrently during fast restarts.
    with _CHART_LOCK:
        graph_paths = _create_simulation_charts(
            simulation_data, graph_dir, agent_summary, match_rows, per_match_metrics
        )

    _write_csv(
        report_dir / "matches.csv",
        [
            "match_number", "status", "winner_agent_name", "winner_agent_id",
            "start_first_agent_id", "total_moves_count", "duration_second",
            "player_1_name", "player_1_id", "player_1_total_decision_time_second",
            "player_1_average_decision_time_second", "player_2_name", "player_2_id",
            "player_2_total_decision_time_second", "player_2_average_decision_time_second",
        ],
        match_rows,
    )
    _write_csv(
        report_dir / "agent_summary.csv",
        [
            "agent_id", "agent_name", "agent_key", "agent_parameters",
            "wins", "losses", "draws", "games", "win_rate_percent", "score_rate_percent", "total_moves",
            "total_decision_time_seconds", "average_decision_time_seconds",
        ],
        agent_summary,
    )
    _write_csv(
        report_dir / "move_history.csv",
        [
            "match_number", "move_number", "player", "agent_id", "agent_name",
            "row", "column", "decision_time_seconds", "statistics_json",
        ],
        move_rows,
    )

    scores = simulation_data.get("scores", {})
    target_games = simulation_data.get("num_games", len(match_rows))
    completed_games = simulation_data.get("completed_games", len(match_rows))
    lines = [
        "CARO / GOMOKU SIMULATION REPORT",
        "=" * 88,
        f"Generated at: {generated_at}",
        f"Simulation status: {simulation_data.get('status', 'unknown')}",
        f"Games requested: {target_games}",
        f"Completed games: {completed_games}",
        f"Match records stored: {len(match_rows)}",
        "",
        "BOARD AND SIMULATION SETTINGS",
        "-" * 88,
        f"Board size: {simulation_data.get('board_size', 'N/A')} x {simulation_data.get('board_size', 'N/A')}",
        f"Consecutive pieces to win: {simulation_data.get('win_length', 'N/A')}",
        f"Automatic bot moves / next matches: {'Yes' if simulation_data.get('automatic', True) else 'No'}",
        f"Alternate agents between matches: {'Yes' if simulation_data.get('alternate_agents', False) else 'No'}",
        "  Schedule: odd-numbered matches use the original assignment; even-numbered matches swap Agent 1 and Agent 2." if simulation_data.get("alternate_agents", False) else "  Schedule: each agent remains on its initially selected player side.",
        "",
        "AGENTS (IDENTITY IS PRESERVED WHEN SEATS ARE SWAPPED)",
        "-" * 88,
    ]
    for agent in agent_summary:
        agent_data = agents.get(str(agent["agent_id"]), {})
        lines.extend([
            f"Agent {agent['agent_id']}: {agent['agent_name']}",
            f"  Key: {agent.get('agent_key', '')}",
            f"  Parameters: {agent_data.get('parameters', {})}",
        ])

    lines.extend([
        "",
        "AGGREGATE RESULTS BY AGENT",
        "-" * 88,
        f"{'Agent':<28} {'W':>5} {'D':>5} {'L':>5} {'Win rate':>12} {'Score rate':>12} {'Avg ms/move':>14}",
        "-" * 88,
    ])
    for agent in agent_summary:
        lines.append(
            f"Agent {agent['agent_id']} - {agent['agent_name']:<18} "
            f"{agent['wins']:>5} {agent['draws']:>5} {agent['losses']:>5} "
            f"{agent['win_rate_percent']:>11.2f}% {agent['score_rate_percent']:>11.2f}% "
            f"{agent['average_decision_time_seconds'] * 1000.0:>13.3f}"
        )
    lines.extend([
        "",
        "Metric definitions:",
        "  Win rate = wins / completed games x 100% (draws are not counted as wins).",
        "  Score rate = (wins + 0.5 x draws) / completed games x 100%.",
        "  Average ms/move = total agent decision time / that agent's number of moves.",
        "",
        "MATCH-BY-MATCH RESULTS",
        "=" * 88,
    ])

    match_lookup = {item["match_number"]: item for item in simulation_data.get("matches", [])}
    for row in match_rows:
        match = match_lookup.get(_safe_int(row["match_number"]), {})
        players = match.get("players", {})
        first_seat = _safe_int(match.get("starting_player"), 1)
        if first_seat not in (1, 2):
            first_seat = 1
        second_seat = 2 if first_seat == 1 else 1
        first_data = players.get(str(first_seat), {})
        second_data = players.get(str(second_seat), {})
        first_stats = first_data.get("statistics", {})
        second_stats = second_data.get("statistics", {})
        lines.extend([
            "",
            f"MATCH #{row['match_number']}  |  {str(row['status']).upper()}",
            "-" * 88,
            f"Winner: {row['winner_agent_name']} (Agent ID: {row['winner_agent_id']})",
            f"Starting agent: Agent {row['start_first_agent_id']} — {row['player_1_name']}",
            f"Total moves: {row['total_moves_count']}",
            f"Duration: {row['duration_second']} seconds" if row["duration_second"] != "" else "Duration: N/A",
            f"Player 1: Agent {row['player_1_id']} — {row['player_1_name']}",
            f"  Total decision time: {row['player_1_total_decision_time_second']:.6f}s",
            f"  Average decision time: {row['player_1_average_decision_time_second'] * 1000.0:.3f}ms/move",
            f"  Accumulated statistics (sum across turns): {first_stats.get('accumulated_stats', {})}",
            f"Player 2: Agent {row['player_2_id']} — {row['player_2_name']}",
            f"  Total decision time: {row['player_2_total_decision_time_second']:.6f}s",
            f"  Average decision time: {row['player_2_average_decision_time_second'] * 1000.0:.3f}ms/move",
            f"  Accumulated statistics (sum across turns): {second_stats.get('accumulated_stats', {})}",
            "",
            "Final board comparison:",
        ])
        lines.extend("  " + row_text for row_text in _format_board_comparison(
            match.get("board", []), match.get("winning_line", [])
        ))

    lines.extend(["", "END OF REPORT"])
    (report_dir / "simulation_report.txt").write_text("\n".join(lines), encoding="utf-8")
    return report_dir
