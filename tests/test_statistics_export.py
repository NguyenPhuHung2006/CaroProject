import csv
import struct
from pathlib import Path

import pytest

from core.statistics_charts import create_agent_summary_charts
from migrate_statistics import build_agent_summary, migrate_statistics


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def test_chart_export_uses_aggregate_agent_metrics_and_removes_dashboard(tmp_path):
    graph_dir = tmp_path / "graphs"
    graph_dir.mkdir()
    dashboard = graph_dir / "summary_dashboard.png"
    dashboard.write_bytes(b"old dashboard")

    summary = [
        {
            "agent_id": 1,
            "agent_name": "MCTS",
            "wins": 6,
            "losses": 4,
            "draws": 0,
            "games": 10,
            "score_rate_percent": 60,
            "total_moves": 50,
            "average_decision_time_seconds": 0.025,
        },
        {
            "agent_id": 2,
            "agent_name": "Minimax",
            "wins": 4,
            "losses": 6,
            "draws": 0,
            "games": 10,
            "score_rate_percent": 40,
            "total_moves": 60,
            "average_decision_time_seconds": 0.015,
        },
    ]

    created = create_agent_summary_charts(graph_dir, summary)

    assert {path.name for path in created} == {
        "outcome_breakdown.png",
        "decision_time_analysis.png",
    }
    assert all(path.is_file() and path.stat().st_size > 0 for path in created)
    assert not dashboard.exists()



def test_chart_dimensions_are_fixed_independently_of_match_count(tmp_path):
    graph_dir = tmp_path / "graphs"
    summaries = [
        {
            "agent_id": 1, "agent_name": "Agent A", "wins": 5, "losses": 5,
            "draws": 0, "games": 10, "score_rate_percent": 50,
            "total_moves": 100, "average_decision_time_seconds": 0.02,
        },
        {
            "agent_id": 2, "agent_name": "Agent B", "wins": 7, "losses": 3,
            "draws": 0, "games": 10, "score_rate_percent": 70,
            "total_moves": 100, "average_decision_time_seconds": 0.03,
        },
    ]

    create_agent_summary_charts(graph_dir, summaries)

    def png_dimensions(path: Path) -> tuple[int, int]:
        with path.open("rb") as image_file:
            header = image_file.read(24)
        assert header[:8] == b"\x89PNG\r\n\x1a\n"
        return struct.unpack(">II", header[16:24])

    first_sizes = {
        name: png_dimensions(graph_dir / name)
        for name in ("outcome_breakdown.png", "decision_time_analysis.png")
    }

    # Change the match totals substantially while keeping the same two agents.
    summaries[0].update(wins=5000, losses=5000, games=10000, score_rate_percent=50)
    summaries[1].update(wins=7000, losses=3000, games=10000, score_rate_percent=70)
    create_agent_summary_charts(graph_dir, summaries)

    second_sizes = {
        name: png_dimensions(graph_dir / name)
        for name in ("outcome_breakdown.png", "decision_time_analysis.png")
    }
    assert first_sizes == second_sizes
    assert first_sizes["outcome_breakdown.png"] == (1020, 345)
    assert first_sizes["decision_time_analysis.png"] == (870, 300)

def test_migration_rebuilds_only_folders_that_contain_graphs(tmp_path):
    source = tmp_path / "statistics_original"
    destination = tmp_path / "statistics_updated"
    report_dir = source / "simulation_a"
    graph_dir = report_dir / "graphs"
    graph_dir.mkdir(parents=True)
    unrelated_dir = source / "unrelated"
    unrelated_dir.mkdir(parents=True)

    _write_csv(
        report_dir / "agent_summary.csv",
        [
            "agent_id", "agent_name", "wins", "losses", "draws", "games",
            "score_rate_percent", "total_moves", "total_decision_time_seconds",
            "average_decision_time_seconds",
        ],
        [
            {"agent_id": 1, "agent_name": "Agent A", "wins": 3, "losses": 1,
             "draws": 0, "games": 4, "score_rate_percent": 75,
             "total_moves": 20, "total_decision_time_seconds": 0.4,
             "average_decision_time_seconds": 0.02},
            {"agent_id": 2, "agent_name": "Agent B", "wins": 1, "losses": 3,
             "draws": 0, "games": 4, "score_rate_percent": 25,
             "total_moves": 18, "total_decision_time_seconds": 0.36,
             "average_decision_time_seconds": 0.02},
        ],
    )
    (graph_dir / "summary_dashboard.png").write_bytes(b"old dashboard")
    (graph_dir / "old_chart.png").write_bytes(b"old chart")
    (unrelated_dir / "keep.txt").write_text("unchanged", encoding="utf-8")

    processed, skipped = migrate_statistics(source, destination)

    assert (processed, skipped) == (1, 0)
    assert (destination / "simulation_a/graphs/outcome_breakdown.png").is_file()
    assert (destination / "simulation_a/graphs/decision_time_analysis.png").is_file()
    assert not (destination / "simulation_a/graphs/summary_dashboard.png").exists()
    assert (destination / "simulation_a/graphs/old_chart.png").read_bytes() == b"old chart"
    assert (destination / "unrelated/keep.txt").read_text(encoding="utf-8") == "unchanged"

    # The source is intentionally left untouched.
    assert (source / "simulation_a/graphs/summary_dashboard.png").exists()
    assert not (source / "simulation_a/graphs/outcome_breakdown.png").exists()


def test_csv_fallback_reconstructs_scores_and_average_runtime(tmp_path):
    _write_csv(
        tmp_path / "matches.csv",
        ["status", "winner_agent_id", "player_1_id", "player_1_name", "player_2_id", "player_2_name"],
        [
            {"status": "completed", "winner_agent_id": 1, "player_1_id": 1,
             "player_1_name": "Agent A", "player_2_id": 2, "player_2_name": "Agent B"},
            {"status": "completed", "winner_agent_id": "draw", "player_1_id": 2,
             "player_1_name": "Agent B", "player_2_id": 1, "player_2_name": "Agent A"},
        ],
    )
    _write_csv(
        tmp_path / "move_history.csv",
        ["agent_id", "agent_name", "decision_time_seconds"],
        [
            {"agent_id": 1, "agent_name": "Agent A", "decision_time_seconds": 0.2},
            {"agent_id": 1, "agent_name": "Agent A", "decision_time_seconds": 0.4},
            {"agent_id": 2, "agent_name": "Agent B", "decision_time_seconds": 0.1},
        ],
    )

    summary = build_agent_summary(tmp_path)
    by_id = {str(row["agent_id"]): row for row in summary}

    assert by_id["1"]["wins"] == 1
    assert by_id["1"]["draws"] == 1
    assert by_id["1"]["score_rate_percent"] == 75.0
    assert by_id["1"]["average_decision_time_seconds"] == pytest.approx(0.3)
    assert by_id["2"]["losses"] == 1
    assert by_id["2"]["draws"] == 1
    assert by_id["2"]["score_rate_percent"] == 25.0
    assert by_id["2"]["average_decision_time_seconds"] == pytest.approx(0.1)
