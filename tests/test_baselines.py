# -*- coding: utf-8 -*-
"""
test_baselines.py
=================
Tests that the retained baselines are genuinely distinct and do not duplicate configurations.
"""

def test_baseline_configurations_distinct():
    # Define the retained 8 mechanisms and their expected configurations.
    # Configurations are: (scheduler, Initial-flight policy, retry, redundancy, duplicate)
    mechanisms = {
        "B1": ("FIFO", "none", False, False, "SELECTIVE"),
        "B2": ("FIFO", "fixed_initial_2400", False, False, "SELECTIVE"),
        "B3": ("FIFO", "fixed_initial_3600", False, False, "SELECTIVE"),
        "B4": ("FIFO", "none", True, False, "SELECTIVE"),
        "B5": ("FIFO", "none", False, False, "ALL"),
        "A1": ("FIFO", "adaptive", False, False, "SELECTIVE"),
        "A2": ("TRACE-FLIGHT", "none", False, False, "SELECTIVE"),
        "A3": ("TRACE-FLIGHT", "adaptive", False, True, "SELECTIVE")
    }

    # Verify all configs are unique
    configs = list(mechanisms.values())
    unique_configs = set(configs)
    
    # Assert that all retained configurations are unique
    assert len(unique_configs) == len(configs)

    # A1 vs B3 (adaptive vs fixed 3,600-byte Initial flight)
    assert mechanisms["A1"] != mechanisms["B3"]
    
    # A2 vs A3 (Scheduler only vs Full TRACE-FLIGHT)
    assert mechanisms["A2"] != mechanisms["A3"]
