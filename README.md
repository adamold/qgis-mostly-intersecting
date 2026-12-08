# Mostly Intersecting

Select polygons by the share of each feature’s area that lies inside a boundary. The minimum is a numeric Processing parameter. It defaults to 90% and accepts decimals between 0 and 100.

## Use in QGIS

1. Open **Plugins → Manage and Install Plugins → Install from ZIP**. Select the ZIP file and install it.
2. On the Selection Toolbar, click the arrow beside **Select by Location** and choose **Mostly Intersecting…**. The same action appears under **Edit → Select**. You can also open it under **Vector → Area selection**. The same tool is available by name in the Processing Toolbox.
3. Under **Select polygons from**, choose the parcels or other polygons to select. Under **Boundary polygons**, choose the layer defining the area of interest. To use just one district from a layer of many, select that district first and check **Selected features only** on the boundary input.
4. Set **Minimum area inside (%)** and click **Run**. A successful run replaces the selection on the target layer and leaves its geometries unchanged.

## How the percentage works

The numerator is the area shared by the target polygon and the combined boundary. The denominator is the whole area of that target feature. A 10-acre parcel with 9 acres inside qualifies at 90%. Boundary polygons may overlap without counting the same land twice. For a multipart parcel, all its parts contribute to the denominator. Holes are excluded.

A threshold of zero requires some positive area inside. An edge or point touch alone never qualifies. A threshold of 100 requires the entire polygon to be inside and allows shared edges.

Areas are measured in the projected target CRS by default. For a geographic target, the fallback is EPSG:6933. You can choose a regional equal-area projection under **Measurement CRS**. For polar or antimeridian work, prepare inputs in a suitable regional projection before running the tool.

## Performance and errors

The plugin combines the boundary polygons once, requests target features within the boundary’s bounding box, and uses a prepared boundary geometry to test containment. It computes an intersection for remaining features that intersect the boundary. A spatial index on a large target layer helps QGIS retrieve candidates. Many detailed boundary polygons may take time to combine.

On an empty boundary, cancellation, or a reported processing error, the plugin leaves the previous selection in place. If the tool flags an invalid feature, use QGIS’s **Fix geometries** tool before retrying. A successful run with zero matches clears the target selection.

The Processing algorithm ID is `areacoverage:selectbypercentinside`. The threshold parameter is `MIN_PERCENT`. Tests are included in the tests directory.

## Related tool

[Select Within](https://plugins.qgis.org/plugins/SelectWithin/) also supports percentage-based selection and offers several other spatial tests. Mostly Intersecting focuses on polygon area, exposes the measurement CRS as a Processing parameter, and has been tested with QGIS 3.40.5 and 4.2.3.

## Build and test

Run `python3 tools/package.py` from the repository root to build the installable ZIP in `dist/`. GitHub’s automatic source-code archive is not an installable QGIS plugin. The plugin has no external runtime dependencies.

With a configured QGIS Python environment, run `python3 tests/test_selection.py -v`. The tests create their own polygons in memory, including a 20,000-feature parcel grid. The release-check workflow builds the same ZIP and runs Bandit and detect-secrets on its contents.

## License

GNU General Public License, version 3 only. See LICENSE.
