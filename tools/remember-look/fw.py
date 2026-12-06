import json, capstone, sys
import os
FW = os.environ['CHARMERA_FACTORY_DUMP']   # the public v012 copy or the private read
img=bytearray(open(FW,'rb').read())
md=capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
def va2f(v): return v+0x200
def f2va(f): return f-0x200
def u32(va): return int.from_bytes(img[va2f(va):va2f(va)+4],'little')
def dis(va, n=40, data=None):
    d = data if data is not None else img
    for i in md.disasm(bytes(d[va2f(va):va2f(va)+4*n]), va):
        print(f"{i.address:08x}: {i.bytes.hex():8s} {i.mnemonic} {i.op_str}")
def patched(mod_ids):
    r=json.load(open(os.path.join(os.path.dirname(__file__), '..', '..', 'charmera_toolkit', 'recipes.json')))
    out=bytearray(img)
    for m in r['mods']:
        if m['id'] in mod_ids:
            for p in m['patches']:
                b=bytes.fromhex(p['new']); out[p['file_offset']:p['file_offset']+len(b)]=b
    return out
def bl_callers(target, data=None):
    d = data if data is not None else img
    out=[]
    for f in range(0x200, 0x100000, 4):
        w=int.from_bytes(d[f:f+4],'little')
        if (w>>24)&0xf in (0xb,) and (w>>28)!=0xf:
            off=w&0xffffff
            if off&0x800000: off-=0x1000000
            va=f2va(f)
            if va+8+off*4==target: out.append(va)
    return out
def lit_refs(value):
    out=[]
    for f in range(0x200,0x100000,4):
        if int.from_bytes(img[f:f+4],'little')==value: out.append(f2va(f))
    return out
import functools
@functools.lru_cache(None)
def all_ins():
    out=[]
    code=bytes(img[0x200:0x100200])
    md.skipdata=True
    for i in md.disasm(code,0): out.append((i.address,i.mnemonic,i.op_str,i.bytes))
    return out
def pcrel_refs(target):
    import re
    res=[]
    for a,mn,op,b in all_ins():
        if 'pc' in op:
            m=re.search(r'\[pc, #(-?0x[0-9a-f]+|-?\d+)\]',op)
            if m and mn.startswith('ldr'):
                lit=a+8+int(m.group(1),0)
                if u32(lit)==target: res.append((a,mn,op))
            m2=re.match(r'(\w+), pc, #(0x[0-9a-f]+|\d+)(?:, #(\d+))?$',op)
            if m2 and mn in('add','sub'):
                imm=int(m2.group(2),0)
                if m2.group(3): imm=((imm>>int(m2.group(3)))|(imm<<(32-int(m2.group(3)))))&0xffffffff
                v=a+8+imm if mn=='add' else a+8-imm
                if v==target: res.append((a,mn,op))
    return res
