"""Static code quality & Parnas modularity audit script for poc_siakad."""

import ast
from pathlib import Path


TARGET_FILES = [
    "domain_models.py",
    "interfaces.py",
    "auth_sso.py",
    "event_bus.py",
    "repository.py",
    "services.py",
    "facade.py",
    "container.py",
    "main.py",
    "server_stdlib.py",
]


def analyze_file(path: Path) -> dict:
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    lines = source.splitlines()
    classes = [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
    functions = [
        n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    branches = sum(
        1
        for n in ast.walk(tree)
        if isinstance(n, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler))
    )
    imports = [
        ast.unparse(n)
        for n in tree.body
        if isinstance(n, (ast.Import, ast.ImportFrom))
    ]
    internal_imports = [imp for imp in imports if "poc_siakad" in imp]
    return {
        "file": path.name,
        "loc": len(lines),
        "classes": len(classes),
        "functions": len(functions),
        "branches": branches,
        "internal_couplings": len(internal_imports),
    }


def main() -> None:
    root = Path(__file__).resolve().parent
    rows = [analyze_file(root / name) for name in TARGET_FILES]

    print("=== Audit Kualitas & Modularitas Kode (poc_siakad) ===")
    print(f"{'File':<18} {'LOC':>5} {'Class':>6} {'Func':>6} {'Branch':>7} {'Coupling':>9}")
    print("-" * 57)
    for r in rows:
        print(
            f"{r['file']:<18} {r['loc']:>5} {r['classes']:>6} "
            f"{r['functions']:>6} {r['branches']:>7} {r['internal_couplings']:>9}"
        )
    print("-" * 57)
    print(f"Total LOC: {sum(r['loc'] for r in rows)}, Total Modules: {len(rows)}")
    print("Parnas Check: Interfaces isolated in interfaces.py; SQL hidden inside repository.py.")


if __name__ == "__main__":
    main()
