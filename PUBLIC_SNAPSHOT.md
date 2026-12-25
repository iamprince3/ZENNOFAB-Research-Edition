# Public source snapshot

- Original independent project: ZENNOFAB v10 candidate, Prince Kumar.
- Source snapshot: audited current original commit 9caf14c1187d93a487fe061eb895312080ccb05a. The original private Git history (48 commits and 16 tags) is intentionally preserved privately rather than copied into this public history, which starts with a new, no-reply-attributed commit.
- 285 unchanged original tracked files retained, apart from the revised public README. Seven unreferenced legacy WebP illustrations in assets/ are intentionally excluded because their separate asset provenance is unclear. No application code or existing verified screenshot was fabricated. No raw dataset, local database, actual environment secret, credentials, or dependency installation is included.
- Original prior reports document 189/189 tests, 1,050/1,050 stress checks and actual recorded browser evidence; these are historical reported results, not a new full-suite validation of this clean repository. Recorded external data are not redistributed.
- This source-only publication is a portable, software-only academic beta. Install compatible dependencies per the README. Run the supplied example to generate synthetic local data when required. Do not deploy as a certified physical system.

## Publication checks


Actual synthetic-day smoke and focused simulation unit tests executed in the public staging copy:

```text
Synthetic 24-hour industrial site (UTC)
No battery: load=1320.00 kWh, solar=480.00 kWh, grid import=900.00 kWh, grid export=60.00 kWh, battery loss=0.00 kWh, stored change=0.00 kWh, residual=0.00e+00 kWh
With battery: load=1320.00 kWh, solar=480.00 kWh, grid import=892.80 kWh, grid export=50.00 kWh, battery loss=2.80 kWh, stored change=0.00 kWh, residual=-4.53e-14 kWh
SOC: start=50.0%, min=50.0%, max=61.3%, end=50.0%

test_baseline_keeps_imports_and_exports_separate_across_time (test_simulation.SimulationTests.test_baseline_keeps_imports_and_exports_separate_across_time) ... ok
test_battery_can_land_on_both_operating_bounds (test_simulation.SimulationTests.test_battery_can_land_on_both_operating_bounds) ... ok
test_battery_replays_half_hour_schedule_and_accounts_for_open_cycle (test_simulation.SimulationTests.test_battery_replays_half_hour_schedule_and_accounts_for_open_cycle) ... ok
test_discharge_offsets_load_before_exporting_to_utility (test_simulation.SimulationTests.test_discharge_offsets_load_before_exporting_to_utility) ... ok
test_minute_level_interval_and_final_boundary (test_simulation.SimulationTests.test_minute_level_interval_and_final_boundary) ... ok
test_profile_values_are_snapshots_of_caller_inputs (test_simulation.SimulationTests.test_profile_values_are_snapshots_of_caller_inputs) ... ok
test_rejects_inconsistent_profile_lengths_and_units (test_simulation.SimulationTests.test_rejects_inconsistent_profile_lengths_and_units) ... ok
test_rejects_invalid_interval_or_unrepresentable_end (test_simulation.SimulationTests.test_rejects_invalid_interval_or_unrepresentable_end) ... ok
test_rejects_misaligned_or_missing_dispatch_values (test_simulation.SimulationTests.test_rejects_misaligned_or_missing_dispatch_values) ... ok
test_rejects_missing_duplicate_unsorted_gap_and_non_utc_timestamps (test_simulation.SimulationTests.test_rejects_missing_duplicate_unsorted_gap_and_non_utc_timestamps) ... ok
test_rejects_missing_nonfinite_and_negative_profile_values (test_simulation.SimulationTests.test_rejects_missing_nonfinite_and_negative_profile_values) ... ok
test_rejects_partial_battery_configuration (test_simulation.SimulationTests.test_rejects_partial_battery_configuration) ... ok
test_rejects_power_bounds_and_reports_the_offending_timestamp (test_simulation.SimulationTests.test_rejects_power_bounds_and_reports_the_offending_timestamp) ... ok
test_rejects_soc_bounds_and_initial_energy (test_simulation.SimulationTests.test_rejects_soc_bounds_and_initial_energy) ... ok
test_rejects_unrepresentable_interval_energy_and_horizon_totals (test_simulation.SimulationTests.test_rejects_unrepresentable_interval_energy_and_horizon_totals) ... ok
test_synthetic_csv_is_labelled_and_reproducible (test_simulation.SimulationTests.test_synthetic_csv_is_labelled_and_reproducible) ... ok
test_synthetic_day_is_reproducible_and_energy_totals_are_expected (test_simulation.SimulationTests.test_synthetic_day_is_reproducible_and_energy_totals_are_expected) ... ok

----------------------------------------------------------------------
Ran 17 tests in 0.023s

OK
```
