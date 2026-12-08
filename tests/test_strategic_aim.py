# -*- coding: utf-8 -*-
"""Unit tests for SPG AimCorrection (Variant A & B), vehicle height, collision, tracker, and unicode."""

import os
import sys
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(REPO_ROOT, 'src')
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from smart_sight.aiming.strategic import StrategicAimCorrection
from smart_sight.math.collision import get_ground_point
from smart_sight.math.vehicle import DEFAULT_VEHICLE_HEIGHT, get_vehicle_height, get_vehicle_height_vector
from smart_sight.scanner.tracker import SimpleTargetTracker
from smart_sight.utils.messages import to_unicode


class MockVector3(object):
    def __init__(self, x, y=0.0, z=0.0):
        if isinstance(x, MockVector3):
            self.x = float(x.x)
            self.y = float(x.y)
            self.z = float(x.z)
        else:
            self.x = float(x)
            self.y = float(y)
            self.z = float(z)

    def scale(self, factor):
        return MockVector3(self.x * factor, self.y * factor, self.z * factor)

    def __add__(self, other):
        return MockVector3(self.x + other.x, self.y + other.y, self.z + other.z)

    def __eq__(self, other):
        return (
            isinstance(other, MockVector3)
            and abs(self.x - other.x) < 1e-6
            and abs(self.y - other.y) < 1e-6
            and abs(self.z - other.z) < 1e-6
        )

    def __repr__(self):
        return 'MockVector3(%.3f, %.3f, %.3f)' % (self.x, self.y, self.z)


class MockMatrix(object):
    def __init__(self, up_axis):
        self._up = up_axis

    def applyToAxis(self, idx):
        if idx == 1:
            return self._up
        raise ValueError('Unsupported axis %r' % idx)


class _BBoxPart(object):
    def __init__(self, min_y, max_y):
        class _HitTester(object):
            pass
        self.hitTester = _HitTester()
        self.hitTester.bbox = ((0.0, min_y, 0.0), (0.0, max_y, 0.0))


class _MockChassis(object):
    def __init__(self, hull_y):
        self.hullPosition = (0.0, hull_y, 0.0)


class _MockHull(_BBoxPart):
    def __init__(self, min_y, max_y, turret_y):
        super(_MockHull, self).__init__(min_y, max_y)
        self.turretPositions = ((0.0, turret_y, 0.0),)


class _MockTurret(_BBoxPart):
    def __init__(self, min_y, max_y, gun_y):
        super(_MockTurret, self).__init__(min_y, max_y)
        self.gunPosition = (0.0, gun_y, 0.0)


class _MockTypeDescriptor(object):
    def __init__(self, hull_y=0.9, hull_min=-0.4, hull_max=0.9,
                 turret_y=0.9, turret_min=0.0, turret_max=0.8,
                 gun_y=0.3, gun_min=-0.1, gun_max=0.2):
        self.chassis = _MockChassis(hull_y)
        self.hull = _MockHull(hull_min, hull_max, turret_y)
        self.turret = _MockTurret(turret_min, turret_max, gun_y)
        self.gun = _BBoxPart(gun_min, gun_max)


class _MockVehicle(object):
    def __init__(self, vid, short_name='T-34', alive=True, enemy=True, up_axis=None, type_desc=None):
        self.id = vid
        self.short_name = short_name
        self._alive = alive
        self._enemy = enemy
        self.matrix = up_axis or MockVector3(0.0, 1.0, 0.0)
        self.position = MockVector3(10.0, 20.0, 30.0)
        self.typeDescriptor = type_desc if type_desc is not None else _MockTypeDescriptor()

    def isAlive(self):
        return self._alive


class _CollisionHit(object):
    def __init__(self, closest_point):
        self.closestPoint = closest_point


class VehicleAndCollisionTestCase(unittest.TestCase):
    def test_get_vehicle_height_exact_and_fallback(self):
        veh = _MockVehicle(1)
        self.assertAlmostEqual(get_vehicle_height(veh), 2.1, places=5)

        bad_veh = _MockVehicle(2, type_desc=object())
        self.assertAlmostEqual(get_vehicle_height(bad_veh), DEFAULT_VEHICLE_HEIGHT, places=5)
        self.assertAlmostEqual(get_vehicle_height(bad_veh, default_height=3.0), 3.0, places=5)
        self.assertAlmostEqual(get_vehicle_height(None), DEFAULT_VEHICLE_HEIGHT, places=5)

    def test_get_vehicle_height_vector_tilted(self):
        tilted_up = MockVector3(0.1, 0.9, 0.0)
        veh = _MockVehicle(1, up_axis=tilted_up)
        vec = get_vehicle_height_vector(
            veh, height=2.0, matrix_cls=MockMatrix, vector_cls=MockVector3
        )
        self.assertEqual(vec, MockVector3(0.2, 1.8, 0.0))

    def test_get_ground_point_ignores_vehicle_top_and_overhangs(self):
        recorded = []

        def fake_collider(start, end):
            recorded.append((start, end))
            return _CollisionHit(MockVector3(start.x, 12.0, start.z))

        tank_roof_point = MockVector3(100.0, 14.5, -50.0)
        ground = get_ground_point(
            tank_roof_point, collider=fake_collider, vector_cls=MockVector3
        )
        self.assertEqual(ground, MockVector3(100.0, 12.0, -50.0))
        self.assertEqual(recorded[0][0], MockVector3(100.0, 14.75, -50.0))
        self.assertEqual(recorded[0][1], MockVector3(100.0, -10.5, -50.0))

        # Hit above shot_point.y + 0.05 (roof/overhang/ledge) must be rejected
        overhang_hit = get_ground_point(
            MockVector3(100.0, 10.0, -50.0),
            collider=lambda s, e: _CollisionHit(MockVector3(s.x, 10.2, s.z)),
            vector_cls=MockVector3
        )
        self.assertEqual(overhang_hit, MockVector3(100.0, 10.0, -50.0))

        fallback = get_ground_point(
            tank_roof_point, collider=lambda s, e: None, vector_cls=MockVector3
        )
        self.assertEqual(fallback, tank_roof_point)
        self.assertIsNone(get_ground_point(None))

    def test_to_unicode_handles_cyrillic(self):
        self.assertEqual(to_unicode('\xd0\x98\xd0\xa1-4'), u'\u0418\u0421-4')
        self.assertEqual(to_unicode(u'\u041e\u0431. 277'), u'\u041e\u0431. 277')
        self.assertEqual(to_unicode(123), u'123')


class TrackerAndStrategicCorrectionTestCase(unittest.TestCase):
    def setUp(self):
        self.now = 100.0
        self.reticle_target = None
        self.entities = {}

    def _make_tracker(self, expiry_timeout=10.0):
        return SimpleTargetTracker(
            expiry_timeout=expiry_timeout,
            time_fn=lambda: self.now,
            target_fn=lambda: self.reticle_target,
            entity_fn=lambda vid: self.entities.get(vid),
            enemy_filter=lambda vid, ent: ent._enemy,
            alive_filter=lambda ent: ent._alive,
            height_fn=get_vehicle_height,
            height_vec_fn=lambda v, h=None: get_vehicle_height_vector(
                v, height=h, matrix_cls=MockMatrix, vector_cls=MockVector3
            ),
            name_fn=lambda vid, ent: ent.short_name
        )

    def test_tracker_lock_persist_expire_and_death(self):
        tracker = self._make_tracker(expiry_timeout=5.0)
        enemy = _MockVehicle(101, short_name='IS-3', alive=True, enemy=True)
        ally = _MockVehicle(102, short_name='Ally', alive=True, enemy=False)
        self.entities[101] = enemy
        self.entities[102] = ally

        self.reticle_target = ally
        info, event = tracker.update()
        self.assertIsNone(info)
        self.assertIsNone(event)

        self.reticle_target = enemy
        info, event = tracker.update()
        self.assertEqual(event, 'locked')
        self.assertIsNotNone(info)
        self.assertEqual(info.vehicle_id, 101)
        self.assertEqual(info.short_name, 'IS-3')

        self.reticle_target = None
        self.now = 103.0
        enemy.position = MockVector3(25.0, 20.0, 45.0)
        info, event = tracker.update()
        self.assertIsNone(event)
        self.assertIsNotNone(info)
        self.assertFalse(info.is_expired(self.now))
        self.assertEqual(info.last_position, MockVector3(25.0, 20.0, 45.0))
        self.assertAlmostEqual(info.last_lock_time, 100.0, places=5)

        self.now = 105.0
        info, event = tracker.update()
        self.assertIsNone(info)
        self.assertEqual(event, 'expired')

        self.reticle_target = enemy
        tracker.update()
        self.reticle_target = None
        self.assertTrue(tracker.on_vehicle_death(101))
        self.assertFalse(tracker.on_vehicle_death(101))
        self.assertIsNone(tracker.current_target)

    def test_strategic_correction_variant_a_and_manual_b_and_fixed_offset(self):
        tracker = self._make_tracker(expiry_timeout=10.0)
        enemy = _MockVehicle(201, short_name='E-100', up_axis=MockVector3(0.0, 1.0, 0.0))
        self.entities[201] = enemy
        self.reticle_target = enemy
        target_info, _ = tracker.update()

        correction = StrategicAimCorrection(
            enabled=True,
            ignore_vehicles=True,
            target_enabled=True,
            manual_enabled=True,
            height_multiplier=0.5,
            height_step=0.1,
            min_height_multiplier=0.0,
            max_height_multiplier=1.5,
            ground_resolver=lambda pt: MockVector3(pt.x, 10.0, pt.z)
        )

        roof_point = MockVector3(12.0, 13.0, 28.0)
        corrected = correction.correct_shot_point(roof_point, target_info=target_info, now=self.now)
        self.assertEqual(corrected, MockVector3(12.0, 11.05, 28.0))

        # max_target_offset guard: enemy is at (10, 20, 30)
        bounded_corr = StrategicAimCorrection(
            enabled=True,
            ignore_vehicles=True,
            target_enabled=True,
            manual_enabled=True,
            height_multiplier=0.5,
            max_target_offset=45.0,
            ground_resolver=lambda pt: MockVector3(pt.x, 10.0, pt.z)
        )
        near_point = MockVector3(15.0, 13.0, 35.0)
        self.assertEqual(
            bounded_corr.correct_shot_point(near_point, target_info=target_info, now=self.now),
            MockVector3(15.0, 11.05, 35.0)
        )
        far_point = MockVector3(50.0, 13.0, -20.0)
        self.assertEqual(
            bounded_corr.correct_shot_point(far_point, target_info=target_info, now=self.now),
            MockVector3(50.0, 10.0, -20.0)
        )

        # target_enabled=False -> get_effective_height_offset returns 0.0
        no_target_corr = StrategicAimCorrection(enabled=True, target_enabled=False)
        self.assertAlmostEqual(no_target_corr.get_effective_height_offset(target_info), 0.0, places=5)

        # Height multiplier clamping
        self.assertAlmostEqual(correction.adjust_height_multiplier(0.2), 0.7, places=2)
        self.assertAlmostEqual(correction.adjust_height_multiplier(5.0), 1.5, places=2)
        self.assertAlmostEqual(correction.adjust_height_multiplier(-5.0), 0.0, places=2)

        # Fixed height offset overrides multiplier
        correction.fixed_height_offset = 1.5
        fixed_pt = correction.correct_shot_point(roof_point, target_info=target_info, now=self.now)
        self.assertEqual(fixed_pt, MockVector3(12.0, 11.5, 28.0))
        self.assertAlmostEqual(correction.get_effective_height_offset(target_info), 1.5, places=5)

        # Manual altitude lock (Variant B) overrides ground/target (e.g. aiming onto roof at Y=25)
        locked = correction.lock_manual_y(MockVector3(0.0, 11.5, 0.0))
        self.assertAlmostEqual(locked, 11.5, places=5)
        bridge_roof_point = MockVector3(80.0, 25.0, -10.0)
        manual_pt = correction.correct_shot_point(bridge_roof_point, target_info=target_info, now=self.now)
        self.assertEqual(manual_pt, MockVector3(80.0, 11.5, -10.0))
        self.assertTrue(correction.unlock_manual_y())
        self.assertFalse(correction.unlock_manual_y())

        # Disabled -> untouched original shot point
        correction.enabled = False
        self.assertEqual(
            correction.correct_shot_point(roof_point, target_info=target_info, now=self.now),
            roof_point
        )


if __name__ == '__main__':
    unittest.main()
