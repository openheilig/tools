"""Read retained evidence only; never infer a causal link between different runs."""
import gzip
import hashlib
import json
import struct

import globalres
from native_route import talk_trace_context
from retail_builds import require
from retail_media_evidence import PLUS, CAPTURE, PCM, text_index


def register(db,inputs,path,role,build='linux-installed'):
    source=inputs.register(path)[0]
    db.execute('INSERT INTO build_source VALUES(?,?,?)',(build,source,role))
    return source


def combat(db,inputs):
    # These pre-manifest logs have no executable digest. Keep them separate from qualified states.
    for leaf,expected in [('roll.log','fbbebdea41f57dd384c54849643373fee762952715dd92ff9c7c8b2b023d0415'),
                          ('dmg3.log','1fac21617afbece9f2f1a53e2d182a17b291e9c98eed8c45a14e772370d4097a')]:
        path=inputs.root.parent/'evidence'/leaf
        src,_,digest=inputs.register(path)
        require(digest==expected,'historical trace changed')
        db.execute("INSERT INTO build_source VALUES('lgp-combat-log',?,'historical trace')",(src,))
        rows=path.read_text(errors='replace').splitlines()
        for i,line in enumerate(rows):
            if line.startswith('ROLL '):
                values=[float(v.split('=')[1]) for v in line.split()[1:]]
                joined=rows[i+1].startswith('  JOIN ') if i+1<len(rows) else False
                if joined:require(float(rows[i+1].split('=')[1])==values[-1],'unpaired roll')
                db.execute('INSERT INTO hit_sample VALUES(?,?,?,?,?,?,?,?)',(src,i+1,*values,joined))
            if line.startswith('IN '):
                require(rows[i+5].startswith('OUT ') and [r.strip()[:3] for r in rows[i+1:i+4]]==['dmg','arm','res'],'damage block')
                levels=[int(v[4:]) for v in rows[i+4].split() if v.startswith('lvl=')]
                vectors=[list(map(float,r.split('[')[1].split(']')[0].split())) for r in (*rows[i+1:i+4],rows[i+5])]
                require(len(levels)==2 and all(len(v)==4 for v in vectors),'damage vector')
                for lane,values in enumerate(zip(*vectors)):
                    db.execute('INSERT INTO damage_sample VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                               (src,i+1,lane,int(line.split()[1].split('=')[1]),*levels,float(line.split('lvlterm=')[1]),*values))


# Completed, zero-drop RE3 sessions only. Each run binds the complete raw trace.
TRACES={
    'gameplay-04':'240683d3fe12e3a63916b26ad86e2223a36149ece7f5ffec8ca95b4a61212049',
    'gameplay-05':'22cc2cd1c4115242f0c9f2fbc093e9d64c195ff216aab32c04e865976f4b2485',
    'gameplay-07':'74e36a553cb4b5937c350cf5e4538a2ef7ceff9c327af3d00b846530711079c9',
    'gameplay-08':'885678c2e419457ff092d570de567f0e17b8c12da9765f0fdf15b9d1c7944a8d',
    'gameplay-09':'b84b7cddbf874f697309b71d4d4b87291c08a671ff1b33b99f48e8260d75c748',
    'load-05':'7923a376c3090a50e7507ca68a8d91256727b6ac50d5b183e1708ce203db5f57',
    'load-07':'5e68ba8c0056ea8faa6ce70a0d5aafd14b6f22837183f90ef4a80bc5c303bfb5',
    'load-08':'92e7dc00392159ed28107376f8851f8268dd9fa8145eea251ab5c6b70f785e21',
}


def talk_controls(db,inputs,directory,run):
    path=directory/'talk-trace.jsonl'
    require(inputs.register(path)[2]==run['talk_trace_sha256'] and run['talk_trace_requested']
            and talk_trace_context(directory,True)==run['talk_trace_context'],'unverified TALK trace')
    source=register(db,inputs,path,'control clocks')
    rows=[json.loads(line) for line in path.read_bytes().splitlines()]
    requests=[]
    promotions={}
    for before,after in zip(rows,rows[1:]):
        if before['event']=='request_clock':
            requests.append(before)
        if before['event']!='promotion_before' or not before['pending'][1]:continue
        require(after['event']=='promotion_after' and after['active']==before['pending']
                and after['motion']==before['pending_selector'] and not any(after['pending'])
                and all(after[k]==before[k] for k in ('ref','type','actor_address','caller_pc')),
                'unpaired promotion')
        binding=(before['ref'],before['type'],before['actor_address'],after['motion'],*after['active'])
        require(binding not in promotions,'ambiguous control lifetime')
        promotions[binding]=before
    return source,iter(requests),promotions


def actor_key(obj):
    return obj['ref'],obj['type'],obj['address'],obj.get('generation_byte56')


def supplemental_runs(db,inputs,work,exe_sha):
    """Older observers lack some identity fields. Keep their evidence out of the strict trace tables."""
    root=inputs.root.parent
    decision=work/'catalogue-capture-01/decision.json'
    require(inputs.register(decision)[2]=='e721e42fd06af32302eba761bfb6a54e5a7e01d9cbee72e926fcec1b10091b26','capture review changed')
    register(db,inputs,decision,'capture review')
    review=json.loads(decision.read_bytes())
    report=review['arrival_report']
    require(inputs.register(root/report['file'])[2]==report['sha256'],'arrival report changed')
    report_source=register(db,inputs,root/report['file'],'arrival report')
    arrival=json.loads((root/report['file']).read_bytes())
    for binding in review['retained_runs']:
        manifest=(root/binding['file']).resolve()
        directory=manifest.parent
        name=directory.name
        require(inputs.register(manifest)[2]==binding['sha256'],'supplement manifest changed')
        run=json.loads(manifest.read_bytes())
        path=directory/'gameplay-trace.jsonl'
        end=run['gameplay_trace_summary']['shutdown']
        require(run['complete'] and run['exit_code']==0 and run['executable_sha256']==exe_sha
                and end['counts_consistent'] and not end['log_write_error'] and not end['unfinished_calls']
                and end['scope']['dropped']==0 and inputs.register(path)[2]==run['gameplay_trace_sha256'],'incomplete supplement')
        talk,_,promotions=talk_controls(db,inputs,directory,run)
        db.execute('INSERT INTO capture_run VALUES(?,?,?,?,?)',(name,directory.parent.name,
                   register(db,inputs,manifest,'supplement manifest'),register(db,inputs,path,'supplement gameplay'),talk))
        active={}
        chain={}
        count=0
        with path.open('rb') as f:
            for line in f:
                if not line.startswith(b'{"event":"gameplay_observation"'):continue
                count+=1
                kind=line.split(b'"',11)[9]
                if name=='arrival117-01' and kind in (b'generated_item',b'create',b'pickup',b'potion_activate'):
                    event=json.loads(line)
                    if event['serial'] in (131268,131272,131279,145177,145184,147947,147948):
                        chain[event['serial']]=event
                if kind not in (b'control_promote_committed',b'potion_activate'):continue
                e=json.loads(line)
                a,b=e['objects']
                require(e['exactframe'] and not e['issues'] and a['available'] and not a['issues'],'unqualified supplemental event')
                if kind==b'potion_activate':
                    require(b['available'] and not b['issues'] and e['args_u32']==[a['address'],b['ref']],'item identity')
                    key=(e['call_id'],e['frame'],actor_key(a),actor_key(b))
                    s=a['creature_tuple']
                    if e['phase']=='enter':
                        require(e['serial']==e['call_id'] and key not in active,'duplicate activation')
                        active[key]=s
                    else:
                        before=active.pop(key)
                        require(e['phase']=='return' and before['hp_cap']==s['hp_cap'],'activation return')
                        db.execute('INSERT INTO item_activation VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                                   (name,e['call_id'],e['serial'],e['frame'],a['ref'],*actor_key(b),
                                    before['hp_live'],s['hp_live'],s['hp_cap'],e['return_eax']))
                    continue
                raw=bytes.fromhex(a['raw_hex'])
                state=a['creature_tuple']
                motion=struct.unpack_from('<I',raw,100)[0]
                handle=state['active']
                require(e['phase']=='source_point' and e['source_pc']==0x82d81c1 and e['caller_pc']==0
                        and handle==state['pending'] and handle[1] and motion==struct.unpack_from('<I',raw,577)[0],
                        'unrecognized promotion probe')
                before=promotions.pop((a['ref'],a['type'],a['address'],motion,*handle),None)
                if before:
                    require(before['deadline_words']==state['deadline_bits'] and before['state']==state['state'],'promotion state differs')
                db.execute('INSERT INTO capture_motion VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                           (name,e['serial'],e['frame'],*actor_key(a),motion,*handle,e['frame_pointer'],
                            before['serial'] if before else None,before['caller_pc'] if before else None))
        require(not active and not promotions and count==end['scope']['logged'],'incomplete supplement: '+name)
        if name=='arrival117-01':
            require(arrival['run']==binding and arrival['FINISH'] and not arrival['source_admitted'],'arrival qualification mismatch')
            arrival_item(db,inputs,directory,run,chain,arrival['acquired_item'],report_source)


def arrival_item(db,inputs,directory,run,chain,item,report):
    generated,created,returned,pickup,picked,use,refused=(chain[k] for k in sorted(chain))
    identity=actor_key(created['objects'][1])
    require(identity[:3]==(item['ref'],item['type'],item['address']) and identity[3] is not None
            and all(e['exactframe'] and not e['issues'] for e in chain.values())
            and generated['call_id']==created['parent_call_id']==returned['call_id']
            and generated['kind']==returned['kind']=='generated_item' and created['kind']=='create'
            and created['return_eax']==returned['return_eax']==item['ref']
            and pickup['kind']==picked['kind']=='pickup' and pickup['call_id']==picked['call_id']
            and picked['return_eax']==1 and use['kind']==refused['kind']=='potion_activate'
            and use['call_id']==refused['call_id'] and refused['return_eax']==0
            and all(actor_key(e['objects'][1])==identity for e in (pickup,picked,use,refused)),'arrival item chain')
    for cap in run['captures']:
        if cap['frame']<created['frame']:continue
        path=directory/cap['state']
        require(path.parent==directory and inputs.register(path)[2]==cap['state_sha256'],'arrival snapshot digest')
        state=json.loads(path.read_bytes())
        require(state['valid'] and state['qualified'] and state['item_census']['complete']
                and state['frame']==cap['frame'],'arrival snapshot scope')
        obj,=(o for o in state['item_census']['items'] if o['ref']==item['ref'])
        require(obj['qualified'] and not obj['destroyed'] and obj['type']==item['type']
                and obj['address']==item['address'],'arrival instance changed')
        db.execute('INSERT INTO pickup_observation VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                   (directory.name,use['call_id'],report,register(db,inputs,path,'arrival item snapshot'),
                    created['frame'],picked['frame'],cap['frame'],obj['ground_candidate'],obj['carried_join'],
                    obj['equipped_join'],hashlib.sha256(bytes.fromhex(obj['instance_block280'])).hexdigest()))


def clock_value(words):
    return struct.unpack('<d',struct.pack('<2I',*words))[0]


def observe_queue(commands,actor,e):
    # The 21-byte follow-up command (+532) precedes the pending handle (+565).
    o=e['objects'][0]
    raw=bytes.fromhex(o['raw_hex'])
    fields=struct.unpack_from('<IIBffI',raw,532)
    previous=commands.get(actor)
    if fields[0]:
        if not previous or previous[0]!=fields:
            commands[actor]=(fields,e['serial'],e['frame'],e['kind'],e['phase'],e['call_id'],*o['creature_tuple']['state'][2:])
    elif previous and struct.unpack_from('<I',raw,577)[0]!=previous[0][0]:
        del commands[actor]


# Both i386 comparisons multiply the integer remainder by the same 32-bit
# constant. The product is exact in binary64 for the observed 0..1000 domain.
HIT_SCALE=struct.unpack('<f',bytes.fromhex('6f12833a'))[0]
ROLL_SITES={'damage_hit_roll_a':0x81fc5f8,'damage_hit_roll_b':0x81fc710}


def hit_passes(draw,chance):
    require(0<=draw<=0x7fffffff and 0<=chance<=1,'invalid native hit check')
    return draw%1001*HIT_SCALE<=chance


def damage_operand(event,name,size):
    operand,=(o for o in event['source_operands'] if o['name']==name)
    raw=bytes.fromhex(operand['hex'])
    require(operand['available'] and operand['length']==len(raw)==size,'invalid damage operand: '+name)
    return operand['address'],raw


def strike_point(db,run,event,owner,curve):
    kind=event['kind']
    serial=event['serial']
    site=event['source_pc']
    call=event['parent_call_id']
    args=event['args_u32']
    require(owner['kind']=='damage' and event['frame']==owner['frame']
            and event['phase']=='source_point' and call<serial,'damage source point escaped its owner')
    if kind=='damage_prehit':
        _,lanes=damage_operand(event,'damage_channels244',16)
        require(site==0x82017da and args[1]==owner['objects'][0]['creature_tuple']['hp_live'],'pre-hit HP mismatch')
        db.execute('INSERT INTO strike_prehit VALUES(?,?,?,?,?,?,?,?,?,?)',
                   (run,call,serial,site,args[1],args[2],*struct.unpack('<4f',lanes)))
        return
    address,raw=damage_operand(event,'tohit_threshold_local1f0',4)
    require(site==ROLL_SITES[kind] and curve['serial']==serial-1 and curve['frame']==event['frame']
            and curve['args_u32'][3:]==[0x3f800000,0x3f000000,address]
            and raw==struct.pack('<I',curve['source_globals_u32'][0]),'hit threshold not owned by curve')
    attack,defence=struct.unpack('<2f',struct.pack('<2I',*curve['args_u32'][1:3]))
    require(attack>=0 and defence>0.001 and raw==struct.pack('<f',attack/(attack+defence)),'hit curve mismatch')
    chance,=struct.unpack('<f',raw)
    draw=args[0]
    db.execute('INSERT INTO strike_roll VALUES(?,?,?,?,?,?,?,?,?,?,?)',
               (run,call,serial,curve['serial'],site,draw,attack,defence,chance,draw%1001*HIT_SCALE,hit_passes(draw,chance)))


FOLLOWUP_EVENTS={b'creature_receive',b'reward_amount',b'reward_creature_row',b'xp_delivery',
                 b'generated_item',b'create',b'generated_finalize'}


def death_followup(db,run,damage,closed,events):
    receive=closed['call_id']
    call=damage['call_id']
    victim,attacker=map(actor_key,damage['objects'])
    require(closed['phase']=='return' and receive==damage['parent_call_id']
            and closed['frame']==damage['frame'] and victim==actor_key(closed['objects'][0]),'death receiver differs')
    db.execute('INSERT INTO lethal_followup VALUES(?,?,?,?)',(run,call,receive,closed['serial']))

    def entry(result):
        before,=(e for e in events if e['phase']=='enter' and e['call_id']==result['call_id'])
        require(before['kind']==result['kind'] and before['args_u32']==result['args_u32']
                and before['parent_call_id']==result['parent_call_id']
                and before['serial']==before['call_id']<result['serial']<closed['serial'],'unmatched follow-up')
        return before

    for result in events:
        if result['phase']!='return':continue
        if result['kind']=='xp_delivery':
            packet,=(e for e in events if e['kind']=='creature_receive' and e['phase']=='return'
                    and e['call_id']==result['parent_call_id'] and e['parent_call_id']==receive)
            before=entry(result)
            start=entry(packet)
            require((start['event_operand']['class'],start['event_operand']['type'],start['event_operand']['selector'])==(7,35,269)
                    and start['event_operand']['payload24']==victim[0] and start['event_operand']==packet['event_operand']
                    and start['serial']<before['serial']<result['serial']<packet['serial']
                    and all(actor_key(e['objects'][0])==attacker for e in (start,packet,before,result)),'XP packet differs')
            estimate,=(e for e in events if e['kind']=='reward_amount' and e['phase']=='return' and e['parent_call_id']==receive
                       and e['serial']<start['serial'] and list(map(actor_key,e['objects']))==[victim,attacker])
            est=entry(estimate)
            row,=(e for e in events if e['kind']=='reward_creature_row' and e['parent_call_id']==estimate['call_id'])
            _,coeffs=damage_operand(row,'selected_creature_coefficients12',12)
            require(est['serial']<row['serial']<estimate['serial'],'coefficient row order')
            typ,_,ea,eb=struct.unpack('<IIHH',coeffs)
            xp0=before['objects'][0]['creature_tuple']['xp']
            xp1=result['objects'][0]['creature_tuple']['xp']
            amount=result['args_u32'][1]
            require(typ==victim[1] and amount==estimate['return_eax']==xp1-xp0,'XP amount differs')
            db.execute('INSERT INTO death_reward VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (run,call,estimate['call_id'],estimate['serial'],row['serial'],*est['args_u32'][1:3],ea,eb,
                        estimate['return_eax'],packet['call_id'],result['call_id'],result['serial'],xp0,xp1,amount))
        elif result['kind']=='generated_item' and result['parent_call_id']==receive:
            before=entry(result)
            ident=result['call_id']
            ref=result['return_eax']
            require(result['generator_call_id']==ident and all(actor_key(e['objects'][0])==victim for e in (before,result)),
                    'wrong generation owner')
            typ=address=generation=digest=create_serial=finalize_serial=None
            if ref:
                create,=(e for e in events if e['kind']=='create' and e['phase']=='return'
                         and e['generator_call_id']==ident and e['parent_call_id']==ident and e['return_eax']==ref)
                final,=(e for e in events if e['kind']=='generated_finalize' and e['phase']=='return'
                        and e['generator_call_id']==ident and e['parent_call_id']==ident)
                entry(create);entry(final)
                obj=create['objects'][1]
                created,typ,address,generation=actor_key(obj)
                require(ref==created and actor_key(final['objects'][0])==(created,typ,address,generation)
                        and obj['available'] and generation is not None
                        and before['serial']<create['serial']<final['serial']<result['serial'],'generation lifetime differs')
                _,block=damage_operand(final,'finalized_inline130',130)
                digest=hashlib.sha256(block).hexdigest()
                create_serial,finalize_serial=create['serial'],final['serial']
            db.execute('INSERT INTO death_generator VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                       (run,call,ident,result['serial'],ref,typ,address,generation,digest,create_serial,finalize_serial))


def trace_calls(db,inputs,reverse,exe_sha):
    kinds={b'attack_dispatch',b'creature_receive',b'damage',b'control_request',
           b'control_promote_committed',b'art_secondary',b'art_retarget_alive_result',b'hp_cache_tick',
           b'art_retarget_eligible',b'art_retarget_distance',b'art_retarget_radius',
           b'damage_hit_roll_a',b'damage_hit_roll_b',b'damage_prehit',b'hit_damage_curve'}
    def identity(o):
        return o['ref'],o['type'],o['address'],o['generation_byte56']
    for suffix,digest in TRACES.items():
        key='consolidated-'+suffix
        manifest=reverse/key/'run.json'
        path=reverse/key/'gameplay-trace.jsonl'
        require(inputs.register(manifest)[2]==digest,'unverified trace run: '+key)
        run=json.loads(manifest.read_bytes())
        summary=run['gameplay_trace_summary']
        end=summary['shutdown']
        require(run['complete'] and run['exit_code']==0 and run['executable_sha256']==exe_sha
                and end['counts_consistent'] and not end['log_write_error'] and not end['unfinished_calls']
                and not end['scope']['dropped'] and inputs.register(path)[2]==run['gameplay_trace_sha256'],'trace binding: '+key)
        db.execute('INSERT INTO trace_run VALUES(?,?,?,?)',(key,register(db,inputs,manifest,'combat manifest'),
                   register(db,inputs,path,'combat trace'),summary['observations']))
        talk_source,clocks,promotions=talk_controls(db,inputs,path.parent,run)
        commands={}
        pending={}
        requesting={}
        queued={}
        observed={}
        curves={}
        deaths={}
        count=0
        with path.open('rb') as f:
            for line in f:
                if not line.startswith(b'{"event":"gameplay_observation"'):continue
                count+=1
                # Skip unrelated, multi-kilobyte operand dumps in the digest-pinned v1 envelopes.
                event_kind=line.split(b'"',11)[9]
                if event_kind not in kinds and not (deaths and event_kind in FOLLOWUP_EVENTS):continue
                e=json.loads(line)
                call=e['call_id'];parent=e['parent_call_id'];kind=e['kind']
                if deaths and event_kind in FOLLOWUP_EVENTS:
                    for damage,owners,events in deaths.values():
                        if parent not in owners:continue
                        require(e['frame']==damage['frame'] and e['exactframe'] and not e['issues']
                                and not any(o['issues'] for o in e['objects']),'invalid lethal follow-up')
                        events.append(e)
                        if e['phase']=='enter':owners.add(call)
                if event_kind not in kinds:continue
                if kind=='creature_receive' and pending.get(parent,{}).get('kind')!='attack_dispatch':continue
                if kind=='hp_cache_tick':
                    o=e['objects'][0]
                    if e['exactframe'] and not e['issues'] and not o['issues'] and o['identity_basis']=='live_manager_roundtrip':
                        observe_queue(commands,identity(o),e)
                        handles=o['creature_tuple']['pending']
                        if handles[1]:
                            raw=bytes.fromhex(o['raw_hex'])
                            selector=struct.unpack_from('<I',raw,577)[0]
                            previous=struct.unpack_from('<I',raw,100)[0]
                            observed.setdefault((identity(o),selector,*handles),(e['serial'],e['frame'],e['phase'],previous))
                    continue
                require(e['exactframe'] and not e['issues'] and not any(o['issues'] for o in e['objects']),'invalid combat event')
                if kind=='hit_damage_curve':
                    if e['phase']=='return' and e['args_u32'][5]:
                        require(e['source_pc']==0x815d5e4 and pending[parent]['kind']=='damage','unowned hit curve')
                        curves[parent]=e
                    continue
                if kind in ROLL_SITES or kind=='damage_prehit':
                    strike_point(db,key,e,pending[parent],curves.pop(parent) if kind in ROLL_SITES else None)
                    continue
                obj=e['objects'][0]
                actor=identity(obj)
                state=obj['creature_tuple']
                if kind in ('control_request','control_promote_committed','attack_dispatch','art_secondary'):
                    observe_queue(commands,actor,e)
                if kind in ('control_promote_committed','control_request','art_retarget_alive_result','art_secondary'):
                    require(obj['identity_basis']=='live_manager_roundtrip' and obj['address']==e['args_u32'][0],'actor identity')
                if kind=='art_retarget_alive_result':
                    require(e['phase']=='source_point' and e['source_pc']==0x831445c and pending[parent]['kind']=='art_secondary'
                            and pending[parent]['frame']==e['frame'],'unowned alive check')
                    db.execute('INSERT INTO target_life VALUES(?,?,?,?,?,?,?,?,?,?)',
                               (key,e['serial'],parent,e['frame'],*actor,state['hp_live'],e['args_u32'][1]&255))
                    continue
                if kind=='control_promote_committed':
                    raw=bytes.fromhex(obj['raw_hex'])
                    motion=struct.unpack_from('<I',raw,100)[0]
                    handle=state['active']
                    require(e['phase']=='source_point' and e['source_pc']==0x82d81c1 and handle[1]
                            and handle==state['pending'] and motion==struct.unpack_from('<I',raw,577)[0],'promotion mismatch')
                    # A new request can promote the PREVIOUS pending control before installing its own.
                    prior=queued.pop(actor,None)
                    current=requesting.get(actor)
                    request,linkage=None,'unlinked'
                    if prior and prior[1:]==(motion,handle):
                        request,linkage=prior[0],'deferred'
                    elif current and current['args_u32'][1]==motion and current['objects'][0]['creature_tuple']['pending']!=handle:
                        request,linkage=current['call_id'],'inline'
                        current['committed']=handle
                    command=commands.get(actor)
                    if command and command[0][0]==motion:
                        del commands[actor]
                        if request is None:linkage='queued'
                    db.execute('INSERT INTO motion_commit VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                               (key,e['serial'],e['frame'],*actor,motion,*handle,request,linkage,e['frame_pointer']))
                    if linkage=='queued':
                        fields,first,frame,event,phase,origin,secondary,sub=command
                        require(first<e['serial'],'queue not observed before promotion')
                        db.execute('INSERT INTO queued_motion VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                                   (key,e['serial'],first,frame,event,phase,origin,*fields,secondary,sub))
                    if obj['type'] in (1,679):
                        before=promotions.pop((*actor[:3],motion,*handle))
                        require(before['deadline_words']==state['deadline_bits'] and before['state']==state['state'],
                                'TALK promotion state mismatch')
                        clock=clock_value(before['clock_words']) if before['clock_authoritative'] else None
                        db.execute('INSERT INTO promotion_caller VALUES(?,?,?,?,?,?,?,?)',
                                   (key,e['serial'],talk_source,before['serial'],before['caller_pc'],before['motion'],
                                    clock_value(before['deadline_words']),clock))
                    witness=observed.pop((actor,motion,*handle),None)
                    if witness:
                        db.execute('INSERT INTO pending_witness VALUES(?,?,?,?,?,?)',(key,e['serial'],*witness))
                    continue
                if e['phase']=='enter':
                    if kind=='control_request':
                        require(actor not in requesting,'nested control request for same actor')
                        requesting[actor]=e
                    require(call==e['serial'] and call not in pending,'repeated combat entry')
                    pending[call]=e
                    continue
                start=pending.pop(call)
                a,b=start['objects']
                require(e['phase']=='return' and e['serial']>call and start['kind']==kind and start['parent_call_id']==parent
                        and start['frame']==e['frame'] and start['args_u32']==e['args_u32']
                        and [identity(a),identity(b)]==list(map(identity,e['objects'])),'combat identity changed')
                stats=a['creature_tuple']
                arg=e['args_u32'][0 if kind=='art_retarget_radius' else 1]
                db.execute('INSERT INTO trace_call VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                           (key,call,e['serial'],parent,e['frame'],kind,*identity(a),*identity(b),stats['state'][0],
                            stats['state'][2],arg,e['return_eax'],stats['hp_live'],state['hp_live'],start['caller_pc']))
                if kind=='creature_receive' and call in deaths:
                    damage,_,events=deaths.pop(call)
                    death_followup(db,key,damage,e,events)
                if kind=='damage' and stats['hp_live']>0 and state['hp_live']==0:
                    require(parent in pending and pending[parent]['kind']=='creature_receive' and parent not in deaths,
                            'lethal call has no enclosing receiver')
                    deaths[parent]=(e,{parent},[])
                if kind=='control_request':
                    requesting.pop(actor)
                    if obj['type'] in (1,679):
                        t=next(clocks)
                        require((t['ref'],t['type'],t['actor_address'],t['requested_selector'],t['caller_pc'])==
                                (*actor[:3],arg,start['caller_pc']) and t['state']==state['state'],'TALK request mismatch')
                        now=clock_value(t['clock_words'])
                        duration=struct.unpack('<f',struct.pack('<I',t['duration_bits']))[0]
                        deadline=clock_value(state['deadline_bits']) if state['pending'][1] else None
                        require(deadline is None or now+duration==deadline,'pending deadline mismatch')
                        db.execute('INSERT INTO request_clock VALUES(?,?,?,?,?,?,?,?)',
                                   (key,call,talk_source,t['serial'],t['caller_pc'],now,duration,deadline))
                    raw=bytes.fromhex(obj['raw_hex'])
                    if 'committed' in start:
                        require(state['active']==start['committed'] and struct.unpack_from('<I',raw,100)[0]==arg,'inline control mismatch')
                    if state['pending'][1] and state['pending']!=stats['pending'] and struct.unpack_from('<I',raw,577)[0]==arg:
                        queued[actor]=(call,arg,state['pending'])
                elif kind=='art_secondary':
                    before,art=struct.unpack_from('<I28xI',bytes.fromhex(stats['secondary340_hex']))
                    after,returned_art=struct.unpack_from('<I28xI',bytes.fromhex(state['secondary340_hex']))
                    require(art==returned_art,'art changed within secondary call')
                    db.execute('INSERT INTO art_cycle VALUES(?,?,?,?,?)',(key,call,art,before,after))
        require(not pending and not curves and not deaths and count==summary['observations'],'incomplete trace: '+key)
        require(not promotions and next(clocks,None) is None,'unmatched TALK controls: '+key)
    require(db.execute("SELECT count(*) FROM trace_call WHERE kind='damage'").fetchone()==
            db.execute('SELECT count(*) FROM retail_strike').fetchone(),'unlinked damage call')


# Menu shots are chosen by input phase, not by searching for HP matching the restart.
# Only these retained hero-first saves have the verified A0 layout below.
SAVES={
    'continuous-native-08':(139350,'ab72f8e18a515a043a16891733c7564f5c4108c41e5bb76ccffa9b82f210aa61',('continuous-restart-09','continuous-restart-10')),
    'native-survival-c4-30':(118900,'73d69bda5b2c52fc62c0358ed91affb8b3f067a07d0e5a909a005ce3c3fd36e7',('native-survival-restart-31',)),
    'native-maintained-full-27':(139350,'73655c1236de5797d68cf8fb708e39e1b7a38957337c10d636fa9154c72888cf',('native-maintained-restart-28',)),
    'loot-equip-05':(36650,'213501878110985677a37d35612689aae65b8ba3dd3aad2d94f44cc79b74e36c',('loot-restart-06',)),
    'consolidated-gameplay-08':(250765,'e1488969ebfd104e851c34cf48140a9a37e6149a95540e6dd5c49c3902ef1f5c',('consolidated-load-08',)),
}


def save_head(data):
    require(len(data)>=1001 and struct.unpack_from('<4I',data,8)==(0,3,0xbaadbeef,0xfeedf00d)
            and struct.unpack_from('<I',data,267)[0]==0xc0def00d
            and struct.unpack_from('<I',data,965)[0]==0xdeadbeef,'unrecognized A0 hero head')
    # 0819CE16 filters the 19 worn refs, then passes actor+936 to 0821F2F6.
    # After the stat marker: +288 (24 bytes), then +8 (238 bytes); XP is +12.
    return (struct.unpack_from('<2I',data,44)+struct.unpack_from('<3i',data,969)+struct.unpack_from('<I',data,997),
            struct.unpack_from('<19I',data,439))


def load_events(db,inputs,root,paths):
    path=root/'milestone-0.0.1-qualification/reverse/build53-results/result.json'
    require(inputs.register(path)[2]=='40b51ecee1317fea2236e03a042d06f2ab6d19d475424f096edd0ac2e069b9a8','load report changed')
    register(db,inputs,path,'load report')
    result=json.loads(path.read_bytes())
    for name in ('gameplay','fresh'):
        run=result[name]['run']
        require(inputs.register(root.parent/run['file'])[2]==run['sha256']
                and (root.parent/run['file']).parent.resolve()==paths['consolidated-gameplay-08' if name=='gameplay' else 'consolidated-load-08'],'load run mismatch')
    cut=result['first_load_cut']
    receipt=cut['source_timeline']
    path=root.parent/receipt['file']
    require(inputs.register(path)[2]==receipt['sha256'],'load chronology changed')
    src=register(db,inputs,path,'load chronology')
    trace=json.loads(path.read_bytes())
    restart='consolidated-load-08'
    first=db.execute('SELECT frame,hp_cached,hp_max,hp FROM history_frame WHERE run=? AND seq=0',(restart,)).fetchone()
    require(first==(trace['first_loaded_capture_frame'],*cut['captured_loaded_cache_max_live']),'load image mismatch')
    # Damage returns also occur in the stat-change stream. Keep each serial once.
    events={}
    for event,phase,frame,serial,stats in trace['actual_hero_stat_changes']+trace['actual_damage_observations']:
        row=(restart,src,serial,frame,event,phase,*stats)
        require(trace['reader_return_frame']<frame<first[0] and events.setdefault(serial,row)==row,'load event conflict')
    db.executemany('INSERT INTO load_event VALUES(?,?,?,?,?,?,?,?,?)',events.values())


OUTLAW='outlaw-x11-first-01'


def outlaw_evidence(db,inputs,folder,run):
    base=folder.parents[1]
    def checked(path,digest,role):
        require(inputs.register(path)[2]==digest,'Outlaw binding changed: '+path.name)
        return register(db,inputs,path,role)

    receipt=checked(base/'verification.json','75b9630be8927fd88309fe1cbb59cca3182a718e754b6226d48336301915625f','Outlaw verification')
    proof=json.loads((base/'verification.json').read_bytes())
    claim=base.parent/'native-launch-claims/86cf98b375a376e83d48203ac781115e760c4a4305d0c1099b66aa9b252432e4-catalogue-outlaw-x11-first-v1.json'
    checked(claim,proof['claim_sha256'],'Outlaw claim')
    record=json.loads(claim.read_bytes())
    checked(base/'permit.json',record['permit_sha256'],'Outlaw permit')
    permit=json.loads((base/'permit.json').read_bytes())
    checked(base/'qualification.json',permit['qualification'],'Outlaw qualification')
    scope=permit['scope']
    require(scope==json.loads((base/'qualification.json').read_bytes()) and scope['kind']==record['kind']
            and scope['output']==record['output'] and scope['shots']==[c['shot_ms'] for c in run['captures']]
            and len(run['captures'])==proof['verified_captures'] and run['exit_code']==0
            and run['owned_finish_termination'] and not run['gameplay_trace_requested'],'wrong Outlaw scope')
    checked(folder/'run.json',proof['run_sha256'],'Outlaw manifest')
    checked(base/'play.sh',run['launcher_sha256'],'isolated launcher')
    for leaf,digest in run['preload_sha256'].items():
        checked(base/'build'/leaf,digest,'Outlaw preload')
    content=folder/'runtime-content.json'
    checked(content,run['runtime_content']['sha256'],'Outlaw content')
    measured=json.loads(content.read_bytes())
    require(measured['unchanged'] and measured['run_id']==run['run_id'] and measured['before']==measured['after']
            and measured['before']['identity']['sha256']==run['runtime_content']['content_sha256'],'Outlaw content differs')
    checked(folder/'relay.jsonl',run['relay_trace_sha256'],'Outlaw relay')
    checked(folder/'clock-correction.jsonl',run['clock_correction']['sha256'],'Outlaw clock')
    source=checked(folder/'outlaw-promotion.json',proof['witness_sha256'],'Outlaw transition')
    w=json.loads((folder/'outlaw-promotion.json').read_bytes())
    require(w['caller_pc']==int(proof['caller_return_pc'],16) and (w['type'],w['previous_motion'],w['motion'])==(313,104,1)
            and not proof['historical_caller_proved'],'wrong transition')
    insert='INSERT INTO live_promotion VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)'
    db.execute(insert,(OUTLAW,source,receipt,None,w['ref'],w['type'],w['address'],w['generation'],
                       w['previous_motion'],w['motion'],*w['active'],w['caller_pc']))
    talk,_,events=talk_controls(db,inputs,folder,run)
    for (actor,typ,address,motion,*handle),before in events.items():
        db.execute(insert,(OUTLAW,talk,receipt,before['serial'],actor,typ,address,None,
                           before['motion'],motion,*handle,before['caller_pc']))
    return proof


def control_snapshot(db,inputs,folder,run,cap,frame,state):
    provenance=state['runtime_provenance']
    path=folder/cap['image']
    require(path.parent==folder and inputs.register(path)[2]==cap['image_sha256']
            and provenance['run_id']==run['run_id'] and provenance['content_sha256']==run['runtime_content']['content_sha256']
            and provenance['settings_sha256']==run['input_settings_sha256'],'Outlaw frame mismatch')
    image=register(db,inputs,path,'Outlaw frame')
    actors=[state['hero']]
    actors.extend(row['actor'] for row in state['tot1_actors']['actors'] if row['identity_match'] and not row.get('retired'))
    db.executemany('INSERT INTO live_snapshot VALUES(?,?,?,?,?,?,?,?,?,?)',
                   ((frame,image,*actor_key(a),a['motion'],*a['active']) for a in actors))


def runs(db,inputs,exe_sha,read_pak):
    root=inputs.root.parent/'evidence'
    native=root/'m001-oracle/native'
    reverse=root/'milestone-0.0.1-qualification/reverse/RE3'
    parents={child:k for k,(_,_,children) in SAVES.items() for child in children}
    paths={k:(reverse if k.startswith('consolidated-') else native)/k for k in (*SAVES,*parents)}
    # This continuation overwrote its copy; it is a combat observation, not a byte-matched restart.
    paths['native-genuine-c4-29']=native/'native-genuine-c4-29'
    paths['outlaw-wake']=root/'outlaw-wake.7hxCpb/retail'
    paths[OUTLAW]=root/'workflow-reference-20261016'/OUTLAW/'run/retail'
    profiles={str(p/'home/.lgp/sacred'):k for k,p in paths.items()}
    for key,folder in paths.items():
        src=register(db,inputs,folder/'run.json','retained run')
        run=json.loads((folder/'run.json').read_bytes())
        require(run['complete'] and run['executable_sha256']==exe_sha,'run build mismatch')
        parent=profiles.get(run['profile_source'])
        if key in parents:require(parent==parents[key],'unexpected restart source')
        db.execute('INSERT INTO history_run VALUES(?,?,?)',(key,src,parent))
        if key==OUTLAW:proof=outlaw_evidence(db,inputs,folder,run)
        for seq,cap in enumerate(run['captures']):
            path=folder/cap['state']
            require(path.parent==folder and inputs.register(path)[2]==cap['state_sha256'],'state binding')
            s=json.loads(path.read_bytes())
            require(s['valid'] and s['qualified'] and s['item_census']['complete'] and not s['tot1_actors']['overflow']
                    and s['frame']==cap['frame'] and s['actual_ms']==cap['actual_ms'],'unqualified state')
            frame=register(db,inputs,path,'retained state')
            h=s['hero']; pos=h['position'];stats=s['hero_raw_stats']
            db.execute('INSERT INTO history_frame VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (frame,key,seq,s['frame'],s['actual_ms'],h['ref'],pos['world_x'],pos['world_y'],stats['hp_live'],stats['xp'],h['motion'],
                        stats['hp_cached'],stats['hp_max']))
            if key==OUTLAW:control_snapshot(db,inputs,folder,run,cap,frame,s)
            if key in SAVES and cap['shot_ms']==SAVES[key][0]:
                leaf='game02.pak' if key.startswith('consolidated-') else 'game01.pak'
                save=folder/'home/.lgp/sacred/save'/leaf
                require(inputs.register(save)[2]==SAVES[key][1],'unverified save image')
                src=register(db,inputs,save,'retained save')
                header,_,sections=read_pak(save)
                require(header[:4]==b'AMS\x1b','not an AMS save')
                data,=(raw for _,kind,_,raw in sections if kind==0xa0)
                fields,slots=save_head(data)
                require(fields[:2]==(pos['world_x'],pos['world_y']) and fields[5]==stats['xp'],'wrong save snapshot')
                db.execute('INSERT INTO history_save VALUES(?,?,?,?,?,?,?,?,?)',(key,src,frame,*fields))
                db.executemany('INSERT INTO saved_slot VALUES(?,?,?)',((key,i,v) for i,v in enumerate(slots)))
            for q in s['quests']:
                db.execute('INSERT INTO history_quest VALUES(?,?,?)',(frame,q['id'],q['flags']))
            for row in s['tot1_actors']['actors']:
                if not row['identity_match'] or row.get('retired'):continue
                a=row['actor'];state=a['native_state'];pos=a['position'];wake=a.get('wake',{})
                require(a['type']==row['bound_type'] and a['ref']==row['ref'] and a['address']==row['bound_address']
                        and a.get('generation_byte56')==row.get('bound_generation'),'actor binding')
                words=a.get('native_task',{}).get('words256',[None]*4)
                interval=wake.get('interval516')
                if interval is not None:interval=struct.unpack('<f',struct.pack('<I',interval))[0]
                db.execute('INSERT INTO history_actor VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                           (frame,a['ref'],a['type'],row.get('bound_generation'),pos['world_x'],pos['world_y'],row['stats']['hp_live'],
                            a['motion'],state['state252'],state['substate254'],state['state336'],state['substate338'],
                            wake.get('group585'),interval,*words[:4],a['address']))
            for i in s['item_census']['items']:
                if not (i['ground_candidate'] or i['carried_join'] or i['equipped_join']):continue
                raw=bytes.fromhex(i['instance_block280'])
                require(i['qualified'] and not i['destroyed'] and len(raw)==130,'invalid retained item')
                ref=i['ref'];slots=i['hero_worn_slots']
                if i['equipped_join']:require(len(slots)==1 and h['worn_refs'][slots[0]]==ref,'worn reference mismatch')
                db.execute('INSERT INTO history_item VALUES(?,?,?,?,?,?,?,?)',
                           (frame,ref,i['type'],hashlib.sha256(raw).hexdigest(),i['ground_candidate'],i['carried_join'],
                            slots[0] if slots else None,i['address']))
        if key in parents:
            saved=db.execute('SELECT path,sha256 FROM history_save h JOIN source s ON s.id=h.source WHERE recording=?',(parent,)).fetchone()
            require(saved is not None,'missing save snapshot')
            copy=folder/'home/.lgp/sacred/save'/saved[0].split('/')[-1]
            require(inputs.register(copy)[2]==saved[1],'restart save bytes differ')
            db.execute('INSERT INTO history_restore VALUES(?,?)',(key,register(db,inputs,copy,'retained restart save')))
    frames=db.execute("""SELECT f.frame,s.active_match FROM control_snapshot s JOIN live_promotion p
        ON p.run=s.run AND p.actor=s.actor AND p.actor_type=s.actor_type AND p.address=s.address AND p.generation=s.generation
        JOIN history_frame f ON f.source=s.source WHERE p.actor_type=313 ORDER BY f.seq""").fetchall()
    require([f for f,_ in frames]==proof['actor_frames'] and [f for f,match in frames if match]==proof['exact_control_frames'],
            'Outlaw appearance evidence mismatch')
    load_events(db,inputs,root,paths)
    trace_calls(db,inputs,reverse,exe_sha)


def mix(db,inputs,capture,manifest,expected,alignment,windows,receipt,encoding,exe_sha):
    require(inputs.register(manifest)[2]==expected,'recording manifest changed')
    run=json.loads(manifest.read_bytes())
    require(run['complete'] and run['exit_code']==0 and run['executable_sha256']==exe_sha
            and inputs.register(capture)[2]==alignment['capture'],'recording mismatch')
    recording=register(db,inputs,capture,'recorded mix')
    db.execute('INSERT INTO mix_run VALUES(?,?,?)',(recording,register(db,inputs,manifest,'mix manifest'),encoding))
    matches={}
    for key,digest,length,n,pos,peak,other in alignment['scores']:
        table,col=('audio_clip','slot') if key.isdigit() else ('audio_track','stem')
        require(db.execute(f"SELECT sha256 FROM {table} WHERE build='linux-installed' AND {col}=?",(key,)).fetchone()==(digest,),'waveform control mismatch')
        db.execute('INSERT INTO playback_match VALUES(?,?,?,?,?,?,?,?,?)',(recording,key,digest,alignment['rate'],length,n,pos,peak,other))
        matches[key]=(digest,pos)
    for cue,digest,lag,start,n,score in windows:
        require(matches[cue]==(digest,lag),'different speech template or lag')
        db.execute('INSERT INTO speech_window VALUES(?,?,?,?,?,?)',(receipt,recording,cue,start,n,score))
    return recording


def media(db,inputs,work,exe_sha):
    path=work/'retail-oracle.75G00UMk/plus-media-v16.json.gz'
    require(inputs.register(path)[2]=='b42916a8b54546a4f732e25e4cce9e9e4f9038bff352c8e674e6dc2a1ae2de29','audio receipt changed')
    with gzip.open(path,'rt') as f:data=json.load(f)
    source=register(db,inputs,path,'media receipt',PLUS)
    register(db,inputs,path,'waveform measurements')
    for table,column in [('audio_clip',2),('audio_track',1),('track_member',None)]:
        rows=data[table]
        for row in rows:
            require(row[0]==PLUS,'wrong Plus build')
            if column is not None:row[column]=source
        if rows:db.executemany(f'INSERT INTO {table} VALUES('+','.join('?'*len(rows[0]))+')',rows)
    db.executemany('INSERT INTO audio_extent VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(sha256) DO NOTHING',
                   ((digest,source,*fields) for digest,_,*fields in data['audio_extent']))
    db.executemany('INSERT INTO plus_audio_symbol VALUES(?,?,?)',data['symbols'])
    db.executemany('INSERT INTO plus_audio_image VALUES(?,?)',data['executables'])
    for profile,off,name,values in data['profiles']:
        db.executemany('INSERT INTO plus_audio_variant VALUES(?,?,?,?,?,?)',
                       ((profile,name,i//8,i%8,off+56+i*2,v) for i,v in enumerate(values)))
    insert_text='INSERT INTO subtitle VALUES(?,?,?,?,?,?,?,?,?)'
    db.executemany(insert_text,((PLUS,source,*row) for row in data['texts']))
    keys={globalres.name_hash(k):k for k, in db.execute("SELECT DISTINCT first_arg FROM evidence_op WHERE opcode=26 AND first_arg IS NOT NULL")}
    for build,locale in [('linux-installed','us'),('win228eng','us'),('gold228-rus','ru')]:
        src,member=db.execute("SELECT id,path FROM source_origin WHERE build=? AND lower(path) LIKE '%/global.res'",(build,)).fetchone()
        names=keys.copy()
        for symbol, in db.execute("SELECT substr(symbol,10) FROM build_symbol WHERE build=? AND family='sound'",(build,)):
            h=globalres.name_hash(symbol)
            require(names.setdefault(h,symbol).upper()==symbol.upper(),'ambiguous sound text hash')
        db.executemany(insert_text,
                       ((build,src,locale,member,*row) for row in text_index(inputs.root.parent/member,names)))
    alignment=data['alignment']
    path=work/'retail-oracle.75G00UMk/speech-windows.json'
    require(inputs.register(path)[2]=='d40a5693d05726e593a624c13442b0c85375251aeff9d9e9f1c7cbf4a91a9d4d','speech receipt changed')
    receipt=register(db,inputs,path,'speech windows')
    proof=json.loads(path.read_bytes())
    require(proof['capture']==alignment['capture'],'different mix')
    mix(db,inputs,CAPTURE,CAPTURE.parent/'native/run.json','34a3be8dfba4bb1d1cb29d42669b4f7c7137ed9968af160eb6cd2b3ce7df1be3',
        alignment,proof['windows'],receipt,'WAV',exe_sha)
    path=path.with_name('pipewire-evidence.json')
    require(inputs.register(path)[2]=='6d5b1fbd86050c5c5c874f83b5865f90a7539f239fba71342948421cf7b73e33','PCM receipt changed')
    receipt=register(db,inputs,path,'PCM measurements')
    proof=json.loads(path.read_bytes())
    recording=mix(db,inputs,PCM,PCM.parent/'route/run.json','6a1da879d282e2a944aa051d2abdd6f0b7c71517291546bab36c540ff1eb46aa',
                  proof['alignment'],proof['windows'],receipt,'s16le stereo 48000 hypothesis',exe_sha)
    for key,_,_,_,pos,peak,other in proof['control']['scores']:
        db.execute('INSERT INTO rate_control VALUES(?,?,?,?,?,?)',(recording,key,44100,pos,peak,other))
    path=path.with_name('menu-windows.json')
    require(inputs.register(path)[2]=='dff846aabac1c909b5a39e88d42e585b9f5033f7767b291c191bc7ca8f6f032c','menu receipt changed')
    receipt=register(db,inputs,path,'menu windows')
    for digest,template,lag,rows in json.loads(path.read_bytes()):
        recording,=db.execute("""SELECT t.source FROM recording_timing t JOIN source s ON s.id=t.source
            WHERE s.sha256=? AND t.template_sha256=? AND lag_samples=? AND cue='menu_addon' AND strong_match""",
            (digest,template,lag)).fetchone()
        db.executemany('INSERT INTO music_window VALUES(?,?,?,?,?,?)',((receipt,recording,*r) for r in rows))
    path=path.with_name('voice-version-v20.json')
    require(inputs.register(path)[2]=='a7d6053c59c9717d1f7e355f44c64a2bf2240ee01cc5116d6fd956801bd3a248','voice comparison changed')
    receipt=register(db,inputs,path,'voice version controls')
    for digest,build,slot,h,key,*scores in json.loads(path.read_bytes()):
        recording,=db.execute('SELECT m.source FROM mix_run m JOIN source s ON s.id=m.source WHERE s.sha256=?',(digest,)).fetchone()
        require(db.execute('SELECT clip_sha256,text_key FROM sound_wording WHERE build=? AND slot=?',(build,slot)).fetchone()==(h,key),
                'unbound voice comparison')
        db.execute('INSERT INTO voice_bank_match VALUES(?,?,?,?,?,?,?,?,?,?)',(receipt,recording,build,slot,h,key,*scores))
