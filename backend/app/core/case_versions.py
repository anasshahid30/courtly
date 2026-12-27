"""Version routing for the cases used by newly-created hearings.

Historical cases remain addressable by their original slugs so existing
sessions continue to resolve the exact case snapshot they were created with.
"""

from __future__ import annotations

ACTIVE_CASE_SLUG_BY_LEVEL: dict[int, str] = {
    1: "contract_breach_demo",
    2: "level2_shifa_v_mehran_pk_v2",
    3: "level3_elmwood_partnership_pk_v1",
    4: "level4_indus_v_pakgrid_pk_v1",
    5: "level5_karachi_gateway_v_crescent_pk_v1",
}


def is_active_case_for_new_hearing(slug: str, level_number: int) -> bool:
    """Return whether a case version is selected for new hearing creation."""
    return ACTIVE_CASE_SLUG_BY_LEVEL.get(level_number) == slug


def active_case_slug(level_number: int) -> str | None:
    """Return the current case slug for a level, if one is configured."""
    return ACTIVE_CASE_SLUG_BY_LEVEL.get(level_number)
