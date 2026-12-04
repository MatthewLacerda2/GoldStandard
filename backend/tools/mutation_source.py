"""What a diff changed in a Python file, in mutmut's terms.

The pure half of ``make back-mutate-diff`` (``tools/mutate_diff.py``):

- ``diff_lines``: each file's touched line numbers, from ``git diff -U0``;
- ``changed_functions``: the functions mutmut mutates whose lines changed.

Standard library only.
"""

import ast
import re
from dataclasses import dataclass

# A path holding a space ends in a tab on these lines.
_FILE = re.compile(r"^(---|\+\+\+) (?:[ab]/(.*?)\t?|/dev/null)$")
_HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


def diff_lines(diff: str) -> dict[str, set[int]]:
    """Each file's touched lines on the new side, from ``git diff -U0`` with
    ``a/`` and ``b/`` prefixes, keyed by its new path (its old one when it was
    deleted).

    A pure deletion (``+N,0``) touches the new lines on both sides of the cut,
    so a line removed from inside a function counts as a change to it.
    """
    files: dict[str, set[int]] = {}
    old_path: str | None = None
    current: set[int] | None = None
    header = True  # a removed line can itself read `--- a/x`; only headers name files
    for line in diff.split("\n"):
        if line.startswith("diff --git "):
            header, current, old_path = True, None, None
        elif header and (match := _FILE.match(line)):
            if match[1] == "---":
                old_path = match[2]
            else:
                path = match[2] or old_path
                current = files.setdefault(path, set()) if path else None
        elif current is not None and (hunk := _HUNK.match(line)):
            header = False
            start, count = int(hunk[1]), int(hunk[2] if hunk[2] is not None else 1)
            current.update(range(start, start + count) if count else {start, start + 1})
    return files


@dataclass(frozen=True)
class Span:
    """A function as mutmut names it (``x_name``, or ``xǁClassǁmethod``)."""

    name: str
    first: int
    last: int


def _span(node: ast.FunctionDef | ast.AsyncFunctionDef, name: str) -> Span:
    first = min([node.lineno, *(d.lineno for d in node.decorator_list)])
    return Span(name, first, node.end_lineno or node.lineno)


def function_spans(source: str) -> list[Span]:
    """The functions mutmut mutates one by one: the module's own functions and
    the methods of its top-level classes. A nested function is mutated as part
    of the one that holds it, so its lines are that one's."""
    spans: list[Span] = []
    for node in ast.parse(source).body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            spans.append(_span(node, f"x_{node.name}"))
        elif isinstance(node, ast.ClassDef):
            spans.extend(
                _span(item, f"xǁ{node.name}ǁ{item.name}")
                for item in node.body
                if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef)
            )
    return spans


def module_name(path: str) -> str:
    """The module part of a mutant's name, as mutmut derives it from where it
    runs (``backend/``): ``backend/api/v1/auth.py`` is ``api.v1.auth``."""
    name = path.removeprefix("backend/").removesuffix(".py").replace("/", ".")
    return name.removesuffix(".__init__")


def changed_functions(source: str, lines: set[int]) -> list[str]:
    return [s.name for s in function_spans(source) if any(s.first <= n <= s.last for n in lines)]


def stray_functions(source: str, lines: set[int]) -> list[str]:
    """The changed functions mutmut makes no mutant of because of where they
    sit: in a nested class, or under a module-level ``if`` or ``try``. Each is
    named by the classes around it (``Outer.Inner.deep``). A function nested in
    one mutmut mutates is not one of them: its lines are that one's."""
    spans = function_spans(source)
    found: list[str] = []

    def visit(node: ast.AST, around: list[str]) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                visit(child, [*around, child.name])
            elif isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
                first, last = child.lineno, child.end_lineno or child.lineno
                held = any(s.first <= first and last <= s.last for s in spans)
                if not held and any(first <= n <= last for n in lines):
                    found.append(".".join([*around, child.name]))
            else:
                visit(child, around)

    visit(ast.parse(source), [])
    return found
