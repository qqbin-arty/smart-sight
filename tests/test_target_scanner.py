# -*- coding: utf-8 -*-
"""Unit tests for Standard/XRay/BBox/BEllipse scanners, TargetScanner, and CallbackLoop."""

import os
import sys
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(REPO_ROOT, 'src')
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from smart_sight.math.collision import collide_vehicle, collide_vehicles
from smart_sight.math.vectors import Mat4, Vec3
from smart_sight.scanner.scanners import (
    BEllipseScanner,
    BBoxScanner,
    StandardScanner,
    XRayScanner,
    filter_candidates_near_ray,
)
from smart_sight.scanner.tracker import TargetScanMode, TargetScanResult, TargetScanner
from smart_sight.utils.callbacks import CallbackLoop


class _HitTester(object):
    def __init__(self, mn, mx):
        self.bbox = (mn, mx, 0.0)


class _Part(object):
    def __init__(self, mn, mx):
        self.hitTester = _HitTester(mn, mx)


class _Chassis(_Part):
    def __init__(self, mn, mx):
        super(_Chassis, self).__init__(mn, mx)
        self.hullPosition = (0.0, 0.8, 0.0)


class _Hull(_Part):
    def __init__(self, mn, mx):
        super(_Hull, self).__init__(mn, mx)
        self.turretPositions = ((0.0, 0.8, 0.0),)


class _Turret(_Part):
    def __init__(self, mn, mx):
        super(_Turret, self).__init__(mn, mx)
        self.gunPosition = (0.0, 0.2, 0.5)


class _TypeDesc(object):
    def __init__(self):
        self.chassis = _Chassis((-1.5, 0.0, -2.5), (1.5, 0.8, 2.5))
        self.hull = _Hull((-1.4, 0.0, -2.4), (1.4, 0.8, 2.4))
        self.turret = _Turret((-0.8, 0.0, -0.8), (0.8, 0.7, 0.8))
        self.gun = _Part((-0.1, -0.1, 0.0), (0.1, 0.1, 2.0))


class _Collisions(object):
    def __init__(self, hits):
        self._hits = hits

    def collideAllWorld(self, start, end):
        return self._hits


class _Appearance(object):
    def __init__(self, hits=None):
        self.collisions = _Collisions(hits or [])
        self.turretMatrix = None
        self.gunMatrix = None


class _MatInfo(object):
    def __init__(self, armor):
        self.armor = armor


class _Vehicle(object):
    def __init__(self, vid, pos, short_name='T-54', alive=True, enemy=True, hits=None, armor=100):
        self.id = vid
        self.position = Vec3(*pos)
        self.matrix = Mat4.translation(pos)
        self.short_name = short_name
        self._alive = alive
        self._enemy = enemy
        self.isStarted = True
        self.typeDescriptor = _TypeDesc()
        self.appearance = _Appearance(hits)
        self._armor = armor

    def isAlive(self):
        return self._alive

    def getMatinfo(self, part_index, mat_kind):
        if mat_kind == 999:
            return None
        return _MatInfo(self._armor)


class TargetScannerTestCase(unittest.TestCase):
    def test_callback_loop_lifecycle(self):
        scheduled = {}
        counter = [0]
        next_id = [1]

        def reg(delay, fn):
            cid = next_id[0]
            next_id[0] += 1
            scheduled[cid] = (delay, fn)
            return cid

        def cancel(cid):
            scheduled.pop(cid, None)

        def tick():
            counter[0] += 1
            if counter[0] == 2:
                raise RuntimeError('boom')

        errors = []
        loop = CallbackLoop(0.04, tick, register_fn=reg, cancel_fn=cancel, error_fn=errors.append)
        self.assertTrue(loop.start())
        self.assertFalse(loop.start())  # idempotent
        self.assertTrue(loop.is_active)

        # Fire tick 1
        cid1, (_, fn1) = sorted(scheduled.items())[0]
        del scheduled[cid1]
        fn1()
        self.assertEqual(counter[0], 1)

        # Fire tick 2 (raises, caught and loop continues)
        cid2, (_, fn2) = sorted(scheduled.items())[0]
        del scheduled[cid2]
        fn2()
        self.assertEqual(counter[0], 2)
        self.assertEqual(len(errors), 1)
        self.assertTrue(loop.is_active)

        self.assertTrue(loop.stop())
        self.assertFalse(loop.stop())
        self.assertFalse(loop.is_active)
        self.assertEqual(len(scheduled), 0)

    def test_collide_vehicle_skip_gun_and_closest(self):
        v1 = _Vehicle(1, (0, 0, 50), hits=[(10.0, 0.9, 1, 3), (12.0, 0.8, 2, 1)], armor=120)
        v2 = _Vehicle(2, (0, 0, 40), hits=[(5.0, 0.7, 2, 1)], armor=80)

        # With skip_gun=True, part_index=3 (gun) is skipped and hull (12.0) is returned
        hit = collide_vehicle(v1, Vec3(0, 0, 0), Vec3(0, 0, 100), skip_gun=True, gun_part_idx=3)
        self.assertEqual(hit, (12.0, 0.8, 120))

        # Closest vehicle across candidates is v2 at dist=5.0
        best = collide_vehicles([v1, v2], Vec3(0, 0, 0), Vec3(0, 0, 100), skip_gun=True, gun_part_idx=3)
        self.assertIsNotNone(best)
        self.assertIs(best[1], v2)
        self.assertEqual(best[0], Vec3(0, 0, 5.0))

    def test_individual_scanners(self):
        enemy = _Vehicle(10, (0.0, 0.0, 100.0), hits=[(98.0, 0.9, 1, 1)])
        ally = _Vehicle(11, (0.0, 0.0, 50.0), enemy=False)

        std = StandardScanner(
            filter_id=lambda vid: vid == 10,
            filter_vehicle=lambda v: v.isAlive(),
            target_fn=lambda: enemy
        )
        self.assertIs(std.get_target(), enemy)
        std_ally = StandardScanner(
            filter_id=lambda vid: vid == 10,
            target_fn=lambda: ally
        )
        self.assertIsNone(std_ally.get_target())

        ray = lambda dist: (Vec3(0.0, 0.0, 0.0), Vec3(0.0, 0.0, dist))
        xray = XRayScanner(ray_fn=ray, entities_fn=lambda *a: [enemy])
        self.assertIs(xray.get_target(), enemy)

        # Ray passes near corner of scaled rotational bbox (x=5.8, y=3.7): inside scaled BBox, outside scaled BEllipse
        corner_ray = lambda dist: (Vec3(5.8, 3.7, 0.0), Vec3(5.8, 3.7, dist))
        bbox = BBoxScanner(bounds_scalar=2.5, ray_fn=corner_ray, entities_fn=lambda *a: [enemy])
        beps = BEllipseScanner(bounds_scalar=2.5, ray_fn=corner_ray, entities_fn=lambda *a: [enemy])
        self.assertEqual(bbox.get_targets(), [enemy])
        self.assertEqual(beps.get_targets(), [])

        # Broad-phase culling rejects distant/behind entities and keeps near ones
        far_enemy = _Vehicle(12, (200.0, 0.0, 100.0))
        behind_enemy = _Vehicle(13, (0.0, 0.0, -50.0))
        culled = filter_candidates_near_ray(
            [enemy, far_enemy, behind_enemy],
            Vec3(0.0, 0.0, 0.0),
            Vec3(0.0, 0.0, 300.0),
            max_radius=15.0
        )
        self.assertEqual(culled, [enemy])

    def test_full_target_scanner_auto_manual_ambiguous_expiry_and_death(self):
        now = [10.0]
        reticle = [None]
        entities = {}
        ray_target = [Vec3(0.0, 1.0, 200.0)]

        e1 = _Vehicle(1, (0.0, 0.0, 100.0), short_name='Obj140', hits=[(98.0, 1.0, 1, 1)])
        e2 = _Vehicle(2, (2.0, 0.0, 120.0), short_name='Leopard1', hits=[])
        entities[1] = e1
        entities[2] = e2

        mode = TargetScanMode(
            use_standard=True,
            use_xray=True,
            use_bbox=True,
            use_beps=False,
            bounds_scalar=2.5,
            expiry_timeout=5.0,
            relock_timeout=0.16
        )
        scanner = TargetScanner(
            scan_mode=mode,
            auto_scan_activated=True,
            time_fn=lambda: now[0],
            target_fn=lambda: reticle[0],
            entity_fn=lambda vid: entities.get(vid),
            entities_fn=lambda *a: list(entities.values()),
            ray_fn=lambda dist: (Vec3(0.0, 1.0, 0.0), ray_target[0]),
            enemy_filter=lambda vid: entities[vid]._enemy,
            alive_filter=lambda v: v.isAlive(),
            height_fn=lambda v: 2.2,
            height_vec_fn=lambda v, h: Vec3(0.0, h, 0.0),
            name_fn=lambda vid, v: v.short_name
        )

        # 1. XRay hits e1 -> locked
        info, evt = scanner.update()
        self.assertEqual(evt, 'locked')
        self.assertEqual(info.vehicle_id, 1)
        self.assertTrue(info.is_insight(now[0]))

        # 2. Aim away -> still locked within expiry, but no longer insight after relock_timeout
        e1.appearance.collisions._hits = []
        ray_target[0] = Vec3(500.0, 1.0, 200.0)
        now[0] = 10.5
        info, evt = scanner.update()
        self.assertIsNone(evt)
        self.assertIsNotNone(info)
        self.assertFalse(info.is_insight(now[0]))

        # 3. Expire at 10.0 + 5.0
        now[0] = 15.0
        info, evt = scanner.update()
        self.assertIsNone(info)
        self.assertEqual(evt, 'expired')

        # 4. Manual override with ambiguous secondary targets (both e1 & e2 inside wide ray)
        # Put e1 and e2 close so BBox matches both with no XRay hit
        e1.position = Vec3(0.0, 0.0, 100.0)
        e1.matrix = Mat4.translation((0.0, 0.0, 100.0))
        e2.position = Vec3(1.0, 0.0, 120.0)
        e2.matrix = Mat4.translation((1.0, 0.0, 120.0))
        ray_target[0] = Vec3(0.5, 1.0, 200.0)
        res = scanner.scan_target()
        self.assertEqual(res.category, TargetScanResult.AMBIGUOUS)
        _, man_evt = scanner.engage_manual_override()
        self.assertEqual(man_evt, 'ambiguous')

        # 5. Manual lock onto e1 via reticle, never expires on timer
        reticle[0] = e1
        info, man_evt = scanner.engage_manual_override()
        self.assertEqual(man_evt, 'manual_locked')
        self.assertTrue(scanner.is_manual_override)
        now[0] = 1000.0
        reticle[0] = None
        ray_target[0] = Vec3(500.0, 1.0, 200.0)
        info, evt = scanner.update()
        self.assertIsNotNone(info)
        self.assertIsNone(evt)

        # 6. Manual lock clears on target death
        e1._alive = False
        info, evt = scanner.update()
        self.assertIsNone(info)
        self.assertEqual(evt, 'dead')


if __name__ == '__main__':
    unittest.main()
