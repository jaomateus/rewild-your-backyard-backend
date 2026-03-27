from microclimate.grid import generate_grid
from microclimate.models import GridCell


def create_grid_for_project(project, cell_size=1.0):
    """
    Generate grid cells for a project's polygon and persist them.

    Deletes any existing cells for the project first (idempotent).
    Returns the list of created GridCell instances.
    """
    GridCell.objects.filter(project=project).delete()

    cell_dicts = generate_grid(project.polygon, cell_size=cell_size)

    grid_cells = GridCell.objects.bulk_create([
        GridCell(
            project=project,
            polygon=c["polygon"],
            row=c["row"],
            col=c["col"],
        )
        for c in cell_dicts
    ])

    return grid_cells
