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
- The board is divided into square cells. Pieces are centered inside cells:
  Player 1 uses a blue **X**, and Player 2 uses a red **O**.
- The winning run is highlighted with a line drawn over the consecutive pieces;
  the win/draw message is displayed in the top status area rather than over
  the center of the board.
- Invalid human moves show a temporary red warning and leave the same player's
  turn active, allowing another move to be selected. Invalid bot moves show a
  persistent red error and pause agent execution so an illegal move is never
  silently accepted.
- When both selected players are bots, a scrollable Simulation section appears.
  Enter the number of games and choose one **Automatic** Yes/No option (default: Yes).
  - **Yes**: both bots play continuously, and each next match starts automatically.
  - **No**: press Enter after every bot move to authorize the opponent's move,
    and press Enter again after a completed match to start the next one.
- Bot-vs-bot simulation setup also includes **Store detailed log** (default: Yes).
  - **Yes**: save every move, its position, decision time, and agent statistics.
  - **No**: omit move-by-move history from the TXT file while retaining match
    results, move counts, per-agent aggregate statistics, and final boards.
- Both Player 1 and Player 2 cards have independent scrollable content areas.
  The agent selector, description, and parameter list scroll together, using a
  scrollbar styled like the Board Settings / Simulation scrollbar. This supports
  agents that expose many parameters.
- Player 1 and Player 2 have separate win/loss/tie totals, including when both
  players use the same agent class.
- Simulation reports are automatically saved when all games finish, when the
  Exit button is pressed, when Restart returns to setup, or when the window is
  closed. An in-progress match is recorded as unfinished if interrupted.
- Both kinds of TXT report use sequential numeric filenames, independent of
  whether a game contains human players:
  - Normal games: `caro_game_0.txt`, `caro_game_1.txt`, ...
  - Bot simulation batches: `caro_simulation_0.txt`, `caro_simulation_1.txt`, ...
  The next number is one greater than the largest existing suffix for that
  report category. The save timestamp remains inside the TXT file, not in its
  filename.
- Reports include agent names and parameters, scoreboard totals, every match's
  result, per-agent aggregate statistics, and a side-by-side final-board view:
  the complete board on the left and only the consecutive winning pieces on
  the right. When **Store detailed log** is Yes, reports also include the
  move history, per-move decision time, and agent statistics. The separate
  winning-position sequence is not printed because the right-hand board view
  shows those pieces directly.
- Agent details overlay, recent moves, restart, exit and save controls.

## Run

```powershell
py -m pip install -r requirements.txt
py main.py
```

Reports are written to `game_logs/`. Normal games and simulation batches
have separate numeric sequences.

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

## Setup screen scrolling and simulation automation

Mouse-wheel scrolling works while the pointer is over either player card or the Board Settings panel. All three areas use the same slim scrollbar style. The bot-vs-bot **Automatic** setting defaults to Yes; choosing No requires Enter after each bot move and after each completed match.
