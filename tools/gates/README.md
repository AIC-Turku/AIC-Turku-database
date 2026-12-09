# Vendored MorphoBricks gate scanners

`scan.py` and `code_rules.py` are byte-exact copies of
[MorphoBricks-Spec](https://github.com/CellMigrationLab/MorphoBricks-Spec) `tools/gates/`
at commit `f67d9d441a3beea2dc9d4416cef5c95d45bcb97f` (2026-12-08). Do not edit them here: fix the
Spec, then copy both files again and update the commit above.

They are run by `python -m scripts.code_gates` (see that module); this repository uses only
G5 (duplicated function bodies and repeated token runs) and the code-size rules.
