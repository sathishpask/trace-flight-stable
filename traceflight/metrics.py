# -*- coding: utf-8 -*-
"""
metrics.py
==========
Definitions of completion metrics, deadline evaluations, and result formats.
"""

def evaluate_metrics(result: dict, deadline_ms: float = 300.0) -> dict:
    """Evaluate frozen completion metrics for one simulator result."""
    comp_time = result.get("completion_time")
    completed = result.get("completed", False)

    eventually_completed = bool(completed and comp_time is not None)
    deadline_met = bool(eventually_completed and comp_time <= deadline_ms)

    return {
        "eventually_completed": eventually_completed,
        "deadline_met": deadline_met,
        "completion_time_ms": comp_time if eventually_completed else None,
        "censor_time_ms": deadline_ms,
    }
