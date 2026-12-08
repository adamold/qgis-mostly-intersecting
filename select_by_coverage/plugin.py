from qgis.core import QgsApplication, QgsProcessingProvider
from qgis.PyQt.QtCore import QEvent, QObject, QTimer
from qgis.PyQt.QtWidgets import QMenu, QToolButton
from .algorithm import SelectByCoverage, plugin_icon

try:
    from qgis.PyQt.QtGui import QAction
except ImportError:
    from qgis.PyQt.QtWidgets import QAction


class CoverageProvider(QgsProcessingProvider):
    def id(self):
        return "areacoverage"

    def name(self):
        return "Mostly Intersecting"

    def icon(self):
        return plugin_icon()

    def loadAlgorithms(self):
        self.addAlgorithm(SelectByCoverage())


class SelectionDropdown(QObject):
    """Attach to Processing's split button regardless of plugin startup order."""
    def __init__(self, toolbar, action):
        super().__init__(action)
        self.toolbar = toolbar
        self.action = action
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.attach)
        toolbar.installEventFilter(self)
        self.attach()
        self.timer.start(0)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.ActionAdded:
            self.timer.start(0)
        return False

    def attach(self):
        for group in self.toolbar.actions():
            button = self.toolbar.widgetForAction(group)
            if not isinstance(button, QToolButton):
                continue
            actions = button.actions()
            if (group.objectName() == "selectByToolButton" or
                    any(a.data() == "native:selectbylocation" for a in actions)):
                if self.action not in actions:
                    button.addAction(self.action)
                break

    def detach(self):
        self.toolbar.removeEventFilter(self)
        self.timer.stop()
        for group in self.toolbar.actions():
            button = self.toolbar.widgetForAction(group)
            if isinstance(button, QToolButton) and self.action in button.actions():
                button.removeAction(self.action)


class CoveragePlugin:
    def __init__(self, iface):
        self.iface = iface

    def initProcessing(self):
        if getattr(self, "provider", None) is None:
            self.provider = CoverageProvider()
            QgsApplication.processingRegistry().addProvider(self.provider)

    def initGui(self):
        self.initProcessing()
        self.action = QAction(plugin_icon(), "Mostly Intersecting…", self.iface.mainWindow())
        self.action.setIconVisibleInMenu(True)
        self.action.setObjectName("SelectByPercentInside")
        self.action.triggered.connect(self.open_dialog)
        # Designer object names are stable across interface languages.
        self.select_menu = self.iface.editMenu().findChild(QMenu, "mMenuSelect")
        if self.select_menu is not None:
            self.select_menu.addAction(self.action)
        self.dropdown = SelectionDropdown(self.iface.selectionToolBar(), self.action)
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
            self.dropdown.detach()
            self.dropdown = None
            if self.select_menu is not None:
                self.select_menu.removeAction(self.action)
                self.select_menu = None
            self.iface.removePluginVectorMenu("Area selection", self.action)
            self.action.deleteLater()
            self.action = None
        if getattr(self, "provider", None):
            QgsApplication.processingRegistry().removeProvider(self.provider)
            self.provider = None
