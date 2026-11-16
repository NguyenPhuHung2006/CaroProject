# Caro / Gomoku UI

A resizable Pygame interface for a Caro/Gomoku project. The UI is separated
from the agent search implementations.

## Features

- Resizable application window with dynamically laid out cards, controls, board,
  and text.
- Two player selectors with dynamic discovery of agent modules in `agents/`.
- Agent parameter fields generated from each agent's `ParameterSpec` metadata.
- Configurable board size (5–20) and winning length.
- Human-vs-human, human-vs-agent, and agent-vs-agent play.
- Invalid human moves are reported without ending the turn; invalid agent moves
  pause the game and show an error.
- When both players are agents, the Simulation settings allow:
  - **Number of games**.
  - **Alternate Agents**: swap the selected agent configurations between
    Player 1 and Player 2 on every other match. Aggregate results remain attached
    to the original agent identities (Agent 1 and Agent 2).
  - **Automatic**: continuously run bot moves and start the next match, or press
    Enter to advance manually.
- Every move and its decision time/statistics are stored automatically. There is
  no detailed-log toggle in the setup screen.
- Each simulation is saved to a separate numbered folder under `game_logs/`.
  It contains `simulation_report.txt`, `matches.csv`, `agent_summary.csv`,
  `move_history.csv`, and a `graphs/` folder containing:
  - `outcome_breakdown.png` (compact stacked wins/draws/losses plus a nearby score-rate comparison; fixed 1020 × 345 px canvas)
  - `decision_time_analysis.png` (compact overall average decision time per move for each agent; fixed 870 × 300 px canvas)

Both chart canvases remain the same size regardless of how many matches are recorded.
- `matches.csv` uses the agent who moves first as Player 1, even when the agents
  alternate seats between matches.
- Move-level details are always exported to `move_history.csv`; the TXT report
  contains per-match accumulated agent statistics and final board comparisons.
- Interrupted simulation reports are prepared in a background thread so the
  interface can restart or close without waiting for chart rendering.
- Games involving at least one human player (User vs User or User vs Agent) are saved to a numbered folder under `game_logs/`. Each folder contains `game_report.txt`, `move_history.csv`, and a `graphs/` folder with the same two compact aggregate charts. For a single game, the score-rate panel reflects that one game's result. The report shows each player’s total and average decision time; human decision time is measured from the start of their turn until they submit a valid move. Time values are displayed to three decimal places.
- `migrate_statistics.py` rebuilds the graph images in a copied statistics directory using the CSV files beside each `graph/` or `graphs/` folder. It never modifies the original folder.
- Agent-vs-Agent games outside Simulation retain the previous sequential TXT report format.

## Run

```powershell
py -m pip install -r requirements.txt
py main.py
```

Reports are written to `game_logs/`. Matplotlib generates the PNG charts and is
included in `requirements.txt`.

To rebuild previously exported statistics without changing the original files:

```powershell
python migrate_statistics.py --source statistics --destination statistics_updated
```

The script copies the full source tree, updates only directories containing a
`graph/` or `graphs/` folder when usable sibling CSV data is available, and
removes `summary_dashboard.png` from those copied graph folders. The default
output folder is `statistics_updated/` so the source remains untouched.

## Included agents

The `agents/` directory contains:

- Random baseline, uniformly selecting from all empty cells.
- Minimax with Alpha-Beta pruning.
- Minimax without pruning, for comparison.
- MCTS with random rollout.
- MCTS with heuristic rollout.

The expected agent interface is:

```python
move = agent.choose_move(board, player, win_length)
# Return (row, col).
```

An agent may optionally expose statistics through `get_stats()` or return a
move and statistics dictionary:

```python
return {
    "move": (row, col),
    "stats": {"nodes_evaluated": 123, "simulations": 1000},
}
```

The UI measures agent `time_decide` around each agent decision and measures human decision time from turn activation until a valid move is submitted.

## Add another agent

Create `agents/my_agent.py` and expose `register_agent(registry)`. The UI
will discover the module at startup and build its parameter fields from the
agent metadata.

```python
from core.agent_registry import AgentSpec, ParameterSpec


class MyAgent:
    def __init__(self, depth: int):
        self.depth = depth

    def choose_move(self, board, player, win_length):
        # Implement the agent's move selection.
        return row, col


def register_agent(registry):
    registry.register(AgentSpec(
        key="my_agent",
        name="My Agent",
        factory=MyAgent,
        description="Description shown in the picker.",
        parameters=[ParameterSpec("depth", "Depth", int, 4, 1, 20)],
        statistics=["time_decide", "nodes_evaluated"],
    ))
```

No UI files need to be modified when adding an agent.

## Notes

- Board cells use `0` for empty, `1` for Player 1, and `2` for Player 2.
- The built-in `User` agent represents a human-controlled player and has no
  parameters.
- Simulation aggregate scores are tracked by original agent identity, not by
  the temporary player seat used in a particular match.
