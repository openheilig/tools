"""Read Windows media as data. Never execute an installer or import Linux relationships."""
from collections import defaultdict
import hashlib
from pathlib import Path
import re
import struct
import subprocess
import tempfile

import globalres
import retail_evidence
from retail_media_evidence import text_index
from retail_builds import GOLD, RU, require
from startcode import parse

TOOL = 'load-opt/russian-retail/tool/usr/bin/innoextract'
MEMBER = re.compile(r'(?:app/|code\$Ziel\$)bin/(addon/)?([^/]+)/(startcode|funkcode|vectoren)\.bin$',re.I)
PATCH_DATA = re.compile(r'(?:app/|code\$ziel[/\$])(?:gameserver\.exe|scripts/us/global\.res|templates/hero0[0-5]\.ptx)$',re.I)


def name(raw):
    return raw.split(b'\0',1)[0].decode('latin1')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def decode(db, stream, kind, data):
    if kind=='vectoren':
        count, = struct.unpack_from('<I',data)
        require(0<count<=(len(data)-4)//84,'Windows procedure extent')
        for i in range(count):
            label,start,length,quest = struct.unpack_from('<64siii',data,4+84*i)
            if length:
                require(start>=0 and length>0,'negative procedure span')
                db.execute('INSERT INTO win_vector VALUES(?,?,?,?,?,?)',(stream,i,name(label),start,length,quest))
        return
    pos=0
    while pos<len(data):
        op,n=struct.unpack_from('<HH',data,pos)
        require(4<=n<=len(data)-pos,'Windows instruction framing')
        if op==40:
            require(n==84,'unexpected Windows dialogue size')
            label,vector=struct.unpack_from('<64si',data,pos+8)
            db.execute('INSERT INTO win_dialog VALUES(?,?,?,?)',(stream,pos,name(label),vector))
        elif op in retail_evidence.OPS or op in (1,8,17,18):
            _,_,_,vals,ok,tags=next(parse(data[pos:pos+n],with_tags=True))
            if op in retail_evidence.OPS:
                retail_evidence.record(db,'windows',stream,pos,op,n,vals,tags,ok)
            if op not in (1,8,17,18,22,56,60,95,104,127,128,136,137):
                pos+=n
                continue
            args=list(zip(tags,vals))
            types=[v for t,v in args if t==2]
            names=[v for t,v in args if t==1]
            target=next((v for t,v in args if t in (9,65)),None)
            number=next((v for t,v in args if t==11),None)
            if number is not None and number>=2**31:number-=2**32
            db.execute('INSERT INTO win_site VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                (stream,pos,op,ok,bytes(tags),*(types+[None]*3)[:3],names[0] if names else None,target,number))
        pos+=n


def scripts(db,build,files,seen):
    trees=defaultdict(dict)
    for member,(source,path) in sorted(files.items()):
        match=MEMBER.fullmatch(member)
        if not match:continue
        addon,variant,kind=match.groups()
        key=('underworld' if addon else 'ancaria',variant.lower())
        kind=kind.lower()
        data=path.read_bytes()
        sha=digest(data)
        stream=seen.setdefault((kind,sha),len(seen)+1)
        if not db.execute('SELECT 1 FROM win_stream WHERE id=?',(stream,)).fetchone():
            db.execute('INSERT INTO win_stream VALUES(?,?,?,?)',(stream,kind,len(data),sha))
            decode(db,stream,kind,data)
        require(kind not in trees[key],'ambiguous Windows member')
        trees[key][kind]=stream
        db.execute('INSERT INTO win_member VALUES(?,?,?,?,?,?)',(build,*key,stream,source,member))
    require(trees,'missing Windows script files: '+build)
    for key,parts in trees.items():
        db.execute('INSERT INTO win_tree VALUES(?,?,?,?,?,?)',(build,*key,parts['startcode'],parts['funkcode'],parts['vectoren']))


def abilities(db,build,source,binary,resources,*,patch_server=False):
    demo=build=='demo-usa'
    plus=build.startswith('win-1.8.2.6_')
    spells,arts=(53,74) if demo else (72,93) if plus else (70,94)
    table='win_server_ability' if patch_server else 'win_ability'
    for family,anchor,stride,count in [('spell',b'GUI_SPELL_PHASEN.TGA',148,spells),
                                        ('combat_art',b'GUI_MOVE_RUNDUM.TGA',120,arts)]:
        start=binary.find(anchor)-12
        require(start>=0 and start+(count+1)*stride<=len(binary),'missing ability table: '+build)
        if patch_server:
            require(struct.unpack_from('<I',binary,start+count*stride)[0]==0,'server ability boundary')
        for i in range(count):
            at=start+stride*i
            ident,key,desc,icon,e0,e1,e2=struct.unpack_from('<III36sIII',binary,at)
            mask,=struct.unpack_from('<I',binary,at+stride-8)
            retail_evidence.coefficients(db,build,'patch server' if patch_server else 'image',family,ident,binary,at)
            require(ident>0 and key and e1==e0+1 and e2==e1+1,'invalid ability: '+build+str(i))
            db.execute(f'INSERT INTO {table} VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (build,source,at,family,i+1,ident,key,desc,globalres.by_id(key,resources),name(icon),e0,e1,e2,mask))


def patch_data(db,key,source,client,files,read_pak):
    pe,=struct.unpack_from('<I',client,60)
    sections,=struct.unpack_from('<H',client,pe+6)
    optional,=struct.unpack_from('<H',client,pe+20)
    require(client[pe:pe+4]==b'PE\0\0' and 0<sections<=96,'invalid client PE')
    names=[]
    end=0
    entry=None
    entry_rva,=struct.unpack_from('<I',client,pe+40)
    for i in range(sections):
        label,rva,size,at=struct.unpack_from('<8s4xIII',client,pe+24+optional+40*i)
        names.append(name(label))
        end=max(end,at+size)
        if rva<=entry_rva<rva+size:
            entry=at+entry_rva-rva
    require(end<=len(client) and entry is not None,'invalid client section or entry point')
    state='readable'
    protector=number=date=marker=None
    # The UPX-like section names alone do not identify a compressor.
    tag=b'DCP-BOV\0\0'
    if tag in client:
        marker=client.find(tag,entry,end)
        require(marker>=entry+66 and client.count(tag)==1,'missing or ambiguous VOB signature: '+key)
        stamp=re.search(rb'Build ([0-9]+) - +([A-Za-z]+ [0-9]{4})\n\r\n\r\0{4}$',
                        client[marker-96:marker-4])
        number,=struct.unpack_from('<I',client,marker-4)
        require(stamp and int(stamp[1])==number and
                struct.unpack_from('<II',client,entry+58)==(number,number),'inconsistent VOB build: '+key)
        date=stamp[2].decode('ascii')
        state,protector='protected','VOB ProtectCD/DVD'
    else:
        require(key=='win-uw-gold228','unknown patch protection: '+key)
    db.execute('INSERT INTO win_client_probe VALUES(?,?,?,?,?,?,?,?,?)',
               (key,','.join(names),len(client)-end,b'UPX!' in client,state,protector,number,date,marker))

    members={}
    for member,(_,path) in files.items():
        if not PATCH_DATA.fullmatch(member):continue
        role={'gameserver.exe':'server','global.res':'resources'}.get(path.name.lower(),path.stem.lower())
        data=path.read_bytes()
        db.execute('INSERT INTO win_patch_member VALUES(?,?,?,?,?,?)',
                   (key,role,source,member,len(data),digest(data)))
        members[role]=path
        if role.startswith('hero'):
            header,_,sections=read_pak(path)
            c,=[body for _,tag,_,body in sections if tag==0xc7]
            require(header[:4]==b'AMH\x07' and len(c)>=1157,'unexpected patch template')
            hero,=struct.unpack_from('<I',c,917)
            count,=struct.unpack_from('<H',c,1155)
            require(1<=hero<=6 and hero==struct.unpack_from('<I',c,30)[0] and
                    len(c)==1765+22*count,'invalid AMH7 actor or ability extent')
            for i in range(count):
                off=1157+22*i
                kind,ident,base,temp,flags=struct.unpack_from('<IHBBH',c,off)
                require(kind in (1,2) and (kind==2)==(ident>=1000),'invalid AMH7 ability')
                db.execute('INSERT INTO win_template_art VALUES(?,?,?,?,?,?,?,?,?)',
                           (key,role,hero,off,'spell' if kind==1 else 'combat_art',ident,base,temp,flags))

    _,resources=globalres.load(members['resources'])
    server=members['server'].read_bytes()
    start=server.find(b'\0\0\0\0TYPE_INVALID\0')
    require(start>=0,'no server type table')
    for off in range(start,len(server)-67,68):
        typ,raw=struct.unpack_from('<I64s',server,off)
        require(raw.startswith(b'TYPE_'),'unexpected server type record')
        symbol=name(raw)
        # Only query upgrade names. Other numeric namespaces can collide with text keys.
        label=globalres.by_id(typ,resources) if symbol.startswith(('TYPE_SPELL_UPGRADE_','TYPE_SMOVE_UPGRADE_')) else None
        db.execute('INSERT INTO win_server_type VALUES(?,?,?,?,?)',(key,typ,off,symbol,label))
        if (typ,symbol)==(8191,'TYPE_LAST_ITEM'):break
    else:
        raise ValueError('missing server type terminator')
    if b'GUI_MOVE_RUNDUM.TGA' in server or b'GUI_SPELL_PHASEN.TGA' in server:
        abilities(db,key,source,server,resources,patch_server=True)


def collect(db,inputs,work,read_pak):
    root=inputs.root.parent
    tool=root/TOOL
    require(digest(tool.read_bytes())=='2174d9e29e78ef255636a214eab8c11a65de2798aa4a6ad6ea5f7c2422ea0dad','unexpected offline reader')
    seen={}
    languages={}
    # Probe wording only. No slot or dispatch rule from the Linux image carries over.
    sound_keys={}
    for stem, in db.execute('SELECT stem FROM sound_symbol'):
        require(sound_keys.setdefault(globalres.name_hash(stem),stem).upper()==stem.upper(),'ambiguous sound key')
    for key,folder,lang in [('win228eng',GOLD,'us'),('gold228-rus',RU,'ru')]:
        files={}
        for path in sorted((root/folder).rglob('*')):
            rel='app/'+path.relative_to(root/folder).as_posix()
            if MEMBER.fullmatch(rel) or rel.lower()==f'app/scripts/{lang}/global.res' or (key=='gold228-rus' and rel.lower() in ('app/sacred.exe','app/pak/items.pak','app/pak/items03.pak','app/pak/weapon.pak')):
                src,_,sha=inputs.register(path)
                if key=='gold228-rus':
                    db.execute('INSERT INTO build_source VALUES(?,?,?)',(key,src,'installed copy' if rel.lower()=='app/sacred.exe' else 'content'))
                files[rel]=(src,path)
        scripts(db,key,files,seen)
        resource,path=files[f'app/scripts/{lang}/global.res']
        slots,labels=globalres.load(path)
        if lang=='ru':require(slots[:2]==['Серафим','Гладиатор'],'unexpected Russian name table')
        languages[key]=labels
        for leaf in ('items.pak','items03.pak','weapon.pak'):
            pair=db.execute("""SELECT w.sha256=l.sha256 FROM source_origin w JOIN source l
                ON l.path=? WHERE w.build=? AND lower(w.path)=?""",
                ('install/pak/'+leaf,key,folder.lower()+'/pak/'+leaf)).fetchone()
            require(pair==(1,),'cannot reuse item references: '+key+leaf)
        db.execute('INSERT INTO win_language VALUES(?,?)',(key,resource))
        for typ,ref in db.execute('SELECT type,base_ref FROM item WHERE base_ref>0'):
            label=globalres.by_id(ref,labels)
            if label:db.execute('INSERT INTO win_label VALUES(?,?,?,?)',(key,typ,ref,label))
    for key,src,path in db.execute("SELECT build,image,binary_path FROM build_inventory WHERE build IN ('demo-usa','win228eng','gold228-rus','win228server','gold228-server-ru','win-uw-gold228')"):
        abilities(db,key,src,(root/path).read_bytes(),languages.get(key,{}))
    require(not db.execute("""SELECT 1 FROM source_origin s JOIN build_inventory b USING(build)
        WHERE s.role='installed copy' AND s.sha256<>b.binary_sha256""").fetchone(),'installed image mismatch')
    for key,src,path,expected in db.execute("SELECT b.build,s.id,s.path,b.binary_sha256 FROM build_inventory b JOIN source_origin s USING(build) WHERE b.platform='Windows' AND s.role IN ('installer','patch package') ORDER BY b.build"):
        package=root/path
        if key=='win-pre17':
            raw=subprocess.check_output(['7z','x','-so',package,'Sacred.exe'])
            require(digest(raw)=='6482ca3cbe4c2e8aafd7d60c5769447e38168bb993ab7b34e66d251672aa2c07','prepatch control changed')
            db.execute('INSERT INTO win_payload VALUES(?,?,?,?,?,?)',(key,src,'Sacred.exe',digest(raw),len(raw),raw.count(0)))
            continue
        listing=subprocess.check_output([tool,'-l',package],text=True)
        members=[n for n in re.findall(r'^ - "([^"]+)"',listing,re.M)
                 if MEMBER.fullmatch(n) or n.lower() in ('app/sacred.exe','code$ziel/sacred.exe')
                 or (key!='demo-usa' and PATCH_DATA.fullmatch(n))
                 or (key=='demo-usa' and re.fullmatch(r'app/(?:scripts/us/global[.]res|pak/sound[.]pak|mp3/[\w .-]+[.]mp3)',n,re.I))]
        require(members and all('..' not in n and '\\' not in n for n in members),'unsafe Windows member')
        with tempfile.TemporaryDirectory(dir=work,prefix='win-oracle.') as td:
            subprocess.run([tool,'-s','-d',td,*[a for n in members for a in ('-I',n)],package],check=True)
            files={n:(src,Path(td)/n) for n in members}
            exe,=[n for n in members if n.lower().endswith('/sacred.exe')]
            raw=files[exe][1].read_bytes()
            require(digest(raw)==expected,'patch image mismatch: '+key)
            db.execute('INSERT INTO win_payload VALUES(?,?,?,?,?,?)',(key,src,exe,expected,len(raw),raw.count(0)))
            if key!='demo-usa':
                patch_data(db,key,src,raw,files,read_pak)
            else:
                for member,(_,path) in files.items():
                    if member.lower()=='app/pak/sound.pak':
                        retail_evidence.bank(db,key,src,path,member,'en')
                    elif member.lower().endswith('.mp3'):
                        retail_evidence.track(db,key,src,path,member)
            scripts(db,key,files,seen)
            member,=[n for n in files if n.lower().endswith('/global.res')]
            path=files[member][1]
            resource_sha=digest(path.read_bytes())
            keys={globalres.name_hash(k):k for k, in db.execute("""SELECT DISTINCT
                CASE WHEN upper(substr(first_arg,1,9))='SOUND_FX_' THEN substr(first_arg,10) ELSE first_arg END
                FROM win_member m JOIN evidence_op e USING(stream) WHERE m.build=? AND origin='windows'
                AND opcode=104 AND decoded AND typeof(first_arg)='text'""",(key,))}
            candidates=sound_keys.copy()
            for h,k in keys.items():
                require(candidates.setdefault(h,k).upper()==k.upper(),'conflicting script and sound keys')
            for stem,index,off,size,hsh in text_index(path,candidates):
                h=globalres.name_hash(stem)
                if h in keys:
                    db.execute('INSERT INTO patch_wording VALUES(?,?,?,?,?,?,?,?,?)',
                               (key,src,member,resource_sha,keys[h],index,off,size,hsh))
                if h in sound_keys:
                    db.execute('INSERT INTO patch_sound_text VALUES(?,?,?,?,?,?,?,?,?)',
                               (key,src,member,resource_sha,sound_keys[h],index,off,size,hsh))
