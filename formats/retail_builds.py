"""Private build inventory. A distribution, an image and a data table have distinct identities."""
import hashlib
import json
from pathlib import Path
import struct


# Release keys follow the retained patchseries and native reference indexes.
PATCHES = ('1.5','1.6','1.66','1.66c','1.7beta23','1.7beta31','17b38','1.7',
           '1.8.2.6_full','1.8.2.6_retail','2.0.2.4')
SEP = 'builds/prerelease/Armalion Build - 20-09-2001/Armalion_20-09-2001'
DEC = 'builds/prerelease/Armalion Build - 11-12-2001/DSA Armalion 11-12-2001.bin'
GOLD = 'builds/windows-disc/eng/extracted/app'
RU = 'load-opt/russian-retail/data/app'
DISC = 'builds/linux-disc/.data/bin/Linux'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def dictionary(db, build, data, prefix, count):
    # The demo's sound names are not inline 68-byte records. Never scan arbitrary strings as a table.
    start = data.find(b'\0\0\0\0' + prefix + b'INVALID\0')
    end = start + 68 * count
    require(start >= 0 and end <= len(data) and not data.startswith(prefix,end+4), 'dictionary bounds: '+build)
    block = memoryview(data)[start:end]
    digest = hashlib.sha256(block).hexdigest()
    family = 'type' if prefix == b'TYPE_' else 'sound'
    if not db.execute('SELECT 1 FROM dictionary_span WHERE digest=?',(digest,)).fetchone():
        for ordinal,(ident,raw) in enumerate(struct.iter_unpack('<I64s',block)):
            require(raw.startswith(prefix),'dictionary record: '+build)
            db.execute('INSERT INTO dictionary_entry VALUES(?,?,?,?)',
                       (digest,ordinal,ident,raw.split(b'\0',1)[0].decode('latin1')))
    db.execute('INSERT INTO dictionary_span VALUES(?,?,?,?,?)',(build,family,start,count,digest))


def armalion_items(db, path, source, december):
    # Same hash-bound MODE1/2048 extent and ITM layouts as formats/armalion_source.gd.
    base,size,stride,version = (140809*2048,8782080,256,2) if december else (0,6488320,384,1)
    with path.open('rb') as f:
        f.seek(base)
        data = f.read(size)
    magic,v,count = struct.unpack_from('<3sBI',data)
    require((magic,v,len(data))==(b'ITM',version,size) and 256+count*(12+stride)==size,'Armalion ITM layout')
    for ident in range(1,count):
        offset,length = struct.unpack_from('<II',data,260+12*ident)
        require(length==stride and 256+12*count<=offset<=size-stride,'Armalion ITM extent')
        category = data[offset+(178 if december else 0)]
        if category:
            name = offset+(188 if december else 37)
            stop = data.find(b'\0',name,offset+stride)
            model = data[name:stop].decode('latin1') if stop>name else None
            flags, = struct.unpack_from('<I',data,offset+(0 if december else 1))
            db.execute('INSERT INTO armalion_definition VALUES(?,?,?,?,?,?)',
                       (source,ident,base+offset,category,flags,model))


def plus_comparison(db, inputs, work):
    path=work/'plus-compare.NXVFsMhw/comparison.json'
    source,_,sha=inputs.register(path)
    require(sha=='d7c2f37e3d088db8924490a1b0dcd6b7a622c34c90bcd17f5ab9f1226ff5acc4',
            'unreviewed Plus comparison')
    report=json.loads(path.read_bytes())
    media=dict(db.execute("""SELECT path,sha256 FROM source_origin
        WHERE build='plus-internacional-2023' OR (build IN ('win-1.8.2.6_full','win-1.8.2.6_retail')
        AND role='patch package')"""))
    require(media==report['inputs'],'Plus comparison media changed')
    for build,official in [('plus-internacional-2023',0),('win-1.8.2.6_full',1),('win-1.8.2.6_retail',1)]:
        db.execute("INSERT INTO plus_distribution VALUES(?, 'Sacred Plus', ?, ?)",
                   (build,official,source))
        db.execute("INSERT INTO build_source VALUES(?,?,'comparison receipt')",(build,source))
        files=report['official'][build.split('_')[-1]] if official else report['extracted']
        db.executemany('INSERT INTO plus_file VALUES(?,?,?,?,?)',
                       ((build,key,f['path'],f['bytes'],f['sha256']) for key,f in files.items()))
        if official:
            for role in ('server','resources'):
                expected=files['gameserver.exe' if role=='server' else 'scripts/us/global.res']['sha256']
                require(db.execute('SELECT sha256 FROM win_patch_member WHERE build=? AND role=?',
                                   (build,role)).fetchone()==(expected,),'Plus reference member changed')
    for member,tables in report['record_comparison_to_official_gameserver'].items():
        for family,t in tables.items():
            family='combat_art' if family=='art' else family
            db.execute('INSERT INTO plus_span VALUES(?,?,?,?,?,?)',
                       (member,family,t['offset'],t['official_server_offset'],t['count'],t['stride']))
            db.executemany('INSERT INTO plus_difference VALUES(?,?,?)',
                           ((member,family,i) for i in t['different_slots']))
    for patch,results in report['comparison'].items():
        actual=dict(db.execute('SELECT member,status FROM plus_comparison WHERE patch=?',
                               ('win-1.8.2.6_'+patch,)))
        require(actual==results,'Plus member comparison mismatch')


def catalogue(db, inputs):
    root = inputs.root.parent

    def link(build, role, path):
        source,_,digest = inputs.register(root/path)
        db.execute('INSERT INTO build_source VALUES(?,?,?)',(build,source,role))
        return source,digest

    def add(build, version, kind, image=None, *, platform='Windows', language=None, types=0, sounds=False):
        game = 'Armalion' if build.startswith('armalion-') else 'Sacred'
        source = inputs.register(root/image)[0] if image else None
        db.execute('INSERT INTO oracle_build VALUES(?,?,?,?,?,?,?)',
                   (build,game,version,platform,language,kind,source))
        if image:
            link(build,'executable',image)
            binary = (root/image).read_bytes()
            require(binary.startswith(b'MZ' if platform=='Windows' else b'\x7fELF'), 'image format: '+build)
            if types:
                dictionary(db,build,binary,b'TYPE_',types)
            if sounds:
                dictionary(db,build,binary,b'SOUND_FX_',6869)

    for version in PATCHES:
        uw = version=='2.0.2.4'
        build = 'win-'+version
        image = 'app/sacred.exe' if uw else 'code$Ziel/Sacred.exe'
        patch = 'retail_patch_2.0.2.4_eng.exe' if uw else 'sacred_enu_'+version+'.exe'
        kind = 'beta' if version in ('17b38','1.7beta23','1.7beta31') else 'retail patch'
        add(build,version.split('_')[0],kind,'analysis/builds/patchseries/'+version+'/'+image,language='en')
        link(build,'patch package','builds/patches/'+patch)
    for key,version,package in [('win-pre17','1.7 prepatch','Sacred_17_PrePatch.exe'),
                                ('win-uw-gold228','2.28','Sacred_UW_Gold_2.28_eng_enu.exe')]:
        if key=='win-uw-gold228':
            add(key,version,'retail update',GOLD+'/Sacred.exe',language='en',types=5624,sounds=True)
        else:
            add(key,version,'prepatch only')
        link(key,'patch package','builds/patches/'+package)
    for key,lang,image,suffix in [('win228eng','eng',GOLD+'/Sacred.exe',''),
                                  ('gold228-rus','rus','analysis/builds/gold228-rus/Sacred.exe','_russian')]:
        add(key,'Gold 2.28 (17769)','retail',image,language=lang[:2],types=5624,sounds=True)
        for ext in ('.exe','-1.bin'):
            link(key,'installer volume',f'builds/windows-disc/{lang}/setup_sacred_gold{suffix}_2.28_(17769)'+ext)
    add('win228server','Gold 2.28','server',GOLD+'/GameServer.exe',language='en',types=5624)
    add('gold228-server-ru','Gold 2.28','server',RU+'/GameServer.exe',language='ru',types=5624)
    add('demo-usa','USA 2004','demo','analysis/builds/demo-usa/app/Sacred.exe',language='en',types=4731)
    link('demo-usa','installer','builds/prerelease/Demo/SacredDemoUSA.exe')
    link('demo-usa','launcher','analysis/builds/demo-usa/app/SacredRun.exe')
    add('plus-internacional-2023','Plus Internacional 1.8 (2023)','community distribution')
    for name in ('Setup.exe','data2.cab','data3.cab','data4.cab'):
        link('plus-internacional-2023','installer volume','builds/windows-disc/sacred-plus/'+name)

    for key,version,role,path in [
        ('linux1001','1.0.01','retail','install/sacred_orig'),
        ('linux-disc','1.0.01','disc client','install/sacred.pre_gl_fix'),
        ('linux1001-local','1.0.01','local variant','install/sacred.1.0.01'),
        ('linux1002-original','1.0.02','retail','install/sacred_orig.1.0.02'),
        ('linux1002','1.0.02','analysis variant','analysis/lgp-2010/sacred-1.0.02-patched'),
        ('linux-previous',None,'local variant','install/sacred.prev_nosec'),
        ('linux-installed','1.0.02','installed variant','install/sacred'),
        ('sacredserver','LGP disc','server','install/sacredserver')]:
        add(key,version,role,path,platform='Linux',types=5624,sounds=role!='server')
    for arch in ('x86','x86_64'):
        for key,name in [('linux1001','sacred_orig'),('linux-disc','sacred'),('sacredserver','sacredserver')]:
            link(key,'disc image',f'{DISC}/{arch}/{name}')
    link('linux-disc','disc data','builds/linux-disc/.data/data/data.tar.gz')
    link('linux1002-original','retained image','analysis/lgp-2010/sacred-1.0.02-final')
    add('linux1003','1.0.03','package only',platform='Linux')
    for key,transition in [('linux1001','1.0-1.0.01'),('linux1002-original','1.0.01-1.0.02'),('linux1003','1.0.02-1.0.03')]:
        link(key,'patch package','builds/patches/sacred-'+transition+'-x86.run')

    for key,suffix in [('armalion-sep01',''),('armalion-de01','de'),('armalion-us01','us')]:
        name = 'armalion'+('_'+suffix if suffix else '')+'.exe'
        add(key,'2001-09-20','prototype',SEP+'/'+name,language={'us':'en','de':'de'}.get(suffix),types=260)
        link(key,'installed copy','armalion-install/september/'+name)
        for folder in ('PAK','World','Scripts'):
            for path in sorted((root/SEP/folder).glob('*')):
                if path.suffix.lower() in ('.pak','.key','.wld'):
                    link(key,'shared media',path)
    items = root/SEP/'PAK/Items.pak'
    armalion_items(db,items,inputs.register(items)[0],False)
    dec = 'armalion-dec01'
    image = 'analysis/builds/armalion-2001-12-11/armalion.exe'
    add(dec,'2001-12-11','prototype',image,types=401)
    source,digest = link(dec,'disc container',DEC)
    require(digest=='3c7d56193fff72a110ee1da7d4740271186038e480b6392dab92cd7f63e107bb','wrong December disc')
    with (root/DEC).open('rb') as disc:
        disc.seek(532860*2048)
        require(hashlib.sha256(disc.read(5226564)).hexdigest()==inputs.register(root/image)[2],'December image mismatch')
    armalion_items(db,root/DEC,source,True)

    _,mounted = link(dec,'installed container','armalion-install/december.bin')
    require(mounted==digest,'different installed December container')
    for summary in sorted((root/'analysis/decomp').glob('*/summary.json')):
        key = summary.parent.name
        meta = json.loads(summary.read_bytes())
        require((root/meta['target']).parent==summary.parent,'analysis target mismatch')
        link(key,'reference image',meta['target'])
        link(key,'analysis summary',summary)
        link(key,'function index',summary.parent/'functions.tsv')
    for role in ('reference image','installed copy','retained image','disc image'):
        require(not db.execute('SELECT 1 FROM build_source b JOIN source s ON s.id=b.source LEFT JOIN oracle_build o USING(build) LEFT JOIN source i ON i.id=o.image WHERE b.role=? AND s.sha256 IS NOT i.sha256 LIMIT 1',(role,)).fetchone(), 'build mismatch: '+role)
    require({p.name for p in (root/'analysis/builds/patchseries').iterdir() if p.is_dir()}==set(PATCHES),
            'unclassified extracted retail patch')
    require({p.name for p in (root/'builds/patches').iterdir() if p.is_file()}==
            {Path(p).name for p, in db.execute("SELECT path FROM source WHERE path LIKE 'builds/patches/%'")},'unclassified patch media')

    # Keep authored Linux paths, even when a Windows file hashes identically.
    db.execute("""INSERT INTO build_source SELECT 'linux-installed',id,
      CASE WHEN path LIKE 'evidence/%' OR path LIKE 'tmp/%' THEN 'retained evidence' WHEN path='install/pak/models.tmp' THEN 'derived cache' ELSE 'content' END
      FROM source WHERE (path LIKE 'install/%' OR path LIKE 'evidence/%' OR path LIKE 'tmp/%') AND id NOT IN (SELECT source FROM build_source)""")
    link('linux1002','reference export','analysis/decomp/linux1002/chunks/00036.c')
    wanted = {p[8:].casefold():i for i,p in db.execute("SELECT id,path FROM source JOIN build_source ON id=source WHERE build='linux-installed' AND role='content'")}
    for path in sorted((root/GOLD).rglob('*')):
        match = wanted.get(path.relative_to(root/GOLD).as_posix().casefold())
        if match is not None:
            source,_ = link('win228eng','content',path)
            db.execute('INSERT INTO resource_pair VALUES(?,?)',(match,source))
    require(not db.execute('SELECT 1 FROM source s WHERE NOT EXISTS(SELECT 1 FROM build_source b WHERE b.source=s.id) LIMIT 1').fetchone(),'unmarked catalogue source')
