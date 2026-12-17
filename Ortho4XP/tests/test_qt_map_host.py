"""The Qt map's host split (``O4_Qt_Map_Host``, twin of SceneryMapKit's
``MapHostLayers``; docs/SceneryMapKit.md): another app hands
``MapView.set_host`` an object and the map calls it for its layers, its
key, its pins' look and its clicks.  Offscreen Qt, no network."""
from __future__ import annotations

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest  # noqa: E402

pytest.importorskip("PySide6")

import O4_Geo_Utils as GEO  # noqa: E402
import O4_Qt_Map as QTMAP  # noqa: E402
import O4_Qt_Map_Host as HOST  # noqa: E402
from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QMouseEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


class FourStates:
    """A host with four pin states (one hidden) and one item of its own."""

    def __init__(self):
        self.painted = []
        self.item_at = None

    def paint(self, painter, layer, view):
        self.painted.append(layer)

    def hit_test(self, view, pos):
        return self.item_at

    def key_items(self):
        return [HOST.KeyItem("msfs", "#3478F6", "MSFS", "An MSFS airport")]

    def pin_style(self, state):
        return {"custom": QColor("#C74078"), "msfs": QColor("#3478F6"),
                "default": QColor("#9E9E9E")}.get(state)


@pytest.fixture
def view(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(QTMAP, "livemap_cache_dir", lambda: str(tmp_path / "livemap"))
    v = QTMAP.MapView()
    v._start_workers = lambda: None
    v._update_timer.stop()
    v.resize(600, 400)
    v.show()
    v.center_on_point(45.5, 5.5, zoom=11)
    qapp.processEvents()
    yield v
    v.hide()
    v.deleteLater()


def _release(view, lat, lon):
    x, y = GEO.wgs84_to_pix(lat, lon, QTMAP.SCENE_ZL)
    pos = QPointF(view.mapFromScene(QPointF(x, y)))
    view._press_pos = pos
    view.mouseReleaseEvent(QMouseEvent(
        QEvent.MouseButtonRelease, pos, pos, Qt.LeftButton, Qt.NoButton, Qt.NoModifier))


def test_layers_key_and_pins_come_from_the_host(view, qapp):
    host = FourStates()
    view.set_host(host)
    view.set_custom_airports([("MINE", 45.5, 5.5, "custom"), ("SIMS", 45.6, 5.6, "msfs"),
                              ("GONE", 45.4, 5.4, "disabled")])
    assert view._key_items() == host.key_items()
    view.grab()
    assert set(HOST.LAYERS) <= set(host.painted)
    # "disabled" has no style: left out; the others carry their colour
    codes = {row[0]: row[3] for row in view._airport_layer._custom}
    assert set(codes) == {"MINE", "SIMS"}
    assert codes["SIMS"] == QColor("#3478F6")


def test_a_click_goes_to_the_host_not_the_selection(view, qapp):
    host = FourStates()
    view.set_host(host)
    view.set_custom_airports([("MINE", 45.5, 5.5, "custom")])
    view.grab()
    hits = []
    view.host_hit.connect(hits.append)
    _release(view, 45.5, 5.5)
    assert hits == [("airport", "MINE")]
    host.item_at = "pavement:7"
    _release(view, 45.2, 5.2)
    assert hits[-1] == "pavement:7"
    assert view.selection() == set()
    host.item_at = None
    _release(view, 45.2, 5.2)
    assert view.selection() == {(45, 5)}


def test_without_a_host_the_map_is_this_apps(view):
    assert view._host is None and view.favorite_stars
    view.set_custom_airports([("XXXX", 45.5, 5.5, True)])
    assert view._airport_layer._custom[0][3] is True


#: The modules another app imports (docs/SceneryMapKit.md).
HOST_IMPORTS = ("O4_Qt_Map", "O4_Qt_Map_Host", "O4_Airport_Search", "O4_Imagery_Sources",
                "O4_Qt_Imagery_Menu", "O4_Qt_Activity_List", "O4_Qt_Build_History")


def test_the_twins_import_without_the_app_window():
    """No app model in the library: none of them pulls in the window."""
    import subprocess
    src = os.path.join(os.path.dirname(__file__), "..", "src")
    code = ("import sys; " + "; ".join(f"import {m}" for m in HOST_IMPORTS)
            + "; print('O4_Qt_GUI' in sys.modules)")
    out = subprocess.run([sys.executable, "-c", code], cwd=src, capture_output=True,
                         text=True, check=True,
                         env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
    assert out.stdout.strip().splitlines()[-1] == "False"
