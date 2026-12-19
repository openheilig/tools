"""Typed retail relationships. Keep file-relative instructions separate from their tree-local owners."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import struct
import zlib

import artcoeffs
import globalres
import grn_bonenames as grn
import pak


def require(ok,message):
    if not ok: raise ValueError(message)


def label(raw):
    return raw.split(b'\0',1)[0].decode('latin1')


def signed(v):
    return v-(1<<32) if v>=1<<31 else v


def coords(value):
    if isinstance(value,str):return (value,None,None,None)
    if value is None:return (None,)*4
    return (None,*struct.unpack('<iii',value.to_bytes(12,'little')))


OPS={2,3,7,15,17,18,20,21,22,26,35,36,40,48,49,50,53,54,56,57,58,59,60,63,64,67,68,69,71,72,75,76,86,87,94,95,96,97,99,104,107,114,117,127,128,132,136,137,140}
COMPARE={72:'equals',73:'bit_set',74:'bit_clear',109:'greater',110:'less'}


def instruction(db,stream,offset,op,raw,values,tags,ok):
    if op==40:
        require(len(raw)==84,'dialogue definition must have an 80-byte body')
        ident,name,vector,state,extra=struct.unpack_from('<i64siii',raw,4)
        db.execute('INSERT INTO dialog_record VALUES(?,?,?,?,?,?,?)',
                   (stream,offset,ident,label(name),vector,state,extra))
        return
    key=stream,offset
    args=list(zip(tags,values))
    # The source parser is tolerant. Unknown forms stay indexed but cannot
    # produce a typed target or a positive reward by accident.
    number=other=x=y=name=target=resource=None
    shape='candidate'
    if not ok: shape='undecoded'
    elif op in (15,20,21,54,57,86,87,117) and tags==(11,): number=signed(values[0])
    elif op in (15,54) and not tags and len(raw)==4: shape='implicit'
    elif op in (17,18) and tags in ((11,),(1,11)):
        number=signed(values[-1]);name=values[0] if tags[0]==1 else None
    elif op==53 and tags in ((11,11,1),(11,11)):
        number,other=map(signed,values[:2]);resource=values[2] if len(values)>2 else None
    elif op==63 and tags in ((11,11),(11,11,11)):
        x,y=map(signed,values[:2]);number=signed(values[2]) if len(values)>2 else None
    elif op in (63,64) and tags in ((1,11),(1,)):
        name=values[0];number=signed(values[1]) if len(values)>1 else None
    elif op==63 and tags==(1,1):
        name,target=values
        shape='variable target'
    elif op==22 and tags==(1,1):
        name,target=values
        shape='two names'
    elif op==36 and tags==(1,11):
        name=values[0];number=signed(values[1])
    elif op==7 and tags==(2,2):
        shape='no explicit handle'
        db.executemany('INSERT INTO equip_request VALUES(?,?,?,?)',((*key,i,v) for i,v in enumerate(values)))
    elif op in (22,95,128) and tags==(1,): name=values[0]
    elif op==56 and tags in ((11,56,1),(11,11,1)):
        number,other=map(signed,values[:2]);name=values[2]
    elif op==60 and tags==(1,1): resource,name=values
    elif op==26 and tags in ((30,),(124,30)): resource=values[-1]
    elif op==104 and tags in ((1,),(1,1),(22,)):
        name=values[0];target=values[1] if len(values)>1 else None
        if tags==(22,): shape='text buffer'
    elif op==127 and tags==(1,11): name=values[0];number=signed(values[1])
    elif op==132 and tags in ((11,1),(11,)):
        number=signed(values[0]);resource=values[1] if len(values)>1 else None
    elif op==7 and len(tags)>1 and tags[0]==1 and all(t==2 for t in tags[1:]):
        name=values[0]
        db.executemany('INSERT INTO equip_request VALUES(?,?,?,?)',((*key,i,v) for i,v in enumerate(values[1:])))
    elif op==114 and tags==(11,2): number,other=values
    elif op==137 and tags==(2,11,2):
        number,other=values[0],values[2];x=signed(values[1])
    elif op==136 and tags in ((2,11,65),(2,11,5)):
        number,other,name=values
    elif op in (58,66):
        i=0
        while i<len(args):
            tag,v=args[i];operand=None
            if tag in COMPARE and i+1<len(args) and tags[i+1]==tag and isinstance(v,int) and isinstance(values[i+1],str):
                kind=COMPARE[tag];operand=signed(v);v=values[i+1];i+=1
            elif tag in (71,82,64,145,160):
                kind={71:'nonzero',82:'hero_type',64:'follows',145:'multiplayer',160:'singleplayer'}[tag]
            else:
                shape='partial predicate';i+=1;continue
            db.execute('INSERT INTO predicate VALUES(?,?,?,?,?,?)',(*key,i,kind,v,operand));i+=1
    elif op in (67,68,69,75,76,86) and tags in ((1,11),(1,),(1,1)):
        name=values[0]
        if tags==(1,11):number=signed(values[1])
        if tags==(1,1):target=values[1]
    elif op in (2,3,48,49,50,71,72,94):
        name=next((v for t,v in args if t in (1,30)),None)
        if op in (2,3,49):
            for i,(tag,v) in enumerate(args):
                if isinstance(v,int) and v>0xffffffff: v=json.dumps(coords(v)[1:])
                db.execute('INSERT INTO script_parameter VALUES(?,?,?,?,?)',(*key,i,tag,v))
        target=next((v for t,v in args if t in (9,65)),None)
        for i,(tag,v) in enumerate(args):
            if tag in (4,12,13,42):
                db.execute('INSERT INTO interaction_point VALUES(?,?,?,?,?,?,?,?)',(*key,i,tag,*coords(v)))
    elif op in (35,96,97,99,107,140):
        # Multi-operand layouts: only numeric metadata and identifiers, in order.
        for i,(tag,v) in enumerate(args):
            if isinstance(v,int) and v>0xffffffff: v=json.dumps(coords(v)[1:])
            db.execute('INSERT INTO script_parameter VALUES(?,?,?,?,?)',(*key,i,tag,v))
    elif op==59 and not tags: pass
    else: shape='unclassified'
    db.execute('INSERT INTO script_edge VALUES(?,?,?,?,?,?,?,?,?,?,?)',
               (*key,op,shape,name,target,resource,number,other,x,y))


def bones(db,model,buf,sec,nodes,extensions,base):
    skeleton=grn.bone_nodes(buf,sec,nodes)
    if not skeleton:return
    refs,_,_=grn.transform_channel_refs(buf,sec,nodes)
    channels,_=grn.form_bone_channel_raw(buf,sec,nodes,len(skeleton))
    for i,bone in enumerate(skeleton):
        channel=channels[i] if i<len(channels) else None
        ext=refs[channel-1] if channel and channel<=len(refs) else None
        name=extensions[ext-1]['props'].get('__ObjectName') if ext and ext<=len(extensions) else None
        db.execute('INSERT INTO model_bone VALUES(?,?,?,?,?,?,?)',
                   (model,i,bone['parent_effective'],name,channel,ext,base+sec+nodes[bone['index']]['rel']))


def hero(db,source,typ,body):
    db.execute('INSERT INTO hero_start VALUES(?,?,?,?,?,?)',
               (source,typ,struct.unpack_from('<H',body,0x42b)[0],struct.unpack_from('<I',body,0x41b)[0],
                struct.unpack_from('<I',body,0x3e1)[0],json.dumps(struct.unpack_from('<6H',body,0x41f))))
    for i in range(8):
        if body[0x3f9+i]:
            db.execute('INSERT INTO hero_skill VALUES(?,?,?,?,?)',(source,typ,i,body[0x3f9+i],body[0x401+i]))


def item_metadata(db,typ,row,delta):
    mini,book,profile,fx=tuple(struct.unpack_from('<I',row,i)[0] for i in (4,28,36,102))
    enabled=bool(row[2]&0x10 and row[110])
    db.execute('INSERT INTO item_media VALUES(?,?,?,?,?,?)',
               (typ,mini,profile,book if row[46]==15 and book else None,row[110] if enabled else None,fx+delta if enabled else None))


def book_text(db,slots):
    # book_key indexes global.res positionally (title at book_key, body at +1),
    # NOT through the decimal-name hash by_id uses. Overlapping books share slots.
    seen=set()
    for book_key, in db.execute('SELECT DISTINCT book_key FROM item_media WHERE book_key IS NOT NULL'):
        for slot in (book_key,book_key+1):
            if slot in seen or slot>=len(slots):continue
            seen.add(slot)
            db.execute('INSERT INTO book_text VALUES(?,?)',(slot,slots[slot]))


def inventory(db,inputs):
    data=inputs.read('pak/weapon.pak')
    defaults={5:(1,3),6:(2,3),13:(2,3),16:(1,2),17:(2,2),18:(2,2),19:(2,1),21:(2,2),22:(2,2),23:(2,2),24:(2,1)}
    for typ,cat,off in db.execute('SELECT i.type,i.category,d.offset FROM inventory_definition i LEFT JOIN equipment_descriptor d ON d.slot=i.weapon_row'):
        w,h=defaults.get(cat,(1,1)); origin='category'
        pose=(None,)*8;value=None
        if cat==5 and typ in (1715,1716,1717,1736,1763,1766):h=4;origin='long type'
        if off is not None:
            pose=struct.unpack_from('<5fbb2xf',data,off)
            if data[off+28] and data[off+29]:w,h=data[off+28:off+30];origin='descriptor'
            value=struct.unpack_from('<I',data,off+136)[0]
        if typ==4007:w,h,origin=2,2,'special type'
        db.execute('INSERT INTO item_display VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(typ,w,h,origin,value,*pose))


def balance(db,inputs):
    data=inputs.read('bin/balance.bin')
    def count(pos):return struct.unpack_from('<I',data,pos)[0]
    require(count(0)>=2472,'short balance block')
    for i in range(6):
        db.execute('INSERT INTO level_adjustment VALUES(?,?,?,?)',
                   (i,(i+1 if i<4 else (0 if i==5 else None)),count(1932+4*i),count(2448+4*i)))
    for key,off in [('GoldXLev',2300),('GoldX2Lev',2304),('SpellFakBoss',4628),('SpellFakChamp',4632)]:
        db.execute('INSERT INTO balance_scalar VALUES(?,?,?)',(key,off,struct.unpack_from('<f',data,off)[0]))
    pos=4+count(0)
    for collection,stride in enumerate((0,12,8,8,32,16)):
        if not collection:continue
        n=count(pos);pos+=4
        require(n<=(len(data)-pos)//8,'balance collection count')
        for i in range(n):
            key=signed(count(pos))
            if collection==1:
                length=count(pos+4);pos+=8
                require(length<=(len(data)-pos)//stride,'positive range extent')
                for j in range(length):
                    db.execute('INSERT INTO positive_range VALUES(?,?,?,?,?,?)',(key,j,pos,*struct.unpack_from('<3i',data,pos)))
                    pos+=stride
            else:
                require(pos+stride<=len(data),'balance row extent')
                if collection in (2,3):
                    db.execute('INSERT INTO loot_weight VALUES(?,?,?,?,?)',('quality' if collection==2 else 'rarity',i,pos,key,signed(count(pos+4))))
                if collection==5:
                    db.execute('INSERT INTO unique_threshold VALUES(?,?,?,?,?,?)',(i,pos,key,*struct.unpack_from('<3f',data,pos+4)))
                pos+=stride
    # Other balance collections are outside the five relationships indexed here.
    binary=inputs.read('sacred')
    at=artcoeffs._vaddr_to_off(binary,0x86e08a0)
    weights={}
    for i in range(19):
        offset=at+8*i
        kind,weight=struct.unpack_from('<II',binary,offset)
        weights[kind]=(weight,offset)
    # 8593D48: duplicated categories occupy distinct ranges of the same roll.
    for tab,entries in enumerate(((5,),(6,13,17,19,21,25,23,18,22,24,29,33),(8,16,28,20,9,9,9,8,30))):
        for i,kind in enumerate(entries):
            db.execute('INSERT INTO shop_category VALUES(?,?,?,?,?)',(tab,i,kind,*weights[kind]))
    at=artcoeffs._vaddr_to_off(binary,0x87930c8)
    for i in range(4):
        db.execute('INSERT INTO currency VALUES(?,?,?)',(i,at+4*i,struct.unpack_from('<I',binary,at+4*i)[0]))


def voice_cases(db,inputs):
    # Numeric operands from the original, hash-pinned Linux1002 body switch.
    # This is the profile path (a5 == 0), not the separate direct-sample path.
    path=Path(__file__).resolve().parents[4]/'analysis/decomp/linux1002/chunks/00036.c'
    source,_,digest=inputs.register(path)
    require(digest=='fd8f743f2d83b4b1572a8d8f4557c6608a8589e59719ee6a3a643495f3774d2b','changed voice export')
    # 084EA202 switches on the stored body, then rand()%11. Zero takes the else branch.
    bodies=[]
    roll=0
    with path.open('rb') as f:
        for index,line in enumerate(f,1):
            if index<18856:continue
            if index>19488:break
            outer=re.fullmatch(rb'      case ([0-9]+):\n',line)
            inner=re.fullmatch(rb'            case ([0-9A-Fx]+):\n',line)
            if outer:
                bodies.append(int(outer[1]))
            elif inner:
                roll=int(inner[1],0)
            elif match:=re.search(rb'"SOUND_FX_(REJECTNQ[A-Z]+[0-9]+)"',line):
                stem=match[1].decode('ascii')
                require(bodies and int(stem[-2:])==roll+1,'refusal selector mismatch')
                db.executemany('INSERT INTO refusal_case VALUES(?,?,?,?,?)',((body,roll,source,index,stem) for body in bodies))
                if not roll:bodies=[]
                roll=0
        f.seek(331790)
        span=f.read(130464)
    require(hashlib.sha256(span).hexdigest()=='557326b64a54ae1317d712d05452ecff6539b52e258808aa05a5fd8bcc7bca89',
            'changed 84D847E reference export')
    lines=span.decode().splitlines()
    require(lines[12483-9543].strip()=='switch ( a2 )','missing voice switch')
    bodies=[]
    preceding_case=False
    for index in range(12485,14147):
        line=lines[index-9543]
        case=re.fullmatch(r'      case (\d+):',line)
        if case:
            if not preceding_case: bodies=[]
            bodies.append(int(case[1]))
        preceding_case=bool(case)
        match=re.fullmatch(r'\s+LOWORD\(v174\) = (rand\(\) % 2 \+ )?(\d+);',line)
        if match:
            first=int(match[2])
            for body in bodies:
                for profile in range(first,first+1+bool(match[1])):
                    db.execute('INSERT INTO voice_case VALUES(?,?,?,?)',(body,profile,source,index))
    for surface,slot in enumerate((1,6,3,1,1,4,5,5,5,2,2,5,6,5,7,6)):
        db.execute('INSERT INTO footstep_surface VALUES(?,?)',(surface*16,slot))


def media(db,inputs,resources):
    binary=inputs.read('sacred')
    for skill in range(1,34):
        db.execute('INSERT INTO skill VALUES(?,?,?)',(skill,9399+skill,globalres.by_id(9399+skill,resources)))
    at=artcoeffs._vaddr_to_off(binary,0x879ac80)
    for i in range(6869):
        off=at+68*i
        ident,raw=struct.unpack_from('<I64s',binary,off)
        name=label(raw)
        require(name.startswith('SOUND_FX_'),'unexpected sound namespace')
        db.execute('INSERT INTO sound_symbol VALUES(?,?,?,?)',(i,off,ident,name[9:]))
    at+=6869*68+12
    for i in range(48):
        slot,raw=struct.unpack_from('<I64s',binary,at+68*i)
        require(slot==i%8,'audio slot enum drift')
        family=('creature','weapon','surface','object','music','generic')[i//8]
        db.execute('INSERT INTO sound_slot VALUES(?,?,?,?)',(family,slot,label(raw),at+68*i))
    path=inputs.root/'pak/sound.pak'
    inputs.register(path)
    magic,version,n,_,_=pak.probe(path)
    require((magic,version)==('SND',1),'sound archive header')
    with path.open('rb') as f:
        size=path.stat().st_size
        for i,(kind,off,length) in enumerate(pak.blob_index(path,n)):
            if not off and not length:continue
            require(256+12*n<=off<=size-length and length>=4,'sound span')
            f.seek(off)
            codec=f.read(4)
            require(codec=={32:b'RIFF',33:b'OggS'}.get(kind),'sound codec mismatch')
            db.execute('INSERT INTO sound_asset VALUES(?,?,?,?)',(i,off,length,codec.decode()))
    for path in sorted((inputs.root/'mp3').glob('*.ogg')):
        ident,_,_=inputs.register(path)
        with path.open('rb') as f:require(f.read(4)==b'OggS','non-Ogg stream')
        db.execute('INSERT INTO music_file VALUES(?,?)',(ident,path.stem))
    path=inputs.root/'pak/sndprofiles.pak'
    profiles=inputs.read('pak/sndprofiles.pak')
    magic,version,n,_,_=pak.probe(path)
    require((magic,version)==('SPF',1),'profile header')
    for i,(_,off,length) in enumerate(pak.blob_index(path,n)):
        require(length==184 and 256+n*12<=off<=len(profiles)-184,'profile extent')
        name,present=struct.unpack_from('<32sI',profiles,off)
        if not present:continue
        require(present==1,'profile presence')
        db.execute('INSERT INTO sound_profile VALUES(?,?,?)',(i,off,label(name)))
        db.executemany('INSERT INTO sound_variant VALUES(?,?,?,?,?)',
                       ((i,j//8,j%8,off+56+2*j,sound) for j,sound in enumerate(struct.unpack_from('<64H',profiles,off+56))))
    voice_cases(db,inputs)
    # Native IDs are zero-based. The first 8 bytes precede the sheet name.
    at=artcoeffs._vaddr_to_off(binary,0x880dc60)
    for i in range(1887):
        off=at+84*i
        ident,flags,sheet=struct.unpack_from('<II32s',binary,off)
        # 8501A40 uses array position even when a portrait's stored ID repeats.
        db.execute('INSERT INTO ui_element VALUES(?,?,?,?,?,?,?,?,?)',(i,ident,off,flags,label(sheet).upper(),*struct.unpack_from('<4f',binary,off+44)))


def inflate_sector(payload,size):
    require(131104<=size<=4<<20,'unexpected sector size')
    inflater=zlib.decompressobj()
    result=inflater.decompress(payload,size+1)
    require(inflater.eof and len(result)==size and not inflater.unused_data,'incomplete or overlong sector')
    return result


def geography(db,inputs):
    keys=inputs.read('world/sectors.keyx')
    path=inputs.root/'world/sectors.wldx'
    inputs.register(path)
    count=struct.unpack_from('<I',keys,4)[0]
    require(keys[:4]==b'WLK\x05' and len(keys)==256+768*count,'sector index shape')
    with path.open('rb') as f:
        require(f.read(8)==b'WLD\x05'+keys[4:8],'world header mismatch')
        for i in range(count):
            k=256+i*768
            coord,sector=struct.unpack_from('<II',keys,k+32)
            gx,gy=coord%100,coord//100
            off,length=struct.unpack_from('<II',keys,k+236)
            size=struct.unpack_from('<I',keys,k+264)[0]
            music,ambient=struct.unpack_from('<II',keys,k+728)
            require(coord<10000 and 0<length<=4<<20,'invalid sector extent')
            f.seek(off)
            data=inflate_sector(f.read(length),size)
            db.execute('INSERT INTO world_sector VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (sector,gx,gy,k,off,length,size,keys[k+704],keys[k+472],music,ambient,keys[k+736],keys[k+737]))
            # Keep sparse relationships, never a 25-million-row copy of the world grid.
            heads=[];tiles=Counter()
            for j,(tile,head) in enumerate(struct.iter_unpack('<II24x',memoryview(data)[32:131104])):
                if head:heads.append((sector,j,gx*64+j%64,gy*64+j//64,head))
                tiles[tile]+=1
            db.executemany('INSERT INTO static_head VALUES(?,?,?,?,?)',heads)
            db.executemany('INSERT INTO sector_tile VALUES(?,?,?)',((sector,t,n) for t,n in tiles.items()))
            pos=131104
            while pos+36<=size:
                x,y,w,h,kind,start,n=struct.unpack_from('<IIHHIII',data,pos)
                if kind!=6:break
                ordinal=(pos-131104)//36
                require(n==w*h*32 and start+n<=size,'invalid interior extent')
                db.execute('INSERT INTO interior VALUES(?,?,?,?,?,?,?,?,?)',(sector,ordinal,pos,x,y,w,h,start,n))
                if n:
                    db.executemany('INSERT INTO interior_entry VALUES(?,?,?,?,?,?)',
                        ((sector,ordinal,x+j%w,y+j//w,v&15,data[start+32*j+30])
                         for j,v in enumerate(data[start+31:start+n:32]) if v&15 in (9,10)))
                pos+=36
    for stem,magic in [('tiles','ISO'),('mixed','MIX')]:
        path=inputs.root/f'pak/{stem}.pak'
        data=inputs.read(f'pak/{stem}.pak')
        kind,_,count,_,_=pak.probe(path)
        require(kind==magic,'unexpected atlas family')
        for i,(_,off,length) in enumerate(pak.blob_index(path,count)):
            require(256+count*12<=off<=len(data)-length,'atlas extent')
            if stem=='tiles':
                require(length==64,'tile stride')
                db.execute('INSERT INTO terrain_tile VALUES(?,?,?,?)',(i,off,*struct.unpack_from('<II',data,off+32)))
            else:
                if i==0:continue  # Null sprite is a sentinel, not a MIX header.
                n,w,h=struct.unpack_from('<IHH',data,off)
                require(length==16+n*64,'MIX tile count')
                db.execute('INSERT INTO sprite VALUES(?,?,?,?,?)',(i,off,w,h,n))
                for j in range(n):
                    start=off+16+j*64
                    db.execute('INSERT INTO sprite_piece VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                               (i,j,start,*struct.unpack_from('<I2H2h4x4f',data,start+32)))


def effects(db):
    # Direct, literal creation calls in Linux1002 82FB128 (00019.c).
    # Retain site ordinals even when the effect repeats; no inferred fallthrough.
    calls=[
        (1,775,6840),(1,774,6877),(2,769,6934),(3,777,6987),(4,783,7042),
        (5,778,7169),(6,782,7223),(7,784,7263),(8,798,7307),(13,798,7307),
        (11,790,7354),(12,792,7422),(15,804,7475),(16,805,7544),(17,814,7621),
        (18,816,7666),(19,806,7715),(20,817,7753),(21,818,7790),(22,819,7828),
        (23,820,7879),(24,821,7935),(25,822,7992),(26,823,8057),(27,825,8100),
        (28,826,8155),(29,831,8271),(30,834,8321),(31,835,8358),(32,836,8396),
        (34,839,8567),(35,840,8641),(36,845,8763),(37,846,8807),(37,846,8838),
        (38,847,8930),(39,848,9021),(40,849,9119),(41,850,9214),(41,779,9262),
        (42,851,9311),(43,924,9387),(49,909,9482),(50,910,9547),(50,878,9590),
        (52,922,9700),(53,867,9753),(55,1155,9789),(56,1154,9827),(57,1152,9861),
        (58,1021,9905),(59,1022,9949),(60,1005,10002),(61,1004,10053),(63,1173,10109),
        (63,1173,10140),(64,1015,10190),(65,1013,10236),(66,1011,10311),(67,1012,10414),
        (69,1163,10474),(69,1163,10537),(70,1164,10609),(71,1166,10725),(72,1167,10772)]
    db.executemany("INSERT INTO spell_effect VALUES(?,?,?,'spell_effect')",calls)
    for effect,kind,owner,resources in [
            (774,'texture','teleport_shared',['PARTICLE_SPARK02.TGA']),
            (775,'texture','teleport_shared',['PARTICLE_SPARK02.TGA']),
            (823,'model','meteor_create',['GIBS01.GRN']),
            (823,'texture','meteor_create',['PARTICLE_SMOKE04.TGA','C_LAVA00.TGA','FX_KRATER01.TGA','FX_KRATER02.TGA']),
            (823,'sound','meteor_tick',[2024,2025]),
            (1172,'texture','pistol_effect',[f'PARTICLE_GUNFIRE0{i}.TGA' for i in range(1,5)]),
            (1172,'sound','pistol_sound',[2127])]:
        db.executemany('INSERT INTO effect_resource VALUES(?,?,?,?)',((effect,kind,r,owner) for r in resources))
    db.executemany('INSERT INTO projectile_rule VALUES(?,?,?,?,?,?)',[
        ('ordinary bow example',7,3070,7902,None,'ranged_control'),
        ('ranged payload 63',7,3079,None,None,'ranged_control'),
        ('ranged payload 63',12,3079,None,None,'ranged_control'),
        ('pistol flash',13,None,1856,1172,'pistol_effect')])
    db.executemany('INSERT INTO swing_profile VALUES(?,?)',enumerate((503,500,500,509,505,503,504,0,500,506,506)))


def validate(db):
    for sql,message in [
            ('SELECT 1 FROM dialogue WHERE procedure_name IS NULL','invalid dialogue vector'),
            ('SELECT 1 FROM event_sites WHERE opcode=40 AND file<>\'startcode\'','dialogue registry requires runtime additions'),
            ('SELECT 1 FROM npc_dialogue WHERE lookup_result IS NULL','incomplete initial dialogue registry'),
            ('SELECT 1 FROM script_audio WHERE lookup_key IS NULL','unexpected audio operand'),
            ('SELECT 1 FROM sound_asset a WHERE NOT EXISTS(SELECT 1 FROM sound_symbol s WHERE s.sound_id=a.sound_id)','sound slot has no retail symbol'),
            ('SELECT 1 FROM spell_effect f LEFT JOIN item i ON i.type=f.effect_type WHERE i.category IS NOT 12','invalid effect definition'),
            ('SELECT 1 FROM trigger_static WHERE type IS NULL OR reverse_trigger<>trigger_id','world trigger lost its placement'),
            ('SELECT 1 FROM voice_case v LEFT JOIN sound_profile p USING(profile) WHERE v.profile>0 AND p.name IS NULL','unresolved voice profile'),
            ('SELECT 1 FROM sound_variant v WHERE v.sound_id>0 AND NOT EXISTS(SELECT 1 FROM sound_symbol s WHERE v.sound_id=s.sound_id)','unknown profile sound'),
            ('SELECT 1 FROM spell_ui WHERE sheet IS NULL','missing native spell UI element'),
            ('SELECT 1 FROM terrain_texture WHERE name IS NULL','unresolved terrain tile'),
            ('SELECT 1 FROM sector_tile GROUP BY sector HAVING sum(cells)<>4096','incomplete sector coverage'),
            ('SELECT 1 FROM static_head h LEFT JOIN world_object o ON h.head=o.slot WHERE o.slot IS NULL','missing static chain head')]:
        require(db.execute(sql+' LIMIT 1').fetchone() is None,message)
