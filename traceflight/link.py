# -*- coding: utf-8 -*-
"""
link.py
=======
Serialization delay, link queues, and loss model simulations.
"""

def get_serialization_delay(wire_bytes: int, bandwidth_mbps: float) -> float:
    """
    Calculate the serialization delay in milliseconds.
    Formula: (wire_bytes * 8) / (bandwidth_mbps * 1e6) * 1000.0
    """
    if bandwidth_mbps <= 0:
        raise ValueError("Bandwidth must be greater than zero.")
    return (8.0 * wire_bytes) / (bandwidth_mbps * 1e6) * 1000.0


def simulate_packet_loss(loss_rate: float, loss_model: str, ge_state: int,
                         p_good_to_bad: float, p_bad_to_good: float,
                         burst_loss_gb: float, rng) -> tuple:
    """
    Determine if a packet is lost based on the independent or Gilbert-Elliott loss model.
    Returns:
        (is_lost: bool, next_ge_state: int)
    """
    if loss_model == "gilbert_elliott":
        next_state = ge_state
        if ge_state == 0:
            if rng.random() < p_good_to_bad:
                next_state = 1
        else:
            if rng.random() < p_bad_to_good:
                next_state = 0

        p = (loss_rate * 0.1) if next_state == 0 else burst_loss_gb
        is_lost = rng.random() < p
        return is_lost, next_state
    else:
        is_lost = rng.random() < loss_rate
        return is_lost, ge_state
