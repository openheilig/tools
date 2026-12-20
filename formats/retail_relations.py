"""Read private retail associations. No mesh/texture payloads or decompiler text are exported."""
import hashlib
import json
from pathlib import Path
import struct

import artcoeffs
import grn_bonenames as grn
import pak
import retail_links

# Linux1002 archive used for the selected source findings. Verify each relevant
# function span against the installed LGP runtime, not just its build label.
REFERENCE = '55ede8a88103672d48ecc28c440f59c92ec4365a77b0399ca95a67bd8681c995'
OWNERS = {
    'texture_override': (0x80F7866, 0x80F7C53),
    'model_motion': (0x810D0FC, 0x810D1F1),
    'dragon_class': (0x8136F3E, 0x8136F92),
    'wearer_translation': (0x815AD18, 0x815B21F),
    'action_selector': (0x8197C8A, 0x81988EC),
    'cast_dispatch': (0x82F42F4, 0x82FA325),
    'cast_selector': (0x82FAAF0, 0x82FB128),
    'art_learn': (0x8306C9C, 0x8306D4D),
    'spell_learn': (0x83076AC, 0x8307778),
    'art_control': (0x8312C1C, 0x8316F4C),
    'armour_class': (0x8349242, 0x834995C),
    'item_class': (0x8352090, 0x8352478),
    'motion_lookup': (0x810D1F2, 0x810DBBC),
    'motion_queue_write': (0x819AB54,0x819ABBC),
    'motion_queue_tick': (0x82D9286,0x82E171D),
    'motion_immediate': (0x82D7FA2,0x82D8115),
    'secondary_dispatch': (0x8180B22,0x8184325),
    'secondary_idle': (0x8195B34,0x8197AA2),
    'secondary_attack': (0x81E04E0,0x81E61AB),
    'secondary_walk': (0x8240032,0x82449F8),
    'secondary_talk': (0x82EF858,0x82F2AA9),
    'actor_primary_82350c4': (0x82350C4,0x8240031),
    'motion_promote': (0x82D8116,0x82D81DD),
    'retarget_alive': (0x819AA32,0x819AA61),
    'retarget_eligible': (0x819A932,0x819A973),
    'retarget_distance': (0x8180522,0x81805BA),
    'retarget_radius': (0x81D2472,0x81D2579),
    'motion_install': (0x82D81DE, 0x82D85B4),
    'horn_action_guard': (0x81D3352, 0x81D8007),
    'ride_admission': (0x8136B78, 0x8136C0F),
    'ride_interaction': (0x81846D0, 0x818A605),
    'ride_dialog': (0x8566B76, 0x8567183),
    'ride_message': (0x85654FE, 0x85666FD),
    'texture_uppercase': (0x86055FC, 0x8605626),
    'texture_hash': (0x83CBB8E, 0x83CBC0A),
    'texture_probe': (0x83CBD9C, 0x83CBE36),
    'texture_lookup': (0x83C3FDE, 0x83C4017),
    'texture_node': (0x8068630, 0x806866F),
    'texture_payload': (0x8639822, 0x863984D),
    'node_span': (0x8069A80, 0x8069AD0),
    'texture_span': (0x8069B22, 0x8069B38),
    'texture_import': (0x8073226, 0x8073646),
    'texture_descriptor': (0x8071A68, 0x8071B2C),
    'texture_lock': (0x80898B8, 0x8089B7C),
    'combat_curve': (0x815D44C,0x815D5EB),
    'combat_resolution': (0x81FAC30,0x8204656),
    'receive_combat': (0x816C244,0x81804CB),
    'death_reward': (0x821369A,0x8213ED6),
    'xp_delivery': (0x82140EA,0x8216294),
    'death_generation': (0x81B0BC0,0x81B59E0),
    'generation_finalize': (0x81655F8,0x81656F0),
    'creature_save_load': (0x819CE16,0x819D7BD),
    'stat_save_load': (0x821F2F6,0x82205D5),
    'actor_acquisition': (0x819459A,0x8195B33),
    'actor_pursuit': (0x81D83E8,0x81E04DF),
    'actor_cover': (0x8307F80,0x8308525),
    'actor_wake': (0x82EC3CE,0x82EC6CA),
    'script_args': (0x826A014,0x826D9FF),
    'script_dispatch': (0x826DA00,0x8271275),
    'dialogue_load': (0x824B442,0x824B569),
    'dialogue_lookup': (0x825D466,0x825D527),
    'dialogue_compare': (0x8605928,0x8605931),
    'create_npc': (0x8283856,0x8288650),
    'set_npc_state': (0x8294750,0x8295AD2),
    'npc_talk_to': (0x82B17DC,0x82B1B73),
    'item_bounds': (0x8136782,0x8136798),
    'rune_descriptor': (0x81598C2,0x81598FB),
    'rune_use': (0x81ADA76,0x81ADE98),
    'rune_pool': (0x8588304,0x85883D6),
    'art_lookup': (0x8306C6A,0x8306C9C),
    'spell_lookup': (0x830740E,0x830743F),
    'script_sound': (0x82C217C,0x82C265C),
    'script_music': (0x82C9232,0x82C9594),
    'script_jingle': (0x82C9594,0x82C989A),
    'sound_lookup': (0x84C5DDC,0x84C5E3E),
    'dialogue_start': (0x825E2F2,0x825FFE1),
    'dialogue_choice': (0x825FFE2,0x82624B9),
    'quest_loss': (0x8298D44,0x8298E20),
    'item_footprint': (0x81390F0,0x81392E1),
    'item_pose': (0x814D4E8,0x814D708),
    'item_anchor': (0x814D708,0x814D771),
    'art_recovery': (0x82047D4,0x82049B5),
    'drop_subject': (0x81369A2,0x81369D0),
    'drop_mutation': (0x82CEA1E,0x82D0146),
    'drop_roll': (0x82D0146,0x82D023D),
    'spawn_clamp': (0x81806DC,0x8180A46),
    'shop_tabs': (0x8593D48,0x859477C),
    'shop_weight': (0x81599CA,0x81599F8),
    'shop_draw': (0x85902BA,0x8590330),
    'shop_value': (0x8350E18,0x8350EA2),
    'shop_quote': (0x83479EA,0x8347B15),
    'price_curve': (0x815A90A,0x815ABE7),
    'spell_effect': (0x82FB128,0x8306BB7),
    'meteor_create': (0x8457090,0x845732E),
    'meteor_tick': (0x84576D0,0x8457AC0),
    'effect_factory': (0x84B842E,0x84BB044),
    'teleport_shared': (0x843660A,0x8436696),
    'creature_voice': (0x84D847E,0x84E06E7),
    'refusal_opcode': (0x82C91EE,0x82C9231),
    'refusal_selector': (0x84EA202,0x84EADB9),
    'voice_gate': (0x84E69CC,0x84E6A0C),
    'voice_request': (0x84E746E,0x84E78C0),
    'voice_body_input': (0x80CCA20,0x80CE69E),
    'footstep': (0x84E3D4E,0x84E4E0B),
    'ranged_control': (0x81D3352,0x81D8007),
    'arrow_launch': (0x834E88A,0x834F141),
    'pistol_effect': (0x84B04C0,0x84B1125),
    'pistol_sound': (0x84B2066,0x84B2478),
    'sound_slot': (0x813655C,0x81365B5),
    'sound_profile': (0x813624C,0x813655B),
    'sound_action': (0x84CAF66,0x84D847D),
    'gfx_loader': (0x8501A40,0x8501C35),
    'sector_audio': (0x80DB27C,0x80DC037),
}
HERO_BITS = {1:1, 2:2, 3:4, 4:8, 5:16, 6:32, 7:32, 8:0x400000, 9:0x800000}
CLASS_MASK = 0xc0003f
ARMOUR = {6,17,18,19,21,22,23,24,25}


def native_bindings(db, inputs):
    reference = Path(__file__).resolve().parents[4]/'analysis/decomp/linux1002/sacred'
    source,_,digest = inputs.register(reference)
    if digest != REFERENCE:
        raise ValueError('unrecognized Linux analysis image')
    runtime = inputs.read('sacred')
    original = reference.read_bytes()
    for key,(begin,end) in OWNERS.items():
        start = artcoeffs._vaddr_to_off(runtime,begin)
        other = artcoeffs._vaddr_to_off(original,begin)
        span = runtime[start:start+end-begin]
        if len(span)!=end-begin or span != original[other:other+len(span)]:
            raise ValueError('different native selector: '+key)
        db.execute('INSERT INTO native_rule VALUES(?,?,?,?,?,?)',
                   (key,source,begin,start,len(span),hashlib.sha256(span).hexdigest()))
    base = artcoeffs._vaddr_to_off(runtime,0x87938E0)
    for row,name in enumerate(('idle','walk','run','fight_idle','attack_base','defend')):
        for mode in range(20):
            offset = base+4*(row*20+mode)
            motion, = struct.unpack_from('<I',runtime,offset)
            db.execute('INSERT INTO action_motion VALUES(?,?,?,?,?)',(row,name,mode,motion,offset))
    db.executemany('INSERT INTO hero_body VALUES(?,?,?)',
                   ((body,6 if body==7 else body,bit) for body,bit in HERO_BITS.items()))


def class_gate(category, typ, flags, mode, body, group):
    """Base descriptor class gate only. No level, rolled-instance or slot inference."""
    if flags & 0x40 or 1800 <= typ <= 1804:
        return 0,'nonhero'
    if body==3 and category==21:
        return 0,'mage_shoulders'
    if category==5 and ((body==8 and mode in (4,7,12)) or (body==9 and mode==7)
                        or (mode==3 and body not in (2,8))):
        return 0,'weapon_mode'
    if category==29 and body==8:
        return 0,'mount'
    if category==27:
        return None,'ammunition_not_wearable'
    if group and category not in (8,20):
        return None,'requires_translation'
    mask = flags & CLASS_MASK
    if category in ARMOUR and mask.bit_count()!=1:
        return None,'requires_normalization'
    if mask in (0,CLASS_MASK):
        return 1,'unrestricted_class'
    return int(bool(mask & HERO_BITS[body])),'class_mask'


def equipment(db, inputs):
    data = inputs.read('pak/weapon.pak')
    for typ,cat,mode,group,off in db.execute('''
        SELECT e.type,e.category,e.mode,e.armour_group,d.offset
        FROM equipment e JOIN equipment_descriptor d ON e.weapon_row=d.slot'''):
        identity,flags = struct.unpack_from('<II',data,off+128)
        if identity != typ:
            raise ValueError('descriptor type mismatch')
        db.execute('INSERT INTO item_restriction VALUES(?,?,?,?)',(typ,off+132,flags,flags & CLASS_MASK))
        for body in HERO_BITS:
            allowed,reason=class_gate(cat,typ,flags,mode,body,group)
            db.execute('INSERT INTO class_gate VALUES(?,?,?,?)',(typ,body,allowed,reason))


# Spell branches from the pinned 82FAAF0 selector. A default branch logs an
# error; it is not evidence that the game can successfully cast that spell.
FOOT = {
    84:(53,), 144:(49,), 145:(50,), 154:(15,23,43,52,57,60,62,63,67,69,70,71,72),
    155:(5,29,33,37,41,58,59,61,64,65), 156:(11,55),
    157:(17,20,21,22,25,26,30,31,32,34), 158:(13,28,40,56,66), 159:(19,39),
    160:(3,8,14,42), 161:(7,12,36), 162:(24,38), 163:(1,2,4,16,18,27,35), 164:(6,),
}
FOOT_ENUM = {key:motion for motion,ids in FOOT.items() for key in ids}
MOUNT_199 = {1,2,4,7,21,22,24,27,30,31,32,37,42}


def cast_selector(spell, body, actor_class, mounted):
    # 8136B78 rejects type 8 before the riding skill comparison. This is
    # distinct from the diagnostic default in the mounted spell switch.
    if mounted and body==8: return None,'ride_rejected'
    if body in (182,183): return 154,'body_override'
    if actor_class==10: return 81,'dragon_override'
    if mounted:
        if spell in MOUNT_199: return 199,'mounted'
        if 1<=spell<=43 or spell in (52,53) or 60<=spell<=67: return 197,'mounted'
        return None,'invalid_mounted_default'
    if body in (140,146) and spell in (13,15,22): return 147,'ice_elf_override'
    if body==141 and spell==17: return 154,'priestess_override'
    if spell in (9,10): return 154,'if_present_else_attack_selector'
    if spell in FOOT_ENUM: return FOOT_ENUM[spell],'on_foot'
    return None,'unrecognized_on_foot_branch'


def combat_control(art,body,mode,mounted):
    """Only the 8312C1C control-selection branch, not admission to it."""
    ranged=mode in (7,12)
    if art in (1003,1017): return 147,'conditional_jump'
    if art in (1013,1054): return (None,'range_refusal') if ranged else (148,'non_ranged')
    if art in (1018,1019):
        return (154 if body==141 else (149 if art==1018 else 152)),'body_branch'
    if art in (1020,1069,1070,1071):
        if ranged: return None,'separate_ranged_control'
        if art==1020:return 149,'non_ranged'
        if art==1069:return 153,'non_ranged'
        if art==1070:return (194,'mounted_target') if mounted else (None,'attack_selector')
        return {2:212,4:214,8:216}.get(mode,211),'attack_mode'
    if art==1072:return 81,'kick'
    return (147 if mode in (2,3) else 146),'dispatch_default_only'


def spells(db):
    # Store class-conditioned rules compactly, not one row per possible NPC
    # and spell combination. Learnability and actual possession remain separate.
    for family,ident in db.execute('SELECT family,id FROM spell'):
        if family=='spell':
            for body,cls in ((0,0),(0,10),(8,1),(140,12),(141,12),(146,12),(182,14),(183,9)):
                for mounted in (0,1):
                    motion,reason=cast_selector(ident,body,cls,mounted)
                    db.execute('INSERT INTO spell_selector VALUES(?,?,?,?,?,?)',
                               (ident,body,cls,mounted,motion,reason))
        else:
            for body in ((0,141) if ident in (1018,1019) else (0,)):
                for mounted in (0,1):
                    for mode in range(15):
                        motion,reason=combat_control(ident,body,mode,mounted)
                        db.execute('INSERT INTO art_selector VALUES(?,?,?,?,?,?)',
                                   (ident,body,mounted,mode,motion,reason))


# Retained retail frame, not a reconstruction of the hash buckets from names.
SNAPSHOT = {
    'capture.jsonl':'ff291c472a38270d9adccd3cca997c6c4f84ce9f7e84369cc1eb55dae5cd7dd7',
    'texture-manager.bin':'2fb1e0f968edc7d2a80a199d745eb1d446bad9a759c4e76d0dd068af674e97d5',
    'texture-hash16.bin':'2ac318b96f354855bb2abf0447679376e53d096400f3c3005a227f97e7a229d5',
    'texture-headers80.bin':'d400e9e87f22a3a491e0d7da8fbf43c836ffb5e8f867e394f7bc703ff8d012c9',
}


def texture_probe(key,seeds,buckets):
    # 83CBB8E hashes bytes, not Unicode code points. Preserve high bytes.
    words=[]
    for bank in (0,256,512):
        value,rolling=2146271213,0xeeeeeeee
        for char in key.encode('latin1').upper():
            value=seeds[bank+char]^((value+rolling)&0xffffffff)
            rolling=(char+value+33*rolling+3)&0xffffffff
        words.append(value)
    count=len(buckets)//16
    for step in range(count):
        slot=(words[0]+step)%count
        flags,a,b,entry=struct.unpack_from('<4I',buckets,16*slot)
        if not flags&1: return slot,step+1,None
        if a==words[1] and b==words[2]: return slot,step+1,entry
    raise ValueError('unterminated native texture hash probe')


def replay_textures(db,inputs):
    run=Path(__file__).resolve().parents[4]/'evidence/global-order-20260907/asset-glue-20260921'
    for name,digest in SNAPSHOT.items():
        if inputs.register(run/name)[2]!=digest:
            raise ValueError('retail texture snapshot changed: '+name)
    rows=[json.loads(line) for line in (run/'capture.jsonl').read_text().splitlines()]
    identity,snap,end=(next(row for row in rows if row['event']==kind)
                       for kind in ('identity','snapshot_complete','frame_end'))
    if (identity['sha256']!=inputs.register(inputs.root/'sacred')[2] or not identity['code_ranges_equal']
            or not all(end[k]==1 for k in ('snapshot_ready','consumer_verified','slots_restored'))
            or end['incomplete'] or any(snap[k] for k in ('incomplete','concurrent_changes','queued_without_owner_chain'))):
        raise ValueError('unqualified texture snapshot')
    manager=(run/'texture-manager.bin').read_bytes()
    headers=(run/'texture-headers80.bin').read_bytes()
    buckets=(run/'texture-hash16.bin').read_bytes()
    seeds=struct.unpack_from('<1280I',manager,168)
    count=sum(struct.unpack_from('<17I',manager,68))
    if (len(buckets)!=16*struct.unpack_from('<I',manager,152)[0] or len(headers)!=count*80
            or db.execute('SELECT count(*) FROM texture').fetchone()[0]!=count):
        raise ValueError('texture manager boundaries differ')
    for index,name in db.execute('SELECT id,name FROM texture WHERE offset>0'):
        if headers[index*80:index*80+32].split(b'\0',1)[0].upper()!=name.encode('latin1'):
            raise ValueError(f'installed texture header differs: {index}')
    loose={p.name.upper() for p in (inputs.root/'pak').iterdir()}
    # Include the near-name control even if no model requests it by name.
    for key,expected in db.execute('''SELECT DISTINCT lookup_name,texture_id FROM model_texture
                                      UNION SELECT name,id FROM texture WHERE id IN (8381,8382,7986)'''):
        slot,probes,found=texture_probe(key,seeds,buckets)
        if found!=expected:
            raise ValueError('captured native lookup and installed texture disagree: '+key)
        db.execute('INSERT INTO texture_probe VALUES(?,?,?,?,?)',(key,slot,probes,found,key in loose))


def motion_evidence(db,inputs):
    # A shipped header is primary. A merged cache is a cross-check only;
    # neither create one nor substitute a derived ordinal for a raw slot.
    path=inputs.root/'pak/models.tmp'
    if not path.exists(): return
    source,_,_=inputs.register(path)
    buf=path.read_bytes()
    models,animations=struct.unpack_from('<II',buf,16)
    if (buf[:4]!=b'MDT\x02' or len(buf)!=280+1194*models+256*animations
            or models!=db.execute('SELECT count(*) FROM models').fetchone()[0]
            or animations!=db.execute('SELECT count(*) FROM animations').fetchone()[0]
            or struct.unpack_from('<I',buf,8)[0]!=(inputs.root/'pak/models.pak').stat().st_size
            or struct.unpack_from('<I',buf,24)[0]!=db.execute(
                'SELECT sum(bytes) FROM source WHERE id IN (SELECT DISTINCT source FROM asset)').fetchone()[0]):
        raise ValueError('merged model cache does not match installed archives')
    for model,name in db.execute('SELECT ordinal,name FROM models WHERE root_ok'):
        base=280+1194*model
        if buf[base:base+64].split(b'\0',1)[0].upper()!=name.encode('latin1').upper():
            raise ValueError(f'merged model identity differs: {model}')
        raw=buf[base+112:base+1136]
        count=sum(bool(v) for v in struct.unpack('<256I',raw))
        db.execute('INSERT INTO merged_motion_check VALUES(?,?,?,?,?)',
                   (model,source,base+112,count,hashlib.sha256(raw).hexdigest()))


def texture_key(filename):
    if not filename: return None
    leaf=filename.replace('\\','/').rsplit('/',1)[-1]
    return leaf.rsplit('.',1)[0].encode('latin1').upper().decode('latin1')+'.TGA' if leaf else None


def textures(db,inputs,numbered):
    merged=0
    for _,path in numbered(inputs.root,'texture',15):
        source,_,_=inputs.register(path)
        count=pak.probe(path)[2]
        with path.open('rb') as f:
            for slot,(_,off,_) in enumerate(pak.blob_index(path,count)):
                name=width=height=kind=None
                if off:
                    if off < 256+12*count: raise ValueError('texture header inside index')
                    f.seek(off)
                    header=f.read(37)
                    if len(header)!=37: raise ValueError('short texture header')
                    name=header[:32].split(b'\0',1)[0].upper().decode('latin1') or None
                    width,height,kind=struct.unpack_from('<HHB',header,32)
                db.execute('INSERT INTO texture VALUES(?,?,?,?,?,?,?,?)',
                           (merged,source,slot,off,name,width,height,kind))
                merged+=1


def mesh(db,model,buf,base):
    if len(buf)<1136: raise ValueError('short model header')
    db.execute('INSERT INTO motion_header VALUES(?,?,?)',
               (model,base+112,hashlib.sha256(buf[112:1136]).hexdigest()))
    for motion,ordinal in enumerate(struct.unpack_from('<256I',buf,112)):
        if ordinal:
            db.execute('INSERT INTO motion_reference VALUES(?,?,?,?)',(model,motion,ordinal,base+112+4*motion))
    sec=grn.section_offset(64)
    nodes=grn.directory(buf,sec)
    if not nodes: raise ValueError(f'no mesh directory for model {model}')
    ext=grn.data_extensions(buf,sec,nodes,grn.strings(buf,sec,nodes))
    retail_links.bones(db,model,buf,sec,nodes,ext,base)

    def prop(j,key):
        if j>=len(nodes) or nodes[j]['tag']!=grn.TAG_DATA_EXTENSION_REFERENCE:return None
        index=grn.node_u32(buf,sec,nodes,j)
        if not index or index>len(ext):return None
        return ext[index-1]['props'].get(key)

    tex=material=group=0
    for j,node in enumerate(nodes):
        off=sec+node['rel']
        if node['tag']==0xca5e0303:
            filename=prop(j+1,'__FileName')
            name=prop(j+1,'__ObjectName')
            key=(name+'.TGA').encode('latin1').upper().decode('latin1') if name else None
            if not key or key!=texture_key(filename):
                raise ValueError(f'Granny object and filename keys disagree at {model}:{tex}')
            # 8069A80 uses the immediately following directory offset; the
            # 12-byte image descriptor is not embedded pixel data.
            payload=nodes[j+1]['rel']-node['rel']-12
            if payload<0 or off+12+payload>len(buf): raise ValueError('invalid texture node extent')
            db.execute('INSERT INTO texture_node VALUES(?,?,?,?,?)',(model,tex,base+off,key,payload))
            tex+=1
        elif node['tag']==0xca5e0d00:
            child=next((k for k in grn.direct_children(nodes,j) if nodes[k]['tag']==grn.TAG_DATA_EXTENSION_REFERENCE),len(nodes))
            ref,=struct.unpack_from('<I',buf,off+4)
            db.execute('INSERT INTO material VALUES(?,?,?,?,?)',
                       (model,material,base+off,prop(child,'__ObjectName'),ref-1 if ref else None))
            material+=1
        elif node['tag']==0xca5e0e02:
            form,ref=struct.unpack_from('<II',buf,off)
            db.execute('INSERT INTO draw_group VALUES(?,?,?,?,?)',
                       (model,group,base+off,form,ref-1 if ref else None))
            group+=1
