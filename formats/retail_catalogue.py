#!/usr/bin/env python3
"""Private Linux retail catalogue: metadata and source locators, not an asset export or VM."""
import argparse
from collections import Counter
from contextlib import ExitStack
import hashlib
import json
import os
import re
import sys
from pathlib import Path
import shutil
import sqlite3
import struct
import subprocess
import tempfile

import artcoeffs
import globalres
import grn_tagwalk as grn
import pak
import retail_builds
import retail_evidence
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'drive'))
import retail_history
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'system'))
from qualification_cold import acquire
import retail_windows
import retail_relations as relations
import retail_links as links
from script_content_census import procedures
from startcode import parse

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'live'))
from save_patch import read_pak

SCHEMA = Path(__file__).with_suffix('.sql').read_text() + Path(links.__file__).with_suffix('.sql').read_text()
LGP = '8784ae11f876d1c7aeb2f9afeb4d721c8c6ac0c1788ac71b5d817095812528a4'
KEYWORDS = '060239e903092f16068b9911fd8814c970c815df75a5fd69191aed2a2431fffe'
BASE = Path(__file__).resolve().parents[4]
WORK = BASE/'evidence/workflow-reference-20261016'
HOOKS = ('Trigger','OnEnter','OnSetUp','OnExit','OnLose')


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def u32(data, at):
    return struct.unpack_from('<I',data,at)[0]


def u16(data, at):
    return struct.unpack_from('<H',data,at)[0]


def text(data):
    return data.split(b'\0',1)[0].decode('latin1')


def compact(value):
    return json.dumps(value,separators=(',',':'),ensure_ascii=False,allow_nan=False)


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def insert(db, table, *values):
    db.execute(f'INSERT INTO {table} VALUES ({",".join("?"*len(values))})',values)


class Inputs:
    def __init__(self,db,root):
        self.db,self.root = db,root
        self.files = {}
        self.streams = {}
        self.traces = ExitStack()

    def close(self):
        self.traces.close()

    def register(self,path):
        # Historical signed receipts retain their original relative names.
        if path.is_relative_to(BASE/'tmp'):
            dest = BASE/'evidence'/path.relative_to(BASE/'tmp')
            require(path.resolve()==dest, 'unexpected historical source redirect')
            path=dest
        if path not in self.files:
            if path.name.endswith('-trace.jsonl'):
                acquire(self.traces, path)
            require(path.is_file() and path.absolute()==path.resolve(),'noncanonical input: '+str(path))
            info=path.stat()
            digest=sha(path)
            ident=len(self.files)+1
            stream=self.streams.setdefault(digest,ident)
            origin='install/'+str(path.relative_to(self.root)) if path.is_relative_to(self.root) else str(path.relative_to(BASE))
            insert(self.db,'source',ident,origin,info.st_size,digest,stream)
            self.files[path]=(ident,stream,digest,info)
        return self.files[path][:3]

    def read(self,name):
        path=self.root/name
        self.register(path)
        return path.read_bytes()

    def stable(self):
        for path,(_,_,_,info) in self.files.items():
            after=path.stat()
            require(os.path.samestat(info,after) and info.st_size==after.st_size and
                    info.st_mtime_ns==after.st_mtime_ns and info.st_ctime_ns==after.st_ctime_ns,
                    'input changed during indexing: '+str(path))


def numbered(root,stem,last):
    for ordinal in range(last+2):
        leaf=stem+(f'{ordinal-1:02d}' if ordinal else '')+'.pak'
        path=root/'pak'/leaf
        if not ordinal or path.exists(): yield ordinal,path


def item_tables(db,inputs,resources):
    counts={}
    for ordinal,path in numbered(inputs.root,'texture',15):
        inputs.register(path)
        with path.open('rb') as f: header=f.read(8)
        require(header[:3]==b'TEX','texture header')
        counts[ordinal]=u32(header,4)
    mounted={}
    for ordinal,path in numbered(inputs.root,'items',15):
        source,_,_=inputs.register(path)
        b=path.read_bytes()
        require(b[:4]==b'ITM\x05' and u32(b,4)==32768,'item layout')
        delta=sum(n for order,n in counts.items() if order<ordinal)
        for slot,(_,off,length) in enumerate(pak.blob_index(path,32768)):
            require(length==128 and 256+32768*12<=off<=len(b)-128,'item span')
            row=b[off:off+128]
            target=u32(row,118) if ordinal else slot
            admitted=not ordinal or row[46]!=0
            insert(db,'item_raw',source,slot,off,target,row[46],text(row[55:87]),u32(row,8),u32(row,16),u32(row,32),admitted)
            if admitted:
                require(0<=target<32768,'overlay type outside base')
                mounted[target]=(source,slot,row,delta)
    b=inputs.read('pak/weapon.pak')
    n=u32(b,4)
    require(b[:4]==b'WPN\x08' and len(b)==256+n*322,'descriptor tables')
    stamped,parents={},[]
    for slot in range(n):
        off=256+slot*258
        typ,parent=u32(b,off+128),u32(b,off+36)
        require(typ in mounted,'descriptor points outside definitions')
        insert(db,'equipment_descriptor',slot,off,256+n*258+slot*64,typ,parent,b[off+30],b[off+35],b[off+148],b[off+153],text(b[off+40:off+128]))
        stamped[typ]=slot
        if 1<=typ<=32351 and 1<=parent<=32351: parents.append((typ,parent))
    # Native stamps all back-pointers first. A forward parent is not a recursive lookup.
    derived={}
    for typ,(source,slot,row,delta) in mounted.items():
        ref=u32(row,32)
        derived[typ]=(typ,typ if ref and typ in stamped else ref)
    for typ,parent in parents:
        derived[typ]=(derived[parent][0],derived[typ][1] or typ)
    for typ,(origin,ref) in derived.items():
        source,slot,row,delta=mounted[origin]
        label=globalres.by_id(ref,resources) if ref else None
        links.item_metadata(db,typ,row,delta)
        insert(db,'item',typ,source,slot,origin if origin!=typ else None,6 if origin==4053 else row[46],
               text(row[55:87]),u32(row,8)+delta,u32(row,16),ref,label,stamped.get(typ),u16(row,116),u16(row,106),u32(row,0))
    for file,table,groups in [('wea','equipment_pool',256),('rust','armour_switch',None)]:
        b=inputs.read('bin/'+file+'.bin')
        pos=0 if groups else 4
        for group in range(groups or u32(b,0)):
            n=u32(b,pos); pos+=4
            stride=4 if groups else 8
            require(n<=(len(b)-pos)//stride,'short equipment group')
            for i in range(n):
                insert(db,table,group,i,pos,*struct.unpack_from('<I' if groups else '<II',b,pos))
                pos+=stride
        require(pos==len(b),'unconsumed equipment bytes')
    b=inputs.read('bin/sets.bin')
    require(len(b)==4+112*u32(b,0) and b[4:116]==b'\xcc'*112,'set layout')
    for i in range(1,u32(b,0)):
        off=4+112*i
        *members,key,packed=struct.unpack_from('<12i',b,off)
        require(packed==i*256+sum(bool(v) for v in members),'set ordinal/count mismatch')
        insert(db,'item_set',i,off,key,globalres.by_id(key,resources))
        for j,v in enumerate(members):
            if v: insert(db,'set_member',i,j,v)
    b=inputs.read('bin/wpmod.bin')
    pos=4
    for i in range(u32(b,0)):
        fixed=struct.unpack_from('<54i',b,pos)
        require(0<=fixed[5]<=5 and 0<=fixed[53]<=(len(b)-pos-216)//24,'modifier extent')
        insert(db,'modifier',i,pos,*fixed[38:41],fixed[53])
        for j,v in enumerate(fixed[:fixed[5]]): insert(db,'modifier_item',i,j,v)
        pos+=216
        for j in range(fixed[53]):
            insert(db,'modifier_block',i,j,pos,*struct.unpack_from('<6I',b,pos)); pos+=24
    require(pos==len(b),'unconsumed modifier bytes')


def native_tables(db,inputs,resources):
    b=inputs.read('sacred')
    require(inputs.register(inputs.root/'sacred')[2]==LGP,'unsupported installed LGP oracle')
    def at(address): return artcoeffs._vaddr_to_off(b,address)
    for family,address,stride,count in [('spell',0x87969a0,148,70),('combat_art',artcoeffs.TABLE,120,94)]:
        for i in range(1,count+1):
            off=at(address+i*stride)
            spell=family=='spell'
            ident=u16(b,off)
            key,desc=struct.unpack_from('<ii',b,off+4)
            retail_evidence.coefficients(db,'linux-installed','image',family,ident,b,off)
            base,step=struct.unpack_from('<HH' if spell else '<ff',b,off+(62 if spell else 64))
            insert(db,'spell',family,i,off,ident,key,globalres.by_id(key,resources) if key else None,desc,
                   text(b[off+12:off+48]),None if spell else u32(b,off+60),base,step,u32(b,off+(140 if spell else 112)),
                   *struct.unpack_from('<3i',b,off+48))
    for skill,address,count in [(20,0x86e6518,18),(25,0x86e6408,68),(28,0x86e63dc,11)]:
        for i in range(count):
            off=at(address)+i*4
            if not u32(b,off):break
            insert(db,'skill_target',skill,i,off,u32(b,off))
    for i in range(5624):
        off=at(0x8735ac0)+i*68
        insert(db,'name_entry',i,off,u32(b,off),text(b[off+4:off+68]))
    for pool,address,count in [('potion',0x8793180,18),('special',0x8793500,123)]:
        for i in range(count):
            off=at(address)+4*i
            insert(db,'loot_pool',pool,i,off,u32(b,off))
    matrix=0x6b04e0
    for actor in range(16):
        for target in range(16):
            off=matrix+actor*16+target
            require(b[off]<=1 and (actor!=target or b[off]==int(actor!=13)) and (actor!=13 or not b[off]),'faction signature')
            insert(db,'faction',actor,target,b[off],off)
    # Retain this compiler dictionary as a separate build, not a runtime witness.
    original=inputs.read('sacred_orig')
    require(inputs.register(inputs.root/'sacred_orig')[2]==KEYWORDS,'different compiler dictionary build')
    for ptr,num,count in [(0x6a1ee0,0x6a1fd4,61),(0x6a23f0,0x6a24e0,60)]:
        for i in range(count):
            off=num+4*(i+1)
            p=u32(original,ptr+i*4)-0x86d8200+0x690200
            require(0x690200<=p<0x690200+0x5e9f2 and u32(original,off)<=140,'opcode table mismatch')
            insert(db,'opcode',u32(original,off),text(original[p:p+64]),off)


def assets(db,inputs):
    relations.textures(db,inputs,numbered)
    ordinals=Counter()
    for _,path in numbered(inputs.root,'models',14):
        source,_,_=inputs.register(path)
        with path.open('rb') as f:
            require(f.read(4)==b'MDL\x03','model layout')
            index=grn.pak_index3(f)
            size=path.stat().st_size
            for i,(kind,off,_) in enumerate(index):
                length=grn.derive_length(index,i,size)
                require(length>=0 and 256+12*len(index)<=off<=size-length,'invalid model boundary')
                ok,_,issue=grn.classify(f,kind,off,length)
                f.seek(off)
                insert(db,'asset',source,i,off,length,kind,ordinals[kind],text(f.read(min(64,length))),ok,issue)
                if ok and kind==64:
                    f.seek(off)
                    relations.mesh(db,ordinals[kind],f.read(length),off)
                ordinals[kind]+=1
    b=inputs.read('pak/motions.pak')
    require(b[:4]==b'MHP\x01' and len(b)==256+198*u32(b,4),'motion header')
    for i in range(u32(b,4)):
        off=256+i*198
        marks=struct.unpack_from('<48f',b,off+6)
        hits={j:v for j,v in enumerate(marks[24:]) if v}
        insert(db,'motion_mark',i,off,u32(b,off),u16(b,off+4),*marks[16:20],marks[23],compact(hits))
    b=inputs.read('pak/creature.pak')
    require(b[:3]==b'CIF' and len(b)==256+86*u32(b,4),'creature table length')
    for i in range(u32(b,4)):
        off=256+i*86
        r=b[off:off+86]
        insert(db,'creature',i,off,u32(r,0),r[4],r[6],u16(r,8),u16(r,10),compact(list(r[12:18])),
               compact(list(r[20:38])),u16(r,38),u16(r,40),compact(list(struct.iter_unpack('BB',r[42:54]))),
               compact(list(r[54:60])),compact(list(r[60:66])),compact(list(struct.iter_unpack('5B',r[66:]))))


def templates(db,inputs):
    # Only the shipped templates, never a user's save directory. Offsets refer
    # to the decompressed C7 or C8 section, not the physical file.
    categories=dict(db.execute('select type,category from item'))
    for i in range(8):
        path=inputs.root/f'templates/hero{i:02d}.ptx'
        source,_,_=inputs.register(path)
        header,_,sections=read_pak(path)
        require(header[:4]==b'AMH\x1b','template header')
        parts={kind:payload for _,kind,_,payload in sections}
        c,b=parts[0xc7],parts[0xc8]
        hero=u32(c,0x3dd)
        require(u32(c,16)==0xfeedf00d and u32(c,263)==0xc0def00d,'template C7 framing')
        links.hero(db,source,hero,c)
        worn={ref:slot for slot,ref in enumerate(struct.unpack_from('<19I',c,435)) if ref}
        for j in range(u16(c,0x4cb)):
            off=0x4cd+22*j
            insert(db,'template_art',source,hero,j,off,*struct.unpack_from('<IHBBH',c,off))
        off=4
        seen=set()
        for j in range(u32(b,0)):
            typ=u32(b,off)
            if not typ:
                off+=4
                continue
            require(u32(b,off+4)==0xfeedf00d and u32(b,off+251)==0xbaadc0de,'template C8 framing')
            ref=u32(b,off+14)
            require(ref and ref not in seen and u32(b,off+18)==typ,'invalid template reference')
            seen.add(ref)
            modifiers=b[off+255]
            insert(db,'template_item',source,hero,j,off,ref,typ,worn.get(ref),modifiers)
            off+=398+130*modifiers
            require(u32(b,off-4)==0xbaadc0de,'template C8 closing marker')
            if categories[typ]==4:
                off+=2+4*u16(b,off)
            elif categories[typ] in (5,33) and off+4<=len(b) and u32(b,off)==0xbaadf00d:
                off+=20
        require(off==len(b) and worn.keys()<=seen,'unresolved template items')


def world(db,inputs):
    for campaign,path in [('ancaria','bin/merc.bin'),('underworld','bin/addon/merc.bin')]:
        for i,(_,x,y,kind) in enumerate(struct.iter_unpack('<4I',inputs.read(path))):
            insert(db,'merchant',campaign,i*16,x,y,kind)
    b=inputs.read('world/triggers.pak')
    require(b[:4]==b'TRG\x01' and len(b)==268+16*u32(b,4),'trigger header')
    for i,row in enumerate(struct.iter_unpack('<IHIHI',memoryview(b)[268:])):
        insert(db,'world_trigger',i,268+16*i,*row)
    b=inputs.read('world/static.pak')
    count=u32(b,4)
    require(b[:4]==b'OBJ\x01' and len(b)==256+76*count,'static object length')
    def rows():
        for i,(_,off,n) in enumerate(struct.iter_unpack('<III',memoryview(b)[256:256+12*count])):
            require(n==64 and 256+12*count<=off<=len(b)-64,'bad static span')
            ident,typ,flags,sector,x,y,child,parent,nxt,trigger,mask,region=struct.unpack_from('<IIIHii1xIII4xIHB',b,off)
            require(ident==i,'static record identity')
            yield i,off,ident,typ,flags,x,y,nxt,sector,child,parent,trigger,mask,region
    db.executemany('insert into world_object values(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',rows())


def vectors(db,tree,b,code):
    # Include the empty hooks missed by a non-empty bytecode census.
    spans={p['index'] for p in procedures(b,code)}
    count=u32(b,0)
    for i in range(count):
        off=4+84*i
        start,n,q=struct.unpack_from('<iii',b,off+64)
        require((i in spans)==bool(n),'procedure extent')
        name=text(b[off:off+64])
        insert(db,'procedure',tree,i,off,name,start,n,q)
        match=re.fullmatch(r'Sector(\d+)(Init|Enter|Exit)',name)
        if match:
            digits,phase=match.groups()
            coords=(int(digits[:-3]),int(digits[-3:]),None) if len(digits)>=4 else (None,None,int(digits))
            insert(db,'sector',tree,i,*coords,phase)
    pos=4+count*84
    quests=u32(b,pos);pos+=4
    for i in range(quests):
        qid=u32(b,pos)
        if qid or b[pos+4]:
            insert(db,'quest',tree,i,pos,qid,text(b[pos+4:pos+260]),u32(b,pos+260),u32(b,pos+264))
            for role,index in zip(HOOKS,struct.unpack_from('<5i',b,pos+268)):
                require(0<=index<count,'quest hook outside vector table')
                insert(db,'hook',tree,i,role,index)
        pos+=292
    def words():
        nonlocal pos
        n=u32(b,pos);pos+=4
        require(n<=(len(b)-pos)//4,'invalid region vector length')
        data=struct.unpack_from(f'<{n}i',b,pos);pos+=4*n
        return data
    regions=u32(b,pos);pos+=4
    for _ in range(regions):
        region=u32(b,pos)
        insert(db,'dynamic_region',tree,region,pos,text(b[pos+4:pos+68]),u32(b,pos+76));pos+=88
        for pool in ('spawn','reward','penalty'):
            ids=words()
            if pool=='spawn': size=len(ids)
            for j,index in enumerate(ids):
                require(0<=index<count,'dynamic vector outside tree')
                insert(db,'dynamic_vector',tree,region,pool,j,index)
        groups=u32(b,pos);pos+=4
        for j in range(groups):
            off=pos; slots=words()
            require(all(0<=s<size for s in slots),'bad region group slot')
            insert(db,'dynamic_group',tree,region,j,off,compact(slots),compact(struct.unpack_from('<6i',b,pos)))
            pos+=24
    require(pos==len(b),'unconsumed vector sections')


def xyz(value):
    if isinstance(value,int):return struct.unpack('<3i',value.to_bytes(12,'little'))
    return (None,None,None)


def events(db,stream,code):
    def rows():
        end=0
        for off,op,length,values,ok,tags in parse(code,with_tags=True):
            end=off+length
            require(length>=4 and end<=len(code),f'bad event frame {stream}:{off}')
            yield stream,off,length,op
            if op in retail_evidence.OPS:
                retail_evidence.record(db,'linux',stream,off,op,length,values,tags,ok)
            if op in links.OPS:
                links.instruction(db,stream,off,op,memoryview(code)[off:end],values,tags,ok)
            if op not in (1,4,7,8,17,18,19,23,35,39,45,46,48,50,51,78,91,94,100,107,114,115,130) and ok:continue
            args=list(zip(tags,values))
            def first(tag): return next((v for t,v in args if t==tag),None)
            refs=[v for t,v in args if isinstance(v,str) and v.lower().startswith('res:')]
            insert(db,'event_detail',stream,off,'candidate' if ok else 'partial',compact(tags),compact(refs))
            ids=[v for t,v in args if t==2]
            nums=[v for t,v in args if t==11]
            if op==23 and first(1) and len(nums)>=2:
                insert(db,'position',stream,off,first(1),*nums[:2])
            elif op in (1,8):
                handles=[v for t,v in args if t==1]
                place=first(4)
                insert(db,'placement',stream,off,op,first(2),*(handles+[None,None])[:2],*xyz(place),
                       place if isinstance(place,str) else None,*(ids[1:]+[None,None])[:2],
                       first(9),first(5),first(103),first(41),first(65))
            elif op in (51,115):
                lo,hi,_=xyz(first(53))
                if lo is not None: lo,hi=sorted((lo,hi))
                for j,(tag,v) in enumerate(args):
                    if op==51 and tag==25: ident,weight,flag=xyz(v)
                    elif op==115 and tag==2: ident,weight,flag=v,None,None
                    elif op==115 and tag in (135,136,137):
                        # Parameter pairs are not creature IDs (e.g. low word 14).
                        insert(db,'group_parameter',stream,off,j,tag,v&0xffffffff,v>>32)
                        continue
                    else: continue
                    insert(db,'spawn',stream,off,op,j,first(54),ident,weight,flag,lo,hi)
            elif op==91:
                valid=ok and tags in ((1,11),(1,11,11),(1,1,11))
                insert(db,'play_animation',stream,off,first(1),nums[0] if valid else None,
                       nums[1] if valid and len(nums)==2 else None,
                       values[1] if valid and tags==(1,1,11) else None)
            elif op==100: insert(db,'sector_band',stream,off,*(nums+[None]*3)[:3])
            elif op in (7,17,18,19,78,107,114):
                for j,(tag,v) in enumerate(args):
                    if isinstance(v,int) and 0<=v<=0xffffffff: insert(db,'loot_operand',stream,off,op,j,tag,v)
            elif op in (46,130):
                for j,(tag,v) in enumerate(args):
                    if tag==11: insert(db,'teleporter_parameter',stream,off,j,tag,v)
                dest=first(4)
                insert(db,'destination',stream,off,op,dest if isinstance(dest,str) else None,*xyz(dest),first(3))
            elif op==4:
                endpoints=[v if isinstance(v,str) else xyz(v) for t,v in args if t in (4,12,13)]
                insert(db,'trigger_site',stream,off,first(1),*(compact(v) for v in (endpoints+[None,None])[:2]))
            elif op==39: insert(db,'registration',stream,off,first(1),first(11))
        require(end==len(code),'unframed script tail')
    db.executemany('insert into event values(?,?,?,?)',rows())


def scripts(db,inputs):
    seen=set()
    for campaign,folder in [('ancaria','bin'),('underworld','bin/addon')]:
        dirs=sorted(p.parent for p in (inputs.root/folder).glob('*/vectoren.bin'))
        require(len(dirs)==10 and sum(d.name.startswith('type_npc_') for d in dirs)==8,'incomplete campaign: '+campaign)
        for directory in dirs:
            tree=db.execute('insert into tree(campaign,variant) values(?,?)',(campaign,directory.name)).lastrowid
            for name in ('startcode','funkcode','questcode','questpoolcode','vectoren','defpos'):
                path=directory/(name+'.bin')
                source,stream,_=inputs.register(path)
                insert(db,'binding',tree,name,source,stream)
                if name in ('vectoren','defpos'):continue
                if stream not in seen:
                    events(db,stream,path.read_bytes());seen.add(stream)
            vectors(db,tree,(directory/'vectoren.bin').read_bytes(),(directory/'funkcode.bin').read_bytes())


def witness(db,inputs):
    folder=WORK/'chest-pickup-separate-01/retail'
    manifest=folder/'run.json'
    inputs.register(manifest)
    run=json.loads(manifest.read_text())
    require(run['complete'] and run['executable_sha256']==LGP,'unqualified witness build')
    for capture in run['captures']:
        path=folder/capture['state']
        require(path.parent==folder,'unsafe witness path')
        source,_,digest=inputs.register(path)
        require(digest==capture['state_sha256'],'witness state hash mismatch')
        state=json.loads(path.read_text())
        require(state['valid'] and state['frame']==capture['frame'] and state['actual_ms']==capture['actual_ms'],'witness frame mismatch')
        items,actors=state['item_census'],state['tot1_actors']
        insert(db,'witness_frame',source,run['run_id'],state['frame'],state['actual_ms'],state['qualified'],items['complete'],actors['overflow'])
        hero=state['hero']
        insert(db,'motion_sample',source,hero['ref'],hero['type'],hero['motion'],'hero')
        for worn in state['hero_worn']:
            item=worn['item']
            require(item['ref']==worn['ref'],'worn item reference mismatch')
            insert(db,'worn_sample',source,hero['type'],worn['slot'],worn['ref'],item['type'])
        for row in items['items']:
            flags={k:row[k] for k in ('ground_candidate','carried_join','equipped_join','destroyed')}
            insert(db,'observation',source,'item',row['ref'],row['type'],row['qualified'],compact(flags))
        for row in actors['actors']:
            if row['identity_match'] and not row['retired']:
                actor=row['actor']
                require(actor['type']==row['bound_type'] and actor['ref']==row['ref'],'actor identity mismatch')
                insert(db,'motion_sample',source,row['ref'],row['bound_type'],actor['motion'],'actor')
            insert(db,'observation',source,'actor',row['ref'],row['bound_type'],row['identity_match'],compact({'retired':row['retired']}))
        for row in state['quests']:
            insert(db,'observation',source,'quest',row['index'],row['id'],None,compact({'flags':row['flags']}))


def build(root,out):
    if out.exists() or out.is_symlink(): raise FileExistsError(out)
    require(root==root.resolve() and out.parent==out.parent.resolve() and out.parent.is_relative_to(WORK),'private canonical output root required')
    require(shutil.disk_usage(out.parent).free>=6<<30,'need 2 GiB scratch plus 4 GiB reserve')
    with tempfile.TemporaryDirectory(dir=out.parent,prefix='.catalogue-') as scratch:
        stage=Path(scratch)/'catalogue.sqlite'
        db=sqlite3.connect(stage)
        sources=Inputs(db,root)
        try:
            db.executescript('PRAGMA temp_store=MEMORY; PRAGMA foreign_keys=ON; PRAGMA user_version=29;'+SCHEMA)
            names=root/'scripts/us/global.res'
            sources.register(names)
            slots,resources=globalres.load(names)
            native_tables(db,sources,resources)
            item_tables(db,sources,resources)
            assets(db,sources)
            templates(db,sources)
            world(db,sources)
            scripts(db,sources)
            witness(db,sources)
            # Append new sources after the v1 inputs so their locators remain stable.
            relations.native_bindings(db,sources)
            relations.equipment(db,sources)
            relations.spells(db)
            relations.motion_evidence(db,sources)
            relations.replay_textures(db,sources)
            links.inventory(db,sources)
            links.balance(db,sources)
            links.media(db,sources,resources)
            links.book_text(db,slots)
            links.effects(db)
            links.geography(db,sources)
            retail_builds.catalogue(db,sources)
            retail_windows.collect(db,sources,WORK,read_pak)
            retail_builds.plus_comparison(db,sources,WORK)
            retail_evidence.audio(db,sources)
            retail_history.media(db,sources,WORK,LGP)
            retail_history.runs(db,sources,LGP,read_pak)
            image=sources.read('sacred')
            for pc,target,off in db.execute('SELECT return_pc,target,installed_offset FROM motion_caller_site'):
                require(off is not None,'motion caller outside verified source spans')
                require(image[off:off+5]==struct.pack('<Bi',0xe8,target-pc),'motion caller target mismatch')
            scale_at=artcoeffs._vaddr_to_off(image,0x86e6ba8)
            require(image[scale_at:scale_at+4]==struct.pack('<f',retail_history.HIT_SCALE),'native roll scale differs')
            compare=bytes.fromhex('d8 9d 10 fe ff ff df e0 f6 c4 45 0f 85')
            for pc in (0x81fc61b,0x81fc733):
                off=artcoeffs._vaddr_to_off(image,pc)
                require(image[off:off+len(compare)]==compare,'native roll comparison differs')
            del image
            insert(db,'oracle_build','lgp-combat-log','Sacred',None,'Linux',None,'historical logs only',None)
            retail_history.combat(db,sources)
            retail_history.supplemental_runs(db,sources,WORK,LGP)
            for table,origin,note in [
                    ('plus_audio_request','Plus Internacional audio symbols and banks; matching 1.8.2.6 function and vector files','Default bank language not assumed. Assets and adjacent text are candidates, not playback.'),
                    ('subtitle','Resource hash index and exact byte spans','UTF-16LE resource intended for the cue, not speech recognition or a verified utterance.'),
                    ('patch_voice_site','Same-package opcode 104 and global.res lookup','Remove SOUND_FX_ only. No protected image contents, actor or playback inferred.'),
                    ('sound_wording','Same-build sound dictionary, bank and global.res key','Resource wording candidate; not independent transcription.'),
                    ('retail_strike','Nested dispatch, creature receive and damage, within one trace','Raw damage result can exceed live HP. Zero is not classified as a miss.'),
                    ('strike_resolution','Actual RNG return and curve output, joined to original damage caller','Finite roll <= chance; prehit and HP change remain separate. Only the captured cohort is classified.'),
                    ('death_outcome','Nested lethal receive; 269 packet, XP delivery and item generation','Observed result only. Zero generator result differs from a missing generator.'),
                    ('death_loot_sample','Same run, address, ref, type and finalized instance digest','Sampled ground/carried/worn state; no pickup or save implied.'),
                    ('voice_bank_control','Same cue in Linux, Windows Gold English and Gold Russian','8 kHz first-difference correlation against two prerecorded Linux mixes. Not a transcript or Windows playback.'),
                    ('retarget_pair','Adjacent distance and radius calls under one parent','Measured arguments and results, not a targeting decision.'),
                    ('requested_motion','LGP control request plus model animation candidates','Requested motion is not proof of installation or playback.'),
                    ('committed_motion','LGP 082D8116 copied control and selector; live actor identity','Exact control handles distinguish deferred and inline requests. Model links do not certify rendered poses.'),
                    ('attack_range','LGP 08312C1C, secondary art 1071, same-parent distance and radius','Includes the native +45 test, not a general attack threshold.'),
                    ('target_switch','Same secondary call, rejected old life, eligibility, range and new life','Target fields at entry/return, not a guarantee of damage.'),
                    ('art_strike','Attack dispatch nested in retained secondary art call','Art ID from actor +372. No inference from temporal proximity.'),
                    ('audio_extent','Payload SHA-256, Ogg end granule, RIFF sample count or whole MPEG frames','Nominal media duration, not audible time, onset or proof of playback. Unmeasured payloads stay null.'),
                    ('plus_sound_wording','Same-locale Plus sound symbol and resource lookup','Four named banks only. Text keys are not independent transcripts.'),
                    ('plus_gold_audio_control','Identical slot and SHA-256 in Gold English','Gold symbols are comparison evidence only, not assigned to Plus.'),
                    ('pending_witness','Earlier hp_cache_tick snapshot with identical actor, selector and three control words','Observation of pending state, not the originating request.'),
                    ('motion_lineage','LGP control requests, queue snapshots and independent promotion records','Queue evidence is not a recorded call to the queue writer. Return PCs are not function entry addresses.'),
                    ('promotion_caller','Same-run TALK before/after pair and gameplay commit','Only actor types 1 and 679. The clock is authoritative only on the timed path.'),
                    ('observed_promotion','X11-first LGP capture, direct type-313 witness and paired TALK observations','Caller return PC verified against the installed image. No timestamp or historical caller substitution.'),
                    ('control_snapshot','Same-run image, state, actor identity and complete active handle','A frame can show the same actor or motion without the observed control instance.'),
                    ('pending_transition','Earlier HP tick +100 and +577 with same actor and pending triple','Only an earlier sampled motion, not necessarily the immediately preceding one.'),
                    ('refusal_voice','LGP RejectQuest 126 via 082C91EE and 084EA202','Body and roll alternatives conditional on voice gates. Not proof of a spoken line.'),
                    ('patch_sound_text','Per-package global.res lookup by Linux sound stem hash','Candidate text only, not a client sound dictionary, recording or verified transcript.'),
                    ('recovered_wording','Failed Linux sound requests vs byte-identical win-uw-gold228 global.res','Candidate wording only; sound_id stays null and no-dispatch status is preserved. Not speech or playback.'),
                    ('patch_sound_text_bank','Per-package wording joined to the shared Linux sound stem and asset','Shared bank namespace; candidate text, not a Windows client dictionary or transcript.'),
                    ('plus_orphan_voice','Plus variant sound ids absent from the Plus symbol dictionary','Same-build Plus clips where retained; Linux bank stems are candidate names only.'),
                    ('capture_motion','Retained RE2 and RE3 paired observation streams','Supplement only. Missing generation or promotion PC stays null; a frame pointer cannot identify a caller.'),
                    ('activation_history','Matched original item activation entry and return','Observed HP change during activation, not standalone proof of consumption or general effect.'),
                    ('pickup_history','Arrival 117 generation, pickup, item activation and census frames','Carried does not imply equipped. Original save failure and all qualification limits stand.'),
                    ('english_voice_comparison','Plus US and Gold English text key, slot and exact digests','A matching recording does not certify the text as a transcript.'),
                    ('patch_voice_comparison','Patch and Gold English resource keys','Gold slots are comparison locators, not recovered protected-client IDs.'),
                    ('rate_control','Retained stereo PCM; alternate 44100 Hz decode','Same nine templates, lags at 8000 Hz. No mixer clock or latency inferred.'),
                    ('playback_match','Retained Linux mix, normalized cross-correlation at 8000 Hz','Best template lag in the recording, not an engine timestamp. Weak controls retained.'),
                    ('hit_sample','Historical Linux roll.log, 81FC6FC','JOIN is observed; no executable digest or pairing to another run.'),
                    ('damage_sample','Historical Linux dmg3.log, 81FD08D and 81FD1F5','One row per lane per swing. Not a general damage simulator or a join to roll.log.'),
                    ('actor_timeline','Hash-bound tot1 actors and primary/substate snapshots','Sampled changes, not complete decisions or tick times.'),
                    ('hero_interval','Adjacent retained states in one recording','Net HP and XP deltas only; a simultaneous actor change does not identify a killer.'),
                    ('restart_pair','Profile source, equal save digests and section A0 hero head','Serialized live HP versus earliest observation. First image and final gameplay HP are separate samples.'),
                    ('load_event','Consolidated load 08, retained first-load chronology','Trace serials before the first image, not merged into other restarts.'),
                    ('restart_item','Worn slot or unworn reference within a verified save pair','Compare restored_ref and same_block separately. A restored definition is not instance identity.'),
                    ('speech_window','Retained Linux mix and sound bank at fixed measured lags','Cosine similarity over 250 ms or remaining tail. Not a transcript or exact stop time.'),
                    ('evidence_site','Build, campaign, variant, stream, offset, tags','Selected static operands. Windows tags are structural candidates. No execution order implied.'),
                    ('ability_operand','Image or patch server, member-relative offset','Only Meteor 26 Linux lanes are interpreted here as base damage. Other effects are polymorphic.'),
                    ('combat_sequence','Combat art selector and motion marks','Effect operands are not universally damage.'),
                    ('projectile_sequence','Base attack sharing projectile weapon mode','Alternatives only. No fire, impact or playback claim.'),
                    ('speech_cue','Adjacent Text and PlaySound with the same literal key','Speech candidate, not transcript, speaker or observed playback.'),
                    ('audio_coverage','SND/SFX banks, loose tracks and Plus inventory','Zeros mean no decoded input here. Manifest files are not decoded clips.'),
                    ('spawn_drop','Same tree and type','Conditional quest registrations including removals; not a drop prediction.'),
                    ('world_state','Movement, region, trigger, variable and autosave instructions','Not evidence of persistence after reload.'),
                    ('win_tree','Windows StartCode/FunkCode/Vectoren, per member SHA-256','Patch payloads only; no assumed base install, execution or inherited assets.'),
                    ('win_npc','Windows opcode 1 and 40, vector offsets +64/+72','Static tag candidates, not playback or actor state.'),
                    ('win_ability','Windows image ID/name/element/mask rows','Structural table comparison, not native execution or proof of learnability.'),
                    ('win_label','Windows global.res with hash-identical item/overlay/descriptor inputs','Localized name by resource key; no Linux text fallback.'),
                    ('win_payload','Read-only archive member hashes','Prepatch is a sparse-looking payload, not an installed base game.'),
                    ('win_patch_coverage','PE entry, VOB marker and matching build stamp in client member','Protector build and date are not game versions. Protected clients remain unread; zero rows do not imply absence.'),
                    ('win_server_ability','Patch-local GameServer.exe, corresponding global.res','Server offsets and raw masks. Never authorize a client link from these rows.'),
                    ('win_patch_rune','Patch server TYPE_*_UPGRADE symbols and same-patch global.res numeric keys','Type name evidence, not an item descriptor or ability ID.'),
                    ('win_starting_ability','Patch AMH7 template section C7, 22-byte entries','Offsets relative to decoded section. Server join requires the same build and family.'),
                    ('build_inventory','Private build survey, media, patchseries and extracted images','Release is not image identity. NULL image means no primary client attributed.'),
                    ('plus_distribution','Sacred Plus, official edition','Official 1.8.2.6 patches and the 2023 Raven Rock distribution are distinct sources.'),
                    ('plus_comparison','SHA-256 of extracted members at normalized paths','Only overlapping identical files transfer; absent means absent at that path.'),
                    ('plus_ability','Byte-matched records against the official patch servers','Names from official patch resources. No attribution to the protected retail client or proof of behavior.'),
                    ('plus_type','One-based comparison slots relative to server dictionary','The type number and symbol are the official reference, not a replacement for mismatched bytes.'),
                    ('source_origin','build_source + source','Source roles and hashes. Package association records provenance, not replayed extraction.'),
                    ('build_symbol','Image-local 68-byte ID/name runs','Ordinal and byte offset in the named executable. Shared dictionary bytes do not imply shared behavior.'),
                    ('armalion_item','September ITM v1 or December MODE1/2048 ITM v2','Nonzero categories; offsets in the marked source, not Gold item IDs.'),
                    ('build_resource','Case-folded relative path then SHA-256','Only identical files support byte reuse. No transfer of native rules.'),
                    ('build_tree','All script bindings matched by source path and hash','Unqualified content views target the installed English Linux profile. No cross-build execution claim.'),
                    ('build_rule','Installed Linux vs linux1002 reference image','Selected matching spans only, not Windows, prototypes or other LGP variants.'),
                    ('item','item_raw via source+slot; pak/weapon.pak','Ordered overlay and descriptor inheritance; zero/unused slots retained.'),
                    ('equipment_descriptor','pak/weapon.pak','Parallel WPN descriptor and extra offsets, not owners.'),
                    ('armour_switch','bin/rust.bin','Wearer and mesh IDs; duplicate pairs retained.'),
                    ('equipment_pool','bin/wea.bin','Repeated weighted entries preserved.'),
                    ('item_set','bin/sets.bin','Membership, not bonus behavior.'),
                    ('modifier','bin/wpmod.bin','Modifier definitions, not rolled outcomes.'),
                    ('loot_pool','sacred','Ordered compiled candidates, not guaranteed drops.'),
                    ('spell','sacred + scripts/us/global.res','Name via name_key, not spell ID. Includes unused slots.'),
                    ('skill_target','sacred','Terminated lists for skills 20/25/28.'),
                    ('name_entry','sacred','Compiled symbols, not translated labels.'),
                    ('creature','pak/creature.pak','Templates, not individuals.'),
                    ('faction','sacred','Directed class default, not observed aggression.'),
                    ('asset','source + slot','Metadata only. Root validity is not animation binding.'),
                    ('motion_mark','pak/motions.pak','Last ordinal wins. Slot indices zero-based.'),
                    ('merchant','bin/[addon/]merc.bin','Authored service position, not stock.'),
                    ('opcode','sacred_orig','Separate compiler dictionary; aliases preserved.'),
                    ('event','binding.stream -> source','Whole stream framed; selected operands are tolerant static candidates, not execution.'),
                    ('quest','binding: vectoren','Tree-local quest and hook slots. Empty procedures preserved.'),
                    ('template_item','templates/heroNN.ptx C8','Uncompressed offsets. Saved worn slot references from C7, not post-load auto-equipment.'),
                    ('starting_item','templates/heroNN.ptx C8 via item type','Saved starting equipment by hero class and name. Worn slot is template state, not a post-load auto-equip.'),
                    ('template_art','templates/heroNN.ptx C7','Template art ID, levels and flags, not current live state.'),
                    ('spawn','binding: funkcode','FillSector tag 25 and MakeGroup tag 2 only. Hostility is not spawn probability.'),
                    ('portal_links','binding: vectoren, startcode and funkcode','Candidate trigger registrations and fallback symbols. No branch or reachability claim.'),
                    ('chest_loot','binding: vectoren and funkcode','FillChest callback operands, not rolled rewards.'),
                    ('world_object','world/static.pak','Raw isometric screen coordinates, not cells.'),
                    ('world_trigger','world/triggers.pak','Authored state, not runtime trigger history.'),
                    ('native_rule','sacred vs analysis/decomp/linux1002/sacred','Selected source owners byte-matched between builds. Addresses in decimal; no runtime claim.'),
                    ('model_animation','models*.pak mesh header +112+4*motion','Kind-65 ordinal, not mixed index. Zero absent. No geometric or name fallback.'),
                    ('hero_animation','hero body -> model_animation','One row per body and motion slot. Shared clips are not distinct playback events.'),
                    ('hero_quest','Canonical hero type -> native type symbol -> script tree variant','Declarations in class trees, not quest eligibility or completion. Network trees excluded.'),
                    ('action_animation','sacred 0x87938E0','Base controls by action row and weapon mode before runtime overrides.'),
                    ('npc_animation','CreateNPC type -> item_model -> model_animation','Authored slots, not proof the actor used every animation.'),
                    ('scripted_animation','opcode 91 -> same-tree handle','Candidate only. Handle collisions and unexecuted branches retained.'),
                    ('observed_animation','retained hero + identity-matched active actor state','Motion observed; clip lookup from header. Zero or absent slots remain unresolved.'),
                    ('item_hero','WPN row+132; 8349242 / 8352090','Static class gate before level, instance and slot conditions. Null means unresolved.'),
                    ('exclusive_equipment','item_hero by canonical hero class','Exactly one admitted class across all forms, not ownership or guaranteed wearable.'),
                    ('observed_equipment','retained hero_worn slot + reference','Recorded instances; template_item and static restrictions are separate.'),
                    ('hero_spell','sacred 8306C9C/83076AC','Learn bit shared by Vampiress forms. Not present knowledge or NPC casting authority.'),
                    ('spell_animation','sacred 82F42F4 -> 82FAAF0','Conditional control by caster and mount if target spell reaches selector. Hero learn bit independent.'),
                    ('combat_art_animation','sacred 8312C1C','Conditional control branch only. Default and separate ranged paths are not proven dispatch.'),
                    ('npc_motion_status','GRN model wrapper and pak/models.tmp','Count all 256 slots. Empty and matched is confirmed absence, not an idle animation.'),
                    ('model_texture','GRN __ObjectName -> texture*.pak','Object key + .TGA verified against filename; bytewise uppercase, last named entry.'),
                    ('texture_probe','asset-glue-20260921 captured manager, headers and buckets','Replayed hash table, not a witnessed render. Embedded byte count excludes the 12-byte image descriptor.'),
                    ('ride_rejected','8136B78 via 81846D0, UI 8566B76/85654FE','Body 8 cannot ride. Mounted spell default 197 is an invalid-command diagnostic, not a usable Dwarf clip.'),
                    ('draw_texture','GRN group -> material -> texture node','Zero-based local indices. form_mesh is not a drawable submesh index.'),
                    ('item_texture','item skin +8 vs model texture node','Nonzero direct skin overrides by-name resolution; no fallback or full asset payload.'),
                    ('texture_usage','model_texture and item_texture','Reverse index of defaults and item overrides; do not combine them for a single draw.'),
                    ('armour_variant','bin/rust.bin','All ordered numeric candidates; translation is not canUse or ownership.'),
                    ('dialogue','StartCode opcode40: 80-byte body, procedure at +68','Tree-local definition candidates before conditional execution. Not a current binding.'),
                    ('dialogue_registry','824B442 and 826DA00 opcode 40','One-based initial registration order. Preserve duplicate entries; first same-tree name wins. Not restored save state.'),
                    ('npc_dialogue','8283856 tag 9 -> 825D466 via 8605928','Lookup -1 skips the positive-index binding. No cross-tree fallback. Later changes are separate.'),
                    ('npc_dialogue_change','8294750 and 82B17DC tag 9 -> 825D466','First registered name in the initial tree; no prediction of later actor state.'),
                    ('quest_transition','Script 15/20/21/54/117 -> local quest','Exit and loss can use owner context. Edges do not prove prerequisites or reachability.'),
                    ('procedure_edge','Script calls, button choices and timers','One row per possible name resolution. No implied call stack.'),
                    ('quest_condition','Script IF/ELSEIF operand candidates','Partial conditions and dynamic variable scope are not evaluated.'),
                    ('quest_reward','Script 17/18','Signed XP or gold operand. Negative amounts are not rewards.'),
                    ('quest_objective','Script 63/64','Position, coordinates, handle or clear. Keep implicit quest context separate.'),
                    ('npc_loadout','CreateNPC tag2 main and off-hand','Declaration, not equipped state. A held prop need not be wearable.'),
                    ('rune_spell','81598C2 -> 8306C6A slots 1..94 and 830740E slots 1..70','81ADA76 cannot learn a missing ability. 8588304 unfiltered pool accepts nonzero descriptors; class_pool requires at least one eligible hero.'),
                    ('retail_miss','Initial dialogue, nonzero rune and literal audio misses only','Conditional lookup outcomes, not witnessed calls. Numeric sentinels are not foreign keys.'),
                    ('hero_start','Installed hero templates C7 section','Saved level, XP, attributes, gold and skill ranks. Not new-game runtime state.'),
                    ('inventory_appearance','WPN +0..29, inline value +136','Native model pose and footprint, not a pre-rendered icon or current quote.'),
                    ('spawn_level','SpawnValues and bin/balance.bin OffLevel/LevelKap','Difficulty 0 means fallback index 5. All alternative bands retained; not rolled levels.'),
                    ('enemy_drop','Opcode137 via 82CEA1E/82D0146','Ordered selector mutations. Zero removes an existing matching row. Conditions and RNG remain runtime-owned.'),
                    ('shop_candidate','8593D48, 81599CA, 85902BA','Weighted tab category members only, not a given merchant inventory or final price.'),
                    ('loot_weight','balance.bin collections 1..5','Positive ranges, quality weights, rarity and unique thresholds, not probabilities of individual drops.'),
                    ('sound','sacred 879AC80 + sound.pak + mp3','ID is not row ordinal. Repeated IDs, missing assets and streams retained.'),
                    ('script_audio','82C217C/82C9232/82C9594 -> 84C5DDC slots 0..6868','Exact case-insensitive key after native prefix handling. Zero bypasses dispatch. Tag 22 uses the text buffer, not a proven literal.'),
                    ('item_sound','Normalized ITM +36 -> SPF slots','All 8 variant occurrences per slot, zero denotes silence.'),
                    ('creature_sound','84D847E at Linux1002 00036.c:12483-14146 -> SPF','Body cases on profile path only; zero indicates no bank, alternatives conditional. Does not imply a voice played.'),
                    ('hero_footstep','84E3D4E on-foot local hero surface branch','Motion marks and surface select possible footsteps. No transformed or mounted substitution.'),
                    ('quest_dependency','IF/ELSEIF numeric quest bit references','Candidate state tests, not unconditional prerequisites.'),
                    ('quest_drop_pickup','Same tree, quest and type only','Static candidates including cleanup; no execution order inferred.'),
                    ('door_control','CreateObj category 10 and same-tree SetObjState handle','Named candidates only. NON_UNIQUE not matched, no unlock inferred.'),
                    ('trigger_interior','TRG -> static -> marker -> region ordinal','Interior geometry is not proof of an associated script unlock.'),
                    ('pricing_inputs','WPN descriptor and balance GoldXLev/GoldX2Lev','Not an actual price. Quotes depend on rolled sockets, region, trading, level, charisma and transaction direction.'),
                    ('animation_audio','84CAF66 ordinary swing profile slot 5','Mode-conditioned base selector, not actual playback, contact or impact timing.'),
                    ('spell_ui','sacred native zero-based gfx at 880DC60','Stored UV endpoints. Invalid icon references are not replaced.'),
                    ('spell_visual','82FB128 compiled direct effect creation cases','Selected direct call sites, not every indirect effect or proof of rendering.'),
                    ('model_bone','GRN FormBoneChannels -> TransformChannel -> DataExtension','Sockets are named bones, not automatic equipment admission.'),
                    ('world_sector','world/sectors.keyx and sectors.wldx','Native sector identity and stored environment. Interior ordinals include markers.'),
                    ('static_head','WLD decompressed grid +4, OBJ +31','Cell chain heads. Do not treat isometric sprite origins as cell coordinates.'),
                    ('trigger_static','world/triggers.pak +6 -> static.pak slot','Physical trigger back-link only; name similarity does not establish a door unlock.'),
                    ('interaction','Script declarations and patch points','Potential interactions; not execution or lifetime proof.'),
                    ('terrain_texture','ISO +32 and WLD tile counts','Orientation and cell frequency, not per-cell geometry.'),
                    ('observation','source: retained native run/state','Only the named captured frames. No general reachability or source admission.')]:
                insert(db,'provenance',table,origin,note)
            db.executescript('''
                CREATE INDEX event_op ON event(opcode);
                CREATE INDEX static_sector ON world_object(sector_id,region_ordinal);
                CREATE INDEX static_parent ON world_object(parent_id) WHERE parent_id<>0;
                CREATE INDEX static_trigger ON world_object(trigger_id) WHERE trigger_id<>0;
                CREATE INDEX sector_region ON world_sector(region);
                CREATE INDEX item_profile ON item_media(profile);
                CREATE INDEX item_rune ON item(rune_descriptor) WHERE category=28;
                CREATE INDEX position_key ON position(stream,label,offset);
                CREATE INDEX vector_span ON procedure(tree,start,length);
                CREATE INDEX vector_name ON procedure(tree,name);
                CREATE INDEX actor_type ON placement(type,opcode);
                CREATE INDEX spawn_type ON spawn(type);
                CREATE INDEX marks ON motion_mark(ordinal,slot);
                CREATE INDEX static_type ON world_object(type);
                CREATE INDEX binding_stream ON binding(stream);
                CREATE INDEX item_name ON item(name COLLATE NOCASE);
                CREATE INDEX creature_type ON creature(type);
                CREATE INDEX asset_name ON asset(name COLLATE NOCASE);
                CREATE INDEX loot_position ON loot_operand(stream,offset);
                CREATE INDEX action_source ON observation(family,type);
                CREATE INDEX triggers_named ON trigger_site(stream,name);
                CREATE INDEX registration_named ON registration(stream,name);
                CREATE INDEX placement_callback ON placement(callback,stream);
                ANALYZE;
            ''')
            require(not db.execute('select 1 from coverage where framed_bytes<>bytes limit 1').fetchone(),'unframed campaign')
            require(not db.execute('select 1 from spawn where type not in (select type from creatures) limit 1').fetchone(),
                    'spawn operand does not resolve to a creature')
            require(not db.execute('select 1 from quest_hook where vector>0 and procedure_name is null limit 1').fetchone(),
                    'unresolved quest hook')
            require(not db.execute('select 1 from model_animation where root_ok is not 1 limit 1').fetchone(),
                    'unresolved model animation pointer')
            require(not db.execute('select 1 from item_texture where binding=? and texture_name is null limit 1',
                                   ('item override',)).fetchone(),'unresolved explicit texture override')
            require(db.execute('SELECT count(*),count(distinct slot) FROM refusal_voice').fetchone()==(77,66),
                    'unresolved quest refusal branches')
            links.validate(db)
            require(db.execute('pragma integrity_check').fetchall()==[('ok',)],'invalid SQLite index')
            sources.stable()
        finally:
            db.close()
            sources.close()
        stage.chmod(0o600)
        subprocess.run(['/usr/bin/mv','--no-copy','--update=none-fail','-T',str(stage),str(out)],check=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    build(BASE/'install',args.output.absolute())
    print(args.output)
