"""Check how analysis_page.py is laid out: no duplicate or nested functions, and
render_dashboard still opens every page. Run from the project root:
    python frontend/tests/check_page_structure.py
"""

import ast
import sys
from pathlib import Path

PATH = Path(__file__).resolve().parents[2] / "frontend" / "analysis_page.py"
REQUIRED_CALLS = {
    "render_consent", "render_checkin", "render_goals_section", "render_resources_section",
    "render_history_section", "render_privacy_section", "render_mood_dashboard",
    "render_model_performance", "render_screen_time",
}
failures = []


def check(name, condition, detail=""):
    print(("PASS  " if condition else "FAIL  ") + name + (f"  ->  {detail}" if detail and not condition else ""))
    if not condition:
        failures.append(name)


def called_names(node):
    names = set()
    for item in ast.walk(node):
        if isinstance(item, ast.Call):
            target = item.func
            if isinstance(target, ast.Name):
                names.add(target.id)
            elif isinstance(target, ast.Attribute):
                names.add(target.attr)
    return names


def main():
    try:
        tree = ast.parse(PATH.read_text(encoding="utf-8"))
    except SyntaxError as exc:
        print(f"FAIL  the file has a syntax error on line {exc.lineno}: {exc.msg}")
        sys.exit(1)
    check("the file has no syntax errors", True)

    top = [node for node in tree.body if isinstance(node, ast.FunctionDef)]
    names = [node.name for node in top]
    duplicates = sorted({name for name in names if names.count(name) > 1})
    check("no function is defined twice", not duplicates, ", ".join(duplicates))

    nested = [
        f"{outer.name} contains {inner.name}"
        for outer in top
        for inner in ast.walk(outer)
        if isinstance(inner, ast.FunctionDef) and inner is not outer
    ]
    check("no function is defined inside another function", not nested, "; ".join(nested))

    dashboard = next((node for node in top if node.name == "render_dashboard"), None)
    check("render_dashboard exists", dashboard is not None)
    if dashboard is not None:
        missing = sorted(REQUIRED_CALLS - called_names(dashboard))
        check("render_dashboard opens every page", not missing, ", ".join(missing))
        check("render_dashboard ends with the page choice", isinstance(dashboard.body[-1], ast.If))

    result_page = next((node for node in top if node.name == "render_result"), None)
    if result_page is not None:
        wanted = {name for name in called_names(result_page) if name.startswith("render_")}
        missing = sorted(wanted - set(names))
        check("every render_ function that render_result calls exists", not missing, ", ".join(missing))

    if failures:
        print(f"\n{len(failures)} check(s) FAILED.")
        sys.exit(1)
    print("\nAll checks passed.")


if __name__ == "__main__":
    main()