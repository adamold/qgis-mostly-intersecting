def classFactory(iface):
    from .plugin import CoveragePlugin
    return CoveragePlugin(iface)
