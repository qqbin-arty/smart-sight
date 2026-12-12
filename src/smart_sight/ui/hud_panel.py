# -*- coding: utf-8 -*-
"""Native BigWorld GUI.Text + optional GUI.Simple backdrop HUD panel."""

from smart_sight.utils.text import to_ascii_font_text


def _resolve_anchor(anchor_enum, name, default_name='LEFT'):
    return getattr(anchor_enum, name, None) or getattr(anchor_enum, default_name)


def parse_rgba_color(value, default=(255, 255, 255, 235), alpha_override=None):
    """Parse RGBA color from '#RRGGBB', '#RRGGBBAA', '#RGB', 'transparent'/'none', or [R, G, B(, A)]."""
    def _clamp(ch):
        v = int(ch)
        if v < 0:
            return 0
        if v > 255:
            return 255
        return v

    rgba = None
    if isinstance(value, basestring):
        s = value.strip()
        if s.lower() in ('', 'none', 'transparent'):
            return (0, 0, 0, 0)
        if s.startswith('#'):
            s = s[1:]
        try:
            if len(s) == 3:
                rgba = (int(s[0] * 2, 16), int(s[1] * 2, 16), int(s[2] * 2, 16), 255)
            elif len(s) == 6:
                rgba = (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16), 255)
            elif len(s) == 8:
                rgba = (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16), int(s[6:8], 16))
        except ValueError:
            rgba = None
    elif isinstance(value, (list, tuple)):
        if len(value) == 3:
            try:
                rgba = (_clamp(value[0]), _clamp(value[1]), _clamp(value[2]), 255)
            except (TypeError, ValueError):
                rgba = None
        elif len(value) >= 4:
            try:
                rgba = (_clamp(value[0]), _clamp(value[1]), _clamp(value[2]), _clamp(value[3]))
            except (TypeError, ValueError):
                rgba = None

    if rgba is None:
        base = tuple(_clamp(c) for c in default)
        rgba = base if len(base) >= 4 else (base[0], base[1], base[2], 255)

    if alpha_override is not None:
        rgba = (rgba[0], rgba[1], rgba[2], _clamp(alpha_override))
    return rgba


class HudTextPanel(object):
    """Lightweight on-screen text overlay using BigWorld GUI.Text and optional backdrop."""

    def __init__(
        self,
        font='verdana_small.font',
        position=(0.0, 0.0),
        color=(200, 255, 200, 235),
        horizontal_anchor='LEFT',
        vertical_anchor='TOP',
        background_alpha=120,
        background_color=(12, 16, 22, 120),
        gui_mod=None
    ):
        self._gui = gui_mod
        self._font = str(font)
        self._position = (float(position[0]), float(position[1]))
        self._color = parse_rgba_color(color, default=(200, 255, 200, 235))
        self._h_anchor_name = str(horizontal_anchor).upper()
        self._v_anchor_name = str(vertical_anchor).upper()
        self._background_alpha = max(0, min(255, int(background_alpha)))
        self._background_color = parse_rgba_color(
            background_color, default=(12, 16, 22, self._background_alpha),
            alpha_override=self._background_alpha if isinstance(background_color, basestring) and len(background_color.lstrip('#')) <= 6 else None
        )

        self._text_node = None
        self._bg_node = None
        self._last_text = None
        self._last_bg_state = None
        self._hit_rect = None
        self._visible = False
        self._destroyed = False

    @property
    def position(self):
        return self._position

    def _get_gui(self):
        if self._gui is not None:
            return self._gui
        import GUI
        self._gui = GUI
        return self._gui

    def _create_bg_node(self, GUI):
        if self._bg_node is not None or not hasattr(GUI, 'Simple'):
            return self._bg_node
        bg = GUI.Simple('system/maps/col_white.dds')
        if hasattr(GUI.Simple, 'eMaterialFX'):
            bg.materialFX = GUI.Simple.eMaterialFX.BLEND
        if hasattr(GUI.Simple, 'ePositionMode'):
            bg.horizontalPositionMode = GUI.Simple.ePositionMode.CLIP
            bg.verticalPositionMode = GUI.Simple.ePositionMode.CLIP
        if hasattr(GUI.Simple, 'eSizeMode'):
            bg.widthMode = GUI.Simple.eSizeMode.CLIP
            bg.heightMode = GUI.Simple.eSizeMode.CLIP
        if hasattr(GUI.Simple, 'eHAnchor'):
            bg.horizontalAnchor = _resolve_anchor(GUI.Simple.eHAnchor, self._h_anchor_name, 'LEFT')
        if hasattr(GUI.Simple, 'eVAnchor'):
            bg.verticalAnchor = _resolve_anchor(GUI.Simple.eVAnchor, self._v_anchor_name, 'TOP')
        bg.colour = self._background_color
        bg.position = (self._position[0], self._position[1], 0.72)
        bg.size = (0.01, 0.01)
        bg.visible = False
        GUI.addRoot(bg)
        self._bg_node = bg
        return bg

    def _ensure_nodes(self):
        if self._destroyed or self._text_node is not None:
            return
        GUI = self._get_gui()

        if self._background_color[3] > 0:
            self._create_bg_node(GUI)

        text_node = GUI.Text('')
        text_node.font = self._font
        text_node.multiline = True
        if hasattr(GUI, 'Simple'):
            if hasattr(GUI.Simple, 'eMaterialFX'):
                text_node.materialFX = GUI.Simple.eMaterialFX.BLEND
            if hasattr(GUI.Simple, 'ePositionMode'):
                text_node.horizontalPositionMode = GUI.Simple.ePositionMode.CLIP
                text_node.verticalPositionMode = GUI.Simple.ePositionMode.CLIP
            if hasattr(GUI.Simple, 'eHAnchor'):
                text_node.horizontalAnchor = _resolve_anchor(GUI.Simple.eHAnchor, self._h_anchor_name, 'LEFT')
            if hasattr(GUI.Simple, 'eVAnchor'):
                text_node.verticalAnchor = _resolve_anchor(GUI.Simple.eVAnchor, self._v_anchor_name, 'TOP')
        text_node.colour = self._color
        text_node.position = (self._position[0], self._position[1], 0.70)
        text_node.visible = False
        GUI.addRoot(text_node)
        self._text_node = text_node

    def _compute_hit_rect(self, bg_x, bg_y, width, height):
        if self._h_anchor_name == 'LEFT':
            x0, x1 = bg_x, bg_x + width
        elif self._h_anchor_name == 'RIGHT':
            x0, x1 = bg_x - width, bg_x
        else:
            x0, x1 = bg_x - 0.5 * width, bg_x + 0.5 * width

        if self._v_anchor_name == 'TOP':
            y0, y1 = bg_y - height, bg_y
        elif self._v_anchor_name == 'BOTTOM':
            y0, y1 = bg_y, bg_y + height
        else:
            y0, y1 = bg_y - 0.5 * height, bg_y + 0.5 * height
        return (x0, y0, x1, y1)

    def _update_backdrop_geometry(self, rendered_text):
        lines = rendered_text.split('\n') if rendered_text else ['']
        max_chars = max(len(line) for line in lines)
        line_count = len(lines)
        px, py = self._position

        state_key = (max_chars, line_count, px, py)
        if state_key == self._last_bg_state:
            return
        self._last_bg_state = state_key

        GUI = self._get_gui()
        screen_w, screen_h = 1920.0, 1080.0
        if hasattr(GUI, 'screenResolution'):
            try:
                res = GUI.screenResolution()
                if res and res[0] > 0 and res[1] > 0:
                    screen_w, screen_h = float(res[0]), float(res[1])
            except Exception:
                pass

        # Convert pixel estimates to clip-space units (full screen = 2.0)
        char_w_clip = (8.2 / screen_w) * 2.0
        line_h_clip = (17.5 / screen_h) * 2.0
        pad_x_clip = (10.0 / screen_w) * 2.0
        pad_y_clip = (6.0 / screen_h) * 2.0

        width = max(0.04, max_chars * char_w_clip + pad_x_clip * 2.0)
        height = max(0.02, line_count * line_h_clip + pad_y_clip * 2.0)

        if self._h_anchor_name == 'LEFT':
            bg_x = px - pad_x_clip
        elif self._h_anchor_name == 'RIGHT':
            bg_x = px + pad_x_clip
        else:
            bg_x = px

        if self._v_anchor_name == 'TOP':
            bg_y = py + pad_y_clip
        elif self._v_anchor_name == 'BOTTOM':
            bg_y = py - pad_y_clip
        else:
            bg_y = py

        self._hit_rect = self._compute_hit_rect(bg_x, bg_y, width, height)
        if self._bg_node is not None:
            self._bg_node.size = (width, height)
            self._bg_node.position = (bg_x, bg_y, 0.72)

    def hit_test(self, mx, my):
        """Return True if clip-space point (mx, my) lies inside the visible panel."""
        if not self._visible or self._hit_rect is None:
            return False
        x0, y0, x1, y1 = self._hit_rect
        return x0 <= float(mx) <= x1 and y0 <= float(my) <= y1

    def set_background_color(self, color):
        if self._destroyed:
            return
        new_bg = parse_rgba_color(color, default=self._background_color)
        if new_bg != self._background_color:
            self._background_color = new_bg
            if new_bg[3] > 0:
                if self._bg_node is None and self._text_node is not None:
                    self._create_bg_node(self._get_gui())
                    self._last_bg_state = None
                    if self._last_text is not None:
                        self._update_backdrop_geometry(self._last_text)
                if self._bg_node is not None:
                    self._bg_node.colour = new_bg
                    self._bg_node.visible = self._visible
            elif self._bg_node is not None:
                self._bg_node.colour = new_bg
                self._bg_node.visible = False

    def set_layout(self, position=None, color=None, font=None, background_color=None):
        if self._destroyed:
            return
        pos_changed = False
        if position is not None:
            new_pos = (float(position[0]), float(position[1]))
            if new_pos != self._position:
                self._position = new_pos
                pos_changed = True
        if color is not None:
            new_color = parse_rgba_color(color, default=self._color)
            if new_color != self._color:
                self._color = new_color
                if self._text_node is not None:
                    self._text_node.colour = new_color
        if background_color is not None:
            self.set_background_color(background_color)
        if font is not None and str(font) != self._font:
            self._font = str(font)
            if self._text_node is not None:
                self._text_node.font = self._font
        if pos_changed and self._text_node is not None:
            self._text_node.position = (self._position[0], self._position[1], 0.70)
            if self._last_text:
                self._update_backdrop_geometry(self._last_text)

    def set_text(self, text, color=None):
        """Update displayed text; empty/None hides the panel."""
        if self._destroyed:
            return
        if not text:
            self.set_visible(False)
            return

        self._ensure_nodes()
        if color is not None:
            self.set_layout(color=color)

        safe_text = to_ascii_font_text(text)
        if safe_text != self._last_text:
            self._text_node.text = str(safe_text)
            self._last_text = safe_text
            self._update_backdrop_geometry(safe_text)

        self.set_visible(True)

    def set_visible(self, visible):
        flag = bool(visible)
        if self._destroyed:
            return
        if self._visible == flag:
            return
        self._visible = flag
        if self._text_node is not None:
            self._text_node.visible = flag
        if self._bg_node is not None:
            self._bg_node.visible = flag and self._background_color[3] > 0

    @property
    def is_visible(self):
        return self._visible

    def destroy(self):
        if self._destroyed:
            return
        self._destroyed = True
        self._visible = False
        try:
            GUI = self._get_gui()
            if self._text_node is not None:
                GUI.delRoot(self._text_node)
            if self._bg_node is not None:
                GUI.delRoot(self._bg_node)
        except Exception:
            pass
        self._text_node = None
        self._bg_node = None
        self._last_text = None
        self._last_bg_state = None
        self._hit_rect = None
