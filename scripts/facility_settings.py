"""The settings that facility.yaml may contain."""

from __future__ import annotations

from typing import Any

# Every setting facility.yaml may contain. An unknown one is refused, because a
# misspelt `non_public_instrument_ids` would publish the withheld records.
FACILITY_FILE_KEYS: dict[tuple[str, ...], set[str]] = {
    (): {"facility", "branding"},
    ("facility",): {
        "short_name", "full_name", "site_name", "site_description",
        "source_repository_url", "public_site_url", "contact_url", "organization_url",
        "non_public_instrument_ids", "acknowledgements", "methods_generator",
        "plan_experiments", "objective_catalogue",
    },
    # xcelligence_addition is retired; methods_export explains what replaced it.
    ("facility", "acknowledgements"): {"standard", "additional", "xcelligence_addition"},
    ("facility", "methods_generator"): {"output_title", "instrument_data_url"},
    ("facility", "plan_experiments"): {"contact_button_label", "llm_inventory_asset_url"},
    ("branding",): {"logo", "favicon", "colors"},
}


def check_facility_file(loaded: Any) -> None:
    """Refuse a facility.yaml that has no facility section, a wrong shape or an unknown setting.  (Flow FS-001)"""
    for path, known in FACILITY_FILE_KEYS.items():
        part: Any = loaded
        for name in path:
            part = part.get(name) if isinstance(part, dict) else None
        if part is None and path:
            continue
        where = ".".join(path) or "the file"
        if not isinstance(part, dict):
            raise ValueError(f"facility.yaml: {where} must be a mapping")
        unknown = sorted(str(key) for key in set(part) - known)
        if unknown:
            raise ValueError(
                f"facility.yaml: unknown setting in {where}: {', '.join(unknown)} "
                f"(allowed: {', '.join(sorted(known))})"
            )
    # An empty section would also drop `non_public_instrument_ids`.
    if not loaded.get("facility"):
        raise ValueError("facility.yaml: the facility section is missing or empty")
