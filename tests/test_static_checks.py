"""Reads every Python file in the repo (no Streamlit needed) for two kinds of mistake that only show when the line runs:
a name that is used but never defined, and a call to one of our own functions with the wrong arguments."""
import ast
import builtins
import collections
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
B = set(dir(builtins)) | {"__file__", "__name__", "__doc__", "__spec__", "__builtins__"}


def _files():
    out = [f for f in sorted(os.listdir(ROOT)) if f.endswith(".py")]
    tools = os.path.join(ROOT, "tools")
    if os.path.isdir(tools):
        out += ["tools/" + f for f in sorted(os.listdir(tools)) if f.endswith(".py")]
    return out


def _tree(f):
    return ast.parse(open(os.path.join(ROOT, f), encoding="utf-8").read())


def _args(a):
    names = [x.arg for x in a.posonlyargs + a.args + a.kwonlyargs]
    return names + [x.arg for x in (a.vararg, a.kwarg) if x]


def _bound(tree):
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            out.add(n.name)
            if not isinstance(n, ast.ClassDef):
                out.update(_args(n.args))
        elif isinstance(n, ast.Lambda):
            out.update(_args(n.args))
        elif isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
            out.add(n.id)
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            for a in n.names:
                out.add((a.asname or a.name).split(".")[0])
        elif isinstance(n, ast.ExceptHandler) and n.name:
            out.add(n.name)
        elif isinstance(n, (ast.Global, ast.Nonlocal)):
            out.update(n.names)
        elif isinstance(n, (ast.MatchAs, ast.MatchStar)) and n.name:
            out.add(n.name)
    return out


def test_every_name_that_is_used_is_defined_somewhere():
    bad = []
    for f in _files():
        tree = _tree(f)
        if any(isinstance(n, ast.ImportFrom) and any(a.name == "*" for a in n.names) for n in ast.walk(tree)):
            continue
        known = _bound(tree) | B
        for n in ast.walk(tree):
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id not in known:
                bad.append(f"{f}:{n.lineno} {n.id}")
    assert not bad, bad


def _sigs(f):
    d = {}
    for n in _tree(f).body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            a = n.args
            pos = [x.arg for x in a.posonlyargs + a.args]
            req = pos[:len(pos) - len(a.defaults)] if a.defaults else pos
            d[n.name] = dict(pos=pos, req=req, kwonly=[x.arg for x in a.kwonlyargs],
                             kwreq=[x.arg for x, v in zip(a.kwonlyargs, a.kw_defaults) if v is None], var=bool(a.vararg), kw=bool(a.kwarg))
    return d


def _problems(n, s):
    if any(isinstance(a, ast.Starred) for a in n.args) or any(k.arg is None for k in n.keywords):
        return []
    npos, kws, out = len(n.args), [k.arg for k in n.keywords], []
    if npos > len(s["pos"]) and not s["var"]:
        out.append(f"{npos} positional given, takes {len(s['pos'])}")
    for k in kws:
        if k not in s["pos"] and k not in s["kwonly"] and not s["kw"]:
            out.append(f"unknown keyword {k}")
        elif k in s["pos"][:npos]:
            out.append(f"{k} given twice")
    out += ["missing " + r for r in s["req"][npos:] if r not in kws]
    out += ["missing keyword " + r for r in s["kwreq"] if r not in kws]
    return out


def test_calls_to_our_own_functions_match_their_arguments():
    local = {f[:-3] for f in os.listdir(ROOT) if f.endswith(".py")}
    sig = {m: _sigs(m + ".py") for m in local}
    bad = []
    for f in _files():
        if f.startswith("tools/"):
            continue
        tree = _tree(f)
        alias = {}
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                for a in n.names:
                    if a.name in local:
                        alias[a.asname or a.name] = a.name
        own = sig[f[:-3]]
        for n in ast.walk(tree):
            if not isinstance(n, ast.Call):
                continue
            fn, s, label = n.func, None, ""
            if isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name) and fn.value.id in alias and fn.attr in sig[alias[fn.value.id]]:
                s, label = sig[alias[fn.value.id]][fn.attr], f"{fn.value.id}.{fn.attr}"
            elif isinstance(fn, ast.Name) and fn.id in own:
                s, label = own[fn.id], fn.id
            if s:
                bad += [f"{f}:{n.lineno} {label}: {p}" for p in _problems(n, s)]
    assert not bad, bad


def test_the_app_has_no_bare_expression_lines_that_streamlit_would_print():
    """Streamlit prints the value of a line that is only an expression, so `a() if x else b()` on its own line put the word None on the page."""
    tree = _tree("streamlit_app.py")
    lines = open(os.path.join(ROOT, "streamlit_app.py"), encoding="utf-8").read().splitlines()
    bad = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Expr) and not isinstance(n.value, (ast.Call, ast.Constant, ast.Await)):
            bad.append(f"line {n.lineno}: {lines[n.lineno - 1].strip()[:90]}")
    assert not bad, bad


def test_the_scans_page_is_wired_up_for_admins_only():
    """The admin menu lists Scans, page_body draws it for admins, every scan it offers calls a real panel, and it has an icon."""
    import ast, pathlib
    src = pathlib.Path(__file__).resolve().parent.parent.joinpath("streamlit_app.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    funcs = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    assert "page_scans" in funcs
    assert 'elif page == "Scans" and admin:' in src
    assert '"Accounts", "Scans"' in src
    for name in ("pll_link_panel", "tab_scan", "catalog_fill_panel", "catalog_changes_panel", "release_panel", "testloop_panel", "insights_panel"):
        assert name in funcs, name
    import pll_art
    assert "Scans" in pll_art.ICONS


def test_the_scans_page_does_not_offer_disconnect_buttons():
    """The Scans page draws the link panel in scans-only mode, which stops before the per-account connect and disconnect boxes."""
    import pathlib
    src = pathlib.Path(__file__).resolve().parent.parent.joinpath("streamlit_app.py").read_text(encoding="utf-8")
    assert "pll_link_panel(d, scans_only=True)" in src
    body = src.split("def pll_link_panel(d=None, scans_only=False):")[1].split("\ndef account_panel")[0]
    assert body.index("if scans_only:") < body.index("_link_one(d, sid)")
