# -*- coding: utf-8 -*-
"""
test_deadline.py
================
Tests for deadline classification and eventual completion outcomes.
"""

from traceflight.metrics import evaluate_metrics

def test_metrics_evaluation():
    # Scenario 1: Completed within deadline
    res1 = {"completed": True, "completion_time": 250.0}
    m1 = evaluate_metrics(res1, deadline_ms=300.0)
    assert m1["eventually_completed"] is True
    assert m1["deadline_met"] is True

    # Scenario 2: Completed but missed deadline
    res2 = {"completed": True, "completion_time": 350.0}
    m2 = evaluate_metrics(res2, deadline_ms=300.0)
    assert m2["eventually_completed"] is True
    assert m2["deadline_met"] is False

    # Scenario 3: Never completed
    res3 = {"completed": False, "completion_time": None}
    m3 = evaluate_metrics(res3, deadline_ms=300.0)
    assert m3["eventually_completed"] is False
    assert m3["deadline_met"] is False
