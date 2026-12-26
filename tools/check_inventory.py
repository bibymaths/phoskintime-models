#!/usr/bin/env python3
"""The kit's surface against docs/inventory.md: nothing may be removed or renamed without the owner's written agreement.

    python tools/check_inventory.py            # compare; exit 1 on any difference
    python tools/check_inventory.py --write    # rewrite the inventory's blocks from the code (refuses to drop an item
                                               # unless it is listed, with the owner's agreement, under "agreed")

The surface is read from the code, never from the inventory:

- cli: every `pkt-models` command, its positional arguments and its flags (argparse, without running a command);
- api: every public method and property of `Study` and of the step classes and `View`, with parameter names and
  defaults (types are left out), and the public attributes set in their `__init__`;
- spec: every run-spec table and key that `build` reads or refuses (`build.py`);
- card: every run-card field `register` writes (its source, top level and one level down), the labels and the index
  entry;
- files: every file name the inventory lists must still be named in `src/` or `tools/`.

The inventory's blocks are fenced as ```inventory:<part>```. An item that is in the code and not in the inventory fails
too ("add it"): the inventory stays complete. An item in the inventory and not in the code fails ("removed or renamed")
unless the block ```inventory:agreed``` lists it with the date and where the owner agreed to it.
"""
from __future__ import annotations

import argparse
import ast
import inspect
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INVENTORY = ROOT / "docs" / "inventory.md"
PKG = ROOT / "src" / "pktmodels"
PARTS = ("cli", "api", "spec", "card", "files")
BLOCK = re.compile(r"```inventory:(\w+)\n(.*?)```", re.S)


# ---------------------------------------------------------------- the code's surface

def cli_surface() -> list[str]:
    """`pkt-models <cmd>`, `pkt-models <cmd> <positional>` and `pkt-models <cmd> --flag`, from cli.main's parser."""
    from pktmodels import cli

    class _Stop(Exception):
        pass

    got: dict = {}
    original = argparse.ArgumentParser.parse_args

    def grab(self, *args, **kwargs):
        got["parser"] = self
        raise _Stop

    argparse.ArgumentParser.parse_args = grab
    try:
        cli.main([])
    except _Stop:
        pass
    finally:
        argparse.ArgumentParser.parse_args = original
    items = []

    def walk(parser, prefix):
        for action in parser._actions:
            if not isinstance(action, argparse._SubParsersAction):
                continue
            for name, sub in action.choices.items():
                items.append(f"{prefix} {name}")
                for a in (x for x in sub._actions if not isinstance(x, argparse._HelpAction)):
                    if isinstance(a, argparse._SubParsersAction):
                        continue                    # a nested command: walked below, as `<cmd> <subcommand>`
                    if a.option_strings:
                        items.append(f"{prefix} {name} {max(a.option_strings, key=len)}")
                    else:
                        items.append(f"{prefix} {name} <{a.dest}>" + ("?" if a.nargs == "?" else ""))
                walk(sub, f"{prefix} {name}")

    walk(got["parser"], "pkt-models")
    return items


def _params(func) -> str:
    out, star = [], False
    for p in inspect.signature(func).parameters.values():
        if p.kind is p.KEYWORD_ONLY and not star:
            out.append("*"); star = True
        if p.kind is p.VAR_POSITIONAL:
            out.append(f"*{p.name}"); star = True
        elif p.kind is p.VAR_KEYWORD:
            out.append(f"**{p.name}")
        elif p.default is p.empty:
            out.append(p.name)
        else:
            out.append(f"{p.name}={p.default!r}")
    return "(" + ", ".join(out) + ")"


def _init_attributes(cls) -> list[str]:
    try:
        tree = ast.parse(inspect.getsource(cls))
    except (OSError, TypeError):
        return []
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "__init__":
            for sub in ast.walk(node):
                targets = sub.targets if isinstance(sub, ast.Assign) else [sub.target] if isinstance(sub, ast.AnnAssign) else []
                for t in targets:
                    for el in (t.elts if isinstance(t, ast.Tuple) else [t]):
                        if isinstance(el, ast.Attribute) and isinstance(el.value, ast.Name) and el.value.id == "self" \
                                and not el.attr.startswith("_"):
                            names.add(el.attr)
    return sorted(names)


def api_surface() -> list[str]:
    from pktmodels import facade, view
    classes = [facade.Study, facade.Data, facade.Curves, facade.Network, facade.Kinases, facade.TFs, facade.Model,
               facade.Lab, facade.Rivals, facade.Gaps, view.View]
    items = ["pktmodels.Study", "pktmodels.View"]
    for cls in classes:
        for name in sorted(dir(cls)):
            if name.startswith("_"):
                continue
            static = next((k.__dict__[name] for k in cls.__mro__ if name in k.__dict__), None)
            if isinstance(static, property):
                items.append(f"{cls.__name__}.{name}  (property)")
            elif isinstance(static, (staticmethod, classmethod)):
                items.append(f"{cls.__name__}.{name}{_params(static.__func__)}")
            elif inspect.isfunction(static):
                items.append(f"{cls.__name__}.{name}{_params(static)}")
            elif static is not None:
                items.append(f"{cls.__name__}.{name}  (attribute)")
        for attr in _init_attributes(cls):
            if not any(i.startswith(f"{cls.__name__}.{attr}(") or i.startswith(f"{cls.__name__}.{attr} ") for i in items):
                items.append(f"{cls.__name__}.{attr}  (attribute)")
    return items


def _function(tree: ast.Module, name: str) -> ast.FunctionDef:
    return next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)


def _string_sets(node: ast.AST) -> list[set[str]]:
    return [{e.value for e in s.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)}
            for s in ast.walk(node) if isinstance(s, ast.Set)]


def spec_surface() -> list[str]:
    from pktmodels import build
    tree = ast.parse((PKG / "build.py").read_text())
    tables = max(_string_sets(_function(tree, "check_spec")), key=len)
    items = [f"[{t}]" for t in sorted(tables)]
    for table, keys in build.SPEC_KEYS.items():
        items += [f"[{table}] {k}" for k in sorted(keys)]
    items += [f"[network] {k}" for k in sorted(max(_string_sets(_function(tree, "network_spec")), key=len))]
    items += [f"[fit] {k}" for k in build.FIT_KEYS]
    items += [f"[tools] {k}" for k in build.TOOLS]
    items += [f"[fit] exports = {v!r}" for v in build.EXPORTS]
    items += [f"[config.<table>] any phoskintime key, except [config.networkmodel] {k}"
              for k in sorted(build.STUDY_OWNED)]
    return items


def _dict_keys(d: ast.Dict, prefix: str) -> list[str]:
    out = []
    for k, v in zip(d.keys, d.values):
        if isinstance(k, ast.Constant) and isinstance(k.value, str):
            out.append(prefix + k.value)
            if isinstance(v, ast.Dict):
                out += _dict_keys(v, prefix + k.value + ".")
    return out


def card_surface() -> list[str]:
    tree = ast.parse((PKG / "register.py").read_text())
    reg = _function(tree, "register")
    items = []
    for node in ast.walk(reg):
        if isinstance(node, ast.Assign):
            t = node.targets[0]
            if isinstance(t, ast.Name) and t.id == "card" and isinstance(node.value, ast.Dict):
                items += [f"RUN_CARD.json {k}" for k in _dict_keys(node.value, "")]
            if isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name) and t.value.id == "card" \
                    and isinstance(t.slice, ast.Constant):
                items.append(f"RUN_CARD.json {t.slice.value}")
                if isinstance(node.value, ast.Dict):
                    items += [f"RUN_CARD.json {k}" for k in _dict_keys(node.value, t.slice.value + ".")]
    for field, fn in (("labels", "provenance_labels"), ("data_source", "_data_source"), ("fit_status", "fit_status"),
                      ("study_source", "_study_source")):
        ret = [n.value for n in ast.walk(_function(tree, fn)) if isinstance(n, ast.Return) and isinstance(n.value, ast.Dict)]
        items += [f"RUN_CARD.json {field}.{k}" for r in ret for k in _dict_keys(r, "")]
    lic = next(t for t in ast.walk(_function(tree, "_licence_card")) if isinstance(t, ast.Tuple))
    items += [f"RUN_CARD.json licence.{e.value}" for e in lic.elts]
    # data_ref.json, written by `fetch` and copied into the card as data_ref
    fetch_tree, cli_tree = ast.parse((PKG / "fetch.py").read_text()), ast.parse((PKG / "cli.py").read_text())
    for node in ast.walk(_function(fetch_tree, "to_study")):
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "data_ref" and isinstance(node.value, ast.Dict):
            items += [f"data_ref.json {k}" for k in _dict_keys(node.value, "")]
    # data_ref.json of a phoskintime-studies version (`fetch --study`)
    for node in ast.walk(_function(ast.parse((PKG / "studies.py").read_text()), "to_fetched")):
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "data_ref" and isinstance(node.value, ast.Dict):
            items += [f"data_ref.json (study version) {k}" for k in _dict_keys(node.value, "")]
    for node in ast.walk(cli_tree):
        if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "update" \
                and getattr(node.func.value, "id", "") == "ref" and isinstance(node.args[0], ast.Dict):
            items += [f"data_ref.json {k}" for k in _dict_keys(node.args[0], "")]
    index = _function(tree, "_index")
    for node in ast.walk(index):
        if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "append" and isinstance(node.args[0], ast.Dict):
            items += [f"index.json runs[].{k}" for k in _dict_keys(node.args[0], "")]
        if isinstance(node, ast.Return) and isinstance(node.value, ast.Dict):
            items += [f"index.json {k}" for k in _dict_keys(node.value, "")]
    return sorted(set(items))


def _source_text() -> str:
    return "\n".join(p.read_text(encoding="utf-8") for d in (PKG, ROOT / "tools") for p in sorted(d.glob("*.py"))
                     if p.name != "check_inventory.py")


def files_missing(listed: list[str]) -> list[str]:
    """The listed file names no longer named anywhere in the kit's code."""
    text = _source_text()
    return [f for f in listed if f.split("  ")[0].strip() not in text]


SURFACES = {"cli": cli_surface, "api": api_surface, "spec": spec_surface, "card": card_surface}


# ---------------------------------------------------------------- the inventory

def blocks(text: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for part, body in BLOCK.findall(text):
        out[part] = [line.rstrip() for line in body.splitlines() if line.strip()]
    return out


def agreed(text: str) -> set[str]:
    """Items under ```inventory:agreed```: `<item> | <date> | <where the owner agreed>`."""
    return {line.split(" | ")[0].strip() for line in blocks(text).get("agreed", []) if " | " in line}


def compare(text: str) -> list[str]:
    have, ok = blocks(text), agreed(text)
    problems = []
    for part, surface in SURFACES.items():
        listed, code = have.get(part, []), surface()
        for item in sorted(set(listed) - set(code)):
            if item not in ok:
                problems.append(f"{part}: removed or renamed, without the owner's agreement: {item}")
        for item in sorted(set(code) - set(listed)):
            problems.append(f"{part}: in the code but not in the inventory (add it): {item}")
    for f in files_missing(have.get("files", [])):
        if f.split("  ")[0].strip() not in ok:
            problems.append(f"files: no longer named in src/ or tools/: {f}")
    for part in PARTS:
        if part not in have:
            problems.append(f"{part}: no ```inventory:{part}``` block in {INVENTORY.relative_to(ROOT)}")
    return problems


def write(text: str) -> str:
    have, ok = blocks(text), agreed(text)
    for part, surface in SURFACES.items():
        code = surface()
        if dropped := sorted(set(have.get(part, [])) - set(code) - ok):
            raise SystemExit(f"refusing to drop from the inventory without the owner's agreement: {dropped}")
        body = "\n".join(code) + "\n"
        pattern = re.compile(rf"```inventory:{part}\n.*?```", re.S)
        text = pattern.sub(lambda _: f"```inventory:{part}\n{body}```", text) if pattern.search(text) else text
    return text


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    sys.path.insert(0, str(ROOT / "src"))
    text = INVENTORY.read_text(encoding="utf-8")
    if "--write" in argv:
        INVENTORY.write_text(write(text), encoding="utf-8")
        text = INVENTORY.read_text(encoding="utf-8")
    problems = compare(text)
    for p in problems:
        print(p)
    n = sum(len(v) for k, v in blocks(text).items() if k in PARTS)
    print(f"inventory: {n} items, {len(problems)} problem(s)" if problems else f"inventory: {n} items, as in the code")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
