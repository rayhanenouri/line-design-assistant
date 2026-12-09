"""REQ-PLT-*: platform indicators are exact and hand-checkable."""

import pytest

from lda.model import sample_line


def test_takt_and_capacity():  # REQ-PLT-01
    line = sample_line()
    k = line.kpis()
    assert k["takt_s"] == 144.0  # 16 h x 3600 / 400
    assert k["bottleneck"] == "Câblage"
    assert k["capacity_per_day"] == 222  # 57600 / 260
    assert k["meets_demand"] is False
    assert k["stations_over_takt"] == ["Perçage", "Câblage"]


def test_balance_efficiency():  # REQ-PLT-01
    assert sample_line().kpis()["balance_efficiency_pct"] == pytest.approx(59.6, abs=0.05)


def test_parallel_operators_share_cycle():  # REQ-PLT-02
    line = sample_line()
    line.find("Câblage").operators = 2
    assert line.find("Câblage").effective_cycle_s == 130
    assert line.kpis()["bottleneck"] == "Perçage"


def test_simulation_is_reproducible():  # REQ-PLT-03
    a, b = sample_line().simulate(days=30, seed=1), sample_line().simulate(days=30, seed=1)
    assert a == b
    assert a["worst_day"] <= a["mean_output"] <= a["best_day"]


def test_round_trip_through_dict():  # REQ-OPS-02
    from lda.model import Line

    line = sample_line()
    line.find("Câblage").operators = 2
    assert Line.from_dict(line.to_dict()).kpis() == line.kpis()
