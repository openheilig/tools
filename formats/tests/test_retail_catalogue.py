import os
from pathlib import Path
import sqlite3
import struct
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import retail_catalogue as c


class CatalogueTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.executescript(c.SCHEMA)

    def test_missing_qualification_trace_is_restored_before_source_registration(self):
        import hashlib
        import subprocess
        import qualification_cold as cold
        from unittest.mock import patch

        with tempfile.TemporaryDirectory(dir=c.WORK) as directory:
            root = Path(directory)
            key = 'RE3/run-01/gameplay-trace.jsonl'
            original = root / key
            original.parent.mkdir(parents=True)
            data = b'{"fixture":true}\n'
            packed = subprocess.check_output(['zstd', '-qc'], input=data)
            archive = root / 'frames.zst'
            archive.write_bytes(packed)
            digest = hashlib.sha256(data).hexdigest()
            index = dict(schema=1, archive=str(archive), size=len(packed), files={key: dict(
                mode=0o600, mtime_ns=1700000000000000000, bytes=len(data), packed=len(packed),
                offset=0, sha256=digest, compressed_sha256=hashlib.sha256(packed).hexdigest())})
            inputs = c.Inputs(self.db, root)
            with patch.object(cold, 'REVERSE', root), patch.object(cold, 'INDEX', archive), \
                    patch.object(cold, 'load', return_value=index):
                self.assertEqual(inputs.register(original)[2], digest)
                self.assertEqual(original.read_bytes(), data)
                inputs.stable()
                inputs.close()
                self.assertFalse(original.exists())
                with self.assertRaises(ValueError):
                    inputs.register(original.with_name('font-trace.jsonl'))

    def test_exact_framing_and_bad_tail(self):
        with self.assertRaises(ValueError):
            c.events(self.db, 1, bytes.fromhex('0100080002000000ff'))
        with self.assertRaises(ValueError):
            c.events(self.db, 2, bytes.fromhex('080008000100'))

    def test_enemy_direction_and_unresolved_creature(self):
        for source,target,friendly in [(2,1,0),(1,2,1),(3,1,1),(1,3,1)]:
            self.db.execute('insert into faction values(?,?,?,?)',(source,target,friendly,0))
        for row,kind in enumerate([2,3]):
            self.db.execute('insert into creature(slot,type,class) values(?,?,?)',(row,101+row,kind))
        self.assertEqual(self.db.execute('select type,hero_hostile_to from enemies').fetchall(),[(101,0)])

    def test_scripts_preserve_duplicates_and_signed_coordinates(self):
        body=b'\x02'+struct.pack('<I',313)+b'\x04'+struct.pack('<iii',-223,19,1)
        op=struct.pack('<HH',1,len(body)+4)+body
        c.events(self.db,1,op*2)
        self.assertEqual(self.db.execute('select offset,type,x,y,layer from placement order by offset').fetchall(),
                         [(0,313,-223,19,1),(len(op),313,-223,19,1)])
        c.events(self.db,2,b'\x4e\0\x0e\0'+(b'\x02'+struct.pack('<I',631))*2)
        self.assertEqual(self.db.execute('select value from loot_operand order by ordinal').fetchall(),[(631,),(631,)])

    def test_group_parameters_do_not_invent_enemies(self):
        body=struct.pack('<BIBII',2,313,137,14,0)
        c.events(self.db,1,struct.pack('<HH',115,len(body)+4)+body)
        self.assertEqual(self.db.execute('select type from spawn').fetchall(),[(313,)])
        self.assertEqual(self.db.execute('select tag,word_a,word_b from group_parameter').fetchall(),[(137,14,0)])

    def test_spell_conditions_and_actor_overrides(self):
        selector=c.relations.cast_selector
        self.assertEqual(selector(1,3,1,False)[0],163)
        self.assertEqual(selector(1,3,1,True)[0],199)
        self.assertEqual(selector(26,3,1,False)[0],157)
        self.assertEqual(selector(26,183,9,False)[0],154)
        self.assertEqual(selector(26,140,10,True)[0],81)
        self.assertEqual(selector(13,140,12,False)[0],147)
        self.assertIsNone(selector(45,3,1,False)[0])
        self.assertEqual(c.relations.combat_control(1071,1,2,False)[0],212)
        self.assertIsNone(c.relations.combat_control(1071,1,7,False)[0])

    def test_mask_is_not_final_permission(self):
        gate=c.relations.class_gate
        self.assertEqual(gate(13,1213,32,0,6,0)[0],1)
        self.assertEqual(gate(13,1213,32,0,7,0)[0],1)
        self.assertEqual(gate(13,1213,32,0,3,0)[0],0)
        self.assertEqual(gate(5,7902,0xc0003f,7,8,0)[0],0)
        self.assertEqual(gate(21,101,4,0,3,0)[0],0)
        self.assertIsNone(gate(6,101,0,0,1,0)[0])

    def test_unmatched_material_and_texture_precedence(self):
        self.assertEqual(c.relations.texture_key(r'C:\source\some.Head.bmp'),'SOME.HEAD.TGA')
        self.db.execute("insert into asset(kind,ordinal,name) values(64,2,'Sample')")
        self.db.executemany("insert into texture(id,name) values(?,'HEAD.TGA')",[(3,),(10,)])
        self.db.executemany('insert into texture_node values(2,?,0,?,0)',[(0,'HEAD.TGA'),(1,'NOTFOUND.TGA')])
        self.db.executemany('insert into material values(2,?,0,null,?)',[(0,1),(1,0),(2,None)])
        self.assertEqual(self.db.execute('select texture_id from material_texture order by material').fetchall(),
                         [(None,),(10,),(None,)])

    def test_fallback_is_not_the_same_as_a_native_miss(self):
        self.db.execute("insert into asset(kind,ordinal,name) values(64,2,'Sample')")
        self.db.executemany('insert into texture_node values(2,?,0,?,?)',
                            [(0,'A.TGA',64),(1,'B.TGA',0),(2,'C.TGA',0),(3,'D.TGA',0)])
        self.db.executemany('insert into texture_probe values(?,1,1,null,?)',
                            [('A.TGA',0),('B.TGA',1),('C.TGA',0)])
        actual=self.db.execute('select lookup_status from model_texture order by node').fetchall()
        self.assertEqual(actual,[('embedded payload available',),('loose file present',),
                                 ('native miss: no installed fallback',),('not replayed',)])
        self.assertEqual(c.relations.texture_key('tuchrüstung.tga'),'TUCHRüSTUNG.TGA')

    def test_missing_header_is_not_static_evidence(self):
        self.db.execute("insert into asset(kind,ordinal,name) values(64,2,'Sample')")
        self.assertFalse(self.db.execute('select * from model_motion_status').fetchall())
        self.db.execute("insert into motion_header values(2,112,'header')")
        self.db.execute("insert into merged_motion_check values(2,1,112,2,'other')")
        self.assertEqual(self.db.execute('select status from model_motion_status').fetchone(),('merged override',))

    def test_existing_database_not_replaced(self):
        with tempfile.TemporaryDirectory(dir=os.environ['TMPDIR']) as d:
            out=Path(d)/'archive.sqlite'
            out.write_bytes(b'prior work')
            with self.assertRaises(FileExistsError): c.build(Path(d),out)
            self.assertEqual(out.read_bytes(),b'prior work')

    def test_script_offsets_must_fit_their_owner(self):
        b=bytearray(96)
        struct.pack_into('<I',b,0,1)
        struct.pack_into('<iii',b,68,0,5,-1)
        with self.assertRaises(ValueError): c.vectors(self.db,1,bytes(b),b'1234')

    def test_retail_joins_if_supplied(self):
        if 'CATALOGUE_DB' not in os.environ: self.skipTest('private catalogue not supplied')
        with sqlite3.connect(Path(os.environ['CATALOGUE_DB']).as_uri()+'?mode=ro',uri=True) as db:
            def rows(sql): return db.execute(sql).fetchall()
            self.assertEqual(rows('select skin,weapon_row from item where type=3999'),[(25536,2372)])
            self.assertEqual(rows("select name from spell where id=1 and family='spell'"),[('Phase Shift',)])
            self.assertEqual(rows('select count(*) from tree'),[(20,)])
            # 51,373 is both streams for eight Ancaria classes, not all StartCode.
            self.assertEqual(rows("select count(*) from npc where campaign='ancaria' and variant like 'type_npc_%'"),[(51373,)])
            self.assertEqual(rows("select count(*) from npc where file='startcode' and cell_x is null"),[(0,)])
            self.assertEqual(rows("select count(*) from spawn where type not in (select type from creature)"),[(0,)])
            self.assertEqual(rows('select count(distinct hero_type) from template_item'),[(8,)])
            self.assertEqual(rows('select count(*) from coverage where bytes!=framed_bytes'),[(0,)])
            self.assertEqual(rows("select name from item where type in (1200,7994) order by type"),[('Metal Kite Shield',),('Kite Shield of Protection',)])
            self.assertEqual(rows("select count(*) from inventory_definition where type=3999 and name='Cab'"),[(1,)])
            self.assertEqual(rows('select count(*) from equipment where category=4'),[(0,)])
            self.assertEqual(rows('select count(*) from equipment_pool'),[(906,)])
            self.assertEqual(rows('select count(*) from armour_switch'),[(506,)])
            self.assertEqual(rows('select count(*) from item_set where name is not null'),[(65,)])
            self.assertEqual(rows('select count(*) from creature'),[(474,)])
            self.assertEqual(rows('select count(*) from motion_mark'),[(3423,)])
            self.assertEqual(rows('select count(*) from quest_hook where vector>0 and procedure_name is null'),[(0,)])
            self.assertEqual(rows('select count(*) from witness_frame'),[(10,)])
            self.assertEqual(rows('select count(*) from models where root_ok'),[(1572,)])
            self.assertEqual(rows('select count(*) from animations where root_ok and mark_slot is not null'),[(3421,)])
            self.assertEqual(rows('select count(*) from enemies'),[(270,)])
            self.assertEqual(rows('select count(*) from world_object where id<>slot'),[(0,)])
            self.assertEqual(rows('select count(*) from chest_loot'),[(39426,)])
            self.assertEqual(rows('select count(*) from portal_links'),[(7348,)])
            self.assertEqual(rows("select count(*) from quest_hook where role='Trigger' and procedure_name='QIS_Trigger'||quest_id"),rows('select count(*) from quest'))
            self.assertEqual(rows("select distinct type from npc where class is null"),[(707,)])
            self.assertEqual(rows("select count(*) from event_sites where tree=8 and procedure_name='QIS_OnEnter1' and opcode=1"),[(1,)])
            self.assertTrue(rows('select 1 from chest_loot where tag=2 and value=5634 limit 1'))
            self.assertTrue(rows("select 1 from portal_links where trigger_name='tp_HQ_MINE_01_HE_rein' and dest_x=761 and dest_y=3852 limit 1"))
            self.assertEqual(rows("select count(*) from item_model where ordinal is null or not root_ok"),[(0,)])
            self.assertEqual(rows("select count(*) from spawn_candidates where tree=8 and sector_x is null and dungeon is null"),[(0,)])
            self.assertEqual(rows("select animation,animation_slot,animation_name from model_animation where model=661 and motion=2"),
                             [(1467,3039,'SERA_IDLE_BH.GRN')])
            self.assertEqual(rows('select node from material_texture where model=589 order by material'),[(1,),(5,),(0,),(2,),(3,),(4,)])
            self.assertEqual(rows("select distinct texture_id,texture_name from item_texture where type=3999"),[(25536,'CAB.TGA')])
            self.assertEqual(rows('select distinct texture_id from model_texture where model=722'),[(7986,)])
            self.assertEqual(rows('select hero_type from exclusive_equipment where type=1212'),[(4,)])
            self.assertEqual(rows('select hero_type from exclusive_equipment where type=1213'),[(6,)])
            self.assertFalse(rows('select hero_type from exclusive_equipment where type=1200'))
            self.assertEqual(rows('select motion,animation from hero_spell_animation where spell_id=26 and caster_type=3 and mounted=0'),[(157,1362)])
            self.assertEqual(rows('select motion,animation from hero_spell_animation where spell_id=18 and caster_type=1 and mounted=0'),[(163,1437)])
            self.assertEqual(rows("select count(*) from hero_spell_animation where mounted=0 and status='authored clip'"),[(48,)])
            self.assertEqual(rows("select count(*) from model_animation where root_ok=1"),[(5110,)])
            self.assertEqual(rows('select distinct model from texture_usage where texture_id=25536 and type=3999'),[(1573,)])
            self.assertEqual(rows('select type,model,texture_id from item_texture where type in (1200,1201) order by type'),
                             [(1200,1365,8391),(1201,1365,8392)])
            self.assertEqual(rows("select type,lookup_name,texture_id,status from item_texture where texture_name is null"),
                             [(5622,'RUNENSTEIN_002.TGA',None,'native miss: no installed fallback')])
            self.assertEqual(rows('select bucket,probes,embedded_bytes,loose_present from model_texture where model=1357'),[(17529,1,0,0)])
            self.assertEqual(rows("select texture_id from texture_probe where lookup_name='RUNENSTEIN02.TGA'"),[(8381,)])
            self.assertEqual(rows("select texture_id from texture_probe where lookup_name='ELV_TUCHRüSTUNG.TGA'"),[(6661,)])
            self.assertEqual(rows('select distinct type,model,authored_slots,merged_slots,merged_matches from npc_motion_status where authored_slots=0'),
                             [(6114,1051,0,0,1)])
            self.assertEqual(rows("select count(*) from npc_motion_status where type=6114 and status='no motion: confirmed by merged header'"),[(29,)])
            self.assertEqual(rows("select spell_id,motion,animation from hero_spell_animation where mounted=1 and branch='ride_rejected' order by spell_id"),
                             [(i,None,None) for i in range(55,60)])
            self.assertEqual(rows('select motion from hero_spell_animation where mounted=0 and caster_type=8 order by spell_id'),
                             [(156,),(158,),(154,),(155,),(155,)])
            self.assertFalse(rows("select 1 from combat_art_animation where body=8 and mounted and (motion is not null or animation is not null)"))
            self.assertFalse(rows("select 1 from hero_spell_animation where status='unresolved branch'"))
            self.assertEqual(rows("select distinct body from observed_animation where motion=0 and animation is not null"),[])
            self.assertEqual(rows("select count(*) from play_animation where motion is null"),[(0,)])
            self.assertEqual(rows('select motion,animation from combat_art_animation where art_id=1071 and body=1 and weapon_mode=1 and mounted=0'),[(211,1473)])
            self.assertEqual(rows('select body,type from observed_equipment where frame=2055 and slot=13'),[(1,7901)])
            self.assertEqual(rows("select animation from observed_animation where role='hero' and frame=2055"),[(1467,)])
            self.assertTrue(rows('select 1 from npc_animation where type=679 and motion=154 and animation=3184 limit 1'))
            self.assertEqual(rows('pragma integrity_check'),[('ok',)])
