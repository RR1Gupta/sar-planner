"""Geodetic helpers on the WGS84 ellipsoid (PyProj) plus local projected frames.

Rule used everywhere: angles/distances come from geodesic formulas; geometry
operations (buffer, clip, grid) happen in a local azimuthal-equidistant frame
centred on the LKP, then are converted back to lat/lon.
"""
import numpy as np
from pyproj import Geod, Transformer
import shapely

GEOD = Geod(ellps="WGS84")


def forward(lat, lon, azimuth_deg, dist_m):
    """Destination point from start, azimuth (deg true) and distance (m)."""
    lon2, lat2, _ = GEOD.fwd(lon, lat, azimuth_deg, dist_m)
    return lat2, lon2


def inverse(lat1, lon1, lat2, lon2):
    """Return (azimuth_deg 0-360, distance_m) from point 1 to point 2."""
    az, _, dist = GEOD.inv(lon1, lat1, lon2, lat2)
    return az % 360.0, dist


class LocalFrame:
    """Azimuthal-equidistant projection centred on (lat0, lon0). Units: metres.

    Distances from the centre are exact; elsewhere distortion is tiny over
    the few-hundred-km scale of a search area.
    """

    def __init__(self, lat0, lon0):
        self.lat0, self.lon0 = lat0, lon0
        crs = f"+proj=aeqd +lat_0={lat0} +lon_0={lon0} +x_0=0 +y_0=0 +datum=WGS84 +units=m"
        self._fwd = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
        self._inv = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)

    def to_xy(self, lat, lon):
        x, y = self._fwd.transform(lon, lat)
        return x, y

    def to_latlon(self, x, y):
        lon, lat = self._inv.transform(x, y)
        return lat, lon

    def geom_to_wgs(self, geom):
        """Local-metre shapely geometry -> lon/lat shapely geometry."""
        return shapely.transform(geom, lambda c: np.column_stack(self._inv.transform(c[:, 0], c[:, 1])))

    def geom_to_local(self, geom):
        return shapely.transform(geom, lambda c: np.column_stack(self._fwd.transform(c[:, 0], c[:, 1])))


def geodesic_area_km2(poly_wgs):
    """Ellipsoidal area (km^2) of a lon/lat shapely Polygon."""
    area_m2, _ = GEOD.geometry_area_perimeter(poly_wgs)
    return abs(area_m2) / 1e6


def bearing_to_xy(bearing_deg):
    """Unit vector (east, north) for a true bearing."""
    b = np.radians(bearing_deg)
    return np.sin(b), np.cos(b)
