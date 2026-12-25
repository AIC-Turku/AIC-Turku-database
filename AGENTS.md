# AIC-Turku Database Dataflow Rules

Read [README.md](README.md) for what the site offers and how it is built. This repository and its site are
public: do not add private contact details, bookings or passwords.

## Authoritative Dataflow

All production data should flow through this single authoritative path:

YAML instrument specs
-> schema validation
-> canonical parser / normalizer DTOs
-> derived view DTOs
-> dashboard display
-> LLM inventory export
-> methods page
-> virtual microscope
-> audit/reporting tools

## Required Rules

1. YAML is the authored source of truth.
2. Schema and validation define what valid YAML means.
3. Canonical DTOs are the source of truth for downstream code.
4. Dashboard pages, LLM inventory files, methods pages, and the virtual microscope must all consume canonical DTOs or explicitly named derived view DTOs generated from canonical DTOs.
5. Downstream code must not independently reinterpret raw YAML when canonical DTO data is available.
6. Downstream code must not invent missing hardware, optical-path, method, route, source, detector, software, or metadata values.
7. Missing required DTO fields should produce explicit diagnostics, not silent fallbacks.
8. Derived display DTOs are allowed, but they must be clearly separated from canonical DTOs.
9. The virtual microscope must use the canonical light-path DTO, not dashboard display DTOs.
10. The dashboard display may use dashboard-specific view DTOs, but those view DTOs must be derived from canonical DTOs.
11. The LLM inventory export must use canonical DTOs plus explicitly documented derived summaries.
12. The methods page must use canonical instrument/method DTOs plus explicitly documented derived summaries.
13. Legacy import/adapters are allowed only in migration or audit tooling, not in production build paths unless explicitly marked as compatibility mode.
14. Route IDs, route names, route order, splitter branch IDs, selected execution, method metadata, display names, instrument status, and hardware capabilities must come from YAML/schema/canonical DTOs.
15. Avoid hardcoded vocabularies, hidden aliases, compatibility fallbacks, and UI-side inference in production dataflow.
16. If a display needs a fallback label such as "Unknown", it must be visibly diagnostic and must not be used as authoritative data.

## Licences

`REUSE.toml` lists who owns each file and how others may use it. For a new picture, font, dataset or copied code, add who made it and its licence there. Ask the maintainer; do not guess, and do not choose or change a licence. Check: `python tools/check_licences.py`. The two files named in `tools/shared-checks.json` are shared by several projects: do not change them here (`python tools/check_shared.py`).

## Ledger Updates

`docs/ledger_gaps.md` lists what the instrument records do not yet say — the light
sources with no recorded role, the detectors no light path reaches, the filter
positions with no transmission bands, and so on. It is what the public tools
cannot work around, so it is the working list of questions for facility staff.

It is generated from the records, not maintained by hand:

- after changing any file under `instruments/` (including `instruments/retired/`),
  run `python -m scripts.ledger_gaps` and commit the regenerated
  `docs/ledger_gaps.md` in the same change;
- `python -m scripts.ledger_gaps --check` exits non-zero when the committed file no
  longer matches the records. Run it before proposing a ledger change, and treat a
  failure as "regenerate", never as "edit the Markdown".

Filling a gap should make the list shorter. If a ledger edit leaves the count
unchanged, the field that was edited is not one the tools depend on, which is worth
saying explicitly in the change description. Where a field is genuinely not
applicable to an instrument, record that explicitly rather than leaving it blank:
the tools can then stop asking, and the entry leaves this list.

Never fill a gap by assumption to make the list shorter. An unrecorded fact is a
question for staff, not a value to invent.

## Light-Path Reference

`docs/light_path_model.md` is the light-path contract: the field reference, the
validator diagnostics, and the DTO shapes. Everything mechanical in it is derived
from `schema/instrument_policy.yaml`, `scripts/validation/`, and the DTO builders,
so the document cannot disagree with the code.

- after changing the canonical schema section, a light-path validator diagnostic,
  a DTO builder, or an instrument ledger, run `python -m scripts.light_path_model`
  and commit the regenerated `docs/light_path_model.md` in the same change;
- `python -m scripts.light_path_model --check` exits non-zero when the committed
  file is stale. Treat a failure as "regenerate", never as "edit the Markdown";
- the prose sections — why a route family is not a technique, why method mappings
  are authored rather than inferred, what is deliberately not canonical — are
  authored in `scripts/light_path_model.py`. Edit them there.

A new validator diagnostic appears in the table with a placeholder description
until one is written into `DIAGNOSTIC_NOTES`. That placeholder is the reminder,
not an acceptable committed state.

## Maintenance and QC Records

`python -m scripts.event_problems` fails when a maintenance or QC record has a new
misspelt field, wrong value or missing required field. Repair the record, or ask staff
for the missing fact. Do not add entries to `tools/event_problems_baseline.json`; after
repairing an older record, run it with `--lower-baseline`.

## Fields of the Microscope Files

`python -m scripts.instrument_fields` fails on a field the schema does not have. Correct the
spelling. When the field is really needed, add it to `schema/instrument_policy.yaml` with the
owner's agreement, and regenerate the template; do not add it to
`tools/instrument_fields_baseline.json`.

## Duplicated and Oversized Code

`python -m scripts.code_gates` runs MorphoBricks' duplicate-code scanner (G5) and its
size rules over `scripts/`, plus the dead ends of the data-flow map (below). The findings that already exist are listed in
`tools/code_gates_baseline.json`, and CI fails when a finding is new or larger:

- remove a duplicate rather than adding it to the baseline;
- after fixing one, run `python -m scripts.code_gates --lower-baseline` and commit
  the smaller baseline (CI also fails until you do);
- `--write-baseline` re-records everything; use it only for a deliberate reset,
  and say why in the change description.

`tools/gates/` holds unchanged copies of MorphoBricks-Spec's scanners; never edit
them here.

## Independent review

Before a change to code, checks, Actions, schemas, licences or what becomes public is merged, an agent
that did not write it reviews it. Start one without this conversation, or ask the owner to. Give it the
number of the pull request, and say what is unfinished on purpose. A corrected typo or an ordinary new
record does not need this.

If you are the reviewer:

- Follow this section as it is on `main`. Change nothing on GitHub; work in your own new copy.
- Read the change before you run it. If it comes from a stranger, run it only where there are no
  passwords or private files. Use invented data, and keep private details out of the report.
- Check that each claim in the description is true, and that the pull request points at `main`.
- Run the checks and builds on `main` and on the change, without steps that publish or write issues.
  Compare the results: the description must explain every difference.
- Try to break it: files that passed before, things people really do, mistakes, and tests that cannot fail.
- Look for private information that becomes public, permissions that are too wide, owners or licences
  that nothing confirms, and other places that need the same change.
- Report first in two plain sentences: is it safe, and what must the owner decide? Then the verdict
  (merge, merge after corrections, or do not merge) and the commit, and the problems, the most serious
  first: where, how you showed it, what happens because of it, and the smallest correction. Say what you
  only suspect and what you could not check. No remarks about style.

If you wrote the change, check each finding before you correct it; a reviewer can be wrong. Tell the owner
which ones you did not follow and why. Do not merge unless the owner asked you to.

## Data-Flow Map

`docs/dataflow_map.md` lists every function of `scripts/` and of the browser
scripts, the code that reads it, and the consumer it ends at (pages, virtual
microscope, Methods generator, LLM file, audit PDFs, or a CI/README command).
Each function carries a Flow ID: `(Flow RG-012)` at the end of its docstring's
first line in Python, `// Flow VMA-012` on the line above it in JavaScript.

- after adding functions, run `python -m scripts.dataflow_map --assign-ids`, then
  `python -m scripts.dataflow_map`, and commit both; CI runs `--check`;
- a function listed under *Dead ends* is used by nothing that ships: delete it,
  or wire it to its consumer; do not keep code only its tests read. The code
  gates count each dead end as a finding (`DF ...: dead end`) in the same
  shrink-only baseline, so a new one fails CI and a removed one asks for
  `--lower-baseline`;
- a new file needs a Flow ID prefix in `scripts/dataflow/ids.py`, and a new
  command or page script an entry in `scripts/dataflow/graph.py`.

The document ends with a drift report: fields the ledgers author that no schema
rule covers, and rules no record uses. Neither is automatically a defect, but a
change that adds to either list should say why.

## Testing Guidance

- Run targeted pytest tests for parser, validator, dashboard builder, LLM export, methods page export, and VM contract.
- Run JS syntax checks:
  - `node --check scripts/templates/virtual_microscope_runtime.js`
  - `node --check scripts/templates/virtual_microscope_app.js`
- If full pytest is slow, run the narrowest relevant tests and report what was run.

Before you open a pull request, run what `.github/workflows/validate.yml` runs. The quick checks:

```bash
python tools/check_shared.py
python tools/check_licences.py
python -m scripts.generate_templates --check
python -m scripts.code_gates
python -m scripts.dataflow_map --check
python -m scripts.validate
python -m scripts.event_problems
python -m scripts.instrument_fields
```

Then the tests and the site:

```bash
PYTHONPATH=. python -m pytest -q
python -m scripts.dashboard_builder --strict
mkdocs build --strict
```

Do not loosen a check or a test to make it pass. Say what you changed, and what you could not check.

## Microscope inventory reviews

- Read complete instrument YAML files, including retired records, not just generated pages or audit totals. Keep synthetic fixtures separate from staff questions.
- Trace each declared route from its sources, through optics and branches, to the actual detector or eyepiece. Look for unreferenced hardware and conflicts between installed capabilities and route definitions. Do not assume every microscope has an epi-fluorescence layout.
- Distinguish missing hardware facts from not-applicable metadata, unsupported models, historical uncertainty and experiment-specific settings. A broadband lamp does not need an invented single wavelength.
- Correct only facts supported by existing records or primary documentation for the exact recorded component. Link evidence in the ledger or review document. Unknown optics are not empty positions; nominal specifications are not measured transmission curves.
- For unresolved facts, draft short microscope-specific Slack questions in plain language: the software name/version, component label, data sheet, room, or a simple light-path drawing. Do not repeat information already present or ask staff to dismantle instruments.
- Ask when hardware/software changes took effect and how that date is known. Do not use Git commit dates as installation dates.
- Keep staff questions separate from implementation defects. Never invent data to make a completeness check pass. Submit fixes in a PR; do not merge or post Slack messages without explicit authorization.
