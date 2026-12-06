# Sandbox Data Quality Corrections (2026.08.2)

## Canonical cuisine policy

The canonical executable Chinese cuisine value for the 66 corresponding
Shanghai restaurant rows is `本帮菜`. The English rows continue to use
`Shanghai cuisine`.

Natural-language queries are intentionally not normalized: expressions such
as “上海菜”, “本帮菜”, “上海特色美食”, and “当地特色菜” remain valid linguistic
variants. Only the executable DSL and sandbox values are canonicalized.

Release `2026.08.1` briefly changed these 66 Chinese values to `上海菜`.
Release `2026.08.2` restores them to `本帮菜`. No restaurant name, price,
coordinate, opening hour, recommendation, or other field changed.

## Retained Fuchun cruise repair

The corrected closing time for attraction row `id=198` remains `18:00` in
both languages, allowing its published 3.0–3.5 hour recommended visit duration
to fit inside the `14:00–18:00` operating interval:

- `富春山居号游船`
- `Fuchun Mountain Residence Cruise`

## Validation

- Compared with `2026.08.1`, exactly one Chinese source file differs.
- Exactly 66 rows differ, and `cuisine` is the only changed field.
- All 132 English source files are byte-identical to `2026.08.1`.
- Chinese and English source layouts remain parallel at 132 files each.
- All 14 Parquet outputs passed round-trip validation.
- Raw ZIP archives contain the evaluator-compatible databases.
