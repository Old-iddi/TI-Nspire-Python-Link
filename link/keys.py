"""Key codes of the TI-Nspire and the computer keyboard mapping.

The calculator accepts key presses on the USB service 0x4042 (see
protocol.Handle.send_key).  Each key is a 24-bit code: the character it
types (0 for function keys), a key number and a modifier byte, e.g.
'a' = 0x61, key 0x66 → 0x616600.

The table comes from libticalcs (TiLP project), file keysnsp.h,
Copyright (C) 2016 Lionel Debroux, GNU GPL v2 or later
(https://github.com/debrouxl/tilibs).  Checked and
completed on a TI-Nspire CX CAS with OS 4.5.3:
- found by trying the free key numbers: trig = 0x007600, e^x = 0x00A500
  (libticalcs' 0x00CA00 does nothing);
- the CX templates key is ctrl+× (the Clickpad label), ctrl+S saves;
- codes with a modifier byte (e.g. libticalcs' clear, 0x00E304, or the
  ctrl / shift keys alone) leave the calculator's ctrl or shift state on,
  so they are never sent: clear is 0x00E300.
No code was found for the scratchpad key, help (ctrl+trig) and capture
(ctrl+.).  CLICK and MOUSE_CONTEXT_MENU had no visible effect as keys: a click
at a point of the screen is a pointer event (protocol.Handle.click), not a key.
"""
from typing import Dict, Optional

KEY_CODES: Dict[str, int] = {
    'ESC': 0x1B9600,
    'CTRL_ESC': 0x00EF00,
    'TAB': 0x099500,
    'SHIFT_TAB': 0x7C9500,
    'CTRL_TAB': 0x00ED00,
    'HOME': 0x00FD00,
    'CTRL_HOME': 0x00FE00,
    'MENU': 0x003600,
    'CTRL_MENU': 0x00CE00,
    'MOUSE_CONTEXT_MENU': 0x00A000,
    'CLICK': 0x00AD00,
    'CTRL_CLICK': 0x00AC00,
    'SHIFT_GRAB': 0x00F900,
    'LEFT': 0x000700,
    'SHIFT_LEFT': 0x00F100,
    'SHIFT_HOLD_LEFT': 0x000703,
    'CTRL_LEFT': 0x00DA00,
    'RIGHT': 0x002700,
    'SHIFT_RIGHT': 0x00F200,
    'SHIFT_HOLD_RIGHT': 0x002703,
    'CTRL_RIGHT': 0x00DB00,
    'UP': 0x001700,
    'SHIFT_UP': 0x00F300,
    'SHIFT_HOLD_UP': 0x001703,
    'CTRL_UP': 0x00DC00,
    'DOWN': 0x003700,
    'SHIFT_DOWN': 0x00F400,
    'SHIFT_HOLD_DOWN': 0x003703,
    'CTRL_DOWN': 0x00DD00,
    'EQUAL': 0x3D7500,
    'CTRL_EQUAL': 0x00E900,
    'SUCH_THAT': 0x7CED00,
    'A': 0x616600,
    'SHIFT_A': 0x416600,
    'CTRL_A': 0x616600,
    'B': 0x624600,
    'SHIFT_B': 0x424600,
    'CTRL_B': 0x02B100,
    'C': 0x632600,
    'SHIFT_C': 0x432600,
    'CTRL_C': 0x03B200,
    'FLAG': 0x00A700,
    'CTRL_FLAG': 0x00F800,
    'LESS_THAN': 0x3CA600,
    'CTRL_LESS_THAN': 0x00CF00,
    'D': 0x648500,
    'SHIFT_D': 0x448500,
    'CTRL_D': 0x04B300,
    'E': 0x656500,
    'SHIFT_E': 0x456500,
    'CTRL_E': 0x05B400,
    'F': 0x664500,
    'SHIFT_F': 0x464500,
    'CTRL_F': 0x06B500,
    'G': 0x672500,
    'SHIFT_G': 0x472500,
    'CTRL_G': 0x07B600,
    'TILDE': 0x27F500,
    'CTRL_TILDE': 0x240500,
    'GREATER_THAN': 0x3E8600,
    'CTRL_GREATER_THAN': 0x00DE00,
    'H': 0x688400,
    'SHIFT_H': 0x488400,
    'CTRL_H': 0x08B700,
    'I': 0x696400,
    'SHIFT_I': 0x496400,
    'CTRL_I': 0x09B800,
    'J': 0x6A4400,
    'SHIFT_J': 0x4A4400,
    'CTRL_J': 0x0AB900,
    'K': 0x6B2400,
    'SHIFT_K': 0x4B2400,
    'CTRL_K': 0x0BBA00,
    'QUOTE': 0x22A100,
    'IMAGINARY': 0x00A200,
    'CTRL_IMAGINARY': 0x00A100,
    'L': 0x6C8300,
    'SHIFT_L': 0x4C8300,
    'CTRL_L': 0x0CBB00,
    'M': 0x6D6300,
    'SHIFT_M': 0x4D6300,
    'CTRL_M': 0x0DBC00,
    'N': 0x6E4300,
    'SHIFT_N': 0x4E4300,
    'CTRL_N': 0x0EBD00,
    'O': 0x6F2300,
    'SHIFT_O': 0x4F2300,
    'CTRL_O': 0x0FBE00,
    'COLON': 0x3A0100,
    'CTRL_COLON': 0x3B0200,
    'EXP': 0x00A400,
    'P': 0x708200,
    'SHIFT_P': 0x508200,
    'CTRL_P': 0x10BF00,
    'Q': 0x716200,
    'SHIFT_Q': 0x516200,
    'CTRL_Q': 0x11C000,
    'R': 0x724200,
    'SHIFT_R': 0x524200,
    'CTRL_R': 0x12C100,
    'S': 0x732200,
    'SHIFT_S': 0x532200,
    'CTRL_S': 0x13C200,
    'QUESTION_MARK': 0x3F0300,
    'CTRL_QUESTION_MARK': 0x00CB00,
    'PI': 0x00A300,
    'CTRL_PI': 0x00F400,
    'T': 0x748100,
    'SHIFT_T': 0x548100,
    'CTRL_T': 0x14C300,
    'U': 0x756100,
    'SHIFT_U': 0x556100,
    'CTRL_U': 0x15C400,
    'V': 0x764100,
    'SHIFT_V': 0x564100,
    'CTRL_V': 0x16C500,
    'W': 0x772100,
    'SHIFT_W': 0x572100,
    'CTRL_W': 0x17C600,
    'COMMA': 0x2CA000,
    'THETA': 0x880600,
    'X': 0x788000,
    'SHIFT_X': 0x588000,
    'CTRL_X': 0x18C700,
    'Y': 0x796000,
    'SHIFT_Y': 0x596000,
    'CTRL_Y': 0x19C800,
    'Z': 0x7A4000,
    'SHIFT_Z': 0x5A4000,
    'CTRL_Z': 0x1AC900,
    'SPACE': 0x202000,
    'CTRL_SPACE': 0x00CD00,
    'NEW_LINE': 0x000A00,
    'CTRL': 0x00AA04,
    'SHIFT': 0x00AB03,
    'CTRL_SHIFT': 0x00AB07,
    'BACK_SPACE': 0x081500,
    'SHIFT_BACK_SPACE': 0x081500,
    'CTRL_BACK_SPACE': 0x00E304,
    'VAR': 0x00AF00,
    'CTRL_VAR': 0x00A800,
    'LEFT_PARENTHESES': 0x285500,
    'CTRL_LEFT_PARENTHESES': 0x00E700,
    'RIGHT_PARENTHESES': 0x293500,
    'CTRL_RIGHT_PARENTHESES': 0x00E500,
    'CATALOG': 0x009100,
    'CTRL_CATALOG': 0x00EE00,
    'POWER': 0x5E9300,
    'CTRL_POWER': 0x00EB00,
    'SIN': 0x007400,
    'CTRL_SIN': 0x00E800,
    'COS': 0x005400,
    'CTRL_COS': 0x00E600,
    'TAN': 0x003400,
    'CTRL_TAN': 0x00E400,
    'SLASH': 0x2F1400,
    'CTRL_SLASH': 0x00E200,
    'SQUARE': 0x009300,
    'CTRL_SQUARE': 0x009200,
    'SEVEN': 0x377100,
    'CTRL_SEVEN': 0x00D700,
    'EIGHT': 0x385100,
    'CTRL_EIGHT': 0x00D800,
    'NINE': 0x393100,
    'CTRL_NINE': 0x00D900,
    'TIMES': 0x2A1300,
    'CTRL_TIMES': 0x00E100,
    'TEN_POWER': 0x00EC00,
    'CTRL_TEN_POWER': 0x009400,
    'FOUR': 0x347200,
    'CTRL_FOUR': 0x00D400,
    'FIVE': 0x355200,
    'CTRL_FIVE': 0x00D500,
    'SIX': 0x363200,
    'CTRL_SIX': 0x00D600,
    'MINUS': 0x2D1200,
    'CTRL_MINUS': 0x00E000,
    'E_POWER': 0x00CA00,
    'CTRL_E_POWER': 0x00A900,
    'ONE': 0x317300,
    'CTRL_ONE': 0x00D100,
    'TWO': 0x325300,
    'CTRL_TWO': 0x00D200,
    'THREE': 0x333300,
    'CTRL_THREE': 0x00D300,
    'PLUS': 0x2B1100,
    'CTRL_PLUS': 0x00DF00,
    'ON': 0x000B00,
    'CTRL_ON': 0x00F000,
    'ZERO': 0x305000,
    'CTRL_ZERO': 0x00D000,
    'POINT': 0x2E7000,
    'NEG': 0xB13000,
    'CTRL_NEG': 0x00AE00,
    'ENTER': 0x0D1000,
    'CTRL_ENTER': 0x00A600,
}

# Corrections and keys checked on a CX CAS (OS 4.5.3), see above
KEY_CODES['E_POWER'] = 0x00A500
KEY_CODES['TRIG'] = 0x007600
KEY_CODES['CTRL_BACK_SPACE'] = 0x00E300       # clear
KEY_CODES['DOC'] = KEY_CODES['CTRL_HOME']     # the "doc" key opens the Documents menu
KEY_CODES['LN'] = KEY_CODES['CTRL_E_POWER']   # ctrl + e^x
KEY_CODES['TEMPLATES'] = KEY_CODES['CTRL_TIMES']
KEY_CODES['SAVE'] = KEY_CODES['CTRL_S']       # ctrl + scratchpad
KEY_CODES['INSERT_PAGE'] = KEY_CODES['CTRL_I']  # ctrl + doc (+page)

# Never sent: Ctrl+On switches the calculator off (and the USB link with it)
FORBIDDEN = frozenset({'ON', 'CTRL_ON'})

def key_code(name: str, shift: bool = False, ctrl: bool = False) -> Optional[int]:
    """Code of a key with the active modifiers (None if unknown or forbidden).

    Without a CTRL_ / SHIFT_ variant the plain key is pressed.
    """
    if ctrl and f'CTRL_{name}' in KEY_CODES:
        name = f'CTRL_{name}'
    elif shift and f'SHIFT_{name}' in KEY_CODES:
        name = f'SHIFT_{name}'
    return sendable(name)


def sendable(name: str) -> Optional[int]:
    """Code of a key name, None if unknown or never to be sent."""
    code = KEY_CODES.get(name)
    if code is None or name in FORBIDDEN or code & 0xFF:
        return None  # a modifier byte would leave ctrl/shift held on the calculator
    return code


def _char_codes() -> Dict[str, int]:
    """Character typed by each code (its high byte), plain keys first."""
    chars: Dict[str, int] = {}
    order = sorted(KEY_CODES.items(),
                   key=lambda kv: (kv[0].startswith('CTRL_'), kv[0].startswith('SHIFT_')))
    for name, code in order:
        char = code >> 16
        if name in FORBIDDEN or code & 0xFF or not 0x20 <= char < 0x7F:
            continue
        chars.setdefault(chr(char), code)
    return chars


CHAR_CODES: Dict[str, int] = _char_codes()

# Keys of the computer keyboard (Tk keysyms) → calculator keys
KEYSYM_KEYS: Dict[str, str] = {
    'Return': 'ENTER', 'KP_Enter': 'ENTER',
    'BackSpace': 'BACK_SPACE', 'Delete': 'BACK_SPACE',
    'Escape': 'ESC', 'Tab': 'TAB', 'ISO_Left_Tab': 'SHIFT_TAB',
    'Up': 'UP', 'Down': 'DOWN', 'Left': 'LEFT', 'Right': 'RIGHT',
    'Home': 'HOME',
}


def keyboard_code(keysym: str, char: str, shift: bool = False,
                  ctrl: bool = False) -> Optional[int]:
    """Calculator code for a key pressed on the computer keyboard, or None.

    Function keys come from the keysym (with Shift: selection; with Ctrl:
    Ctrl+Enter gives an approximate result), characters from the typed
    character.
    """
    name = KEYSYM_KEYS.get(keysym)
    if name:
        return key_code(name, shift=shift, ctrl=ctrl)
    if char and not ctrl:
        return CHAR_CODES.get(char)
    return None
