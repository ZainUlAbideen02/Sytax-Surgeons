# Pakistan locations seed data

`pakistan_locations_census_2023.csv` is the checked-in 591-row extract
`data/sources/census-2023-admin-units.csv` from
[PakDataKit](https://github.com/chmuzamil/pakdatakit), retrieved on
2026-12-12. The upstream repository records the extract as checked on
2026-11-16 and attributes it to Pakistan Bureau of Statistics (PBS), 7th
Population and Housing Census 2023, Table 1 by district. Its upstream license
is MIT; the upstream license text is included here.

The CSV's `district` column is the **census district**. The migration uses that
column as the parent for every row and never uses later `currentDistrict`
assignments. `unit` values of type `tehsil`, `taluka`, `sub-division`,
`sub-tehsil`, or `de-excluded area` are stored under the application's
`tehsil` location kind. The source's `division` and `type` values are retained
in the CSV for provenance but do not create extra location levels.

| Census area | Districts | Tehsil-level units |
| --- | ---: | ---: |
| Punjab | 36 | 146 |
| Sindh | 30 | 138 |
| Khyber Pakhtunkhwa | 35 | 148 |
| Balochistan | 34 | 158 |
| Islamabad Capital Territory | 1 | 1 |
| **Total** | **136** | **591** |

The totals match PBS's 2023 administrative-unit counts. This is a 2023 census
baseline, not a claim that these are today's district boundaries. Later-created
districts and tehsils are intentionally not inferred or reassigned. Azad Jammu
and Kashmir and Gilgit-Baltistan remain at their existing top-level locations;
their districts and tehsils are not included because the cited census tables
do not cover them. The source data should be reviewed against an official,
complete replacement before changing that scope.

Source references:

- [PakDataKit DATA.md — divisions and tehsils](https://github.com/chmuzamil/pakdatakit/blob/main/DATA.md)
- [PBS 2023 Census Table 1 — district tables](https://www.pbs.gov.pk/result-excel/)
- [PBS Administrative Units (as of 2023-03-01)](https://www.pbs.gov.pk/wp-content/uploads/2020/07/Administrative-Units-2023.pdf)
