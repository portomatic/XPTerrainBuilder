"""``structures.toml [outline_groups]`` — OBJECT GROUPS ARE DRAWN FROM
ABOVE (owner RULINGS 2026-12-13a, first pass ruled 02:38Z; 13b/14a/14b for
the outline pad; spec ``docs/specs/outline-groups-spec-20261213.md`` §3.5).

One key per number the owner's reviewed prototype used, so the owner's map
corrections land here and nowhere else.  Existing keys are read at their
own sites, never copied: ``[placement] isolated_sheet_max_aspect``,
``[rebake] line_object_max_h`` / ``line_object_ratio`` and the one storey
(``law.tables.storey_m``).

Defaulted so a law dir without the table still loads — the
``[walled_plate]`` precedent.
"""
from __future__ import annotations

import dataclasses as _dc

__all__ = ["OutlineGroupsLaw"]


@_dc.dataclass(frozen=True)
class OutlineGroupsLaw:
    """The outline grouping's numbers (spec §2.2, §2.4, §2.5, §3.4, §4.2)."""

    #: the plan grid (m); shapes in cells that touch, corners included,
    #: are one group
    outline_cell_m: float = 0.25
    #: a face with less plan area (m²) is drawn as its plan line
    vertical_face_area_m2: float = 1e-4
    #: a ground sheet's top stands no higher (m, authored)
    sheet_top_max_m: float = 0.5
    #: a ground sheet is no thicker (m)
    sheet_thin_max_m: float = 0.3
    #: the cap on the thickness the aspect rule allows (m)
    sheet_aspect_cap_m: float = 1.0
    #: a mixed file's line component is a fence from this length (m)
    fence_min_len_m: float = 30.0
    #: a lower line is a kerb or a marking, not a fence (m)
    fence_min_h_m: float = 0.3
    #: a line starting this high or higher stands on a deck: a railing (m)
    fence_base_max_m: float = 1.5
    #: the link test's grid (m); a whole multiple of ``outline_cell_m``
    link_grid_m: float = 1.0
    #: a link is narrower than twice this (m)
    link_half_width_m: float = 6.0
    #: a link longer than this may split its group (m)
    link_min_gap_m: float = 30.0
    #: smaller groups are not tested for links (m², on the link grid)
    link_group_min_m2: float = 800.0
    #: a building's core is at least this large (m²) ...
    link_core_min_m2: float = 1000.0
    #: ... with an inner radius of at least this (m)
    link_core_min_radius_m: float = 10.0
    #: a thin region reaches a building within this (m)
    link_touch_m: float = 2.0
    #: a building's need is read on a ring this deep inside its edge (m)
    link_ring_m: float = 5.0
    #: the grid of the pack's own level (m)
    link_level_grid_m: float = 5.0
    #: larger pieces (plan box, m²) do not vote for the pack's level
    link_level_piece_max_m2: float = 2500.0
    #: a loose piece of a file (a group of that file's bodies only) rides
    #: the file's largest group within this plan distance (m); farther it
    #: is its own group (the link law's 30 m: farther apart, two things)
    stray_reach_m: float = 30.0
    #: true: a railing on a deck is a body that links, as the prototype drew
    #: it; false (13a's first pass): it joins the group it stands in and
    #: links nothing
    railing_links: bool = False
    #: a light-only object inside ONE group's outline is that group's
    #: content and moves with it
    light_contents: bool = True
    #: ``"flat"``: inside a group heights are the pack's own (spec §3.4);
    #: ``"drawn"``: each family on our ground under its own anchor (today)
    frame: str = "flat"
    #: EXPERIMENT KNOB (spec group-pads-respec R7, 13b/14a/14b): a group's
    #: outline beyond every root pad is extra pad pieces of its cluster
    #: (``geom/outline_pads``); false: the root pads alone
    pad_outline: bool = True
