"""streamlit_app.py: no two of our modules share one import alias, and every `ALIAS.name` the app uses exists in that module.
(The app cannot be run here without Streamlit, so this reads the code instead. It catches the kind of mistake where a later
`import x as PT` quietly replaces an earlier one and a sign-in fails with an AttributeError.)"""
import ast
import collections
import os

ROOT = os.path.join(os.path.dirname(__file__), "..")
LOCAL = {f[:-3] for f in os.listdir(ROOT) if f.endswith(".py")}


def _names_of(path):
    tree = ast.parse(open(path, encoding="utf-8").read())
    out = set()

    def targets(t):
        if isinstance(t, ast.Name):
            out.add(t.id)
        elif isinstance(t, (ast.Tuple, ast.List)):
            for e in t.elts:
                targets(e)

    def walk(body):
        for n in body:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                out.add(n.name)
            elif isinstance(n, ast.Assign):
                for t in n.targets:
                    targets(t)
            elif isinstance(n, (ast.AnnAssign, ast.AugAssign)):
                targets(n.target)
            elif isinstance(n, (ast.Import, ast.ImportFrom)):
                for a in n.names:
                    out.add((a.asname or a.name).split(".")[0])
            elif isinstance(n, (ast.If, ast.Try, ast.With, ast.For, ast.While)):
                for f in ("body", "orelse", "finalbody"):
                    walk(getattr(n, f, []) or [])
                for h in getattr(n, "handlers", []):
                    walk(h.body)

    walk(tree.body)
    return out


def _app():
    return ast.parse(open(os.path.join(ROOT, "streamlit_app.py"), encoding="utf-8").read())


def test_no_import_alias_is_used_for_two_different_modules():
    top = collections.defaultdict(set)
    for n in _app().body:
        if isinstance(n, ast.Import):
            for a in n.names:
                if a.name in LOCAL:
                    top[a.asname or a.name].add(a.name)
    clashes = {k: sorted(v) for k, v in top.items() if len(v) > 1}
    assert not clashes, clashes


def test_every_module_attribute_the_app_uses_exists():
    tree = _app()
    alias = collections.defaultdict(set)
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                if a.name in LOCAL:
                    alias[a.asname or a.name].add(a.name)
    names, missing = {}, []
    for n in ast.walk(tree):
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id in alias:
            for m in alias[n.value.id]:
                names.setdefault(m, _names_of(os.path.join(ROOT, m + ".py")))
                if n.attr not in names[m]:
                    missing.append(f"{n.value.id}.{n.attr} (line {n.lineno}, module {m})")
    assert not missing, missing
