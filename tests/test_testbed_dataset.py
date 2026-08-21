import csv
import json
import os

from experiments import prepare_linux_testbed_dataset as prep


def test_selected_scenarios_have_explicit_synthetic_provenance():
    rows = prep.read_source()
    scenarios = prep.select_scenarios(rows)
    assert len(scenarios) == 24
    assert all(row["source_type"] == "simulation_derived" for row in scenarios)
    assert {row["configured_loss_model"] for row in scenarios} == {
        "independent", "gilbert_elliott"
    }


def test_manifest_is_balanced_and_unique():
    scenarios = prep.select_scenarios(prep.read_source())
    manifest = prep.build_manifest(scenarios)
    expected = 24 * len(prep.PROFILES) * len(prep.MECHANISMS) * prep.REPETITIONS
    assert len(manifest) == expected
    assert len({row["run_id"] for row in manifest}) == expected
    assert [row["run_order"] for row in manifest] == list(range(1, expected + 1))


def test_measured_schema_separates_configured_and_observed_fields(tmp_path):
    out = tmp_path / "measured.csv"
    prep.write_csv(str(out), prep.RESULT_FIELDS, [])
    with open(out, newline="", encoding="utf-8") as handle:
        fields = next(csv.reader(handle))
    assert "configured_rtt_ms" in fields
    assert "observed_rtt_median_ms" in fields
    assert "qlog_path" in fields and "pcap_path" in fields
    assert "source_type" in fields
