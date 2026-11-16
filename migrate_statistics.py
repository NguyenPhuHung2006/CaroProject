from __future__ import annotations

import argparse
import csv
import re
import shutil
import sys
from pathlib import Path
from typing import Any

# The script normally lives in the project root. Also support running a copied
# script from another folder while the project is the current directory or a
# sibling named CaroProject.
_script_directory = Path(__file__).resolve().parent
_project_candidates = (
    _script_directory,
    Path.cwd(),
    _script_directory / "CaroProject",
    Path.cwd() / "CaroProject",
)
for _candidate in _project_candidates:
    if (_candidate / "core" / "statistics_charts.py").is_file():
        sys.path.insert(0, str(_candidate))
        break

try:
    from core.statistics_charts import create_agent_summary_charts
except ModuleNotFoundError as error:
    raise ModuleNotFoundError(
        "Could not locate core/statistics_charts.py. Run this script from the "
        "CaroProject root or place it beside the extracted CaroProject folder."
    ) from error


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError, OverflowError):
        return default


def _safe_float(value: Any) -> float | None:
    try:
        number = float(value)
        if number != number or number in (float("inf"), float("-inf")):
            return None
        return number
    except (TypeError, ValueError, OverflowError):
        return None


def _read_csv(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        return list(csv.DictReader(csv_file))


def _read_move_metrics(rows: list[dict[str, str]]) -> dict[str, dict[str, Any]]:
    metrics: dict[str, dict[str, Any]] = {}
    for row in rows:
        agent_id = str(
            row.get("agent_id")
            or row.get("player_id")
            or row.get("player")
            or ""
        ).strip()
        if not agent_id:
            continue
        item = metrics.setdefault(agent_id, {
            "agent_id": agent_id,
            "agent_name": row.get("agent_name") or row.get("player_name") or f"Agent {agent_id}",
            "total_decision_time_seconds": 0.0,
            "total_moves": 0,
        })
        decision_time = _safe_float(row.get("decision_time_seconds"))
        if decision_time is None:
            continue
        item["total_decision_time_seconds"] += decision_time
        item["total_moves"] += 1
    for item in metrics.values():
        moves = item["total_moves"]
        item["average_decision_time_seconds"] = (
            item["total_decision_time_seconds"] / moves if moves else None
        )
    return metrics


def _summary_from_matches(rows: list[dict[str, str]]) -> dict[str, dict[str, Any]]:
    summaries: dict[str, dict[str, Any]] = {}

    def ensure_agent(agent_id: str, agent_name: str) -> dict[str, Any] | None:
        agent_id = str(agent_id or "").strip()
        if not agent_id:
            return None
        return summaries.setdefault(agent_id, {
            "agent_id": agent_id,
            "agent_name": agent_name or f"Agent {agent_id}",
            "wins": 0,
            "losses": 0,
            "draws": 0,
            "games": 0,
        })

    for row in rows:
        player_1_id = str(row.get("player_1_id") or "").strip()
        player_2_id = str(row.get("player_2_id") or "").strip()
        if not player_1_id or not player_2_id:
            continue

        player_1 = ensure_agent(player_1_id, row.get("player_1_name", ""))
        player_2 = ensure_agent(player_2_id, row.get("player_2_name", ""))
        if player_1 is None or player_2 is None:
            continue

        winner_id = str(row.get("winner_agent_id") or "").strip().lower()
        winner_name = str(row.get("winner_agent_name") or "").strip().lower()
        status = str(row.get("status") or "completed").strip().lower()
        if winner_id in {"draw", "0", "tie"} or winner_name == "draw":
            player_1["draws"] += 1
            player_2["draws"] += 1
            player_1["games"] += 1
            player_2["games"] += 1
        elif winner_id == player_1_id.lower():
            player_1["wins"] += 1
            player_2["losses"] += 1
            player_1["games"] += 1
            player_2["games"] += 1
        elif winner_id == player_2_id.lower() or (winner_name and winner_name == str(row.get("player_2_name") or "").strip().lower()):
            player_2["wins"] += 1
            player_1["losses"] += 1
            player_1["games"] += 1
            player_2["games"] += 1
        elif winner_name and winner_name == str(row.get("player_1_name") or "").strip().lower():
            player_1["wins"] += 1
            player_2["losses"] += 1
            player_1["games"] += 1
            player_2["games"] += 1
        elif status not in {"completed", "complete", "finished"}:
            continue

    for item in summaries.values():
        games = item["games"]
        item["score_rate_percent"] = (
            100.0 * (item["wins"] + 0.5 * item["draws"]) / games if games else None
        )
    return summaries


def _game_result_from_report(report_path: Path) -> str | None:
    if not report_path.is_file():
        return None
    text = report_path.read_text(encoding="utf-8", errors="replace")
    lower_text = text.lower()

    # Both the current single-game and older human-game reports are supported.
    for section_name in ("game result", "result"):
        match = re.search(
            rf"{re.escape(section_name)}[^\n]*\n[-= ]*\n([^\n]+)",
            lower_text,
        )
        if match:
            return match.group(1).strip()
    for line in lower_text.splitlines():
        if "player 1" in line and "win" in line:
            return "player 1 wins"
        if "player 2" in line and "win" in line:
            return "player 2 wins"
        if "draw" in line:
            return "draw"
    return None


def _apply_single_game_result(
    summaries: dict[str, dict[str, Any]],
    report_dir: Path,
) -> None:
    if not summaries:
        return
    result = _game_result_from_report(report_dir / "game_report.txt")
    if not result:
        return

    ids = sorted(summaries, key=lambda value: _safe_int(value, 10**9))
    if len(ids) < 2:
        return
    first_id, second_id = ids[:2]
    result = result.lower()
    if "draw" in result:
        outcome = {first_id: "draws", second_id: "draws"}
    elif "player 1" in result and "win" in result:
        outcome = {first_id: "wins", second_id: "losses"}
    elif "player 2" in result and "win" in result:
        outcome = {first_id: "losses", second_id: "wins"}
    else:
        return

    for agent_id in (first_id, second_id):
        item = summaries[agent_id]
        item["wins"] = int(outcome[agent_id] == "wins")
        item["losses"] = int(outcome[agent_id] == "losses")
        item["draws"] = int(outcome[agent_id] == "draws")
        item["games"] = 1
        item["score_rate_percent"] = 100.0 * (
            item["wins"] + 0.5 * item["draws"]
        )


def build_agent_summary(report_dir: Path) -> list[dict[str, Any]]:
    """Prefer agent_summary.csv, then reconstruct from sibling CSV files."""
    summary_rows = _read_csv(report_dir / "agent_summary.csv")
    move_rows = _read_csv(report_dir / "move_history.csv")
    move_metrics = _read_move_metrics(move_rows)

    if summary_rows:
        summaries = {
            str(row.get("agent_id") or row.get("player_id") or index + 1): dict(row)
            for index, row in enumerate(summary_rows)
        }
    else:
        match_rows = _read_csv(report_dir / "matches.csv")
        summaries = _summary_from_matches(match_rows)

        # Human-game exports use player_id/player_name and have no matches.csv.
        if not summaries and move_metrics:
            summaries = {
                agent_id: {
                    "agent_id": agent_id,
                    "agent_name": metric["agent_name"],
                    "wins": 0,
                    "losses": 0,
                    "draws": 0,
                    "games": 0,
                    "total_moves": metric["total_moves"],
                    "total_decision_time_seconds": metric["total_decision_time_seconds"],
                    "average_decision_time_seconds": metric["average_decision_time_seconds"],
                }
                for agent_id, metric in move_metrics.items()
            }
            _apply_single_game_result(summaries, report_dir)

    # Fill any missing aggregate timing fields from the complete move history.
    for agent_id, summary in summaries.items():
        metrics = move_metrics.get(str(agent_id))
        if metrics is None:
            continue
        average = _safe_float(summary.get("average_decision_time_seconds"))
        if average is None or (average == 0.0 and metrics["total_moves"] > 0):
            summary["average_decision_time_seconds"] = metrics["average_decision_time_seconds"]
        if not _safe_int(summary.get("total_moves")):
            summary["total_moves"] = metrics["total_moves"]
        total_time = _safe_float(summary.get("total_decision_time_seconds"))
        if total_time is None or (total_time == 0.0 and metrics["total_decision_time_seconds"] > 0):
            summary["total_decision_time_seconds"] = metrics["total_decision_time_seconds"]

    return list(summaries.values())


def _find_graph_directories(source_root: Path) -> list[tuple[Path, str]]:
    report_directories = [source_root]
    report_directories.extend(path for path in source_root.rglob("*") if path.is_dir())
    found: list[tuple[Path, str]] = []
    for report_dir in report_directories:
        for graph_name in ("graphs", "graph"):
            if (report_dir / graph_name).is_dir():
                found.append((report_dir, graph_name))
    return found


def migrate_statistics(source: Path, destination: Path) -> tuple[int, int]:
    source = source.resolve()
    destination = destination.resolve()
    if not source.is_dir():
        raise FileNotFoundError(f"Source statistics folder does not exist: {source}")
    if source == destination:
        raise ValueError("Source and destination must be different folders.")
    if source in destination.parents:
        raise ValueError("Destination cannot be inside the source statistics folder.")
    if destination.exists():
        raise FileExistsError(
            f"Destination already exists: {destination}\n"
            "Choose another destination or move the existing folder first."
        )

    shutil.copytree(source, destination)
    processed = 0
    skipped = 0

    for source_report_dir, graph_name in _find_graph_directories(source):
        relative_report_dir = source_report_dir.relative_to(source)
        output_graph_dir = destination / relative_report_dir / graph_name

        # Remove the dashboard in the copied tree even if source data is missing.
        dashboard_path = output_graph_dir / "summary_dashboard.png"
        if dashboard_path.exists():
            dashboard_path.unlink()

        summary = build_agent_summary(source_report_dir)
        if not summary:
            skipped += 1
            print(f"[SKIP] {relative_report_dir or Path('.')} ({graph_name}/): no usable CSV data")
            continue

        create_agent_summary_charts(output_graph_dir, summary)
        processed += 1
        print(f"[OK]   {relative_report_dir or Path('.')} ({graph_name}/)")

    print(f"\nMigration finished: {processed} graph folder(s) updated, {skipped} skipped.")
    print(f"New statistics folder: {destination}")
    return processed, skipped


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Copy a statistics directory and rebuild each contained graphs/ or graph/ "
            "folder using its sibling CSV files. The original directory is not modified."
        )
    )
    parser.add_argument(
        "--source",
        type=Path,
        default=Path("statistics"),
        help="Original statistics folder (default: ./statistics)",
    )
    parser.add_argument(
        "--destination",
        type=Path,
        default=Path("statistics_updated"),
        help="New output folder (default: ./statistics_updated)",
    )
    arguments = parser.parse_args()
    migrate_statistics(arguments.source, arguments.destination)


if __name__ == "__main__":
    main()
