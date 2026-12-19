-- Each installed stream is indexed once. Its tree bindings, including empty
-- procedures and repeated weights, are separate; offsets are zero-based bytes.
CREATE TABLE source(id INTEGER PRIMARY KEY, path TEXT UNIQUE, bytes INTEGER, sha256 TEXT, stream INTEGER);
CREATE TABLE oracle_build(build TEXT PRIMARY KEY,game TEXT,version TEXT,platform TEXT,language TEXT,kind TEXT,image INTEGER REFERENCES source);
CREATE TABLE build_source(build TEXT REFERENCES oracle_build,source INTEGER REFERENCES source,role TEXT,PRIMARY KEY(build,source,role)) WITHOUT ROWID;
CREATE INDEX source_build ON build_source(source);
CREATE TABLE plus_distribution(build TEXT PRIMARY KEY REFERENCES oracle_build,edition TEXT,official_distribution INTEGER,receipt INTEGER REFERENCES source);
CREATE TABLE plus_file(build TEXT REFERENCES plus_distribution,member TEXT,path TEXT,bytes INTEGER,sha256 TEXT,PRIMARY KEY(build,member)) WITHOUT ROWID;
CREATE TABLE plus_span(member TEXT,family TEXT,offset INTEGER,server_offset INTEGER,entries INTEGER,stride INTEGER,PRIMARY KEY(member,family)) WITHOUT ROWID;
CREATE TABLE plus_difference(member TEXT,family TEXT,slot INTEGER,PRIMARY KEY(member,family,slot),
 FOREIGN KEY(member,family) REFERENCES plus_span) WITHOUT ROWID;
CREATE VIEW plus_comparison AS
SELECT a.build patch,a.member,a.path patch_path,b.path distribution_path,a.sha256 patch_sha256,b.sha256 distribution_sha256,
 CASE WHEN b.member IS NULL THEN 'absent' WHEN a.sha256=b.sha256 THEN 'identical' ELSE 'different' END status
FROM plus_file a JOIN plus_distribution d USING(build)
LEFT JOIN plus_file b ON b.build='plus-internacional-2023' AND b.member=a.member WHERE d.official_distribution=1;
CREATE VIEW plus_ability AS
SELECT f.build,f.member,f.sha256,s.offset+(a.slot-1)*s.stride offset,a.build patch,a.offset server_offset,
 a.family,a.slot,a.id,a.name official_name,a.name_key,a.description_key,a.icon,a.element0,a.element1,a.element2,a.learn_mask
FROM plus_span s JOIN plus_file f ON f.member=s.member AND f.build='plus-internacional-2023'
JOIN win_server_ability a ON a.family=s.family AND a.slot BETWEEN 1 AND s.entries
 AND a.offset=s.server_offset+(a.slot-1)*s.stride
JOIN plus_distribution d ON d.build=a.build AND d.official_distribution=1
LEFT JOIN plus_difference x ON x.member=s.member AND x.family=s.family AND x.slot=a.slot WHERE x.slot IS NULL;
CREATE VIEW plus_type AS
SELECT f.build,f.member,f.sha256,s.offset+t.offset-s.server_offset offset,t.build patch,t.offset server_offset,
 t.type,t.symbol official_symbol,x.slot IS NULL identical
FROM plus_span s JOIN plus_file f ON f.member=s.member AND f.build='plus-internacional-2023'
JOIN win_server_type t ON s.family='type' AND t.offset>=s.server_offset AND t.offset<s.server_offset+s.entries*s.stride
JOIN plus_distribution d ON d.build=t.build AND d.official_distribution=1
LEFT JOIN plus_difference x ON x.member=s.member AND x.family=s.family AND x.slot=1+(t.offset-s.server_offset)/s.stride;
CREATE VIEW build_inventory AS
SELECT o.*,s.path binary_path,s.sha256 binary_sha256,d.edition,d.official_distribution,
 CASE WHEN o.image IS NULL THEN o.kind
      WHEN o.build='linux-installed' THEN 'catalogue target'
      WHEN EXISTS(SELECT 1 FROM win_tree w WHERE w.build=o.build) THEN 'Windows campaign evidence'
      WHEN EXISTS(SELECT 1 FROM dictionary_span d WHERE d.build=o.build) THEN 'dictionary evidence'
      ELSE 'image only' END coverage
FROM oracle_build o LEFT JOIN source s ON s.id=o.image LEFT JOIN plus_distribution d USING(build);
CREATE VIEW source_origin AS SELECT b.build,b.role,s.* FROM build_source b JOIN source s ON s.id=b.source;
CREATE TABLE dictionary_span(build TEXT,family TEXT,offset INTEGER,entries INTEGER,digest TEXT,PRIMARY KEY(build,family)) WITHOUT ROWID;
CREATE TABLE dictionary_entry(digest TEXT,ordinal INTEGER,ident INTEGER,symbol TEXT,PRIMARY KEY(digest,ordinal)) WITHOUT ROWID;
CREATE VIEW build_symbol AS
SELECT d.build,o.image source,d.family,e.ordinal,d.offset+68*e.ordinal offset,e.ident,e.symbol
FROM dictionary_span d JOIN oracle_build o USING(build) JOIN dictionary_entry e USING(digest);
CREATE TABLE armalion_definition(source INTEGER,type INTEGER,offset INTEGER,category INTEGER,flags INTEGER,model_name TEXT,PRIMARY KEY(source,type)) WITHOUT ROWID;
CREATE VIEW armalion_item AS SELECT b.build,d.* FROM armalion_definition d JOIN build_source b USING(source)
WHERE b.role IN ('shared media','disc container');
CREATE TABLE resource_pair(linux_source INTEGER PRIMARY KEY,windows_source INTEGER UNIQUE);
CREATE VIEW build_resource AS SELECT p.*,l.path linux_path,w.path windows_path,l.sha256=w.sha256 identical
FROM resource_pair p JOIN source l ON l.id=p.linux_source JOIN source w ON w.id=p.windows_source;
-- Restrict reuse to entire byte-identical script trees. This says nothing about VM behaviour.
CREATE VIEW build_tree AS SELECT 'linux-installed' build,t.* FROM tree t
UNION ALL SELECT 'win228eng',t.* FROM tree t WHERE EXISTS(SELECT 1 FROM binding WHERE tree=t.id)
AND NOT EXISTS(SELECT 1 FROM binding b LEFT JOIN build_resource r ON r.linux_source=b.source
               WHERE b.tree=t.id AND r.identical IS NOT 1);
CREATE VIEW build_rule AS SELECT 'linux-installed' build,b.build reference_build,n.*
FROM native_rule n JOIN build_source b ON b.source=n.reference_source AND b.role='reference image';
CREATE TABLE win_payload(build TEXT PRIMARY KEY,source INTEGER,member TEXT,sha256 TEXT,bytes INTEGER,zero_bytes INTEGER);
CREATE TABLE win_language(build TEXT PRIMARY KEY,source INTEGER);
CREATE TABLE win_label(build TEXT,type INTEGER,resource INTEGER,name TEXT,PRIMARY KEY(build,type)) WITHOUT ROWID;
CREATE TABLE win_ability(build TEXT,source INTEGER,offset INTEGER,family TEXT,slot INTEGER,id INTEGER,name_key INTEGER,description_key INTEGER,name TEXT,icon TEXT,element0 INTEGER,element1 INTEGER,element2 INTEGER,learn_mask INTEGER,PRIMARY KEY(build,family,slot)) WITHOUT ROWID;
CREATE VIEW win_ability_compare AS SELECT a.*,s.slot linux_slot,s.learn_mask linux_mask,
 CASE WHEN s.id IS NULL THEN 'Windows only' WHEN (s.name_key,s.description_key,s.icon,s.element0,s.element1,s.element2,s.learn_mask)
 IS (a.name_key,a.description_key,a.icon,a.element0,a.element1,a.element2,a.learn_mask) THEN 'same fields' ELSE 'different fields' END comparison
 FROM win_ability a LEFT JOIN spell s USING(family,id);
-- Package source IDs refer to the installer. Offsets below are member-relative.
CREATE TABLE win_patch_member(build TEXT,role TEXT,source INTEGER REFERENCES source,member TEXT,bytes INTEGER,sha256 TEXT,PRIMARY KEY(build,role)) WITHOUT ROWID;
CREATE TABLE win_client_probe(build TEXT PRIMARY KEY,sections TEXT,overlay_bytes INTEGER,upx_magic INTEGER,client_state TEXT,
 protector TEXT,protector_build INTEGER,protector_date TEXT,marker_offset INTEGER);
CREATE TABLE win_server_type(build TEXT,type INTEGER,offset INTEGER,symbol TEXT,resource_name TEXT,PRIMARY KEY(build,type)) WITHOUT ROWID;
CREATE TABLE win_server_ability AS SELECT * FROM win_ability WHERE 0;
CREATE UNIQUE INDEX server_ability_id ON win_server_ability(build,family,id);
CREATE VIEW win_server_compare AS
SELECT a.*,m.member,m.sha256,g.slot gold_slot,g.name gold_name,g.learn_mask gold_mask,
 CASE WHEN g.id IS NULL THEN 'not in Gold'
 WHEN (a.name_key,a.description_key,a.icon,a.element0,a.element1,a.element2,a.learn_mask)
 IS (g.name_key,g.description_key,g.icon,g.element0,g.element1,g.element2,g.learn_mask)
 THEN 'same fields' ELSE 'different fields' END comparison
FROM win_server_ability a JOIN win_patch_member m ON m.build=a.build AND m.role='server'
LEFT JOIN win_ability g ON g.build='win228server' AND g.family=a.family AND g.id=a.id;
CREATE TABLE win_template_art(build TEXT,role TEXT,hero_type INTEGER,offset INTEGER,family TEXT,id INTEGER,permanent INTEGER,temporary INTEGER,flags INTEGER,PRIMARY KEY(build,role,offset)) WITHOUT ROWID;
CREATE VIEW win_starting_ability AS
SELECT t.*,m.source,m.member,m.sha256,a.slot server_slot,a.name server_name
FROM win_template_art t JOIN win_patch_member m USING(build,role)
LEFT JOIN win_server_ability a USING(build,family,id);
CREATE VIEW win_patch_rune AS SELECT t.*,m.source,m.member,m.sha256
FROM win_server_type t JOIN win_patch_member m USING(build)
WHERE m.role='server' AND (symbol GLOB 'TYPE_SPELL_UPGRADE_*' OR symbol GLOB 'TYPE_SMOVE_UPGRADE_*');
CREATE VIEW win_patch_coverage AS
SELECT c.*,p.sha256 client_sha256,m.sha256 server_sha256,
 (SELECT count(*) FROM win_server_type s WHERE s.build=c.build) type_count,
 (SELECT count(*) FROM win_ability a WHERE a.build=c.build) client_rows,
 (SELECT count(*) FROM win_server_ability a WHERE a.build=c.build) server_rows,
 (SELECT count(*) FROM win_template_art t WHERE t.build=c.build) starting_rows
FROM win_client_probe c JOIN win_payload p USING(build) JOIN win_patch_member m USING(build) WHERE m.role='server';
CREATE TABLE win_member(build TEXT,campaign TEXT,variant TEXT,stream INTEGER,source INTEGER,member TEXT,PRIMARY KEY(build,campaign,variant,stream)) WITHOUT ROWID;
CREATE TABLE win_stream(id INTEGER PRIMARY KEY,kind TEXT,bytes INTEGER,sha256 TEXT);
CREATE TABLE win_tree(build TEXT,campaign TEXT,variant TEXT,startcode INTEGER,funkcode INTEGER,vectoren INTEGER,PRIMARY KEY(build,campaign,variant)) WITHOUT ROWID;
CREATE TABLE win_vector(stream INTEGER,vector INTEGER,name TEXT,start INTEGER,length INTEGER,quest INTEGER,PRIMARY KEY(stream,vector)) WITHOUT ROWID;
CREATE INDEX win_span ON win_vector(stream,start);
CREATE TABLE win_dialog(stream INTEGER,offset INTEGER,name TEXT COLLATE NOCASE,vector INTEGER,PRIMARY KEY(stream,offset)) WITHOUT ROWID;
CREATE INDEX win_dialog_name ON win_dialog(stream,name);
CREATE TABLE win_site(stream INTEGER,offset INTEGER,opcode INTEGER,decoded INTEGER,tags BLOB,type INTEGER,second_type INTEGER,third_type INTEGER,label TEXT,target TEXT,number INTEGER,PRIMARY KEY(stream,offset)) WITHOUT ROWID;
CREATE INDEX win_op ON win_site(stream,opcode);
CREATE VIEW win_event AS SELECT t.build,t.campaign,t.variant,m.source,m.member,s.*,v.vector,v.name procedure_name,v.quest
 FROM win_tree t JOIN win_member m USING(build,campaign,variant) JOIN win_site s ON s.stream=m.stream
 LEFT JOIN win_vector v ON m.stream=t.funkcode AND v.stream=t.vectoren
 AND v.vector=(SELECT vector FROM win_vector WHERE stream=t.vectoren AND start<=s.offset ORDER BY start DESC LIMIT 1)
 AND s.offset<v.start+v.length WHERE m.stream IN(t.startcode,t.funkcode);
CREATE VIEW win_npc AS SELECT e.build,e.campaign,e.variant,e.source,e.member,e.offset,e.type,e.label handle,e.second_type main_hand,
 e.third_type off_hand,e.target dialogue,e.procedure_name,e.quest,d.vector dialogue_vector,p.name callback,p.quest dialogue_quest
 FROM win_event e JOIN win_tree t USING(build,campaign,variant)
 LEFT JOIN win_dialog d ON d.stream=t.startcode AND d.name=e.target
 LEFT JOIN win_vector p ON p.stream=t.vectoren AND p.vector=d.vector WHERE e.opcode=1 AND e.decoded;
CREATE VIEW win_script_compare AS SELECT w.build,w.campaign,w.variant,w.source,w.member,s.kind,s.sha256,l.id linux_source,
 CASE WHEN l.id IS NULL THEN 'no Linux member' WHEN l.sha256=s.sha256 THEN 'identical' ELSE 'different' END comparison
 FROM win_member w JOIN win_stream s ON s.id=w.stream LEFT JOIN tree t USING(campaign,variant)
 LEFT JOIN binding b ON b.tree=t.id AND b.file=s.kind LEFT JOIN source l ON l.id=b.source;
CREATE VIEW win_rune AS SELECT l.build,l.type,l.name rune_name,i.rune_descriptor,a.id,a.name ability_name,a.learn_mask
 FROM win_label l JOIN item i USING(type) LEFT JOIN win_ability a ON a.build=l.build AND a.id=i.rune_descriptor WHERE i.category=28;
CREATE TABLE tree(id INTEGER PRIMARY KEY, campaign TEXT, variant TEXT, UNIQUE(campaign,variant));
CREATE TABLE binding(tree INTEGER,file TEXT,source INTEGER,stream INTEGER,PRIMARY KEY(tree,file)) WITHOUT ROWID;
CREATE TABLE item_raw(source INTEGER,slot INTEGER,offset INTEGER,target INTEGER,category INTEGER,internal_name TEXT,skin INTEGER,sprite INTEGER,base_ref INTEGER,admitted INTEGER,PRIMARY KEY(source,slot)) WITHOUT ROWID;
CREATE TABLE item(type INTEGER PRIMARY KEY,source INTEGER,slot INTEGER,inherited_from INTEGER,category INTEGER,internal_name TEXT,skin INTEGER,sprite INTEGER,base_ref INTEGER,name TEXT,weapon_row INTEGER,armour_group INTEGER,rune_descriptor INTEGER,flags INTEGER);
CREATE TABLE name_entry(slot INTEGER PRIMARY KEY,offset INTEGER,type INTEGER,symbol TEXT);
CREATE TABLE equipment_descriptor(slot INTEGER PRIMARY KEY,offset INTEGER,extra_offset INTEGER,type INTEGER,parent INTEGER,mode INTEGER,set_flag INTEGER,required_level INTEGER,item_level INTEGER,author_name TEXT);
CREATE TABLE equipment_pool(pool INTEGER,ordinal INTEGER,offset INTEGER,type INTEGER,PRIMARY KEY(pool,ordinal));
CREATE TABLE armour_switch(group_id INTEGER,ordinal INTEGER,offset INTEGER,wearer INTEGER,mesh INTEGER,PRIMARY KEY(group_id,ordinal));
CREATE TABLE item_set(id INTEGER PRIMARY KEY,offset INTEGER,resource INTEGER,name TEXT);
CREATE TABLE set_member(set_id INTEGER,ordinal INTEGER,type INTEGER,PRIMARY KEY(set_id,ordinal));
CREATE TABLE modifier(id INTEGER PRIMARY KEY,offset INTEGER,equipment_type INTEGER,min_level INTEGER,min_rarity INTEGER,blocks INTEGER);
CREATE TABLE modifier_item(modifier INTEGER,ordinal INTEGER,type INTEGER,PRIMARY KEY(modifier,ordinal));
CREATE TABLE modifier_block(modifier INTEGER,ordinal INTEGER,offset INTEGER,chance_flags INTEGER,conditional_id INTEGER,packed_range INTEGER,skill_group INTEGER,spell_value INTEGER,skill_value INTEGER,PRIMARY KEY(modifier,ordinal));
CREATE TABLE loot_pool(pool TEXT,ordinal INTEGER,offset INTEGER,type INTEGER,PRIMARY KEY(pool,ordinal));
CREATE TABLE merchant(campaign TEXT,offset INTEGER,x INTEGER,y INTEGER,kind INTEGER);
CREATE TABLE spell(family TEXT,slot INTEGER,offset INTEGER,id INTEGER,name_key INTEGER,name TEXT,description_key INTEGER,icon TEXT,school INTEGER,regen_base REAL,regen_step REAL,learn_mask INTEGER,element0 INTEGER,element1 INTEGER,element2 INTEGER,PRIMARY KEY(family,slot));
CREATE TABLE skill_target(skill INTEGER,ordinal INTEGER,offset INTEGER,spell_id INTEGER);
CREATE TABLE asset(source INTEGER,slot INTEGER,offset INTEGER,length INTEGER,kind INTEGER,ordinal INTEGER,name TEXT,root_ok INTEGER,problem TEXT,PRIMARY KEY(kind,ordinal));
CREATE TABLE motion_mark(slot INTEGER PRIMARY KEY,offset INTEGER,ordinal INTEGER,field INTEGER,foot_l REAL,foot_r REAL,front_l REAL,front_r REAL,speed REAL,hit_slots TEXT);
CREATE TABLE creature(slot INTEGER PRIMARY KEY,offset INTEGER,type INTEGER,class INTEGER,flags INTEGER,exp_a INTEGER,exp_b INTEGER,attributes TEXT,skills TEXT,speed_a INTEGER,speed_b INTEGER,bonus_pairs TEXT,bonus_values TEXT,bonus_classes TEXT,damping TEXT);
CREATE TABLE faction(actor INTEGER,target INTEGER,friendly INTEGER,offset INTEGER,PRIMARY KEY(actor,target));
CREATE TABLE opcode(code INTEGER,keyword TEXT,offset INTEGER,PRIMARY KEY(code,keyword));
CREATE TABLE procedure(tree INTEGER,vector INTEGER,offset INTEGER,name TEXT COLLATE NOCASE,start INTEGER,length INTEGER,quest_id INTEGER,PRIMARY KEY(tree,vector)) WITHOUT ROWID;
CREATE TABLE quest(tree INTEGER,slot INTEGER,offset INTEGER,id INTEGER,title TEXT,enum_a INTEGER,enum_b INTEGER,PRIMARY KEY(tree,slot)) WITHOUT ROWID;
CREATE TABLE hook(tree INTEGER,quest_slot INTEGER,role TEXT,vector INTEGER,PRIMARY KEY(tree,quest_slot,role)) WITHOUT ROWID;
CREATE TABLE dynamic_region(tree INTEGER,region INTEGER,offset INTEGER,name TEXT,task_limit INTEGER,PRIMARY KEY(tree,region));
CREATE TABLE dynamic_vector(tree INTEGER,region INTEGER,pool TEXT,ordinal INTEGER,vector INTEGER);
CREATE TABLE dynamic_group(tree INTEGER,region INTEGER,group_id INTEGER,offset INTEGER,slots TEXT,header TEXT);
CREATE TABLE event(stream INTEGER,offset INTEGER,length INTEGER,opcode INTEGER,PRIMARY KEY(stream,offset)) WITHOUT ROWID;
CREATE TABLE event_detail(stream INTEGER,offset INTEGER,operand_status TEXT,tags TEXT,resource_handles TEXT,PRIMARY KEY(stream,offset)) WITHOUT ROWID;
CREATE TABLE position(stream INTEGER,offset INTEGER,label TEXT COLLATE NOCASE,x INTEGER,y INTEGER,PRIMARY KEY(stream,offset)) WITHOUT ROWID;
CREATE TABLE placement(stream INTEGER,offset INTEGER,opcode INTEGER,type INTEGER,handle TEXT,script_name TEXT,x INTEGER,y INTEGER,layer INTEGER,place TEXT COLLATE NOCASE,main_hand INTEGER,off_hand INTEGER,dialogue TEXT,task TEXT,art TEXT,trigger_name TEXT,callback TEXT COLLATE NOCASE,PRIMARY KEY(stream,offset)) WITHOUT ROWID;
CREATE TABLE spawn(stream INTEGER,offset INTEGER,opcode INTEGER,ordinal INTEGER,kind INTEGER,type INTEGER,weight INTEGER,flag INTEGER,minimum INTEGER,maximum INTEGER,PRIMARY KEY(stream,offset,ordinal)) WITHOUT ROWID;
CREATE TABLE sector_band(stream INTEGER,offset INTEGER,parameter INTEGER,min_level INTEGER,max_level INTEGER);
CREATE TABLE loot_operand(stream INTEGER,offset INTEGER,opcode INTEGER,ordinal INTEGER,tag INTEGER,value INTEGER);
CREATE TABLE destination(stream INTEGER,offset INTEGER,opcode INTEGER,label TEXT COLLATE NOCASE,x INTEGER,y INTEGER,layer INTEGER,facing INTEGER);
CREATE TABLE trigger_site(stream INTEGER,offset INTEGER,name TEXT COLLATE NOCASE,a TEXT,b TEXT);
CREATE TABLE registration(stream INTEGER,offset INTEGER,name TEXT COLLATE NOCASE,vector INTEGER);
CREATE TABLE world_trigger(slot INTEGER PRIMARY KEY,offset INTEGER,id INTEGER,kind INTEGER,static_id INTEGER,state INTEGER,extra INTEGER);
CREATE TABLE world_object(slot INTEGER PRIMARY KEY,offset INTEGER,id INTEGER,type INTEGER,flags INTEGER,iso_x INTEGER,iso_y INTEGER,next_id INTEGER,sector_id INTEGER,child_head INTEGER,parent_id INTEGER,trigger_id INTEGER,collision_mask INTEGER,region_ordinal INTEGER);
CREATE TABLE witness_frame(source INTEGER PRIMARY KEY,run_id TEXT,frame INTEGER,actual_ms INTEGER,qualified INTEGER,items_complete INTEGER,actor_overflow INTEGER);
CREATE TABLE observation(source INTEGER,family TEXT,ref INTEGER,type INTEGER,identity_ok INTEGER,state TEXT);
CREATE TABLE provenance(dataset TEXT PRIMARY KEY,origin TEXT,interpretation TEXT);
CREATE VIEW dataset_origin AS
SELECT p.*,CASE WHEN dataset='opcode' THEN 'linux1001'
 WHEN dataset IN ('hit_sample','damage_sample') THEN 'lgp-combat-log'
 WHEN dataset GLOB 'win_*' OR dataset GLOB 'plus_*'
 OR dataset IN ('evidence_site','ability_operand','speech_cue','audio_coverage','world_state','subtitle') THEN NULL
 WHEN dataset NOT IN ('build_inventory','source_origin','build_symbol','armalion_item','build_resource','build_tree','build_rule')
 THEN 'linux-installed' END target_build FROM provenance p;

CREATE TABLE native_rule(rule TEXT PRIMARY KEY,reference_source INTEGER,address INTEGER,installed_offset INTEGER,length INTEGER,sha256 TEXT);
CREATE TABLE hero_body(body INTEGER PRIMARY KEY,hero_type INTEGER,class_bit INTEGER);
CREATE TABLE item_restriction(type INTEGER PRIMARY KEY,offset INTEGER,flags INTEGER,class_mask INTEGER);
CREATE TABLE class_gate(type INTEGER,body INTEGER,class_allowed INTEGER,reason TEXT,PRIMARY KEY(type,body)) WITHOUT ROWID;
CREATE TABLE motion_reference(model INTEGER,motion INTEGER,animation INTEGER,offset INTEGER,PRIMARY KEY(model,motion)) WITHOUT ROWID;
CREATE TABLE action_motion(action_row INTEGER,action TEXT,weapon_mode INTEGER,motion INTEGER,offset INTEGER,PRIMARY KEY(action_row,weapon_mode));
CREATE TABLE spell_selector(spell_id INTEGER,body_rule INTEGER,class_rule INTEGER,mounted INTEGER,motion INTEGER,branch TEXT,PRIMARY KEY(spell_id,body_rule,class_rule,mounted)) WITHOUT ROWID;
CREATE TABLE art_selector(art_id INTEGER,body_rule INTEGER,mounted INTEGER,weapon_mode INTEGER,motion INTEGER,branch TEXT,PRIMARY KEY(art_id,body_rule,mounted,weapon_mode)) WITHOUT ROWID;
CREATE TABLE texture(id INTEGER PRIMARY KEY,source INTEGER,slot INTEGER,offset INTEGER,name TEXT,width INTEGER,height INTEGER,kind INTEGER);
CREATE TABLE texture_node(model INTEGER,node INTEGER,offset INTEGER,lookup_name TEXT,embedded_bytes INTEGER,PRIMARY KEY(model,node)) WITHOUT ROWID;
CREATE TABLE texture_probe(lookup_name TEXT PRIMARY KEY,bucket INTEGER,probes INTEGER,texture_id INTEGER,loose_present INTEGER) WITHOUT ROWID;
CREATE TABLE motion_header(model INTEGER PRIMARY KEY,offset INTEGER,sha256 TEXT);
CREATE TABLE merged_motion_check(model INTEGER PRIMARY KEY,source INTEGER,offset INTEGER,nonzero INTEGER,sha256 TEXT);
CREATE TABLE material(model INTEGER,material INTEGER,offset INTEGER,name TEXT,node INTEGER,PRIMARY KEY(model,material)) WITHOUT ROWID;
CREATE TABLE draw_group(model INTEGER,group_id INTEGER,offset INTEGER,form_mesh INTEGER,material INTEGER,PRIMARY KEY(model,group_id)) WITHOUT ROWID;
CREATE TABLE worn_sample(source INTEGER,body INTEGER,slot INTEGER,ref INTEGER,type INTEGER,PRIMARY KEY(source,slot));
CREATE TABLE motion_sample(source INTEGER,ref INTEGER,body INTEGER,motion INTEGER,role TEXT,PRIMARY KEY(source,role,ref));
CREATE TABLE play_animation(stream INTEGER,offset INTEGER,handle TEXT COLLATE NOCASE,motion INTEGER,parameter INTEGER,other_handle TEXT,PRIMARY KEY(stream,offset));
CREATE INDEX named_texture ON texture(name,id);
CREATE INDEX animation_model ON motion_reference(animation,model);
CREATE INDEX class_body ON class_gate(body,class_allowed,type);
CREATE INDEX play_handle ON play_animation(handle,stream);
CREATE INDEX texture_key ON texture_node(lookup_name);
CREATE INDEX placement_handle ON placement(handle COLLATE NOCASE);
CREATE VIEW models AS SELECT * FROM asset WHERE kind=64;
CREATE VIEW animations AS SELECT a.*,m.slot mark_slot,m.speed FROM asset a LEFT JOIN motion_mark m ON m.slot=(SELECT max(slot) FROM motion_mark WHERE ordinal=a.ordinal) WHERE kind=65;
CREATE TABLE template_item(source INTEGER,hero_type INTEGER,entry INTEGER,offset INTEGER,ref INTEGER,type INTEGER,worn_slot INTEGER,modifiers INTEGER,PRIMARY KEY(source,entry));
CREATE TABLE template_art(source INTEGER,hero_type INTEGER,entry INTEGER,offset INTEGER,kind INTEGER,id INTEGER,permanent INTEGER,temporary INTEGER,flags INTEGER,PRIMARY KEY(source,entry));
CREATE TABLE sector(tree INTEGER,vector INTEGER,x INTEGER,y INTEGER,dungeon INTEGER,phase TEXT,PRIMARY KEY(tree,vector)) WITHOUT ROWID;
CREATE TABLE group_parameter(stream INTEGER,offset INTEGER,ordinal INTEGER,tag INTEGER,word_a INTEGER,word_b INTEGER,PRIMARY KEY(stream,offset,ordinal)) WITHOUT ROWID;
CREATE TABLE teleporter_parameter(stream INTEGER,offset INTEGER,ordinal INTEGER,tag INTEGER,value INTEGER);
CREATE VIEW inventory_definition AS SELECT * FROM item WHERE category IN (5,6,7,8,9,13,15,16,17,18,19,20,21,22,23,24,25,26,28,29,30,31,33);
CREATE VIEW equipment AS
SELECT i.*,d.mode,d.required_level,d.item_level,d.parent,d.author_name,
 CASE i.category WHEN 17 THEN 0 WHEN 6 THEN 1 WHEN 19 THEN 2 WHEN 22 THEN 3 WHEN 23 THEN 4 WHEN 18 THEN 5 WHEN 24 THEN 6 WHEN 21 THEN 7 WHEN 13 THEN 12 WHEN 5 THEN 13 WHEN 25 THEN 17 WHEN 29 THEN 18 END AS attachment_slot
FROM item i LEFT JOIN equipment_descriptor d ON i.weapon_row=d.slot
WHERE i.category IN (5,6,8,13,17,18,19,20,21,22,23,24,25,27,29,33);
CREATE VIEW creatures AS SELECT c.*,i.name,i.internal_name,1-a.friendly AS hostile_to_hero,1-b.friendly AS hero_hostile_to FROM creature c LEFT JOIN item i ON i.type=c.type LEFT JOIN faction a ON a.actor=c.class AND a.target=1 LEFT JOIN faction b ON b.actor=1 AND b.target=c.class WHERE c.type<>0;
CREATE VIEW enemies AS SELECT * FROM creatures WHERE hostile_to_hero=1;
CREATE VIEW quest_hook AS SELECT h.*,q.id quest_id,q.title,p.name procedure_name,p.start,p.length FROM hook h JOIN quest q ON h.tree=q.tree AND h.quest_slot=q.slot LEFT JOIN procedure p ON h.vector<>0 AND h.tree=p.tree AND h.vector=p.vector;
CREATE VIEW events AS SELECT b.tree,t.campaign,bs.build,ob.version,ob.platform,t.variant,b.file,b.source,e.* FROM binding b JOIN tree t ON t.id=b.tree LEFT JOIN build_source bs ON bs.source=b.source LEFT JOIN oracle_build ob ON ob.build=bs.build JOIN event e ON e.stream=b.stream;
CREATE VIEW event_sites AS
SELECT e.*,p.vector,p.name procedure_name,p.quest_id,
       (SELECT group_concat(keyword,' / ') FROM opcode WHERE code=e.opcode) AS keywords
FROM events e LEFT JOIN procedure p ON p.tree=e.tree AND e.file='funkcode'
 AND p.vector=(SELECT vector FROM procedure WHERE tree=e.tree AND length>0 AND start<=e.offset ORDER BY start DESC LIMIT 1)
 AND e.offset+e.length<=p.start+p.length;
-- Placement cells: literal coordinates, then the tree's startcode label, then
-- the shared same-tree label rule (schema 25). Conflicting or absent labels
-- stay NULL; dynamic CPOS and +VAR template labels never resolve.
CREATE VIEW locations AS SELECT b.tree,t.campaign,bs.build,ob.version,ob.platform,t.variant,b.file,b.source,p.*,coalesce(p.x,pos.x,tl.x) cell_x,coalesce(p.y,pos.y,tl.y) cell_y,i.internal_name,i.category,i.name type_name FROM placement p JOIN binding b ON b.stream=p.stream JOIN tree t ON t.id=b.tree LEFT JOIN build_source bs ON bs.source=b.source LEFT JOIN oracle_build ob ON ob.build=bs.build LEFT JOIN binding start ON start.tree=b.tree AND start.file='startcode' LEFT JOIN position pos ON pos.stream=start.stream AND pos.label=p.place AND pos.offset=(SELECT max(offset) FROM position WHERE stream=start.stream AND label=p.place) LEFT JOIN tree_label tl ON tl.tree=b.tree AND tl.label=p.place LEFT JOIN item i ON i.type=p.type;
CREATE VIEW npc AS SELECT l.*,c.class,c.hostile_to_hero,c.hero_hostile_to FROM locations l LEFT JOIN creatures c ON c.type=l.type WHERE l.opcode=1;
CREATE VIEW stashes AS SELECT *,CASE WHEN type=5200 THEN 'hero chest' ELSE 'category 4 container' END AS container_kind FROM locations WHERE opcode=8 AND (category=4 OR type=5200);
CREATE VIEW loot AS
SELECT b.tree,b.file,l.*,p.vector,p.name procedure_name,i.name item_name
FROM loot_operand l JOIN binding b ON b.stream=l.stream
LEFT JOIN procedure p ON b.file='funkcode' AND p.tree=b.tree
 AND p.vector=(SELECT vector FROM procedure WHERE tree=b.tree AND length>0 AND start<=l.offset ORDER BY start DESC LIMIT 1)
 AND l.offset<p.start+p.length
LEFT JOIN item i ON l.tag=2 AND l.value=i.type;
-- Same-tree label rule (schema 24, shared from schema 25): a label declared
-- at exactly one coordinate everywhere in the tree's own streams (any file,
-- not only startcode) resolves to that coordinate. Conflicting declarations
-- (e.g. tptarget_g_01: 3791,335 vs 3793,337 in tree 2; pos_UW12_Start in
-- every tree) stay out, so consumers keep NULL rather than guess.
CREATE VIEW tree_label AS
WITH label_coords AS MATERIALIZED (
  SELECT b.tree,pos.label,count(DISTINCT pos.x||','||pos.y) coords
  FROM position pos JOIN binding b ON b.stream=pos.stream
  GROUP BY b.tree,pos.label
)
SELECT b.tree,pos.label,pos.x,pos.y
FROM position pos JOIN binding b ON b.stream=pos.stream
JOIN label_coords lc ON lc.tree=b.tree AND lc.label=pos.label AND lc.coords=1
GROUP BY b.tree,pos.label,pos.x,pos.y;

-- Teleport destinations: literal coordinates, then the tree's startcode
-- label, then the shared same-tree label rule. The verify script pins the
-- resolved and unresolved counts and the no-duplicate invariant.
CREATE VIEW portals AS
SELECT b.tree,t.campaign,t.variant,b.file,d.*,coalesce(d.x,pos.x,tl.x) dest_x,coalesce(d.y,pos.y,tl.y) dest_y,p.vector,p.name procedure_name,p.quest_id
FROM destination d JOIN binding b ON b.stream=d.stream JOIN tree t ON t.id=b.tree
LEFT JOIN binding start ON start.tree=b.tree AND start.file='startcode'
LEFT JOIN position pos ON pos.stream=start.stream AND pos.label=d.label AND pos.offset=(SELECT max(offset) FROM position WHERE stream=start.stream AND label=d.label)
LEFT JOIN tree_label tl ON tl.tree=b.tree AND tl.label=d.label
LEFT JOIN procedure p ON b.file='funkcode' AND p.tree=b.tree
 AND p.vector=(SELECT vector FROM procedure WHERE tree=b.tree AND length>0 AND start<=d.offset ORDER BY start DESC LIMIT 1)
 AND d.offset<p.start+p.length;
CREATE VIEW spawn_candidates AS
SELECT b.tree,b.file,s.*,p.vector,p.name procedure_name,z.x sector_x,z.y sector_y,z.dungeon,z.phase,
       c.class,c.internal_name,c.hostile_to_hero
FROM spawn s JOIN binding b ON b.stream=s.stream
LEFT JOIN procedure p ON b.file='funkcode' AND p.tree=b.tree
 AND p.vector=(SELECT vector FROM procedure WHERE tree=b.tree AND length>0 AND start<=s.offset ORDER BY start DESC LIMIT 1)
 AND s.offset<p.start+p.length
LEFT JOIN sector z ON z.tree=p.tree AND z.vector=p.vector
LEFT JOIN creatures c ON c.type=s.type;
CREATE VIEW enemy_spawns AS SELECT * FROM spawn_candidates WHERE hostile_to_hero=1 OR kind=310;
CREATE INDEX fillchest_by_offset ON loot_operand(stream,offset) WHERE opcode=78;
CREATE VIEW chest_loot AS
SELECT l.tree,l.file,l.offset placement_offset,l.type container_type,l.cell_x,l.cell_y,l.callback,p.vector,
       o.offset fill_offset,o.ordinal,o.tag,o.value,i.name item_name
FROM stashes l JOIN procedure p ON p.tree=l.tree AND p.name=l.callback AND p.length>0
JOIN binding b ON b.tree=p.tree AND b.file='funkcode'
JOIN loot_operand o INDEXED BY fillchest_by_offset ON o.stream=b.stream AND o.offset>=p.start AND o.offset<p.start+p.length AND o.opcode=78
LEFT JOIN item i ON o.tag=2 AND i.type=o.value;
CREATE VIEW trigger_bindings AS
SELECT b.tree,r.name,r.offset,r.a,r.b,coalesce(g.vector,p.vector) vector
FROM trigger_site r JOIN binding b ON b.stream=r.stream AND b.file='startcode'
LEFT JOIN registration g ON g.stream=b.stream AND g.name=r.name
LEFT JOIN procedure p ON g.vector IS NULL AND p.tree=b.tree AND p.name='OMO-1'||r.name;
CREATE VIEW portal_links AS
WITH candidates AS MATERIALIZED (SELECT * FROM trigger_bindings WHERE vector IS NOT NULL)
SELECT p.tree,p.file,p.offset,p.vector,p.quest_id,p.procedure_name,r.name trigger_name,
       r.offset trigger_offset,r.a endpoint_a,r.b endpoint_b,p.label,p.dest_x,p.dest_y,p.layer,p.facing
FROM portals p JOIN candidates r ON r.tree=p.tree AND r.vector=p.vector WHERE p.opcode=46;
CREATE VIEW item_model AS SELECT i.type,i.internal_name,i.skin,m.ordinal,m.root_ok FROM item i LEFT JOIN models m
 ON m.ordinal=(SELECT min(ordinal) FROM asset WHERE kind=64 AND name=i.internal_name COLLATE NOCASE) WHERE i.internal_name LIKE '%.grn';
CREATE VIEW witness_items AS SELECT f.run_id,f.frame,o.*,i.name,i.internal_name FROM observation o JOIN witness_frame f USING(source) LEFT JOIN item i USING(type) WHERE family='item';

-- Direct authored references. A row is neither an action transition nor a
-- guarantee that the current state selects it. Zero is absence, never idle.
CREATE VIEW model_animation AS
SELECT r.model,m.name model_name,r.motion,r.animation,a.name animation_name,
       m.source model_source,m.slot model_slot,r.offset reference_offset,
       a.source animation_source,a.slot animation_slot,a.root_ok
FROM motion_reference r JOIN models m ON m.ordinal=r.model
LEFT JOIN asset a ON a.kind=65 AND a.ordinal=r.animation;
CREATE VIEW creature_animation AS
SELECT i.type,c.class,i.name creature_name,a.*
FROM item i JOIN item_model im ON im.type=i.type
JOIN model_animation a ON a.model=im.ordinal LEFT JOIN creatures c ON c.type=i.type
WHERE i.category=3;
-- Missing slots must be distinguishable from missing evidence. The derived
-- cache can independently confirm absence; it must never supply a guessed clip.
CREATE VIEW model_motion_status AS
SELECT m.ordinal model,m.name model_name,m.source,m.slot,h.offset,h.sha256,
       coalesce(r.n,0) authored_slots,c.nonzero merged_slots,c.sha256=h.sha256 merged_matches,
       CASE WHEN c.sha256<>h.sha256 THEN 'merged override'
            WHEN r.n>0 THEN 'authored clips'
            WHEN c.sha256=h.sha256 THEN 'no motion: confirmed by merged header'
            ELSE 'no authored motion' END status
FROM models m JOIN motion_header h ON h.model=m.ordinal
LEFT JOIN (SELECT model,count(*) n FROM motion_reference GROUP BY model) r ON r.model=m.ordinal
LEFT JOIN merged_motion_check c ON c.model=m.ordinal;
CREATE VIEW npc_motion_status AS
SELECT n.tree,n.campaign,n.variant,n.file,n.offset declaration_offset,n.handle,n.type,
       m.model,m.model_name,m.authored_slots,m.merged_slots,m.merged_matches,
       coalesce(m.status,'unresolved body') status
FROM npc n LEFT JOIN item_model i ON i.type=n.type LEFT JOIN model_motion_status m ON m.model=i.ordinal;
CREATE VIEW npc_animation AS
SELECT n.tree,n.campaign,n.variant,n.file,n.offset,n.handle,n.cell_x,n.cell_y,a.*
FROM npc n JOIN creature_animation a ON a.type=n.type;
CREATE VIEW action_animation AS
SELECT a.*,r.action,r.weapon_mode,r.offset selector_offset
FROM model_animation a JOIN action_motion r ON r.motion=a.motion;
CREATE VIEW scripted_animation AS
SELECT b.tree,b.file,p.stream,p.offset,p.handle,p.other_handle,p.motion,p.parameter,n.offset declaration_offset,
       n.file declaration_file,n.type,a.model,a.animation,a.animation_name
FROM play_animation p JOIN binding b ON b.stream=p.stream
LEFT JOIN npc n ON n.tree=b.tree AND n.handle=p.handle COLLATE NOCASE
LEFT JOIN creature_animation a ON a.type=n.type AND a.motion=p.motion;
CREATE VIEW observed_animation AS
SELECT f.run_id,f.frame,s.*,a.animation,a.animation_name,a.model
FROM motion_sample s JOIN witness_frame f USING(source)
LEFT JOIN creature_animation a ON a.type=s.body AND a.motion=s.motion;

-- One canonical hero class may have several body forms.
CREATE VIEW hero AS
SELECT b.*,h.name hero_name,i.internal_name body_name,im.ordinal model
FROM hero_body b JOIN item h ON h.type=b.hero_type JOIN item i ON i.type=b.body
JOIN item_model im ON im.type=b.body;
CREATE VIEW hero_animation AS
SELECT h.hero_type,h.hero_name,h.body,o.build,o.version,o.platform,a.*
FROM hero h JOIN model_animation a USING(model)
JOIN build_source b ON b.source=a.model_source AND b.build='linux-installed' AND b.role='content'
JOIN oracle_build o USING(build);
-- Scripts use the class symbol, not the current body form or the item class mask.
CREATE VIEW hero_quest AS
SELECT h.hero_type,h.hero_name,o.build,o.version,o.platform,t.campaign,t.variant,n.symbol,
       q.tree,q.id quest_id,q.title,q.slot,q.offset,b.source
FROM (SELECT DISTINCT hero_type,hero_name FROM hero) h
JOIN name_entry n ON n.type=h.hero_type
JOIN tree t ON t.variant=lower(n.symbol)
JOIN quest q ON q.tree=t.id
JOIN binding b ON b.tree=t.id AND b.file='vectoren'
JOIN build_source s ON s.source=b.source AND s.build='linux-installed' AND s.role='content'
JOIN oracle_build o ON o.build=s.build;
CREATE VIEW item_hero AS
SELECT g.type,e.name item_name,e.category,e.attachment_slot,e.required_level,e.mode,
       h.hero_type,h.hero_name,h.body,h.body_name,g.class_allowed,g.reason,r.class_mask,r.flags,r.offset flags_offset
FROM class_gate g JOIN hero h ON h.body=g.body JOIN equipment e ON e.type=g.type
JOIN item_restriction r ON r.type=g.type;
CREATE VIEW exclusive_equipment AS
SELECT type,item_name,category,attachment_slot,hero_type,hero_name,required_level
FROM item_hero WHERE class_allowed=1 AND type IN (
  SELECT g.type FROM class_gate g JOIN hero_body b USING(body) GROUP BY g.type
  HAVING count(DISTINCT CASE WHEN class_allowed=1 THEN hero_type END)=1 AND count(class_allowed)=count(*)
) GROUP BY type,item_name,category,attachment_slot,hero_type,hero_name,required_level;
CREATE VIEW observed_equipment AS
SELECT f.run_id,f.frame,s.*,i.name item_name,h.hero_name,g.class_allowed descriptor_allowed
FROM worn_sample s JOIN witness_frame f USING(source) JOIN hero h ON h.body=s.body
LEFT JOIN item i ON i.type=s.type LEFT JOIN class_gate g ON g.body=s.body AND g.type=s.type;
CREATE VIEW hero_spell AS
SELECT h.hero_type,h.hero_name,h.body,h.model,s.family,s.id spell_id,s.name spell_name,s.learn_mask
FROM hero h JOIN spell s ON (s.learn_mask & h.class_bit)<>0;
-- This view answers "if this body reaches the spell selector". No implicit
-- ownership for NPCs; hero learnability is an independent bit.
CREATE VIEW spell_animation AS
SELECT s.id spell_id,s.name spell_name,c.type caster_type,c.class,im.ordinal model,
       h.hero_type,h.hero_name,CASE WHEN h.body IS NOT NULL THEN (s.learn_mask & h.class_bit)<>0 END learn_mask_match,
       r.mounted,r.branch,r.motion,a.animation,a.animation_name,
       CASE WHEN r.branch='ride_rejected' THEN 'not applicable: rider rejected'
            WHEN r.branch='invalid_mounted_default' THEN 'invalid spell for mounted selector'
            WHEN r.motion IS NULL THEN 'unresolved branch'
            WHEN a.animation IS NULL AND r.branch='if_present_else_attack_selector' THEN 'requires attack selector'
            WHEN a.animation IS NULL THEN 'slot absent'
            WHEN a.root_ok=1 THEN 'authored clip' ELSE 'unresolved reference' END status
FROM creatures c JOIN item_model im ON im.type=c.type LEFT JOIN hero h ON h.body=c.type
JOIN spell_selector r ON r.body_rule=CASE WHEN c.type IN (8,140,141,146,182,183) THEN c.type ELSE 0 END
 AND r.class_rule=CASE WHEN c.type IN (8,140,141,146,182,183) OR c.class=10 THEN c.class ELSE 0 END
JOIN spell s ON s.family='spell' AND s.id=r.spell_id
LEFT JOIN model_animation a ON a.model=im.ordinal AND a.motion=r.motion;
CREATE VIEW hero_spell_animation AS
SELECT * FROM spell_animation WHERE learn_mask_match=1;
CREATE VIEW combat_art_animation AS
SELECT h.hero_type,h.hero_name,h.body,h.model,h.spell_id art_id,h.spell_name art_name,
       r.weapon_mode,r.mounted,CASE WHEN r.mounted AND h.body=8 THEN 'ride_rejected' ELSE r.branch END branch,
       CASE WHEN NOT (r.mounted AND h.body=8) THEN r.motion END motion,a.animation,a.animation_name
FROM hero_spell h JOIN art_selector r ON r.art_id=h.spell_id AND r.body_rule=0
LEFT JOIN model_animation a ON a.model=h.model AND a.motion=r.motion AND NOT (r.mounted AND h.body=8)
WHERE h.family='combat_art';

-- Reverse lookup is exact after conversion to the retail TGA key. Duplicate
-- texture names resolve last; model names resolve first. Direct IDs win.
CREATE VIEW model_texture AS
SELECT n.model,m.name model_name,n.node,n.offset node_offset,n.lookup_name,t.id texture_id,
       t.name texture_name,t.source texture_source,t.slot texture_slot,t.width,t.height,
       n.embedded_bytes,p.bucket,p.probes,p.loose_present,
       CASE WHEN p.bucket IS NULL THEN 'not replayed'
            WHEN p.texture_id IS NOT NULL THEN 'native archive hit'
            WHEN n.embedded_bytes>0 THEN 'embedded payload available'
            WHEN p.loose_present THEN 'loose file present'
            ELSE 'native miss: no installed fallback' END lookup_status
FROM texture_node n JOIN models m ON m.ordinal=n.model
LEFT JOIN texture_probe p ON p.lookup_name=n.lookup_name
LEFT JOIN texture t ON t.id=(SELECT max(id) FROM texture WHERE name=n.lookup_name);
CREATE VIEW material_texture AS
SELECT mat.model,m.name model_name,mat.material,mat.name material_name,mat.offset material_offset,
       mat.node,t.lookup_name,t.texture_id,t.texture_name
FROM material mat JOIN models m ON m.ordinal=mat.model
LEFT JOIN model_texture t ON t.model=mat.model AND t.node=mat.node;
CREATE VIEW draw_texture AS
SELECT d.model,d.group_id,d.form_mesh,d.material,m.material_name,m.node,m.lookup_name,m.texture_id,m.texture_name
FROM draw_group d LEFT JOIN material_texture m ON m.model=d.model AND m.material=d.material;
CREATE VIEW item_texture AS
SELECT im.type,i.name item_name,im.ordinal model,im.internal_name model_name,n.node,
       n.texture_id default_texture_id,n.lookup_name,
       CASE WHEN i.skin<>0 THEN 'item override' ELSE 'model default' END binding,
       CASE WHEN i.skin<>0 THEN i.skin ELSE n.texture_id END texture_id,
       CASE WHEN i.skin<>0 THEN t.name ELSE n.texture_name END texture_name,
       CASE WHEN i.skin<>0 AND t.name IS NOT NULL THEN 'direct skin'
            WHEN i.skin<>0 THEN 'unresolved direct skin' ELSE n.lookup_status END status
FROM item_model im JOIN item i ON i.type=im.type LEFT JOIN model_texture n ON n.model=im.ordinal
LEFT JOIN texture t ON t.id=i.skin WHERE i.skin<>0 OR n.node IS NOT NULL;
CREATE VIEW npc_texture AS
SELECT n.tree,n.file,n.offset,n.handle,t.* FROM npc n JOIN item_texture t ON t.type=n.type;
CREATE VIEW texture_usage AS
SELECT texture_id,texture_name,model,model_name,node,NULL type,'model default' binding
FROM model_texture WHERE texture_id IS NOT NULL
UNION ALL
SELECT texture_id,texture_name,model,model_name,node,type,binding
FROM item_texture WHERE binding='item override' AND texture_name IS NOT NULL;
CREATE VIEW armour_variant AS
SELECT origin.mesh base_type,origin.group_id,v.wearer,v.ordinal,v.mesh variant_type,
       i.internal_name model_name,i.skin
FROM (SELECT DISTINCT mesh,group_id FROM armour_switch) origin
JOIN armour_switch v ON v.group_id=origin.group_id
LEFT JOIN item i ON i.type=v.mesh;
CREATE VIEW coverage AS SELECT b.tree,t.campaign,t.variant,b.file,b.source,s.bytes,count(e.offset) AS records,coalesce(sum(e.length),0) AS framed_bytes FROM binding b JOIN source s ON s.id=b.source JOIN tree t ON t.id=b.tree LEFT JOIN event e ON e.stream=b.stream WHERE b.file IN ('startcode','funkcode','questcode','questpoolcode') GROUP BY b.tree,b.file;
