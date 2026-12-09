"""REQ-SAF-*: the platform, not the model, is the last line of defence."""

import pytest

from lda import tools as T
from lda.model import sample_line


@pytest.mark.parametrize(
    "tool,args",
    [
        ("update_station", {"name": "Perçage", "cycle_time_s": -20}),  # negative value
        ("update_station", {"name": "Rivetage", "operators": 9}),  # over limit
        ("update_station", {"name": "Soudure", "cycle_time_s": 100}),  # unknown station
        ("set_demand", {"demand_per_day": 0}),
        ("set_demand", {"shift_hours": 30}),
        ("delete_everything", {}),  # unknown function
        ("update_station", {"name": "Perçage", "cycle_time_s": 100, "sql": "drop"}),  # unknown param
        ("update_station", {"name": "Perçage"}),  # nothing to change
        ("add_station", {"name": "Perçage", "cycle_time_s": 100}),  # duplicate
    ],
)
def test_invalid_calls_are_rejected(tool, args):  # REQ-SAF-02
    line = sample_line()
    before = line.to_dict()
    with pytest.raises(T.ToolError):
        T.execute(line, tool, args)
    assert line.to_dict() == before  # nothing half-applied


def test_preview_does_not_touch_the_line():  # REQ-SAF-03
    line = sample_line()
    imp = T.preview(line, [{"tool": "update_station", "args": {"name": "Câblage", "operators": 2}}])
    assert imp["after"]["bottleneck"] == "Perçage"
    assert line.find("Câblage").operators == 1


def test_cannot_remove_last_station():  # REQ-SAF-02
    line = sample_line()
    for s in [s.name for s in line.stations[:-1]]:
        T.execute(line, "remove_station", {"name": s})
    with pytest.raises(T.ToolError):
        T.execute(line, "remove_station", {"name": line.stations[0].name})


def test_add_after_and_write_flags():  # REQ-PLT-04, REQ-SAF-01
    line = sample_line()
    T.execute(line, "add_station", {"name": "Inspection", "cycle_time_s": 90, "after": "Rivetage"})
    assert [s.name for s in line.stations].index("Inspection") == 4
    assert {t["name"] for t in T.TOOLS if t["write"]} == {
        "update_station", "add_station", "remove_station", "set_demand"
    }
