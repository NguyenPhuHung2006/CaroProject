from __future__ import annotations

from datetime import datetime
from pathlib import Path
import re
from typing import Any


def _numbered_report_path(prefix: str, output_dir: str) -> Path:
    """Return the next unused ``<prefix>_<number>.txt`` path."""
    folder = Path(output_dir)
    folder.mkdir(parents=True, exist_ok=True)
    pattern = re.compile(rf"^{re.escape(prefix)}_(\d+)\.txt$")
    highest_index = -1

    for existing_path in folder.iterdir():
        match = pattern.match(existing_path.name)
        if match and existing_path.is_file():
            highest_index = max(highest_index, int(match.group(1)))

    next_index = highest_index + 1
    candidate = folder / f"{prefix}_{next_index}.txt"
    while candidate.exists():
        next_index += 1
        candidate = folder / f"{prefix}_{next_index}.txt"
    return candidate


def _format_board_rows(board: list[list[int]], winning_line=None) -> list[str]:
    """Format a board, optionally hiding pieces outside the winning sequence."""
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
    """Render the full board and winning pieces only, in aligned columns."""
    winning_line = winning_line or []
    full_rows = _format_board_rows(board)
    winning_rows = _format_board_rows(board, winning_line=winning_line)
    column_width = max(
        len("FULL BOARD"), max((len(row) for row in full_rows), default=0)
    )
    gap = "     "

    lines = [
        "FULL BOARD".ljust(column_width) + gap + "WINNING PIECES ONLY",
        "-" * max(column_width, len("FULL BOARD"))
        + gap + "-" * len("WINNING PIECES ONLY"),
    ]
    for full_row, winning_row in zip(full_rows, winning_rows):
        lines.append(full_row.ljust(column_width) + gap + winning_row)

    if not full_rows:
        lines.append("(No board recorded)")
    elif not winning_line:
        lines.append(" " * (column_width + len(gap)) + "(No winning sequence recorded)")
    return lines


def save_game(game_data: dict[str, Any], output_dir: str = "game_logs") -> Path:
    """Save one normal game, including settings, statistics, and board views."""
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
        player = game_data["players"][player_id]
        lines.extend([
            f"Player {player_id}: {player['agent_name']}",
            f"Parameters: {player.get('parameters', {})}",
            f"Statistics: {player.get('statistics', {})}",
            "",
        ])

    lines.extend(["RESULT", "-" * 72, game_data.get("result", "Game unfinished"), ""])
    if game_data.get("store_detailed_log", True):
        lines.extend(["MOVE HISTORY", "-" * 72])
        for index, move in enumerate(game_data.get("history", []), start=1):
            lines.append(
                f"{index:>3}. Player {move['player']} -> row={move['row'] + 1}, "
                f"col={move['col'] + 1} | time_decide={move.get('time_decide', 'N/A')} | "
                f"stats={move.get('stats', {})}"
            )
        if not game_data.get("history"):
            lines.append("No moves have been made.")
    else:
        lines.extend([
            "MOVE HISTORY",
            "-" * 72,
            "Not stored (disabled in the game settings).",
        ])

    lines.extend(["", "FINAL BOARD COMPARISON", "-" * 72])
    lines.extend(_format_board_comparison(
        game_data.get("board", []), game_data.get("winning_line", [])
    ))
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def save_simulation(simulation_data: dict[str, Any], output_dir: str = "game_logs") -> Path:
    """Save a complete or interrupted bot-vs-bot batch in one TXT report."""
    path = _numbered_report_path("caro_simulation", output_dir)
    scores = simulation_data["scores"]
    players = simulation_data["players"]
    records = simulation_data.get("matches", [])
    target_games = simulation_data.get("num_games", len(records))
    completed_games = simulation_data.get("completed_games", len(records))
    store_detailed_log = bool(simulation_data.get("store_detailed_log", True))

    lines = [
        "CARO / GOMOKU SIMULATION REPORT",
        "=" * 78,
        f"Saved at: {datetime.now().isoformat(timespec='seconds')}",
        f"Simulation status: {simulation_data.get('status', 'unknown')}",
        f"Games requested: {target_games}",
        f"Completed games: {completed_games}",
        f"Match records stored: {len(records)}",
        "",
        "BOARD SETTINGS",
        "-" * 78,
        f"Board size: {simulation_data['board_size']} x {simulation_data['board_size']}",
        f"Consecutive pieces to win: {simulation_data['win_length']}",
        f"Automatic: {'Yes' if simulation_data.get('automatic', simulation_data.get('auto_start_next_match', True)) else 'No (press Enter between bot moves and matches)'}",
        f"Store detailed log: {'Yes' if store_detailed_log else 'No'}",
        "",
        "AGENTS AND TOTAL RESULTS",
        "-" * 78,
    ]

    for player_id in (1, 2):
        player = players[str(player_id)]
        score = scores[str(player_id)]
        lines.extend([
            f"Player {player_id}: {player['agent_name']}",
            f"Parameters: {player.get('parameters', {})}",
            f"Wins: {score['wins']}",
            f"Losses: {score['losses']}",
            f"Ties: {score['ties']}",
            "",
        ])

    lines.extend(["DETAIL OF EVERY MATCH", "=" * 78])
    for match in records:
        history = match.get("history", [])
        move_count = match.get("move_count", len(history))
        lines.extend([
            "",
            f"MATCH #{match['match_number']}",
            "-" * 78,
            f"Status: {match.get('status', 'completed')}",
            f"Result: {match.get('result', 'unfinished')}",
            f"Winner: {match.get('winner', 'unknown')}",
            f"Moves: {move_count}",
            f"Started: {match.get('started_at', 'N/A')}",
            f"Finished: {match.get('finished_at', 'N/A')}",
        ])
        for player_id in (1, 2):
            detail = match.get("players", {}).get(str(player_id), {})
            stat = detail.get("statistics", {})
            lines.append(
                f"Player {player_id} ({detail.get('agent_name', 'Unknown')}): "
                f"moves={stat.get('turns', 0)}, "
                f"total_time_decide={stat.get('total_time_decide', 0.0):.6f}s, "
                f"last_stats={stat.get('last_stats', {})}"
            )

        if store_detailed_log:
            lines.extend(["", "Move history:"])
            for move_index, move in enumerate(history, start=1):
                lines.append(
                    f"  {move_index:>3}. Player {move['player']} -> "
                    f"row={move['row'] + 1}, col={move['col'] + 1} | "
                    f"time_decide={move.get('time_decide', 'N/A')} | "
                    f"stats={move.get('stats', {})}"
                )
            if not history:
                lines.append("  No moves were recorded.")
        else:
            lines.extend(["", "Move history: Not stored (disabled in simulation settings)."])

        lines.extend(["", "Final board comparison:"])
        lines.extend("  " + row for row in _format_board_comparison(
            match.get("board", []), match.get("winning_line", [])
        ))

    path.write_text("\n".join(lines), encoding="utf-8")
    return path
