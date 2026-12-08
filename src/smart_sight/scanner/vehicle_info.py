# -*- coding: utf-8 -*-
"""Vehicle and arena inspection helpers with safe fallbacks for Tanki 1.46.0.0."""


def is_vehicle(entity):
    if entity is None:
        return False
    try:
        import Vehicle
        return isinstance(entity, Vehicle.Vehicle)
    except ImportError:
        return hasattr(entity, 'typeDescriptor') and hasattr(entity, 'isAlive')


def is_alive_vehicle(entity):
    if not is_vehicle(entity):
        return False
    try:
        return bool(entity.isAlive())
    except Exception:
        return False


def is_started_vehicle(entity):
    if not is_vehicle(entity):
        return False
    return bool(getattr(entity, 'isStarted', False))


def get_vehicle_speed(entity):
    if entity is None:
        return None
    try:
        return abs(float(entity.filter.speedInfo.value[0]))
    except Exception:
        return None


def is_enemy_vehicle(vehicle_id, entity=None):
    try:
        import BigWorld
        player = BigWorld.player()
        if player is not None:
            session_provider = getattr(player, 'guiSessionProvider', None)
            if session_provider is not None:
                ctx = session_provider.getCtx()
                if ctx is not None:
                    return bool(ctx.isEnemy(vehicle_id))
            if entity is not None and hasattr(entity, 'publicInfo') and hasattr(player, 'team'):
                pub = entity.publicInfo
                team = pub['team'] if hasattr(pub, '__getitem__') else getattr(pub, 'team', None)
                if team is not None:
                    return team != player.team
    except Exception:
        pass
    return False


def get_vehicle_short_name(vehicle_id, entity=None):
    try:
        import BigWorld
        player = BigWorld.player()
        if player is not None:
            session_provider = getattr(player, 'guiSessionProvider', None)
            if session_provider is not None:
                arena_dp = session_provider.getArenaDP()
                if arena_dp is not None:
                    v_info = arena_dp.getVehicleInfo(vehicle_id)
                    if v_info is not None and getattr(v_info, 'vehicleType', None) is not None:
                        return v_info.vehicleType.shortName
    except Exception:
        pass
    try:
        if entity is not None:
            return entity.typeDescriptor.type.shortUserString
    except Exception:
        pass
    return str(vehicle_id)
