"""Keypads of the TI-Nspire models for the remote control window.

Each keypad lists its keys with the same position, labels and colours as
on the calculator, drawn as simple flat shapes (no picture of the real
keypad is used).  Labels printed above a key (or on it, on the Clickpad)
are its ctrl function.

Key actions are key names of link/keys.py; ctrl actions are a key name, a
tuple of names pressed in a row, OFF (blocked: it would switch the
calculator off) or None (no USB code is known).
"""
import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Union

from .keys import KEY_CODES

SHIFT = 'shift'
CTRL = 'ctrl'
OFF = 'off'      # ctrl+on: blocked, it would switch the calculator off
CAPS = 'caps'    # ctrl+shift: caps lock, kept by the remote control window

Action = Union[None, str, Tuple[str, ...]]


@dataclass(frozen=True)
class Key:
    id: str
    label: str
    x: float              # top-left corner and size, in pixels
    y: float
    w: float
    h: float
    action: Action        # key name, SHIFT / CTRL, or None (not available)
    ctrl: Action = None   # what ctrl + this key does
    sub: str = ''         # label of the ctrl function
    style: str = 'key'    # colour role, see THEMES
    shape: str = 'rect'   # rect, round (pill), circle, oct, up/down/left/right
    sub_inside: bool = False  # Clickpad: the ctrl label is on the key

    CHAMFER = 14          # corner cut of the 'oct' keys (Clickpad)

    def polygon(self) -> List[Tuple[float, float]]:
        """Outline of the key (circles as 24 points)."""
        x, y, w, h = self.x, self.y, self.w, self.h
        if self.shape == 'circle':
            return [(x + w / 2 + w / 2 * math.cos(a * math.pi / 12),
                     y + h / 2 + h / 2 * math.sin(a * math.pi / 12)) for a in range(24)]
        if self.shape == 'oct':
            c = self.CHAMFER
            return [(x + c, y), (x + w - c, y), (x + w, y + c), (x + w, y + h - c),
                    (x + w - c, y + h), (x + c, y + h), (x, y + h - c), (x, y + c)]
        return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]

    def contains(self, px: float, py: float) -> bool:
        """True if the point is inside the key (convex outline)."""
        points = self.polygon()
        sign = 0
        for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1]):
            cross = (x2 - x1) * (py - y1) - (y2 - y1) * (px - x1)
            if cross:
                if sign and (cross > 0) != (sign > 0):
                    return False
                sign = cross
        return True


@dataclass(frozen=True)
class Decoration:
    """Shapes drawn under the keys (body sections, touchpad)."""
    shape: str            # rect, round, oval
    x: float
    y: float
    w: float
    h: float
    style: str


@dataclass(frozen=True)
class Note:
    """Small printed labels that are not on a key (touchpad functions)."""
    text: str
    x: float
    y: float
    style: str = 'sub'


@dataclass
class Keypad:
    id: str
    name: str
    width: int
    height: int
    theme: Dict[str, str]
    keys: List[Key] = field(default_factory=list)
    decorations: List[Decoration] = field(default_factory=list)
    notes: List[Note] = field(default_factory=list)

    def key(self, key_id: str) -> Key:
        return next(k for k in self.keys if k.id == key_id)


# ---------------------------------------------------------------------------
# Colours (roles → colour).  Close to the calculators, not identical.
# ---------------------------------------------------------------------------

_DARK = {
    'body': '#1d1d20', 'body2': '#1d1d20', 'line': '#55565c',
    'key': '#2e2f33', 'key_text': '#f2f2f2',
    'num': '#6f7075', 'num_text': '#ffffff',
    'xyz': '#6f7075', 'xyz_text': '#ffffff',
    'letter': '#2e2f33', 'letter_text': '#f2f2f2',
    'ctrl': '#bcdcef', 'ctrl_text': '#1b2a36',
    'sub': '#8fc3df', 'sub_top': '#a7a9ad',
    'pad': '#26272b', 'pad_edge': '#c9c5b8', 'pad_text': '#e6e6e6',
    'small': '#2e2f33', 'small_text': '#f2f2f2',
    'active': '#ffb000', 'pressed': '#5aa0e6',
}

THEMES: Dict[str, Dict[str, str]] = {
    # TI-Nspire CX CAS: black, grey number keys and x y z
    'cx_cas': dict(_DARK),
    # TI-Nspire CX: white number keys and x y z
    'cx': dict(_DARK, num='#ececec', num_text='#1d1d20', xyz='#ececec', xyz_text='#1d1d20'),
    # TI-Nspire CX II CAS: grey keypad, bright blue ctrl and labels
    'cx2_cas': dict(_DARK, body2='#3b3e44', key='#26282c', num='#686b70',
                    xyz='#26282c', xyz_text='#f2f2f2', ctrl='#1f8ae6', ctrl_text='#ffffff',
                    sub='#45a8ff', sub_top='#45a8ff', pad='#3a3c41', pad_edge='#5c5f66'),
    # TI-Nspire CX II: white, black number keys and x y z
    'cx2': dict(_DARK, body='#f3f3f3', body2='#f3f3f3', line='#c9c9c9',
                key='#e4e4e6', key_text='#1d1d20', num='#1f2023', num_text='#ffffff',
                xyz='#1f2023', xyz_text='#ffffff', letter='#e4e4e6', letter_text='#1d1d20',
                ctrl='#1f8ae6', ctrl_text='#ffffff', sub='#1f7fd6', sub_top='#1f7fd6',
                pad='#dcdcdf', pad_edge='#9a9aa0', pad_text='#1d1d20',
                small='#e4e4e6', small_text='#1d1d20'),
    # TI-Nspire (CAS) with Touchpad: white keys around the touchpad and numbers
    'touchpad': dict(_DARK, body='#202329', body2='#202329', key='#3b3e45',
                     top='#f1f1ef', top_text='#1d1d20', num='#f1f1ef', num_text='#1d1d20',
                     xyz='#2b2d32', letter='#2b2d32', ctrl='#e9dca4', ctrl_text='#2a2a2a',
                     sub='#eeeeee', sub_top='#eeeeee', pad='#2b2d32', pad_edge='#55585f'),
    # TI-Nspire Clickpad: blue body, green letters, white side keys
    'clickpad': dict(_DARK, body='#6383ad', body2='#6383ad', line='#4f6d94',
                     key='#3d4047', key_text='#ffffff', num='#f2f2f0', num_text='#26282c',
                     top='#f2f2f0', top_text='#26282c', letter='#6fb43f', letter_text='#ffffff',
                     ctrl='#b9cbe0', ctrl_text='#ffffff', small='#e3e4e2', small_text='#3a3a3a',
                     sub='#b9bcc2', sub_top='#d5e0ef', pad='#7d9cc4', pad_edge='#56769f',
                     pad_text='#3a4f6c', pressed='#9fc6f0'),
}


def _ctrl(name: str) -> Optional[str]:
    """The CTRL_ variant of a key, if the calculator has one."""
    return f'CTRL_{name}' if f'CTRL_{name}' in KEY_CODES else None


# ---------------------------------------------------------------------------
# Touchpad / CX / CX II
# ---------------------------------------------------------------------------

def _touchpad_family(model_id: str, name: str, theme: str, round_keys: bool) -> Keypad:
    shape = 'round' if round_keys else 'rect'
    top = 'top' if theme == 'touchpad' else 'key'
    pad = Keypad(model_id, name, 440, 600, THEMES[theme])
    k = pad.keys.append

    pad.decorations += [
        Decoration('rect', 0, 0, 440, 172, 'body'),
        Decoration('rect', 0, 172, 440, 428, 'body2'),
        Decoration('round', 110, 16, 220, 140, 'pad_edge'),
        Decoration('round', 115, 21, 210, 130, 'pad'),
    ]
    # Left and right of the touchpad
    k(Key('esc', 'esc', 14, 26, 70, 30, 'ESC', 'CTRL_ESC', '↶', top, shape))
    k(Key('scratchpad', '⊞', 14, 76, 70, 30, None, 'SAVE', 'save', top, shape))
    k(Key('tab', 'tab', 14, 122, 70, 30, 'TAB', 'CTRL_TAB', '', top, shape))
    k(Key('on', '⌂on', 356, 26, 70, 30, 'HOME', OFF, 'off', top, shape))
    k(Key('doc', 'doc ▾', 356, 76, 70, 30, 'DOC', 'INSERT_PAGE', '+page', top, shape))
    k(Key('menu', 'menu', 356, 122, 70, 30, 'MENU', 'CTRL_MENU', '▤↖', top, shape))
    # Touchpad: arrows and centre (enter)
    k(Key('up', '▲', 200, 26, 40, 26, 'UP', 'CTRL_UP', '', 'pad', 'up'))
    k(Key('down', '▼', 200, 120, 40, 26, 'DOWN', 'CTRL_DOWN', '', 'pad', 'down'))
    k(Key('left', '◀', 124, 70, 30, 32, 'LEFT', 'CTRL_LEFT', '', 'pad', 'left'))
    k(Key('right', '▶', 286, 70, 30, 32, 'RIGHT', 'CTRL_RIGHT', '', 'pad', 'right'))
    k(Key('click', '✲', 196, 62, 48, 48, 'ENTER', None, '', 'pad', 'rect'))
    pad.notes += [Note('↗⊞', 220, 10, 'sub_top'), Note('◧', 98, 86, 'sub_top'),
                  Note('◨', 342, 86, 'sub_top'), Note('▭↙', 220, 164, 'sub_top')]

    # ctrl / shift / var / del
    k(Key('ctrl', 'ctrl', 14, 196, 70, 28, CTRL, None, '', 'ctrl', shape))
    k(Key('shift', '⇧shift', 112, 196, 74, 28, SHIFT, CAPS, 'CAPS', 'key', shape))
    k(Key('var', 'var', 262, 196, 70, 28, 'VAR', 'CTRL_VAR', 'sto→', 'key', shape))
    k(Key('del', 'del ←', 356, 196, 70, 28, 'BACK_SPACE', 'CTRL_BACK_SPACE', 'clear',
          'key', shape))

    # Function keys (left), numbers (centre), operators (right)
    rows = [250, 296, 342, 388]
    left = [('=', 'EQUAL', 'CTRL_EQUAL', '≠≥▸'), ('trig', 'TRIG', None, '?'),
            ('^', 'POWER', 'CTRL_POWER', 'ⁿ√x'), ('x²', 'SQUARE', 'CTRL_SQUARE', '√'),
            ('eˣ', 'E_POWER', 'LN', 'ln'), ('10ˣ', 'TEN_POWER', 'CTRL_TEN_POWER', 'log'),
            ('(', 'LEFT_PARENTHESES', 'CTRL_LEFT_PARENTHESES', '[ ]'),
            (')', 'RIGHT_PARENTHESES', 'CTRL_RIGHT_PARENTHESES', '{ }')]
    for i, (label, name, ctrl, sub) in enumerate(left):
        k(Key(f'f{i}', label, 14 + (i % 2) * 46, rows[i // 2], 44, 30, name, ctrl, sub,
              'key', shape))
    numbers = [('7', 'SEVEN', ''), ('8', 'EIGHT', ''), ('9', 'NINE', ''),
               ('4', 'FOUR', ''), ('5', 'FIVE', ''), ('6', 'SIX', ''),
               ('1', 'ONE', ''), ('2', 'TWO', ''), ('3', 'THREE', ''),
               ('0', 'ZERO', ''), ('.', 'POINT', 'capture'), ('(−)', 'NEG', 'ans')]
    for i, (label, name, sub) in enumerate(numbers):
        ctrl = {'POINT': None, 'NEG': 'CTRL_NEG'}.get(name, 'CTRL_' + name)
        k(Key(f'n{label}', label, 122 + (i % 3) * 70, rows[i // 3], 62, 30, name, ctrl, sub,
              'num', shape))
    right = [('▯{▯', 'TEMPLATES', ('COLON', 'EQUAL'), ':='),
             ('📖', 'CATALOG', 'CTRL_CATALOG', '∞β°'),
             ('×', 'TIMES', 'QUOTE', '"▫"'), ('÷', 'SLASH', 'CTRL_SLASH', '▫/▫'),
             ('+', 'PLUS', 'CTRL_PLUS', '◐▸'), ('−', 'MINUS', 'CTRL_MINUS', '◂◐')]
    for i, (label, name, ctrl, sub) in enumerate(right):
        k(Key(f'r{i}', label, 336 + (i % 2) * 46, rows[i // 2], 44, 30, name, ctrl, sub,
              'key', shape))
    k(Key('enter', 'enter', 336, rows[3], 90, 30, 'ENTER', 'CTRL_ENTER', '≈', 'key', shape))

    # Letters
    letter_rows = [
        [('EE', 'EXP'), *[(c, c) for c in 'ABCDEFG'], ('?!▸', 'QUESTION_MARK')],
        [('π▸', 'PI'), *[(c, c) for c in 'HIJKLMN'], ('⚐', 'FLAG')],
        [(',', 'COMMA'), *[(c, c) for c in 'OPQRSTU'], ('↵', 'NEW_LINE')],
        [None, *[(c, c) for c in 'VWXYZ']],
    ]
    for r, row in enumerate(letter_rows):
        for c, item in enumerate(row):
            if item is None:
                continue
            label, name = item
            style = 'xyz' if name in ('X', 'Y', 'Z') else 'letter'
            ctrl = _ctrl(name)
            k(Key(f'l{name}', label, 14 + c * 47, 444 + r * 38, 40, 28, name, ctrl, '',
                  style, shape))
    k(Key('space', '␣', 14 + 6 * 47, 444 + 3 * 38, 87, 28, 'SPACE', None, '', 'letter', shape))
    return pad


# ---------------------------------------------------------------------------
# Clickpad (2007): letters between the keys, symbols on the sides
# ---------------------------------------------------------------------------

def _clickpad() -> Keypad:
    pad = Keypad('clickpad', 'TI-Nspire Clickpad', 500, 640, THEMES['clickpad'])
    k = pad.keys.append
    pad.decorations += [Decoration('rect', 0, 0, 500, 640, 'body'),
                        Decoration('oval', 175, 14, 150, 150, 'pad_edge'),
                        Decoration('oval', 180, 19, 140, 140, 'pad')]
    k(Key('esc', 'esc', 20, 30, 74, 32, 'ESC', 'CTRL_ESC', '↶', 'top', 'round'))
    k(Key('tab', 'tab', 20, 88, 74, 32, 'TAB', 'CTRL_TAB', '⧉', 'top', 'round'))
    k(Key('home', '⌂', 406, 30, 74, 32, 'HOME', 'CTRL_HOME', '⚙', 'top', 'round'))
    k(Key('menu', 'menu', 406, 88, 74, 32, 'MENU', 'CTRL_MENU', '▤↖', 'top', 'round'))
    k(Key('up', '▲', 230, 24, 40, 28, 'UP', 'CTRL_UP', '', 'pad', 'up'))
    k(Key('down', '▼', 230, 126, 40, 28, 'DOWN', 'CTRL_DOWN', '', 'pad', 'down'))
    k(Key('left', '◀', 186, 72, 30, 34, 'LEFT', 'CTRL_LEFT', '', 'pad', 'left'))
    k(Key('right', '▶', 284, 72, 30, 34, 'RIGHT', 'CTRL_RIGHT', '', 'pad', 'right'))
    k(Key('click', '✲', 224, 63, 52, 52, 'ENTER', None, '', 'top', 'circle'))
    pad.notes += [Note('⤴', 250, 8, 'sub_top'), Note('⤵', 250, 172, 'sub_top'),
                  Note('◧', 162, 89, 'sub_top'), Note('◨', 338, 89, 'sub_top')]
    k(Key('ctrl', 'ctrl', 20, 166, 80, 30, CTRL, None, '', 'ctrl', 'round'))
    k(Key('clear', '←', 400, 166, 80, 30, 'BACK_SPACE', 'CTRL_BACK_SPACE', 'clear', 'key',
          'round', True))

    cols = [42, 127, 212, 297, 382]          # left edge of the big keys
    rows = [222, 286, 350, 414, 478, 542]     # top edge of the big keys
    grid = [
        [('⇧', SHIFT, CAPS, 'CAPS'), ('var', 'VAR', 'CTRL_VAR', 'sto▸'),
         ('(', 'LEFT_PARENTHESES', 'CTRL_LEFT_PARENTHESES', '[ ]'),
         (')', 'RIGHT_PARENTHESES', 'CTRL_RIGHT_PARENTHESES', '{ }'),
         ('📖', 'CATALOG', 'CTRL_CATALOG', '∞β°')],
        [('^', 'POWER', 'CTRL_POWER', 'ⁿ√x'), ('sin', 'SIN', 'CTRL_SIN', 'sin⁻¹'),
         ('cos', 'COS', 'CTRL_COS', 'cos⁻¹'), ('tan', 'TAN', 'CTRL_TAN', 'tan⁻¹'),
         ('÷', 'SLASH', 'CTRL_SLASH', '▫/▫')],
        [('x²', 'SQUARE', 'CTRL_SQUARE', '√'), ('7', 'SEVEN', 'CTRL_SEVEN', ''),
         ('8', 'EIGHT', 'CTRL_EIGHT', ''), ('9', 'NINE', 'CTRL_NINE', ''),
         ('×', 'TIMES', 'CTRL_TIMES', '▯{▯')],
        [('10ˣ', 'TEN_POWER', 'CTRL_TEN_POWER', 'log'), ('4', 'FOUR', 'CTRL_FOUR', ''),
         ('5', 'FIVE', 'CTRL_FIVE', ''), ('6', 'SIX', 'CTRL_SIX', ''),
         ('−', 'MINUS', 'CTRL_MINUS', '◂◐')],
        [('eˣ', 'E_POWER', 'LN', 'ln'), ('1', 'ONE', 'CTRL_ONE', ''),
         ('2', 'TWO', 'CTRL_TWO', ''), ('3', 'THREE', 'CTRL_THREE', ''),
         ('+', 'PLUS', 'CTRL_PLUS', '◐▸')],
        [('on', None, OFF, 'off'), ('0', 'ZERO', 'CTRL_ZERO', ''), ('.', 'POINT', None, ''),
         ('(−)', 'NEG', 'CTRL_NEG', 'ans'), ('enter', 'ENTER', 'CTRL_ENTER', '≈')],
    ]
    for r, row in enumerate(grid):
        for c, (label, name, ctrl, sub) in enumerate(row):
            style = 'num' if label in '0123456789.' or label == '(−)' else 'key'
            k(Key(f'g{r}{c}', label, cols[c], rows[r], 76, 46, name, ctrl, sub, style,
                  'oct', True))
    # Green letters in the gaps between the big keys
    gap_x = [c + 76 + 4.5 for c in cols[:4]]   # centres of the gaps
    letters = ['_ABC', 'DEFG', 'HIJK', 'LMNO', 'PQRS', 'TUVW', 'XYZ_']
    gap_y = [rows[0] - 9] + [r + 46 + 9 for r in rows]
    for r, row in enumerate(letters):
        for c, ch in enumerate(row):
            if ch == '_':
                continue
            k(Key(f'l{ch}', ch, gap_x[c] - 13, gap_y[r] - 13, 26, 26, ch, _ctrl(ch), '',
                  'letter', 'circle'))
    # Small white keys: the gap without a letter, and both sides
    k(Key('such_that', '|', gap_x[0] - 13, gap_y[0] - 13, 26, 26, 'SUCH_THAT', None, '',
          'small', 'circle'))
    k(Key('space', '␣', gap_x[3] - 13, gap_y[6] - 13, 26, 26, 'SPACE', None, '', 'small',
          'circle'))
    side_left = [('=', 'EQUAL'), ('<', 'LESS_THAN'), ('>', 'GREATER_THAN'),
                 ('i', 'IMAGINARY'), ('EE', 'EXP'), ('π', 'PI'), ('θ', 'THETA')]
    side_right = [('⚐', 'FLAG'), ("'", 'TILDE'), ('"', 'QUOTE'), (':', 'COLON'),
                  ('?', 'QUESTION_MARK'), (',', 'COMMA'), ('↵', 'NEW_LINE')]
    for r, (label, name) in enumerate(side_left):
        k(Key(f'sl{r}', label, 8, gap_y[r] - 12, 26, 24, name, _ctrl(name), '', 'small',
              'circle'))
    for r, (label, name) in enumerate(side_right):
        k(Key(f'sr{r}', label, 466, gap_y[r] - 12, 26, 24, name, _ctrl(name), '', 'small',
              'circle'))
    return pad


# ---------------------------------------------------------------------------
# Choosing the keypad of the connected calculator
# ---------------------------------------------------------------------------

KEYPADS = {
    'cx2_cas': lambda: _touchpad_family('cx2_cas', 'TI-Nspire CX II CAS', 'cx2_cas', False),
    'cx2': lambda: _touchpad_family('cx2', 'TI-Nspire CX II', 'cx2', False),
    'cx_cas': lambda: _touchpad_family('cx_cas', 'TI-Nspire CX CAS', 'cx_cas', False),
    'cx': lambda: _touchpad_family('cx', 'TI-Nspire CX', 'cx', False),
    'touchpad': lambda: _touchpad_family('touchpad', 'TI-Nspire Touchpad', 'touchpad', True),
    'clickpad': _clickpad,
}

KEYPAD_NAMES = {key: factory().name for key, factory in KEYPADS.items()}


def keypad(model_id: str) -> Keypad:
    return KEYPADS[model_id]()


def detect_model(info: Optional[Dict], is_cx_ii: bool = False) -> str:
    """Keypad of the connected calculator.

    The classic models (hardware type Cas / NonCas) take interchangeable
    keypads; their usual one, the Touchpad, is chosen.
    """
    info = info or {}
    hw_type = str(info.get('hw_type') or '')
    name = str(info.get('name') or '')
    cas = 'cas' in hw_type.lower().replace('noncas', '') or 'CAS' in name.upper()
    if is_cx_ii or ' II' in name.upper():
        return 'cx2_cas' if cas else 'cx2'
    if 'cx' in hw_type.lower() or 'CX' in name.upper():
        return 'cx_cas' if cas else 'cx'
    return 'touchpad'
