import os
from pathlib import Path
import sqlite3
import struct
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import retail_catalogue as c


class LinkTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.executescript(c.SCHEMA)

    def test_native_hit_roll_includes_equality(self):
        scale=c.retail_history.HIT_SCALE
        chance=512*scale  # Exactly representable as binary32.
        self.assertTrue(c.retail_history.hit_passes(1513,chance))
        self.assertFalse(c.retail_history.hit_passes(1514,chance))
        self.assertFalse(c.retail_history.hit_passes(1000,1.0))
        with self.assertRaises(ValueError):c.retail_history.hit_passes(-1,chance)

    def test_unknown_save_layout_refused(self):
        for raw in (b'',bytes(1001)):
            with self.assertRaisesRegex(ValueError,'A0 hero head'):
                c.retail_history.save_head(raw)

    def test_callback_namespace_and_absent_hook(self):
        for tree in (1,2):
            c.insert(self.db,'tree',tree,'campaign',str(tree))
            c.insert(self.db,'binding',tree,'startcode',tree,tree)
            c.insert(self.db,'procedure',tree,1,88,'Dialog:offer',0,9,100+tree)
            body=struct.pack('<i64siii',7,b'offer',1,0,0)
            c.events(self.db,tree,struct.pack('<HH',40,84)+body)
        self.assertEqual(self.db.execute('select tree,quest_id from dialogue order by tree').fetchall(),[(1,101),(2,102)])
        with self.assertRaises(ValueError):c.events(self.db,3,struct.pack('<HH',40,5)+b'x')

    def test_pre_gold_resource_count_must_match_index(self):
        import tempfile
        with tempfile.TemporaryDirectory(dir=c.WORK) as directory:
            path=Path(directory)/'global.res'
            path.write_bytes(struct.pack('<5IH',1,49,16,0,2,65))
            self.assertEqual(c.globalres.load(path),(['A'],{49:'A'}))
            path.write_bytes(struct.pack('<5IH',2,49,16,0,2,65))
            with self.assertRaises(ValueError):c.globalres.load(path)

    def test_audio_extent_keeps_partial_frame_out_of_duration(self):
        frame=b'\xff\xfb\x90\x00'+bytes(413)
        self.assertEqual(c.retail_evidence.audio_extent(bytes(417)+frame+frame[:20],'MPEG sync'),
                         ('MPEG frames',44100,2,1152,417,20))
        with self.assertRaises(ValueError):c.retail_evidence.audio_extent(frame[:20],'MPEG sync')
        tag=b'ID3\x03\x00\x00\x00\x00\x01\x00'+bytes(128)
        self.assertEqual(c.retail_evidence.audio_extent(tag+frame,'ID3'),('MPEG frames',44100,2,1152,138,0))
        with self.assertRaises(ValueError):c.retail_evidence.audio_extent(tag[:-1]+frame,'ID3')
        with self.assertRaises(ValueError):c.retail_evidence.audio_extent(b'OggS'+bytes(60),'Ogg')

    def test_audio_uses_eight_byte_guard_and_exact_name(self):
        c.insert(self.db,'tree',1,'a','b')
        c.insert(self.db,'binding',1,'funkcode',1,1)
        c.insert(self.db,'sound_symbol',1,68,31,'A_B')
        c.insert(self.db,'sound_symbol',2,136,32,'SOUND_FXX')
        for offset,name in enumerate(('a_b','sound_fx_A_B','AB','SOUND_FXX')):
            c.links.instruction(self.db,1,offset,104,b'',[name],(1,),True)
        self.assertEqual(self.db.execute('select sound_id,lookup_result from script_audio order by offset').fetchall(),
                         [(31,31),(31,31),(None,0),(None,0)])

    def test_cost_not_reward_and_implicit_quest(self):
        c.insert(self.db,'tree',1,'a','b')
        c.insert(self.db,'binding',1,'funkcode',1,1)
        c.insert(self.db,'procedure',1,1,88,'Exit',0,13,44)
        c.events(self.db,1,struct.pack('<HHBiHH',18,9,11,-2000,15,4))
        self.assertEqual(self.db.execute('select amount from quest_reward').fetchall(),[(-2000,)])
        self.assertEqual(self.db.execute('select owner_quest,target_quest from quest_transition').fetchall(),[(44,44)])

    def test_negative_cell_never_wraps_to_zero(self):
        self.db.execute('insert into world_sector(id,x,y,region) values(1,0,0,2)')
        self.db.execute("insert into tree values(1,'ancaria','example')")
        self.db.execute("insert into binding values(1,'startcode',1,1)")
        self.db.executemany('insert into placement(stream,offset,opcode,type,x,y) values(1,?,1,313,?,4)',[(0,-1),(8,0)])
        self.assertEqual(self.db.execute('select sector_id from npc_geography order by offset').fetchall(),[(None,),(1,)])

    def test_truncated_sector_refused(self):
        import zlib
        with self.assertRaises(ValueError):c.links.inflate_sector(zlib.compress(bytes(131104))[:-1],131104)
        with self.assertRaises(ValueError):c.links.inflate_sector(zlib.compress(bytes(131105)),131104)


@unittest.skipUnless(os.environ.get('CATALOGUE_DB'),'private retail catalogue required')
class RetailTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(Path(os.environ['CATALOGUE_DB']).as_uri()+'?mode=ro',uri=True)
        self.addCleanup(self.db.close)

    def rows(self,sql):return self.db.execute(sql).fetchall()

    def test_plus_bank_locales_and_speech(self):
        self.assertEqual(self.rows("select language,count(*) from audio_clip where build='plus-internacional-2023' group by language order by language"),
            [('de',5301),('default',5181),('it',5193),('sp',5193),('us',5181)])
        self.assertEqual(self.rows("select tracks,symbols from audio_coverage where build='plus-internacional-2023'"),[(154,5458)])
        self.assertEqual(self.rows("select count(distinct language) from subtitle where build='plus-internacional-2023'"),[(11,)])
        self.assertEqual(self.rows("select count(*) from plus_audio_asset where symbol is null"),[(130,)])
        self.assertEqual(self.rows("select count(*) from plus_gold_audio_control where slot=gold_slot"),[(96,)])
        self.assertEqual(self.rows("""select sound_id from plus_audio_symbol s where not exists(
            select 1 from audio_clip c where c.build='plus-internacional-2023' and c.slot=s.sound_id)
            and not exists(select 1 from audio_track t where t.build='plus-internacional-2023'
            and t.stem=substr(s.symbol,10))"""),[(0,)])
        self.assertTrue(self.rows("select 1 from speech_localization where build='plus-internacional-2023' and locale='us' and clip_sha256 is not null and text_sha256 is not null limit 1"))
        self.assertEqual(self.rows("""select cue,count(distinct source) from recording_timing where strong_match
            group by cue order by min(recording_ms)"""),[('menu_addon',2),('19028',2),('18350',2)])

    def test_standalone_sound_text_is_build_local(self):
        self.assertEqual(self.rows("""select build,language,bytes from sound_wording where slot=18350 order by build"""),
                         [('gold228-rus','ru',86),('linux-installed','us',104),('win228eng','us',104)])
        self.assertEqual(self.rows("""select count(distinct build),count(distinct resource_sha256),count(distinct sha256)
            from patch_wording where text_key='SCSERA_AUDIO_3_2_1' and bytes=104"""),[(13,12,1)])
        self.assertEqual(self.rows("select count(*) from patch_wording where build='demo-usa'"),[(37,)])
        self.assertEqual(self.rows("select count(*) from speech_cue where build='linux-installed' and sound_id=18350"),[(0,)])

    def test_item_book_text_resolves_global_res_slots(self):
        self.assertEqual(self.rows("select count(*) from item_book_text"),[(104,)])
        self.assertEqual(self.rows("select count(*) from book_text"),[(107,)])
        self.assertEqual(self.rows("""select count(*) from item_book_text where title_text is null
            or body_text is null or title_text='' or body_text=''"""),[(0,)])
        self.assertEqual(self.rows("select title_key,body_key from item_book_text where type=6000"),[(9300,9301)])
        self.assertEqual(self.rows("""select title_text like 'Prutuk warned%',body_text like 'The cult of Black Demon%'
            from item_book_text where type=6000"""),[(1,1)])

    def test_hit_returns_own_the_threshold_and_damage_stage(self):
        self.assertEqual(self.rows("""select roll_site,count(*),sum(passes),count(prehit_serial),sum(damage=0)
            from strike_resolution group by roll_site order by roll_site"""),
            [(0x81fc5f8,28,21,21,7),(0x81fc710,183,82,82,101)])
        self.assertEqual(self.rows("""select count(*) from strike_resolution
            where roll_serial<>curve_return+1 or passes<>(damage>0) or passes<>(prehit_serial is not null)
            or (prehit_serial is not null and (prehit_serial<=roll_serial or prehit_serial>=end_serial or
            prehit_hp<>hp_before or prehit_scalar<>damage))"""),[(0,)])
        self.assertEqual(self.rows("""select attacker,target,damage,passes from strike_resolution
            where run='consolidated-load-08' and frame=926"""),[(701,1,12,1)])

    def test_lethal_damage_reward_and_drop_are_distinct(self):
        self.assertEqual(self.rows("""select count(*),count(amount),sum(amount),count(generator_call),
            sum(returned_ref=0),count(item_type) from death_outcome"""),[(10,9,380,9,6,3)])
        self.assertEqual(self.rows("""select target,target_type,victim_level,recipient_level,exp_a,exp_b,estimate,xp_before,
            xp_after,amount,returned_ref,item_type from death_outcome where run='consolidated-gameplay-08' order by frame"""),
            [(705,313,2,1,20,15,50,0,50,50,1518,5172),(703,313,1,1,20,15,35,50,85,35,0,None)])
        self.assertEqual(self.rows("""select target,attacker,estimate,amount,returned_ref from death_outcome
            where run='consolidated-gameplay-04' and frame=8205"""),[(1,705,None,None,None)])
        self.assertEqual(self.rows("""select returned_ref,item_type,min(frame),sum(ground),sum(carried)
            from death_loot_sample group by returned_ref,item_type"""),[(1518,5172,6520,14,0)])

    def test_recovered_wording_and_orphan_voices(self):
        self.assertEqual(self.rows("""select count(*),count(distinct lookup_key),sum(subtitle_retained=0)
            from recovered_wording"""),[(241,33,94)])
        self.assertEqual(self.rows("""select count(*),count(distinct text_key),count(distinct sound_id)
            from patch_sound_text_bank"""),[(45916,4346,4346)])
        self.assertEqual(self.rows("""select count(*),count(distinct sound_id),count(clip_sha256),
            sum(linux_sound_id is null),count(distinct linux_stem_candidate) from plus_orphan_voice"""),
            [(129,21,128,0,21)])
        self.assertEqual(self.rows("""select count(*) from plus_orphan_voice where sound_id=11360
            and clip_sha256 is null"""),[(1,)])
        self.assertEqual(self.rows("""select count(*) from script_audio a where a.lookup_result=0
            and a.sound_id is null and a.shape='candidate' and not exists(
            select 1 from recovered_wording r where r.lookup_key=a.lookup_key
            and r.offset=a.offset and r.tree=a.tree and r.file=a.file)"""),
            [(3471-241,)])

    def test_starting_item_resolves_hero_and_item(self):
        self.assertEqual(self.rows("""select count(*),count(distinct hero_type),sum(equip_state='worn'),
            sum(equip_state='inventory'),sum(item_name is null),sum(hero_name is null) from starting_item"""),
            [(46,8,9,37,1,0)])
        self.assertEqual(self.rows("""select hero_name,internal_name,worn_slot from starting_item
            where item_name is null"""),[('Dwarf','dwarf_goggles.grn',None)])
        self.assertEqual(self.rows("""select item_name,worn_slot from starting_item
            where hero_name='Vampiress' and equip_state='worn' order by worn_slot"""),
            [('Round Shield',12),('Shortsword',13)])
        self.assertEqual(self.rows("""select count(*) from (select 1 from starting_item s
            group by s.source,s.entry having count(*)>1)"""),[(0,)])

    def test_voice_bank_competitor_controls(self):
        self.assertEqual(self.rows("""select build,count(*),sum(same_lag_as_linux),sum(strong_match)
            from voice_bank_control group by build order by build"""),
            [('gold228-rus',4,0,0),('linux-installed',4,4,3),('win228eng',4,4,3)])
        self.assertEqual(self.rows("""select max(score)<0.1 from voice_bank_control
            where build='gold228-rus'"""),[(1,)])

    def test_nested_damage_and_retarget_controls(self):
        self.assertEqual(self.rows("""select count(*),sum(damage=0),sum(hp_after=0),sum(hp_after<>max(0,hp_before-damage))
            from retail_strike"""),[(211,108,10,0)])
        self.assertEqual(self.rows("""select frame,attacker,target,damage,hp_before,hp_after from retail_strike
            where run='consolidated-load-08' and frame<1025 order by frame"""),
            [(884,701,1,0,70,70),(926,701,1,12,70,58),(986,701,1,13,58,45)])
        self.assertEqual(self.rows("""select actor,target,distance,radius from retarget_pair
            where run='consolidated-gameplay-08' and distance_call=114181"""),[(1,705,116,115)])
        self.assertEqual(self.rows("""select actor,actor_type,argument from trace_call
            where run='consolidated-load-08' and call_id=5612"""),[(701,308,104)])

    def test_observed_promotions_and_queued_controls(self):
        self.assertEqual(self.rows("""select linkage,count(*) from motion_commit group by linkage order by linkage"""),
                         [('deferred',1791),('inline',131),('queued',10)])
        self.assertEqual(self.rows("""select request,request_frame,frame,motion,animation_name from committed_motion
            where run='consolidated-gameplay-04' and serial in (15179,15334) order by serial"""),
            [(15178,738,738,1,'TH2M_IDLE_BH.GRN'),(15280,744,749,27,'TH2M_WALK_BH.GRN')])
        self.assertEqual(self.rows("""select request,motion from motion_commit where run='consolidated-gameplay-04'
            and serial=82816"""),[(None,84)])
        self.assertEqual(self.rows("""select observed_serial,observed_frame,motion,request from motion_commit
            join pending_witness using(run,serial) where run='consolidated-gameplay-04' and serial=82816"""),
            [(82770,6742,84,None)])
        self.assertEqual(self.rows("""select count(*) from motion_commit join pending_witness using(run,serial)
            where request is null and observed_serial<serial"""),[(8,)])

    def test_outlaw_witness_is_not_a_historical_caller(self):
        self.assertEqual(self.rows("""select actor,generation,previous_motion,motion,caller_pc,owner,callee,
            previous_animation,animation,exact_control_frames from observed_promotion where actor_type=313"""),
            [(695,168,104,1,0x82d7fb7,'motion_immediate','motion_promote','TH2M_ATTACK_DOLCH_A.GRN','TH2M_IDLE_BH.GRN',0)])
        self.assertEqual(self.rows("""select count(*),sum(active_match),sum(motion=104) from control_snapshot
            where actor=695"""),[(11,0,1)])
        self.assertEqual(self.rows("""select count(*),sum(active_match) from control_snapshot where actor=1"""),[(11,10)])
        self.assertEqual(self.rows("""select actor,previous_motion,motion,observed_frame,frame,promotion_pc
            from pending_transition where run='consolidated-gameplay-04' and serial=101702"""),
            [(705,104,1,8234,8240,None)])
        self.assertEqual(self.rows("""select ref,type,ground,carried from history_frame join history_item using(source)
            where run='outlaw-x11-first-01' and frame=6479 and ref=1515"""),[(1515,5171,1,0)])

    def test_reject_quest_uses_native_body_switch_not_name_prefix(self):
        self.assertEqual(self.rows("""select body,count(*),min(roll),max(roll) from refusal_voice
            group by body order by body"""),[(i,11,0,10) for i in range(1,8)])
        self.assertEqual(self.rows("""select body,roll,slot,text_key from refusal_voice
            where body=1 and roll in(0,10) order by roll"""),
            [(1,0,18339,'REJECTNQSERA01'),(1,10,18349,'REJECTNQSERA11')])
        self.assertEqual(self.rows("""select count(distinct slot) from refusal_voice where body in(6,7)"""),[(11,)])
        self.assertEqual(self.rows("""select count(*) from refusal_site where body=1 and roll=0"""),[(40,)])
        self.assertEqual(self.rows("""select build,count(*),sum(text_key like 'REJECTNQ%') from patch_sound_text
            where build in ('demo-usa','win-1.5','win-2.0.2.4') group by build order by build"""),
            [('demo-usa',3384,66),('win-1.5',3384,66),('win-2.0.2.4',4346,87)])

    def test_supplement_does_not_infer_caller_from_stack(self):
        self.assertEqual(self.rows("""select count(*),sum(commits),sum(paired_callers),sum(outlaw_idle),sum(outlaw_callers)
            from capture_motion_coverage"""),[(31,9072,939,2273,0)])
        self.assertEqual(self.rows("""select p.promotion_pc,c.promotion_pc,c.observations from motion_commit m
            left join promotion_caller p using(run,serial) join promotion_stack_control c using(run,frame_pointer)
            where m.run='consolidated-gameplay-04' and m.serial=101702"""),[(None,0x82d9668,36)])

    def test_injured_full_and_non_use_controls(self):
        self.assertEqual(self.rows("""select ref,type,hp_before,hp_after,result from activation_history
            where run='native-art-actions-09' order by call_id"""),
            [(19,5171,3,119,1),(20,5171,47,119,1),(21,5171,119,119,0)])
        self.assertEqual(self.rows("""select observed_frame,ref,type,ground,carried,equipped,result,hp_delta from pickup_history
            where observed_frame in (7447,7851,7981) order by observed_frame"""),
            [(7447,1551,3378,1,0,0,0,0),(7851,1551,3378,0,1,0,0,0),(7981,1551,3378,0,1,0,0,0)])
        self.assertEqual(self.rows("""select count(*) from pickup_history where equipped or created_frame<>7293
            or pickup_frame<>7846 or frame<>7980"""),[(0,)])

    def test_caller_and_queue_are_different_evidence(self):
        self.assertEqual(self.rows("""select count(*),sum(request_pc is not null),sum(promotion_pc is not null)
            from motion_lineage"""),[(1932,1922,167)])
        self.assertEqual(self.rows("""select serial,queued_frame,frame,motion,cycles,secondary_state,art_id,promotion_pc
            from motion_lineage where run='consolidated-gameplay-04' and linkage='queued' order by serial"""),
            [(80383,6303,6555,15,10000,9,1071,0x82d9668),(82816,6718,6746,84,10000,3,None,0x82d9668),
             (83565,6772,6797,15,1,3,None,0x82d9668),(101702,8210,8240,1,10000,3,None,None)])
        self.assertEqual(self.rows("""select count(*),sum(queued_serial<serial),sum(request_pc is null),
            sum(promotion_pc=0x82d9668),sum(art_id=1071) from motion_lineage where linkage='queued'"""),
            [(10,10,10,9,4)])
        self.assertEqual(self.rows("""select count(*),sum(clock is not null),sum(clock<deadline)
            from promotion_caller"""),[(167,156,0)])
        self.assertEqual(self.rows("""select count(*),sum(request_pc=0x831354a),sum(deadline is not null)
            from request_clock"""),[(158,4,148)])
        self.assertEqual(self.rows("""select count(*),count(distinct return_pc) from trace_call
            where kind='control_request'"""),[(1924,17)])
        self.assertEqual(self.rows("""select owner,callee from motion_caller_site where return_pc=0x82d9668"""),
                         [('motion_queue_tick','motion_promote')])

    def test_edition_wording_is_not_a_transcript(self):
        self.assertEqual(self.rows("""select slot,same_text,same_clip from english_voice_comparison
            where slot in (16636,18350,19806) order by slot"""),[(16636,0,1),(18350,1,1),(19806,1,0)])
        self.assertEqual(self.rows("""select count(*),sum(not same_text and same_clip),sum(same_text and not same_clip)
            from english_voice_comparison"""),[(3354,59,49)])
        self.assertEqual(self.rows("""select build,count(*),sum(same_text) from patch_voice_comparison
            where build in ('win-1.5','win-uw-gold228') group by build order by build"""),
            [('win-1.5',608,567),('win-uw-gold228',819,819)])

    def test_attack_retarget_uses_native_margin(self):
        self.assertEqual(self.rows("""select count(*),sum(within_radius),sum(in_attack_range) from attack_range"""),[(128,32,128)])
        self.assertEqual(self.rows("""select target_before,target_after,art_id,distance,radius,attack_limit
            from target_switch where run='consolidated-gameplay-08' and parent=116200"""),[(705,703,1071,116,115,160)])
        self.assertEqual(self.rows("""select count(*),sum(old_hp=0 and new_hp>0 and eligible=1) from target_switch"""),[(5,5)])
        self.assertEqual(self.rows("""select attacker,target,damage,art_id from art_strike where run='consolidated-gameplay-08'
            and frame=6286"""),[(1,705,19,1071)])

    def test_duration_is_not_playback(self):
        self.assertEqual(self.rows("""select slot,rate,channels,samples from clip_timing where build='linux-installed'
            and slot in(18350,19028) order by slot"""),[(18350,44100,1,148608),(19028,44100,1,787968)])
        self.assertEqual(self.rows("select count(*) from clip_timing where samples is null or samples<=0"),[(0,)])
        self.assertEqual(self.rows("""select count(*),sum(samples is null),sum(prefix_bytes=256 and stem='MUSIC_KING_IS_DEAD')
            from track_timing where build='plus-internacional-2023'"""),[(154,0,1)])
        self.assertEqual(self.rows("""select language,count(*) from clip_timing where overdeclared_fact>samples
            group by language order by language"""),[('it',135),('sp',264)])
        self.assertEqual(self.rows("""select samples,overdeclared_fact from clip_timing where build='plus-internacional-2023'
            and language='it' and slot=13450"""),[(157157,157268)])
        self.assertEqual(self.rows("""select language,bytes from plus_sound_wording where slot=18350 order by language"""),
                         [('de',120),('it',114),('sp',124),('us',104)])
        self.assertEqual(self.rows("""select count(*) from track_timing where build='demo-usa' and prefix_bytes=417"""),[(19,)])
        self.assertEqual(self.rows("""select count(distinct build) from clip_timing where build like 'armalion-%'
            and rate=22050 and samples>0"""),[(4,)])

    def test_music_control_keeps_silent_and_unmatched_intervals(self):
        self.assertEqual(self.rows("""select sum(samples),sum(supported),sum(supported is null),max(end_ms) filter(where supported)
            from music_timing group by source order by min(start_ms)"""),
            [(681901,28,0,11876.25),(681901,26,14,13016.25)])

    def test_fixed_lag_speech_tails(self):
        self.assertEqual(self.rows("""select cue,sum(samples),sum(score>=0.8) from speech_timing
            group by cue,source order by cue,3"""),[('18350',26959,10),('18350',26959,12),('19028',142942,45),('19028',142942,52)])
        self.assertEqual(self.rows("""select max(end_ms) from speech_timing join mix_run using(source)
            where encoding='WAV' and cue='19028' and score>=0.8"""),[(65952.375,)])
        self.assertEqual(self.rows("""select max(abs(score))<0.05 from speech_timing join mix_run using(source)
            where encoding='WAV' and cue='19028' and start_sample>=134000"""),[(1,)])
        self.assertEqual(self.rows("""select cue,recording_ms,score>0.9,control_score<0.1 from recording_timing
            join rate_control using(source,cue) where cue in ('19028','18350') order by recording_ms"""),
            [('19028',49261.875,1,1),('18350',66049.875,1,1)])

    def test_serialized_live_hp_not_cached_or_last_frame(self):
        self.assertEqual(self.rows("""select recording,saved_cache,before_hp,final_hp,initial_observed_hp,after_hp
            from restart_pair order by restart"""),[
            ('consolidated-gameplay-08',69,69,44,69,46),
            ('continuous-native-08',119,119,119,119,119),
            ('continuous-native-08',119,119,119,119,119),
            ('loot-equip-05',117,108,108,108,108),
            ('native-maintained-full-27',104,104,89,104,104),
            ('native-survival-c4-30',119,119,106,119,119)])
        self.assertEqual(self.rows("""select restart from restart_pair p join source a on a.id=p.save_source
            join source b on b.id=p.copy_source where a.sha256<>b.sha256 or a.id=b.id or before_x<>after_x
            or before_y<>after_y or before_xp<>after_xp or not hp_matches"""),[])
        self.assertEqual(self.rows("""select frame,hp from load_event where event='damage' and phase='return'
            order by serial"""),[(884,70),(926,58),(986,45)])
        self.assertEqual(self.rows("""select previous_ms,ms,hp_delta from hero_interval
            where run='native-survival-c4-30' and ms=122351"""),[(121654,122351,-13)])

    def test_actor_death_separate_from_hero_and_loot(self):
        self.assertEqual(self.rows("""select actor_previous_hp,actor_hp,primary_state,hp,xp_delta,i.ground,i.carried
            from combat_interval a join history_item i using(source) where a.run='native-genuine-c4-29'
            and a.ref=695 and a.actor_hp_delta<0 and i.ref=1141 and i.type=1733"""),[(50,0,9,2,50,1,0)])
        self.assertEqual(self.rows("""select hp,hp_cached from hero_interval where run='native-genuine-c4-29'
            and previous_hp=2 and hp=0"""),[(0,3)])

    def test_retained_combat_and_restart(self):
        self.assertEqual(self.rows('select count(*),sum(joined),sum(joined<>predicted_join) from hit_replay'),[(18,11,0)])
        self.assertEqual(self.rows('select count(*),sum(abs(result-predicted)<0.00001) from damage_replay'),[(64,64)])
        self.assertEqual(self.rows("select pursuit_ref,pursuing_hero,task_x,task_y from actor_transition where run='outlaw-wake' and ref=703 and ms=122508"),[(1,1,174506,134077)])
        self.assertEqual(self.rows("""select type,restored_type,before_slot,after_slot,same_block,serialized_ref,restored_ref
            from restart_item where recording='continuous-native-08' and ref=1535"""),[(6673,6673,1,1,1,1535,1535)]*2)
        self.assertEqual(self.rows("""select ref,serialized_ref,restored_ref,type,restored_type from restart_item
            where restart='native-maintained-restart-28' and before_slot=0"""),[(17,0,1553,4007,4007)])
        self.assertEqual(self.rows("select before_flags,after_flags from restart_quest where recording='continuous-native-08' and id=9"),[(5,5)]*2)

    def test_build_evidence(self):
        self.assertEqual(self.rows("select build,clips,tracks from audio_coverage where build in ('linux-installed','gold228-rus','win228eng') order by build"),
                         [('gold228-rus',6598,173),('linux-installed',6598,173),('win228eng',6598,173)])
        self.assertEqual(self.rows("select count(distinct build) from audio_clip where build like 'armalion-%'"),[(4,)])
        self.assertTrue(self.rows("select 1 from speech_cue where build='linux-installed' and sound_id=19031 and clip_sha256 is not null limit 1"))
        self.assertEqual(self.rows("select depth,inner_name from track_member where build='win228eng' and member like '%EASY15.mp3' order by depth"),
                         [(1,'JINGLE_FIGHT_EASY14.mp3'),(2,'JINGLE_FIGHT_EASY13.mp3')])
        self.assertTrue(self.rows("select 1 from projectile_sequence where weapon=7902 and projectile=3070 limit 1"))
        self.assertTrue(self.rows("select 1 from attack_order where art='ECS_METEOR' limit 1"))
        self.assertTrue(self.rows("select 1 from quest_flow where tree=8 and target_quest=1 and role='OnExit' limit 1"))
        self.assertTrue(self.rows("select 1 from world_state where opcode=121 and number=30000 limit 1"))
        self.assertEqual(self.rows("select count(*) from ability_compare where build='win228eng' and family='spell' and id=26 and comparison='same operands'"),[(4,)])
        self.assertTrue(self.rows("select 1 from spell_sequence where spell_id=26 and effect_type=823 limit 1"))

    def test_plus_edition_and_distribution(self):
        self.assertEqual(self.rows("select count(*),sum(official_distribution) from plus_distribution"),[(3,2)])
        self.assertEqual(self.rows("""select patch,count(*),sum(status='identical'),sum(status='absent')
            from plus_comparison group by patch order by patch"""),
            [('win-1.8.2.6_full',100,77,3),('win-1.8.2.6_retail',89,66,3)])
        self.assertEqual(self.rows("select count(*) from plus_comparison where member like 'world/%' and status='identical'"),[(5,)])
        self.assertEqual(self.rows("""select count(distinct member),count(distinct patch),count(*) from plus_ability
            where family='spell' and id=68 and official_name='Choir of Hell'"""),[(8,2,16)])
        self.assertEqual(self.rows("select count(*) from plus_ability where member='sacred.org'"),[(0,)])
        self.assertEqual(self.rows("select count(*) from plus_type where type=2461 and identical=0"),[(12,)])
        self.assertEqual(self.rows("select count(*) from plus_type where type=2461 and identical=1"),[(4,)])
        self.assertEqual(self.rows("select count(*) from win_ability where build='plus-internacional-2023'"),[(0,)])

    def test_patch_protector_identity(self):
        self.assertEqual(self.rows("""select protector_build,count(*),count(distinct client_sha256)
            from win_patch_coverage where protector='VOB ProtectCD/DVD'
            group by protector_build order by protector_build"""),
            [(1042,1,1),(1046,2,2),(1050,5,5),(1118,3,2)])
        self.assertEqual(self.rows("""select build from win_patch_coverage where protector is null"""),
                         [('win-uw-gold228',)])
        self.assertEqual(self.rows("""select distinct protector_date from win_patch_coverage
            where protector_build=1118"""),[('September 2004',)])

    def test_patch_server_is_not_client_evidence(self):
        self.assertEqual(self.rows("""select count(*),sum(client_rows),sum(server_rows>0),sum(starting_rows>0)
            from win_patch_coverage where client_state='protected'"""),[(11,0,3,6)])
        self.assertEqual(self.rows("""select build,type_count,server_rows,starting_rows from win_patch_coverage
            where build in ('win-1.5','win-1.7','win-1.8.2.6_full','win-2.0.2.4') order by build"""),
            [('win-1.5',4755,0,0),('win-1.7',4764,0,14),('win-1.8.2.6_full',4887,165,14),('win-2.0.2.4',5624,164,0)])
        self.assertEqual(self.rows("""select id,name,learn_mask,gold_slot from win_server_compare
            where build='win-1.8.2.6_retail' and id in (68,1088) order by id"""),
            [(68,'Choir of Hell',128,None),(1088,'Dig-in',64,None)])
        self.assertEqual(self.rows("""select count(*) from win_server_compare
            where build='win-uw-gold228' and comparison='same fields'"""),[(164,)])
        self.assertEqual(self.rows("""select build,hero_type,id,server_slot is not null from win_starting_ability
            where build in ('win-1.7','win-1.8.2.6_full') and hero_type=1 order by build,id"""),
            [('win-1.7',1,18,0),('win-1.7',1,1071,0),('win-1.8.2.6_full',1,18,1),('win-1.8.2.6_full',1,1071,1)])
        self.assertEqual(self.rows("""select symbol,resource_name from win_patch_rune
            where build='win-1.5' and type=5375"""),[('TYPE_SPELL_UPGRADE_TELEPORT','Phase Shift')])

    def test_source_namespaces(self):
        self.assertEqual(self.rows("select build,count(*) from build_symbol where family='type' and build like 'armalion-%' group by build order by build"),
            [('armalion-de01',260),('armalion-dec01',401),('armalion-sep01',260),('armalion-us01',260)])
        self.assertEqual(self.rows('select build,count(*) from armalion_item group by build order by build'),
            [('armalion-de01',2723),('armalion-dec01',3520),('armalion-sep01',2723),('armalion-us01',2723)])
        self.assertEqual(self.rows("select count(distinct binary_sha256) from build_inventory where game='Armalion'"),[(4,)])
        self.assertEqual(self.rows("select count(*),count(distinct binary_sha256) from build_inventory where kind in ('beta','retail patch')"),[(11,10)])
        self.assertEqual(self.rows("select count(*),count(distinct binary_sha256) from build_inventory where version='1.8.2.6'"),[(2,1)])
        self.assertEqual(self.rows("select build from oracle_build where kind='package only'"),[('linux1003',)])
        self.assertEqual(self.rows("select count(*),count(distinct build) from win_tree"),[(162,15)])
        self.assertEqual(self.rows("select count(*) from win_payload where build='win-uw-gold228' and sha256=(select binary_sha256 from build_inventory where build='win228eng')"),[(1,)])
        self.assertEqual(self.rows("select count(*) from win_ability_compare where build='gold228-rus' and comparison='same fields'"),[(164,)])
        self.assertTrue(self.rows("select type from win_label a join win_label b using(type) where a.build='gold228-rus' and b.build='win228eng' and a.name<>b.name limit 1"))
        self.assertTrue(self.rows("select 1 from win_npc where build='win-1.5' and callback is not null limit 1"))
        self.assertEqual(self.rows("select count(distinct binary_sha256) from build_inventory where build in ('linux1002','linux1002-original','linux-installed','win228eng','gold228-rus')"),[(5,)])
        self.assertEqual(self.rows("select distinct build from build_tree where build not in ('linux-installed','win228eng')"),[])
        self.assertEqual(self.rows("select count(*) from build_tree where build='linux-installed'"),[(20,)])
        self.assertEqual(self.rows("select count(*) from build_symbol where build='win228eng' and family='sound'"),[(6869,)])
        self.assertEqual(self.rows("select count(*) from source where id not in (select source from build_source)"),[(0,)])
        self.assertEqual(self.rows("select count(*) from build_resource where linux_path='install/pak/items.pak' and identical"),[(1,)])

    def test_dialogue(self):
        self.assertEqual(self.rows('select count(*),count(procedure_name) from dialogue'),[(16460,16460)])
        self.assertEqual(self.rows('select count(*),count(vector) from npc_dialogue'),[(6321,6303)])
        self.assertTrue(self.rows("select 1 from npc_dialogue where dialogue_name='dlg_torwache6002' and procedure_name='Dialog:dlg_torwache6002' limit 1"))
        self.assertTrue(self.rows('select 1 from quest_reward where amount<0 limit 1'))
        self.assertEqual(self.rows('select count(*) from quest_objective'),[(41170,)])

    def test_dialogue_lookup_does_not_borrow_other_trees(self):
        self.assertEqual(self.rows("""select tree,lookup_result,vector from npc_dialogue
            where file='funkcode' and handle='res:17457' and dialogue_name='geschlossen101'
            and tree in (8,11,18) order by tree"""),
            [(8,962,11584),(11,1,2),(18,-1,None)])
        self.assertEqual(self.rows("""select count(*),count(distinct tree),count(distinct offset) from npc_dialogue
            where lookup_result=-1 and dialogue_name='geschlossen101' and tree between 12 and 20"""),[(18,9,2)])
        self.assertEqual(self.rows("""select vector from npc_dialogue_change where tree=8
            and file='funkcode' and offset=14465"""),[(11917,)])

    def test_no_rune_fallback(self):
        self.assertEqual(self.rows("""select type,rune_descriptor,unfiltered_pool,class_pool,hero_type
            from rune_hero where status='native miss: neither table' order by type"""),
            [(5620,1011,1,0,None),(5635,68,1,0,None),(5776,1088,1,0,None)])
        self.assertEqual(self.rows('select distinct unfiltered_pool,class_pool from rune_spell where rune_descriptor=0'),[(0,0)])
        self.assertEqual(self.rows('select hero_type from rune_hero where type=5375'),[(3,)])

    def test_retail_audio_lookup(self):
        self.assertEqual(self.rows("""select opcode,count(*),count(distinct requested) from script_audio
            where lookup_result=0 and sound_id is null group by opcode order by opcode"""),[(104,3431,216),(127,40,2)])
        self.assertEqual(self.rows("""select distinct requested,lookup_result from script_audio
            where requested in ('MusicFightGiantSpider','SOUND_FX_MusicEnterKhoradnur','SFX_Loc10_SCsera')
            order by requested"""),[('MusicFightGiantSpider',0),('SFX_Loc10_SCsera',18409),('SOUND_FX_MusicEnterKhoradnur',0)])
        self.assertEqual(self.rows("select distinct sound_id,lookup_result from script_audio where shape='text buffer'"),[(16300,None)])
        self.assertEqual(self.rows("select count(*) from retail_miss"),[(3492,)])

    def test_progression(self):
        self.assertEqual(self.rows('select count(*),count(spell_name) from rune_spell'),[(140,122)])
        self.assertEqual(self.rows('select distinct type from npc_loadout where not wearable'),[(5110,)])
        self.assertEqual(self.rows('select count(*) from starting_skill where rank=1'),[(16,)])
        self.assertEqual(self.rows('select count(*) from starting_art where learnable=1'),[(19,)])
        self.assertEqual(self.rows("select width,height from inventory_appearance where type=4007"),[(2,2)])

    def test_spawn_and_loot(self):
        self.assertEqual(self.rows("select creature_type,item_type,chance from enemy_drop where campaign='underworld' and variant='type_npc_zwerg' and owner_quest=12 and item_type=1359 order by offset"),[(188,1359,50),(245,1359,50),(188,1359,0),(245,1359,0)])
        self.assertEqual(self.rows('select tab,sum(weight) from shop_category group by tab order by tab'),[(0,100),(1,595),(2,510)])
        self.assertEqual(self.rows('select count(*) from spawn_level where tree=8 and difficulty=1'),[(11498,)])
        self.assertEqual(self.rows('select min_level,max_level from spawn_level where tree=8 and sector_x=50 and sector_y=39 and difficulty=1 limit 1'),[(1,54)])

    def test_media(self):
        self.assertEqual(self.rows('select count(*) from sound_asset'),[(6598,)])
        self.assertEqual(self.rows('select count(*) from sound_asset a where not exists(select 1 from sound_symbol s where s.sound_id=a.sound_id)'),[(0,)])
        self.assertEqual(self.rows('select count(*) from sound_variant where profile=500 and slot=1'),[(8,)])
        self.assertEqual(self.rows('select distinct type,profile from creature_sound where type in (308,313,679) order by type'),[(308,2024),(313,2023),(679,2055)])
        self.assertEqual(self.rows('select distinct profile,slot from hero_footstep where body=1 and surface=32'),[(103,3)])
        self.assertEqual(self.rows('select count(*) from spell_ui'),[(492,)])
        self.assertEqual(self.rows('select id,stored_id from ui_element where id<>stored_id order by id'),
                         [(1824,1771),(1864,1866),(1865,1867),(1866,1864),(1867,1865)])
        self.assertEqual(self.rows('select distinct effect_type from spell_effect where spell_id=26'),[(823,)])
        self.assertEqual(self.rows('select distinct sound_id from effect_sound where effect_type=823 order by sound_id'),[(2024,),(2025,)])
        self.assertTrue(self.rows("select 1 from model_bone where model=661 and name='Bone_weapon_01' collate nocase"))

    def test_geography(self):
        self.assertEqual(self.rows('select count(*) from world_sector'),[(6050,)])
        self.assertEqual(self.rows('select count(*) from trigger_static'),[(1246,)])
        self.assertEqual(self.rows('select count(*),count(distinct trigger_id) from trigger_interior'),[(1870,1246)])
        self.assertEqual(self.rows('select sum(cells) from terrain_texture'),[(24780800,)])
        self.assertEqual(self.rows('select count(*) from interior where width>0 and height>0'),[(1870,)])
        self.assertEqual(self.rows('select count(*) from terrain_tile'),[(90132,)])
        self.assertEqual(self.rows('select count(*) from npc_geography'),[(99560,)])
        self.assertEqual(self.rows('select count(*) from sector_music'),[(6050,)])
        self.assertEqual(self.rows('pragma integrity_check'),[('ok',)])
