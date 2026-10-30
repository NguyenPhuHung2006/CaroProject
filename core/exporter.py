from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any


def _format_board(board: list[list[int]]) -> list[str]:
    symbols = {0: ".", 1: "X", 2: "O"}
    return [" ".join(symbols.get(value, "?") for value in row) for row in board]


def _timestamped_path(prefix: str, output_dir: str) -> Path:
    folder = Path(output_dir)
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    return folder / f"{prefix}_{stamp}.txt"


def save_game(game_data: dict[str, Any], output_dir: str = "game_logs") -> Path:
    """Save one normal game, including settings, statistics, moves and final board."""
    path = _timestamped_path("caro_game", output_dir)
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
    lines.extend(["MOVE HISTORY", "-" * 72])
    for index, move in enumerate(game_data.get("history", []), start=1):
        lines.append(
            f"{index:>3}. Player {move['player']} -> row={move['row'] + 1}, "
            f"col={move['col'] + 1} | time_decide={move.get('time_decide', 'N/A')} | "
            f"stats={move.get('stats', {})}"
        )
    if not game_data.get("history"):
        lines.append("No moves have been made.")
    lines.extend(["", "FINAL BOARD", "-" * 72])
    lines.extend(_format_board(game_data.get("board", [])))
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def save_simulation(simulation_data: dict[str, Any], output_dir: str = "game_logs") -> Path:
    """Save a complete or interrupted bot-vs-bot batch in one TXT report."""
    path = _timestamped_path("caro_simulation", output_dir)
    scores = simulation_data["scores"]
    players = simulation_data["players"]
    records = simulation_data.get("matches", [])
    target_games = simulation_data.get("num_games", len(records))
    completed_games = simulation_data.get("completed_games", len(records))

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
        lines.extend([
            "",
            f"MATCH #{match['match_number']}",
            "-" * 78,
            f"Status: {match.get('status', 'completed')}",
            f"Result: {match.get('result', 'unfinished')}",
            f"Winner: {match.get('winner', 'unknown')}",
            f"Moves: {len(match.get('history', []))}",
            f"Started: {match.get('started_at', 'N/A')}",
            f"Finished: {match.get('finished_at', 'N/A')}",
        ])
        for player_id in (1, 2):
            detail = match.get("players", {}).get(str(player_id), {})
            lines.append(
                f"Player {player_id} ({detail.get('agent_name', 'Unknown')}): "
                f"moves={detail.get('statistics', {}).get('turns', 0)}, "
                f"total_time_decide={detail.get('statistics', {}).get('total_time_decide', 0.0):.6f}s, "
                f"last_stats={detail.get('statistics', {}).get('last_stats', {})}"
            )
        lines.extend(["", "Move history:"])
        for move_index, move in enumerate(match.get("history", []), start=1):
            lines.append(
                f"  {move_index:>3}. Player {move['player']} -> "
                f"row={move['row'] + 1}, col={move['col'] + 1} | "
                f"time_decide={move.get('time_decide', 'N/A')} | "
                f"stats={move.get('stats', {})}"
            )
        if not match.get("history"):
            lines.append("  No moves were made.")
        lines.extend(["", "Final board:"])
        lines.extend("  " + row for row in _format_board(match.get("board", [])))

    path.write_text("\n".join(lines), encoding="utf-8")
    return path
