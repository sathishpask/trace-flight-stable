# -*- coding: utf-8 -*-
"""
test_plot_provenance.py
=======================
Tests that no plotting functions import the simulator or transport modules.
"""

import re

# Importing or constructing the simulator is forbidden; the bare word may
# appear as a text label in architecture diagrams.
SIMULATOR_USE = re.compile(r"from\s+traceflight\.transport|import\s+[^\n]*\bSimulator\b|\bSimulator\s*\(")

def test_generate_figures_imports():
    # Read the generate_figures.py file to ensure it does not import simulator or transport
    import os
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    fig_script = os.path.join(base_dir, "experiments", "generate_figures.py")
    
    if os.path.exists(fig_script):
        content = open(fig_script, "r", encoding="utf-8").read()
        
        # Check that it doesn't import from traceflight except maybe models (for labels/PROFILES list)
        # It must NEVER run simulations
        assert "run_simulation" not in content
        assert not SIMULATOR_USE.search(content)
        assert "estimate_cfb" not in content
