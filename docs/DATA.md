# Data

## Source

DataSF dataset `nuek-vuh3`, San Francisco Fire Department and EMS Dispatched Calls for
Service: `https://data.sf.gov/resource/nuek-vuh3.json`

The dataset is live and updated daily. Extracts are date-scoped, reproducible and saved
as local snapshots in `data/` (never in Git, except the small files of D23); the app never downloads at startup, and the
demo must not depend on a live external request. Each snapshot records its source,
extraction date, the source's own `data_as_of`, filters, transformations and quality
checks (see `data/sf_ems_<year>_info.json`).

Build the current extract with:

```bash
uv run python -m secondsmatter.data 2025
```

## The list of places

`data/sf_places.csv` is what the assistant searches to find where an incident is (D29). It is
in Git, because the application reads it at run time. Rebuild it (about a minute) with:

```bash
uv run python -m secondsmatter.places
```

| Kind | Rows | DataSF dataset |
|---|---|---|
| `corner` | 10,506 | Intersections by Each Cross Street Permutation, `jfxm-zeee` |
| `house` | 5,059 | Addresses with Units, `ramy-di5m` |
| `place` | 2,068 | City Landmarks `97yj-54sx`, City Facilities `nc68-ngbr`, Recreation and Parks Properties `gtr9-ntp6` |
| `neighborhood` | 41 | Analysis Neighborhoods, `j2bu-swwd` |

Every row has coordinates. A `house` row is a stretch of one side of a street whose houses are
in the same neighborhood, with the positions of its first and last house; a house in between is
placed in proportion to its number. In 3,000 addresses checked, the neighborhood was always
right and the position typically 17 m off. A `neighborhood` row is the average position of its
corners.
A corner or a place gets the neighborhood whose outline contains its point, so one that lies
on a border can differ from the neighborhood the dispatch data gives it. The datasets are
under the Public Domain Dedication and License, except that `jfxm-zeee` states no licence of
its own; DataSF's terms apply that licence unless a page says otherwise.

## The table of zones

`data/sf_zones.csv` has one row for each of the 41 neighborhoods. It is in Git and is built by
the command above, together with the local tables.

| Column | What it is |
|---|---|
| `latitude`, `longitude` | Average position of its incidents: the centre used for coverage |
| `incidents` | Incidents of 2025 that received an ambulance (131,556 in total) |
| `median_minutes_to_scene` | From the first ambulance sent to the first one that arrived |

Only incidents with an ambulance count, because the others (mostly alarms) use none. In the
source a missing neighborhood is the text `None`; those incidents are left out.

The same command prints the travel time formula and its error (D27). The numbers are copied by
hand into `TRAVEL_TIME` in `src/secondsmatter/eta.py`, because the application does not have the
2025 tables.

## The table of ambulances

`data/sf_fleet.csv` has one row for each of the 124 ambulance units of 2025, the most used first.
It is in Git and is built by the same command. The simulated fleet takes its identifiers and
types from here (D30).

## The trap: rows are unit responses, not incidents

Each row is **one unit sent to an emergency**, so several rows can describe the same
emergency. Counting rows as demand overcounts it. Deduplicate at incident level for
demand, and keep the response table separately for resource analysis.

| 2025 snapshot | Count |
|---|---|
| Responses (one row per unit sent) | 369,089 |
| Incidents (one row per emergency) | 183,325 |

Both match the API's own counts. An earlier January 2025 audit found the same pattern at
a smaller scale: 33,196 response rows for 16,374 incidents.

## What the data does not contain

- Incident coordinates are **not** vehicle GPS positions.
- There are no fleet rosters, shifts or availability, so unit availability has to be
  simulated.
- A unit has no home base. In 2025 a unit's most common station area covers only 16% of
  its responses (median), so a "home area" cannot be derived; start positions must be
  simulated.
- Care level belongs to the shift, not the vehicle: 53 of the 124 ambulance units switch
  between ALS and non-ALS. `data/sf_fleet.csv` therefore stores `als_share`.
- 124 ambulance IDs appear in 2025, but about 66 are dispatched on a typical day (41 MEDIC,
  18 PRIVATE, 7 BLS). 27 IDs have fewer than 50 responses, some only one.
- Those 66 work in shifts. **At one moment** far fewer are on duty: about 38 at 15:00, of which 14
  free, and 13 at 05:00. This is an estimate (`notebooks/03_fleet_exploration.ipynb`): a unit counts
  as on duty if it is busy, or worked in the last 3 hours and is sent again in the next 3.

## Unverified assumptions

- `MEDIC`, `BLS` and `PRIVATE` are *candidate* ambulance types; their eligibility is
  unverified. `als_unit` is the observed field.
- The 2025 snapshot has 124 distinct ambulance units, a median of 8.2 min from dispatch
  to on-scene and 70.2 min busy.
- `original_priority` and `final_priority` are extracted and kept, and `final_priority` has
  only two levels in 2025: `3` (103,907 incidents) and `2` (79,418). **What each code means
  is not confirmed** against the dataset's own documentation. Nothing about urgency may rest
  on it until someone checks, and until then it is a label, not a severity.

## Quality findings (period-specific — revalidate for any other period)

- 2025: 1,326 of 369,089 responses (0.4%) have impossible negative durations, stored as
  empty.
- January 2025: of 12,697 ambulance-type rows, one lacked `available_dttm` and 85 had
  negative dispatch-to-available durations.

Validate chronology and coverage before modelling.

## Rules when working with this data

- Keep **observed facts**, **derived estimates** and **synthetic assumptions** separate,
  and label them wherever they are shown to the user.
- The API's column set varies between queries (36 or 37 columns), so extracts use an
  explicit column list.
- Timestamps are local San Francisco time with no time zone; take care around
  daylight-saving changes.
- San Francisco patterns do not transfer to Lisbon. Any Lisbon scenario is an
  assumption-driven demonstration and must say so.
