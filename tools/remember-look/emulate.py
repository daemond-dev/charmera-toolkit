import json, sys
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import *
sys.path.insert(0, __import__('os').path.dirname(__file__))
from fw import img
from build import patches, SETTINGS, LOOK, OFF, EFFECT, ICON, sym
d = bytearray(img)
for p in patches:
    b = bytes.fromhex(p['new']); d[p['file_offset']:p['file_offset']+len(b)] = b
RET = 0x00F00000

def run(entry, look=0, saved=0, dirty=0, r0=0x55):
    mu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    mu.mem_map(0, 0x200000); mu.mem_write(0, bytes(d[0x200:0x200000]))
    mu.mem_map(0x00E00000, 0x200000)   # stack + return pad
    mu.mem_write(LOOK, bytes([look])); mu.mem_write(SETTINGS+OFF, bytes([saved])); mu.mem_write(SETTINGS+0xfa, bytes([dirty]))
    calls = []
    def hook(uc, addr, size, _):
        if addr in (EFFECT, ICON):
            calls.append(('effect', uc.reg_read(UC_ARM_REG_R0)) if addr == EFFECT else ('icon', uc.reg_read(UC_ARM_REG_R0), uc.reg_read(UC_ARM_REG_R1), uc.reg_read(UC_ARM_REG_R2)))
            uc.reg_write(UC_ARM_REG_R0, 0xdead)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
    mu.hook_add(UC_HOOK_CODE, hook)
    mu.reg_write(UC_ARM_REG_SP, 0x00F80000); mu.reg_write(UC_ARM_REG_LR, RET)
    for r in (UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R11): mu.reg_write(r, 0x1234)
    mu.reg_write(UC_ARM_REG_R0, r0)
    mu.emu_start(entry, RET, count=200)
    st = dict(look=mu.mem_read(LOOK,1)[0], saved=mu.mem_read(SETTINGS+OFF,1)[0], dirty=mu.mem_read(SETTINGS+0xfa,1)[0],
              r4=hex(mu.reg_read(UC_ARM_REG_R4)), sp=hex(mu.reg_read(UC_ARM_REG_SP)), calls=calls)
    return st

ok = True
def check(name, got, **want):
    global ok
    bad = {k: (got[k], v) for k, v in want.items() if got[k] != v}
    print(('PASS ' if not bad else 'FAIL ') + name, got if bad else '')
    ok &= not bad

R, S = sym['restore_look'], sym['save_look']
check('restore B&W', run(R, saved=3), look=3, calls=[('effect',3)] + [('icon',0x62,0,0)], r4='0x1234', sp='0xf80000')
check('restore none', run(R, look=0, saved=0), look=0, calls=[], r4='0x1234', sp='0xf80000')
check('restore garbage', run(R, look=5, saved=200), look=0, calls=[])
check('restore frame', run(R, saved=5), look=5, calls=[('effect',0),('icon',0x64,0,0)])
check('restore pixel', run(R, saved=11), look=11, calls=[('effect',0),('icon',0x6a,0,0)])
check('restore cool', run(R, saved=1), look=1, calls=[('effect',1),('icon',0x60,0,0)])
check('save change', run(S, look=3, saved=0, r0=3), saved=3, dirty=1, calls=[('effect',3)])
check('save same', run(S, look=3, saved=3, r0=3), saved=3, dirty=0)
check('save back to none', run(S, look=0, saved=3, r0=0), saved=0, dirty=1)
check('save keeps r0', run(S, look=9, saved=0, r0=0), calls=[('effect',0)])
print('ALL OK' if ok else 'FAILURES')
