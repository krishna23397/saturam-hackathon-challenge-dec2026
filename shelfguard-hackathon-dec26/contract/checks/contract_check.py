"""Contract test (handbook section 4): a block must not connect to anything itself.

Fails if any Python file in a block folder imports a database, HTTP or model client, an agent framework,
reads environment variables, or imports another block. Usage: python -m contract.checks.contract_check blocks
"""

from __future__ import annotations

import ast
import sys
from dataclasses import dataclass
from pathlib import Path

FORBIDDEN_MODULES: frozenset[str] = frozenset(
    {
        # databases
        "sqlite3", "sqlalchemy", "psycopg", "psycopg2", "pymysql", "mysql", "pymongo", "redis", "duckdb",
        # network and HTTP
        "requests", "httpx", "aiohttp", "urllib3", "socket", "http", "ftplib", "smtplib", "websocket",
        "websockets", "grpc",
        # model and cloud clients
        "openai", "anthropic", "boto3", "botocore", "google", "vertexai", "cohere", "mistralai", "litellm",
        # agent frameworks
        "langchain", "langchain_core", "langgraph", "llama_index", "crewai", "autogen", "haystack",
        "semantic_kernel", "agents", "claude_agent_sdk",
        # environment and secrets
        "dotenv",
    }
)  # fmt: skip
FORBIDDEN_SUBMODULES: frozenset[str] = frozenset({"urllib.request", "urllib.urlopen"})
ENV_ATTRS: frozenset[str] = frozenset({"environ", "getenv", "putenv", "environb", "getenvb"})


@dataclass(frozen=True)
class Violation:
    path: Path
    line: int
    message: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.message}"


def _check_import(path: Path, line: int, module: str) -> list[Violation]:
    root = module.split(".")[0]
    if root in FORBIDDEN_MODULES or module in FORBIDDEN_SUBMODULES:
        return [Violation(path, line, f"forbidden import: {module}")]
    if root == "blocks":
        return [Violation(path, line, f"imports another block: {module}")]
    return []


def check_file(path: Path) -> list[Violation]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: list[Violation] = []
    os_aliases: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found += _check_import(path, node.lineno, alias.name)
                if alias.name == "os":
                    os_aliases.add(alias.asname or "os")
        elif isinstance(node, ast.ImportFrom):
            if node.level >= 2:
                found.append(Violation(path, node.lineno, "relative import outside the block folder"))
            elif node.level == 0 and node.module:
                found += _check_import(path, node.lineno, node.module)
                if node.module == "os":
                    for alias in node.names:
                        if alias.name in ENV_ATTRS:
                            found.append(Violation(path, node.lineno, f"reads environment: os.{alias.name}"))
        elif (
            isinstance(node, ast.Attribute)
            and node.attr in ENV_ATTRS
            and isinstance(node.value, ast.Name)
            and node.value.id in os_aliases
        ):
            found.append(Violation(path, node.lineno, f"reads environment: os.{node.attr}"))
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "__import__":
            found.append(Violation(path, node.lineno, "dynamic import via __import__"))
    return found


def block_dirs(blocks_root: Path) -> list[Path]:
    if not blocks_root.is_dir():
        return []
    return sorted(p for p in blocks_root.iterdir() if p.is_dir() and not p.name.startswith(("_", ".")))


def check_blocks(blocks_root: Path) -> list[Violation]:
    found: list[Violation] = []
    for block in block_dirs(blocks_root):
        for py in sorted(block.rglob("*.py")):
            if py.name.startswith("test_"):
                continue  # tests may build fakes; they never ship in the block
            found += check_file(py)
    return found


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    root = Path(args[0] if args else "blocks")
    violations = check_blocks(root)
    for v in violations:
        print(v)
    count = len(block_dirs(root))
    print(f"contract check: {count} block(s), {len(violations)} violation(s)")
    return 1 if violations else 0


if __name__ == "__main__":
    raise SystemExit(main())
