"""Assemble the 'remember the filter or frame' mod for v012 and print its patches as recipe entries."""
import hashlib, json, sys
import keystone
sys.path.insert(0, __import__('os').path.dirname(__file__))
from fw import img, va2f, dis

SETTINGS = 0x11059C      # RAM copy of the settings record (v012), dirty flag at +0xFA
LOOK = 0x10F985          # current look: 0 none, 1-3 colour effects (3 = B&W), 4-7 frames, 8-11 pixel filters
OFF = 0x62               # spare settings byte (no code touches +0x58..+0xCB; +0x61 is boot-last-mode's)
EFFECT = 0x2D374         # stock: set CDSP colour effect (0 normal, 1, 2, >=3 B&W)
ICON = 0x21BAC           # stock: show OSD icon ids (r0, r1, r2)
CAVE = 0x62290           # dead ssv_wifi code, after boot-last-mode's 0x62230..0x62287, before the string at 0x6240C
CAVE_END = 0x6240C
HOOK_UP, HOOK_DOWN = 0x1DCA4, 0x1DD40   # the Up/Down handlers' `bl EFFECT`
HOOK_ENTRY = 0x1D5B4                    # photo state entry: `bl 0xeb94`, a stub that only returns

src = f"""
save_look:
    ldr   r1, =0x{SETTINGS:x}
    ldr   r2, =0x{LOOK:x}
    ldrb  r2, [r2]
    ldrb  r3, [r1, #0x{OFF:x}]
    cmp   r3, r2
    strbne r2, [r1, #0x{OFF:x}]
    movne r3, #1
    strbne r3, [r1, #0xfa]
    b     0x{EFFECT:x}
restore_look:
    push  {{r4, lr}}
    ldr   r1, =0x{SETTINGS:x}
    ldrb  r4, [r1, #0x{OFF:x}]
    cmp   r4, #11
    movhi r4, #0
    ldr   r1, =0x{LOOK:x}
    strb  r4, [r1]
    cmp   r4, #0
    popeq {{r4, pc}}
    cmp   r4, #3
    movls r0, r4
    movhi r0, #0
    bl    0x{EFFECT:x}
    add   r0, r4, #0x5f
    mov   r1, #0
    mov   r2, #0
    bl    0x{ICON:x}
    pop   {{r4, pc}}
.ltorg
"""
ks = keystone.Ks(keystone.KS_ARCH_ARM, keystone.KS_MODE_ARM)
code, _ = ks.asm(src, CAVE)
code = bytes(code)
assert CAVE + len(code) <= CAVE_END, hex(CAVE + len(code))
sym = {}
# find restore_look offset: assemble save_look alone
save_len = code.index(bytes.fromhex('10402de9'))   # restore_look starts with push {r4, lr}
assert code.count(bytes.fromhex('10402de9')) == 1
sym['save_look'] = CAVE
sym['restore_look'] = CAVE + save_len

def bl(frm, to):
    off = (to - frm - 8) >> 2
    return ((0xEB << 24) | (off & 0xFFFFFF)).to_bytes(4, 'little')

def patch(va, new):
    f = va2f(va)
    old = bytes(img[f:f + len(new)])
    return {"file_offset": f, "new": new.hex(), "old_sha256": hashlib.sha256(old).hexdigest()}

# the hooked instructions must be what we think they are
assert bytes(img[va2f(HOOK_UP):va2f(HOOK_UP)+4]) == bl(HOOK_UP, EFFECT)
assert bytes(img[va2f(HOOK_DOWN):va2f(HOOK_DOWN)+4]) == bl(HOOK_DOWN, EFFECT)
assert bytes(img[va2f(HOOK_ENTRY):va2f(HOOK_ENTRY)+4]) == bl(HOOK_ENTRY, 0xEB94)
assert bytes(img[va2f(0xEB94):va2f(0xEB94)+4]).hex() == '0ef0a0e1'   # mov pc, lr

patches = [
    patch(HOOK_ENTRY, bl(HOOK_ENTRY, sym['restore_look'])),
    patch(HOOK_UP, bl(HOOK_UP, sym['save_look'])),
    patch(HOOK_DOWN, bl(HOOK_DOWN, sym['save_look'])),
    patch(CAVE, code),
]
if __name__ == '__main__':
    print(json.dumps({k: hex(v) for k, v in sym.items()}), len(code), 'bytes', file=sys.stderr)
    print(json.dumps(patches, indent=1))
