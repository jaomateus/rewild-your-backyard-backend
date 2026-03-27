"""
Water flow analysis using a Digital Elevation Model (DEM).

Computes slope, D8 flow direction, and flow accumulation for each cell
in the DEM grid. Results can be mapped back to GridCell instances.
"""

import numpy as np
import pyproj
import rasterio


# D8 neighbor offsets: (row_offset, col_offset)
# Ordered: N, NE, E, SE, S, SW, W, NW  (directions 0–7)
D8_OFFSETS = [
    (-1, 0),   # 0: N
    (-1, 1),   # 1: NE
    (0, 1),    # 2: E
    (1, 1),    # 3: SE
    (1, 0),    # 4: S
    (1, -1),   # 5: SW
    (0, -1),   # 6: W
    (-1, -1),  # 7: NW
]

# Distance weights: cardinal = 1, diagonal = sqrt(2)
D8_DISTANCES = np.array([1.0, np.sqrt(2), 1.0, np.sqrt(2),
                          1.0, np.sqrt(2), 1.0, np.sqrt(2)])


def load_dem(path):
    """
    Load a DEM raster file and return elevation data + metadata.

    Args:
        path: File path to a GeoTIFF (or any rasterio-supported format).

    Returns:
        dict with keys:
            - elevation: 2D numpy array of elevation values
            - transform: affine transform (pixel → CRS coords)
            - crs: coordinate reference system
            - cell_size: (x_res, y_res) in CRS units
            - nodata: nodata value (or None)
    """
    with rasterio.open(path) as src:
        elevation = src.read(1).astype(np.float64)
        nodata = src.nodata
        if nodata is not None:
            elevation[elevation == nodata] = np.nan
        transform = src.transform
        cell_size = (abs(transform.a), abs(transform.e))
        return {
            "elevation": elevation,
            "transform": transform,
            "crs": src.crs,
            "cell_size": cell_size,
            "nodata": nodata,
        }


def compute_slope(elevation, cell_size=(1.0, 1.0)):
    """
    Compute slope (in degrees) from an elevation grid using numpy gradient.

    Args:
        elevation: 2D numpy array of elevations.
        cell_size: (x_resolution, y_resolution) in the same units as elevation.

    Returns:
        2D numpy array of slope in degrees. NaN where elevation is NaN.
    """
    x_res, y_res = cell_size
    # numpy.gradient returns (dy, dx) for a 2D array
    dy, dx = np.gradient(elevation, y_res, x_res)
    slope_rad = np.arctan(np.sqrt(dx ** 2 + dy ** 2))
    return np.degrees(slope_rad)


def compute_flow_direction(elevation, cell_size=(1.0, 1.0)):
    """
    Compute D8 flow direction for each cell.

    Each cell flows to whichever of its 8 neighbors has the steepest
    downhill drop (maximum drop / distance). Flat or pit cells get
    direction = -1.

    Args:
        elevation: 2D numpy array.
        cell_size: (x_res, y_res) for proper distance weighting.

    Returns:
        2D int array where values 0–7 encode direction (see D8_OFFSETS),
        and -1 means no downhill neighbor (pit/flat).
    """
    rows, cols = elevation.shape
    x_res, y_res = cell_size
    flow_dir = np.full((rows, cols), -1, dtype=np.int8)

    # Actual distances accounting for cell size
    distances = np.array([
        y_res,                              # N
        np.sqrt(x_res ** 2 + y_res ** 2),   # NE
        x_res,                              # E
        np.sqrt(x_res ** 2 + y_res ** 2),   # SE
        y_res,                              # S
        np.sqrt(x_res ** 2 + y_res ** 2),   # SW
        x_res,                              # W
        np.sqrt(x_res ** 2 + y_res ** 2),   # NW
    ])

    for r in range(rows):
        for c in range(cols):
            if np.isnan(elevation[r, c]):
                continue

            max_drop = 0.0
            best_dir = -1

            for d, (dr, dc) in enumerate(D8_OFFSETS):
                nr, nc = r + dr, c + dc
                if 0 <= nr < rows and 0 <= nc < cols and not np.isnan(elevation[nr, nc]):
                    drop = (elevation[r, c] - elevation[nr, nc]) / distances[d]
                    if drop > max_drop:
                        max_drop = drop
                        best_dir = d

            flow_dir[r, c] = best_dir

    return flow_dir


def compute_flow_accumulation(flow_direction):
    """
    Compute flow accumulation: how many upstream cells drain into each cell.

    Uses a topological approach: count in-degrees, start from cells with
    zero in-flow, propagate downstream.

    Args:
        flow_direction: 2D int array from compute_flow_direction().

    Returns:
        2D int array where each cell's value = number of upstream cells
        that drain through it (a cell with no upstream inflow = 0).
    """
    rows, cols = flow_direction.shape
    accumulation = np.zeros((rows, cols), dtype=np.int32)

    # Count how many cells flow INTO each cell
    in_degree = np.zeros((rows, cols), dtype=np.int32)

    for r in range(rows):
        for c in range(cols):
            d = flow_direction[r, c]
            if d < 0:
                continue
            dr, dc = D8_OFFSETS[d]
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols:
                in_degree[nr, nc] += 1

    # Start from headwater cells (in_degree == 0, valid flow direction or pit)
    queue = []
    for r in range(rows):
        for c in range(cols):
            if in_degree[r, c] == 0 and flow_direction[r, c] != -1:
                queue.append((r, c))
            # Also add pits with no inflow
            if in_degree[r, c] == 0 and flow_direction[r, c] == -1:
                pass  # pits with no inflow have accumulation 0, nothing to propagate

    # Process in topological order
    while queue:
        r, c = queue.pop(0)
        d = flow_direction[r, c]
        if d < 0:
            continue
        dr, dc = D8_OFFSETS[d]
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols:
            # Pass this cell's accumulation + 1 (itself) downstream
            accumulation[nr, nc] += accumulation[r, c] + 1
            in_degree[nr, nc] -= 1
            if in_degree[nr, nc] == 0:
                queue.append((nr, nc))

    return accumulation


def map_dem_to_grid_cells(dem_data, grid_cells):
    """
    Map DEM raster cells to GridCell model instances.

    Reprojects grid cell centroids from EPSG:4326 to the DEM's CRS
    (batch transform), then maps to pixel row/col via the inverse
    affine transform.

    Args:
        dem_data: dict returned by load_dem().
        grid_cells: queryset or list of GridCell instances (SRID 4326).

    Returns:
        dict mapping GridCell.pk → (dem_row, dem_col).
        Cells outside the DEM extent are omitted.
    """
    transform = dem_data["transform"]
    dem_crs = dem_data["crs"]
    rows, cols = dem_data["elevation"].shape
    inv_transform = ~transform

    cells_list = list(grid_cells)
    if not cells_list:
        return {}

    # Extract all centroids as lon/lat arrays
    lons = np.array([c.polygon.centroid.x for c in cells_list])
    lats = np.array([c.polygon.centroid.y for c in cells_list])

    # Batch reproject from EPSG:4326 → DEM CRS
    dem_epsg = dem_crs.to_epsg() if dem_crs else None
    if dem_epsg and dem_epsg != 4326:
        transformer = pyproj.Transformer.from_crs(
            "EPSG:4326", dem_crs.to_string(), always_xy=True,
        )
        xs, ys = transformer.transform(lons, lats)
    else:
        xs, ys = lons, lats

    # Batch inverse-affine: CRS coords → pixel coords
    px_cols, px_rows = inv_transform * (xs, ys)
    px_rows = np.round(px_rows).astype(int)
    px_cols = np.round(px_cols).astype(int)

    # Build mapping, skipping cells outside DEM extent
    mapping = {}
    for i, cell in enumerate(cells_list):
        r, c = px_rows[i], px_cols[i]
        if 0 <= r < rows and 0 <= c < cols:
            mapping[cell.pk] = (r, c)

    return mapping


def analyze_water_flow(dem_path, grid_cells=None):
    """
    Run the full water flow analysis pipeline.

    Args:
        dem_path: path to the DEM raster file.
        grid_cells: optional queryset of GridCell instances to map results to.

    Returns:
        dict with keys:
            - slope: 2D array (degrees)
            - flow_direction: 2D array (D8 codes, -1 = pit)
            - flow_accumulation: 2D array (upstream cell count)
            - dem_data: raw DEM data from load_dem()
            - cell_mapping: dict of GridCell.pk → (row, col), if grid_cells provided
    """
    dem_data = load_dem(dem_path)
    elevation = dem_data["elevation"]
    cell_size = dem_data["cell_size"]

    slope = compute_slope(elevation, cell_size)
    flow_dir = compute_flow_direction(elevation, cell_size)
    flow_acc = compute_flow_accumulation(flow_dir)

    result = {
        "slope": slope,
        "flow_direction": flow_dir,
        "flow_accumulation": flow_acc,
        "dem_data": dem_data,
    }

    if grid_cells is not None:
        result["cell_mapping"] = map_dem_to_grid_cells(dem_data, grid_cells)

    return result
