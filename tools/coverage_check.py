#!/usr/bin/env python3
"""Runs all tests and measures line coverage, with no packages to install.

  python3 tools/coverage_check.py

Python: runs tools/test_*.py under the standard library's trace module and measures tools/check.py.
JavaScript: runs tools/test_logic.js with Node's built-in test runner and measures site/logic.js.
Exits with 1 if any test fails or either file is below MINIMUM percent.
A line ending in "# pragma: no cover" is left out, with the lines indented under it.
"""
import io, re, subprocess, sys, trace, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
MINIMUM = 95.0


def executable_lines(path):
    """Line numbers that hold code, from the compiled file, minus lines marked no cover."""
    src = path.read_text("utf-8")
    lines, todo = set(), [compile(src, str(path), "exec")]
    while todo:
        code = todo.pop()
        lines |= {n for _, _, n in code.co_lines() if n}
        todo += [k for k in code.co_consts if hasattr(k, "co_lines")]
    text, skip, indent = src.splitlines(), set(), None
    for i, line in enumerate(text, 1):
        depth = len(line) - len(line.lstrip())
        if indent is not None and line.strip() and depth <= indent:
            indent = None
        if "pragma: no cover" in line:
            indent = depth
        if indent is not None:
            skip.add(i)
    return lines - skip


def python_coverage():
    sys.path.insert(0, str(TOOLS))
    out = io.StringIO()
    def tests():
        suite = unittest.defaultTestLoader.discover(str(TOOLS), "test_*.py")
        return unittest.TextTestRunner(stream=out, verbosity=1).run(suite)
    tracer = trace.Trace(count=1, trace=0, ignoredirs=[sys.prefix, sys.exec_prefix])
    result = tracer.runfunc(tests)
    print(out.getvalue().strip().splitlines()[-1], f"({result.testsRun} Python tests)")
    target = TOOLS / "check.py"
    ran = {n for (f, n) in tracer.results().counts if Path(f).resolve() == target}
    code = executable_lines(target)
    missed = sorted(code - ran)
    pct = 100 * len(code & ran) / len(code)
    return result.wasSuccessful(), pct, missed


def js_coverage():
    cmd = ["node", "--test", "--test-reporter=tap", "--experimental-test-coverage", str(TOOLS / "test_logic.js")]
    run = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    row = next((l for l in run.stdout.splitlines() if re.search(r"\blogic\.js\s*\|", l)), None)
    tests = re.search(r"# pass (\d+)", run.stdout)
    count = int(tests.group(1)) if tests else 0
    print(f"{'OK' if run.returncode == 0 and count else 'FAILED'} ({count} JavaScript tests)")
    if run.returncode or not row or not count:
        print(run.stdout[-3000:], run.stderr[-2000:])
        return False, 0.0, "see the output above"
    cells = [c.strip() for c in row.lstrip("# ").split("|")]
    return True, float(cells[1]), cells[4] if len(cells) > 4 else ""


def main():
    ok_py, pct_py, miss_py = python_coverage()
    ok_js, pct_js, miss_js = js_coverage()
    print(f"\n{'File':<18} Lines covered")
    print(f"{'tools/check.py':<18} {pct_py:5.1f}%" + (f"   missed lines: {miss_py}" if miss_py else ""))
    print(f"{'site/logic.js':<18} {pct_js:5.1f}%" + (f"   missed lines: {miss_js}" if miss_js else ""))
    good = ok_py and ok_js and pct_py >= MINIMUM and pct_js >= MINIMUM
    print(f"\n{'Passed' if good else 'FAILED'}: tests must pass and each file needs at least {MINIMUM:g}%.")
    return 0 if good else 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
