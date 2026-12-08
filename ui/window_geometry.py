"""Pure helpers for sizing and positioning the GTK main window."""


def initial_window_size(workarea_width, workarea_height,
                        max_width=900, max_height=620,
                        width_fraction=0.92, height_fraction=0.86,
                        min_width=360, min_height=280):
    """Return a useful initial size that always fits the available work area."""
    width_limit = max(1, int(workarea_width * width_fraction))
    height_limit = max(1, int(workarea_height * height_fraction))
    width = min(max_width, width_limit)
    height = min(max_height, height_limit)
    # Minimums are preferences, never constraints that can exceed the work area.
    width = min(width_limit, max(min_width, width))
    height = min(height_limit, max(min_height, height))
    return max(1, width), max(1, height)


def clamp_window_position(x, y, width, height,
                          area_x, area_y, area_width, area_height):
    """Keep the complete window rectangle inside a monitor work area."""
    max_x = area_x + max(0, area_width - width)
    max_y = area_y + max(0, area_height - height)
    return (
        min(max(int(x), int(area_x)), int(max_x)),
        min(max(int(y), int(area_y)), int(max_y)),
    )
