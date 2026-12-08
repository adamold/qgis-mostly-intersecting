from qgis.core import QgsApplication, QgsProcessingProvider
from .algorithm import SelectByCoverage

try:
    from qgis.PyQt.QtGui import QAction
except ImportError:
    from qgis.PyQt.QtWidgets import QAction


class CoverageProvider(QgsProcessingProvider):
    def id(self):
        return "areacoverage"

    def name(self):
        return "Mostly Intersecting"

    def loadAlgorithms(self):
        self.addAlgorithm(SelectByCoverage())


class CoveragePlugin:
    def __init__(self, iface):
        self.iface = iface

    def initProcessing(self):
        if getattr(self, "provider", None) is None:
            self.provider = CoverageProvider()
            QgsApplication.processingRegistry().addProvider(self.provider)

    def initGui(self):
        self.initProcessing()
        self.action = QAction("Mostly Intersecting…", self.iface.mainWindow())
        self.action.setObjectName("SelectByPercentInside")
        self.action.triggered.connect(self.open_dialog)
        self.iface.addPluginToVectorMenu("Area selection", self.action)

    def open_dialog(self):
        import processing
        from qgis.core import QgsVectorLayer, QgsWkbTypes
        layer = self.iface.activeLayer()
        params = {}
        if isinstance(layer, QgsVectorLayer) and layer.geometryType() == QgsWkbTypes.PolygonGeometry:
            params["INPUT"] = layer
        processing.execAlgorithmDialog("areacoverage:selectbypercentinside", params)

    def unload(self):
        if getattr(self, "action", None):
            self.iface.removePluginVectorMenu("Area selection", self.action)
            self.action.deleteLater()
            self.action = None
        if getattr(self, "provider", None):
            QgsApplication.processingRegistry().removeProvider(self.provider)
            self.provider = None
