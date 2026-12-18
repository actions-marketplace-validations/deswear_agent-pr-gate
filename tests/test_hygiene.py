from __future__ import annotations

import ast
import re
import sys
import unittest
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    tomllib = None  # type: ignore[assignment]

PROJECT_ROOT = Path(__file__).resolve().parent.parent

TEXT_SUFFIXES = {".py", ".yml", ".yaml", ".toml", ".md", ".txt"}


def _iter_repo_text_files():
    for path in sorted(PROJECT_ROOT.rglob("*")):
        if not path.is_file():
            continue
        rel_parts = path.relative_to(PROJECT_ROOT).parts
        if any(p in {".git", "__pycache__", ".pytest_cache", "build", "dist"} for p in rel_parts):
            continue
        if any(p.endswith(".egg-info") for p in rel_parts):
            continue
        if path.suffix.lower() in TEXT_SUFFIXES or path.name == "LICENSE":
            yield path


class HygieneTests(unittest.TestCase):
    def test_zero_external_runtime_dependencies_in_pyproject(self) -> None:
        raw = (PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8")
        if tomllib is not None:
            data = tomllib.loads(raw)
            self.assertEqual(data["project"]["dependencies"], [])
        else:
            self.assertRegex(raw, r"(?m)^dependencies\s*=\s*\[\s*\]\s*$")

    def test_all_python_imports_are_stdlib_or_local(self) -> None:
        stdlib = set(sys.stdlib_module_names) | {"__future__"}
        local_roots = {"agent_pr_gate", "tests"}
        allowed = stdlib | local_roots

        for py_file in list((PROJECT_ROOT / "src").rglob("*.py")) + list((PROJECT_ROOT / "tests").rglob("*.py")):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".", 1)[0]
                        self.assertIn(top, allowed, f"Non-stdlib import '{alias.name}' in {py_file}")
                elif isinstance(node, ast.ImportFrom):
                    if node.level > 0 or not node.module:
                        continue
                    top = node.module.split(".", 1)[0]
                    self.assertIn(top, allowed, f"Non-stdlib import '{node.module}' in {py_file}")

    def test_no_absolute_os_home_paths_or_real_secrets(self) -> None:
        win_home = "C:" + "\\" + "U" + "sers" + "\\"
        win_home_fwd = "C:" + "/U" + "sers/"
        mac_home = "/" + "U" + "sers/"
        linux_home = "/" + "h" + "ome/"
        forbidden_paths = (win_home, win_home_fwd, mac_home, linux_home)

        secret_res = (
            re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
            re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
            re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
            re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
        )

        for path in _iter_repo_text_files():
            text = path.read_text(encoding="utf-8", errors="replace")
            for bad_path in forbidden_paths:
                self.assertNotIn(bad_path, text, f"Absolute home path '{bad_path}' found in {path}")
            for pat in secret_res:
                if path.name == "patterns.py":
                    continue
                self.assertIsNone(pat.search(text), f"Secret-like literal matched in {path}")


if __name__ == "__main__":
    unittest.main()
