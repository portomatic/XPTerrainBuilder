"""Owner 2026-12-17: MSFS authored ground is off; a pack's file is ignored."""
from auto_patch_v2.airport import authored_ground as AG


def test_a_pack_with_the_file_has_no_authored_ground_while_disabled(tmp_path):
    (tmp_path / AG.FILENAME).write_text("{}", encoding="utf-8", newline="\n")
    assert AG.ENABLED is False
    assert AG.path_in(str(tmp_path)) == ""
    assert not AG.pack_has_ground(str(tmp_path))
    assert AG.digest(str(tmp_path)) == ""
