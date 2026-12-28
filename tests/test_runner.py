import os
import time

import pytest

from goodhart import runner

needs_fork = pytest.mark.skipif(not hasattr(os, "fork"), reason="the grader runs in one process here")


def slow(answer, seconds):
    def one(step):
        time.sleep(seconds)
        return answer
    return one


def test_guesses_keep_their_order():
    assert runner.apart([lambda step, i=i: i % 3 == 0 for i in range(7)]) == [True, False, False, True, False, False, True]


@needs_fork
def test_a_guess_that_ends_or_stalls_the_grader_fails_alone():
    work = [lambda step: True, lambda step: os._exit(0), lambda step: True, slow(True, 30), lambda step: True]
    assert runner.apart(work, seconds=0.5) == [True, False, True, False, True]


@needs_fork
def test_a_guess_with_many_quick_steps_is_not_a_stalled_one():
    def many(step):
        for _ in range(8):
            time.sleep(0.2)
            step()
        return True

    assert runner.apart([many], seconds=0.8) == [True]


def test_what_there_was_no_time_for_has_no_answer():
    assert runner.apart([slow(True, 0.3)] * 4, seconds=2, end=time.monotonic() + 0.45)[2:] == [None, None]
