"""Agent metadata and dynamic plugin discovery.

To add an agent, create a Python module inside agents/ and expose
register_agent(registry). The UI will discover it automatically at startup.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from importlib import import_module
from pathlib import Path
import pkgutil
from typing import Any, Callable


@dataclass(frozen=True)
class ParameterSpec:
    name: str
    label: str
    value_type: type = float
    default: Any = 0
    minimum: float | None = None
    maximum: float | None = None
    choices: tuple[Any, ...] = ()
    description: str = ""

    def parse(self, raw_value: str) -> Any:
        value = raw_value.strip()
        if self.value_type is bool:
            lowered = value.lower()
            if lowered in {"true", "1", "yes", "on"}:
                parsed = True
            elif lowered in {"false", "0", "no", "off"}:
                parsed = False
            else:
                raise ValueError(f"{self.label} must be true or false")
        elif self.value_type is int:
            parsed = int(value)
        elif self.value_type is float:
            parsed = float(value)
        else:
            parsed = value

        if self.minimum is not None and parsed < self.minimum:
            raise ValueError(f"{self.label} must be at least {self.minimum}")
        if self.maximum is not None and parsed > self.maximum:
            raise ValueError(f"{self.label} must be at most {self.maximum}")
        if self.choices and parsed not in self.choices:
            allowed = ", ".join(map(str, self.choices))
            raise ValueError(f"{self.label} must be one of: {allowed}")
        return parsed


@dataclass
class AgentSpec:
    key: str
    name: str
    factory: Callable[..., Any] | None
    parameters: list[ParameterSpec] = field(default_factory=list)
    statistics: list[str] = field(default_factory=lambda: ["time_decide"])
    description: str = ""
    is_human: bool = False


class AgentRegistry:
    def __init__(self) -> None:
        self._agents: dict[str, AgentSpec] = {}

    def register(self, spec: AgentSpec) -> None:
        if spec.key in self._agents:
            raise ValueError(f"Agent key '{spec.key}' is already registered")
        self._agents[spec.key] = spec

    def replace(self, spec: AgentSpec) -> None:
        self._agents[spec.key] = spec

    def get(self, key: str) -> AgentSpec:
        return self._agents[key]

    def all(self) -> list[AgentSpec]:
        return list(self._agents.values())

    def create(self, key: str, parameters: dict[str, Any]) -> Any:
        spec = self.get(key)
        if spec.is_human:
            return None
        if spec.factory is None:
            raise RuntimeError(f"Agent '{spec.name}' has no factory registered")
        return spec.factory(**parameters)


def create_default_registry() -> AgentRegistry:
    registry = AgentRegistry()
    registry.register(
        AgentSpec(
            key="user",
            name="User",
            factory=None,
            parameters=[],
            statistics=[],
            description="Play manually with the mouse.",
            is_human=True,
        )
    )
    return registry


def discover_agent_plugins(registry: AgentRegistry) -> list[str]:
    """Import agents/*.py modules and call their register_agent(registry)."""
    import agents

    loaded: list[str] = []
    package_path = Path(agents.__file__).parent
    for module_info in pkgutil.iter_modules([str(package_path)]):
        if module_info.name.startswith("_"):
            continue
        module = import_module(f"agents.{module_info.name}")
        register_function = getattr(module, "register_agent", None)
        if callable(register_function):
            register_function(registry)
            loaded.append(module_info.name)
    return loaded
