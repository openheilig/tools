"""Static event operands and private audio locators. No audio or dialogue payloads."""
import hashlib
import struct

from retail_builds import GOLD, RU, require
from retail_links import coords, label, signed

OPS={2,3,7,10,11,12,13,15,20,21,22,26,46,48,49,50,52,54,55,56,57,60,67,68,69,71,72,73,74,75,76,77,79,88,89,91,92,93,96,99,104,107,116,117,118,119,121,124,126,127,128,129,130,135,136,137,138,139}


def record(db,origin,stream,offset,op,length,values,tags,ok):
    first=second=number=extra=x=y=layer=None
    if ok:
        args=list(zip(tags,values))
        if op==26:
            # Keep resource keys only, never raw dialogue.
            if tags in ((30,),(124,30)):
                key=values[-1]
                if key.isascii() and key.replace('_','').isalnum():first=key
        else:
            if args:first=args[0][1]
            if len(args)>1:second=args[1][1]
            if op in (56,60,135,136) and args:second=args[-1][1]
            if op in (135,136,137) and len(args)==3:
                first,number,second=values
            for tag,v in args:
                if tag in (4,12,13,42) and isinstance(v,int) and 0<=v<2**96:
                    _,x,y,layer=coords(v)
                if tag==103:extra=v
                if tag in (11,29) and number is None:number=signed(v)
            if isinstance(first,int) and first>2**63-1:first=None
            if isinstance(second,int) and second>2**63-1:second=None
    db.execute('INSERT INTO evidence_op VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
               (origin,stream,offset,op,length,ok,bytes(tags),first,second,number,extra,x,y,layer))


def coefficients(db,build,role,family,ident,data,at):
    if family=='spell':
        for lane in range(4):
            pos=at+66+4*lane
            base,step=struct.unpack_from('<HH',data,pos)
            db.execute('INSERT INTO ability_operand VALUES(?,?,?,?,?,?,?,?)',
                       (build,role,family,ident,lane,pos,base,step))
    else:
        base,step=struct.unpack_from('<ff',data,at+80)
        db.execute('INSERT INTO ability_operand VALUES(?,?,?,?,?,?,?,?)',
                   (build,role,family,ident,0,at+80,base,step))


def codec(data):
    if data.startswith(b'RIFF') and data[8:12]==b'WAVE':return 'WAVE'
    if data.startswith(b'OggS'):return 'Ogg'
    if data.startswith(b'ID3'):return 'ID3'
    if data[257:262]==b'ustar':return 'tar'
    if data[:2]==bytes((255,0)) and data[417:419]==bytes((255,251)):return 'MPEG sync at 417'
    # Some localized entries carry zero padding before the MPEG header.
    raw=data.lstrip(bytes(1))
    if not raw:return 'zero-filled'
    if len(raw)>=2 and raw[0]==255 and raw[1]&0xe0==0xe0:return 'MPEG sync'
    return 'unknown'


def audio_extent(data,fmt):
    """Nominal sample frames only. Preserve padding and incomplete MPEG tails separately."""
    if fmt=='Ogg':
        end=data.rfind(b'OggS')
        require(data[:5]==b'OggS\0' and data[28:35]==b'\x01vorbis' and end>=44 and end+27<=len(data)
                and data[end+5]&4 and data[14:18]==data[end+14:end+18],'Vorbis endpoint')
        body=end+27+data[end+26]
        require(body+sum(data[end+27:body])==len(data),'truncated Vorbis page')
        channels,rate=struct.unpack_from('<BI',data,39)
        samples,=struct.unpack_from('<q',data,end+6)
        require(rate and channels and samples>0,'Vorbis granule')
        return 'Vorbis granule',rate,channels,samples,0,0
    if fmt=='WAVE':
        require(data[:4]==b'RIFF' and data[8:12]==b'WAVE' and int.from_bytes(data[4:8],'little')+8==len(data),'RIFF extent')
        pos=12
        sizes={}
        while pos+8<=len(data):
            tag,n=struct.unpack_from('<4sI',data,pos)
            pos+=8
            require(pos+n<=len(data),'RIFF chunk extent')
            if tag in (b'fmt ',b'data',b'fact'):
                require(tag not in sizes,'ambiguous RIFF chunk')
                sizes[tag]=(pos,n)
            pos+=n+(n&1)
        require(pos==len(data) and b'fmt ' in sizes and b'data' in sizes,'RIFF chunks')
        start,n=sizes[b'fmt ']
        length=sizes[b'data'][1]
        require(n>=16,'short wave format')
        mode,ch,rate,_,align,bits=struct.unpack_from('<HHIIHH',data,start)
        require(ch and rate and align and length and length%align==0,'wave block extent')
        blocks=length//align
        if mode==1:
            require(align*8==bits*ch,'PCM alignment')
            return 'PCM frames',rate,ch,blocks,0,0
        require(mode==17 and bits==4 and n>=20,'unknown wave codec')
        per_block,=struct.unpack_from('<H',data,start+18)
        require(per_block==1+2*(align-4*ch)//ch,'IMA block geometry')
        fact,size=sizes.get(b'fact',(0,0))
        count=struct.unpack_from('<I',data,fact)[0] if size>=4 else 0
        capacity=blocks*per_block
        if count>capacity:
            require(count-capacity<per_block,'IMA fact exceeds a whole extra block')
            return 'IMA overdeclared',rate,ch,capacity,0,0,count
        return ('IMA fact' if count else 'IMA capacity'),rate,ch,count or capacity,0,0

    require(fmt in ('MPEG sync','MPEG sync at 417','ID3'),'unsupported audio format')
    pos=417 if fmt=='MPEG sync at 417' else 0
    if fmt=='ID3':
        require(len(data)>=10 and data[:6]==b'ID3\x03\x00\x00' and max(data[6:10])<128,'unknown ID3 header')
        pos=10+sum(v<<(21-7*i) for i,v in enumerate(data[6:10]))
    while pos<len(data) and not data[pos]:pos+=1
    prefix=pos
    samples=0
    while pos+4<=len(data) and data[pos]==255 and data[pos+1] in (0xfb,0xfa,0xf3,0xf2):
        v1=data[pos+1]&8
        header=data[pos+2]
        index=(header>>2)&3
        kbps=((0,32,40,48,56,64,80,96,112,128,160,192,224,256,320,0) if v1 else
              (0,8,16,24,32,40,48,56,64,80,96,112,128,144,160,0))[header>>4]
        if not kbps or index==3:break
        hz=(44100,48000,32000)[index]//(1 if v1 else 2)
        channels=1 if data[pos+3]>>6==3 else 2
        size=(144000 if v1 else 72000)*kbps//hz+((header>>1)&1)
        if pos+size>len(data):break
        if not samples:rate,ch=hz,channels
        require((rate,ch)==(hz,channels),'mixed MPEG stream')
        samples+=1152 if v1 else 576
        pos+=size
    require(samples,'no complete MPEG frame')
    return 'MPEG frames',rate,ch,samples,prefix,len(data)-pos


def measure(db,source,member,offset,data,fmt,digest):
    if db.execute('SELECT 1 FROM audio_extent WHERE sha256=?',(digest,)).fetchone():return
    basis,rate,ch,samples,prefix,tail,*excess=audio_extent(data,fmt)
    db.execute('INSERT INTO audio_extent VALUES(?,?,?,?,?,?,?,?,?,?,?)',
               (digest,source,member,offset,basis,rate,ch,samples,prefix,tail,excess[0] if excess else None))


def bank(db,build,source,path,member,language,base=0,size=None):
    with path.open('rb') as f:
        f.seek(base)
        size=size or path.stat().st_size
        magic,version,n=struct.unpack('<3sBI',f.read(8))
        require((magic,version,n) in ((b'SND',1,50000),(b'SFX',1,4096)),'audio bank layout')
        f.seek(base+256)
        index=f.read(12*n)
        require(len(index)==12*n,'truncated sound index')
        for slot,(kind,off,length) in enumerate(struct.iter_unpack('<III',index)):
            if not length and not off:continue
            header=128 if magic==b'SFX' else 0
            require(256+12*n<=off<=size-length and length>header,'audio member span')
            f.seek(base+off)
            stem=label(f.read(header)[:36]) if header else None
            data=f.read(length-header)
            require(len(data)==length-header,'short audio payload')
            fmt=codec(data)
            digest=hashlib.sha256(data).hexdigest()
            db.execute('INSERT INTO audio_clip VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                       (build,language,source,member,slot,kind,base+off+header,len(data),stem,fmt,digest))
            measure(db,source,member,base+off+header,data,fmt,digest)


def track(db,build,source,path,member):
    data=path.read_bytes()
    fmt=codec(data)
    digest=hashlib.sha256(data).hexdigest()
    db.execute('INSERT INTO audio_track VALUES(?,?,?,?,?,?,?)',(build,source,member,path.stem,len(data),fmt,digest))
    # Some .mp3 files contain nested single-file tar archives. Index, never extract.
    depth=0
    while fmt=='tar':
        depth+=1
        size=int(data[124:136].strip(bytes((0,32))),8)
        require(depth<=4 and 0<size<=len(data)-512 and not data[512+size:].strip(bytes(1)),'unexpected track container')
        inner=label(data[:100])
        data=data[512:512+size]
        fmt=codec(data)
        digest=hashlib.sha256(data).hexdigest()
        db.execute('INSERT INTO track_member VALUES(?,?,?,?,?,?,?)',(build,member,depth,inner,size,digest,fmt))
    measure(db,source,member,512*depth,data,fmt,digest)


def audio(db,inputs):
    root=inputs.root.parent
    for build,folder,lang in [('linux-installed','install','en'),('win228eng',GOLD,'en'),('gold228-rus',RU,'ru')]:
        base=root/folder
        path=base/('pak' if folder=='install' else 'PAK')/'sound.pak'
        for p in [path,*sorted((base/'mp3').iterdir())]:
            if p!=path and p.suffix.lower() not in ('.mp3','.ogg'):continue
            src=inputs.register(p)[0]
            if not db.execute('SELECT 1 FROM build_source WHERE build=? AND source=?',(build,src)).fetchone():
                db.execute("INSERT INTO build_source VALUES(?,?,'content')",(build,src))
            member=p.relative_to(base).as_posix()
            if p==path:bank(db,build,src,p,member,lang)
            else:track(db,build,src,p,member)
    for key,src,path in db.execute("SELECT build,id,path FROM source_origin WHERE role='shared media' AND lower(path) GLOB '*sound_??.pak'"):
        bank(db,key,src,root/path,path.split('/')[-1],path[-6:-4].lower())
    src,path=db.execute("SELECT id,path FROM source_origin WHERE role='disc container' AND build='armalion-dec01'").fetchone()
    for lang,lba,size in [('us',172251,42566581),('de',374167,43934774)]:
        bank(db,'armalion-dec01',src,root/path,'PAK/SOUND_'+lang.upper()+'.PAK',lang,lba*2048,size)
