# -*- coding: utf-8 -*-
"""Vehicle geometry and height-vector calculations."""

DEFAULT_VEHICLE_HEIGHT = 2.4


def scale_vector(vec, factor):
    """Scale a BigWorld Math.Vector3 or compatible vector without mutating it."""
    if vec is None:
        return None
    if hasattr(vec, 'scale'):
        return vec.scale(factor)
    return vec * factor


def get_vehicle_height(vehicle, default_height=DEFAULT_VEHICLE_HEIGHT):
    """Compute total bounding height (chassis -> hull -> turret -> gun) in meters."""
    if vehicle is None:
        return default_height
    try:
        type_desc = vehicle.typeDescriptor
        hull_y = type_desc.chassis.hullPosition[1]
        turret_y = type_desc.hull.turretPositions[0][1]
        gun_y = type_desc.turret.gunPosition[1]

        hull_bbox = type_desc.hull.hitTester.bbox
        turret_bbox = type_desc.turret.hitTester.bbox
        gun_bbox = type_desc.gun.hitTester.bbox

        hull_top = hull_y + hull_bbox[1][1]
        turret_top = hull_y + turret_y + turret_bbox[1][1]
        gun_top = hull_y + turret_y + gun_y + gun_bbox[1][1]

        hull_bottom = hull_y + hull_bbox[0][1]
        turret_bottom = hull_y + turret_y + turret_bbox[0][1]
        gun_bottom = hull_y + turret_y + gun_y + gun_bbox[0][1]

        height = float(max(hull_top, turret_top, gun_top) - min(hull_bottom, turret_bottom, gun_bottom))
        if height <= 0.1 or height > 10.0:
            return default_height
        return height
    except Exception:
        return default_height


def get_vehicle_height_vector(vehicle, height=None, matrix_cls=None, vector_cls=None):
    """Compute world-space local-up vector of the vehicle scaled by its height."""
    h = float(height) if height is not None else get_vehicle_height(vehicle)
    if vehicle is not None:
        try:
            mat_cls = matrix_cls
            if mat_cls is None:
                import Math
                mat_cls = Math.Matrix
            up_axis = mat_cls(vehicle.matrix).applyToAxis(1)
            return scale_vector(up_axis, h)
        except Exception:
            pass

    vec_cls = vector_cls
    if vec_cls is None:
        import Math
        vec_cls = Math.Vector3
    return vec_cls(0.0, h, 0.0)
