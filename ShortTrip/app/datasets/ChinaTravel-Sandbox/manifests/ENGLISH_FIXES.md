# ChinaTravel English Sandbox Fixes

This release is a static export of the English sandbox database with
canonical concept labels. It can replace the original `database_en`
directory without requiring runtime alias normalization.

## Summary

- Canonicalized cells: 1119
- Alias rules that matched source data: 27
- Attraction rows checked: 3413
- Restaurant rows checked: 4655
- Accommodation rows checked: 3866
- Database files included: 132
- Non-target fields and non-CSV data are unchanged.
- `.DS_Store` and Python cache files are excluded.

## Canonicalization Table

| Dataset | Original value | Canonical value | Changed rows | Cities |
| --- | --- | --- | ---: | ---: |
| attraction | `Art Museum` | `Art museum` | 101 | 9 |
| attraction | `Cultural Attractions` | `Cultural Landscape` | 153 | 3 |
| attraction | `Historical Site` | `historical site` | 98 | 2 |
| attraction | `Natural Scenery` | `natural scenery` | 66 | 1 |
| attraction | `Park` | `park` | 113 | 2 |
| attraction | `red tourism sites` | `Red tourism sites` | 2 | 1 |
| attraction | `university campus` | `University campus` | 17 | 7 |
| restaurant | `Bread and Desserts` | `Bakery and Desserts` | 38 | 2 |
| restaurant | `cafe` | `coffee shop` | 16 | 1 |
| restaurant | `Fast food and simple meals` | `Fast food and casual dining` | 11 | 2 |
| restaurant | `hot pot` | `Hot pot` | 269 | 5 |
| accommodation | `Air Purifier` | `Air purifier` | 2 | 1 |
| accommodation | `Bed and Breakfast` | `homestay` | 2 | 1 |
| accommodation | `Bed and breakfast` | `homestay` | 13 | 1 |
| accommodation | `Designer Hotel` | `Designer hotel` | 12 | 5 |
| accommodation | `Family Theme Room` | `Family-themed room` | 1 | 1 |
| accommodation | `Family-themed Room` | `Family-themed room` | 6 | 3 |
| accommodation | `Great View from the Window` | `Great view from the window` | 22 | 2 |
| accommodation | `Scenic Window View` | `Great view from the window` | 5 | 1 |
| accommodation | `Instagrammable swimming pool` | `Instagrammable pool` | 39 | 5 |
| accommodation | `Chess and Card Room` | `Mahjong and Card Game Room` | 7 | 3 |
| accommodation | `Mahjong and Card Room` | `Mahjong and Card Game Room` | 10 | 1 |
| accommodation | `Serviced Apartment` | `Hotel Apartment` | 11 | 3 |
| accommodation | `small but beautiful` | `small and beautiful` | 2 | 2 |
| accommodation | `SPA` | `Spa` | 0 | 0 |
| accommodation | `Stunning night views` | `Stunning Night Views` | 2 | 1 |
| accommodation | `Swimming pool` | `Swimming Pool` | 99 | 3 |
| accommodation | `viral swimming pool` | `Instagrammable pool` | 2 | 1 |

Rules with zero changed rows are retained as compatibility aliases
for generated DSL, but no matching value existed in this database snapshot.

## POI Name Compatibility

The database already stores `Sola Bistro` consistently in both the
Shanghai restaurant table and POI index. The evaluator separately maps
the mistranslated query value `Bistro Sola` to `Sola Bistro`; therefore
this static export does not modify or duplicate that POI row.

## Validation

- Source and exported database file lists match after excluding system files.
- All CSV schemas and row counts match the source.
- Only the three documented concept fields changed.
- No configured non-canonical concept label remains.
- Every non-target database file is byte-identical to the source.
