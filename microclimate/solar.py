from datetime import datetime

from astral import Observer
from astral.sun import azimuth, elevation


def get_sun_position(lat: float, lon: float, dt: datetime) -> dict:
    """Return sun azimuth and altitude for a given location and time.

    Args:
        lat: Latitude in degrees (positive = North).
        lon: Longitude in degrees (positive = East).
        dt: Timezone-aware datetime.

    Returns:
        {"azimuth": float, "altitude": float}
        - azimuth: degrees clockwise from North (0-360).
        - altitude: degrees above the horizon (negative = sun below horizon).
    """
    if dt.tzinfo is None:
        raise ValueError("datetime must be timezone-aware")

    observer = Observer(latitude=lat, longitude=lon)
    return {
        "azimuth": azimuth(observer, dt),
        "altitude": elevation(observer, dt),
    }
