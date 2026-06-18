import re
from pathlib import Path

STDLIB_MODULES = {
    "os", "sys", "re", "json", "pathlib", "typing", "dataclasses",
    "collections", "itertools", "functools", "datetime", "time",
    "subprocess", "shutil", "hashlib", "uuid", "logging", "unittest",
    "ast", "inspect", "contextlib", "io", "copy", "math", "random",
    "string", "textwrap", "struct", "enum", "abc", "threading",
    "concurrent", "asyncio", "socket", "http", "urllib", "email",
    "traceback", "warnings", "weakref", "gc", "platform", "tempfile",
    "glob", "fnmatch", "pickle", "shelve", "csv", "configparser",
    "argparse", "getopt", "signal", "select", "queue", "heapq",
    "bisect", "array", "statistics", "decimal", "fractions", "numbers",
    "cmath", "secrets", "base64", "binascii", "codecs", "unicodedata",
    "html", "xml", "sqlite3", "zlib", "gzip", "bz2", "lzma",
    "zipfile", "tarfile", "pprint", "reprlib", "operator", "types",
    "builtins",
}


def extract_new_imports(patch_diff: str) -> list[str]:
    """Extract module names from added import lines in a unified diff."""
    imports = []
    for line in patch_diff.split("\n"):
        if not line.startswith("+"):
            continue
        line = line[1:].strip()
        m = re.match(r"^import\s+([\w.]+)", line)
        if m:
            imports.append(m.group(1).split(".")[0])
            continue
        m = re.match(r"^from\s+([\w.]+)\s+import", line)
        if m:
            imports.append(m.group(1).split(".")[0])
    return list(set(imports))


def parse_requirements(requirements_path: str) -> set[str]:
    """Parse requirements.txt into a set of normalised package names."""
    packages = set()
    try:
        for line in Path(requirements_path).read_text(encoding="utf-8").split("\n"):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            pkg = re.split(r"[>=<!=~\[]", line)[0].strip().lower().replace("-", "_")
            if pkg:
                packages.add(pkg)
    except FileNotFoundError:
        pass
    return packages


def check_dep_validity(patch_diff: str, repo_path: str) -> dict:
    """
    G5 Gate: verify all new imports in the patch exist in requirements.txt or stdlib.
    Returns {"passed": bool, "hallucinated": list[str], "details": str}
    """
    new_imports = extract_new_imports(patch_diff)
    requirements = parse_requirements(str(Path(repo_path) / "requirements.txt"))

    hallucinated = []
    for imp in new_imports:
        norm = imp.lower().replace("-", "_")
        if imp in STDLIB_MODULES or norm in STDLIB_MODULES:
            continue
        if norm in requirements or imp.lower() in requirements:
            continue
        hallucinated.append(imp)

    passed = len(hallucinated) == 0
    details = (
        f"All {len(new_imports)} new imports valid."
        if passed
        else f"Hallucinated imports: {hallucinated}. Not in requirements.txt or stdlib."
    )
    return {"passed": passed, "hallucinated": hallucinated, "details": details}
