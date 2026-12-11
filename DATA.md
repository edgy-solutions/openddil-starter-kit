# What the recording holds

Read this before you trust a result. A unit that reads a field this recording doesn't carry sees nothing, and passes.

This describes release `recording-rev45-20261128`, the kit's default recording. The older recording stays available as release `recording-rev30`; its description is this file as of commit e6f53a9 (`git show e6f53a9:DATA.md`).

The recording comes from a two-edge test system whose entities are generated tracks. It isn't an observation of anything real. The capture ran from 2026-11-28 19:32 UTC to 2026-12-05 14:21 UTC, on one software build (chart revision 45), and covers 17 assets.

The raw records' broker times run from 2026-11-28 19:11 UTC to 2026-12-05 14:15 UTC. The first ones come before the start: the start snapshot of the wear unit's state already accounts for them, and `data/MANIFEST.md` says how a replay that loads that snapshot skips them. A unit replayed from empty state, as `run_replay.py` does, reads them all.

## Files

`data/<edge>/<topic>.<first-offset>-<last-offset>.gz`: gzip text, one record per line, four space-separated columns:

```
offset  broker-time-ms  key-base64  value-base64
```

Files of one topic join end to end in offset order, and may overlap by a record or two: `run_replay.py` handles that.

| edge | raw-sensor-stream | derived-sustainment | state changelog, start | state changelog, end |
|---|---:|---:|---:|---:|
| edge-01 | 1,055,902 | 1,055,906 | 37,256 | 521,294 |
| edge-02 | 938,503 | 938,507 | 49,185 | 384,583 |

- **raw-sensor-stream** is the input: `openddil.telemetry.v1.EntityTelemetryEvent` (bindings in `harness/openddil/`). This is what your unit is replayed over.
- **derived-sustainment** is what the production wear unit emitted from that input. You can read it as a worked example of an output.
- **the state changelog** (`openddil-<edge>-prognostics_accumulators-changelog`) is that unit's state: one snapshot taken at the start of the capture, and one at the end under `final/`.

`data/MANIFEST.md` describes the capture; `data/manifest.tsv` has one row per data file (pull time, offsets, line count, size, watermarks, chart revision); `data/t0.txt` holds the start's timestamp and offsets.

Asset names and callsigns aren't part of this export.

## What is NOT here

Whole streams that were not recorded:

- **Element telemetry** (per-component health). A unit that reads it can't be tested on this data.
- **Tactical events and telemetry windows** (the outputs of the other units).
- **Anything from a tier above the edge.**

Fields declared on the input message that never appear in these 1,994,405 records:

```
asset.callsign
kinematics.acceleration
kinematics.angular_velocity
kinematics.dead_reckoning
sustainment.thermal
sustainment.power
sustainment.fluids
sustainment.consumables
sustainment.wear
sustainment.value_provenance
provenance.source_sequence
provenance.relay_chain
provenance.producer_stamp
operational_state
```

So the input carries no fluids, consumables, wear, thermal, power values, and no operational state. A unit that trends those will produce nothing here.

## What is here, and how narrow it is

| assets | records | records per asset (min, median, max) |
|---:|---:|---|
| 17 | 1,994,405 | 117,307, 117,313, 117,364 |

Populated fields, with the number of records carrying each:

| field | records |
|---|---:|
| `asset` | 1,994,405 |
| `asset.asset_id` | 1,994,405 |
| `asset.cbm_schema` | 1,642,350 |
| `asset.configuration_baseline` | 1,877,041 |
| `asset.dis_entity_id` | 1,994,405 |
| `asset.dis_entity_type` | 1,994,405 |
| `asset.domain_authority` | 1,642,350 |
| `asset.force` | 1,994,405 |
| `asset.platform_type` | 1,994,405 |
| `asset.platform_variant` | 1,994,405 |
| `asset.subsystem` | 234,691 |
| `event_id` | 1,994,405 |
| `kinematics` | 1,994,405 |
| `kinematics.attitude` | 1,994,405 |
| `kinematics.position` | 1,994,405 |
| `kinematics.velocity` | 1,994,405 |
| `provenance` | 1,994,405 |
| `provenance.classification` | 1,994,405 |
| `provenance.edge_id` | 1,994,405 |
| `provenance.ingest_time` | 1,994,405 |
| `provenance.originator_nation` | 1,988,540 |
| `provenance.producer_id` | 1,994,405 |
| `provenance.region_id` | 1,994,405 |
| `provenance.releasable_to` | 117,313 |
| `provenance.sample_time` | 1,994,405 |
| `provenance.source_protocol` | 1,994,405 |
| `schema_revision` | 1,994,405 |
| `sustainment` | 1,994,405 |
| `sustainment.health` | 1,994,405 |

**Speed.** 1,994,405 records carry a velocity (units seen: m/s). Magnitude min 3.09, median 7.74, max 106.60; 0 records are under 1 m/s. These tracks essentially never stop, so stopped-to-moving behaviour isn't exercised here.

**Positions.** Geocentric latitude 28.1 to 70.4, longitude -132.6 to -74.9.

**Nation labels** (fictional), assets per label: (none): 1, ATL: 10, BDR: 6. Unlabelled assets: 1. An output from an unlabelled source must stay unlabelled, so test yours on one of these.


## Using it

The records' own sample time is what your unit should read. Broker time is when the record arrived, and a replay doesn't reproduce arrival order across assets. Per asset, the order is preserved.
