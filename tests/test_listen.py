from reflex.config import Config
from reflex.listen import Listener
from reflex.state import State, now


def make():
    s = State(Config())
    lis = Listener(s, None)
    lis.ends = [now()] * 100
    return s, lis


def turn(lis, text, end=False):
    lis._message({"type": "Turn", "transcript": text, "end_of_turn": end, "words": [{"text": w, "start": 0, "end": 100} for w in text.split()]})


def say(lis, text):
    lis._silence("voice")
    turn(lis, text.split()[0])
    assert lis._silence("flush")
    turn(lis, text, end=True)


def test_turn_ends_only_after_the_long_silence():
    s, lis = make()
    say(lis, "Delete the milk.")
    assert s.partial == "Delete the milk." and s.final is None
    lis._silence("end")
    assert s.final == "Delete the milk."


def test_pause_and_correction_join_into_one_instruction():
    s, lis = make()
    say(lis, "Click the red")
    say(lis, "No.")
    say(lis, "The blue button.")
    lis._silence("end")
    assert s.final == "Click the red No. The blue button." and s.turn == 0


def test_text_arriving_after_the_silence_timer_still_ends_the_turn():
    s, lis = make()
    lis._silence("voice")
    lis._silence("flush")
    lis._silence("end")
    assert s.final is None
    turn(lis, "Click submit.", end=True)
    assert s.final == "Click submit."


def test_ghost_after_the_turn_does_not_open_a_new_one():
    s, lis = make()
    say(lis, "Delete the milk.")
    lis._silence("end")
    turn(lis, "Delete.")
    assert s.turn == 0 and s.final == "Delete the milk."
    say(lis, "Open the settings dialog.")
    lis._silence("end")
    assert s.turn == 1 and s.final == "Open the settings dialog."


def test_ghost_before_the_turn_ends_is_ignored():
    s, lis = make()
    say(lis, "Delete the milk.")
    turn(lis, "Delete.")
    lis._silence("end")
    assert s.final == "Delete the milk."
