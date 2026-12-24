from reflex.grammar import label_match, parse, revises, same


def test_parse_ids():
    assert parse("CLICK 12").args == (12,)
    assert parse('TYPE 3 "say \\"hi\\""').args == (3, 'say "hi"')
    assert parse('TYPE 3 "42"').args == (3, "42")
    assert parse("KEY Control+A").args == ("Control+A",)
    assert parse("SCROLL down 2").args == ("down", 2)
    assert parse("DONE").op == "DONE"
    assert parse("I will click it") is None
    assert parse("CLICK 12 40") is None


def test_parse_coords():
    assert parse("CLICK 12 40", True).args == (12, 40)
    assert parse('TYPE 12 40 "7"', True).args == (12, 40, "7")


def test_transcripts():
    assert same("Click the red, no, the blue button.", "click the red no the blue button")
    assert not same("click the red", "click the blue")
    assert not revises("click the", "Click the red button.")
    assert revises("click the bread", "click the red button")


def test_label_match():
    els = [{"label": "Delete Milk"}, {"label": "Country (options: India, Japan; selected: Choose)"}, {"label": ""}]
    assert label_match(els, "Delete the milk.")
    assert label_match(els, "Set the country to Japan")
    assert not label_match(els, "Choose Japan")
    assert not label_match([], "Scroll down the page.")
