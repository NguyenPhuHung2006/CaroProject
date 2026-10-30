# Caro / Gomoku UI

A resizable Pygame UI for a Caro/Gomoku project. The interface is deliberately
separate from the agents' search logic.

## Features

- Resizable application window. Cards, fields, buttons, board and text sizes
  are recalculated from the current window dimensions.
- Two player selectors with dynamic discovery of Python agent modules inside
  `agents/`.
- Parameter input fields generated from each agent's `ParameterSpec` list.
- Board size setting (5–20) and configurable consecutive pieces to win.
- Human-vs-human and human-vs-bot games.
- When both selected players are bots, a Simulation section appears. Enter the
  number of games and press **Start Game**.
- Every simulation match plays automatically. When it ends, the next match
  starts automatically until the requested number has been played.
- Player 1 and Player 2 have separate win/loss/tie totals, including when both
  players use the same agent class.
- Simulation reports are automatically saved when all games finish, when the
  Exit button is pressed, when Restart returns to setup, or when the window is
  closed. An in-progress match is recorded as unfinished if interrupted.
- Reports include agent names and parameters, scoreboard totals, every match's
  result, move history, per-move decision time and agent statistics, and each
  match's final/current board.
- Agent details overlay, recent moves, restart, exit and save controls.

## Run

```powershell
py -m pip install -r requirements.txt
py main.py
```

Reports are written to `game_logs/`.

## Temporary random agents

`agents/minimax.py` and `agents/mcts.py` currently choose a random empty cell.
Their parameter fields are kept so you can test the setup UI. The MCTS
`simulations` statistic is zero because this temporary policy does not execute
MCTS simulations. Replace each `choose_move()` method with your existing
algorithm when ready.

The expected agent interface is:

```python
move = agent.choose_move(board, player, win_length)
# return (row, col)
```

Optionally, return both a move and statistics:

```python
return {
    "move": (row, col),
    "stats": {"nodes_evaluated": 123, "simulations": 1000},
}
```

The UI also reads `agent.get_stats()` when available and measures
`time_decide` around each decision.

## Add another agent

Create `agents/my_agent.py` and expose `register_agent(registry)`. The UI
will discover it at startup and build its parameter fields from the metadata.

```python
from core.agent_registry import AgentSpec, ParameterSpec


class MyAgent:
    def __init__(self, depth: int):
        self.depth = depth

    def choose_move(self, board, player, win_length):
        # Call your own implementation.
        return row, col


def register_agent(registry):
    registry.register(AgentSpec(
        key="my_agent",
        name="My Agent",
        factory=MyAgent,
        description="Description shown in the picker.",
        parameters=[
            ParameterSpec("depth", "Depth", int, 4, 1, 20),
        ],
        statistics=["time_decide", "nodes_evaluated"],
    ))
```

No UI files need to be modified when adding an agent.

## Notes

- Board cells use `0` for empty, `1` for Player 1, and `2` for Player 2.
- User is the only built-in human-controlled player and has no parameters.
- The current rule engine considers `win_length` or more contiguous pieces a win.
  Replace `core/game_state.py` if your project uses different Caro rules.
- The simulation score is tracked by player slot (P1/P2), not only by agent
  name, so using the same agent on both sides remains unambiguous.
