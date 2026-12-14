"""Puts a small HTML page (a chart, a banner, a script that tags the menu) into the app.

Streamlit retired `st.components.v1.html` in favour of `st.iframe`. This keeps the one place that decides which to call:
the new call when the running Streamlit has it, the old one if it is missing or refuses the size, so a page never goes blank over an upgrade.
"""


def embed_html(html, height, scrolling=False, st_mod=None, components_mod=None):
    """Show `html` in an iframe whose scripts run and can reach the app page.

    height: pixels. 0 means a script-only snippet with nothing to see: it gets a 1 px frame. The new call cannot be asked for 0, and its
    "content" size gives such a page its 150 px default, which showed up as a blank band at the top of every page.
    scrolling only matters for the old call (the new one has no such option).
    st_mod / components_mod are only for tests."""
    if st_mod is None:
        import streamlit as st_mod
    html = html.lstrip() if isinstance(html, str) else html
    px = int(height) if height else 0
    # st.iframe reads a string that starts with http, a slash or a path as an address, so only hand it text that is plainly a page.
    if isinstance(html, str) and html.startswith("<") and hasattr(st_mod, "iframe"):
        try:
            if px > 0:
                st_mod.iframe(html, height=px)
            else:
                st_mod.iframe(html, height=1, width=1)
            return
        except Exception:
            pass
    if components_mod is None:
        import streamlit.components.v1 as components_mod
    components_mod.html(html, height=px, scrolling=bool(scrolling))
