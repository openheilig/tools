import gzip
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import explorer


class ExplorerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = explorer.RESEARCH / 'progress' / explorer.ARCHIVE
        if not source.exists():
            raise unittest.SkipTest('requires sibling research snapshot')
        uri = cls.enterClassContext(explorer.database(source))
        cls.db = cls.enterClassContext(explorer.connect(uri))

    def page(self, url):
        return explorer.render(self.db, url)

    def test_snapshot_is_read_only(self):
        with self.assertRaisesRegex(sqlite3.OperationalError, 'readonly'):
            self.db.execute('DELETE FROM builds')
        with tempfile.TemporaryDirectory() as tmp:
            other = Path(tmp) / 'other.gz'
            other.write_bytes(gzip.compress(b'not the released database'))
            with self.assertRaises(ValueError), explorer.database(other):
                self.fail('accepted unrelated database')

    def test_report_and_search(self):
        page = self.page('/')
        for total in ('74,592', '174,744', '14,740'):
            self.assertIn(total, page)
        identified, named = self.db.execute(
            "SELECT count(*),sum(grade='S1b') FROM progress_identity WHERE grade IN ('S1a','S1b')"
        ).fetchone()
        self.assertIn(f'{identified:,}', page)
        self.assertIn(f'{named:,} have a documented purpose', page)
        self.assertIn('campaigns-underworld-chapter-four',
                      self.page('/function?build=linux1002&address=0x082C72BA'))
        idle = self.page('/function?build=linux1002&address=0x081A2336')
        self.assertIn('campaigns-underworld-pirate-victory', idle)
        self.assertIn('campaigns-underworld-crab-queen', idle)
        self.assertIn('080C6172', self.page('/functions?q=stair'))
        self.assertNotIn('080C6172', self.page('/functions?q=stair&build=win228eng'))
        self.assertIn('00617030', self.page('/functions?q=0x00617030'))
        self.assertNotIn('<script>', self.page('/functions?q=%3Cscript%3E'))
        with self.assertRaises(ValueError):
            self.page('/functions?page=-2')

    def test_search_recovery_and_contextual_empty_states(self):
        for section in ('quests', 'items', 'animations'):
            for value in ('0xZZ', '4294967296'):
                page = self.page(f'/{section}?q={value}')
                self.assertIn(f'value="{value}"', page)
                self.assertIn('role="alert"', page)
                self.assertNotIn('Page 1', page)
        self.assertNotIn('Page 1', self.page('/names?q=NoSuchName123456'))
        self.assertIn('No outgoing calls', self.page('/procedure?tree=20&vector=677'))
        self.assertIn('hero=6" aria-current="page"', self.page('/heroes?hero=6'))

    def test_search_scope_survives_filters_and_clear_drops_it(self):
        for url, scope, value, clear in [
            ('/materials?model=589&state=Archive', 'model', 589, '/materials'),
            ('/npcs?id=146&tree=1', 'id', 146, '/npcs'),
        ]:
            page = self.page(url)
            self.assertIn(f'name="{scope}" value="{value}"', page)
            self.assertIn(f'href="{clear}">Clear</a>', page)
            self.assertIn(' selected', page)
        self.assertIn('Prutuk', self.page('/npcs?id=146&q=Prutuk'))
        self.assertNotIn('name="id" value="146"', self.page('/npcs?id=146&q=Prutuk'))
        self.assertIn('aria-invalid="true"', self.page('/items?q=0xZZ'))

    def test_asset_scope_and_resolution(self):
        results = self.page('/models?q=GLADIATOR.GRN')
        self.assertIn('/models?id=589', results)
        self.assertIn('/models?id=1170', results)
        model = self.page('/models?id=589')
        self.assertIn('model=589&amp;id=0', model)
        self.assertIn('Motion slots', model)
        self.assertIn('GLADIATOR_BODY.TGA', self.page('/materials?model=589&id=0'))
        self.assertIn('model=589&amp;id=0', self.page('/textures?id=7205'))
        self.assertIn('Unresolved</td>', self.page('/materials?state=Unresolved'))
        self.assertNotIn('Archive</td>', self.page('/materials?state=Unresolved'))
        self.assertIn('page=2', self.page('/textures'))
        self.assertIn('/models?id=', self.page('/items?q=599'))

    def test_entity_navigation_and_overrides(self):
        for path in ('creatures', 'npcs'):
            page = self.page(f'/{path}?id=125')
            for text in ('Fading Spirit', '/models?id=1225', '/textures?id=8041', 'Skin override'):
                self.assertIn(text, page)
            self.assertIn('/textures?id=8040', page)
        self.assertIn('/npcs?id=125', self.page('/textures?id=8041'))
        self.assertNotIn('/npcs?id=125', self.page('/textures?id=8040'))
        self.assertIn('/creatures?id=125', self.page('/models?id=1225'))
        self.assertIn('/heroes?hero=2', self.page('/textures?id=7205'))
        self.assertIn('/textures?id=7205', self.page('/heroes?hero=2'))
        self.assertIn('/equipment?id=4053', self.page('/textures?id=6663'))
        self.assertIn('/textures?id=6663', self.page('/equipment?id=4053'))
        self.assertIn('879179', self.page('/npcs?id=125&tree=1'))
        self.assertIn('page=2', self.page('/npcs?id=125'))
        self.assertNotIn('/creatures?id=707', self.page('/npcs?id=707'))
        self.assertIn('Fading Spirit', self.page('/creatures?q=fading'))
        self.assertEqual(self.db.execute('SELECT sum(creature),sum(npc_count) FROM entity').fetchone(), (473, 99560))

    def test_scoped_placement_names_and_german_search(self):
        for path in ('/names?q=Prutuk', '/creatures?q=Prutuk', '/items?q=Prutuk', '/npcs?q=Prutuk'):
            self.assertIn('Prutuk', self.page(path))
        names = self.page('/npcs?id=146')
        self.assertIn('Captain of the Ice Elves', names)
        self.assertIn('Ice Elf', names)
        self.assertIn('TYPE_NPC_EISELF_CHAMP', names)
        self.assertIn('Piraten_Pferdehaendler', self.page('/names?q=Pferdeh%C3%A4ndler'))
        self.assertIn('TYPE_NPC_HOELLE', self.page('/items?q=H%C3%B6lle'))
        self.assertIn('Daemon Projection', self.page('/npcs?id=707'))
        self.assertIn('Inactive slot · 10', self.page('/items?q=10'))
        self.assertIn('Unnamed texture slot · 25535', self.page('/textures?id=25535'))
        self.assertEqual(self.db.execute(
            "SELECT offset,label FROM placement_name WHERE tree=1 AND file='funkcode' AND offset IN (257581,257959) ORDER BY offset"
        ).fetchall(), [(257581, 'Captain of the Ice Elves'), (257959, 'Ice Elf')])
        self.assertNotIn('/creatures?id=707', self.page('/npcs?id=707'))

    def test_graph_and_correspondences(self):
        evidence = json.loads((explorer.RESEARCH / 'assessments/semantics.json').read_text())
        for row in evidence['cross_build']:
            page = self.page('/function?build=linux1002&address=' + row['linux1002'])
            self.assertIn(row['role'], page)
            for key in ('win228eng', 'gold228-rus'):
                self.assertIn(row[key][2:].upper(), page)
        page = self.page('/function?build=linux1002&address=0x080c6172')
        self.assertIn(f'{134977558:08X}', page)
        self.assertIn('4269', page)
        with self.assertRaises(ValueError):
            self.page('/function?build=armalion-dec01&address=0x080c6172')

    def test_maps_preserve_scope_and_drill_down(self):
        for url, targets in [
            ('/heroes?hero=8', ('tree=20', 'tree=10', 'body=8', '189 quests')),
            ('/heroes?hero=6', ('body=6', 'body=7')),
            ('/procedure?tree=20&vector=678', ('tree=20&amp;vector=824', 'tree=20&amp;vector=677')),
            ('/items?q=4053', ('set_id=1', 'modifier=332')),
            ('/quests?tree=20&q=32', ('hero=8', 'vector=824')),
            ('/animations?body=1&q=1', ('hero=1', 'animation=1467')),
            ('/function?build=linux1002&address=0x080c6172', ('0x080B9816', '0x080C5846')),
        ]:
            with self.subTest(url=url):
                graph, rows = self.page(url).split('id="records"', 1)
                self.assertIn('<svg', graph)
                self.assertIn('<table', rows)
                for target in targets:
                    self.assertIn(target, graph)
        with self.assertRaises(ValueError):
            self.page('/heroes?hero=999')

    def test_scoped_name_search_and_numeric_fallback(self):
        for url, text in [
            ('/heroes?hero=6', 'Vampiress — Night'),
            ('/heroes?hero=6', 'Vampiress — Day'),
            ('/names?kind=skill&q=weapon', 'Weapon Lore'),
            ('/items?q=Feac%27s+Torso', 'q=4053'),
            ('/quests?tree=20&q=PIRATEN', 'Piraten! · 32'),
            ('/procedure?tree=20&vector=678', 'Piraten_Pferdehaendler'),
            ('/functions?q=cEngine__InstanceActive', 'cEngine__InstanceActive'),
            ('/animations?q=sera_idle_bh', 'SERA_IDLE_BH.GRN'),
        ]:
            with self.subTest(url=url):
                self.assertIn(text, self.page(url))
        self.assertEqual(explorer.label(self.db, 'hero', 999), '999')
        self.assertNotIn('Piraten!', explorer.label(self.db, 'quest', 32, 999))
        self.assertNotIn('<script>', self.page('/names?q=%3Cscript%3E'))

    def test_technical_labels_are_searchable_without_promoting_them(self):
        self.assertIn('Busch 1', self.page('/items?q=8192'))
        self.assertIn('Inactive: TYPE_WEAPON_163', self.page('/items?q=2163'))
        self.assertIn('Sprite: MIX2101.444', self.page('/items?q=18362'))
        self.assertEqual(explorer.item_name(self.db, 29185), 'Unresolved type · 29185')
        self.assertEqual(explorer.script_label(self.db, 'procedure', 20, 0), 'No procedure · 0')
        self.assertIn('q=599', self.page('/items?q=TYPE_NATURE_WOLF_VAMP2'))
        self.assertIn('WOLF.GRN', self.page('/items?q=599'))
        self.assertIn('Feac&#x27;s Torso', self.page('/items?q=4053'))
        self.assertIn('QIS_OnEnter15001', self.page('/quests?tree=20&q=15001'))
        self.assertIn('Region 1 · spawn slot 1', self.page('/procedure?tree=2&vector=6143'))
        self.assertIn('pos_auftrag9011', self.page('/names?kind=position_match&q=377944'))
        self.assertIn('Zwergenruinen', self.page('/names?kind=portal_source&q=21386'))
        self.assertIn('cas__animation_affector__vf00', self.page('/functions?q=animation_affector'))
        for kind, scope, key in [('quest', 20, 15001), ('procedure', 2, 6143), ('location', 30, 21386)]:
            self.assertEqual(explorer.label(self.db, kind, key, scope), str(key))

    def test_quest_chain_and_other_links(self):
        self.assertIn('vector=824', self.page('/quests?tree=20&q=32'))
        self.assertIn('vector=678', self.page('/procedure?tree=20&vector=824'))
        self.assertIn('vector=677', self.page('/procedure?tree=20&vector=678'))
        self.assertIn('set_id=1', self.page('/items?q=4053'))
        self.assertIn('q=4053', self.page('/items?set_id=1'))
        self.assertIn('animation=1467', self.page('/animations?body=1&q=1'))
        self.assertIn('49799690', self.page('/animations?animation=1467'))
