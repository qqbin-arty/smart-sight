# -*- coding: utf-8 -*-
"""TargetInfo data holder with lock expiration and height-vector caching."""

import time


from smart_sight.math.vectors import vec_dist
from smart_sight.scanner.vehicle_info import get_vehicle_speed


class TargetInfo(object):
    """Stores locked enemy metadata, expiry/relock timeouts, and cached height vector."""

    __slots__ = (
        'vehicle_id',
        'short_name',
        'height',
        'last_height_vector',
        'last_position',
        'last_lock_time',
        'expiry_timeout',
        'relock_timeout',
        '_height_vec_fn',
    )

    def __init__(
        self,
        vehicle_id,
        short_name,
        height,
        last_height_vector,
        last_position=None,
        last_lock_time=None,
        expiry_timeout=10.0,
        height_vec_fn=None,
        relock_timeout=0.16
    ):
        self.vehicle_id = vehicle_id
        self.short_name = short_name
        self.height = height
        self.last_height_vector = last_height_vector
        self.last_position = last_position
        self.last_lock_time = last_lock_time
        self.expiry_timeout = expiry_timeout
        self.relock_timeout = relock_timeout
        self._height_vec_fn = height_vec_fn

    @property
    def is_auto_locked(self):
        return self.last_lock_time is not None

    def is_insight(self, now=None):
        if self.last_lock_time is None:
            return True
        if now is None:
            now = time.time()
        return (self.last_lock_time + self.relock_timeout) >= now

    def is_expired(self, now=None):
        if self.last_lock_time is None:
            return False
        if now is None:
            now = time.time()
        return self.last_lock_time + self.expiry_timeout <= now

    def refresh_lock(self, now, vehicle=None):
        self.last_lock_time = now
        if vehicle is not None:
            if self._height_vec_fn is not None:
                self.last_height_vector = self._height_vec_fn(vehicle, self.height)
            pos = getattr(vehicle, 'position', None)
            if pos is not None:
                self.last_position = pos

    def get_position(self, entity_getter=None):
        """Return latest known world position, refreshing from entity if provided."""
        if entity_getter is not None:
            vehicle = entity_getter(self.vehicle_id)
            if vehicle is not None:
                pos = getattr(vehicle, 'position', None)
                if pos is not None:
                    self.last_position = pos
        return self.last_position

    def get_distance(self, player_pos=None, entity_getter=None):
        """Return 3D distance from player_pos (or own vehicle) to target."""
        pos = self.get_position(entity_getter=entity_getter)
        if pos is None:
            return None
        if player_pos is None:
            try:
                import BigWorld
                player = BigWorld.player()
                if player is not None:
                    player_pos = player.getOwnVehiclePosition()
            except Exception:
                return None
        if player_pos is None:
            return None
        return vec_dist(pos, player_pos)

    def get_speed(self, entity_getter=None):
        if entity_getter is None:
            try:
                import BigWorld
                entity_getter = BigWorld.entity
            except ImportError:
                return None
        return get_vehicle_speed(entity_getter(self.vehicle_id))

    def get_height_vector(self, entity_getter=None):
        if entity_getter is not None:
            vehicle = entity_getter(self.vehicle_id)
            if vehicle is not None and self._height_vec_fn is not None:
                self.last_height_vector = self._height_vec_fn(vehicle, self.height)
        return self.last_height_vector
