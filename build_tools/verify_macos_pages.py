"""Check ad-hoc Mach-O code page hashes without claiming Apple trust validation.

rcodesign 0.29's verify command rejects empty CMS data in ad-hoc signatures and
prints its own known-bug warning. This independently checks the CodeDirectory
page hashes and main bundle Info.plist/CodeResources special slots instead.
Apple's codesign/Gatekeeper verification must still be run on macOS.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct


def check(path, info=None, resources=None):
    data=path.read_bytes()
    assert data[:4]==b'\xcf\xfa\xed\xfe',path
    offset=32;signature=None
    for _ in range(struct.unpack_from('<I',data,16)[0]):
        command,size=struct.unpack_from('<II',data,offset)
        assert size>=8 and offset+size<=len(data),path
        if command==0x1d:
            start,length=struct.unpack_from('<II',data,offset+8)
            signature=data[start:start+length]
        offset+=size
    assert signature is not None,path
    magic,length,count=struct.unpack_from('>III',signature)
    assert magic==0xfade0cc0 and length<=len(signature),path
    directories=[]
    for i in range(count):
        kind,position=struct.unpack_from('>II',signature,12+8*i)
        magic,length=struct.unpack_from('>II',signature,position)
        if magic!=0xfade0c02:continue
        cd=signature[position:position+length]
        _,_,version,flags,hashoff,ident,special,slots,limit,hsize,htype,platform,page=struct.unpack_from('>9I4B',cd)
        assert flags&2,'Expected an ad-hoc signature'
        hash_function={1:hashlib.sha1,2:hashlib.sha256,3:hashlib.sha256,4:hashlib.sha384}[htype]
        assert limit<=len(data) and slots==(limit+(1<<page)-1)//(1<<page),path
        for slot in range(slots):
            actual=hash_function(data[slot*(1<<page):min((slot+1)*(1<<page),limit)]).digest()[:hsize]
            assert actual==cd[hashoff+slot*hsize:hashoff+(slot+1)*hsize],(path,slot)
        for slot,blob in [(1,info),(3,resources)]:
            if blob is not None:
                assert special>=slot,path
                expected=cd[hashoff-slot*hsize:hashoff-(slot-1)*hsize]
                assert hash_function(blob).digest()[:hsize]==expected,(path,'special',slot)
        directories.append(slots)
    assert directories,path
    return sum(directories)


def main():
    p=argparse.ArgumentParser();p.add_argument('apps',type=Path,nargs='+');a=p.parse_args()
    results={}
    for app in a.apps:
        checked=pages=0
        for path in (app/'Contents').rglob('*'):
            if not path.is_file() or path.is_symlink():continue
            with path.open('rb') as stream:magic=stream.read(4)
            if magic!=b'\xcf\xfa\xed\xfe':continue
            if path==app/'Contents/MacOS/PointTranslate':
                pages+=check(path,(app/'Contents/Info.plist').read_bytes(),(app/'Contents/_CodeSignature/CodeResources').read_bytes())
            else:pages+=check(path)
            checked+=1
        assert checked==159,(app,checked)
        results[app.parent.name]={'native_binaries_checked':checked,'code_pages_checked':pages,'bad_pages':0,'main_Info_plist_and_CodeResources_slots':'match','Apple_trust_verification':'not performed; requires macOS'}
    print(json.dumps(results,indent=2))


if __name__=='__main__':main()
