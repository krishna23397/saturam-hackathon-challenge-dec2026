"""In-memory knowledge graph handed to blocks (entities, typed relations). Built from data at run time."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

Direction = Literal["out", "in"]


@dataclass(frozen=True)
class Node:
    id: str
    kind: str
    attrs: dict[str, Any] = field(default_factory=dict)


class Graph:
    def __init__(self) -> None:
        self._nodes: dict[str, Node] = {}
        self._out: dict[str, set[tuple[str, str]]] = {}
        self._in: dict[str, set[tuple[str, str]]] = {}

    def add_node(self, node_id: str, kind: str, **attrs: Any) -> None:
        existing = self._nodes.get(node_id)
        if existing is not None and existing.kind != kind:
            raise ValueError(f"node {node_id} already exists as {existing.kind}")
        merged = {**(existing.attrs if existing else {}), **attrs}
        self._nodes[node_id] = Node(node_id, kind, merged)

    def add_edge(self, src: str, relation: str, dst: str) -> None:
        for node_id in (src, dst):
            if node_id not in self._nodes:
                raise KeyError(f"unknown node: {node_id}")
        self._out.setdefault(src, set()).add((relation, dst))
        self._in.setdefault(dst, set()).add((relation, src))

    def has(self, node_id: str) -> bool:
        return node_id in self._nodes

    def get(self, node_id: str) -> Node:
        return self._nodes[node_id]

    def nodes(self, kind: str | None = None) -> list[Node]:
        found = [n for n in self._nodes.values() if kind is None or n.kind == kind]
        return sorted(found, key=lambda n: n.id)

    def neighbors(self, node_id: str, relation: str | None = None, direction: Direction = "out") -> list[str]:
        edges = (self._out if direction == "out" else self._in).get(node_id, set())
        return sorted(other for rel, other in edges if relation is None or rel == relation)

    def __len__(self) -> int:
        return len(self._nodes)
