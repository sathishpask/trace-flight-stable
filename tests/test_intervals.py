# -*- coding: utf-8 -*-
"""
test_intervals.py
=================
Tests for interval merge, subtraction, and complete-range check.
"""

from traceflight.algorithms import merge_intervals, subtract_intervals, is_range_complete

def test_merge_intervals():
    assert merge_intervals([]) == []
    assert merge_intervals([(10, 20)]) == [(10, 20)]
    assert merge_intervals([(10, 20), (15, 25)]) == [(10, 25)]
    assert merge_intervals([(10, 20), (20, 30)]) == [(10, 30)]
    assert merge_intervals([(20, 30), (10, 15)]) == [(10, 15), (20, 30)]
    assert merge_intervals([(10, 20), (12, 18), (15, 25)]) == [(10, 25)]


def test_subtract_intervals():
    assert subtract_intervals([(0, 100)], [(20, 30)]) == [(0, 20), (30, 100)]
    assert subtract_intervals([(0, 100)], [(0, 100)]) == []
    assert subtract_intervals([(0, 100)], [(0, 20), (80, 100)]) == [(20, 80)]
    assert subtract_intervals([(0, 50), (60, 100)], [(40, 70)]) == [(0, 40), (70, 100)]
    assert subtract_intervals([(0, 10)], []) == [(0, 10)]


def test_is_range_complete():
    assert is_range_complete([(0, 100)], 100) is True
    assert is_range_complete([(0, 50), (50, 100)], 100) is True
    assert is_range_complete([(0, 50), (51, 100)], 100) is False
    assert is_range_complete([(10, 100)], 100) is False
    assert is_range_complete([], 100) is False
