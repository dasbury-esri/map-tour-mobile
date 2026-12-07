"""SPIKE (branch spike/chaquopy): shows that Python runs in the app, that the publisher's modules import,
and that HTTPS to ArcGIS works. Returns one line for Settings."""
import sys
import time
import urllib.request


def check():
    parts = ["Python " + sys.version.split()[0]]
    import maptour_publisher
    import maptour_publisher.cli  # imports every publisher module it uses
    parts.append("publisher " + maptour_publisher.__version__)
    start = time.time()
    try:
        with urllib.request.urlopen("https://www.arcgis.com/sharing/rest/info?f=json", timeout=15) as r:
            parts.append("arcgis.com HTTPS %d in %.1f s" % (r.status, time.time() - start))
    except Exception as e:
        parts.append("arcgis.com failed: %s: %s" % (type(e).__name__, e))
    return "; ".join(parts)
