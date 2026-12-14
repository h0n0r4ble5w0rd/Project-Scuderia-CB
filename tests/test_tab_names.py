import pll_driver_page as DP


def test_a_tab_that_differs_only_in_capitals_is_found_not_added():
    # Google refuses to add "Gregory" when "gregory" exists, so the writer has to reuse it.
    assert DP.find_tab_title(["TTT", "gregory", "Bari"], "Gregory") == "gregory"
    assert DP.find_tab_title(["TTT", "gregory"], "gregory") == "gregory"


def test_an_exact_match_wins_over_a_loose_one():
    assert DP.find_tab_title(["gregory", "Gregory"], "Gregory") == "Gregory"


def test_a_missing_tab_gives_none_so_it_gets_added():
    assert DP.find_tab_title(["TTT", "Bari"], "Gregory") is None
    assert DP.find_tab_title([], "Gregory") is None


def test_surrounding_spaces_do_not_hide_a_tab():
    assert DP.find_tab_title(["Gregory "], "gregory") == "Gregory "


def test_the_app_compares_tab_names_without_regard_to_capitals_when_it_adds_driver_tabs():
    import pathlib
    src = pathlib.Path(__file__).resolve().parent.parent.joinpath("streamlit_app.py").read_text(encoding="utf-8")
    assert "have = {w.title.strip().casefold() for w in existing}" in src
    assert "DP.safe_tab_name(n).casefold() not in have" in src
