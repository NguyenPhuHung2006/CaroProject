from __future__ import annotations

import csv
from datetime import datetime
import json
from pathlib import Path
import re
import threading
from typing import Any

from core.statistics_charts import create_agent_summary_charts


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

    return match_rows, move_rows


def _build_agent_summary(simulation_data: dict[str, Any]):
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
    graph_dir: Path,
    agent_summary: list[dict[str, Any]],
) -> list[Path]:
    """Create aggregate charts from each agent's complete simulation summary."""
    return create_agent_summary_charts(graph_dir, agent_summary)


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


def _build_game_agent_summary(game_data: dict[str, Any]) -> list[dict[str, Any]]:
    """Build the same aggregate chart schema for a single human-involved game."""
    result = str(game_data.get("result", "Game unfinished")).strip().lower()
    if "draw" in result:
        outcomes = {"1": "draw", "2": "draw"}
    elif "player 1" in result and "win" in result:
        outcomes = {"1": "win", "2": "loss"}
    elif "player 2" in result and "win" in result:
        outcomes = {"1": "loss", "2": "win"}
    else:
        outcomes = {"1": "unfinished", "2": "unfinished"}

    summaries: list[dict[str, Any]] = []
    players = game_data.get("players", {})
    for player_id in ("1", "2"):
        player, _statistics, _moves, turns, total_time, average_time = (
            _game_player_decision_metrics(game_data, player_id)
        )
        outcome = outcomes[player_id]
        completed_games = 1 if outcome != "unfinished" else 0
        wins = 1 if outcome == "win" else 0
        draws = 1 if outcome == "draw" else 0
        losses = 1 if outcome == "loss" else 0
        summaries.append({
            "agent_id": int(player_id),
            "agent_name": player.get(
                "agent_name", players.get(player_id, {}).get("agent_name", f"Player {player_id}")
            ),
            "chart_label": (
                f"Player {player_id} — "
                f"{player.get('agent_name', f'Player {player_id}')}"
            ),
            "wins": wins,
            "losses": losses,
            "draws": draws,
            "games": completed_games,
            "score_rate_percent": (
                100.0 * (wins + 0.5 * draws) / completed_games
                if completed_games else None
            ),
            "total_moves": turns,
            "total_decision_time_seconds": total_time,
            "average_decision_time_seconds": average_time,
        })
    return summaries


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
        create_agent_summary_charts(
            graph_dir,
            _build_game_agent_summary(game_data),
        )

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
        "graphs/decision_time_analysis.png   Overall average decision time by player",
        "graphs/outcome_breakdown.png        Match outcomes and score rate by player",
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
    match_rows, move_rows = _build_report_rows(simulation_data)
    agent_summary = _build_agent_summary(simulation_data)
    graph_dir = report_dir / "graphs"

    # Matplotlib uses process-global state; serialize chart generation when two
    # interrupted simulations are exported concurrently during fast restarts.
    with _CHART_LOCK:
        _create_simulation_charts(graph_dir, agent_summary)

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
