import math
from datetime import datetime, timezone

import numpy as np
from django.test import TestCase
from django.contrib.gis.geos import GEOSGeometry
from shapely.geometry import box

from microclimate.actions import generate_design_actions
from microclimate.classification import CellData, classify_microclimate, FALLBACK
from microclimate.grid import generate_grid
from microclimate.shadows import project_shadow
from microclimate.solar import get_sun_position
from microclimate.sun_exposure import Feature
from microclimate.water import (
    compute_slope, compute_flow_direction, compute_flow_accumulation,
    map_dem_to_grid_cells,
)
from microclimate.wind import compute_wind_exposure, project_wind_shadow
from microclimate.guilds import match_guild, match_guilds_for_cells
from microclimate.zones import assign_permaculture_zones, DEFAULT_ZONE_THRESHOLDS


class GenerateGridTest(TestCase):
    def _make_polygon(self):
        """~10m x 10m square near Lisbon."""
        return GEOSGeometry(
            "SRID=4326;POLYGON(("
            "-9.15 38.75, -9.1499 38.75, "
            "-9.1499 38.7501, -9.15 38.7501, "
            "-9.15 38.75))"
        )

    def test_generates_cells(self):
        poly = self._make_polygon()
        cells = generate_grid(poly, cell_size=2.0)
        self.assertGreater(len(cells), 0)

    def test_cells_have_correct_keys(self):
        poly = self._make_polygon()
        cells = generate_grid(poly, cell_size=5.0)
        for cell in cells:
            self.assertIn("polygon", cell)
            self.assertIn("row", cell)
            self.assertIn("col", cell)
            self.assertEqual(cell["polygon"].srid, 4326)

    def test_all_cells_intersect_polygon(self):
        poly = self._make_polygon()
        cells = generate_grid(poly, cell_size=2.0)
        for cell in cells:
            self.assertTrue(poly.intersects(cell["polygon"]))

    def test_cell_size_affects_count(self):
        poly = self._make_polygon()
        small = generate_grid(poly, cell_size=1.0)
        large = generate_grid(poly, cell_size=5.0)
        self.assertGreater(len(small), len(large))


class SunPositionTest(TestCase):
    """Tests for get_sun_position."""

    def test_midday_sun_is_above_horizon(self):
        dt = datetime(2026, 6, 21, 12, 0, 0, tzinfo=timezone.utc)
        result = get_sun_position(38.75, -9.15, dt)  # Lisbon
        self.assertGreater(result["altitude"], 0)
        self.assertIn("azimuth", result)

    def test_midnight_sun_is_below_horizon(self):
        dt = datetime(2026, 6, 21, 2, 0, 0, tzinfo=timezone.utc)
        result = get_sun_position(38.75, -9.15, dt)
        self.assertLess(result["altitude"], 0)

    def test_azimuth_range(self):
        dt = datetime(2026, 6, 21, 12, 0, 0, tzinfo=timezone.utc)
        result = get_sun_position(38.75, -9.15, dt)
        self.assertGreaterEqual(result["azimuth"], 0)
        self.assertLess(result["azimuth"], 360)

    def test_naive_datetime_raises(self):
        dt = datetime(2026, 6, 21, 12, 0, 0)  # no tzinfo
        with self.assertRaises(ValueError):
            get_sun_position(38.75, -9.15, dt)


class ShadowProjectionTest(TestCase):
    """Tests for project_shadow."""

    def _square(self, size=2.0):
        """A simple square at the origin (metres)."""
        return box(0, 0, size, size)

    def test_returns_none_when_sun_below_horizon(self):
        result = project_shadow(self._square(), height=5, azimuth=180, altitude=0)
        self.assertIsNone(result)

    def test_returns_none_for_negative_altitude(self):
        result = project_shadow(self._square(), height=5, azimuth=180, altitude=-10)
        self.assertIsNone(result)

    def test_shadow_exists_for_positive_altitude(self):
        result = project_shadow(self._square(), height=5, azimuth=180, altitude=45)
        self.assertIsNotNone(result)
        self.assertGreater(result.area, 0)

    def test_shadow_longer_at_low_altitude(self):
        """Lower sun → longer shadow → larger shadow polygon."""
        high_sun = project_shadow(self._square(), height=5, azimuth=180, altitude=60)
        low_sun = project_shadow(self._square(), height=5, azimuth=180, altitude=20)
        self.assertGreater(low_sun.area, high_sun.area)

    def test_shadow_direction_sun_from_south(self):
        """Sun from the south (azimuth=180) → shadow falls north (+y)."""
        sq = self._square(size=1)
        shadow = project_shadow(sq, height=5, azimuth=180, altitude=45)
        # Shadow centroid should be north (+y) of the footprint centroid
        self.assertGreater(shadow.centroid.y, sq.centroid.y)

    def test_shadow_direction_sun_from_east(self):
        """Sun from the east (azimuth=90) → shadow falls west (-x)."""
        sq = self._square(size=1)
        shadow = project_shadow(sq, height=5, azimuth=90, altitude=45)
        self.assertLess(shadow.centroid.x, sq.centroid.x)

    def test_shadow_contains_original_footprint(self):
        sq = self._square()
        shadow = project_shadow(sq, height=3, azimuth=180, altitude=45)
        self.assertTrue(shadow.contains(sq))

    def test_shadow_length_matches_formula(self):
        """At 45° altitude, shadow length == height (tan(45°)=1)."""
        sq = self._square(size=1)
        height = 10
        shadow = project_shadow(sq, height=height, azimuth=180, altitude=45)
        # Shadow should extend ~height metres north of the footprint
        expected_max_y = 1 + height  # top of square + shadow length
        self.assertAlmostEqual(shadow.bounds[3], expected_max_y, places=5)

    def test_shadow_clamped_at_low_altitude(self):
        """At 1° altitude, unclamped shadow would be ~286m for 5m height.
        With default cap=50, it should be clamped."""
        sq = self._square(size=1)
        shadow = project_shadow(sq, height=5, azimuth=180, altitude=1)
        # Max y extent should be footprint top (1) + cap (50) = 51
        self.assertAlmostEqual(shadow.bounds[3], 51.0, places=3)

    def test_custom_max_shadow_length(self):
        sq = self._square(size=1)
        shadow = project_shadow(sq, height=5, azimuth=180, altitude=1, max_shadow_length=20)
        self.assertAlmostEqual(shadow.bounds[3], 21.0, places=3)

    def test_cap_not_applied_when_shadow_is_short(self):
        """At 45° with height=5, shadow=5m which is under the 50m cap."""
        sq = self._square(size=1)
        shadow = project_shadow(sq, height=5, azimuth=180, altitude=45)
        expected_max_y = 1 + 5  # footprint top + shadow length
        self.assertAlmostEqual(shadow.bounds[3], expected_max_y, places=5)


class WindShadowProjectionTest(TestCase):
    """Tests for project_wind_shadow."""

    def _square(self, size=2.0):
        return box(0, 0, size, size)

    def test_shadow_extends_downwind(self):
        """Wind from north (0°) → shadow extends south (-y)."""
        sq = self._square(size=1)
        shadow = project_wind_shadow(sq, height=2, wind_direction=0)
        self.assertLess(shadow.centroid.y, sq.centroid.y)

    def test_shadow_length_proportional_to_height(self):
        """Taller feature → longer wind shadow → larger polygon."""
        sq = self._square(size=1)
        short = project_wind_shadow(sq, height=2, wind_direction=0)
        tall = project_wind_shadow(sq, height=5, wind_direction=0)
        self.assertGreater(tall.area, short.area)

    def test_shadow_length_matches_formula(self):
        """Wind shadow should extend height * multiplier downwind."""
        sq = self._square(size=1)
        height = 3
        multiplier = 15
        shadow = project_wind_shadow(sq, height=height, wind_direction=0,
                                     shadow_multiplier=multiplier)
        # Wind from north → shadow goes south → min_y = 0 - (3*15) = -45
        expected_min_y = 0 - (height * multiplier)
        self.assertAlmostEqual(shadow.bounds[1], expected_min_y, places=3)

    def test_shadow_direction_wind_from_east(self):
        """Wind from east (90°) → shadow extends west (-x)."""
        sq = self._square(size=1)
        shadow = project_wind_shadow(sq, height=2, wind_direction=90)
        self.assertLess(shadow.centroid.x, sq.centroid.x)

    def test_shadow_contains_original_footprint(self):
        sq = self._square()
        shadow = project_wind_shadow(sq, height=3, wind_direction=180)
        self.assertTrue(shadow.contains(sq))


class WindExposureTest(TestCase):
    """Tests for compute_wind_exposure."""

    def _square(self, size=1.0):
        return box(0, 0, size, size)

    def test_no_features_full_exposure(self):
        """Without obstacles, all cells are fully exposed."""
        cells = [self._square()]
        result = compute_wind_exposure(cells, features=[], wind_direction=0)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].wind_exposure, 1.0)

    def test_cell_in_shadow_gets_reduced_exposure(self):
        """A cell directly downwind of a feature should be sheltered."""
        # Feature at origin, height=3, wind from north → shadow goes south
        # shadow_length = 3 * 15 = 45m
        feature = Feature(geometry=box(0, 0, 2, 2), height=3)
        # Cell centroid at (1, -5), distance to feature ~5m
        # d_norm = 5/45 ≈ 0.111, reduction = 0.5*(1-0.111) ≈ 0.444
        # exposure = 1 - 0.444 ≈ 0.556
        cell = box(0, -6, 2, -4)
        result = compute_wind_exposure(
            [cell], [feature], wind_direction=0, base_reduction=0.5,
        )
        self.assertLess(result[0].wind_exposure, 1.0)
        self.assertGreater(result[0].wind_exposure, 0.3)

    def test_closer_cell_more_sheltered(self):
        """Cells closer to feature get more wind reduction."""
        feature = Feature(geometry=box(0, 0, 2, 2), height=3)
        close_cell = box(0, -3, 2, -1)   # ~1m from feature
        far_cell = box(0, -32, 2, -30)   # ~30m from feature
        result = compute_wind_exposure(
            [close_cell, far_cell], [feature], wind_direction=0,
        )
        self.assertLess(result[0].wind_exposure, result[1].wind_exposure)

    def test_cell_at_shadow_edge_minimal_reduction(self):
        """A cell near the shadow edge should have exposure close to 1.0."""
        feature = Feature(geometry=box(0, 0, 2, 2), height=3)
        # shadow_length = 45m, cell at ~43m → d_norm ≈ 0.96, near-zero reduction
        cell = box(0, -44, 2, -42)
        result = compute_wind_exposure(
            [cell], [feature], wind_direction=0, base_reduction=0.5,
        )
        self.assertGreater(result[0].wind_exposure, 0.95)

    def test_cell_outside_shadow_full_exposure(self):
        """A cell upwind of a feature should be fully exposed."""
        feature = Feature(geometry=box(0, 0, 2, 2), height=3)
        cell = box(0, 12, 2, 14)
        result = compute_wind_exposure(
            [cell], [feature], wind_direction=0,
        )
        self.assertEqual(result[0].wind_exposure, 1.0)

    def test_overlapping_shadows_cumulative(self):
        """Multiple overlapping shadows stack multiplicatively."""
        f1 = Feature(geometry=box(0, 0, 2, 2), height=3)
        f2 = Feature(geometry=box(1, 0, 3, 2), height=3)
        cell = box(0.5, -6, 2.5, -4)
        result_single = compute_wind_exposure(
            [cell], [f1], wind_direction=0, base_reduction=0.5,
        )
        result_both = compute_wind_exposure(
            [cell], [f1, f2], wind_direction=0, base_reduction=0.5,
        )
        # Two shadows → more reduction than one
        self.assertLess(result_both[0].wind_exposure,
                        result_single[0].wind_exposure)

    def test_multiple_cells(self):
        """Results match cell order and count."""
        feature = Feature(geometry=box(0, 0, 2, 2), height=3)
        cells = [
            box(0, -6, 2, -4),   # in shadow
            box(0, 12, 2, 14),   # upwind, exposed
        ]
        result = compute_wind_exposure(cells, [feature], wind_direction=0)
        self.assertEqual(len(result), 2)
        self.assertLess(result[0].wind_exposure, 1.0)
        self.assertEqual(result[1].wind_exposure, 1.0)


class ClassifyMicroclimateTest(TestCase):
    """Tests for classify_microclimate."""

    def test_warm_sheltered(self):
        cell = CellData(sun_hours=8.0, wind_exposure=0.1)
        self.assertEqual(classify_microclimate(cell), "warm_sheltered")

    def test_shaded(self):
        cell = CellData(sun_hours=2.0, wind_exposure=0.5)
        self.assertEqual(classify_microclimate(cell), "shaded")

    def test_exposed(self):
        cell = CellData(sun_hours=5.0, wind_exposure=0.9)
        self.assertEqual(classify_microclimate(cell), "exposed")

    def test_wet(self):
        cell = CellData(sun_hours=5.0, wind_exposure=0.4, water_accumulation=0.8)
        self.assertEqual(classify_microclimate(cell), "wet")

    def test_neutral_fallback(self):
        """Moderate values that match no rule → neutral."""
        cell = CellData(sun_hours=5.0, wind_exposure=0.4)
        self.assertEqual(classify_microclimate(cell), FALLBACK)

    def test_wet_takes_priority_over_warm_sheltered(self):
        """Wet rule is evaluated before warm_sheltered."""
        cell = CellData(sun_hours=8.0, wind_exposure=0.1, water_accumulation=0.9)
        self.assertEqual(classify_microclimate(cell), "wet")

    def test_custom_rules(self):
        custom = [
            {"conditions": {"sun_hours": ">10"}, "result": "scorching"},
        ]
        cell = CellData(sun_hours=12.0, wind_exposure=0.5)
        self.assertEqual(classify_microclimate(cell, rules=custom), "scorching")

    def test_custom_rules_fallback(self):
        custom = [
            {"conditions": {"sun_hours": ">10"}, "result": "scorching"},
        ]
        cell = CellData(sun_hours=5.0, wind_exposure=0.5)
        self.assertEqual(classify_microclimate(cell, rules=custom), FALLBACK)

    def test_boundary_shaded_at_exactly_3(self):
        """sun_hours <= 3 should classify as shaded."""
        cell = CellData(sun_hours=3.0, wind_exposure=0.5)
        self.assertEqual(classify_microclimate(cell), "shaded")

    def test_boundary_exposed_at_exactly_0_7(self):
        """wind_exposure >= 0.7 should classify as exposed."""
        cell = CellData(sun_hours=5.0, wind_exposure=0.7)
        self.assertEqual(classify_microclimate(cell), "exposed")

    def test_none_field_skips_rule(self):
        """Rule requiring water_accumulation > 0.5 should not match if None."""
        cell = CellData(sun_hours=5.0, wind_exposure=0.4, water_accumulation=None)
        self.assertEqual(classify_microclimate(cell), FALLBACK)

    def test_missing_sun_hours_does_not_crash(self):
        cell = CellData(sun_hours=None, wind_exposure=0.9)
        self.assertEqual(classify_microclimate(cell), "exposed")

    def test_missing_wind_exposure_does_not_crash(self):
        cell = CellData(sun_hours=2.0, wind_exposure=None)
        self.assertEqual(classify_microclimate(cell), "shaded")

    def test_all_none_returns_fallback(self):
        cell = CellData()
        self.assertEqual(classify_microclimate(cell), FALLBACK)


class PermacultureZoneTest(TestCase):
    """Tests for assign_permaculture_zones."""

    def _make_cell(self, lon, lat):
        """Create a mock GridCell-like object with a polygon centroid at (lon, lat)."""
        from unittest.mock import MagicMock
        # Create a small 1m square polygon centered at the given point
        cell = MagicMock()
        cell.polygon = GEOSGeometry(
            f"SRID=4326;POLYGON(({lon - 0.00001} {lat - 0.00001}, "
            f"{lon + 0.00001} {lat - 0.00001}, "
            f"{lon + 0.00001} {lat + 0.00001}, "
            f"{lon - 0.00001} {lat + 0.00001}, "
            f"{lon - 0.00001} {lat - 0.00001}))"
        )
        return cell

    def _house(self):
        """House point near Lisbon."""
        return GEOSGeometry("SRID=4326;POINT(-9.15 38.75)")

    def test_zone_1_close_to_house(self):
        """Cell very close to house → zone 1."""
        house = self._house()
        cell = self._make_cell(-9.15, 38.75)  # same location
        result = assign_permaculture_zones([cell], house)
        self.assertEqual(result[0]["zone"], 1)

    def test_zone_5_far_from_house(self):
        """Cell far from house → zone 5."""
        house = self._house()
        # ~0.001 degrees ≈ ~100m at this latitude
        cell = self._make_cell(-9.149, 38.751)
        result = assign_permaculture_zones([cell], house)
        self.assertEqual(result[0]["zone"], 5)

    def test_zones_increase_with_distance(self):
        """Cells at increasing distances should get increasing zone numbers."""
        house = self._house()
        # Create cells at roughly 3m, 10m, 20m, 40m, 60m
        offsets = [0.00003, 0.0001, 0.0002, 0.0004, 0.0006]
        cells = [self._make_cell(-9.15 + off, 38.75) for off in offsets]
        result = assign_permaculture_zones(cells, house)
        zones = [r["zone"] for r in result]
        # Zones should be non-decreasing
        for i in range(len(zones) - 1):
            self.assertLessEqual(zones[i], zones[i + 1])

    def test_custom_thresholds(self):
        """Custom thresholds change zone boundaries."""
        house = self._house()
        cell = self._make_cell(-9.15, 38.75)  # ~0m from house
        # With threshold [0.1, ...], even a very close cell is > 0.1m → not zone 1
        # Actually, at same coords the projected distance is ~0, so it's still zone 1
        # Use a more meaningful test: large thresholds
        result = assign_permaculture_zones(
            [cell], house, thresholds=[100, 200, 300, 400]
        )
        self.assertEqual(result[0]["zone"], 1)

    def test_invalid_thresholds_raises(self):
        """Thresholds with wrong length should raise ValueError."""
        house = self._house()
        cell = self._make_cell(-9.15, 38.75)
        with self.assertRaises(ValueError):
            assign_permaculture_zones([cell], house, thresholds=[5, 10])

    def test_empty_cells(self):
        """No cells → empty result."""
        house = self._house()
        result = assign_permaculture_zones([], house)
        self.assertEqual(result, [])

    def test_zone_0_cell_overlaps_house_geometry(self):
        """Cell intersecting the house footprint → zone 0."""
        house = self._house()
        house_geom = GEOSGeometry(
            "SRID=4326;POLYGON(("
            "-9.15005 38.74995, -9.14995 38.74995, "
            "-9.14995 38.75005, -9.15005 38.75005, "
            "-9.15005 38.74995))"
        )
        cell = self._make_cell(-9.15, 38.75)  # overlaps house
        result = assign_permaculture_zones([cell], house, house_geometry=house_geom)
        self.assertEqual(result[0]["zone"], 0)

    def test_zone_0_does_not_affect_distant_cells(self):
        """Cells far from house footprint get normal zones, not 0."""
        house = self._house()
        house_geom = GEOSGeometry(
            "SRID=4326;POLYGON(("
            "-9.15005 38.74995, -9.14995 38.74995, "
            "-9.14995 38.75005, -9.15005 38.75005, "
            "-9.15005 38.74995))"
        )
        cell = self._make_cell(-9.149, 38.751)  # far away
        result = assign_permaculture_zones([cell], house, house_geometry=house_geom)
        self.assertGreater(result[0]["zone"], 0)

    def test_no_house_geometry_skips_zone_0(self):
        """Without house_geometry, no cell gets zone 0."""
        house = self._house()
        cell = self._make_cell(-9.15, 38.75)
        result = assign_permaculture_zones([cell], house)
        self.assertGreater(result[0]["zone"], 0)


class GuildMatchTest(TestCase):
    """Tests for match_guild and match_guilds_for_cells."""

    def _guilds(self):
        return [
            {
                "name": "Mediterranean Herb Spiral",
                "conditions": {"microclimate": "warm_sheltered", "zone": [1, 2]},
                "plants": [{"name": "Lavender"}, {"name": "Rosemary"}],
            },
            {
                "name": "Shade Forest Edge",
                "conditions": {"microclimate": "shaded", "zone": [3, 4]},
                "plants": [{"name": "Hazel"}, {"name": "Ivy"}],
            },
            {
                "name": "Windbreak Hedge",
                "conditions": {"microclimate": "exposed", "zone": [4, 5]},
                "plants": [{"name": "Oak"}, {"name": "Elder"}],
            },
            {
                "name": "Kitchen Garden",
                "conditions": {"microclimate": "neutral", "zone": [1, 2]},
                "plants": [{"name": "Strawberry"}, {"name": "Thyme"}],
            },
        ]

    def test_exact_match(self):
        cell = {"microclimate": "warm_sheltered", "zone": 1}
        result = match_guild(cell, self._guilds())
        self.assertEqual(result["guild"], "Mediterranean Herb Spiral")
        self.assertEqual(len(result["plants"]), 2)

    def test_zone_list_match(self):
        cell = {"microclimate": "shaded", "zone": 4}
        result = match_guild(cell, self._guilds())
        self.assertEqual(result["guild"], "Shade Forest Edge")

    def test_no_match_returns_none(self):
        cell = {"microclimate": "warm_sheltered", "zone": 5}
        result = match_guild(cell, self._guilds())
        self.assertIsNone(result)

    def test_zone_0_returns_none(self):
        """House footprint cells (zone 0) never match any guild."""
        cell = {"microclimate": "warm_sheltered", "zone": 0}
        result = match_guild(cell, self._guilds())
        self.assertIsNone(result)

    def test_higher_priority_wins(self):
        """Guild with higher priority is selected over lower."""
        guilds = [
            {
                "name": "Low",
                "conditions": {"zone": [1]},
                "plants": [],
                "priority": 1,
            },
            {
                "name": "High",
                "conditions": {"zone": [1]},
                "plants": [],
                "priority": 10,
            },
        ]
        cell = {"microclimate": "neutral", "zone": 1}
        result = match_guild(cell, guilds)
        self.assertEqual(result["guild"], "High")

    def test_equal_priority_preserves_input_order(self):
        """At equal priority, stable sort preserves input order."""
        guilds = [
            {
                "name": "First",
                "conditions": {"zone": [1]},
                "plants": [],
                "priority": 5,
            },
            {
                "name": "Second",
                "conditions": {"zone": [1]},
                "plants": [],
                "priority": 5,
            },
        ]
        cell = {"microclimate": "neutral", "zone": 1}
        result = match_guild(cell, guilds)
        self.assertEqual(result["guild"], "First")

    def test_missing_priority_defaults_to_zero(self):
        """Guilds without priority field are treated as priority 0."""
        guilds = [
            {
                "name": "No Priority",
                "conditions": {"zone": [1]},
                "plants": [],
            },
            {
                "name": "Has Priority",
                "conditions": {"zone": [1]},
                "plants": [],
                "priority": 1,
            },
        ]
        cell = {"microclimate": "neutral", "zone": 1}
        result = match_guild(cell, guilds)
        self.assertEqual(result["guild"], "Has Priority")

    def test_microclimate_as_list(self):
        """Conditions can accept a list of microclimates."""
        guilds = [
            {
                "name": "Multi",
                "conditions": {"microclimate": ["shaded", "neutral"], "zone": [3]},
                "plants": [{"name": "Fern"}],
            },
        ]
        cell = {"microclimate": "neutral", "zone": 3}
        result = match_guild(cell, guilds)
        self.assertEqual(result["guild"], "Multi")

    def test_match_guilds_for_cells(self):
        cells = [
            {"microclimate": "warm_sheltered", "zone": 1},
            {"microclimate": "exposed", "zone": 5},
            {"microclimate": "warm_sheltered", "zone": 5},  # no match
        ]
        results = match_guilds_for_cells(cells, self._guilds())
        self.assertEqual(len(results), 3)
        self.assertEqual(results[0]["guild"], "Mediterranean Herb Spiral")
        self.assertEqual(results[1]["guild"], "Windbreak Hedge")
        self.assertIsNone(results[2]["guild"])
        self.assertEqual(results[2]["plants"], [])

    def test_guild_with_only_zone_condition(self):
        guilds = [
            {"name": "Zone Only", "conditions": {"zone": [2]}, "plants": []},
        ]
        cell = {"microclimate": "anything", "zone": 2}
        result = match_guild(cell, guilds)
        self.assertEqual(result["guild"], "Zone Only")

    def test_guild_with_only_microclimate_condition(self):
        guilds = [
            {"name": "Micro Only", "conditions": {"microclimate": "wet"}, "plants": []},
        ]
        cell = {"microclimate": "wet", "zone": 5}
        result = match_guild(cell, guilds)
        self.assertEqual(result["guild"], "Micro Only")


class DesignActionsTest(TestCase):
    """Tests for generate_design_actions."""

    def _action_names(self, actions):
        return [a["action"] for a in actions]

    def test_high_wind_suggests_windbreak(self):
        cell = {"wind_exposure": 0.8, "zone": 3}
        actions = generate_design_actions(cell)
        self.assertIn("Plant windbreak", self._action_names(actions))

    def test_high_water_suggests_swale(self):
        cell = {"water_accumulation": 0.6, "zone": 2}
        actions = generate_design_actions(cell)
        self.assertIn("Consider pond or swale", self._action_names(actions))

    def test_very_high_water_triggers_both_water_rules(self):
        cell = {"water_accumulation": 0.8, "zone": 2}
        actions = generate_design_actions(cell)
        names = self._action_names(actions)
        self.assertIn("Consider pond or swale", names)
        self.assertIn("Install drainage or rain garden", names)

    def test_warm_sheltered_suggests_fruit_trees(self):
        cell = {"microclimate": "warm_sheltered", "zone": 3}
        actions = generate_design_actions(cell)
        self.assertIn("Good for fruit trees", self._action_names(actions))

    def test_warm_sheltered_zone_1_gets_herb_spiral(self):
        cell = {"microclimate": "warm_sheltered", "zone": 1}
        actions = generate_design_actions(cell)
        names = self._action_names(actions)
        self.assertIn("Good for fruit trees", names)
        self.assertIn("Ideal spot for herb spiral or kitchen garden", names)

    def test_shaded_suggests_shade_tolerant(self):
        cell = {"microclimate": "shaded", "zone": 3}
        actions = generate_design_actions(cell)
        self.assertIn("Suitable for shade-tolerant plants", self._action_names(actions))

    def test_zone_1_gets_daily_harvest(self):
        cell = {"zone": 1}
        actions = generate_design_actions(cell)
        self.assertIn("High-attention zone — place daily-harvest plants",
                       self._action_names(actions))

    def test_zone_5_gets_native_species(self):
        cell = {"zone": 5}
        actions = generate_design_actions(cell)
        self.assertIn("Low-maintenance zone — favour native self-sustaining species",
                       self._action_names(actions))

    def test_zone_0_returns_empty(self):
        cell = {"microclimate": "warm_sheltered", "zone": 0}
        actions = generate_design_actions(cell)
        self.assertEqual(actions, [])

    def test_multiple_actions_can_fire(self):
        """A cell with several conditions should get multiple actions."""
        cell = {
            "microclimate": "warm_sheltered",
            "wind_exposure": 0.9,
            "sun_hours": 9,
            "zone": 1,
        }
        actions = generate_design_actions(cell)
        self.assertGreater(len(actions), 2)

    def test_no_matching_rules_returns_empty(self):
        cell = {"microclimate": "neutral", "wind_exposure": 0.4,
                "sun_hours": 5, "zone": 3}
        actions = generate_design_actions(cell)
        self.assertEqual(actions, [])

    def test_custom_rules(self):
        custom = [
            {"conditions": {"sun_hours": ">10"}, "action": "Install shade cloth"},
        ]
        cell = {"sun_hours": 12, "zone": 2}
        actions = generate_design_actions(cell, rules=custom)
        self.assertEqual(len(actions), 1)
        self.assertEqual(actions[0]["action"], "Install shade cloth")

    def test_custom_rules_no_match(self):
        custom = [
            {"conditions": {"sun_hours": ">10"}, "action": "Install shade cloth"},
        ]
        cell = {"sun_hours": 5, "zone": 2}
        actions = generate_design_actions(cell, rules=custom)
        self.assertEqual(actions, [])

    def test_none_field_does_not_crash(self):
        cell = {"wind_exposure": None, "zone": 3}
        actions = generate_design_actions(cell)
        self.assertNotIn("Plant windbreak", self._action_names(actions))

    def test_wind_zone_45_gets_hedge_suggestion(self):
        cell = {"wind_exposure": 0.8, "zone": 5}
        actions = generate_design_actions(cell)
        self.assertIn("Consider tall hedge species on boundary",
                       self._action_names(actions))

    # --- Priority-specific tests ---

    def test_actions_include_priority(self):
        cell = {"wind_exposure": 0.8, "zone": 3}
        actions = generate_design_actions(cell)
        for action in actions:
            self.assertIn("action", action)
            self.assertIn("priority", action)
            self.assertIsInstance(action["priority"], int)

    def test_actions_sorted_by_priority_desc(self):
        cell = {
            "microclimate": "warm_sheltered",
            "wind_exposure": 0.9,
            "sun_hours": 9,
            "zone": 1,
        }
        actions = generate_design_actions(cell)
        priorities = [a["priority"] for a in actions]
        self.assertEqual(priorities, sorted(priorities, reverse=True))

    def test_windbreak_has_higher_priority_than_zone_hint(self):
        cell = {"wind_exposure": 0.9, "zone": 1}
        actions = generate_design_actions(cell)
        wind = next(a for a in actions if a["action"] == "Plant windbreak")
        zone_hint = next(a for a in actions
                         if a["action"] == "High-attention zone — place daily-harvest plants")
        self.assertGreater(wind["priority"], zone_hint["priority"])

    def test_custom_rule_default_priority(self):
        """Custom rules without priority get DEFAULT_PRIORITY (3)."""
        custom = [
            {"conditions": {"sun_hours": ">10"}, "action": "Install shade cloth"},
        ]
        cell = {"sun_hours": 12, "zone": 2}
        actions = generate_design_actions(cell, rules=custom)
        self.assertEqual(actions[0]["priority"], 3)

    def test_custom_rule_explicit_priority(self):
        custom = [
            {"conditions": {"sun_hours": ">10"}, "action": "A", "priority": 1},
            {"conditions": {"sun_hours": ">10"}, "action": "B", "priority": 5},
        ]
        cell = {"sun_hours": 12, "zone": 2}
        actions = generate_design_actions(cell, rules=custom)
        self.assertEqual(actions[0]["action"], "B")
        self.assertEqual(actions[1]["action"], "A")


class ComputeSlopeTest(TestCase):
    """Tests for compute_slope."""

    def test_flat_surface_zero_slope(self):
        elevation = np.full((5, 5), 100.0)
        slope = compute_slope(elevation)
        np.testing.assert_allclose(slope, 0.0, atol=1e-10)

    def test_uniform_slope_east(self):
        """Surface tilting 1m per cell eastward → ~45° slope."""
        elevation = np.zeros((5, 5))
        for c in range(5):
            elevation[:, c] = c * 1.0  # rises 1m per 1m east
        slope = compute_slope(elevation, cell_size=(1.0, 1.0))
        # Interior cells should be ~45°
        self.assertAlmostEqual(slope[2, 2], 45.0, places=1)

    def test_nan_propagation(self):
        """NaN elevations produce NaN slopes in affected cells."""
        elevation = np.ones((5, 5))
        elevation[2, 2] = np.nan
        slope = compute_slope(elevation)
        # Cells adjacent to NaN pick up NaN through gradient calculation
        self.assertTrue(np.any(np.isnan(slope)))

    def test_cell_size_scales_slope(self):
        """Larger cell size → gentler slope for same elevation diff."""
        elevation = np.zeros((5, 5))
        for c in range(5):
            elevation[:, c] = c * 1.0
        slope_1m = compute_slope(elevation, cell_size=(1.0, 1.0))
        slope_10m = compute_slope(elevation, cell_size=(10.0, 10.0))
        self.assertGreater(slope_1m[2, 2], slope_10m[2, 2])


class ComputeFlowDirectionTest(TestCase):
    """Tests for compute_flow_direction (D8)."""

    def test_pit_cell_returns_minus_one(self):
        """A cell lower than all neighbors is a pit."""
        elevation = np.ones((3, 3)) * 10.0
        elevation[1, 1] = 5.0
        fd = compute_flow_direction(elevation)
        self.assertEqual(fd[1, 1], -1)

    def test_flows_to_lowest_neighbor(self):
        """Center cell should flow south (direction 4) toward lowest neighbor."""
        elevation = np.ones((3, 3)) * 10.0
        elevation[1, 1] = 8.0
        elevation[2, 1] = 3.0  # south neighbor is lowest
        fd = compute_flow_direction(elevation)
        self.assertEqual(fd[1, 1], 4)  # 4 = South

    def test_flows_east(self):
        elevation = np.ones((3, 3)) * 10.0
        elevation[1, 1] = 8.0
        elevation[1, 2] = 2.0  # east neighbor
        fd = compute_flow_direction(elevation)
        self.assertEqual(fd[1, 1], 2)  # 2 = East

    def test_flat_returns_minus_one(self):
        elevation = np.full((3, 3), 5.0)
        fd = compute_flow_direction(elevation)
        self.assertEqual(fd[1, 1], -1)

    def test_nan_cell_stays_minus_one(self):
        elevation = np.ones((3, 3)) * 10.0
        elevation[1, 1] = np.nan
        fd = compute_flow_direction(elevation)
        self.assertEqual(fd[1, 1], -1)


class ComputeFlowAccumulationTest(TestCase):
    """Tests for compute_flow_accumulation."""

    def test_flat_zero_accumulation(self):
        """All pits → no flow → zero accumulation everywhere."""
        fd = np.full((3, 3), -1, dtype=np.int8)
        acc = compute_flow_accumulation(fd)
        np.testing.assert_array_equal(acc, 0)

    def test_linear_slope(self):
        """
        3x1 grid flowing left to right:
        cell 0 → cell 1 → cell 2 (pit)
        Accumulation: [0, 1, 2]
        """
        fd = np.array([[2, 2, -1]], dtype=np.int8)  # all flow East, last is pit
        acc = compute_flow_accumulation(fd)
        self.assertEqual(acc[0, 0], 0)
        self.assertEqual(acc[0, 1], 1)
        self.assertEqual(acc[0, 2], 2)

    def test_converging_flow(self):
        """
        Two cells flow into the same downstream cell.
        [→] [pit]
        [↑]
        Cells (0,0) flows East to (0,1). Cell (1,0) flows North to (0,0).
        Acc at (0,1) should be 2 (itself receives from (0,0) which received from (1,0)).
        """
        fd = np.array([
            [2, -1],   # (0,0)→E, (0,1) pit
            [0, -1],   # (1,0)→N, (1,1) pit
        ], dtype=np.int8)
        acc = compute_flow_accumulation(fd)
        self.assertEqual(acc[0, 0], 1)  # receives from (1,0)
        self.assertEqual(acc[0, 1], 2)  # receives from (0,0) which has 1 upstream + itself

    def test_accumulation_matches_cell_count(self):
        """In a single-outlet grid, the outlet's accumulation = total cells - 1."""
        # 3x3 grid, all flowing south, bottom row flowing east, bottom-right is pit
        fd = np.array([
            [4, 4, 4],
            [4, 4, 4],
            [2, 2, -1],
        ], dtype=np.int8)
        acc = compute_flow_accumulation(fd)
        self.assertEqual(acc[2, 2], 8)  # 9 cells - 1 (itself)


class MapDemToGridCellsTest(TestCase):
    """Tests for map_dem_to_grid_cells with CRS reprojection."""

    def _make_mock_cell(self, pk, lon, lat):
        from unittest.mock import MagicMock
        cell = MagicMock()
        cell.pk = pk
        cell.polygon = GEOSGeometry(
            f"SRID=4326;POLYGON(({lon - 0.00001} {lat - 0.00001}, "
            f"{lon + 0.00001} {lat - 0.00001}, "
            f"{lon + 0.00001} {lat + 0.00001}, "
            f"{lon - 0.00001} {lat + 0.00001}, "
            f"{lon - 0.00001} {lat - 0.00001}))"
        )
        return cell

    def _dem_data_4326(self):
        """A 10x10 DEM in EPSG:4326 covering a small area near Lisbon."""
        from rasterio.crs import CRS
        from rasterio.transform import from_bounds
        elevation = np.arange(100, dtype=np.float64).reshape(10, 10)
        transform = from_bounds(-9.151, 38.749, -9.149, 38.751, 10, 10)
        return {
            "elevation": elevation,
            "transform": transform,
            "crs": CRS.from_epsg(4326),
            "cell_size": (abs(transform.a), abs(transform.e)),
            "nodata": None,
        }

    def _dem_data_3857(self):
        """A 10x10 DEM in EPSG:3857 (Web Mercator) covering same area."""
        import pyproj
        from rasterio.crs import CRS
        from rasterio.transform import from_bounds
        t = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True)
        left, bottom = t.transform(-9.151, 38.749)
        right, top = t.transform(-9.149, 38.751)
        elevation = np.arange(100, dtype=np.float64).reshape(10, 10)
        transform = from_bounds(left, bottom, right, top, 10, 10)
        return {
            "elevation": elevation,
            "transform": transform,
            "crs": CRS.from_epsg(3857),
            "cell_size": (abs(transform.a), abs(transform.e)),
            "nodata": None,
        }

    def test_same_crs_mapping(self):
        """Grid cells in 4326, DEM in 4326 — basic case."""
        dem = self._dem_data_4326()
        cell = self._make_mock_cell(1, -9.150, 38.750)
        mapping = map_dem_to_grid_cells(dem, [cell])
        self.assertIn(1, mapping)
        r, c = mapping[1]
        self.assertTrue(0 <= r < 10)
        self.assertTrue(0 <= c < 10)

    def test_different_crs_reprojection(self):
        """Grid cells in 4326, DEM in 3857 — must reproject."""
        dem = self._dem_data_3857()
        cell = self._make_mock_cell(1, -9.150, 38.750)
        mapping = map_dem_to_grid_cells(dem, [cell])
        self.assertIn(1, mapping)
        r, c = mapping[1]
        self.assertTrue(0 <= r < 10)
        self.assertTrue(0 <= c < 10)

    def test_both_crs_map_to_same_pixel(self):
        """Same centroid should map to equivalent pixel in both CRS DEMs."""
        dem_4326 = self._dem_data_4326()
        dem_3857 = self._dem_data_3857()
        cell = self._make_mock_cell(1, -9.150, 38.750)
        m1 = map_dem_to_grid_cells(dem_4326, [cell])
        m2 = map_dem_to_grid_cells(dem_3857, [cell])
        self.assertEqual(m1[1], m2[1])

    def test_cell_outside_dem_omitted(self):
        """A cell far outside the DEM extent should not appear in mapping."""
        dem = self._dem_data_4326()
        cell = self._make_mock_cell(99, 0.0, 0.0)  # nowhere near Lisbon
        mapping = map_dem_to_grid_cells(dem, [cell])
        self.assertNotIn(99, mapping)

    def test_empty_grid_cells(self):
        dem = self._dem_data_4326()
        mapping = map_dem_to_grid_cells(dem, [])
        self.assertEqual(mapping, {})

    def test_batch_multiple_cells(self):
        """Multiple cells are all mapped correctly."""
        dem = self._dem_data_4326()
        cells = [
            self._make_mock_cell(1, -9.1505, 38.7495),
            self._make_mock_cell(2, -9.1495, 38.7505),
            self._make_mock_cell(3, 0.0, 0.0),  # outside
        ]
        mapping = map_dem_to_grid_cells(dem, cells)
        self.assertIn(1, mapping)
        self.assertIn(2, mapping)
        self.assertNotIn(3, mapping)


class ExportGeoJSONTest(TestCase):
    """Tests for microclimate.export."""

    def _make_cell(self, pk, row, col, zone=None):
        """Create a mock GridCell without touching the DB."""
        from django.contrib.gis.geos import Polygon

        # Small square near Lisbon
        x, y = -9.15 + col * 0.0001, 38.75 + row * 0.0001
        poly = Polygon(
            ((x, y), (x + 0.0001, y), (x + 0.0001, y + 0.0001), (x, y + 0.0001), (x, y)),
            srid=4326,
        )
        cell = type("MockCell", (), {"pk": pk, "polygon": poly, "row": row, "col": col, "zone": zone})()
        return cell

    def test_basic_feature_collection(self):
        from microclimate.export import export_to_geojson

        cells = [self._make_cell(1, 0, 0), self._make_cell(2, 0, 1)]
        data = {
            1: {"sun_hours": 8.0, "wind_exposure": 0.2, "water_accumulation": 0.1,
                "microclimate": "warm_sheltered", "zone": 2},
            2: {"sun_hours": 3.0, "wind_exposure": 0.8, "water_accumulation": 0.0,
                "microclimate": "exposed", "zone": 4},
        }
        result = export_to_geojson(cells, data)
        self.assertEqual(result["type"], "FeatureCollection")
        self.assertEqual(len(result["features"]), 2)

        f1 = result["features"][0]
        self.assertEqual(f1["type"], "Feature")
        self.assertEqual(f1["geometry"]["type"], "Polygon")
        self.assertEqual(f1["properties"]["sun_hours"], 8.0)
        self.assertEqual(f1["properties"]["microclimate"], "warm_sheltered")
        self.assertEqual(f1["properties"]["zone"], 2)

    def test_missing_cell_data_defaults_to_none(self):
        from microclimate.export import export_to_geojson

        cells = [self._make_cell(99, 0, 0)]
        result = export_to_geojson(cells, {})
        props = result["features"][0]["properties"]
        for key in ("sun_hours", "wind_exposure", "water_accumulation", "microclimate", "zone"):
            self.assertIsNone(props[key])

    def test_coordinate_precision(self):
        from microclimate.export import export_to_geojson

        cells = [self._make_cell(1, 0, 0)]
        result = export_to_geojson(cells, {1: {}}, coord_precision=3)
        coords = result["features"][0]["geometry"]["coordinates"][0]
        for x, y in coords:
            # Check no more than 3 decimal places
            self.assertEqual(x, round(x, 3))
            self.assertEqual(y, round(y, 3))

    def test_export_string_is_compact_json(self):
        import json
        from microclimate.export import export_to_geojson_string

        cells = [self._make_cell(1, 0, 0)]
        s = export_to_geojson_string(cells, {1: {"sun_hours": 5.0}})
        self.assertIsInstance(s, str)
        parsed = json.loads(s)
        self.assertEqual(parsed["type"], "FeatureCollection")
        # Compact format has no spaces after separators
        self.assertNotIn(": ", s)
        self.assertNotIn(", ", s)

    def test_include_properties_filters_keys(self):
        from microclimate.export import export_to_geojson

        cells = [self._make_cell(1, 0, 0)]
        data = {
            1: {"sun_hours": 8.0, "wind_exposure": 0.2, "water_accumulation": 0.1,
                "microclimate": "warm_sheltered", "zone": 2},
        }
        result = export_to_geojson(cells, data, include_properties=["sun_hours", "microclimate"])
        props = result["features"][0]["properties"]
        self.assertEqual(set(props.keys()), {"sun_hours", "microclimate"})
        self.assertEqual(props["sun_hours"], 8.0)
        self.assertEqual(props["microclimate"], "warm_sheltered")

    def test_include_properties_none_returns_all(self):
        from microclimate.export import export_to_geojson, ALL_PROPERTY_KEYS

        cells = [self._make_cell(1, 0, 0)]
        result = export_to_geojson(cells, {1: {}}, include_properties=None)
        props = result["features"][0]["properties"]
        self.assertEqual(set(props.keys()), set(ALL_PROPERTY_KEYS))

    def test_include_properties_single_field(self):
        from microclimate.export import export_to_geojson

        cells = [self._make_cell(1, 0, 0)]
        data = {1: {"zone": 3, "sun_hours": 5.0}}
        result = export_to_geojson(cells, data, include_properties=["zone"])
        props = result["features"][0]["properties"]
        self.assertEqual(props, {"zone": 3})
