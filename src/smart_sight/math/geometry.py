# -*- coding: utf-8 -*-
"""Analytic 3D geometry primitives (AABB, Sphere/Ellipsoid) for target bounding scanners."""

from smart_sight.math.vectors import (
    Vec3,
    apply_point,
    make_vector3,
    vec_add,
    vec_dist_sqr,
    vec_dot,
    vec_length,
    vec_length_sqr,
    vec_scale,
    vec_sub,
    vec_xyz,
)

_INF = float('inf')


class AxisAlignedBoundingBox(object):
    """Axis-aligned 3D bounding box supporting ray/segment intersection tests."""

    __slots__ = ('min_pt', 'max_pt')

    def __init__(self, min_pt, max_pt):
        x0, y0, z0 = vec_xyz(min_pt)
        x1, y1, z1 = vec_xyz(max_pt)
        lx, hx = (x0, x1) if x0 <= x1 else (x1, x0)
        ly, hy = (y0, y1) if y0 <= y1 else (y1, y0)
        lz, hz = (z0, z1) if z0 <= z1 else (z1, z0)
        if (hx - lx) <= 0.0 or (hy - ly) <= 0.0 or (hz - lz) <= 0.0:
            raise ValueError('Bounding box must have non-zero volume')
        self.min_pt = Vec3(lx, ly, lz)
        self.max_pt = Vec3(hx, hy, hz)

    def is_point_inside(self, point):
        px, py, pz = vec_xyz(point)
        return (
            self.min_pt.x <= px <= self.max_pt.x
            and self.min_pt.y <= py <= self.max_pt.y
            and self.min_pt.z <= pz <= self.max_pt.z
        )

    def intersect_fractions(self, origin, direction, within_segment=True):
        """Slab intersection fractions (t_enter, t_exit) along origin + t * direction."""
        ox, oy, oz = vec_xyz(origin)
        dx, dy, dz = vec_xyz(direction)
        mins = (self.min_pt.x, self.min_pt.y, self.min_pt.z)
        maxs = (self.max_pt.x, self.max_pt.y, self.max_pt.z)
        orig = (ox, oy, oz)
        dirs = (dx, dy, dz)

        t_low = -_INF
        t_high = _INF
        for i in xrange(3):
            d = dirs[i]
            o = orig[i]
            bmin = mins[i]
            bmax = maxs[i]
            if d == 0.0:
                if o < bmin or o > bmax:
                    return None
                continue
            inv_d = 1.0 / d
            t0 = (bmin - o) * inv_d
            t1 = (bmax - o) * inv_d
            if t0 > t1:
                t0, t1 = t1, t0
            if t0 > t_low:
                t_low = t0
            if t1 < t_high:
                t_high = t1
            if t_low > t_high:
                return None

        if within_segment:
            if t_high < 0.0 or t_low > 1.0:
                return None
            clamped_low = 0.0 if t_low < 0.0 else t_low
            clamped_high = 1.0 if t_high > 1.0 else t_high
            return (clamped_low, clamped_high)

        return (t_low, t_high)

    def collision_ray(self, origin, direction):
        return self.intersect_fractions(origin, direction, within_segment=False) is not None

    def collision_segment(self, p0, p1):
        direction = vec_sub(p1, p0, template=Vec3(0.0, 0.0, 0.0))
        return self.intersect_fractions(p0, direction, within_segment=True) is not None

    def intersect_segment(self, p0, p1, nearest=True):
        direction = vec_sub(p1, p0, template=Vec3(0.0, 0.0, 0.0))
        fracs = self.intersect_fractions(p0, direction, within_segment=True)
        if fracs is None:
            return None
        pts = tuple(
            vec_add(p0, vec_scale(direction, t, template=p0), template=p0)
            for t in fracs
        )
        if nearest:
            return min(pts, key=lambda pt: vec_dist_sqr(p0, pt))
        return pts


class UnitBoundingBox(AxisAlignedBoundingBox):
    """Canonical [0, 1]^3 bounding box in local normalized space."""

    __slots__ = ()

    def __init__(self):
        super(UnitBoundingBox, self).__init__((0.0, 0.0, 0.0), (1.0, 1.0, 1.0))


class BoundingSphere(object):
    """3D bounding sphere supporting point, ray, and segment intersection tests."""

    __slots__ = ('center', 'radius', 'radius_sqr')

    def __init__(self, center, radius):
        self.center = Vec3(*vec_xyz(center))
        if isinstance(radius, (int, float)):
            r = float(radius)
        else:
            r = vec_length(radius)
        if r <= 0.0:
            raise ValueError('Bounding sphere must have positive radius')
        self.radius = r
        self.radius_sqr = r * r

    def is_point_inside(self, point):
        return vec_dist_sqr(point, self.center) <= self.radius_sqr

    def collision_ray(self, origin, direction):
        d_sqr = vec_length_sqr(direction)
        if d_sqr <= 1e-12:
            return self.is_point_inside(origin)
        to_center = vec_sub(self.center, origin, template=Vec3(0.0, 0.0, 0.0))
        t = vec_dot(to_center, direction) / d_sqr
        closest = vec_add(origin, vec_scale(direction, t, template=Vec3(0.0, 0.0, 0.0)), template=Vec3(0.0, 0.0, 0.0))
        return vec_dist_sqr(closest, self.center) <= self.radius_sqr

    def collision_segment(self, p0, p1):
        direction = vec_sub(p1, p0, template=Vec3(0.0, 0.0, 0.0))
        d_sqr = vec_length_sqr(direction)
        if d_sqr <= 1e-12:
            return self.is_point_inside(p0)
        to_center = vec_sub(self.center, p0, template=Vec3(0.0, 0.0, 0.0))
        t = vec_dot(to_center, direction) / d_sqr
        if t < 0.0:
            t = 0.0
        elif t > 1.0:
            t = 1.0
        closest = vec_add(p0, vec_scale(direction, t, template=Vec3(0.0, 0.0, 0.0)), template=Vec3(0.0, 0.0, 0.0))
        return vec_dist_sqr(closest, self.center) <= self.radius_sqr


class UnitBoundingEllipsoid(BoundingSphere):
    """Sphere inscribed in [0, 1]^3; acts as a 3D ellipsoid in scaled vehicle space."""

    __slots__ = ()

    def __init__(self):
        super(UnitBoundingEllipsoid, self).__init__((0.5, 0.5, 0.5), 0.5)


def transform_segment_to_unit_box(p0, p1, local_min, local_max, world_to_local, bounds_scalar=1.0):
    """Map world segment [p0, p1] into [0, 1]^3 scaled local bounds of a vehicle.

    Returns (u0, u1) as Vec3 in unit-box coordinates, or None if inputs are invalid.
    """
    if world_to_local is None or local_min is None or local_max is None:
        return None
    min_x, min_y, min_z = vec_xyz(local_min)
    max_x, max_y, max_z = vec_xyz(local_max)
    ext_x = (max_x - min_x) * float(bounds_scalar)
    ext_y = (max_y - min_y) * float(bounds_scalar)
    ext_z = (max_z - min_z) * float(bounds_scalar)
    if ext_x <= 1e-6 or ext_y <= 1e-6 or ext_z <= 1e-6:
        return None

    cx = 0.5 * (min_x + max_x)
    cy = 0.5 * (min_y + max_y)
    cz = 0.5 * (min_z + max_z)
    origin_x = cx - 0.5 * ext_x
    origin_y = cy - 0.5 * ext_y
    origin_z = cz - 0.5 * ext_z

    lp0 = apply_point(world_to_local, p0)
    lp1 = apply_point(world_to_local, p1)
    u0 = make_vector3(
        (lp0.x - origin_x) / ext_x,
        (lp0.y - origin_y) / ext_y,
        (lp0.z - origin_z) / ext_z,
        template=Vec3(0.0, 0.0, 0.0)
    )
    u1 = make_vector3(
        (lp1.x - origin_x) / ext_x,
        (lp1.y - origin_y) / ext_y,
        (lp1.z - origin_z) / ext_z,
        template=Vec3(0.0, 0.0, 0.0)
    )
    return (u0, u1)
