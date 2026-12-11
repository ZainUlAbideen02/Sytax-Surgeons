# Location data coverage

The `locations` table is the source for both **My Location** and **Explore
Region**. Alembic revision `0006_locations_census_2023` seeds the
district and tehsil hierarchy for the PBS 2023 census areas. It retains the
2023 district-parent mapping, so a later district split does not silently move
a census tehsil to a new district.

The migration adds 136 districts and 591 tehsil-level units:

| Area | Districts | Tehsil-level units |
| --- | ---: | ---: |
| Punjab | 36 | 146 |
| Sindh | 30 | 138 |
| Khyber Pakhtunkhwa | 35 | 148 |
| Balochistan | 34 | 158 |
| Islamabad Capital Territory | 1 | 1 |

The underlying census records include tehsils, talukas, sub-divisions,
sub-tehsils, and one de-excluded area. The application stores all of these at
the `tehsil` location kind; the original type is retained in the CSV for
provenance. The migration is additive and its downgrade preserves these
reference rows so saved user locations and opportunity coverage are not
cascaded away.

Azad Jammu and Kashmir and Gilgit-Baltistan keep their existing top-level
locations. This data extract does not include their districts or tehsils, and
the migration does not infer them. The seed is a dated 2023 baseline, not a
current administrative-boundary service. See
[`backend/migrations/data/README.md`](../backend/migrations/data/README.md)
for source, retrieval date, license, and scope.
