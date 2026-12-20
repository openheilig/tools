"""Private offline measurements. No recordings, transcripts or game assets in the output."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sqlite3
import struct
import subprocess

import globalres
from retail_builds import require
from retail_evidence import bank,track

PLUS='plus-internacional-2023'
ROOT=Path(__file__).resolve().parents[4]
WORK=ROOT/'evidence/workflow-reference-20261016'
ARCHIVE=WORK/'plus-compare.NXVFsMhw/comparison.json'
CAPTURE=ROOT/'evidence/c0c1-native-audio.iSknyv/audio.wav'
PCM=ROOT/'evidence/c0c1-native-pipewire.dpnHCq/native.pcm'


def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def text_index(path,keys):
    data=path.read_bytes()
    first,=struct.unpack_from('<I',data,8)
    require(first%16 in (0,4) and 20<=first<len(data),'resource index extent')
    # Some Plus locales store absolute offsets, others offsets past the 4-byte count.
    delta=4-first%16
    found={}
    for pos in range(4,4+first//16*16,16):
        h,off,_,size=struct.unpack_from('<4I',data,pos)
        if h not in keys or h in found:continue
        off+=delta
        require(size%2==0 and first+delta<=off<=len(data)-size,'subtitle extent')
        raw=data[off:off+size]
        found[h]=(keys[h],pos,off,size,hashlib.sha256(raw).hexdigest())
    return list(found.values())


def plus(root,db):
    require(sha(ARCHIVE)=='d7c2f37e3d088db8924490a1b0dcd6b7a622c34c90bcd17f5ab9f1226ff5acc4','Plus inventory mismatch')
    manifest=json.loads(ARCHIVE.read_bytes())['extracted']
    def checked(member):
        row=manifest[member]
        path=root/row['path']
        require(path.resolve()==path and path.is_relative_to(root) and sha(path)==row['sha256'],'unverified member: '+member)
        return path
    keys={globalres.name_hash(k):k for k, in db.execute("SELECT DISTINCT text_key FROM speech_cue WHERE build='win-1.8.2.6_full'")}
    data={'texts':[], 'symbols':[], 'profiles':[], 'executables':[]}
    scratch=sqlite3.connect(':memory:')
    try:
        for schema in ('retail_catalogue.sql','retail_links.sql'):
            scratch.executescript(Path(__file__).with_name(schema).read_text())
        for member in sorted(manifest):
            if member.endswith('sound.pak'):
                locale='default' if member=='pak/sound.pak' else member.split('/')[2]
                bank(scratch,PLUS,None,checked(member),member,locale)
            elif member.startswith('mp3/') and member.endswith('.mp3'):
                track(scratch,PLUS,None,checked(member),member)
            elif member.endswith('sacred.exe'):
                b=checked(member).read_bytes()
                start=b.index(bytes(4)+b'SOUND_FX_INVALID\0')
                symbols=[]
                for off in range(start,len(b)-67,68):
                    ident,raw=struct.unpack_from('<I64s',b,off)
                    symbol=raw.split(b'\0')[0].decode('ascii')
                    if not symbol.startswith('SOUND_FX_'):
                        require(symbol=='SND_APPROACH','invalid symbol terminator')
                        break
                    symbols.append((off-start,ident,symbol))
                require(len(symbols)==5458 and (not data['symbols'] or data['symbols']==symbols),'Plus audio dictionary differs')
                data['symbols']=symbols
                data['executables'].append((member,start))
            elif member=='pak/sndprofiles.pak':
                b=checked(member).read_bytes()
                require(b[:4]==b'SPF\x01','profile version')
                for i in range(struct.unpack_from('<I',b,4)[0]):
                    _,off,n=struct.unpack_from('<III',b,256+i*12)
                    require(n==184 and off+n<=len(b),'profile extent')
                    raw,present=struct.unpack_from('<32sI',b,off)
                    if present:
                        require(present==1,'profile presence')
                        data['profiles'].append((i,off,raw.split(b'\0')[0].decode('latin1'),struct.unpack_from('<64H',b,off+56)))
        for _,_,symbol in data['symbols']:
            stem=symbol[9:]
            require(keys.setdefault(globalres.name_hash(stem),stem).upper()==stem.upper(),'ambiguous Plus text hash')
        for member in sorted(manifest):
            if member.startswith('scripts/') and member.endswith('/global.res'):
                locale=member.split('/')[1]
                for row in text_index(checked(member),keys):data['texts'].append((locale,member,*row))
        for table in ('audio_clip','audio_track','track_member','audio_extent'):
            data[table]=scratch.execute('SELECT * FROM '+table+' ORDER BY 1,2,3,4').fetchall()
    finally:scratch.close()
    return data


def samples(data,pcm_rate=None):
    import numpy as np
    fmt=['-f','s16le','-ar',str(pcm_rate),'-ac','2'] if pcm_rate else []
    raw=subprocess.check_output(['ffmpeg','-nostdin','-v','error',*fmt,'-i','pipe:0','-ac','1','-ar','8000','-f','f32le','pipe:1'],input=data)
    return np.frombuffer(raw,'<f4').astype(float)


def speech_windows(db,alignment=None):
    """Check the whole clip at its original measured lag, never realign weak windows."""
    import numpy as np
    if alignment is None:
        digest=sha(CAPTURE)
        mix=samples(CAPTURE.read_bytes())
        cues=db.execute('''SELECT cue,template_sha256,lag_samples,clip_samples FROM recording_timing t
            JOIN source s ON s.id=t.source WHERE s.sha256=? AND strong_match AND rate=8000 ORDER BY cue''',(digest,)).fetchall()
    else:
        digest=sha(PCM)
        require(alignment['capture']==digest and alignment['rate']==8000,'wrong PCM source')
        mix=samples(PCM.read_bytes(),48000)
        cues=[(key,h,pos,length) for key,h,length,_,pos,peak,other in alignment['scores'] if peak>=0.8 and peak-other>=0.25]
    rows=[]
    with (ROOT/'install/pak/sound.pak').open('rb') as f:
        for cue,digest,lag,length in cues:
            if not cue.isdigit():continue
            off,n=db.execute('SELECT offset,bytes FROM sound_asset WHERE sound_id=?',(cue,)).fetchone()
            f.seek(off)
            data=f.read(n)
            require(hashlib.sha256(data).hexdigest()==digest,'speech clip mismatch')
            clip=samples(data)
            require(len(clip)==length and 0<=lag<=len(mix)-length,'speech extent')
            for start in range(0,length,2000):
                a=clip[start:start+2000]
                b=mix[lag+start:lag+start+len(a)]
                norm=np.linalg.norm(a)*np.linalg.norm(b)
                rows.append((cue,digest,lag,start,len(a),float(np.dot(a,b)/norm) if norm else None))
    return {'capture':alignment['capture'] if alignment else sha(CAPTURE),'windows':rows}


def music_windows(db):
    """Fixed-lag music control: first differences suppress shared low-frequency content."""
    import numpy as np
    def similarity(a,b):
        norm=np.linalg.norm(a)*np.linalg.norm(b)
        return float(np.dot(a,b)/norm) if norm else None
    data=(ROOT/'install/mp3/menu_addon.ogg').read_bytes()
    clip=samples(data)
    result=[]
    for path,rate in ((CAPTURE,None),(PCM,48000)):
        digest=sha(path)
        key,lag,length=db.execute("""SELECT template_sha256,lag_samples,clip_samples FROM recording_timing t
            JOIN source s ON s.id=t.source WHERE s.sha256=? AND cue='menu_addon' AND strong_match AND rate=8000""",(digest,)).fetchone()
        mix=samples(path.read_bytes(),rate)
        require(key==hashlib.sha256(data).hexdigest() and length==len(clip) and 0<=lag<=len(mix)-length,'music binding')
        rows=[]
        for start in range(0,length,2000):
            a=clip[start:start+2000]
            b=mix[lag+start:lag+start+len(a)]
            rows.append((start,len(a),similarity(a,b),similarity(np.diff(a),np.diff(b))))
        result.append((digest,key,lag,rows))
    return result


def voice_version_controls(db):
    """Compare the two recorded cues to explicit same-key retail bank alternatives."""
    import numpy as np
    from scipy.signal import correlate
    clips=[]
    for build,slot,path,at,size,h,text_key in db.execute("""
        SELECT c.build,c.slot,s.path,c.offset,c.bytes,c.sha256,w.text_key
        FROM audio_clip c JOIN source s ON s.id=c.source JOIN sound_wording w
        ON w.build=c.build AND w.slot=c.slot AND w.clip_sha256=c.sha256
        WHERE c.build IN ('linux-installed','win228eng','gold228-rus') AND c.slot IN (18350,19028)
        ORDER BY c.build,c.slot"""):
        with (ROOT/path).open('rb') as f:
            f.seek(at)
            data=f.read(size)
        require(hashlib.sha256(data).hexdigest()==h,'wrong voice template')
        clips.append((build,slot,h,text_key,np.diff(samples(data)[:32000])))
    require(len(clips)==6,'missing voice template')
    results=[]
    for path,rate in ((CAPTURE,None),(PCM,48000)):
        digest=sha(path)
        x=np.diff(samples(path.read_bytes(),rate))
        power=np.r_[0,np.cumsum(x*x)]
        for build,slot,h,key,y in clips:
            n=len(y)
            energy=np.dot(y,y)
            require(0<n<len(x) and energy>0,'empty voice template')
            score=correlate(x,y,mode='valid',method='fft')/np.sqrt(np.maximum(1e-10,(power[n:]-power[:-n])*energy))
            pos=int(score.argmax())
            peak=float(score[pos])
            score[max(0,pos-4000):pos+4001]=-1
            results.append((digest,build,slot,h,key,n,pos,peak,float(score.max())))
    return results


def align(db,pcm_rate=None):
    import numpy as np
    from scipy.signal import correlate
    capture=PCM if pcm_rate else CAPTURE
    x=samples(capture.read_bytes(),pcm_rate)
    power=np.r_[0,np.cumsum(x*x)]
    results=[]
    def measure(key,data):
        y=samples(data)
        length=len(y)
        y=y[:32000]
        n=len(y)
        require(0<n<len(x) and np.dot(y,y)>0,'invalid template')
        score=correlate(x,y,mode='valid',method='fft')/np.sqrt(np.maximum(1e-10,(power[n:]-power[:-n])*np.dot(y,y)))
        pos=int(score.argmax())
        peak=float(score[pos])
        score[max(0,pos-4000):pos+4001]=-1
        results.append((key,hashlib.sha256(data).hexdigest(),length,n,pos,peak,float(score.max())))
    for stem in ('menu_addon','music_menu'):
        measure(stem,(ROOT/f'install/mp3/{stem}.ogg').read_bytes())
    with (ROOT/'install/pak/sound.pak').open('rb') as f:
        for slot,off,size in db.execute('''SELECT DISTINCT s.sound_id,a.offset,a.bytes FROM script_audio s JOIN sound_asset a USING(sound_id)
                WHERE s.tree=8 AND s.owner_quest IN (1,9) ORDER BY s.sound_id'''):
            f.seek(off)
            measure(str(slot),f.read(size))
    return {'capture':sha(capture),'rate':8000,'scores':results}


def pipewire(db):
    # The raw stream has no header. Keep the competing rate rather than assuming it.
    alignment=align(db,48000)
    return {'alignment':alignment,'control':align(db,44100),'windows':speech_windows(db,alignment)['windows']}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('catalogue',type=Path)
    p.add_argument('extracted',type=Path)
    p.add_argument('output',type=Path)
    args=p.parse_args()
    require(args.output.resolve().parent.is_relative_to(WORK) and args.extracted.resolve().is_relative_to(WORK),'private workspace only')
    db=sqlite3.connect(args.catalogue.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        data=plus(args.extracted.resolve(),db)
        data['alignment']=align(db)
    finally:db.close()
    with args.output.open('xb') as f:
        with gzip.GzipFile(filename='',fileobj=f,mode='wb',mtime=0) as out:
            out.write(json.dumps(data,separators=(',',':'),allow_nan=False).encode())
    print(sha(args.output),{k:len(v) for k,v in data.items()})
