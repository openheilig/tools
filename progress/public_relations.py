"""Export relations and scoped labels, never dialogue, code bodies or evidence blobs."""

import argparse
import hashlib
import sys
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

NATIVE = {
    'builds': 'SELECT build,binary_sha256,records FROM native.builds',
    'functions': """SELECT id,build,address,variant,availability,
        json_extract(data,'$.size') AS size, json_extract(data,'$.source_sha256') AS source_sha256,
        json_extract(data,'$.byte_start') AS byte_start, json_extract(data,'$.byte_length') AS byte_length,
        json_extract(data,'$.first_line') AS first_line, json_extract(data,'$.last_line') AS last_line
        FROM native.functions""",
    'edges': 'SELECT build,caller,target,variant,line FROM native.edges',
    'annotations': """SELECT build,address,
        json_extract(data,'$.observation.classification') AS classification,
        json_extract(data,'$.observation.body_available') AS body_available,
        json_extract(data,'$.observation.source_hash_verified') AS source_hash_verified
        FROM native.annotations""",
    'annotation_reason': """SELECT build,address,r.value AS reason
        FROM native.annotations a, json_each(a.data,'$.reasons') r""",
    'progress_owner': 'SELECT build,address,bytes,excluded,system,level,review FROM native.progress_owner',
    'progress_identity': 'SELECT build,address,grade FROM native.progress_identity',
    'progress_claim': 'SELECT address,study,scope,level,review FROM native.progress_claim',
    'progress_behaviour': 'SELECT id AS behaviour,system,level,review,mode FROM native.progress_behaviour',
    'progress_link': 'SELECT address,behaviour FROM native.progress_link',
    'progress_opcode': 'SELECT opcode,records FROM native.progress_opcode',
    'progress_balance': 'SELECT file_offset,global_address,consumers FROM native.progress_balance',
}

# Materialize selected columns even for views. Never copy input DDL, triggers or FTS pages.
CATALOGUE = {
    'source': 'id,bytes,sha256,stream',
    'tree': 'id,campaign',
    'binding': 'tree,file,source,stream',
    'quest': 'tree,slot,offset,id',
    'hook': 'tree,quest_slot,role,vector',
    'procedure': 'tree,vector,offset,start,length,quest_id',
    'procedure_edge': 'tree,file,offset,caller,owner_quest,opcode,callee,callee_quest',
    'script_site': 'tree,file,source,stream,offset,opcode,vector,owner_quest',
    'hero_body': 'body,hero_type,class_bit',
    'hero_animation': 'hero_type,body,model,motion,animation,model_source,model_slot,reference_offset,animation_source,animation_slot',
    'hero_quest': 'hero_type,campaign,tree,quest_id,slot,offset,source',
    'hero_skill': 'source,hero_type,slot,skill',
    'item': 'type,source,slot,inherited_from,category,base_ref',
    'set_member': 'set_id,ordinal,type',
    'modifier_item': 'modifier,ordinal,type',
    'models': 'ordinal,length,root_ok',
    'texture': 'id,width,height,kind',
    'model_texture': "model,node,texture_id,embedded_bytes,loose_present,bucket IS NOT NULL AS replayed",
    'material': 'model,material,node',
    'draw_group': 'model,group_id,form_mesh,material',
    'item_model': 'type,ordinal,skin',
    'npc': 'tree,file,offset,type,main_hand,off_hand',
    'armour_switch': 'group_id,ordinal,wearer,mesh',
    'model_animation': 'model,motion,animation',
}

VOCAB = {
    'build': 'armalion-dec01 armalion-sep01 armalion-us01 demo-usa gold228-rus linux1002 sacredserver win228eng',
    'availability': 'available_unwarned_unqualified unavailable warned truncated',
    'classification': (
        'import_thunk boundary_unresolved warning_dependency_unqualified recovered_unwarned_text '
        'missing_function_owner callable_code_missing_idb_owner truncated_function_boundary '
        'call_analysis_failed external_import'
    ),
    'reason': 'literal_none status_body_mismatch warning_comment',
    'excluded': 'runtime imports/PLT aliases',
    'system': 'unmapped world rendering ui audio saves characters movement items combat campaigns arts ai npcs mounts',
    'grade': 'excluded S0 S1a S1b',
    'review': 'reviewed inferred',
    'scope': 'branch function',
    'study': (
        'citation-review.tsv assessments-formats.json assessments-scripts.json assessments-routes.json '
        'semantics.json assessments-combat.json assessments-log.json'
    ),
    'mode': 'ordinary fixture isolated unknown',
    'campaign': 'ancaria underworld',
    'file': 'startcode funkcode questcode questpoolcode vectoren defpos',
    'role': 'OnEnter OnExit OnLose OnSetUp Trigger',
}


def project(db, name, query):
    columns = [c[0] for c in db.execute(query + ' LIMIT 0').description]
    checks = {}
    for key in columns:
        if key in VOCAB:
            checks[key] = set(VOCAB[key].split()).__contains__
        elif key == 'variant':
            checks[key] = re.compile(r'original|supplement-[0-9a-f]{12}').fullmatch
        elif key in ('sha256', 'binary_sha256', 'source_sha256'):
            checks[key] = re.compile('[0-9a-f]{64}').fullmatch
        elif key == 'behaviour':
            spec = Path(__file__).resolve().parents[2] / 'engine/docs/behaviours.json'
            checks[key] = {r['id'] for r in json.loads(spec.read_text())['records']}.__contains__
    fields = ','.join(f'"{key}" {"TEXT" if key in checks else "INTEGER"}' for key in columns)
    db.execute(f'CREATE TABLE "{name}" ({fields}) STRICT')
    db.execute(f'INSERT INTO main."{name}" ' + query)
    for key, approved in checks.items():
        for (value,) in db.execute(f'SELECT DISTINCT "{key}" FROM main."{name}" WHERE "{key}" IS NOT NULL'):
            if not approved(value):
                raise ValueError(f'Unreviewed value in {name}.{key}')


# Scope is the script tree, model, stream or build. IDs alone are not unique.
LABELS = {
    'hero': "SELECT '',hero_type,hero_name FROM catalogue.hero",
    'body': "SELECT '',body,CASE body WHEN 6 THEN 'Vampiress — Day' WHEN 7 THEN 'Vampiress — Night' ELSE hero_name END FROM catalogue.hero",
    'model': "SELECT '',ordinal,name FROM catalogue.models",
    'texture': "SELECT '',id,name FROM catalogue.texture",
    'material': 'SELECT model,material,name FROM catalogue.material',
    'lookup': 'SELECT model,node,lookup_name FROM catalogue.model_texture',
    'clip': "SELECT '',ordinal,name FROM catalogue.asset WHERE kind=65",
    'animation': 'SELECT model,animation,animation_name FROM catalogue.hero_animation',
    'skill': "SELECT '',id,name FROM catalogue.skill",
    'creature': "SELECT '',type,name FROM catalogue.creatures",
    'item': "SELECT '',type,name FROM catalogue.item",
    'equipment': "SELECT '',type,author_name FROM catalogue.equipment_descriptor",
    'quest': 'SELECT tree,id,title FROM catalogue.quest',
    'procedure': "SELECT tree,vector,name FROM catalogue.procedure WHERE name NOT LIKE 'ToDo:%'",
    'location': 'SELECT stream,offset,label FROM catalogue.destination',
    'function': """SELECT build,address,best_name FROM native.progress_identity
                   WHERE grade='S1b' AND best_name NOT LIKE 'sub_%'""",
    'purpose': """SELECT 'linux1002',address,scope || ': ' || json_extract(record,'$.title')
                  FROM native.progress_claim""",
    # Keep evidence for otherwise anonymous records separate from display names.
    'internal': """SELECT '',type,internal_name FROM catalogue.item
                   WHERE category<>0 AND lower(trim(internal_name)) NOT IN ('dummy','dummy.grn')""",
    'type_key': """SELECT '',i.type,CASE WHEN i.category=0 THEN 'Inactive: ' ELSE '' END || n.symbol
                   FROM catalogue.item i JOIN catalogue.name_entry n USING(type)
                   WHERE n.symbol GLOB 'TYPE_*' AND (i.category<>0 OR
                       i.type IN (SELECT type FROM catalogue.equipment_descriptor))""",
    'sprite_ref': """SELECT '',type,min(name) FROM catalogue.object_sprite
                     WHERE internal_name='DUMMY' GROUP BY type HAVING count(DISTINCT name)=1""",
    'quest_hook': """SELECT tree,quest_id,procedure_name FROM catalogue.quest_hook
                     WHERE trim(title)='' AND role='OnEnter' AND vector>0
                       AND procedure_name='QIS_OnEnter'||quest_id""",
    'spawn_slot': """SELECT d.tree,d.vector,'Region '||d.region||' · spawn slot '||d.ordinal
                     FROM catalogue.dynamic_vector d JOIN catalogue.procedure p USING(tree,vector)
                     WHERE d.pool='spawn' AND d.vector>0 AND p.name LIKE 'ToDo:%'""",
    'portal_source': """SELECT stream,offset,min(procedure_name) FROM catalogue.portals
                        WHERE label IS NULL GROUP BY stream,offset
                        HAVING count(DISTINCT procedure_name)=1""",
    # A same-tree XY match is a lead, not a destination name or a layer match.
    'position_match': """SELECT d.stream,d.offset,min(p.label) FROM catalogue.destination d
                         JOIN catalogue.binding b ON b.stream=d.stream
                         JOIN catalogue.binding c ON c.tree=b.tree
                         JOIN catalogue.position p ON p.stream=c.stream AND p.x=d.x AND p.y=d.y
                         WHERE d.label IS NULL GROUP BY d.stream,d.offset
                         HAVING count(DISTINCT p.label)=1""",
    'vtable_slot': """SELECT build,address,best_name FROM native.functions
                      WHERE variant='original' AND
                      (best_name GLOB '*::vf[0-9]*' OR best_name GLOB '*__vf[0-9]*')""",
}


def add_labels(db):
    db.execute(
        'CREATE TABLE labels(kind TEXT,scope TEXT,id INTEGER,label TEXT, PRIMARY KEY(kind,scope,id,label)) STRICT, WITHOUT ROWID'
    )

    def rows():
        for kind, query in LABELS.items():
            for scope, key, label in db.execute(query):
                if not label or not label.strip() or len(label) > 160:
                    continue
                if not label.isprintable() or re.search(r'[/\\@<>]', label):
                    continue
                yield kind, scope, key, label.strip()

    db.executemany('INSERT INTO labels VALUES(?,?,?,?) ON CONFLICT DO NOTHING', rows())


def add_placements(db, resources):
    # Only the reviewed English name pool, never arbitrary strings from a replacement file.
    with resources.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != '6f8ea02d0e73a73c24739ab634b76d29ba77d628fdec4fb1e29ccbc50c619c5a':
            raise ValueError('Expected the matching English global.res')
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'formats'))
    try:
        import globalres
    finally:
        sys.path.pop(0)
    _, pool = globalres.load(resources)
    db.execute('''CREATE TABLE placement_name(tree INTEGER,file TEXT,offset INTEGER,
        resource INTEGER,label TEXT NOT NULL, PRIMARY KEY(tree,file,offset)) STRICT, WITHOUT ROWID''')
    names = {}
    for tree, file, offset, handle in db.execute(
        "SELECT tree,file,offset,substr(handle,5) FROM catalogue.npc WHERE handle LIKE 'res:%'"
    ):
        resource = globalres.name_hash(handle)
        name = pool.get(resource)
        if not name or not name.isprintable() or len(name) > 64 or re.search(r'[/\\\\@<>]', name):
            raise ValueError('Unreviewed placement label')
        names[resource] = name
        db.execute('INSERT INTO placement_name VALUES(?,?,?,?,?)', (tree, file, offset, resource, name))
    inventory = ''.join(f'{key}|{value.encode().hex().upper()}\n' for key, value in sorted(names.items()))
    if hashlib.sha256(inventory.encode()).hexdigest() != 'd12205fd55996d67649834bf27b14a365cdb110238be9c88071c05c2cf6d8733':
        raise ValueError('Review the changed NPC name pool')
    db.execute("""INSERT INTO labels SELECT DISTINCT 'placement','',type,label
                  FROM npc JOIN placement_name USING(tree,file,offset)""")


def export(native, catalogue, output, resources=None):
    if output.exists():
        raise FileExistsError(output)
    # Publish only a complete file. A hard link also refuses a concurrent creator.
    with TemporaryDirectory(dir=output.parent) as stage:
        candidate = Path(stage) / 'relations.sqlite'
        with closing(sqlite3.connect(candidate, uri=True)) as db, db:
            db.execute('PRAGMA trusted_schema=OFF')
            for alias, path in [('native', native), ('catalogue', catalogue)]:
                db.execute(f'ATTACH DATABASE ? AS {alias}', (path.resolve().as_uri() + '?mode=ro',))
            for name, query in NATIVE.items():
                project(db, name, query)
            for name, columns in CATALOGUE.items():
                project(db, name, f'SELECT {columns} FROM catalogue."{name}"')
            db.execute('CREATE UNIQUE INDEX owner ON functions(build,address,variant)')
            db.execute('CREATE INDEX callers ON edges(build,target)')
            db.execute('CREATE INDEX callees ON edges(build,caller,variant)')
            db.execute('CREATE INDEX sites ON script_site(tree,file,offset)')
            db.execute('CREATE INDEX calls ON procedure_edge(tree,caller)')
            db.execute('CREATE INDEX vectors ON procedure(tree,vector)')
            add_labels(db)
            project(db, 'npc_usage', 'SELECT type,tree,count(*) AS instances FROM catalogue.npc GROUP BY type,tree')
            for name, keys in [('models', 'ordinal'), ('texture', 'id'), ('model_texture', 'model,node'),
                               ('material', 'model,material'), ('draw_group', 'model,material'),
                               ('item_model', 'ordinal'), ('model_animation', 'model'), ('npc_usage', 'type')]:
                db.execute(f'CREATE INDEX by_{name} ON {name}({keys})')
            db.execute('CREATE INDEX by_texture_id ON model_texture(texture_id)')
            db.execute('CREATE INDEX by_skin ON item_model(skin)')
            project(db, 'entity', '''
                SELECT i.type,h.hero_type,c.type IS NOT NULL AS creature,c.class,
                       e.type IS NOT NULL AS equipment,coalesce(u.refs,0) AS npc_count,
                       m.ordinal AS model,m.skin
                FROM catalogue.item i
                LEFT JOIN catalogue.hero_body h ON h.body=i.type
                LEFT JOIN catalogue.creatures c ON c.type=i.type
                LEFT JOIN catalogue.equipment_descriptor e ON e.type=i.type
                LEFT JOIN main.item_model m ON m.type=i.type
                LEFT JOIN (SELECT type,sum(instances) AS refs FROM main.npc_usage GROUP BY type) u ON u.type=i.type
                WHERE h.body IS NOT NULL OR c.type IS NOT NULL OR e.type IS NOT NULL OR u.refs IS NOT NULL
                   OR m.ordinal IS NOT NULL''')
            db.execute('CREATE UNIQUE INDEX entity_type ON entity(type)')
            db.execute('CREATE INDEX entity_model ON entity(model)')
            db.execute('CREATE UNIQUE INDEX npc_site ON npc(tree,file,offset)')
            db.execute('CREATE INDEX npc_type ON npc(type,tree,file,offset)')
            db.execute('CREATE INDEX armour_mesh ON armour_switch(mesh)')
            if resources is None:
                raise ValueError('An English global.res is required')
            add_placements(db, resources)
            db.execute('PRAGMA user_version=6')
        output.hardlink_to(candidate)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('native', 'catalogue', 'output', 'resources'):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    export(args.native, args.catalogue, args.output, args.resources)
