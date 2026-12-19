"""Read-only paths through the retail catalogue. Ordinals are local to asset kind."""

# Table, lookup columns, display expression. Quest ids only identify a quest in a tree.
ENTITIES = {
    'hero': ('hero', ('hero_name',), 'hero_name'),
    'campaign': ('tree', ('campaign',), 'campaign'),
    'build': ('build_inventory', ('build',), "game||' '||coalesce(version,build)||' · '||platform"),
    'armalion': ('armalion_item', ('build', 'type'), 'model_name'),
    'source': ('source', ('id',), 'path'),
    'item': ('item', ('type',), "coalesce(nullif(name,''),internal_name)"),
    'spell': ('spell', ('id',), 'name'),
    'skill': ('skill', ('id',), 'name'),
    'model': ('models', ('ordinal',), 'name'),
    'texture': ('texture', ('id',), 'name'),
    'animation': ('animations', ('ordinal',), 'name'),
    'sound': ('sound_asset', ('sound_id',), '(SELECT stem FROM sound_symbol s WHERE s.sound_id=sound_asset.sound_id ORDER BY ordinal LIMIT 1)'),
    'quest': ('quest', ('tree', 'id'), 'title'),
}

# Each query uses the entity's lookup columns in order. Only explicit key columns
# become links; overlapping numeric ranges (especially Armalion) are not edges.
GEAR = """WITH gear AS (
    SELECT type FROM item_hero WHERE hero_name=?1 AND class_allowed=1
    UNION SELECT type FROM starting_item WHERE hero_name=?1
    UNION SELECT type FROM exclusive_equipment WHERE hero_name=?1
) """
QUEST_ITEMS = """SELECT tree,owner_quest,item_type FROM enemy_drop WHERE chance>0
                 UNION SELECT tree,owner_quest,type FROM quest_pickup"""
QUESTS = """SELECT q.tree,q.id quest_id,q.title,t.campaign,t.variant
            FROM quest q JOIN tree t ON t.id=q.tree """
ITEM_NAME = "coalesce(nullif(i.name,''),nullif(i.internal_name,''),'Item '||i.type) item_name"
CLIPS = """SELECT a.animation,a.animation_name,count(*) motion_slots,
           group_concat(a.motion,', ') motions FROM model_animation a """
CLIP_GROUP = ' GROUP BY a.animation,a.animation_name ORDER BY a.animation_name,a.animation'

HERO = {
    'Exclusive equipment': f"""SELECT e.type item_type,{ITEM_NAME},e.required_level
        FROM exclusive_equipment e JOIN item i USING(type) WHERE e.hero_name=?1 ORDER BY item_name,e.type""",
    'Starting gear': f"""SELECT s.type item_type,{ITEM_NAME},s.equip_state,s.worn_slot,s.entry
        FROM starting_item s JOIN item i USING(type) WHERE s.hero_name=?1 ORDER BY s.equip_state DESC,s.entry""",
    'Can equip': f"""SELECT DISTINCT e.type item_type,{ITEM_NAME},e.required_level
        FROM item_hero e JOIN item i USING(type) WHERE e.hero_name=?1 AND e.class_allowed=1 ORDER BY item_name,e.type""",
    'Spells & combat arts': 'SELECT DISTINCT spell_id,spell_name,family FROM hero_spell WHERE hero_name=?1 ORDER BY spell_name,spell_id',
    'Runes': """SELECT DISTINCT type item_type,rune_name,rune_descriptor spell_id,spell_name,family,status
        FROM rune_hero WHERE hero_name=?1 ORDER BY rune_name,type""",
    'Starting skills': 'SELECT skill skill_id,skill_name,rank FROM starting_skill WHERE hero_name=?1 ORDER BY skill_name,skill',
    'Observed equipment': """SELECT type item_type,item_name,count(*) observations FROM observed_equipment
        WHERE hero_name=?1 GROUP BY type,item_name ORDER BY observations DESC,type""",
    'Body models': 'SELECT model,body_name model_name,body FROM hero WHERE hero_name=?1 ORDER BY body',
    'Gear models': GEAR + """SELECT m.ordinal model,m.name model_name,count(*) items FROM gear
        JOIN item_model im USING(type) JOIN models m ON m.ordinal=im.ordinal GROUP BY m.ordinal ORDER BY m.name,m.ordinal""",
    'Textures': GEAR + """, skins AS (
        SELECT texture_id, binding FROM item_texture JOIN gear USING(type) WHERE texture_id IS NOT NULL
        UNION SELECT texture_id,'body' FROM hero JOIN model_texture USING(model) WHERE hero_name=?1 AND texture_id IS NOT NULL)
        SELECT t.id texture_id,t.name texture_name,group_concat(binding,', ') used_by,t.width,t.height
        FROM skins JOIN texture t ON t.id=skins.texture_id GROUP BY t.id ORDER BY t.name,t.id""",
    'Quests': """SELECT tree,quest_id,title,campaign,variant,source FROM hero_quest
        WHERE hero_name=?1 ORDER BY campaign,title='',title,quest_id""",
    'Animations': """SELECT animation,animation_name,count(*) motion_slots,group_concat(motion,', ') motions
        FROM hero_animation WHERE hero_name=?1 GROUP BY animation,animation_name ORDER BY animation_name,animation""",
    'Motion slots': """SELECT animation,animation_name,body,model,model_name,motion,reference_offset
        FROM hero_animation WHERE hero_name=?1 ORDER BY body,motion""",
    'Spell animations': """SELECT spell_id,spell_name,animation,animation_name,model,motion,mounted,status
        FROM hero_spell_animation WHERE hero_name=?1 ORDER BY spell_id,caster_type,mounted""",
    'Art animations': """SELECT art_id spell_id,art_name spell_name,animation,animation_name,model,motion,mounted,weapon_mode,branch
        FROM combat_art_animation WHERE hero_name=?1 ORDER BY art_id,body,mounted,weapon_mode""",
    'Starting abilities': """SELECT s.id spell_id,s.spell_name,s.known,s.learnable FROM starting_art s
        JOIN hero h ON h.body=s.hero_type WHERE h.hero_name=?1 ORDER BY s.id""",
    'Observed motions': """SELECT o.animation,o.animation_name,o.model,o.motion,o.run_id,o.frame,o.source
        FROM observed_animation o JOIN hero h ON h.body=o.body
        WHERE h.hero_name=?1 AND o.role='hero' ORDER BY o.run_id,o.frame""",
    'Gear quest rules': GEAR + f"""SELECT h.tree,h.quest_id,h.title,h.campaign,r.item_type,i.name item_name
        FROM hero_quest h JOIN ({QUEST_ITEMS}) r ON r.tree=h.tree AND r.owner_quest=h.quest_id
        JOIN gear g ON g.type=r.item_type JOIN item i ON i.type=r.item_type
        WHERE h.hero_name=?1 ORDER BY h.tree,h.quest_id,r.item_type""",
}

ITEM = {
    'Class gates': 'SELECT hero_name,body,class_allowed,reason,required_level FROM item_hero WHERE type=?1 ORDER BY body',
    'Model': 'SELECT ordinal model,internal_name model_name,root_ok FROM item_model WHERE type=?1',
    'Textures': 'SELECT texture_id,texture_name,model,node,binding,lookup_name,status FROM item_texture WHERE type=?1 ORDER BY node',
    'Quests': QUESTS + f'JOIN ({QUEST_ITEMS}) r ON r.tree=q.tree AND r.owner_quest=q.id WHERE r.item_type=?1 ORDER BY q.tree,q.id',
    'Shop candidates': 'SELECT tab,ordinal,name,weight,base_value FROM shop_candidate WHERE type=?1 ORDER BY tab,ordinal',
    'Animations': CLIPS + 'JOIN item_model im ON im.ordinal=a.model WHERE im.type=?1' + CLIP_GROUP,
    'Starting gear': 'SELECT hero_name,equip_state,worn_slot,entry FROM starting_item WHERE type=?1 ORDER BY hero_name,entry',
    'Rune ability': """SELECT CASE WHEN status='matched' THEN rune_descriptor END spell_id,spell_name,family,status
        FROM rune_spell WHERE type=?1""",
    'Armour variants': 'SELECT variant_type item_type,model_name,wearer,group_id FROM armour_variant WHERE base_type=?1 ORDER BY wearer,ordinal',
    'NPC placements': """SELECT campaign,tree,variant,handle,cell_x,cell_y,file,offset FROM npc
        WHERE type=?1 ORDER BY tree,file,offset""",
    'Source': 'SELECT source,slot,internal_name,category,flags FROM item WHERE type=?1',
}

SPELL = {
    'Heroes': 'SELECT DISTINCT hero_name,family FROM hero_spell WHERE spell_id=?1 ORDER BY hero_name',
    'Animations': """SELECT hero_name,animation,animation_name,model,motion,mounted,NULL weapon_mode,branch,status
        FROM hero_spell_animation WHERE spell_id=?1
        UNION ALL SELECT hero_name,animation,animation_name,model,motion,mounted,weapon_mode,branch,NULL
        FROM combat_art_animation WHERE art_id=?1 ORDER BY hero_name,model,mounted,weapon_mode""",
    'Runes': 'SELECT type item_type,rune_name,status FROM rune_spell WHERE rune_descriptor=?1 ORDER BY type',
    'Skills': 'SELECT skill skill_id,skill_name FROM skill_art WHERE spell_id=?1 ORDER BY skill',
    'Effects': 'SELECT effect_type item_type,rule,dispatch_line FROM spell_effect WHERE spell_id=?1 ORDER BY dispatch_line',
}

MODEL = {
    'Textures': 'SELECT texture_id,texture_name,node,lookup_name,lookup_status,embedded_bytes FROM model_texture WHERE model=?1 ORDER BY node',
    'Items using it': f"""SELECT im.type item_type,{ITEM_NAME},im.skin FROM item_model im JOIN item i USING(type)
        WHERE im.ordinal=?1 ORDER BY item_name,im.type""",
    'Animations': CLIPS + 'WHERE a.model=?1' + CLIP_GROUP,
    'Motion slots': 'SELECT motion,animation,animation_name,reference_offset FROM model_animation WHERE model=?1 ORDER BY motion',
    'Heroes': 'SELECT hero_name,body FROM hero WHERE model=?1 ORDER BY body',
    'Source': 'SELECT source,slot,offset,length,root_ok,problem FROM models WHERE ordinal=?1',
}

ANIMATION = {
    'Motion slots': """SELECT model,model_name,motion,reference_offset,model_source,model_slot
        FROM model_animation WHERE animation=?1 ORDER BY model,motion""",
    'Heroes': 'SELECT hero_name,body,model,count(*) motion_slots FROM hero_animation WHERE animation=?1 GROUP BY body ORDER BY body',
    'Actions': 'SELECT action,model,motion,weapon_mode,selector_offset FROM action_animation WHERE animation=?1 ORDER BY model,motion,action,weapon_mode',
    'Spells': 'SELECT spell_id,spell_name,hero_name,model,motion,mounted,branch FROM hero_spell_animation WHERE animation=?1 ORDER BY spell_id,model,mounted',
    'Combat arts': 'SELECT art_id spell_id,art_name spell_name,hero_name,model,motion,weapon_mode,mounted,branch FROM combat_art_animation WHERE animation=?1 ORDER BY spell_id,model,mounted,weapon_mode',
    'Markers': 'SELECT model,motion,mark_slot,foot_l,foot_r,front_l,front_r,speed,hit_slots FROM animation_marker WHERE animation=?1 ORDER BY model,motion',
    'Sound cues': 'SELECT model,motion,weapon_mode,sound_id,stem,profile,variant FROM animation_audio WHERE animation=?1 ORDER BY model,motion,weapon_mode,variant',
    'Source': 'SELECT source,slot,offset,length,root_ok,problem FROM animations WHERE ordinal=?1',
}

RELATIONS = {
    'hero': HERO, 'item': ITEM, 'spell': SPELL, 'model': MODEL, 'animation': ANIMATION,
    'texture': {
        'Model defaults': 'SELECT model,model_name,node FROM model_texture WHERE texture_id=?1 ORDER BY model,node',
        'Item bindings': f"""SELECT DISTINCT it.type item_type,{ITEM_NAME},it.model,it.binding
            FROM item_texture it JOIN item i USING(type) WHERE it.texture_id=?1 ORDER BY item_name,it.type""",
        'Source': 'SELECT source,slot,offset,width,height,kind FROM texture WHERE id=?1',
    },
    'skill': {
        'Starting heroes': 'SELECT hero_name,rank FROM starting_skill WHERE skill=?1 ORDER BY hero_name',
        'Abilities': 'SELECT s.id spell_id,a.art_name spell_name,a.spell_id target_id FROM skill_art a LEFT JOIN spell s ON s.id=a.spell_id WHERE a.skill=?1 ORDER BY a.ordinal',
        'Creatures': 'SELECT type item_type,creature_name,slot FROM creature_skill WHERE skill_id=?1 ORDER BY type,slot',
    },
    'quest': {
        'Campaign': """SELECT t.campaign,t.variant,h.hero_name,h.source FROM quest q JOIN tree t ON t.id=q.tree
            LEFT JOIN hero_quest h ON h.tree=q.tree AND h.quest_id=q.id WHERE q.tree=?1 AND q.id=?2""",
        'Drop rules': 'SELECT item_type,item_name,creature_type,creature_name,chance,operation,procedure_name,offset FROM enemy_drop WHERE tree=?1 AND owner_quest=?2 ORDER BY file,offset',
        'Pickups': 'SELECT type item_type,item_name,required_count,callback,offset FROM quest_pickup WHERE tree=?1 AND owner_quest=?2 ORDER BY file,offset',
        'Rewards': 'SELECT unit,recipient,amount,shape,procedure_name,offset FROM quest_reward WHERE tree=?1 AND owner_quest=?2 ORDER BY file,offset',
        'Related quests': """SELECT DISTINCT l.tree,q.id quest_id,q.title,l.procedure_name FROM quest_links l
            JOIN quest q ON q.tree=l.tree AND q.id=l.target_quest WHERE l.tree=?1 AND l.owner_quest=?2 AND q.id<>?2 ORDER BY q.id,l.procedure_name""",
        'Script hooks': 'SELECT role,procedure_name,vector,start,length FROM quest_hook WHERE tree=?1 AND quest_id=?2 ORDER BY role,vector',
        'Objectives': 'SELECT kind,shape,name,x,y,file,offset FROM quest_objective WHERE tree=?1 AND quest_id=?2 ORDER BY file,offset',
    },
    'campaign': {
        'Trees': 'SELECT id tree,variant FROM tree WHERE campaign=?1 ORDER BY id',
        'NPC types': 'SELECT type item_type,type_name,count(*) placed FROM npc WHERE campaign=?1 AND type IS NOT NULL GROUP BY type,type_name ORDER BY placed DESC,type',
        'Quests': QUESTS + 'WHERE t.campaign=?1 ORDER BY q.title,q.id,q.tree',
        'Builds': 'SELECT DISTINCT build FROM build_tree WHERE campaign=?1 ORDER BY build',
    },
    'build': {
        'Identity': 'SELECT game,version,platform,language,kind FROM oracle_build WHERE build=?1',
        'Coverage': 'SELECT coverage,edition,binary_path,binary_sha256 FROM build_inventory WHERE build=?1',
        'Trees': 'SELECT id tree,campaign,variant FROM build_tree WHERE build=?1 ORDER BY id',
        'Source files': 'SELECT s.id source,s.path,bs.role FROM build_source bs JOIN source s ON s.id=bs.source WHERE bs.build=?1 ORDER BY s.path,bs.role',
        'Armalion items': 'SELECT build,type,model_name,category,source,offset FROM armalion_item WHERE build=?1 ORDER BY type',
        'Windows scripts': 'SELECT campaign,variant,startcode,funkcode,vectoren FROM win_tree WHERE build=?1 ORDER BY campaign,variant',
    },
    'armalion': {
        'Definition': 'SELECT build,type,category,flags,model_name,source,offset FROM armalion_item WHERE build=?1 AND type=?2',
        'Type symbols': "SELECT symbol,source,offset FROM build_symbol WHERE build=?1 AND ident=?2 AND family='type' ORDER BY ordinal",
        'Shared definition': """SELECT b.build,b.type,b.model_name FROM armalion_item a JOIN armalion_item b USING(source,type)
            WHERE a.build=?1 AND a.type=?2 AND b.build<>a.build ORDER BY b.build""",
    },
    'sound': {
        'Animation cues': 'SELECT animation,animation_name,model,motion,weapon_mode,variant FROM animation_audio WHERE sound_id=?1 ORDER BY animation,model,motion,weapon_mode,variant',
        'Hero footsteps': 'SELECT hero_name,body,surface,cue,variant FROM hero_footstep WHERE sound_id=?1 ORDER BY body,surface,variant',
        'Symbols': 'SELECT stem,ordinal,offset FROM sound_symbol WHERE sound_id=?1 ORDER BY ordinal',
    },
    'source': {
        'Builds': 'SELECT build,role FROM build_source WHERE source=?1 ORDER BY build,role',
        'Models': 'SELECT ordinal model,name model_name,slot FROM models WHERE source=?1 ORDER BY ordinal',
        'Animations': 'SELECT ordinal animation,name animation_name,slot FROM animations WHERE source=?1 ORDER BY ordinal',
        'Textures': 'SELECT id texture_id,name texture_name,slot FROM texture WHERE source=?1 ORDER BY id',
    },
}
