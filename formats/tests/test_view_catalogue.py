import os
import sys
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import view_catalogue as viewer


class Links(HTMLParser):
    def __init__(self, content):
        super().__init__()
        self.links = []
        self.feed(content)

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.links.append(dict(attrs)['href'])

    def keys(self, kind):
        for href in self.links:
            u = urlsplit(href)
            qs = parse_qs(u.query)
            if u.path == '/entity' and qs.get('kind') == [kind]:
                yield qs['key'][0]


@unittest.skipUnless(os.environ.get('CATALOGUE_DB'), 'private retail catalogue required')
class ViewerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(setattr, viewer, 'DB_PATH', viewer.DB_PATH)
        viewer.DB_PATH = os.environ['CATALOGUE_DB']

    def test_graph_links_are_real_destinations(self):
        heroes = list(Links(viewer.render_tagcloud()).keys('hero'))
        self.assertEqual(len(heroes), 8)
        self.assertEqual(len(set(heroes)), 8)
        graph = Links(viewer.render_entity('hero', 'Seraphim', 'visual'))
        paths = [urlsplit(h) for h in graph.links if h.startswith('/rel?')]
        self.assertTrue(paths)
        indices = [int(parse_qs(p.query)['i'][0]) for p in paths]
        self.assertCountEqual(indices, range(len(viewer.entity_rels('hero', 'Seraphim'))))

    def relation(self, kind, key, label, page=1):
        index = [r[0] for r in viewer.entity_rels(kind, key)].index(label)
        return viewer.render_relation(kind, key, index, page)

    def test_motion_slots_are_not_clip_ids(self):
        clips = self.relation('hero', 'Seraphim', 'Animations')
        self.assertIn('SERA_CAST_MAGIC05.GRN', clips)
        self.assertIn('1432', list(Links(clips).keys('animation')))
        slots = self.relation('animation', '1432', 'Motion slots')
        self.assertIn('661', list(Links(slots).keys('model')))
        self.assertIn('>158<', slots)
        self.assertIn('13', list(Links(viewer.render_entity('animation', '1432', 'table')).keys('spell')))

    def test_combat_art_and_rider_rejection_are_not_generic_spells(self):
        art = self.relation('spell', '1071', 'Animations')
        self.assertIn('1473', list(Links(art).keys('animation')))
        dwarf = self.relation('spell', '55', 'Animations')
        self.assertIn('rider rejected', dwarf)
        self.assertNotIn('None', list(Links(dwarf).keys('animation')))

    def test_quest_links_preserve_tree_and_pickup(self):
        quests = self.relation('hero', 'Seraphim', 'Gear quest rules')
        self.assertEqual(set(Links(quests).keys('quest')), {'8:10259', '18:10259'})
        pickup = self.relation('quest', '8:10259', 'Pickups')
        self.assertIn('4931', list(Links(pickup).keys('item')))
        self.assertIn('oc_10259', pickup)
        quest = viewer.render_entity('quest', '8:10259', 'table')
        self.assertIn('pos_CollectArea_10259', quest)
        self.assertEqual(set(Links(quest).keys('hero')), {'Seraphim'})

    def test_find_clip_across_pages_and_follow_raw_record(self):
        rels = viewer.entity_rels('hero', 'Vampiress')
        index = [r[0] for r in rels].index('Animations')
        sql, params = rels[index][1:]
        clip, name = viewer.fetch(sql + ' LIMIT 1 OFFSET 100', params)[1][0][:2]
        results = viewer.render_relation('hero', 'Vampiress', index, search=name.lower())
        self.assertIn(str(clip), list(Links(results).keys('animation')))
        raw = viewer.render_view('hero_animation', 'body=1 AND motion=158', 1)
        self.assertIn('1432', list(Links(raw).keys('animation')))
        self.assertIn('661', list(Links(raw).keys('model')))
        self.assertIn('Seraphim', list(Links(raw).keys('hero')))

    def test_class_tree_not_shared_gear_determines_quests(self):
        rows = viewer.query('SELECT hero_name,group_concat(DISTINCT tree) trees FROM hero_quest GROUP BY hero_name')
        self.assertEqual(len(rows), 8)
        trees = {r['hero_name']: set(r['trees'].split(',')) for r in rows}
        self.assertEqual(trees['Seraphim'], {'8', '18'})
        self.assertEqual(trees['Vampiress'], {'9', '19'})
        self.assertEqual(set.union(*trees.values()), {str(i) for i in (*range(3, 11), *range(13, 21))})

    def test_both_vampiress_bodies_keep_their_own_slots(self):
        rows = viewer.fetch('SELECT body,count(*),count(DISTINCT animation) FROM hero_animation '
                            'WHERE hero_name=? GROUP BY body ORDER BY body', ('Vampiress',))[1]
        self.assertEqual(rows, [[6, 84, 72], [7, 54, 43]])
        abilities = self.relation('hero', 'Vampiress', 'Spells & combat arts')
        self.assertEqual(len(set(Links(abilities).keys('spell'))), 24)

    def test_second_page_and_unnamed_item_are_reachable(self):
        first = self.relation('hero', 'Seraphim', 'Exclusive equipment')
        second = self.relation('hero', 'Seraphim', 'Exclusive equipment', 2)
        self.assertTrue(any('page=2' in h for h in Links(first).links))
        a, b = (set(Links(s).keys('item')) for s in (first, second))
        self.assertTrue(a and b and a.isdisjoint(b))
        self.assertIn('Sera_black_arms.grn', viewer.render_entity('item', '3001', 'visual'))

    def test_build_scoped_armalion_types_never_link_to_sacred(self):
        rows = self.relation('build', 'armalion-de01', 'Armalion items')
        self.assertIn('armalion-de01:1', list(Links(rows).keys('armalion')))
        self.assertNotIn('1', list(Links(rows).keys('item')))
