"""Run with a QGIS Python interpreter and QT_QPA_PLATFORM=offscreen."""
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from qgis.core import (QgsApplication, QgsCoordinateReferenceSystem, QgsFeature,
                       QgsGeometry, QgsProcessingContext, QgsProcessingFeatureSourceDefinition,
                       QgsProcessingFeedback, QgsProject, QgsRectangle, QgsVectorLayer)
from select_by_coverage.plugin import CoverageProvider

app = QgsApplication([], False)
if os.getenv("QGIS_PREFIX_PATH"):
    app.setPrefixPath(os.environ["QGIS_PREFIX_PATH"], True)
if os.getenv("QGIS_PLUGINPATH_TEST"):
    app.setPluginPath(os.environ["QGIS_PLUGINPATH_TEST"])
if os.getenv("QGIS_PKGDATA_TEST"):
    app.setPkgDataPath(os.environ["QGIS_PKGDATA_TEST"])
app.initQgis()
provider = CoverageProvider()
assert app.processingRegistry().addProvider(provider)


def box(left, right, low=0, high=10):
    return QgsGeometry.fromRect(QgsRectangle(left, low, right, high))


def layer(geoms, code="3857"):
    result = QgsVectorLayer("MultiPolygon?crs=EPSG:" + code, "test", "memory")
    assert result.isValid()
    fs = []
    for geom in geoms:
        f = QgsFeature()
        f.setGeometry(geom)
        fs.append(f)
    assert result.dataProvider().addFeatures(fs)[0]
    result.updateExtents()
    QgsProject.instance().addMapLayer(result)
    return result


class MenuTests(unittest.TestCase):
    def test_select_entry_opens_processing_dialog_and_unloads(self):
        from unittest.mock import Mock, patch
        from types import SimpleNamespace
        from qgis.PyQt.QtWidgets import QMenu, QMainWindow, QToolBar, QToolButton
        from select_by_coverage.plugin import CoveragePlugin, QAction
        window = QMainWindow()
        edit = QMenu("Edit", window)
        select = edit.addMenu("Select")
        select.setObjectName("mMenuSelect")
        toolbar = QToolBar(window)
        native = QToolButton(toolbar)
        native_action = QAction("Localized title", native)
        native.addAction(native_action)
        native_action.setData("native:selectbylocation")
        native.setDefaultAction(native_action)
        toolbar.addWidget(native)
        other = QToolButton(toolbar)
        toolbar.addWidget(other)
        iface = Mock()
        iface.selectionToolBar.return_value = toolbar
        iface.mainWindow.return_value = window
        iface.editMenu.return_value = edit
        iface.activeLayer.return_value = None
        plugin = CoveragePlugin(iface)
        with patch.object(plugin, "initProcessing"):
            plugin.initGui()
        action = plugin.action
        self.assertIn(action, select.actions())
        self.assertFalse(action.icon().pixmap(24, 24).isNull())
        self.assertFalse(provider.icon().pixmap(24, 24).isNull())
        self.assertFalse(provider.algorithms()[0].icon().pixmap(24, 24).isNull())
        plugin.dropdown.attach()
        self.assertEqual(native.actions().count(action), 1)
        self.assertNotIn(action, other.actions())
        self.assertIs(native.defaultAction(), native_action)
        # Processing can recreate its button after the plugin loads.
        toolbar.removeAction(toolbar.actions()[0])
        new = QToolButton(toolbar)
        replacement = toolbar.addWidget(new)
        replacement.setObjectName("selectByToolButton")
        app.processEvents()
        self.assertIn(action, new.actions())
        show = Mock()
        with patch.dict(sys.modules, processing=SimpleNamespace(execAlgorithmDialog=show)):
            action.trigger()
        show.assert_called_once_with("areacoverage:selectbypercentinside", {})
        plugin.unload()
        self.assertNotIn(action, select.actions())
        self.assertNotIn(action, new.actions())


class SelectionTests(unittest.TestCase):
    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def select(self, target, boundary, threshold=None, cancel=False, ok=True, **kwargs):
        alg = app.processingRegistry().createAlgorithmById("areacoverage:selectbypercentinside")
        ctx = QgsProcessingContext()
        ctx.setProject(QgsProject.instance())
        fb = QgsProcessingFeedback()
        if cancel:
            fb.cancel()
        params = dict(INPUT=target, BOUNDARY=boundary, **kwargs)
        if threshold is not None:
            params["MIN_PERCENT"] = threshold
        res, success = alg.run(params, ctx, fb)
        if not cancel:
            self.assertEqual(success, ok, fb.textLog())
            if ok:
                self.assertEqual(res["COUNT"], target.selectedFeatureCount(), fb.textLog())
        return set(target.selectedFeatureIds())

    def test_cutoffs(self):
        b = layer([box(0, 10)])
        t = layer([box(0, 10), box(1, 11), box(1.001, 11.001), box(10, 20),
                   box(50, 60), box(-10, 20)])
        self.assertEqual(self.select(t, b), {1, 2})
        self.assertEqual(self.select(t, b, 89.99), {1, 2, 3})
        self.assertEqual(self.select(t, b, 100), {1})
        self.assertEqual(self.select(t, b, 0), {1, 2, 3, 6})

    def test_multiple_boundaries_and_selected_only(self):
        t = layer([box(0, 10), box(0, 12)])
        b = layer([box(0, 6), box(4, 10)])
        self.assertEqual(self.select(t, b), {1})
        b.selectByIds([1])
        restricted = QgsProcessingFeatureSourceDefinition(b.id(), selectedFeaturesOnly=True)
        self.assertEqual(self.select(t, restricted), set())

    def test_hole_and_multipart(self):
        b = layer([QgsGeometry.fromWkt(
            "Polygon((0 0,10 0,10 10,0 10,0 0),(4 4,4 6,6 6,6 4,4 4))")])
        multi = QgsGeometry.collectGeometry([box(0, 1, 0, 1), box(20, 21, 0, 1)])
        t = layer([box(0, 10), multi, box(4, 6, 4, 6)])
        self.assertEqual(self.select(t, b, 96), {1})
        self.assertEqual(self.select(t, b, 50), {1, 2})
        self.assertEqual(self.select(t, b, 97), set())

    def test_indexed_parcel_grid(self):
        # 20,000 parcels, including a row that meets the 90% cutoff exactly.
        t = layer([box(x, x + 1, y, y + 1)
                   for y in range(100) for x in range(200)])
        t.dataProvider().createSpatialIndex()
        b = layer([box(50.1, 80.1, 25.1, 55.1)])
        expected = {1 + 200*y + x for y in range(25, 55)
                    for x in range(50, 80) if (x, y) != (50, 25)}
        self.assertEqual(self.select(t, b), expected)

    def test_mixed_crs_and_geographic(self):
        t = layer([box(0, 1000, 0, 1000), box(3000, 4000, 0, 1000)])
        b = layer([box(-0.001, 0.009, -0.001, 0.010)], "4326")
        self.assertEqual(self.select(t, b), {1})
        self.assertEqual(self.select(b, t, 70), {1})
        self.assertEqual(self.select(b, t, 70, AREA_CRS=QgsCoordinateReferenceSystem("EPSG:6933")), {1})

    def test_failure_and_cancellation_leave_previous_selection(self):
        t = layer([box(0, 1), box(2, 3)])
        t.selectByIds([2])
        self.assertEqual(self.select(t, layer([]), ok=False), {2})
        self.assertEqual(self.select(t, layer([box(0, 1)]), cancel=True), {2})
        invalid = layer([QgsGeometry.fromWkt("Polygon((0 0,2 2,0 2,2 0,0 0))")])
        self.assertEqual(self.select(t, invalid, ok=False), {2})


if __name__ == "__main__":
    unittest.main()
