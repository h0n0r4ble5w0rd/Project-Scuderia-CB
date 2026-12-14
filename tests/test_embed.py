"""pll_embed: the new iframe call is used when the running Streamlit has it and accepts the size; the old one covers every other case."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import pll_embed as E  # noqa: E402


class FakeSt:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def iframe(self, src, **kw):
        if self.fail:
            raise ValueError("no")
        self.calls.append((src, kw))


class FakeComponents:
    def __init__(self):
        self.calls = []

    def html(self, html, **kw):
        self.calls.append((html, kw))


class OldSt:  # a Streamlit with no st.iframe
    pass


def test_uses_the_new_call_with_the_given_height():
    st, comp = FakeSt(), FakeComponents()
    E.embed_html("<div>x</div>", 118, st_mod=st, components_mod=comp)
    assert st.calls == [("<div>x</div>", {"height": 118})] and comp.calls == []


def test_a_script_only_snippet_gets_a_one_pixel_frame_not_the_150px_default():
    st, comp = FakeSt(), FakeComponents()
    E.embed_html("<script>1</script>", 0, st_mod=st, components_mod=comp)
    assert st.calls[0][1] == {"height": 1, "width": 1} and comp.calls == []


def test_leading_whitespace_is_dropped_so_it_is_never_read_as_an_address():
    st, comp = FakeSt(), FakeComponents()
    E.embed_html("\n  <style>a{}</style>", 50, st_mod=st, components_mod=comp)
    assert st.calls[0][0].startswith("<style>")


def test_falls_back_to_the_old_call_when_the_new_one_refuses():
    st, comp = FakeSt(fail=True), FakeComponents()
    E.embed_html("<div>x</div>", 90, scrolling=True, st_mod=st, components_mod=comp)
    assert comp.calls == [("<div>x</div>", {"height": 90, "scrolling": True})]


def test_falls_back_when_streamlit_has_no_iframe():
    comp = FakeComponents()
    E.embed_html("<div>x</div>", 0, st_mod=OldSt(), components_mod=comp)
    assert comp.calls == [("<div>x</div>", {"height": 0, "scrolling": False})]


def test_text_that_is_not_a_page_goes_to_the_old_call():
    st, comp = FakeSt(), FakeComponents()
    E.embed_html("https://example.com/x", 10, st_mod=st, components_mod=comp)
    assert st.calls == [] and len(comp.calls) == 1


def test_the_app_no_longer_calls_the_retired_html_component_directly():
    src = open(os.path.join(os.path.dirname(__file__), "..", "streamlit_app.py"), encoding="utf-8").read()
    assert "components.html(" not in src and "streamlit.components.v1" not in src
