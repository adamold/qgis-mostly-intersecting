import math
from pathlib import Path

from qgis.PyQt.QtGui import QIcon

from qgis.core import (
    Qgis, QgsCoordinateReferenceSystem, QgsFeatureRequest, QgsGeometry, QgsProcessing,
    QgsProcessingAlgorithm, QgsProcessingException, QgsProcessingOutputNumber,
    QgsProcessingParameterCrs, QgsProcessingParameterFeatureSource,
    QgsProcessingParameterNumber, QgsProcessingParameterVectorLayer,
    QgsVectorLayerFeatureSource,
)
from qgis.PyQt import sip


def plugin_icon():
    return QIcon(str(Path(__file__).with_name("icon.png")))


class SelectByCoverage(QgsProcessingAlgorithm):
    def icon(self):
        return plugin_icon()

    def name(self):
        return "selectbypercentinside"

    def displayName(self):
        return "Mostly Intersecting"

    def group(self):
        return "Selection"

    def groupId(self):
        return "selection"

    def createInstance(self):
        return SelectByCoverage()

    def shortHelpString(self):
        return (
            "Select target polygons whose area inside the combined boundary meets or "
            "exceeds the minimum percentage. The denominator is the entire target feature, "
            "including all parts. Use the boundary input’s selected-features option "
            "to limit the boundary. Overlapping boundary polygons count once. "
            "Zero selects any positive area of overlap. Touching an edge alone never qualifies. "
            "A successful run replaces the target selection. No geometry is edited. "
            "Areas are planar in the measurement CRS. The default is the target CRS if "
            "projected, or EPSG:6933 for geographic targets. For regional work, an "
            "appropriate local equal-area CRS can be chosen explicitly."
        )

    def initAlgorithm(self, config=None):
        polygons = [QgsProcessing.TypeVectorPolygon]
        self.addParameter(QgsProcessingParameterVectorLayer(
            "INPUT", "Select polygons from", polygons))
        self.addParameter(QgsProcessingParameterFeatureSource(
            "BOUNDARY", "Boundary polygons", polygons))
        self.addParameter(QgsProcessingParameterNumber(
            "MIN_PERCENT", "Minimum area inside (%)",
            QgsProcessingParameterNumber.Double, defaultValue=90.0,
            minValue=0.0, maxValue=100.0))
        self.addParameter(QgsProcessingParameterCrs(
            "AREA_CRS", "Measurement CRS (optional)", optional=True))
        self.addOutput(QgsProcessingOutputNumber("COUNT", "Number selected"))

    def prepareAlgorithm(self, parameters, context, feedback):
        self.layer = self.parameterAsVectorLayer(parameters, "INPUT", context)
        self.boundary = self.parameterAsSource(parameters, "BOUNDARY", context)
        if self.layer is None or self.boundary is None:
            raise QgsProcessingException("Choose a target polygon layer and a boundary polygon layer.")
        self.target = QgsVectorLayerFeatureSource(self.layer)
        self.minimum = self.parameterAsDouble(parameters, "MIN_PERCENT", context)
        if not 0 <= self.minimum <= 100:
            raise QgsProcessingException("Minimum area inside must be between 0 and 100%.")
        self.crs = self.parameterAsCrs(parameters, "AREA_CRS", context)
        if not self.layer.crs().isValid() or not self.boundary.sourceCrs().isValid():
            raise QgsProcessingException("Assign a known CRS to both layers before running.")
        if not self.crs.isValid():
            self.crs = self.layer.crs()
            if self.crs.isGeographic():
                self.crs = QgsCoordinateReferenceSystem("EPSG:6933")
        if self.crs.type() not in (Qgis.CrsType.Projected, Qgis.CrsType.DerivedProjected):
            raise QgsProcessingException("Choose a projected CRS for measuring polygon area.")
        self.ids = None
        return True

    def processAlgorithm(self, parameters, context, feedback):
        feedback.pushInfo("Measuring area in " + (self.crs.authid() or self.crs.description()))
        transform_errors = []
        def request():
            req = QgsFeatureRequest().setNoAttributes()
            req.setDestinationCrs(self.crs, context.transformContext())
            req.setTransformErrorCallback(lambda f: transform_errors.append(f.id()))
            return req

        def check_transform():
            if transform_errors:
                raise QgsProcessingException(
                    f"Could not transform feature {transform_errors[0]}. Check the layer CRSs.")

        parts = []
        for f in self.boundary.getFeatures(request()):
            if feedback.isCanceled():
                return {}
            g = f.geometry()
            if g.isEmpty():
                continue
            if g.requiresConversionToStraightSegments():
                g.convertToStraightSegment()
            if not g.isGeosValid():
                raise QgsProcessingException(f"Invalid boundary feature {f.id()}. Run Fix geometries.")
            parts.append(g)
        check_transform()
        if not parts:
            raise QgsProcessingException("No usable boundary polygons. Check the boundary selection.")
        mask = parts[0] if len(parts) == 1 else QgsGeometry.unaryUnion(parts)
        del parts
        if mask.isEmpty() or mask.lastError():
            raise QgsProcessingException("Could not combine the boundary polygons. " + mask.lastError())
        engine = QgsGeometry.createGeometryEngine(mask.constGet())
        engine.prepareGeometry()
        # A destination-CRS request also expects its filter rectangle in that CRS.
        req = request().setFilterRect(mask.boundingBox())
        found = []
        candidates = clipped = 0
        for f in self.target.getFeatures(req):
            if feedback.isCanceled():
                return {}
            candidates += 1
            if candidates % 500 == 0:
                feedback.setProgressText(f"Checked {candidates:,} candidate polygons…")
            g = f.geometry()
            if g.isEmpty():
                continue
            if g.requiresConversionToStraightSegments():
                g.convertToStraightSegment()
            if not g.isGeosValid():
                raise QgsProcessingException(f"Invalid target feature {f.id()}. Run Fix geometries.")
            total = g.area()
            if total <= 0:
                continue
            if engine.contains(g.constGet()):
                found.append(f.id())
                continue
            if self.minimum == 100 or not engine.intersects(g.constGet()):
                continue
            clipped += 1
            overlap = g.intersection(mask)
            if overlap.isNull() or overlap.lastError():
                raise QgsProcessingException(f"Intersection failed for feature {f.id()}. "
                                             + overlap.lastError())
            area = overlap.area()
            pct = 100.0 * (area / total)
            if area > 0 and (pct >= self.minimum or math.isclose(
                    pct, self.minimum, rel_tol=1e-13)):
                found.append(f.id())
        check_transform()
        if feedback.isCanceled():
            return {}
        self.ids = found
        feedback.pushInfo(f"{candidates:,} bounding-box candidates. {clipped:,} exact intersections.")
        return {"COUNT": len(found)}

    def postProcessAlgorithm(self, context, feedback):
        if self.ids is None or feedback.isCanceled():
            return {}
        if sip.isdeleted(self.layer):
            raise QgsProcessingException("The target layer was removed before selection finished.")
        self.layer.selectByIds(self.ids)
        return {"COUNT": len(self.ids)}
