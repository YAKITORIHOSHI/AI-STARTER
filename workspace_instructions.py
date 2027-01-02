"""Find and import Markdown skills and agents in a workspace or the global library."""

from itertools import count
from pathlib import Path
import re


PROJECT_ROOTS = (".agents", ".claude", ".codex", ".github", "")
MCU_SKILL_ROOTS = ("LITE-MODE", "MCU_Flasher_APK", "SIMULATOR", "SIMULATOR/mcu_simulator/assistant")


def workspace_directories(values):
    if not isinstance(values, list):
        return []
    paths = (Path(value) for value in values if isinstance(value, str) and "\0" not in value)
    return list(dict.fromkeys(path for path in paths if path.is_absolute()))


def definition_name(path, kind):
    stem = path.stem.casefold()
    if kind == "skills" and path.name.casefold() == "skill.md":
        stem = path.parent.name.casefold()
    elif kind == "agents":
        stem = stem.removesuffix(".agent")
    return re.sub(r"[^\w-]+", "-", stem).strip("-_")


def workspace_catalog(workspace, kind):
    workspace = workspace.resolve()
    roots = [workspace / root / kind for root in PROJECT_ROOTS]
    roots.append(workspace / kind.upper())
    if workspace.name.casefold() == kind:
        roots.append(workspace)
    if kind == "skills":
        roots[1:1] = [workspace / root / ".agents" / kind for root in MCU_SKILL_ROOTS]
    definitions = {}
    for root in roots:
        try:
            if not root.resolve().is_relative_to(workspace):
                continue
            entries = sorted(root.iterdir())
        except (OSError, RuntimeError):
            continue
        for entry in entries:
            try:
                path = entry / "SKILL.md" if kind == "skills" and entry.is_dir() else entry
                if path.suffix.casefold() != ".md":
                    continue
                resolved = path.resolve(strict=True)
                name = definition_name(path, kind)
                if name and resolved.is_relative_to(workspace) and resolved.is_file():
                    definitions.setdefault(name, resolved)
            except (OSError, RuntimeError):
                continue
    return dict(sorted(definitions.items()))


def import_definition(workspace, kind, source):
    workspace = workspace.resolve(strict=True)
    if source.suffix.casefold() != ".md":
        raise ValueError("Choose a Markdown (.md) file.")
    source = source.resolve(strict=True)
    if source.suffix.casefold() != ".md" or not source.is_file():
        raise ValueError("Choose an existing Markdown (.md) file.")
    contents = source.read_text(encoding="utf-8-sig")
    if not contents.strip():
        raise ValueError("Choose a Markdown file with instructions in it.")

    catalog = workspace_catalog(workspace, kind)
    for name, path in catalog.items():
        if path == source:
            return name
    parent = workspace / ".agents" / kind
    if not parent.resolve().is_relative_to(workspace):
        raise ValueError("The instruction folder must stay inside the selected directory.")
    parent.mkdir(parents=True, exist_ok=True)
    stem = definition_name(source, kind) or kind[:-1]
    for number in count(1):
        name = stem if number == 1 else f"{stem}-{number}"
        if name in catalog:
            continue
        target = parent / name / "SKILL.md" if kind == "skills" else parent / f"{name}.md"
        try:
            if kind == "skills":
                target.parent.mkdir()
            output = target.open("x", encoding="utf-8")
        except FileExistsError:
            continue
        try:
            with output:
                output.write(contents)
        except (OSError, UnicodeError):
            target.unlink(missing_ok=True)
            raise
        return name
