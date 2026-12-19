-- Static site IDs are (tree,file,offset), not a globally unique script offset.
CREATE TABLE evidence_op(origin TEXT,stream INTEGER,offset INTEGER,opcode INTEGER,length INTEGER,decoded INTEGER,tags BLOB,
 first_arg,second_arg,number INTEGER,art TEXT,x INTEGER,y INTEGER,layer INTEGER,
 end_offset INTEGER GENERATED ALWAYS AS (offset+length) VIRTUAL,PRIMARY KEY(origin,stream,offset)) WITHOUT ROWID;
CREATE INDEX evidence_kind ON evidence_op(origin,opcode,stream,offset);
CREATE TABLE ability_operand(build TEXT,role TEXT,family TEXT,id INTEGER,lane INTEGER,offset INTEGER,base REAL,step REAL,
 PRIMARY KEY(build,role,family,id,lane)) WITHOUT ROWID;
CREATE VIEW ability_compare AS SELECT a.*,l.base linux_base,l.step linux_step,
 CASE WHEN l.id IS NULL THEN 'no Linux row' WHEN l.base=a.base AND l.step=a.step THEN 'same operands' ELSE 'different operands' END comparison
 FROM ability_operand a LEFT JOIN ability_operand l ON l.build='linux-installed' AND l.role='image' AND l.family=a.family AND l.id=a.id AND l.lane=a.lane
 WHERE a.build<>'linux-installed';
CREATE VIEW evidence_site AS
 SELECT 'linux-installed' build,t.campaign,t.variant,b.source,b.file,e.*,p.vector,p.name procedure_name,p.quest_id owner_quest
 FROM evidence_op e JOIN binding b USING(stream) JOIN tree t ON t.id=b.tree
 LEFT JOIN procedure p ON b.file='funkcode' AND p.tree=b.tree
 AND p.vector=(SELECT vector FROM procedure WHERE tree=b.tree AND start<=e.offset AND length>0 ORDER BY start DESC LIMIT 1)
 AND e.offset<p.start+p.length WHERE e.origin='linux'
 UNION ALL
 SELECT m.build,m.campaign,m.variant,m.source,s.kind,e.*,v.vector,v.name,v.quest
 FROM evidence_op e JOIN win_member m USING(stream) JOIN win_stream s ON s.id=e.stream
 JOIN win_tree t USING(build,campaign,variant)
 LEFT JOIN win_vector v ON m.stream=t.funkcode AND v.stream=t.vectoren
 AND v.vector=(SELECT vector FROM win_vector WHERE stream=t.vectoren AND start<=e.offset ORDER BY start DESC LIMIT 1)
 AND e.offset<v.start+v.length WHERE e.origin='windows';
CREATE INDEX win_vector_names ON win_vector(stream,name COLLATE NOCASE);
CREATE VIEW script_call AS
 SELECT e.*,CASE WHEN opcode=22 THEN first_arg ELSE second_arg END destination
 FROM evidence_site e WHERE opcode IN(22,56,60,135,136) AND decoded;
CREATE VIEW call_graph AS
 SELECT e.*,p.vector callee,p.quest_id callee_quest FROM script_call e
 JOIN tree t USING(campaign,variant) LEFT JOIN procedure p ON p.tree=t.id AND p.name=e.destination COLLATE NOCASE
 WHERE e.origin='linux'
 UNION ALL
 SELECT e.*,p.vector,p.quest FROM script_call e JOIN win_tree t USING(build,campaign,variant)
 LEFT JOIN win_vector p ON p.stream=t.vectoren AND p.name=e.destination COLLATE NOCASE WHERE e.origin='windows';
CREATE VIEW quest_flow AS
 SELECT e.*,h.role,h.vector target_vector,h.procedure_name callback,h.length hook_length
 FROM quest_links e LEFT JOIN quest_hook h ON h.tree=e.tree AND h.quest_id=e.target_quest AND
 h.role=CASE e.opcode WHEN 15 THEN 'OnExit' WHEN 54 THEN 'OnLose' WHEN 21 THEN 'OnSetUp' WHEN 20 THEN 'Trigger' END;
CREATE VIEW attack_order AS SELECT *,CASE substr(tags,1,1) WHEN x'11' THEN 'group' WHEN x'01' THEN 'handle' END attacker_kind,
 CASE substr(tags,2,1) WHEN x'11' THEN 'group' WHEN x'01' THEN 'handle' WHEN x'04' THEN 'position' END target_kind
 FROM evidence_site WHERE opcode=92;
CREATE VIEW actor_order AS SELECT * FROM evidence_site WHERE opcode IN(3,7,52,55,71,72,73,74,79,88,89,92,96);
CREATE VIEW kill_drop AS SELECT k.build,k.campaign,k.variant,k.source,k.file,k.offset,k.owner_quest,k.first_arg creature_type,k.number required_count,
 k.second_arg callback,d.offset drop_offset,d.number chance,d.second_arg item_type
 FROM evidence_site k LEFT JOIN evidence_site d ON d.build=k.build AND d.campaign=k.campaign AND d.variant=k.variant
 AND d.owner_quest=k.owner_quest AND k.owner_quest>0 AND d.opcode=137 AND d.first_arg=k.first_arg AND d.decoded
 WHERE k.opcode=135 AND k.decoded;
CREATE VIEW spawn_drop AS SELECT s.*,d.owner_quest,d.offset drop_offset,d.item_type,d.chance,d.operation
 FROM enemy_spawns s JOIN enemy_drop d ON d.tree=s.tree AND d.creature_type=s.type;
CREATE VIEW combat_sequence AS SELECT a.body,a.art_id,a.art_name,a.weapon_mode,a.mounted,a.branch,a.model,a.motion,a.animation,
 m.hit_slots,m.foot_l,m.foot_r,o.base effect_base,o.step effect_step
 FROM combat_art_animation a LEFT JOIN animation_marker m ON m.model=a.model AND m.motion=a.motion
 LEFT JOIN ability_operand o ON o.build='linux-installed' AND o.family='combat_art' AND o.id=a.art_id;
CREATE VIEW projectile_sequence AS SELECT p.*,a.model actor_model,a.motion,a.animation,m.hit_slots,s.sound_id,t.texture_id effect_texture
 FROM projectile_asset p JOIN action_animation a ON a.weapon_mode=p.weapon_mode AND a.action='attack_base'
 LEFT JOIN animation_marker m ON m.model=a.model AND m.motion=a.motion
 LEFT JOIN effect_sound s ON s.effect_type=p.effect LEFT JOIN effect_texture t ON t.effect_type=p.effect;
CREATE VIEW spell_sequence AS SELECT a.*,m.hit_slots,v.effect_type,v.dispatch_line,r.kind,r.resource,r.rule resource_rule
 FROM hero_spell_animation a LEFT JOIN animation_marker m ON m.model=a.model AND m.motion=a.motion
 LEFT JOIN spell_visual v ON v.id=a.spell_id AND a.animation IS NOT NULL LEFT JOIN effect_resource r USING(effect_type);
CREATE VIEW world_state AS SELECT * FROM evidence_site WHERE opcode IN(2,46,48,49,50,67,68,69,75,76,93,116,118,119,121,124,130);
CREATE VIEW quest_observation AS SELECT f.run_id,f.frame,o.ref,o.type,json_extract(o.state,'$.flags') flags,
 lag(json_extract(o.state,'$.flags')) OVER(PARTITION BY f.run_id,o.ref ORDER BY f.frame) previous_flags
 FROM observation o JOIN witness_frame f USING(source) WHERE o.family='quest';
CREATE TABLE audio_clip(build TEXT,language TEXT,source INTEGER,member TEXT,slot INTEGER,kind INTEGER,offset INTEGER,bytes INTEGER,
 embedded_name TEXT,format TEXT,sha256 TEXT,PRIMARY KEY(build,language,slot)) WITHOUT ROWID;
CREATE TABLE audio_track(build TEXT,source INTEGER,member TEXT,stem TEXT COLLATE NOCASE,bytes INTEGER,format TEXT,sha256 TEXT,
 PRIMARY KEY(build,member)) WITHOUT ROWID;
CREATE TABLE track_member(build TEXT,member TEXT,depth INTEGER,inner_name TEXT,bytes INTEGER,sha256 TEXT,format TEXT,
 PRIMARY KEY(build,member,depth)) WITHOUT ROWID;
CREATE TABLE audio_extent(sha256 TEXT PRIMARY KEY,source INTEGER REFERENCES source,member TEXT,offset INTEGER,
 basis TEXT,rate INTEGER,channels INTEGER,samples INTEGER,prefix_bytes INTEGER,tail_bytes INTEGER,overdeclared_fact INTEGER) WITHOUT ROWID;
CREATE VIEW clip_timing AS SELECT a.build,a.language,a.slot,a.member,a.sha256,e.source measured_source,e.member measured_member,
 e.offset measured_offset,e.basis,e.rate,e.channels,e.samples,e.prefix_bytes,e.tail_bytes,e.overdeclared_fact,1000.0*e.samples/e.rate duration_ms
 FROM audio_clip a LEFT JOIN audio_extent e USING(sha256);
CREATE VIEW track_timing AS SELECT a.build,a.stem,a.member,a.sha256,m.inner_name,e.sha256 payload_sha256,e.source measured_source,
 e.member measured_member,e.offset measured_offset,e.basis,e.rate,e.channels,e.samples,e.prefix_bytes,e.tail_bytes,1000.0*e.samples/e.rate duration_ms
 FROM audio_track a LEFT JOIN track_member m ON m.build=a.build AND m.member=a.member
 AND m.depth=(SELECT max(depth) FROM track_member t WHERE t.build=a.build AND t.member=a.member)
 LEFT JOIN audio_extent e ON e.sha256=coalesce(m.sha256,a.sha256);
CREATE INDEX clip_slot ON audio_clip(build,slot);
CREATE VIEW audio_compare AS SELECT a.build,a.source,a.member,a.slot,a.format,a.sha256,b.sha256 linux_sha256,
 CASE WHEN b.slot IS NULL THEN 'no Linux slot' WHEN a.sha256=b.sha256 THEN 'identical bytes' ELSE 'different bytes' END comparison
 FROM audio_clip a LEFT JOIN audio_clip b ON b.build='linux-installed' AND b.slot=a.slot WHERE a.build IN ('gold228-rus','win228eng');
CREATE INDEX track_name ON audio_track(build,stem);
CREATE INDEX dictionary_name ON dictionary_entry(digest,symbol COLLATE NOCASE);
CREATE VIEW audio_request AS
 SELECT e.*,s.ident sound_id,s.symbol,c.format,c.bytes,c.sha256 clip_sha256,t.member music_path,t.sha256 music_sha256,c.language
 FROM evidence_site e LEFT JOIN dictionary_span d ON d.build=e.build AND d.family='sound'
 LEFT JOIN dictionary_entry s ON s.digest=d.digest AND s.symbol=CASE WHEN upper(substr(e.first_arg,1,8))='SOUND_FX'
 THEN e.first_arg ELSE 'SOUND_FX_'||e.first_arg END COLLATE NOCASE
 LEFT JOIN audio_clip c ON c.build=e.build AND c.slot=s.ident AND s.ident>0
 LEFT JOIN audio_track t ON t.build=e.build AND t.stem=substr(s.symbol,10)
 WHERE e.opcode IN(104,127,128) AND e.decoded;
CREATE VIEW speech_cue AS
 SELECT a.*,t.offset text_offset,t.first_arg text_key
 FROM audio_request a JOIN evidence_op t ON t.origin=a.origin AND t.stream=a.stream AND t.opcode=26
 AND t.end_offset=a.offset AND t.first_arg=a.first_arg COLLATE NOCASE
 WHERE a.opcode=104 AND substr(a.tags,1,1)=x'01';
CREATE INDEX text_end ON evidence_op(origin,stream,end_offset) WHERE opcode=26;
CREATE VIEW audio_coverage AS SELECT b.build,b.kind,
 (SELECT count(*) FROM audio_clip c WHERE c.build=b.build) clips,
 (SELECT count(*) FROM audio_track t WHERE t.build=b.build) tracks,
 (SELECT count(*) FROM plus_file f WHERE f.build=b.build AND (member LIKE '%.mp3' OR member LIKE '%sound.pak')) manifest_files,
 CASE WHEN b.build='plus-internacional-2023' THEN (SELECT count(*) FROM plus_audio_symbol)
 ELSE (SELECT entries FROM dictionary_span d WHERE d.build=b.build AND d.family='sound') END symbols
 FROM oracle_build b;

CREATE TABLE plus_audio_symbol(relative_offset INTEGER PRIMARY KEY,sound_id INTEGER,symbol TEXT COLLATE NOCASE UNIQUE);
CREATE INDEX plus_audio_id ON plus_audio_symbol(sound_id);
CREATE TABLE plus_audio_image(member TEXT PRIMARY KEY,base INTEGER);
CREATE TABLE plus_audio_variant(profile INTEGER,name TEXT,slot INTEGER,variant INTEGER,offset INTEGER,sound_id INTEGER,
 PRIMARY KEY(profile,slot,variant)) WITHOUT ROWID;
CREATE VIEW plus_audio_asset AS
 SELECT c.language,c.slot,c.member,c.offset,c.bytes,c.format,c.sha256,s.symbol,
        g.sha256=c.sha256 identical_gold_en,g.slot gold_en_slot
 FROM audio_clip c LEFT JOIN plus_audio_symbol s ON s.sound_id=c.slot
 LEFT JOIN audio_clip g ON g.build='win228eng' AND g.slot=c.slot
 WHERE c.build='plus-internacional-2023';
CREATE VIEW plus_audio_request AS
SELECT 'plus-internacional-2023' build,a.build script_control,a.variant,a.offset,a.opcode,a.owner_quest,a.procedure_name,
 a.first_arg requested,a.second_arg actor,s.sound_id,s.symbol,c.language,c.member,c.sha256 clip_sha256,t.member music_path,
 CASE WHEN a.opcode=104 AND substr(a.tags,1,1)=x'01' THEN txt.first_arg END text_key
FROM evidence_site a
JOIN plus_comparison f ON f.patch=a.build AND f.member='bin/'||a.variant||'/funkcode.bin' AND f.status='identical'
JOIN plus_comparison v ON v.patch=a.build AND v.member='bin/'||a.variant||'/vectoren.bin' AND v.status='identical'
LEFT JOIN plus_audio_symbol s ON s.symbol=CASE WHEN upper(substr(a.first_arg,1,8))='SOUND_FX'
 THEN a.first_arg ELSE 'SOUND_FX_'||a.first_arg END
LEFT JOIN audio_clip c ON c.build='plus-internacional-2023' AND c.slot=s.sound_id AND s.sound_id>0
LEFT JOIN audio_track t ON t.build='plus-internacional-2023' AND t.stem=substr(s.symbol,10)
LEFT JOIN evidence_op txt ON txt.origin=a.origin AND txt.stream=a.stream AND txt.opcode=26
 AND txt.end_offset=a.offset AND txt.first_arg=a.first_arg COLLATE NOCASE
WHERE a.build='win-1.8.2.6_full' AND a.file='funkcode' AND a.opcode IN(104,127,128) AND a.decoded;
CREATE TABLE subtitle(build TEXT,source INTEGER,language TEXT,member TEXT,text_key TEXT COLLATE NOCASE,
 index_offset INTEGER,offset INTEGER,bytes INTEGER,sha256 TEXT,PRIMARY KEY(build,language,text_key)) WITHOUT ROWID;
CREATE VIEW speech_localization AS
SELECT a.build,a.variant,a.offset,a.text_key,a.sound_id,a.clip_sha256,a.language bank,s.language locale,
 s.member resource,s.offset resource_offset,s.bytes,s.sha256 text_sha256
FROM plus_audio_request a LEFT JOIN subtitle s ON s.build=a.build AND s.text_key=a.text_key
 AND s.language=a.language WHERE a.text_key IS NOT NULL
UNION ALL
SELECT a.build,a.variant,a.offset,a.text_key,a.sound_id,a.clip_sha256,a.language,s.language,
 s.member,s.offset,s.bytes,s.sha256
FROM speech_cue a LEFT JOIN subtitle s ON s.build=a.build AND s.text_key=a.text_key;
CREATE TABLE patch_wording(build TEXT,source INTEGER REFERENCES source,member TEXT,resource_sha256 TEXT,
 text_key TEXT COLLATE NOCASE,index_offset INTEGER,offset INTEGER,bytes INTEGER,sha256 TEXT,PRIMARY KEY(build,text_key)) WITHOUT ROWID;
CREATE TABLE patch_sound_text(build TEXT,source INTEGER REFERENCES source,member TEXT,resource_sha256 TEXT,
 text_key TEXT COLLATE NOCASE,index_offset INTEGER,offset INTEGER,bytes INTEGER,sha256 TEXT,PRIMARY KEY(build,text_key)) WITHOUT ROWID;
CREATE TABLE refusal_case(body INTEGER REFERENCES hero_body,roll INTEGER,source INTEGER REFERENCES source,
 line INTEGER,stem TEXT COLLATE NOCASE,PRIMARY KEY(body,roll)) WITHOUT ROWID;
CREATE VIEW refusal_voice AS SELECT r.body,h.hero_name,r.roll,r.source selector_source,r.line,
 w.slot,w.symbol,w.clip_sha256,w.text_key,w.source text_source,w.offset,w.bytes,w.text_sha256
 FROM refusal_case r JOIN hero h USING(body) JOIN sound_wording w ON w.build='linux-installed' AND w.text_key=r.stem;
CREATE VIEW refusal_site AS SELECT e.build,e.campaign,e.variant,e.stream,e.offset script_offset,e.owner_quest,
 e.procedure_name,r.* FROM evidence_site e CROSS JOIN refusal_voice r
 WHERE e.build='linux-installed' AND e.opcode=126 AND e.decoded;
CREATE VIEW patch_voice_site AS SELECT m.build,m.campaign,m.variant,m.member script,m.stream,e.offset script_offset,
 e.first_arg request,w.source,w.member,w.resource_sha256,w.text_key,w.offset,w.bytes,w.sha256
 FROM win_member m JOIN evidence_op e ON e.origin='windows' AND e.stream=m.stream
 JOIN patch_wording w ON w.build=m.build AND w.text_key=CASE WHEN upper(substr(e.first_arg,1,9))='SOUND_FX_'
 THEN substr(e.first_arg,10) ELSE e.first_arg END WHERE e.opcode=104 AND e.decoded;
CREATE VIEW sound_wording AS SELECT a.build,a.slot,a.language bank,a.sha256 clip_sha256,d.symbol,d.offset symbol_offset,
 t.language,t.text_key,t.source,t.member,t.offset,t.bytes,t.sha256 text_sha256
 FROM audio_clip a JOIN build_symbol d ON d.build=a.build AND d.family='sound' AND d.ident=a.slot
 JOIN subtitle t ON t.build=a.build AND t.text_key=substr(d.symbol,10);
CREATE VIEW plus_sound_wording AS SELECT a.language,a.slot,a.symbol,a.sha256 clip_sha256,t.source,t.member,
 t.text_key,t.offset,t.bytes,t.sha256 text_sha256 FROM plus_audio_asset a JOIN subtitle t
 ON t.build='plus-internacional-2023' AND t.language=a.language AND t.text_key=substr(a.symbol,10);
CREATE VIEW plus_gold_audio_control AS SELECT a.language,a.slot,a.sha256,g.slot gold_slot,d.symbol gold_symbol
 FROM plus_audio_asset a JOIN audio_clip g ON g.build='win228eng' AND g.slot=a.slot AND g.sha256=a.sha256
 JOIN build_symbol d ON d.build=g.build AND d.family='sound' AND d.ident=g.slot WHERE a.symbol IS NULL;
CREATE VIEW english_voice_comparison AS SELECT p.slot,p.text_key,p.source plus_source,g.source gold_source,
 p.text_sha256 plus_text,g.text_sha256 gold_text,p.clip_sha256 plus_clip,g.clip_sha256 gold_clip,
 p.text_sha256=g.text_sha256 same_text,p.clip_sha256=g.clip_sha256 same_clip
 FROM plus_sound_wording p JOIN sound_wording g ON g.build='win228eng' AND g.slot=p.slot
 AND g.text_key=p.text_key COLLATE NOCASE WHERE p.language='us';
CREATE VIEW patch_voice_comparison AS SELECT p.build,p.source,p.member,p.text_key,p.offset,p.sha256,
 g.source gold_source,g.slot gold_slot,g.text_sha256 gold_text,p.sha256=g.text_sha256 same_text
 FROM patch_wording p JOIN sound_wording g ON g.build='win228eng' AND g.text_key=p.text_key COLLATE NOCASE;
CREATE TABLE mix_run(source INTEGER PRIMARY KEY REFERENCES source,manifest INTEGER REFERENCES source,encoding TEXT);
CREATE TABLE rate_control(source INTEGER REFERENCES mix_run,cue TEXT,control_rate INTEGER,control_lag INTEGER,control_score REAL,
 runner_up REAL,PRIMARY KEY(source,cue)) WITHOUT ROWID;
CREATE TABLE playback_match(source INTEGER,cue TEXT,template_sha256 TEXT,rate INTEGER,clip_samples INTEGER,
 compared_samples INTEGER,lag_samples INTEGER,score REAL,runner_up REAL,PRIMARY KEY(source,cue)) WITHOUT ROWID;
CREATE VIEW recording_timing AS SELECT *,1000.0*lag_samples/rate recording_ms,1000.0*clip_samples/rate duration_ms,
 score>=0.8 AND score-runner_up>=0.25 strong_match FROM playback_match;
CREATE TABLE music_window(receipt INTEGER REFERENCES source,source INTEGER REFERENCES mix_run,start_sample INTEGER,
 samples INTEGER,score REAL,difference_score REAL,PRIMARY KEY(source,start_sample)) WITHOUT ROWID;
CREATE VIEW music_timing AS SELECT w.*,p.cue,p.template_sha256,1000.0*(p.lag_samples+w.start_sample)/p.rate start_ms,
 1000.0*(p.lag_samples+w.start_sample+w.samples)/p.rate end_ms,w.score>=0.8 AND w.difference_score>=0.8 supported
 FROM music_window w JOIN playback_match p ON p.source=w.source AND p.cue='menu_addon';
CREATE TABLE speech_window(receipt INTEGER REFERENCES source,source INTEGER,cue TEXT,start_sample INTEGER,samples INTEGER,score REAL,
 PRIMARY KEY(source,cue,start_sample),FOREIGN KEY(source,cue) REFERENCES playback_match) WITHOUT ROWID;
CREATE VIEW speech_timing AS SELECT w.*,p.template_sha256,1000.0*(p.lag_samples+w.start_sample)/p.rate start_ms,
 1000.0*(p.lag_samples+w.start_sample+w.samples)/p.rate end_ms
 FROM speech_window w JOIN playback_match p USING(source,cue);

CREATE TABLE voice_bank_match(receipt INTEGER REFERENCES source,source INTEGER REFERENCES mix_run,
 build TEXT,slot INTEGER,sha256 TEXT,text_key TEXT,compared_samples INTEGER,lag_samples INTEGER,score REAL,runner_up REAL,
 PRIMARY KEY(source,build,slot)) WITHOUT ROWID;
CREATE VIEW voice_bank_control AS SELECT m.*,1000.0*m.lag_samples/p.rate recording_ms,
 m.lag_samples=p.lag_samples same_lag_as_linux,m.score>=0.8 AND m.score-m.runner_up>=0.25 strong_match
 FROM voice_bank_match m JOIN playback_match p ON p.source=m.source AND p.cue=cast(m.slot AS TEXT);

CREATE TABLE hit_sample(source INTEGER,line INTEGER,roll REAL,chance REAL,attack REAL,defence REAL,raw_lane0 REAL,joined INTEGER,PRIMARY KEY(source,line));
CREATE TABLE damage_sample(source INTEGER,line INTEGER,lane INTEGER,difficulty INTEGER,target_level INTEGER,attacker_level INTEGER,
 level_term REAL,raw REAL,armour REAL,resistance INTEGER,result REAL,PRIMARY KEY(source,line,lane));
CREATE VIEW hit_replay AS SELECT *,attack/(attack+defence) predicted_chance,roll<=chance predicted_join FROM hit_sample;
CREATE VIEW damage_replay AS SELECT *,raw*(1-pow(1+CASE WHEN abs(armour)>0.001 THEN raw/armour ELSE 10000 END,
 log2(1-min(0.99,0.5*level_term))))*(100-resistance)/100 predicted FROM damage_sample;
CREATE VIEW creature_resistance AS SELECT c.type,c.slot,i.key lane,j.key difficulty,j.value percent
 FROM creature c,json_each(c.damping) i,json_each(i.value) j WHERE c.type<>0;

CREATE TABLE capture_run(run TEXT PRIMARY KEY,packet TEXT,manifest INTEGER REFERENCES source,
 gameplay INTEGER REFERENCES source,talk INTEGER REFERENCES source);
CREATE TABLE capture_motion(run TEXT REFERENCES capture_run,serial INTEGER,frame INTEGER,actor INTEGER,actor_type INTEGER,
 address INTEGER,generation INTEGER,motion INTEGER,control0 INTEGER,control1 INTEGER,control2 INTEGER,frame_pointer INTEGER,
 talk_serial INTEGER,promotion_pc INTEGER,PRIMARY KEY(run,serial),UNIQUE(run,talk_serial)) WITHOUT ROWID;
CREATE VIEW capture_motion_coverage AS SELECT r.packet,r.run,count(*) commits,count(m.generation) generation_recorded,
 count(m.promotion_pc) paired_callers,sum(m.actor_type=313 AND m.motion=1) outlaw_idle,
 count(m.promotion_pc) FILTER(WHERE m.actor_type=313 AND m.motion=1) outlaw_callers
 FROM capture_run r JOIN capture_motion m USING(run) GROUP BY r.packet,r.run;
CREATE TABLE item_activation(run TEXT REFERENCES capture_run,call_id INTEGER,end_serial INTEGER,frame INTEGER,
 hero INTEGER,ref INTEGER,type INTEGER,address INTEGER,generation INTEGER,hp_before INTEGER,hp_after INTEGER,
 hp_max INTEGER,result INTEGER,PRIMARY KEY(run,call_id)) WITHOUT ROWID;
CREATE TABLE pickup_observation(run TEXT,call_id INTEGER,report INTEGER REFERENCES source,source INTEGER REFERENCES source,
 created_frame INTEGER,pickup_frame INTEGER,frame INTEGER,ground INTEGER,carried INTEGER,equipped INTEGER,block_sha256 TEXT,
 PRIMARY KEY(run,call_id,frame),FOREIGN KEY(run,call_id) REFERENCES item_activation) WITHOUT ROWID;
CREATE VIEW activation_history AS SELECT a.*,i.name,i.category,a.hp_after-a.hp_before hp_delta FROM item_activation a JOIN item i USING(type);
CREATE VIEW pickup_history AS SELECT a.*,p.created_frame,p.pickup_frame,p.frame observed_frame,p.ground,p.carried,p.equipped,
 p.block_sha256,p.source,p.report FROM activation_history a JOIN pickup_observation p USING(run,call_id);
CREATE TABLE trace_run(run TEXT PRIMARY KEY,manifest INTEGER REFERENCES source,source INTEGER REFERENCES source,observations INTEGER);
CREATE TABLE trace_call(run TEXT REFERENCES trace_run,call_id INTEGER,end_serial INTEGER,parent INTEGER,frame INTEGER,kind TEXT,
 actor INTEGER,actor_type INTEGER,actor_address INTEGER,actor_generation INTEGER,target INTEGER,target_type INTEGER,
 target_address INTEGER,target_generation INTEGER,primary_state INTEGER,secondary_state INTEGER,argument INTEGER,
 result INTEGER,hp_before INTEGER,hp_after INTEGER,return_pc INTEGER,PRIMARY KEY(run,call_id)) WITHOUT ROWID;
CREATE INDEX trace_kind ON trace_call(kind,run,parent);
CREATE VIEW retail_strike AS SELECT a.run,a.frame,a.call_id dispatch,r.call_id receive,d.call_id damage_call,d.end_serial,
 a.actor attacker,a.actor_type attacker_type,a.target,a.target_type,a.primary_state,a.secondary_state,
 d.result damage,d.hp_before,d.hp_after,d.hp_before-d.hp_after hp_lost
 FROM trace_call d JOIN trace_call r ON r.run=d.run AND r.call_id=d.parent AND r.kind='creature_receive'
 JOIN trace_call a ON a.run=r.run AND a.call_id=r.parent AND a.kind='attack_dispatch'
 WHERE d.kind='damage' AND d.frame=r.frame AND r.frame=a.frame AND a.call_id<r.call_id AND r.call_id<d.call_id
 AND d.end_serial<r.end_serial AND r.end_serial<a.end_serial
 AND (a.actor,a.actor_type,a.actor_address,a.actor_generation)=(d.target,d.target_type,d.target_address,d.target_generation)
 AND (a.target,a.target_type,a.target_address,a.target_generation)=(d.actor,d.actor_type,d.actor_address,d.actor_generation)
 AND (r.actor,r.actor_type,r.actor_address,r.actor_generation)=(d.actor,d.actor_type,d.actor_address,d.actor_generation);
CREATE TABLE strike_roll(run TEXT,damage_call INTEGER,serial INTEGER,curve_return INTEGER,site INTEGER,
 draw INTEGER,attack REAL,defence REAL,chance REAL,roll REAL,passes INTEGER,
 PRIMARY KEY(run,serial),FOREIGN KEY(run,damage_call) REFERENCES trace_call DEFERRABLE INITIALLY DEFERRED) WITHOUT ROWID;
CREATE INDEX strike_roll_parent ON strike_roll(run,damage_call);
CREATE TABLE strike_prehit(run TEXT,damage_call INTEGER,serial INTEGER,site INTEGER,hp INTEGER,scalar INTEGER,
 lane0 REAL,lane1 REAL,lane2 REAL,lane3 REAL,
 PRIMARY KEY(run,damage_call),FOREIGN KEY(run,damage_call) REFERENCES trace_call DEFERRABLE INITIALLY DEFERRED) WITHOUT ROWID;
CREATE VIEW strike_resolution AS SELECT s.*,r.site roll_site,r.serial roll_serial,r.curve_return,r.draw,r.attack,r.defence,
 r.chance,r.roll,r.passes,p.site prehit_site,p.serial prehit_serial,p.hp prehit_hp,p.scalar prehit_scalar,
 p.lane0,p.lane1,p.lane2,p.lane3
 FROM retail_strike s JOIN strike_roll r USING(run,damage_call) LEFT JOIN strike_prehit p USING(run,damage_call);
CREATE TABLE lethal_followup(run TEXT,damage_call INTEGER,receive INTEGER,receive_return INTEGER,
 PRIMARY KEY(run,damage_call),UNIQUE(run,receive),
 FOREIGN KEY(run,damage_call) REFERENCES trace_call,FOREIGN KEY(run,receive) REFERENCES trace_call) WITHOUT ROWID;
CREATE TABLE death_reward(run TEXT,damage_call INTEGER,estimate_call INTEGER,estimate_return INTEGER,row_serial INTEGER,
 victim_level INTEGER,recipient_level INTEGER,exp_a INTEGER,exp_b INTEGER,estimate INTEGER,
 packet_call INTEGER,delivery_call INTEGER,delivery_return INTEGER,xp_before INTEGER,xp_after INTEGER,amount INTEGER,
 PRIMARY KEY(run,damage_call),FOREIGN KEY(run,damage_call) REFERENCES lethal_followup) WITHOUT ROWID;
CREATE TABLE death_generator(run TEXT,damage_call INTEGER,call_id INTEGER,end_serial INTEGER,returned_ref INTEGER,
 item_type INTEGER,item_address INTEGER,item_generation INTEGER,block_sha256 TEXT,create_return INTEGER,finalize_return INTEGER,
 PRIMARY KEY(run,call_id),FOREIGN KEY(run,damage_call) REFERENCES lethal_followup) WITHOUT ROWID;
CREATE VIEW death_outcome AS SELECT s.run,s.frame,s.damage_call,s.attacker,s.attacker_type,s.target,s.target_type,s.hp_lost,
 k.receive,k.receive_return,r.estimate_call,r.estimate_return,r.row_serial,r.victim_level,r.recipient_level,r.exp_a,r.exp_b,
 r.estimate,r.packet_call,r.delivery_call,r.delivery_return,r.xp_before,r.xp_after,r.amount,r.xp_after-r.xp_before xp_delta,
 g.call_id generator_call,g.end_serial generator_return,g.returned_ref,g.item_type,g.item_address,g.item_generation,
 g.block_sha256,g.create_return,g.finalize_return,i.name item_name,t.source trace_source
 FROM lethal_followup k JOIN retail_strike s USING(run,damage_call) JOIN trace_run t USING(run)
 LEFT JOIN death_reward r USING(run,damage_call) LEFT JOIN death_generator g USING(run,damage_call)
 LEFT JOIN item i ON i.type=g.item_type;
CREATE VIEW death_loot_sample AS SELECT d.run,d.damage_call,d.generator_call,d.returned_ref,d.item_type,d.block_sha256,
 f.frame,f.ms,f.source,h.ground,h.carried,h.slot FROM death_outcome d
 JOIN history_frame f ON f.run=d.run AND f.frame>=d.frame JOIN history_item h ON h.source=f.source
 AND (h.ref,h.type,h.address,h.block_sha256)=(d.returned_ref,d.item_type,d.item_address,d.block_sha256);

CREATE VIEW retarget_pair AS SELECT d.run,d.frame,d.parent,d.actor,d.target,d.call_id distance_call,r.call_id radius_call,
 d.result distance,r.result radius,d.result<=r.result within_radius
 FROM trace_call d JOIN trace_call r ON r.run=d.run AND r.parent=d.parent AND r.frame=d.frame AND r.call_id=d.end_serial+1
 AND (r.actor,r.actor_address,r.actor_generation,r.target,r.target_address,r.target_generation)=
 (d.actor,d.actor_address,d.actor_generation,d.target,d.target_address,d.target_generation)
 WHERE d.kind='art_retarget_distance' AND r.kind='art_retarget_radius' AND d.result=r.argument;
CREATE TABLE motion_commit(run TEXT REFERENCES trace_run,serial INTEGER,frame INTEGER,actor INTEGER,actor_type INTEGER,
 address INTEGER,generation INTEGER,motion INTEGER,control0 INTEGER,control1 INTEGER,control2 INTEGER,
 request INTEGER,linkage TEXT,frame_pointer INTEGER,PRIMARY KEY(run,serial),UNIQUE(run,request),
 FOREIGN KEY(run,request) REFERENCES trace_call(run,call_id) DEFERRABLE INITIALLY DEFERRED) WITHOUT ROWID;
CREATE TABLE pending_witness(run TEXT,serial INTEGER,observed_serial INTEGER,observed_frame INTEGER,phase TEXT,previous_motion INTEGER,
 PRIMARY KEY(run,serial),FOREIGN KEY(run,serial) REFERENCES motion_commit) WITHOUT ROWID;
CREATE VIEW committed_motion AS SELECT p.*,r.frame request_frame,p.frame-r.frame frames_elapsed,
 m.model,m.animation,m.animation_name FROM motion_commit p
 LEFT JOIN trace_call r ON r.run=p.run AND r.call_id=p.request
 LEFT JOIN creature_animation m ON m.type=p.actor_type AND m.motion=p.motion;
CREATE TABLE art_cycle(run TEXT,call_id INTEGER,art_id INTEGER,target_before INTEGER,target_after INTEGER,
 PRIMARY KEY(run,call_id),FOREIGN KEY(run,call_id) REFERENCES trace_call) WITHOUT ROWID;
CREATE TABLE queued_motion(run TEXT,serial INTEGER,queued_serial INTEGER,queued_frame INTEGER,kind TEXT,phase TEXT,
 call_id INTEGER,selector INTEGER,cycles INTEGER,flag INTEGER,rate REAL,blend REAL,extra INTEGER,
 secondary_state INTEGER,substate INTEGER,PRIMARY KEY(run,serial),FOREIGN KEY(run,serial) REFERENCES motion_commit) WITHOUT ROWID;
CREATE TABLE live_promotion(run TEXT REFERENCES history_run,source INTEGER REFERENCES source,receipt INTEGER REFERENCES source,
 talk_serial INTEGER,actor INTEGER,actor_type INTEGER,address INTEGER,generation INTEGER,previous_motion INTEGER,motion INTEGER,
 control0 INTEGER,control1 INTEGER,control2 INTEGER,caller_pc INTEGER,
 PRIMARY KEY(run,actor,address,control0,control1,control2)) WITHOUT ROWID;
CREATE TABLE live_snapshot(source INTEGER REFERENCES history_frame,image INTEGER REFERENCES source,actor INTEGER,
 actor_type INTEGER,address INTEGER,generation INTEGER,motion INTEGER,control0 INTEGER,control1 INTEGER,control2 INTEGER,
 PRIMARY KEY(source,actor)) WITHOUT ROWID;
CREATE VIEW control_snapshot AS SELECT f.run,f.frame,f.ms,s.*,p.source promotion_source,
 p.source IS NOT NULL active_match FROM live_snapshot s JOIN history_frame f USING(source)
 LEFT JOIN live_promotion p ON p.run=f.run AND p.actor=s.actor AND p.actor_type=s.actor_type AND p.address=s.address
 AND (p.generation IS NULL OR p.generation=s.generation)
 AND p.motion=s.motion AND (p.control0,p.control1,p.control2)=(s.control0,s.control1,s.control2);
CREATE TABLE promotion_caller(run TEXT,serial INTEGER,source INTEGER REFERENCES source,talk_serial INTEGER,
 promotion_pc INTEGER,previous_motion INTEGER,deadline REAL,clock REAL,PRIMARY KEY(run,serial),
 UNIQUE(run,talk_serial),FOREIGN KEY(run,serial) REFERENCES motion_commit) WITHOUT ROWID;
CREATE VIEW promotion_stack_control AS
 SELECT m.run,m.frame_pointer,p.promotion_pc,count(*) observations
 FROM motion_commit m JOIN promotion_caller p USING(run,serial)
 GROUP BY m.run,m.frame_pointer,p.promotion_pc;
CREATE TABLE request_clock(run TEXT,call_id INTEGER,source INTEGER REFERENCES source,talk_serial INTEGER,
 request_pc INTEGER,clock REAL,duration REAL,deadline REAL,PRIMARY KEY(run,call_id),
 UNIQUE(run,talk_serial),FOREIGN KEY(run,call_id) REFERENCES trace_call) WITHOUT ROWID;
CREATE VIEW motion_caller_site AS
 WITH sites(return_pc,callee) AS (
   SELECT return_pc,'motion_install' FROM trace_call WHERE kind='control_request'
   UNION SELECT promotion_pc,'motion_promote' FROM promotion_caller
   UNION SELECT caller_pc,'motion_promote' FROM live_promotion)
 SELECT s.return_pc,s.callee,c.address target,n.rule owner,n.address owner_address,
 n.installed_offset+s.return_pc-5-n.address installed_offset
 FROM sites s JOIN native_rule c ON c.rule=s.callee
 LEFT JOIN native_rule n ON s.return_pc-5>=n.address AND s.return_pc<=n.address+n.length;
CREATE VIEW observed_promotion AS SELECT p.*,c.owner,c.callee,c.target,
 a.animation_name previous_animation,b.animation_name animation,count(s.source) actor_frames,
 count(*) FILTER(WHERE (s.control0,s.control1,s.control2,s.motion)=(p.control0,p.control1,p.control2,p.motion)) exact_control_frames
 FROM live_promotion p JOIN motion_caller_site c ON c.return_pc=p.caller_pc AND c.callee='motion_promote'
 LEFT JOIN history_frame f ON f.run=p.run LEFT JOIN live_snapshot s ON s.source=f.source AND s.actor=p.actor
 AND s.actor_type=p.actor_type AND s.address=p.address AND (p.generation IS NULL OR p.generation=s.generation)
 LEFT JOIN creature_animation a ON a.type=p.actor_type AND a.motion=p.previous_motion
 LEFT JOIN creature_animation b ON b.type=p.actor_type AND b.motion=p.motion
 GROUP BY p.run,p.actor,p.address,p.control0,p.control1,p.control2;
CREATE VIEW pending_transition AS SELECT m.run,m.serial,m.actor,m.actor_type,m.generation,w.previous_motion,m.motion,
 w.observed_serial,w.observed_frame,m.frame,p.promotion_pc FROM motion_commit m
 JOIN pending_witness w USING(run,serial) LEFT JOIN promotion_caller p USING(run,serial);
CREATE VIEW motion_lineage AS SELECT m.run,m.serial,m.actor,m.actor_type,m.motion,m.frame,m.linkage,
 m.request,r.return_pc request_pc,q.queued_serial,q.queued_frame,q.cycles,q.secondary_state,q.substate,
 a.art_id,w.observed_serial pending_serial,p.talk_serial,p.promotion_pc,p.previous_motion,p.deadline,p.clock
 FROM motion_commit m LEFT JOIN trace_call r ON r.run=m.run AND r.call_id=m.request
 LEFT JOIN queued_motion q USING(run,serial)
 LEFT JOIN art_cycle a ON a.run=q.run AND q.kind='art_secondary' AND q.phase='return' AND a.call_id=q.call_id
 LEFT JOIN pending_witness w USING(run,serial) LEFT JOIN promotion_caller p USING(run,serial);
CREATE TABLE target_life(run TEXT,serial INTEGER,parent INTEGER,frame INTEGER,target INTEGER,target_type INTEGER,
 address INTEGER,generation INTEGER,hp INTEGER,alive INTEGER,PRIMARY KEY(run,serial),
 FOREIGN KEY(run,parent) REFERENCES art_cycle DEFERRABLE INITIALLY DEFERRED) WITHOUT ROWID;
CREATE VIEW attack_range AS SELECT p.*,c.art_id,c.target_before,c.target_after,
 p.radius+45 attack_limit,p.distance<=p.radius+45 in_attack_range
 FROM retarget_pair p JOIN art_cycle c ON c.run=p.run AND c.call_id=p.parent
 WHERE c.art_id=1071;
CREATE VIEW target_switch AS SELECT p.*,old.hp old_hp,new.hp new_hp,t.result eligible
 FROM attack_range p JOIN target_life old ON old.run=p.run AND old.parent=p.parent AND old.target=p.target_before
 JOIN trace_call t ON t.run=p.run AND t.parent=p.parent AND t.kind='art_retarget_eligible' AND t.target=p.target_after
 JOIN target_life new ON new.run=p.run AND new.parent=p.parent AND new.target=p.target_after
 AND new.address=t.target_address AND new.generation=t.target_generation AND new.target_type=t.target_type
 WHERE p.target_before<>p.target_after AND p.target=p.target_after AND old.alive=0 AND new.alive=1
 AND old.serial<t.call_id AND t.end_serial<p.distance_call AND p.radius_call<new.serial;
CREATE VIEW art_strike AS SELECT s.*,c.art_id,a.name art_name,c.call_id art_call,c.target_before,c.target_after
 FROM retail_strike s JOIN trace_call t ON t.run=s.run AND t.call_id=s.dispatch
 JOIN art_cycle c ON c.run=t.run AND c.call_id=t.parent JOIN spell a ON a.id=c.art_id AND a.family='combat_art';
CREATE VIEW requested_motion AS SELECT t.run,t.frame,t.call_id,t.actor,t.actor_type,t.argument motion,m.animation,m.animation_name
 FROM trace_call t LEFT JOIN creature_animation m ON m.type=t.actor_type AND m.motion=t.argument WHERE t.kind='control_request';
CREATE TABLE history_run(run TEXT PRIMARY KEY,source INTEGER REFERENCES source,parent TEXT REFERENCES history_run);
CREATE TABLE history_frame(source INTEGER PRIMARY KEY REFERENCES source,run TEXT REFERENCES history_run,seq INTEGER,frame INTEGER,
 ms INTEGER,hero_ref INTEGER,x INTEGER,y INTEGER,hp INTEGER,xp INTEGER,motion INTEGER,hp_cached INTEGER,hp_max INTEGER,UNIQUE(run,seq));
CREATE VIEW hero_interval AS SELECT f.run,p.source previous_source,f.source,p.ms previous_ms,f.ms,
 p.hp previous_hp,f.hp,f.hp-p.hp hp_delta,f.xp-p.xp xp_delta,f.hp_cached,f.hp_max
 FROM history_frame f JOIN history_frame p ON p.run=f.run AND p.seq=f.seq-1 AND p.hero_ref=f.hero_ref;
CREATE TABLE history_actor(source INTEGER REFERENCES history_frame,ref INTEGER,type INTEGER,generation INTEGER,x INTEGER,y INTEGER,
 hp INTEGER,motion INTEGER,primary_state INTEGER,primary_sub INTEGER,secondary_state INTEGER,secondary_sub INTEGER,
 group_id INTEGER,wake_seconds REAL,task_kind INTEGER,task_arg INTEGER,task_x INTEGER,task_y INTEGER,address INTEGER,PRIMARY KEY(source,ref));
CREATE TABLE history_quest(source INTEGER REFERENCES history_frame,id INTEGER,flags INTEGER,PRIMARY KEY(source,id));
CREATE TABLE history_item(source INTEGER REFERENCES history_frame,ref INTEGER,type INTEGER,block_sha256 TEXT,ground INTEGER,carried INTEGER,
 slot INTEGER,address INTEGER,PRIMARY KEY(source,ref));
CREATE VIEW actor_timeline AS SELECT f.run,f.frame,f.ms,a.*,f.x hero_x,f.y hero_y,f.hp hero_hp,
 CASE WHEN a.primary_state=4 THEN a.task_arg END pursuit_ref,
 CASE WHEN a.primary_state=4 THEN a.task_arg=f.hero_ref END pursuing_hero,
 CASE a.primary_state WHEN 0 THEN 'actor_acquisition' WHEN 4 THEN 'actor_pursuit' END handler_candidate,
 lag(a.primary_state) OVER w previous_primary,lag(a.motion) OVER w previous_motion,lag(a.hp) OVER w previous_hp
 FROM history_frame f JOIN history_actor a USING(source)
 WINDOW w AS (PARTITION BY f.run,a.ref,a.type,a.address,a.generation ORDER BY f.seq);
CREATE VIEW combat_interval AS SELECT h.*,a.ref,a.type,a.generation,p.hp actor_previous_hp,a.hp actor_hp,
 a.hp-p.hp actor_hp_delta,p.primary_state previous_state,a.primary_state,a.secondary_state,a.motion
 FROM hero_interval h JOIN history_actor a USING(source)
 JOIN history_actor p ON p.source=h.previous_source AND p.ref=a.ref AND p.type=a.type
 AND p.address=a.address AND p.generation IS a.generation
 WHERE p.hp<>a.hp OR p.primary_state<>a.primary_state OR p.secondary_state<>a.secondary_state;
CREATE VIEW actor_transition AS SELECT a.*,m.animation,m.animation_name
 FROM actor_timeline a LEFT JOIN creature_animation m ON m.type=a.type AND m.motion=a.motion
 WHERE a.previous_primary IS NOT NULL AND (a.previous_primary<>a.primary_state OR a.previous_motion<>a.motion);
CREATE TABLE history_save(recording TEXT PRIMARY KEY REFERENCES history_run,source INTEGER REFERENCES source,
 snapshot INTEGER REFERENCES history_frame,x INTEGER,y INTEGER,hp_cached INTEGER,hp_max INTEGER,hp INTEGER,xp INTEGER);
CREATE TABLE saved_slot(recording TEXT REFERENCES history_save,slot INTEGER,ref INTEGER,PRIMARY KEY(recording,slot));
CREATE TABLE history_restore(restart TEXT PRIMARY KEY REFERENCES history_run,source INTEGER REFERENCES source);
CREATE TABLE load_event(restart TEXT REFERENCES history_restore,source INTEGER REFERENCES source,serial INTEGER,frame INTEGER,
 event TEXT,phase TEXT,hp_cached INTEGER,hp_max INTEGER,hp INTEGER,PRIMARY KEY(restart,serial));
CREATE VIEW restart_pair AS SELECT r.parent recording,r.run restart,a.source before_source,b.source after_source,
 s.x before_x,s.y before_y,b.x after_x,b.y after_y,s.hp before_hp,b.hp after_hp,s.xp before_xp,b.xp after_xp,
 s.source save_source,t.source copy_source,s.hp_cached saved_cache,s.hp_max saved_max,
 a.ms snapshot_ms,a.hp snapshot_hp,z.source final_source,z.ms final_ms,z.hp final_hp,b.ms first_image_ms,
 coalesce(e.hp,b.hp) initial_observed_hp,coalesce(e.frame,b.frame) initial_frame,e.source chronology,
 s.hp=coalesce(e.hp,b.hp) hp_matches
 FROM history_restore t JOIN history_run r ON r.run=t.restart JOIN history_save s ON s.recording=r.parent
 JOIN history_frame a ON a.source=s.snapshot JOIN history_frame b ON b.run=r.run AND b.seq=0
 JOIN history_frame z ON z.run=r.parent AND z.seq=(SELECT max(seq) FROM history_frame WHERE run=r.parent)
 LEFT JOIN load_event e ON e.restart=t.restart AND e.serial=(SELECT min(serial) FROM load_event WHERE restart=t.restart);
CREATE VIEW restart_item AS SELECT p.recording,p.restart,a.ref,a.type,a.slot before_slot,b.slot after_slot,
 a.block_sha256,b.block_sha256=a.block_sha256 same_block,b.type restored_type,b.ref restored_ref,s.ref serialized_ref
 FROM restart_pair p JOIN history_item a ON p.before_source=a.source
 LEFT JOIN saved_slot s ON s.recording=p.recording AND s.slot=a.slot
 LEFT JOIN history_item b ON p.after_source=b.source AND
 ((a.slot IS NOT NULL AND b.slot=a.slot) OR (a.slot IS NULL AND a.ref=b.ref));
CREATE VIEW restart_quest AS SELECT p.recording,p.restart,a.id,a.flags before_flags,b.flags after_flags
 FROM restart_pair p JOIN history_quest a ON p.before_source=a.source LEFT JOIN history_quest b ON p.after_source=b.source AND a.id=b.id;
CREATE TABLE dialog_record(stream INTEGER,offset INTEGER,id INTEGER,name TEXT COLLATE NOCASE,vector INTEGER,state INTEGER,extra INTEGER,PRIMARY KEY(stream,offset)) WITHOUT ROWID;
CREATE TABLE script_edge(stream INTEGER,offset INTEGER,opcode INTEGER,shape TEXT,name TEXT COLLATE NOCASE,target TEXT,resource TEXT,number INTEGER,other INTEGER,x INTEGER,y INTEGER,PRIMARY KEY(stream,offset)) WITHOUT ROWID;
CREATE TABLE predicate(stream INTEGER,offset INTEGER,ordinal INTEGER,kind TEXT,symbol TEXT COLLATE NOCASE,operand INTEGER,PRIMARY KEY(stream,offset,ordinal)) WITHOUT ROWID;
CREATE TABLE interaction_point(stream INTEGER,offset INTEGER,ordinal INTEGER,tag INTEGER,label TEXT COLLATE NOCASE,x INTEGER,y INTEGER,layer INTEGER,PRIMARY KEY(stream,offset,ordinal)) WITHOUT ROWID;
CREATE TABLE script_parameter(stream INTEGER,offset INTEGER,ordinal INTEGER,tag INTEGER,value,PRIMARY KEY(stream,offset,ordinal)) WITHOUT ROWID;
CREATE TABLE equip_request(stream INTEGER,offset INTEGER,ordinal INTEGER,type INTEGER,PRIMARY KEY(stream,offset,ordinal)) WITHOUT ROWID;
CREATE INDEX dialog_name ON dialog_record(stream,name);
CREATE INDEX quest_by_id ON quest(tree,id);
CREATE INDEX typed_op ON script_edge(opcode,stream,offset);
CREATE INDEX typed_name ON script_edge(stream,name,opcode);
CREATE INDEX script_condition ON predicate(stream,symbol);
CREATE INDEX sector_by_xy ON sector(tree,x,y);
CREATE INDEX level_site ON sector_band(stream,offset);
CREATE VIEW dialogue AS
SELECT b.tree,b.source,d.*,p.name procedure_name,p.quest_id,p.start,p.length FROM binding b
JOIN dialog_record d ON b.stream=d.stream LEFT JOIN procedure p ON p.tree=b.tree AND p.vector=d.vector WHERE b.file='startcode';
-- Both native loaders insert a blank slot zero. Name lookup stops at the first match.
CREATE VIEW dialogue_registry AS
SELECT d.*,row_number() OVER (PARTITION BY tree ORDER BY offset) registry_slot,
       min(offset) OVER (PARTITION BY tree,name COLLATE NOCASE) first_offset
FROM dialogue d;
CREATE VIEW npc_dialogue AS
SELECT n.tree,n.file,n.offset,n.type,n.handle,n.dialogue dialogue_name,d.offset definition_offset,d.id dialogue_id,
       d.vector,d.procedure_name,d.quest_id,q.title,
       CASE WHEN b.stream IS NOT NULL THEN coalesce(d.registry_slot,-1) END lookup_result,
       CASE WHEN b.stream IS NULL THEN 'unknown registry' WHEN d.registry_slot IS NULL THEN 'no initial binding'
            ELSE 'registered name' END status
FROM npc n LEFT JOIN binding b ON b.tree=n.tree AND b.file='startcode'
LEFT JOIN dialogue_registry d ON d.tree=n.tree AND d.offset=d.first_offset AND d.name=n.dialogue COLLATE NOCASE
 AND (n.file<>'startcode' OR d.offset<n.offset)
LEFT JOIN quest q ON q.tree=n.tree AND q.id=d.quest_id WHERE n.dialogue<>'';
CREATE VIEW script_site AS
SELECT b.tree,t.campaign,t.variant,b.file,b.source,s.*,p.vector,p.name procedure_name,p.quest_id owner_quest
FROM script_edge s JOIN binding b USING(stream) JOIN tree t ON t.id=b.tree
LEFT JOIN procedure p ON b.file='funkcode' AND p.tree=b.tree
 AND p.vector=(SELECT vector FROM procedure WHERE tree=b.tree AND length>0 AND start<=s.offset ORDER BY start DESC LIMIT 1)
 AND s.offset<p.start+p.length;
CREATE VIEW quest_transition AS
SELECT s.tree,s.file,s.offset,s.vector,s.procedure_name,s.owner_quest,s.opcode,s.shape,s.number explicit_id,
       CASE WHEN s.shape='implicit' THEN s.owner_quest WHEN s.opcode=54 AND s.shape='candidate' AND target.id IS NULL THEN s.owner_quest ELSE s.number END target_quest
FROM script_site s LEFT JOIN quest target ON target.tree=s.tree AND target.id=s.number WHERE s.opcode IN(15,20,21,54,117);
CREATE VIEW quest_book AS SELECT tree,file,offset,owner_quest,number quest_id,other entry_kind,resource FROM script_site WHERE opcode=53;
CREATE VIEW quest_reward AS SELECT tree,file,offset,vector,procedure_name,owner_quest,shape,
 CASE opcode WHEN 17 THEN 'xp' ELSE 'gold' END unit,name recipient,number amount FROM script_site WHERE opcode IN(17,18);
CREATE VIEW quest_objective AS
SELECT s.tree,s.file,s.offset,s.owner_quest,CASE WHEN s.shape='candidate' THEN coalesce(s.number,s.owner_quest) END quest_id,s.target quest_variable,s.shape,
 CASE WHEN s.opcode=64 AND lower(s.name)='off' THEN 'clear' WHEN s.opcode=64 THEN 'handle' WHEN s.name IS NOT NULL THEN 'position' ELSE 'coordinates' END kind,
 s.name,coalesce(s.x,p.x) x,coalesce(s.y,p.y) y
FROM script_site s JOIN binding b ON b.tree=s.tree AND b.file='startcode'
LEFT JOIN position p ON s.opcode=63 AND p.stream=b.stream AND p.label=s.name
 AND p.offset=(SELECT max(offset) FROM position WHERE stream=b.stream AND label=s.name) WHERE s.opcode IN(63,64);
CREATE VIEW procedure_edge AS
SELECT s.tree,s.file,s.offset,s.vector caller,s.owner_quest,s.procedure_name,s.opcode,s.shape,s.name target_name,
 p.vector callee,p.quest_id callee_quest,s.resource caption_key,s.number timer_id,s.other timer_value
FROM script_site s LEFT JOIN procedure p ON p.tree=s.tree AND p.name=s.name WHERE s.opcode IN(22,56,60);
CREATE VIEW dialogue_choice AS SELECT * FROM procedure_edge WHERE opcode=60;
CREATE VIEW quest_links AS
SELECT e.*,a.title owner_title,b.title target_title FROM quest_transition e
LEFT JOIN quest a ON a.tree=e.tree AND a.id=e.owner_quest
LEFT JOIN quest b ON b.tree=e.tree AND b.id=e.target_quest;
CREATE VIEW quest_dependency AS
SELECT c.tree,c.file,c.offset,c.vector,c.owner_quest,c.procedure_name,p.kind,p.operand,p.symbol,q.id referenced_quest,q.title
FROM script_site c JOIN predicate p USING(stream,offset) JOIN quest q ON q.tree=c.tree AND q.id=cast(p.symbol AS INTEGER)
WHERE p.kind IN ('bit_set','bit_clear') AND p.symbol=cast(q.id AS TEXT);
CREATE VIEW quest_timer AS
SELECT e.*,p.vector target_vector FROM script_site e LEFT JOIN procedure p ON p.tree=e.tree AND p.name=e.name
WHERE e.opcode IN (56,57);
CREATE VIEW quest_objective_npc AS
SELECT q.tree,q.file,q.offset,q.quest_id,q.name handle,n.type,n.file declaration_file,n.offset declaration_offset,n.cell_x,n.cell_y
FROM quest_objective q LEFT JOIN npc n ON n.tree=q.tree AND n.handle=q.name COLLATE NOCASE WHERE q.kind='handle';
CREATE VIEW dialogue_state_change AS SELECT tree,file,offset,owner_quest,name,number state,shape FROM script_site WHERE opcode=86;
CREATE VIEW npc_dialogue_change AS SELECT s.tree,s.file,s.offset,s.name handle,s.target dialogue_name,d.vector,d.quest_id,
 coalesce(d.registry_slot,-1) lookup_result
FROM script_site s LEFT JOIN dialogue_registry d ON d.tree=s.tree AND d.offset=d.first_offset AND d.name=s.target COLLATE NOCASE
 AND (s.file<>'startcode' OR d.offset<s.offset)
WHERE s.opcode IN (3,71) AND s.target IS NOT NULL;
CREATE VIEW dialogue_request AS SELECT s.tree,s.file,s.offset,s.owner_quest,s.name,d.vector,d.procedure_name,d.quest_id FROM script_site s LEFT JOIN dialogue d ON d.tree=s.tree AND d.name=s.name WHERE s.opcode=95;
CREATE VIEW quest_condition AS SELECT s.tree,s.file,s.offset,s.owner_quest,s.procedure_name,s.opcode,s.shape,p.ordinal,p.kind,p.symbol,p.operand
FROM script_site s LEFT JOIN predicate p USING(stream,offset) WHERE s.opcode IN(58,66);
CREATE VIEW variable_write AS SELECT tree,file,offset,owner_quest,opcode,name symbol,number operand,target expression FROM script_site WHERE opcode IN(67,68,69,75,76);
CREATE VIEW dialogue_effect AS
SELECT d.tree,d.id,d.name,d.vector,d.quest_id,e.offset,e.opcode,e.length FROM dialogue d JOIN binding b ON b.tree=d.tree AND b.file='funkcode'
JOIN event e ON e.stream=b.stream AND e.offset>=d.start AND e.offset+e.length<=d.start+d.length AND e.offset<d.start+d.length;

-- Definition IDs, template grants and scripted requests are not item instances.
CREATE TABLE hero_start(source INTEGER PRIMARY KEY,hero_type INTEGER,level INTEGER,gold INTEGER,experience INTEGER,attributes TEXT);
CREATE TABLE hero_skill(source INTEGER,hero_type INTEGER,slot INTEGER,skill INTEGER,rank INTEGER,PRIMARY KEY(source,slot));
CREATE TABLE skill(id INTEGER PRIMARY KEY,resource INTEGER,name TEXT);
CREATE TABLE item_display(type INTEGER PRIMARY KEY,width INTEGER,height INTEGER,footprint_source TEXT,base_value INTEGER,scale REAL,rx REAL,ry REAL,rz REAL,dx REAL,anchor_x INTEGER,anchor_y INTEGER,dz REAL);
CREATE TABLE item_media(type INTEGER PRIMARY KEY,miniature INTEGER,profile INTEGER,book_key INTEGER,fx_mode INTEGER,fx_texture INTEGER);
CREATE VIEW rune_spell AS SELECT i.type,i.name rune_name,i.rune_descriptor,s.family,s.name spell_name,s.learn_mask,
 CASE WHEN i.rune_descriptor=0 THEN 'empty descriptor' WHEN s.id IS NULL THEN 'native miss: neither table' ELSE 'matched' END status,
 s.slot ability_slot,
 i.type BETWEEN 5375 AND 5782 AND i.rune_descriptor<>0 unfiltered_pool,
 i.type BETWEEN 5375 AND 5782 AND i.rune_descriptor<>0
   AND EXISTS(SELECT 1 FROM hero_spell h WHERE h.spell_id=i.rune_descriptor) class_pool
FROM item i LEFT JOIN spell s ON s.id=i.rune_descriptor WHERE i.category=28;
CREATE VIEW rune_hero AS SELECT r.*,h.hero_type,h.hero_name,h.body FROM rune_spell r LEFT JOIN hero_spell h ON h.spell_id=r.rune_descriptor;
CREATE VIEW starting_skill AS SELECT a.*,h.hero_name,s.name skill_name FROM hero_skill a JOIN hero h ON h.body=a.hero_type LEFT JOIN skill s ON s.id=a.skill;
CREATE VIEW starting_art AS SELECT t.*,s.name spell_name,(s.learn_mask & h.class_bit)<>0 learnable,(t.flags&1) known FROM template_art t JOIN hero h ON h.body=t.hero_type LEFT JOIN spell s ON s.id=t.id;
CREATE VIEW starting_item AS SELECT t.source,t.hero_type,hi.name hero_name,t.entry,t.ref,t.type,i.name item_name,i.internal_name,t.worn_slot,t.modifiers,CASE WHEN t.worn_slot IS NULL THEN 'inventory' ELSE 'worn' END equip_state FROM template_item t LEFT JOIN item i ON i.type=t.type LEFT JOIN item hi ON hi.type=t.hero_type;
CREATE VIEW creature_skill AS SELECT c.type,c.name creature_name,j.key slot,j.value skill_id,s.name skill_name FROM creatures c,json_each(c.skills) j LEFT JOIN skill s ON s.id=j.value WHERE j.value<>0;
CREATE VIEW skill_art AS SELECT t.*,k.name skill_name,s.name art_name FROM skill_target t LEFT JOIN skill k ON k.id=t.skill LEFT JOIN spell s ON s.id=t.spell_id;
CREATE VIEW inventory_appearance AS SELECT d.*,i.name,i.category,m.ordinal model,m.internal_name,i.skin FROM item_display d JOIN item i USING(type) LEFT JOIN item_model m USING(type);
CREATE VIEW npc_loadout AS
WITH hand AS (SELECT tree,file,offset,type actor_type,handle,'main' hand,main_hand type FROM npc WHERE main_hand>0 UNION ALL
 SELECT tree,file,offset,type,handle,'off',off_hand FROM npc WHERE off_hand>0)
SELECT h.*,i.name item_name,i.category,i.internal_name,e.attachment_slot,e.type IS NOT NULL wearable FROM hand h LEFT JOIN item i USING(type) LEFT JOIN equipment e USING(type);
CREATE VIEW scripted_equipment AS SELECT s.tree,s.file,s.offset,s.owner_quest,s.name handle,e.ordinal,e.type,i.name item_name FROM script_site s JOIN equip_request e USING(stream,offset) LEFT JOIN item i ON i.type=e.type;
CREATE VIEW equipment_set AS SELECT s.id,s.name set_name,m.ordinal,m.type,i.name item_name,i.category,e.attachment_slot FROM item_set s JOIN set_member m ON s.id=m.set_id JOIN item i ON i.type=m.type LEFT JOIN equipment e ON e.type=m.type;
CREATE VIEW item_modifier AS SELECT m.type,i.name,d.*,m.ordinal FROM modifier_item m JOIN modifier d ON d.id=m.modifier LEFT JOIN item i ON i.type=m.type;
CREATE VIEW item_book AS SELECT i.type,i.name,m.book_key title_key,m.book_key+1 body_key FROM item_media m JOIN item i USING(type) WHERE m.book_key IS NOT NULL;
-- book_key is a positional global.res slot index (NOT a decimal-name hash); title at book_key, body at book_key+1.
CREATE TABLE book_text(slot INTEGER PRIMARY KEY, text TEXT);
CREATE VIEW item_book_text AS SELECT ib.type,ib.name,ib.title_key,ib.body_key,tt.text title_text,bt.text body_text FROM item_book ib LEFT JOIN book_text tt ON tt.slot=ib.title_key LEFT JOIN book_text bt ON bt.slot=ib.body_key;

-- Keep every authored band and instruction in order. Never sample the RNG.
CREATE TABLE level_adjustment(slot INTEGER PRIMARY KEY,difficulty INTEGER,lo_delta INTEGER,hi_delta INTEGER);
CREATE TABLE balance_scalar(name TEXT PRIMARY KEY,offset INTEGER,value REAL);
CREATE TABLE positive_range(equipment_type INTEGER,ordinal INTEGER,offset INTEGER PRIMARY KEY,lower_id INTEGER,upper_id INTEGER,socket_field INTEGER);
CREATE TABLE loot_weight(family TEXT,ordinal INTEGER,offset INTEGER,key INTEGER,value INTEGER,PRIMARY KEY(family,ordinal));
CREATE TABLE unique_threshold(ordinal INTEGER PRIMARY KEY,offset INTEGER,key INTEGER,base REAL,scale REAL,weight REAL);
CREATE TABLE shop_category(tab INTEGER,ordinal INTEGER,category INTEGER,weight INTEGER,offset INTEGER,PRIMARY KEY(tab,ordinal));
CREATE TABLE currency(ordinal INTEGER PRIMARY KEY,offset INTEGER,type INTEGER);
CREATE VIEW spawn_level AS SELECT b.tree,b.file,l.stream,l.offset,z.vector,z.x sector_x,z.y sector_y,z.dungeon,z.phase,
 d.difficulty,l.min_level raw_min,l.max_level raw_max,l.min_level+d.lo_delta min_level,l.max_level+d.hi_delta max_level
FROM sector_band l JOIN binding b USING(stream) JOIN sector z ON z.tree=b.tree AND z.vector=(SELECT vector FROM procedure WHERE tree=b.tree AND length>0 AND start<=l.offset ORDER BY start DESC LIMIT 1)
JOIN procedure p ON p.tree=z.tree AND p.vector=z.vector AND l.offset<p.start+p.length
JOIN level_adjustment d ON d.difficulty IS NOT NULL WHERE b.file='funkcode';
CREATE VIEW enemy_drop AS
WITH request AS (SELECT s.*,i.category IN (2,3,32) is_actor,j.category IN (2,3,32) second_actor FROM script_site s LEFT JOIN item i ON i.type=s.number LEFT JOIN item j ON j.type=s.other WHERE opcode=137),
 normalized AS (SELECT tree,campaign,variant,file,offset,procedure_name,owner_quest,shape,
 CASE WHEN second_actor AND NOT is_actor THEN other ELSE number END creature_type,
 CASE WHEN second_actor AND NOT is_actor THEN number ELSE other END item_type,x chance FROM request)
SELECT r.*,c.name creature_name,c.hostile_to_hero,i.name item_name,
 CASE WHEN r.chance=0 THEN 'zero / remove existing' WHEN r.chance>0 THEN 'register or update' ELSE 'unknown' END operation
FROM normalized r LEFT JOIN creatures c ON c.type=r.creature_type LEFT JOIN item i ON i.type=r.item_type;
CREATE VIEW quest_pickup AS SELECT s.tree,s.file,s.offset,s.owner_quest,s.number type,i.name item_name,s.other required_count,s.name callback FROM script_site s LEFT JOIN item i ON i.type=s.number WHERE s.opcode=136;
CREATE VIEW enemy_spawn_band AS
SELECT e.tree,e.file,e.offset,e.ordinal,e.type,e.weight,e.kind,e.sector_x,e.sector_y,e.dungeon,e.vector,e.phase,
       l.offset band_offset,l.min_level,l.max_level
FROM enemy_spawns e LEFT JOIN sector_band l ON l.stream=e.stream
 AND l.offset>=(SELECT start FROM procedure WHERE tree=e.tree AND vector=e.vector)
 AND l.offset<(SELECT start+length FROM procedure WHERE tree=e.tree AND vector=e.vector);
CREATE VIEW quest_drop_pickup AS
SELECT e.tree,e.owner_quest,e.creature_type,e.item_type,e.item_name,e.chance,e.operation,e.offset drop_offset,
       p.offset pickup_offset,p.required_count,p.callback
FROM enemy_drop e LEFT JOIN quest_pickup p ON p.tree=e.tree AND p.owner_quest=e.owner_quest AND p.type=e.item_type
WHERE e.owner_quest>0;
CREATE VIEW scripted_pool AS SELECT s.tree,s.file,s.offset,s.number pool,s.other type,i.name,i.internal_name FROM script_site s LEFT JOIN item i ON i.type=s.other WHERE s.opcode=114;
CREATE VIEW pricing_inputs AS
SELECT d.type,i.name,d.base_value,k.id trading_skill,k.name trading_name,g.value gold_per_level,c.value charisma_scale
FROM item_display d JOIN item i USING(type) JOIN skill k ON k.id=21
JOIN balance_scalar g ON g.name='GoldXLev' JOIN balance_scalar c ON c.name='GoldX2Lev';
CREATE VIEW shop_candidate AS SELECT c.tab,c.ordinal,c.category,c.weight,i.type,i.name,d.base_value,e.item_level,e.required_level FROM shop_category c JOIN inventory_definition i USING(category) JOIN item_display d USING(type) LEFT JOIN equipment_descriptor e ON e.slot=i.weapon_row WHERE c.category<>28;
CREATE VIEW modifier_range AS SELECT m.type,m.modifier,r.* FROM modifier_item m JOIN modifier d ON d.id=m.modifier JOIN positive_range r ON r.equipment_type=d.equipment_type;

-- Media: names and offsets only. Missing clips and ambiguous aliases remain visible.
CREATE TABLE model_bone(model INTEGER,bone INTEGER,parent INTEGER,name TEXT COLLATE NOCASE,channel INTEGER,extension INTEGER,offset INTEGER,PRIMARY KEY(model,bone)) WITHOUT ROWID;
CREATE TABLE sound_symbol(ordinal INTEGER PRIMARY KEY,offset INTEGER,sound_id INTEGER,stem TEXT COLLATE NOCASE);
CREATE TABLE sound_asset(sound_id INTEGER PRIMARY KEY,offset INTEGER,bytes INTEGER,codec TEXT);
CREATE TABLE sound_profile(profile INTEGER PRIMARY KEY,offset INTEGER,name TEXT);
CREATE TABLE sound_variant(profile INTEGER,slot INTEGER,variant INTEGER,offset INTEGER,sound_id INTEGER,PRIMARY KEY(profile,slot,variant)) WITHOUT ROWID;
CREATE TABLE sound_slot(family TEXT,slot INTEGER,name TEXT,offset INTEGER,PRIMARY KEY(family,slot));
CREATE TABLE music_file(source INTEGER PRIMARY KEY,stem TEXT COLLATE NOCASE);
CREATE TABLE ui_element(id INTEGER PRIMARY KEY,stored_id INTEGER,offset INTEGER,flags INTEGER,sheet TEXT,u0 REAL,v0 REAL,u1 REAL,v1 REAL);
CREATE TABLE spell_effect(spell_id INTEGER,effect_type INTEGER,dispatch_line INTEGER,rule TEXT,PRIMARY KEY(spell_id,dispatch_line));
CREATE TABLE effect_resource(effect_type INTEGER,kind TEXT,resource TEXT,rule TEXT,PRIMARY KEY(effect_type,kind,resource));
CREATE TABLE projectile_rule(context TEXT,weapon_mode INTEGER,projectile INTEGER,weapon INTEGER,effect INTEGER,rule TEXT);
CREATE TABLE swing_profile(mode INTEGER PRIMARY KEY,profile INTEGER);
CREATE INDEX snd_by_id ON sound_symbol(sound_id);
CREATE UNIQUE INDEX snd_by_name ON sound_symbol(stem);
CREATE INDEX music_by_name ON music_file(stem);
CREATE INDEX bone_name ON model_bone(model,name);
CREATE INDEX profile_by_sound ON sound_variant(sound_id);
CREATE VIEW sound AS SELECT s.*,a.offset pak_offset,a.bytes,a.codec,f.source music_source FROM sound_symbol s LEFT JOIN sound_asset a USING(sound_id) LEFT JOIN music_file f USING(stem);
CREATE VIEW item_sound AS SELECT i.type,i.name item_name,i.category,p.profile,p.name profile_name,v.slot,v.variant,v.sound_id,s.stem,s.codec
FROM item_media m JOIN item i USING(type) JOIN sound_profile p ON m.profile=p.profile AND p.profile>0 JOIN sound_variant v USING(profile) LEFT JOIN sound s ON s.sound_id=v.sound_id AND v.sound_id>0;
CREATE TABLE voice_case(type INTEGER,profile INTEGER,source INTEGER,line INTEGER,PRIMARY KEY(type,line,profile)) WITHOUT ROWID;
CREATE TABLE footstep_surface(surface INTEGER PRIMARY KEY,slot INTEGER);
CREATE VIEW creature_sound AS
SELECT c.type,c.name creature_name,c.class,v.profile,p.name profile_name,v.source,v.line,
       a.slot,k.name cue,a.variant,a.sound_id,s.stem,s.codec
FROM voice_case v JOIN creatures c USING(type) LEFT JOIN sound_profile p USING(profile)
LEFT JOIN sound_variant a ON a.profile=v.profile AND v.profile>0 LEFT JOIN sound_slot k ON k.family='creature' AND k.slot=a.slot
LEFT JOIN sound s ON s.sound_id=a.sound_id AND a.sound_id>0;
CREATE VIEW hero_footstep AS
SELECT h.body,h.hero_name,f.surface,f.slot,k.name cue,v.profile,v.variant,v.sound_id,s.stem
FROM hero h CROSS JOIN footstep_surface f JOIN sound_variant v ON v.slot=f.slot
 AND v.profile=CASE WHEN h.body IN(1,6,7,9) THEN 103 ELSE 102 END
JOIN sound_slot k ON k.family='surface' AND k.slot=f.slot LEFT JOIN sound_symbol s ON s.sound_id=v.sound_id AND v.sound_id>0;
-- Prefix test is eight bytes; insertion is nine. The full symbol must then match.
CREATE VIEW script_audio AS
WITH requests AS (
 SELECT tree,file,offset,owner_quest,opcode,name requested,target actor,shape,
        CASE WHEN name<>'' AND upper(substr(name,1,8))='SOUND_FX' THEN name
             WHEN name<>'' THEN 'SOUND_FX_'||name END lookup_key
 FROM script_site WHERE opcode IN (104,127,128))
SELECT e.tree,e.file,e.offset,e.owner_quest,e.opcode,e.requested,e.actor,s.sound_id,s.stem,s.music_source,s.pak_offset,
       e.lookup_key,e.shape,
       CASE WHEN e.shape='candidate' AND e.lookup_key IS NOT NULL THEN coalesce(s.sound_id,0) END lookup_result,
       CASE WHEN e.shape='text buffer' THEN 'buffer candidate'
            WHEN e.lookup_key IS NULL THEN 'unknown operand'
            WHEN s.sound_id IS NULL THEN 'native miss: no dispatch'
            WHEN s.sound_id=0 THEN 'zero symbol: no dispatch' ELSE 'matched' END status
FROM requests e LEFT JOIN sound s ON substr(e.lookup_key,9,1)='_' AND s.stem=substr(e.lookup_key,10);
CREATE VIEW retail_miss AS
SELECT 'npc_dialogue' family,tree,file,offset,type,dialogue_name requested,lookup_result,'dialogue_lookup' rule,status outcome
FROM npc_dialogue WHERE lookup_result=-1
UNION ALL
SELECT 'rune_spell',NULL,NULL,NULL,type,cast(rune_descriptor AS TEXT),0,'rune_use','no learnable ability'
FROM rune_spell WHERE status='native miss: neither table'
UNION ALL
SELECT 'script_audio',tree,file,offset,NULL,lookup_key,lookup_result,'sound_lookup',status
FROM script_audio WHERE lookup_result=0 AND sound_id IS NULL;

-- win-uw-gold228 app/scripts/us/global.res is byte-identical to the installed
-- Linux resource (source id 1). Wording recovered there is candidate text for
-- failed Linux requests only; sound_id and no-dispatch status are preserved.
CREATE VIEW recovered_wording AS
SELECT a.tree,a.file,a.offset,a.owner_quest,a.opcode,a.requested,a.lookup_key,a.status,
 w.build wording_build,w.member wording_member,w.resource_sha256,w.index_offset,w.offset,w.bytes,w.sha256 text_sha256,
 EXISTS(SELECT 1 FROM subtitle s WHERE s.build='linux-installed' AND s.text_key=w.text_key) subtitle_retained
FROM script_audio a JOIN patch_wording w ON w.build='win-uw-gold228' AND w.text_key=substr(a.lookup_key,10)
WHERE a.lookup_result=0 AND a.sound_id IS NULL AND a.shape='candidate'
 AND w.resource_sha256=(SELECT sha256 FROM source WHERE id=1);
CREATE VIEW patch_sound_text_bank AS
SELECT p.build,p.source,p.member,p.resource_sha256,p.text_key,p.index_offset,p.offset,p.bytes,p.sha256 text_sha256,
 s.sound_id,s.stem,a.offset pak_offset,a.bytes pak_bytes,a.codec
FROM patch_sound_text p JOIN sound_symbol s ON s.stem=p.text_key JOIN sound_asset a ON a.sound_id=s.sound_id;
CREATE VIEW plus_orphan_voice AS
SELECT v.profile,v.name,v.slot,v.variant,v.offset,v.sound_id,c.language clip_language,c.member clip_member,
 c.sha256 clip_sha256,l.sound_id linux_sound_id,l.stem linux_stem_candidate
FROM plus_audio_variant v
LEFT JOIN audio_clip c ON c.build='plus-internacional-2023' AND c.slot=v.sound_id
LEFT JOIN sound_symbol l ON l.sound_id=v.sound_id
WHERE v.sound_id>0 AND NOT EXISTS(SELECT 1 FROM plus_audio_symbol s WHERE s.sound_id=v.sound_id);
CREATE VIEW animation_audio AS SELECT a.model,a.motion,a.animation,a.animation_name,a.weapon_mode,p.profile,v.slot,v.variant,v.sound_id,s.stem FROM action_animation a JOIN swing_profile p ON a.weapon_mode=p.mode JOIN sound_variant v ON v.profile=p.profile AND v.slot=5 LEFT JOIN sound_symbol s ON s.sound_id=v.sound_id WHERE a.action='attack_base';
CREATE VIEW animation_marker AS SELECT a.model,a.motion,a.animation,a.animation_name,m.slot mark_slot,m.foot_l,m.foot_r,m.front_l,m.front_r,m.speed,m.hit_slots FROM model_animation a JOIN motion_mark m ON m.slot=(SELECT max(slot) FROM motion_mark WHERE ordinal=a.animation);
CREATE VIEW attachment_socket AS SELECT im.type,im.ordinal model,b.bone,b.parent,b.name socket FROM item_model im JOIN model_bone b ON b.model=im.ordinal WHERE b.name IN ('Bone_weapon_01','Bone_weapon_02','Bip01 L Forearm','Bip01 Spine2','Bone_spine','horse_bone','Canon_fx01');
CREATE VIEW spell_ui AS
WITH states AS (SELECT family,id,icon,'empty' state,element0 element FROM spell UNION ALL SELECT family,id,icon,'load',element1 FROM spell UNION ALL SELECT family,id,icon,'full',element2 FROM spell)
SELECT s.*,u.sheet,u.u0,u.v0,u.u1,u.v1,(SELECT max(id) FROM texture WHERE name=upper(s.icon)) icon_texture,
 (SELECT max(id) FROM texture WHERE name=u.sheet) sheet_texture FROM states s LEFT JOIN ui_element u ON u.id=s.element;
CREATE VIEW effect_sound AS SELECT r.effect_type,r.rule,s.sound_id,s.stem,s.codec FROM effect_resource r JOIN sound s ON s.sound_id=cast(r.resource AS INTEGER) WHERE r.kind='sound';
CREATE VIEW effect_texture AS SELECT r.effect_type,r.resource,r.rule,(SELECT max(id) FROM texture WHERE name=r.resource) texture_id FROM effect_resource r WHERE r.kind='texture';
CREATE VIEW spell_visual AS SELECT s.id,s.name,f.effect_type,i.internal_name,f.dispatch_line,f.rule FROM spell s LEFT JOIN spell_effect f ON f.spell_id=s.id LEFT JOIN item i ON i.type=f.effect_type WHERE s.family='spell';
CREATE VIEW projectile_asset AS SELECT p.*,i.internal_name,pic.model,pic.texture_id FROM projectile_rule p LEFT JOIN item i ON p.projectile=i.type LEFT JOIN item_texture pic ON pic.type=p.projectile;

-- Sector index is authoritative. Building ordinals include the empty origin record.
CREATE TABLE world_sector(id INTEGER PRIMARY KEY,x INTEGER,y INTEGER,key_offset INTEGER,stream_offset INTEGER,compressed_bytes INTEGER,expanded_bytes INTEGER,region INTEGER,climate INTEGER,music INTEGER,ambient INTEGER,liquid9 INTEGER,liquid10 INTEGER,UNIQUE(x,y));
CREATE TABLE static_head(sector INTEGER,cell INTEGER,x INTEGER,y INTEGER,head INTEGER,PRIMARY KEY(sector,cell)) WITHOUT ROWID;
CREATE TABLE sector_tile(sector INTEGER,tile INTEGER,cells INTEGER,PRIMARY KEY(sector,tile)) WITHOUT ROWID;
CREATE TABLE interior(sector INTEGER,ordinal INTEGER,offset INTEGER,x INTEGER,y INTEGER,width INTEGER,height INTEGER,grid_offset INTEGER,grid_bytes INTEGER,PRIMARY KEY(sector,ordinal)) WITHOUT ROWID;
CREATE TABLE interior_entry(sector INTEGER,ordinal INTEGER,x INTEGER,y INTEGER,class INTEGER,attribute INTEGER);
CREATE TABLE terrain_tile(id INTEGER PRIMARY KEY,offset INTEGER,texture_id INTEGER,orientation INTEGER);
CREATE TABLE sprite(id INTEGER PRIMARY KEY,offset INTEGER,width INTEGER,height INTEGER,pieces INTEGER);
CREATE TABLE sprite_piece(sprite INTEGER,ordinal INTEGER,offset INTEGER,texture_id INTEGER,right_x INTEGER,bottom_y INTEGER,left_x INTEGER,top_y INTEGER,u0 REAL,v0 REAL,u1 REAL,v1 REAL,PRIMARY KEY(sprite,ordinal)) WITHOUT ROWID;
CREATE INDEX interior_by_cell ON interior_entry(x,y);
CREATE INDEX head_by_static ON static_head(head);
CREATE VIEW sector_music AS SELECT w.*,s.stem music_name,a.stem ambient_name FROM world_sector w LEFT JOIN sound_symbol s ON s.sound_id=w.music AND w.music>0 LEFT JOIN sound_symbol a ON a.sound_id=w.ambient AND w.ambient>0;
CREATE VIEW npc_geography AS SELECT n.*,w.id sector_id,w.region,w.climate FROM npc n LEFT JOIN world_sector w ON n.cell_x>=0 AND n.cell_y>=0 AND w.x=n.cell_x/64 AND w.y=n.cell_y/64;
CREATE VIEW merchant_geography AS SELECT m.*,w.id sector_id,w.region FROM merchant m LEFT JOIN world_sector w ON w.x=m.x/64 AND w.y=m.y/64;
CREATE VIEW portal_geography AS SELECT p.*,w.id destination_sector,w.region destination_region FROM portal_links p LEFT JOIN world_sector w ON p.dest_x>=0 AND p.dest_y>=0 AND w.x=p.dest_x/64 AND w.y=p.dest_y/64;
CREATE VIEW static_geography AS SELECT o.*,w.x sector_x,w.y sector_y,w.region,i.internal_name,i.sprite,CASE WHEN (o.flags&32)<>0 THEN m.miniature END miniature_texture FROM world_object o LEFT JOIN world_sector w ON w.id=o.sector_id LEFT JOIN item i ON i.type=o.type LEFT JOIN item_media m ON m.type=i.type;
CREATE VIEW trigger_static AS SELECT t.id trigger_id,t.state,t.static_id,o.type,o.sector_id,o.iso_x,o.iso_y,o.child_head,o.region_ordinal,o.trigger_id reverse_trigger FROM world_trigger t LEFT JOIN world_object o ON t.static_id=o.slot WHERE t.kind=16;
CREATE VIEW trigger_interior AS
SELECT t.trigger_id,t.static_id,t.state,i.slot marker,i.sector_id,i.region_ordinal,i.x,i.y,i.width,i.height
FROM trigger_static t JOIN interior_static i ON i.parent_id=t.static_id;
CREATE VIEW door_control AS
SELECT d.tree,d.file,d.offset,d.handle,d.type,d.trigger_name,d.callback,d.cell_x,d.cell_y,
       s.file control_file,s.offset control_offset,s.owner_quest,s.procedure_name,s.target
FROM locations d LEFT JOIN script_site s ON d.handle<>'' AND d.handle<>'NON_UNIQUE'
 AND s.tree=d.tree AND s.opcode=2 AND s.name=d.handle COLLATE NOCASE WHERE d.opcode=8 AND d.category=10;
CREATE VIEW hotspot_callback AS
SELECT e.tree,e.file,e.offset,e.name,e.target,p.vector,p.quest_id,e.x,e.y,e.layer
FROM interaction e LEFT JOIN procedure p ON p.tree=e.tree AND p.name=e.target COLLATE NOCASE WHERE e.opcode=94 AND e.tag=4;
CREATE VIEW region_sector AS SELECT w.*,d.tree,d.name dynamic_region_name,d.task_limit FROM world_sector w LEFT JOIN dynamic_region d ON d.region=w.region AND w.region>0;
CREATE VIEW door_state_parameter AS SELECT s.tree,s.file,s.offset,s.name,s.owner_quest,p.ordinal,p.tag,p.value FROM script_site s JOIN script_parameter p USING(stream,offset) WHERE s.opcode=2;
CREATE VIEW interior_static AS SELECT o.slot,o.sector_id,o.region_ordinal,o.parent_id,r.x,r.y,r.width,r.height FROM world_object o JOIN interior r ON r.sector=o.sector_id AND r.ordinal=o.region_ordinal AND r.width>0 WHERE o.parent_id<>0;
CREATE VIEW terrain_texture AS SELECT s.sector,s.tile,s.cells,t.orientation,t.texture_id,x.name FROM sector_tile s LEFT JOIN terrain_tile t ON t.id=s.tile LEFT JOIN texture x ON x.id=t.texture_id;
CREATE VIEW object_sprite AS SELECT i.type,i.internal_name,i.sprite,p.ordinal,p.texture_id,t.name,p.left_x,p.top_y,p.right_x,p.bottom_y FROM item i JOIN sprite_piece p ON p.sprite=i.sprite LEFT JOIN texture t ON t.id=p.texture_id;
CREATE VIEW interaction AS SELECT e.tree,e.file,e.offset,e.owner_quest,e.opcode,e.name,e.target,p.ordinal,p.tag,p.label,p.x,p.y,p.layer FROM script_site e LEFT JOIN interaction_point p USING(stream,offset) WHERE e.opcode IN (2,3,48,49,50,71,72,94);
CREATE VIEW trigger_patch AS SELECT e.*,w.id sector_id,w.region FROM interaction e LEFT JOIN world_sector w ON e.x>=0 AND e.y>=0 AND w.x=e.x/64 AND w.y=e.y/64 WHERE e.opcode=50;
