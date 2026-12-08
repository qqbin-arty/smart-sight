# -*- coding: utf-8 -*-
"""3D vector and 4x4 row-major matrix utilities compatible with BigWorld Math and offline Python 2.7."""

import math


class Vec3(object):
    """Lightweight 3D vector compatible with BigWorld Math.Vector3 interface."""

    __slots__ = ('x', 'y', 'z')

    def __init__(self, x=0.0, y=0.0, z=0.0):
        if isinstance(x, Vec3) or (hasattr(x, 'x') and hasattr(x, 'y') and hasattr(x, 'z')):
            self.x = float(x.x)
            self.y = float(x.y)
            self.z = float(x.z)
        elif isinstance(x, (tuple, list)):
            self.x = float(x[0])
            self.y = float(x[1])
            self.z = float(x[2])
        else:
            self.x = float(x)
            self.y = float(y)
            self.z = float(z)

    def scale(self, factor):
        f = float(factor)
        return Vec3(self.x * f, self.y * f, self.z * f)

    @property
    def lengthSquared(self):
        return self.x * self.x + self.y * self.y + self.z * self.z

    @property
    def length(self):
        return math.sqrt(self.lengthSquared)

    def dot(self, other):
        ox, oy, oz = vec_xyz(other)
        return self.x * ox + self.y * oy + self.z * oz

    def distSqrTo(self, other):
        ox, oy, oz = vec_xyz(other)
        dx = self.x - ox
        dy = self.y - oy
        dz = self.z - oz
        return dx * dx + dy * dy + dz * dz

    def distTo(self, other):
        return math.sqrt(self.distSqrTo(other))

    def flatDistSqrTo(self, other):
        ox, _, oz = vec_xyz(other)
        dx = self.x - ox
        dz = self.z - oz
        return dx * dx + dz * dz

    def flatDistTo(self, other):
        return math.sqrt(self.flatDistSqrTo(other))

    def tuple(self):
        return (self.x, self.y, self.z)

    def __getitem__(self, idx):
        if idx == 0:
            return self.x
        if idx == 1:
            return self.y
        if idx == 2:
            return self.z
        raise IndexError(idx)

    def __add__(self, other):
        ox, oy, oz = vec_xyz(other)
        return Vec3(self.x + ox, self.y + oy, self.z + oz)

    def __sub__(self, other):
        ox, oy, oz = vec_xyz(other)
        return Vec3(self.x - ox, self.y - oy, self.z - oz)

    def __mul__(self, other):
        if isinstance(other, (int, float)):
            return self.scale(other)
        return Vec3(*vec_cross(self, other))

    def __rmul__(self, other):
        return self.scale(other)

    def __neg__(self):
        return Vec3(-self.x, -self.y, -self.z)

    def __eq__(self, other):
        if not (isinstance(other, Vec3) or (hasattr(other, 'x') and hasattr(other, 'y') and hasattr(other, 'z'))):
            return False
        ox, oy, oz = vec_xyz(other)
        return abs(self.x - ox) < 1e-6 and abs(self.y - oy) < 1e-6 and abs(self.z - oz) < 1e-6

    def __repr__(self):
        return 'Vec3(%.4f, %.4f, %.4f)' % (self.x, self.y, self.z)


class Mat4(object):
    """4x4 row-major matrix following BigWorld row-vector convention (p' = p * M)."""

    __slots__ = ('m',)

    def __init__(self, rows=None):
        if rows is None:
            self.m = [
                [1.0, 0.0, 0.0, 0.0],
                [0.0, 1.0, 0.0, 0.0],
                [0.0, 0.0, 1.0, 0.0],
                [0.0, 0.0, 0.0, 1.0],
            ]
        elif isinstance(rows, Mat4):
            self.m = [list(r) for r in rows.m]
        else:
            self.m = [[float(rows[r][c]) for c in xrange(4)] for r in xrange(4)]

    @classmethod
    def identity(cls):
        return cls()

    @classmethod
    def translation(cls, vec):
        x, y, z = vec_xyz(vec)
        mat = cls()
        mat.m[3][0] = x
        mat.m[3][1] = y
        mat.m[3][2] = z
        return mat

    @classmethod
    def scale(cls, vec):
        x, y, z = vec_xyz(vec)
        mat = cls()
        mat.m[0][0] = x
        mat.m[1][1] = y
        mat.m[2][2] = z
        return mat

    @classmethod
    def rotate_y(cls, yaw):
        c = math.cos(yaw)
        s = math.sin(yaw)
        mat = cls()
        mat.m[0][0] = c
        mat.m[0][2] = -s
        mat.m[2][0] = s
        mat.m[2][2] = c
        return mat

    @classmethod
    def rotate_x(cls, pitch):
        c = math.cos(pitch)
        s = math.sin(pitch)
        mat = cls()
        mat.m[1][1] = c
        mat.m[1][2] = s
        mat.m[2][1] = -s
        mat.m[2][2] = c
        return mat

    def get(self, r, c):
        return self.m[r][c]

    def setElement(self, r, c, val):
        self.m[r][c] = float(val)

    @property
    def translation_vec(self):
        return Vec3(self.m[3][0], self.m[3][1], self.m[3][2])

    def applyToOrigin(self):
        return self.translation_vec

    def applyToAxis(self, axis):
        return Vec3(self.m[axis][0], self.m[axis][1], self.m[axis][2])

    def applyPoint(self, p):
        x, y, z = vec_xyz(p)
        m = self.m
        return Vec3(
            x * m[0][0] + y * m[1][0] + z * m[2][0] + m[3][0],
            x * m[0][1] + y * m[1][1] + z * m[2][1] + m[3][1],
            x * m[0][2] + y * m[1][2] + z * m[2][2] + m[3][2]
        )

    def applyVector(self, v):
        x, y, z = vec_xyz(v)
        m = self.m
        return Vec3(
            x * m[0][0] + y * m[1][0] + z * m[2][0],
            x * m[0][1] + y * m[1][1] + z * m[2][1],
            x * m[0][2] + y * m[1][2] + z * m[2][2]
        )

    def multiply(self, other):
        a = self.m
        b = other.m
        res = [[0.0] * 4 for _ in xrange(4)]
        for i in xrange(4):
            for j in xrange(4):
                res[i][j] = (
                    a[i][0] * b[0][j]
                    + a[i][1] * b[1][j]
                    + a[i][2] * b[2][j]
                    + a[i][3] * b[3][j]
                )
        return Mat4(res)

    def postMultiply(self, other):
        self.m = self.multiply(other).m

    def preMultiply(self, other):
        self.m = other.multiply(self).m

    def _determinant_3x3(self):
        m = self.m
        return (
            m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
            - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
            + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0])
        )

    @property
    def determinant(self):
        return self._determinant_3x3()

    def invert(self):
        """Gauss-Jordan inversion of 4x4 matrix. Raises ValueError if singular."""
        aug = [list(self.m[r]) + [1.0 if r == c else 0.0 for c in xrange(4)] for r in xrange(4)]
        for col in xrange(4):
            pivot_row = max(xrange(col, 4), key=lambda r: abs(aug[r][col]))
            if abs(aug[pivot_row][col]) < 1e-12:
                raise ValueError('Singular matrix cannot be inverted')
            if pivot_row != col:
                aug[col], aug[pivot_row] = aug[pivot_row], aug[col]
            piv = aug[col][col]
            inv_piv = 1.0 / piv
            for c in xrange(8):
                aug[col][c] *= inv_piv
            for r in xrange(4):
                if r == col:
                    continue
                factor = aug[r][col]
                if factor != 0.0:
                    for c in xrange(8):
                        aug[r][c] -= factor * aug[col][c]
        self.m = [row[4:] for row in aug]
        return self


def vec_xyz(v):
    """Extract (float x, float y, float z) from Math.Vector3/4, Vec3, or tuple/list."""
    if hasattr(v, 'x') and hasattr(v, 'y') and hasattr(v, 'z'):
        return (float(v.x), float(v.y), float(v.z))
    return (float(v[0]), float(v[1]), float(v[2]))


def make_vector3(x, y, z, template=None):
    """Construct a Vector3 preserving template class for mocks or Math.Vector3 in-game."""
    if template is not None and not isinstance(template, (tuple, list, Vec3)):
        cls_name = template.__class__.__name__
        if cls_name != 'Vector3':
            return template.__class__(x, y, z)
    try:
        import Math
        return Math.Vector3(x, y, z)
    except ImportError:
        return Vec3(x, y, z)


def vec_add(a, b, template=None):
    ax, ay, az = vec_xyz(a)
    bx, by, bz = vec_xyz(b)
    return make_vector3(ax + bx, ay + by, az + bz, template=template or a)


def vec_sub(a, b, template=None):
    ax, ay, az = vec_xyz(a)
    bx, by, bz = vec_xyz(b)
    return make_vector3(ax - bx, ay - by, az - bz, template=template or a)


def vec_scale(v, s, template=None):
    vx, vy, vz = vec_xyz(v)
    f = float(s)
    return make_vector3(vx * f, vy * f, vz * f, template=template or v)


def vec_dot(a, b):
    ax, ay, az = vec_xyz(a)
    bx, by, bz = vec_xyz(b)
    return ax * bx + ay * by + az * bz


def vec_cross(a, b):
    ax, ay, az = vec_xyz(a)
    bx, by, bz = vec_xyz(b)
    return (
        ay * bz - az * by,
        az * bx - ax * bz,
        ax * by - ay * bx,
    )


def vec_length_sqr(v):
    x, y, z = vec_xyz(v)
    return x * x + y * y + z * z


def vec_length(v):
    return math.sqrt(vec_length_sqr(v))


def vec_normalise(v, template=None):
    length = vec_length(v)
    if length <= 1e-12:
        return make_vector3(0.0, 0.0, 0.0, template=template or v)
    return vec_scale(v, 1.0 / length, template=template or v)


def vec_dist_sqr(a, b):
    ax, ay, az = vec_xyz(a)
    bx, by, bz = vec_xyz(b)
    dx = ax - bx
    dy = ay - by
    dz = az - bz
    return dx * dx + dy * dy + dz * dz


def vec_dist(a, b):
    return math.sqrt(vec_dist_sqr(a, b))


def vec_flat_length(v):
    x, _, z = vec_xyz(v)
    return math.sqrt(x * x + z * z)


def vec_flat_dist_sqr(a, b):
    ax, _, az = vec_xyz(a)
    bx, _, bz = vec_xyz(b)
    dx = ax - bx
    dz = az - bz
    return dx * dx + dz * dz


def vec_flat_dist(a, b):
    return math.sqrt(vec_flat_dist_sqr(a, b))


def to_mat4(m):
    """Convert BigWorld Math.Matrix / MatrixProvider or Mat4 into a pure Mat4."""
    if isinstance(m, Mat4):
        return Mat4(m)
    try:
        import Math
        if not isinstance(m, Math.Matrix):
            m = Math.Matrix(m)
    except ImportError:
        pass
    if hasattr(m, 'get'):
        rows = [[float(m.get(r, c)) for c in xrange(4)] for r in xrange(4)]
        return Mat4(rows)
    if hasattr(m, 'applyToAxis') and hasattr(m, 'applyToOrigin'):
        ax0 = vec_xyz(m.applyToAxis(0))
        ax1 = vec_xyz(m.applyToAxis(1))
        ax2 = vec_xyz(m.applyToAxis(2))
        orig = vec_xyz(m.applyToOrigin())
        return Mat4([
            [ax0[0], ax0[1], ax0[2], 0.0],
            [ax1[0], ax1[1], ax1[2], 0.0],
            [ax2[0], ax2[1], ax2[2], 0.0],
            [orig[0], orig[1], orig[2], 1.0],
        ])
    return Mat4(m)


def invert_matrix(m):
    """Safely invert BigWorld Math.Matrix / MatrixProvider or Mat4; returns None if singular."""
    if m is None:
        return None
    if isinstance(m, Mat4):
        copy_m = Mat4(m)
        try:
            copy_m.invert()
            return copy_m
        except ValueError:
            return None
    try:
        import Math
        res = Math.Matrix(m)
        if abs(res.determinant) <= 1e-9:
            return None
        res.invert()
        return res
    except ImportError:
        if hasattr(m, 'invert'):
            copy_m = m.__class__(m)
            if hasattr(copy_m, 'determinant') and abs(copy_m.determinant) <= 1e-9:
                return None
            copy_m.invert()
            return copy_m
        mat = to_mat4(m)
        try:
            mat.invert()
            return mat
        except ValueError:
            return None


def apply_point(m, p):
    """Transform point p by matrix m, returning Vec3."""
    if hasattr(m, 'applyPoint'):
        pt = p
        if not isinstance(m, Mat4):
            try:
                import Math
                if not isinstance(pt, Math.Vector3):
                    px, py, pz = vec_xyz(pt)
                    pt = Math.Vector3(px, py, pz)
            except ImportError:
                pass
        res = m.applyPoint(pt)
        return Vec3(*vec_xyz(res))
    return to_mat4(m).applyPoint(p)


def apply_vector(m, v):
    """Transform direction vector v by matrix m (no translation), returning Vec3."""
    if hasattr(m, 'applyVector'):
        vec = v
        if not isinstance(m, Mat4):
            try:
                import Math
                if not isinstance(vec, Math.Vector3):
                    vx, vy, vz = vec_xyz(vec)
                    vec = Math.Vector3(vx, vy, vz)
            except ImportError:
                pass
        res = m.applyVector(vec)
        return Vec3(*vec_xyz(res))
    return to_mat4(m).applyVector(v)
