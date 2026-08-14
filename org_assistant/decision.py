"""The user-configurable decision tree behind "Help me decide".

A tree is a map of named nodes loaded from a TOML file. Each node asks a
`question`; each of its `choices` either jumps to another node (`goto`) or names
a destination folder (`target`, a leaf). See README.md for the format.

Pure data - no curses - so it can be unit-tested without a terminal.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Choice:
    label: str
    goto: str | None = None
    target: Path | None = None   # expanduser'd; set => this choice is a leaf


@dataclass
class Node:
    id: str
    question: str
    choices: list[Choice]


@dataclass
class DecisionTree:
    root: str
    nodes: dict[str, Node]

    def node(self, node_id: str) -> Node:
        return self.nodes[node_id]


def load_tree(path: Path | None) -> tuple[DecisionTree | None, list[str]]:
    """Load and validate a decision tree.

    Returns (tree, errors). A missing/undefined path yields (None, []) - the
    feature is simply not configured. A present-but-invalid file yields
    (None, [messages]).
    """
    if path is None or not path.is_file():
        return None, []

    try:
        with path.open("rb") as fh:
            data = tomllib.load(fh)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        return None, [f"{path.name}: {exc}"]

    errors: list[str] = []
    nodes: dict[str, Node] = {}
    raw_nodes = data.get("nodes")
    if not isinstance(raw_nodes, dict) or not raw_nodes:
        return None, [f"{path.name}: no [nodes] defined"]

    for node_id, raw in raw_nodes.items():
        question = raw.get("question") if isinstance(raw, dict) else None
        if not question:
            errors.append(f"node '{node_id}': missing 'question'")
        choices, choice_errors = _parse_choices(node_id, raw.get("choices", []) if isinstance(raw, dict) else [])
        errors.extend(choice_errors)
        nodes[node_id] = Node(id=node_id, question=question or "?", choices=choices)

    root = data.get("root")
    if not root:
        errors.append("missing top-level 'root'")
    elif root not in nodes:
        errors.append(f"root '{root}' is not a defined node")

    # Every goto must reference a known node.
    for node in nodes.values():
        for choice in node.choices:
            if choice.goto is not None and choice.goto not in nodes:
                errors.append(f"node '{node.id}': choice '{choice.label}' goto "
                              f"'{choice.goto}' is not a defined node")

    if errors:
        return None, [f"{path.name}: {e}" for e in errors]
    return DecisionTree(root=root, nodes=nodes), []


def _parse_choices(node_id: str, raw_choices) -> tuple[list[Choice], list[str]]:
    choices: list[Choice] = []
    errors: list[str] = []
    if not isinstance(raw_choices, list) or not raw_choices:
        errors.append(f"node '{node_id}': needs a non-empty 'choices' list")
        return choices, errors

    for i, raw in enumerate(raw_choices):
        where = f"node '{node_id}' choice #{i + 1}"
        if not isinstance(raw, dict) or not raw.get("label"):
            errors.append(f"{where}: missing 'label'")
            continue
        label = raw["label"]
        goto, target = raw.get("goto"), raw.get("target")
        if bool(goto) == bool(target):
            errors.append(f"node '{node_id}': choice '{label}' needs exactly one of "
                          f"'goto' or 'target'")
            continue
        choices.append(Choice(
            label=label,
            goto=goto or None,
            target=Path(os.path.expanduser(str(target))) if target else None,
        ))
    return choices, errors
