/* Private include-only, source-byte-bound i386 observer. No game-state writes,
 * native/SDK calls, RNG calls, lazy getters or explicit hook-time allocations.
 * Copied records drain at presentation, a completed game-owned return, or
 * after copying an original Load registration or committed definition-transfer
 * witness under pressure.
 * I/O may perturb wall-clock timing; no noninterference claim.
 * Event bytes are source operands, not a source/route admission certificate.
 * See native_gameplay_trace.protocol.json for exact fields, joins and controls.
 */
#include <errno.h>
#include <stddef.h>
#if !defined(__i386__)
#error "gameplay observation requires i386 cdecl"
#endif
#define GP_EVENT_CAP 512u
#define GP_DEPTH_CAP 64u
#define GP_ART_CAP 64u
#define GP_MOD_CAP 16u
#define GP_GLOW_CAP 32u
#define GP_CALLBACK_CAP 256u
#define GP_RECORD_CAP 544u
#define GP_OPERAND_CAP 12u
#define GP_OPERAND_BYTES 1024u
enum gameplay_kind {
    GP_POTION_COMMAND=0,
    GP_POTION_SELECT=1,
    GP_POTION_ACTIVATE=2,
    GP_POTION_RECEIVE=3,
    GP_CREATURE_RECEIVE=4,
    GP_ATTACK_DISPATCH=5,
    GP_CONTROL_REQUEST=6,
    GP_ART_CHARGE=7,
    GP_DAMAGE=8,
    GP_REWARD_AMOUNT=9,
    GP_XP_DELIVERY=10,
    GP_CALLBACK_NAMED=11,
    GP_CALLBACK_EXECUTE=12,
    GP_GENERATED_ITEM=13,
    GP_PICKUP=14,
    GP_EQUIP=15,
    GP_DESTROY=16,
    GP_INVENTORY_REMOVE=17,
    GP_GLOW_ADD=18,
    GP_INVENTORY_DRAW=19,
    GP_LOOKUP_RETIRE=20,
    GP_CREATURE_D0=21,
    GP_ARMOUR_D0=22,
    GP_WEAPON_D0=23,
    GP_POTION_D0=24,
    GP_LISTENER_REMOVE=25,
    GP_CREATURE_LISTENER=26,
    GP_CREATURE_CLEANUP=27,
    GP_ITEM_CLEANUP=28,
    GP_TOT1_PREDICATE=29,
    GP_TOT1_INCREMENT=30,
    GP_TOT1_INFO=31,
    GP_INVENTORY_STORE=32,
    GP_CREATE=33,
    GP_SAVE_PREFLUSH=34,
    GP_ITEM_BASE_CLEANUP=35,
    GP_CALLBACK_LOOKUP=36,
    GP_CALLBACK_REMOVE=37,
    GP_CALLBACK_RESOLVE=38,
    GP_ART_PRIMARY=39,
    GP_ART_SECONDARY=40,
    GP_TOT1_VM=41,
    GP_HEALING_CONFIG_STORE=42,
    GP_POTION_DIV_STORE=43,
    GP_CONTROL_PROMOTE_COMMITTED=44,
    GP_HIT_DAMAGE_CURVE=45,
    GP_COMBAT_QUERY=46,
    GP_HP_CACHE_TICK=47,
    GP_TOT1_VARIABLE_STORE=48,
    GP_TOT1_DEFINITION_FIND=49,
    GP_ART_READINESS=50,
    GP_ART_TARGET_ADMISSION=51,
    GP_ART_WEAPON_KIND=52,
    GP_ART_ATTACK_METADATA=53,
    GP_ART_RETARGET_ELIGIBLE=54,
    GP_ART_RETARGET_DISTANCE=55,
    GP_ART_RETARGET_RADIUS=56,
    GP_ART_RETARGET_ALIVE_RESULT=57,
    GP_POTION_LATCH_PRESS_TEST=58,
    GP_POTION_LATCH_PRESS_STORE=59,
    GP_POTION_LATCH_RELEASE_TEST=60,
    GP_POTION_LATCH_RELEASE_STORE=61,
    GP_ART_PHASE_OUTPUTS=62,
    GP_ART_ATTACK_COMPARE=63,
    GP_ART_DIRECT_RESULT=64,
    GP_ART_PATH_RESULT=65,
    GP_BALANCE_LINE_PARSE=66,
    GP_DAMAGE_PREHIT=67,
    GP_DAMAGE_HIT_ROLL_A=68,
    GP_DAMAGE_HIT_ROLL_B=69,
    GP_TOT1_AUX_INCREMENT=70,
    GP_ITEM_PICKER=71,
    GP_ITEM_REALIZE=72,
    GP_ITEM_REALIZE_ALT=73,
    GP_ITEM_REMAP=74,
    GP_GENERATED_FINALIZE=75,
    GP_REWARD_CREATURE_ROW=76,
    GP_REWARD_LEVEL_TRANSFORM=77,
    GP_REWARD_LEVEL_SCALE=78,
    GP_REWARD_TAIL_SCALE=79,
    GP_REWARD_POPULATION=80,
    GP_SAVE_WRITER=81,
    GP_SAVE_READER=82,
    GP_SAVE_LOAD_WRAPPER=83,
    GP_SAVE_OBJECT_READER=84,
    GP_SAVE_INVENTORY_SECTION=85,
    GP_SAVE_SCRIPT_SECTION=86,
    GP_SAVE_STREAM_FILE_READ=87,
    GP_SAVE_STREAM_FILE_OPEN=88,
    GP_SAVE_STREAM_FILE_WRITE=89,
    GP_SAVE_STREAM_FILE_CLOSE=90,
    GP_SAVE_STREAM_RELEASE=91,
    GP_SAVE_STREAM_DESTRUCT=92,
    GP_SAVE_SECTION_INFLATE=93,
    GP_SAVE_MENU_NORMAL=94,
    GP_SAVE_MENU_DELETING=95,
    GP_SAVE_MENU_CLEAR=96,
    GP_SAVE_MENU_RESIZE=97,
    GP_SAVE_MENU_VECTOR_DESTRUCT=98,
    GP_SAVE_MENU_BUTTON_DESTRUCT=99,
    GP_SAVE_MENU_SCROLL_DESTRUCT=100,
    GP_SAVE_MENU_BASE_DESTRUCT=101,
    GP_OPTIONAL_POTION_DECISION=102,
    GP_SAVE_OBJECT_REGISTER=103,
    GP_SAVE_FILE_CLOSE_RESULT=104,
    GP_SAVE_MENU_CHILD_NORMAL_0=105,
    GP_SAVE_MENU_CHILD_NORMAL_1=106,
    GP_SAVE_MENU_CHILD_NORMAL_2=107,
    GP_SAVE_MENU_CHILD_NORMAL_3=108,
    GP_SAVE_MENU_CHILD_NORMAL_4=109,
    GP_SAVE_MENU_CHILD_NORMAL_5=110,
    GP_SAVE_MENU_CHILD_DELETING_0=111,
    GP_SAVE_MENU_CHILD_DELETING_1=112,
    GP_SAVE_MENU_CHILD_DELETING_2=113,
    GP_SAVE_MENU_CHILD_DELETING_3=114,
    GP_SAVE_MENU_CHILD_DELETING_4=115,
    GP_SAVE_MENU_CHILD_DELETING_5=116,
    GP_SAVE_HOST_OPEN_0=117,
    GP_SAVE_HOST_OPEN_1=118,
    GP_SAVE_HOST_OPEN_2=119,
    GP_SAVE_HOST_OPEN_3=120,
    GP_SAVE_HOST_OPEN_4=121,
    GP_SAVE_HOST_OPEN_5=122,
    GP_SAVE_HOST_OPEN_6=123,
    GP_SAVE_HOST_OPEN_7=124,
    GP_SAVE_HOST_OPEN_8=125,
    GP_SAVE_HOST_OPEN_9=126,
    GP_SAVE_HOST_OPEN_10=127,
    GP_SAVE_HOST_OPEN_11=128,
    GP_DEFAULT_RESET=129,
    GP_DEFAULT_SLOT_STORE=130,
    GP_DIALOGUE_COUNTS=131,
    GP_DIALOGUE_DIRECT=132,
    GP_DIALOGUE_REMAP=133,
    GP_DIALOGUE_COPY_PREPARE=134,
    GP_DIALOGUE_COPY_COMMIT=135,
    GP_RECOVERY_DISPATCH=136
};
struct gameplay_function { const char *name; uintptr_t address; unsigned argc; };
static const struct gameplay_function gameplay_functions[] = {
    {"potion_command",0x080bee30u,3},
    {"potion_select",0x08341d5cu,3},
    {"potion_activate",0x0819c35au,2},
    {"potion_receive",0x083625d4u,2},
    {"creature_receive",0x0816c244u,2},
    {"attack_dispatch",0x081e90ecu,2},
    {"control_request",0x082d81deu,5},
    {"art_charge",0x081f0da6u,4},
    {"damage",0x081fac30u,4},
    {"reward_amount",0x0821369au,4},
    {"xp_delivery",0x082140eau,2},
    {"callback_named",0x0825e21eu,3},
    {"callback_execute",0x0825d7a2u,3},
    {"generated_item",0x081b0bc0u,5},
    {"pickup",0x081ade98u,2},
    {"equip",0x081a98beu,4},
    {"destroy",0x08113deeu,5},
    {"inventory_remove",0x08341a5au,3},
    {"glow_add",0x0833c7cau,2},
    {"inventory_draw",0x0834431au,4},
    {"lookup_retire",0x08112776u,2},
    {"creature_D0",0x0816c05cu,1},
    {"armour_D0",0x08348dd2u,1},
    {"weapon_D0",0x0836727au,1},
    {"potion_D0",0x08692feeu,1},
    {"listener_remove",0x083cfcfcu,2},
    {"creature_listener",0x081a008eu,2},
    {"creature_cleanup",0x081a9448u,2},
    {"item_cleanup",0x08350706u,2},
    {"tot1_predicate",0x082a77c0u,3},
    {"tot1_increment",0x082ae58cu,2},
    {"tot1_info",0x082c9f02u,2},
    {"inventory_store",0x08340850u,6},
    {"create",0x08113516u,6},
    {"save_preflush",0x0811acbeu,2},
    {"item_base_cleanup",0x0834ff1eu,1},
    {"callback_lookup",0x082bf560u,3},
    {"callback_remove",0x082527a4u,4},
    {"callback_resolve",0x0824c4f6u,1},
    {"art_primary",0x08308526u,2},
    {"art_secondary",0x08312c1cu,2},
    {"tot1_vm",0x0826da00u,6},
    {"healing_config_store",0x08132fe3u,0},
    {"potion_div_store",0x081330cfu,0},
    {"control_promote_committed",0x082d81c1u,0},
    {"hit_damage_curve",0x0815d44cu,6},
    {"combat_query",0x08204656u,3},
    {"hp_cache_tick",0x081f118au,2},
    {"tot1_variable_store",0x082ae7d1u,0},
    {"tot1_definition_find",0x0825d5beu,1},
    {"art_readiness",0x08218774u,2},
    {"art_target_admission",0x082f3840u,3},
    {"art_weapon_kind",0x081988ecu,2},
    {"art_attack_metadata",0x0810eef4u,4},
    {"art_retarget_eligible",0x0819a932u,2},
    {"art_retarget_distance",0x08180522u,2},
    {"art_retarget_radius",0x081d2472u,3},
    {"art_retarget_alive_result",0x0831445cu,0},
    {"potion_latch_press_test",0x080c81fau,0},
    {"potion_latch_press_store",0x080c8203u,0},
    {"potion_latch_release_test",0x080c8e2bu,0},
    {"potion_latch_release_store",0x080c8e38u,0},
    {"art_phase_outputs",0x08314299u,0},
    {"art_attack_compare",0x0831461eu,0},
    {"art_direct_result",0x082f3f8du,0},
    {"art_path_result",0x082f3fe3u,0},
    {"balance_line_parse",0x0812ba04u,3},
    #include "native_gameplay_operand_functions.inc"
};
#define GP_FUNCTION_COUNT (sizeof(gameplay_functions)/sizeof(gameplay_functions[0]))
static const uintptr_t gameplay_return_sites[GP_FUNCTION_COUNT]={
    0x080bf10fu,0x08342085u,0x0819c4d5u,0x0836345cu,0x081804c6u,
    0x081e9731u,0x082d85afu,0x081f1185u,0x08204651u,0x08213ed1u,
    0x0821628fu,0x0825e257u,0x0825e219u,0x081b59dbu,0x081afaaeu,
    0x081aa9d5u,0x081153e5u,0x08341b49u,0x0833c8dbu,0x08345af6u,
    0x081127b1u,0x0816c0edu,0x08348e51u,0x08367310u,0x0869300fu,
    0x083cfe23u,0x081a011cu,0x081a96afu,0x083509d2u,0x082a8ae1u,
    0x082af511u,0x082ca882u,0x0834113eu,0x08113ddeu,0x0811af77u,
    0x08350147u,0x082bfd0bu,0x0825328cu,0x0824c5a8u,0x0830aff8u,
    0x08316f47u,0x08271270u,0,0,0,0x0815d5e4u,0x082047cfu,
    0x081f3597u,0,0x0825d611u,
    0x08218814u,0x082f42ecu,0x08198a2du,0x0810ef1fu,
    0x0819a96cu,0x081805b3u,0x081d2571u,0,0,0,0,0,0,0,0,0,
    0x08134a0fu,
#include "native_gameplay_operand_returns.inc"
};
struct gameplay_object {
    uint32_t address,ref,type,vtable,family,length,issue;
    unsigned available,arts_count,mods_count;
    unsigned identity_basis,generation;
    unsigned long retiring_d0_call_id,retiring_lookup_call_id;
    unsigned long type_remap_call_id;
    uint32_t lookup_manager_address,lookup_slot_address,lookup_slot_value;
    unsigned context19_available,context19_shared_fallback;
    unsigned char context19;
    unsigned char raw[1280],arts[GP_ART_CAP][22],mods[GP_MOD_CAP][130];
};
struct gameplay_operand {
    const char *name;
    uint32_t address,length;
    unsigned available;
    unsigned char bytes[GP_OPERAND_BYTES];
};
struct gameplay_event {
    unsigned kind,phase,issues,frame_authority;
    unsigned long serial,call_id,parent_call_id,generator_call_id,frame;
    uint32_t caller,ebp,args[10],result;
    unsigned char return_st0_80[10];
    struct gameplay_object object[2];
    unsigned record_length,record_available,inventory_available,glow_count;
    uint32_t record_address,inventory_address,cursor,globals[6],globals_available_mask,callback_count;
    unsigned char record[GP_RECORD_CAP],inventory[4480],glow[GP_GLOW_CAP][20],runtime_record[84];
    unsigned runtime_available,callbacks_available;
    unsigned char callbacks[GP_CALLBACK_CAP][68];
    unsigned operand_count;
    struct gameplay_operand operand[GP_OPERAND_CAP];
};
struct gameplay_pending {
    unsigned kind,logged,source_issues;
    uint32_t frame,caller,args[10],object_address[2],object_ref[2],object_type[2];
    uint32_t object_generation[2],object_available[2],object_identity_basis[2];
    uint32_t remap_type[2];
    unsigned long remap_call_id[2];
    uint32_t aux_cell_address;
    /* One actual serializer copy block, consumed at its shared continuation. */
    uint32_t persistence_copy[7];
    unsigned long observed_frame;
    unsigned long call_id,parent_call_id,generator_call_id;
};
static FILE *gameplay_log;
static char gameplay_log_buffer[65536];
static unsigned long gameplay_pressure_drains;
static int gameplay_requested,gameplay_installed,gameplay_disabled;
static int gameplay_owner_fault;
static unsigned long gameplay_serial,gameplay_records,gameplay_logged,gameplay_dropped;
static unsigned long gameplay_refusals,gameplay_presented_frame,gameplay_issue_counts[8];
static unsigned gameplay_count,gameplay_depth;
static pid_t gameplay_thread;
static struct gameplay_pending gameplay_pending[GP_DEPTH_CAP];
static struct gameplay_event *gameplay_events;
static uint32_t gameplay_tracked_refs[16];
static unsigned gameplay_tracked_count;
static uint32_t gameplay_config_values[8];
static unsigned long gameplay_config_serials[8];
static const char *const gameplay_issue_names[8]={
    "source_operand_unreadable", "instance_identity_join_changed", "bounded_payload_overflow",
    "missing_source_operand_join", "frame_authority_unavailable", "observer_nesting_overflow",
    "foreign_thread_refused", "event_storage_overflow"
};
static struct gameplay_pending *gameplay_active_art(uint32_t frame) {
    for(unsigned i=gameplay_depth;i;i--) {
        struct gameplay_pending *p=&gameplay_pending[i-1];
        if(p->logged&&(p->kind==GP_ART_PRIMARY||p->kind==GP_ART_SECONDARY)&&
           (!frame||p->frame==frame))return p;
    }
    return NULL;
}
static void gameplay_bad(unsigned bit) {
    __atomic_fetch_add(&gameplay_refusals,1,__ATOMIC_RELAXED);
    for(unsigned i=0;i<8;i++)if(bit&(1u<<i))__atomic_fetch_add(&gameplay_issue_counts[i],1,__ATOMIC_RELAXED);
}
static int gameplay_read(uintptr_t a,void *p,size_t n,struct gameplay_event *e) {
    if(read_exact(a,p,n))return 1;
    e->issues|=1;return 0;
}
static void gameplay_global_read(struct gameplay_event *e,unsigned index,uintptr_t address,unsigned bytes) {
    if(gameplay_read(address,&e->globals[index],bytes,e))
        for(unsigned j=index;j<index+(bytes+3)/4;j++)e->globals_available_mask|=1u<<j;
}
static int gameplay_resolve(uint32_t ref,uint32_t *address) {
    uint32_t manager=0;struct vector v;
    return read_exact(0x08b89240,&manager,4)&&manager&&vector_at(manager+4,&v,4,65536)&&
        ref&&ref<(v.end-v.begin)/4&&read_exact(v.begin+ref*4,address,4)&&*address;
}
/* A cleared lookup slot is observable, unlike a failed gameplay_resolve().
 * Retirement ancestry admits only a live potion D0's bounded shared cleanup;
 * it never turns arbitrary cleanup into a deleting receiver. */
static const struct gameplay_pending *gameplay_retiring_lookup(
    const struct gameplay_event *e,const struct gameplay_pending *p,uint32_t address,
    int exiting,unsigned long *d0_call) {
    unsigned ancestors=exiting?gameplay_depth:gameplay_depth-1;
    const struct gameplay_pending *d0=NULL,*lookup=NULL;
    if(p->kind==GP_POTION_D0) {
        if(p->caller!=0x081127aeu||!ancestors)return NULL;
        d0=p;lookup=&gameplay_pending[ancestors-1];
    } else if(p->kind==GP_ITEM_BASE_CLEANUP) {
        if(p->caller!=0x08693004u||ancestors<2)return NULL;
        d0=&gameplay_pending[ancestors-1];lookup=&gameplay_pending[ancestors-2];
    } else if(p->kind==GP_LISTENER_REMOVE) {
        if(p->caller!=0x0815f98du||ancestors<3)return NULL;
        const struct gameplay_pending *cleanup=&gameplay_pending[ancestors-1];
        d0=&gameplay_pending[ancestors-2];lookup=&gameplay_pending[ancestors-3];
        uint32_t listener_owner=0;
        if(!read_exact(0x094bdf60,&listener_owner,4)||!listener_owner||
           p->args[0]!=listener_owner)return NULL;
        if(!cleanup->logged||cleanup->kind!=GP_ITEM_BASE_CLEANUP||
           cleanup->caller!=0x08693004u||p->parent_call_id!=cleanup->call_id||
           cleanup->parent_call_id!=d0->call_id||cleanup->args[0]!=address||
           cleanup->observed_frame!=e->frame||!cleanup->object_available[0]||
           cleanup->object_identity_basis[0]!=3||cleanup->object_address[0]!=address||
           cleanup->object_ref[0]!=lookup->object_ref[0]||
           cleanup->object_type[0]!=lookup->object_type[0]||
           cleanup->object_generation[0]!=lookup->object_generation[0])return NULL;
    } else return NULL;
    if(!lookup->logged||lookup->kind!=GP_LOOKUP_RETIRE||
       !lookup->object_available[0]||lookup->object_identity_basis[0]!=1||
       lookup->observed_frame!=e->frame||lookup->object_address[0]!=address||
       lookup->args[1]!=lookup->object_ref[0]||
       !d0->logged||d0->kind!=GP_POTION_D0||d0->caller!=0x081127aeu||
       d0->parent_call_id!=lookup->call_id||d0->args[0]!=address||
       d0->observed_frame!=e->frame)return NULL;
    if(d0!=p&&p->kind==GP_ITEM_BASE_CLEANUP&&p->parent_call_id!=d0->call_id)return NULL;
    if(d0!=p&&(!d0->object_available[0]||d0->object_identity_basis[0]!=3||
       d0->object_address[0]!=address||d0->object_ref[0]!=lookup->object_ref[0]||
       d0->object_type[0]!=lookup->object_type[0]||
       d0->object_generation[0]!=lookup->object_generation[0]))return NULL;
    *d0_call=d0->call_id;return lookup;
}
static void gameplay_object_read(struct gameplay_object *o,uint32_t address,int dying,
    const struct gameplay_pending *retiring,unsigned long d0_call) {
    unsigned char head[24],after[24],descriptor[47],generation=0,after_generation=0;
    uint32_t root=0,joined=0;
    o->address=address;
    if(retained_address_ended(address,1)) {o->issue=8;return;}
    if(!address||!read_exact(address,head,sizeof(head))){o->issue=1;return;}
    o->vtable=u32(head,0);o->ref=u32(head,12);o->type=u32(head,16);
    if(!read_exact(address+56,&generation,1)){o->issue=1;return;}
    o->generation=generation;
    if(retiring) {
        uint32_t manager=0;struct vector slots;
        if(o->ref!=retiring->object_ref[0]||o->type!=retiring->object_type[0]||
           generation!=retiring->object_generation[0]||
           !read_exact(0x08b89240,&manager,4)||manager!=retiring->args[0]||
           !vector_at(manager+4,&slots,4,65536)||!o->ref||
           o->ref>=(slots.end-slots.begin)/4) {o->issue=2;return;}
        o->lookup_manager_address=manager;
        o->lookup_slot_address=slots.begin+o->ref*4;
        if(!read_exact(o->lookup_slot_address,&o->lookup_slot_value,4)) {o->issue=1;return;}
        if(o->lookup_slot_value) {o->issue=2;return;}
        o->retiring_lookup_call_id=retiring->call_id;o->retiring_d0_call_id=d0_call;
    }
    if(!o->ref||o->type>32351||!read_exact(0x08b8ad60,&root,4)||!root||
       !read_exact(root+16+o->type*128,descriptor,sizeof(descriptor))) {o->issue=8;return;}
    o->family=descriptor[46];
    int creature=o->family==2||o->family==3||o->family==32;
    int item=0;
    switch(o->family) {
    case 5:case 6:case 7:case 8:case 9:case 13:case 15:case 16:case 17:case 18:
    case 19:case 20:case 21:case 22:case 23:case 24:case 25:case 26:case 27:
    case 28:case 29:case 30:case 31:case 33:item=1;break;
    }
    if(!creature&&!item){o->issue=8;return;}
    o->length=creature?1280:484;
    if(!dying&&!retiring&&(!gameplay_resolve(o->ref,&joined)||joined!=address)) {
        o->issue=2;return;
    }
    if(!read_exact(address,o->raw,o->length)) {o->issue=1;return;}
    if(retiring) {
        if(o->family!=9||o->raw[56]!=generation||
           (u32(o->raw,20)&0x08000010u)!=0x08000010u) {o->issue=2;return;}
        o->identity_basis=3; /* Live prefix, qualified by enclosing D0 and cleared slot. */
    } else if(dying)o->identity_basis=2; /* Pointer/header only, not a manager join. */
    else {
        o->identity_basis=1;
    }
    if(creature) {
        /* Reward source821369A reads a COUNT at1260 and POINTER at1264,
         * not an STL vector. A short count writes shared8838E40 in source;
         * observing that byte does not execute or simulate the source write. */
        uint32_t count=u32(o->raw,1260),context=u32(o->raw,1264);
        o->context19_shared_fallback=count<=19;
        o->context19_available=read_exact(count>19?(uintptr_t)context+19:0x08838e40,&o->context19,1);
        if(!o->context19_available)o->issue|=1;
        struct vector v;
        if(!read_exact(address+1186,&v,sizeof(v)))o->issue|=1;
        else if(v.begin>v.end||v.end>v.capacity||(!v.begin&&(v.end||v.capacity))||
            (v.end-v.begin)%22||(v.end-v.begin)/22>GP_ART_CAP)o->issue|=4;
        else {o->arts_count=(v.end-v.begin)/22;
            if(o->arts_count&&!read_exact(v.begin,o->arts,o->arts_count*22))o->issue|=1;}
    } else if(!retiring) {
        struct vector v;
        if(!read_exact(address+256,&v,sizeof(v)))o->issue|=1;
        else if(v.begin>v.end||v.end>v.capacity||(!v.begin&&(v.end||v.capacity))||
            (v.end-v.begin)%130||(v.end-v.begin)/130>GP_MOD_CAP)o->issue|=4;
        else {o->mods_count=(v.end-v.begin)/130;
            if(o->mods_count&&!read_exact(v.begin,o->mods,o->mods_count*130))o->issue|=1;}
    }
    if(!read_exact(address,after,sizeof(after))||memcmp(head,after,sizeof(head))||
       memcmp(head,o->raw,sizeof(head))||!read_exact(address+56,&after_generation,1)||
       generation!=after_generation||o->raw[56]!=generation)o->issue|=2;
    o->available=!o->issue;
}
static void gameplay_inventory_read(struct gameplay_event *e,uint32_t address) {
    e->inventory_address=address;
    if(!gameplay_read(address,e->inventory,sizeof(e->inventory),e))return;
    uint32_t width=u16(e->inventory,4444),height=u16(e->inventory,4446);
    if(width*height>256){e->issues|=4;return;}
    struct vector v;
    memcpy(&v,e->inventory+4460,sizeof(v));
    if(v.begin>v.end||v.end>v.capacity||(!v.begin&&(v.end||v.capacity))||
        (v.end-v.begin)%20||(v.end-v.begin)/20>GP_GLOW_CAP) {e->issues|=4;return;}
    e->glow_count=(v.end-v.begin)/20;
    if(e->glow_count&&!gameplay_read(v.begin,e->glow,e->glow_count*20,e))return;
    e->inventory_available=1;
}
static void gameplay_callbacks_read(struct gameplay_event *e,uint32_t manager) {
    struct vector v;
    if(!gameplay_read(manager+856,&v,sizeof(v),e))return;
    if(v.begin>v.end||v.end>v.capacity||(!v.begin&&(v.end||v.capacity))||
        (v.end-v.begin)%68||(v.end-v.begin)/68>GP_CALLBACK_CAP){e->issues|=4;return;}
    e->callback_count=(v.end-v.begin)/68;
    if(e->callback_count&&!gameplay_read(v.begin,e->callbacks,e->callback_count*68,e))return;
    e->callbacks_available=1;
}
static void gameplay_record_read(struct gameplay_event *e,uint32_t a,unsigned n) {
    e->record_address=a;e->record_length=n;
    if(n>GP_RECORD_CAP){e->issues|=4;return;}
    e->record_available=n&&gameplay_read(a,e->record,n,e);
}
static void gameplay_name_read(struct gameplay_event *e,uint32_t address) {
    e->record_address=address;e->record_length=0;e->record_available=0;
    for(unsigned i=0;i<64;i++) {
        if(address>UINT32_MAX-i||!gameplay_read(address+i,e->record+i,1,e))return;
        if(!e->record[i]) {e->record_length=i+1;e->record_available=1;return;}
    }
    e->issues|=4; /* Declared name bound reached without a terminating NUL. */
}
static int gameplay_tot1(void) {
    uint32_t current=0;return read_exact(0x08793b50,&current,4)&&current==11541;
}
#include "native_gameplay_operands.c"
static void gameplay_observe(struct gameplay_event *e,struct gameplay_pending *p,int exiting) {
    uint32_t a=0,b=0;const uint32_t *v=p->args;
    if(!exiting)p->observed_frame=e->frame;
    switch(e->kind) {
    case GP_POTION_COMMAND:
        gameplay_global_read(e,0,v[0]+456,1);break;
    case GP_POTION_SELECT:case GP_INVENTORY_DRAW:
        gameplay_inventory_read(e,v[0]);
        if(exiting&&e->kind==GP_POTION_SELECT)gameplay_resolve(e->result,&b);
        break;
    case GP_INVENTORY_REMOVE:case GP_GLOW_ADD:case GP_INVENTORY_STORE:
        gameplay_inventory_read(e,v[0]);gameplay_resolve(e->kind==GP_INVENTORY_STORE?v[2]:v[1],&b);break;
    case GP_POTION_ACTIVATE:case GP_PICKUP:
        a=v[0];gameplay_resolve(v[1],&b);break;
    case GP_EQUIP:
        a=v[0];gameplay_resolve(v[2],&b);break;
    case GP_CREATURE_RECEIVE:case GP_POTION_RECEIVE: {
        a=v[0];unsigned char header[8];
        if(gameplay_read(v[1],header,8,e)) {
            uint32_t selector=u32(header,4);
            gameplay_record_read(e,v[1],selector==6?104:(selector==4||selector==5||selector==261?68:36));
        }break; }
    case GP_ATTACK_DISPATCH:
        a=v[0];gameplay_record_read(e,v[1],64);
        if(e->record_available)gameplay_resolve(u32(e->record,4),&b);
        break;
    case GP_ART_CHARGE:case GP_XP_DELIVERY:case GP_COMBAT_QUERY:case GP_HP_CACHE_TICK:
        gameplay_read(v[0]+4,&a,4,e);break;
    case GP_HIT_DAMAGE_CURVE:
        if(exiting&&v[5])gameplay_global_read(e,0,v[5],4);
        break;
    case GP_DAMAGE:
        gameplay_read(v[0]+4,&a,4,e);gameplay_record_read(e,v[1],68);
        if(e->record_available)gameplay_resolve(u32(e->record,8),&b);
        break;
    case GP_REWARD_AMOUNT:
        gameplay_read(v[0]+4,&a,4,e);b=v[3];break;
    case GP_CALLBACK_NAMED:
        a=v[1];gameplay_name_read(e,v[0]);break;
    case GP_CALLBACK_RESOLVE:
        gameplay_name_read(e,v[0]);break;
    case GP_TOT1_DEFINITION_FIND: {
        if(exiting) {
            uint32_t bounds[2];
            if(gameplay_read(0x08b8b378,bounds,8,e)&&bounds[0]<=bounds[1]&&
               (bounds[1]-bounds[0])%292==0&&e->result<(bounds[1]-bounds[0])/292)
                gameplay_record_read(e,bounds[0]+e->result*292,292);
            else e->issues|=8;
        }break; }
    case GP_CALLBACK_EXECUTE: {
        a=v[1];uint32_t bounds[2];
        if(gameplay_read(0x08b8b36c,bounds,8,e)&&bounds[0]<=bounds[1]&&
           (bounds[1]-bounds[0])%84==0&&v[0]<(bounds[1]-bounds[0])/84) {
            e->runtime_available=gameplay_read(bounds[0]+v[0]*84,e->runtime_record,84,e);
        } else e->issues|=8;
        gameplay_global_read(e,0,0x08ba8c18,4);
        gameplay_global_read(e,1,0x08793b50,4);
        gameplay_global_read(e,2,0x08bb3064,4);break; }
    case GP_TOT1_VM: {
        a=v[4];gameplay_read(v[2],&e->cursor,4,e);
        unsigned char header[4];
        if(!exiting&&e->cursor!=UINT32_MAX&&e->cursor<542&&gameplay_read(v[1]+e->cursor,header,4,e))
            gameplay_record_read(e,v[1]+e->cursor,u16(header,2));
        else if(!exiting)e->issues|=8;
        gameplay_global_read(e,0,0x08bb34f4,4);
        gameplay_global_read(e,1,0x08793b50,4);break; }
    case GP_TOT1_PREDICATE:case GP_TOT1_INCREMENT:case GP_TOT1_INFO: {
        unsigned char header[4];
        if(gameplay_read(v[1],header,4,e))gameplay_record_read(e,v[1],u16(header,2));
        if(e->kind==GP_TOT1_PREDICATE)a=v[2];
        gameplay_global_read(e,0,v[0]+43116,4);
        gameplay_global_read(e,1,v[0]+42092,20);break; }
    case GP_DESTROY:case GP_LOOKUP_RETIRE:
        gameplay_resolve(v[1],&a);break;
    case GP_CALLBACK_LOOKUP:case GP_CALLBACK_REMOVE:
        gameplay_resolve(v[1],&a);gameplay_callbacks_read(e,v[0]);
        if(e->kind==GP_CALLBACK_LOOKUP&&exiting) {
            uint32_t text=0;if(gameplay_read(v[2],&text,4,e))gameplay_name_read(e,text);
        }break;
    case GP_LISTENER_REMOVE:a=v[1];break;
    case GP_CREATE:
        if(exiting)gameplay_resolve(e->result,&b);
        break;
    case GP_SAVE_PREFLUSH:break;
    case GP_ART_READINESS:
        gameplay_read(v[0]+4,&a,4,e);break;
    case GP_ART_TARGET_ADMISSION:
        a=v[0];gameplay_record_read(e,v[1],64);break;
    case GP_ART_WEAPON_KIND:
        a=v[0];break;
    case GP_ART_ATTACK_METADATA:
        /* Original game-owned metadata return only; no opaque SDK traversal. */
        break;
    case GP_ART_RETARGET_ELIGIBLE:
        a=v[0];b=v[1];break;
    case GP_ART_RETARGET_DISTANCE:
        a=v[0];gameplay_resolve(v[1],&b);break;
    case GP_ART_RETARGET_RADIUS:
        /* Preserve the source EAX input separately from its two cdecl words. */
        a=v[1];b=v[2];break;
    case GP_ART_RETARGET_ALIVE_RESULT:
        a=v[0];break;
    case GP_POTION_LATCH_PRESS_TEST:case GP_POTION_LATCH_PRESS_STORE:
    case GP_POTION_LATCH_RELEASE_TEST:case GP_POTION_LATCH_RELEASE_STORE:
        gameplay_global_read(e,0,v[0]+456,1);
        gameplay_global_read(e,1,v[1]+8,2);
        gameplay_global_read(e,2,v[1]+4,4);
        gameplay_global_read(e,3,v[1]+10,2);
        gameplay_record_read(e,v[1],12);break;
    case GP_ART_PHASE_OUTPUTS:
        a=v[0];
        if(v[1]<0x220)e->issues|=1;
        else gameplay_record_read(e,v[1]-0x220,32);
        break;
    case GP_ART_ATTACK_COMPARE:
        a=v[0];
        if(v[1]<0x258)e->issues|=1;
        else gameplay_record_read(e,v[1]-0x258,8);
        break;
    case GP_ART_DIRECT_RESULT:case GP_ART_PATH_RESULT:
        a=v[0];gameplay_record_read(e,v[2],e->kind==GP_ART_DIRECT_RESULT?44:24);
        if(e->ebp<0x54)e->issues|=1;
        else {
            gameplay_global_read(e,0,e->ebp-0x54,4);b=e->globals[0];
            if(e->kind==GP_ART_PATH_RESULT)
                for(unsigned j=0;j<4;j++)gameplay_global_read(e,j+2,e->ebp-0x28+j*4,4);
        }
        break;
    case GP_BALANCE_LINE_PARSE:
        /* Whole-parser invocation coverage excludes every indexed alias writer.
         * This is not a line/file/EOF or individual-store admission. */
        break;
    default:a=v[0];break;
    }
    gameplay_extra_observe(e,p,exiting,&a,&b);
    int dying=e->kind==GP_CREATURE_D0||e->kind==GP_ARMOUR_D0||e->kind==GP_WEAPON_D0||e->kind==GP_POTION_D0;
    if(exiting&&dying) {
        e->object[0].address=p->object_address[0];e->object[0].ref=p->object_ref[0];
        e->object[0].type=p->object_type[0];e->object[0].issue=8;
        /* Never dereference an already deleted receiver. */
    } else if(a) {
        unsigned long d0_call=0;
        const struct gameplay_pending *retiring=gameplay_retiring_lookup(e,p,a,exiting,&d0_call);
        gameplay_object_read(&e->object[0],a,dying,retiring,d0_call);
    }
    if(b)gameplay_object_read(&e->object[1],b,0,NULL,0);
    gameplay_remap_join(e,p,exiting);
    for(unsigned j=0;j<2;j++) {
        struct gameplay_object *o=&e->object[j];
        if(o->issue&&!(exiting&&dying&&j==0))e->issues|=o->issue;
        o->type_remap_call_id=p->remap_call_id[j];
        if(exiting&&p->object_address[j]&&o->address&&
            (o->address!=p->object_address[j]||o->ref!=p->object_ref[j]||
             (o->type!=p->object_type[j]&&
              (!p->remap_call_id[j]||o->type!=p->remap_type[j]))||(o->available&&
             o->generation!=p->object_generation[j])))e->issues|=2;
        if(!exiting&&o->available&&(o->family==2||o->family==3||o->family==32)&&
           (e->kind==GP_DAMAGE||e->kind==GP_ATTACK_DISPATCH||e->kind==GP_ART_PRIMARY||
            e->kind==GP_ART_SECONDARY||e->kind==GP_POTION_ACTIVATE)) {
            unsigned i=0;while(i<gameplay_tracked_count&&gameplay_tracked_refs[i]!=o->ref)i++;
            if(i==gameplay_tracked_count) {
                if(i==16)e->issues|=4;else gameplay_tracked_refs[gameplay_tracked_count++]=o->ref;
            }
        }
        if(!exiting) {
            p->object_address[j]=o->address;p->object_ref[j]=o->ref;p->object_type[j]=o->type;
            p->object_generation[j]=o->generation;p->object_available[j]=o->available;
            p->object_identity_basis[j]=o->identity_basis;
        }
    }
}
static int gameplay_select(unsigned kind,const uint32_t *v) {
    uint32_t word=0;
    if(kind>=GP_ITEM_PICKER)return gameplay_extra_select(kind,v);
    if(kind==GP_ART_READINESS) {
        if((v[1]&65535)!=1071)return 0;
        if(gameplay_active_art(0))return 1;
        for(unsigned i=0;i<gameplay_depth;i++)
            if(gameplay_pending[i].logged&&gameplay_pending[i].kind==GP_CREATURE_RECEIVE)return 1;
        return 0;
    }
    if(kind>=GP_ART_TARGET_ADMISSION&&kind<=GP_ART_RETARGET_RADIUS)
        return gameplay_active_art(0)!=NULL;
    if(kind==GP_HP_CACHE_TICK) {
        uint32_t actor=0,identity[2];
        if(!read_exact(v[0]+4,&actor,4)||!read_exact(actor+12,identity,8))return 1;
        if(identity[1]==1)return 1;
        for(unsigned i=0;i<gameplay_tracked_count;i++)if(identity[0]==gameplay_tracked_refs[i])return 1;
        return 0;
    }
    if(kind==GP_COMBAT_QUERY)return v[1]==841||v[1]==842||v[1]==843||
        (v[1]==868&&gameplay_extra_active(GP_CREATURE_RECEIVE)!=NULL);
    if(kind==GP_HIT_DAMAGE_CURVE) {
        for(unsigned i=0;i<gameplay_depth;i++)if(gameplay_pending[i].kind==GP_DAMAGE)return 1;
        return 0;
    }
    if(kind==GP_CREATURE_RECEIVE) {
        if(!read_exact(v[1]+4,&word,4))return 1;
        return word==4||word==5||word==6||word==66||word==261||word==265||word==269||word==273;
    }
    if(kind==GP_ART_PRIMARY||kind==GP_ART_SECONDARY) {
        if(!read_exact(v[0]+(kind==GP_ART_PRIMARY?288:372),&word,4))return 1;
        return word==1071;
    }
    if(kind==GP_CALLBACK_EXECUTE)return v[0]==11541;
    if(kind==GP_TOT1_DEFINITION_FIND) {
        for(unsigned i=0;i<gameplay_depth;i++)
            if(gameplay_pending[i].kind==GP_CALLBACK_EXECUTE&&gameplay_pending[i].logged)return 1;
        return 0;
    }
    if(kind==GP_TOT1_VM||kind==GP_TOT1_PREDICATE||kind==GP_TOT1_INCREMENT||kind==GP_TOT1_INFO)return gameplay_tot1();
    if(kind==GP_CREATE)return (gameplay_depth&&gameplay_pending[gameplay_depth-1].generator_call_id)||
        gameplay_extra_active(GP_DEFAULT_RESET)!=NULL;
    return 1;
}
/* Pure authored ownership query: no native reads, getters or allocation.
 * Filtered owners legitimately have call_id zero, including kind zero. */
__attribute__((visibility("default"))) int sacred_route_capture_phase_ready(void) {
    int saved_errno=errno,ready=1;
    if(!gameplay_requested)goto out;
    if(!gameplay_installed||gameplay_disabled||gameplay_owner_fault||
       !gameplay_events||gameplay_depth>GP_DEPTH_CAP||gameplay_count>GP_EVENT_CAP||
       gameplay_dropped||(pid_t)syscall(SYS_gettid)!=gameplay_thread) {ready=-1;goto out;}
    for(unsigned i=0;i<gameplay_depth;i++) {
        const struct gameplay_pending *p=&gameplay_pending[i];
        if(p->kind>=GP_FUNCTION_COUNT||p->logged>1||!p->frame||
           p->parent_call_id!=(i?gameplay_pending[i-1].call_id:0)||
           (p->logged&&(!p->call_id||p->call_id>gameplay_serial||
            !p->observed_frame||p->observed_frame>gameplay_presented_frame+1))||
           (!p->logged&&p->call_id)) {ready=-1;goto out;}
        if(p->kind==GP_SAVE_WRITER||p->kind==GP_SAVE_READER) {
            if(!p->logged||!p->caller||p->source_issues) {ready=-1;goto out;}
            ready=0;
        }
    }
out:errno=saved_errno;return ready;
}
static int gameplay_retained_slot(const struct retained_actor *r,struct vector *v,
                                  uint32_t *slot,uint32_t *value) {
    uint32_t manager=0;
    if(!read_exact(0x08b89240,&manager,4)||manager!=r->manager||
       !vector_at(manager+4,v,4,65536)||!r->identity.ref||
       r->identity.ref>=(v->end-v->begin)/4)return 0;
    *slot=v->begin+r->identity.ref*4;
    return read_exact(*slot,value,4);
}
static int gameplay_retained_identity(const struct retained_actor *r,
                                     const struct gameplay_object *o,unsigned basis) {
    return o->available&&!o->issue&&o->identity_basis==basis&&
        o->address==r->identity.address&&o->ref==r->identity.ref&&
        o->type==r->identity.type&&o->generation==r->generation&&
        (o->family==2||o->family==3||o->family==32);
}
/* Retirement authority belongs to the four guarded lookup/D0 records.
 * Nested observer refusals stay in their raw records and global accounting;
 * they do not replace these per-record source and ownership checks. */
static void gameplay_retained_event(const struct gameplay_event *e,
                                    const struct gameplay_pending *p) {
    if(e->kind!=GP_LOOKUP_RETIRE&&e->kind!=GP_CREATURE_D0)return;
    for(uint32_t i=0;i<retained_tot1_count;i++) {
        struct retained_actor *r=&retained_tot1[i];
        struct retirement_proof *proof=&r->retirement;
        int lookup=e->kind==GP_LOOKUP_RETIRE;
        int related=lookup?e->args[1]==r->identity.ref:e->args[0]==r->identity.address;
        if(!related)continue;
        if(!lookup&&!e->phase&&!r->deleting_seen) {r->deleting_seen=1;retained_deleting_count++;}
        if(!lookup&&e->phase==1)r->deleted_seen=1;
        if(r->retirement_invalid)continue;
        if(!gameplay_requested||!gameplay_installed||gameplay_disabled||
           gameplay_owner_fault||e->issues||!e->frame_authority) {
            r->retirement_invalid=1;continue;
        }
        struct vector v;uint32_t slot=0,value=0;
        if(!gameplay_retained_slot(r,&v,&slot,&value)) {r->retirement_invalid=1;continue;}
        if(lookup&&!e->phase) {
            if(r->retirement_stage||e->args[0]!=r->manager||
               e->serial!=e->call_id||!e->call_id||!e->caller||
               gameplay_functions[e->kind].address!=0x08112776u||
               !gameplay_retained_identity(r,&e->object[0],1)||
               value!=r->identity.address) {r->retirement_invalid=1;continue;}
            *proof=(struct retirement_proof){.manager=r->manager,.ref=r->identity.ref,
                .address=r->identity.address,.type=r->identity.type,.generation_byte56=r->generation,
                .lookup_call_id=e->call_id,.lookup_enter_serial=e->serial,.frame=e->frame,
                .lookup_source_pc=0x08112776u,.d0_source_pc=0x0816c05cu,
                .lookup_return_pc=0x081127b1u,.d0_return_pc=0x0816c0edu,
                .lookup_caller_pc=e->caller,.slot_address=slot};
            r->retirement_vector=v;r->lookup_stack=p->frame;r->lookup_parent=e->parent_call_id;
            r->retirement_stage=1;continue;
        }
        if(!r->retirement_stage||memcmp(&v,&r->retirement_vector,sizeof(v))||
           slot!=proof->slot_address||value||e->frame!=proof->frame) {
            r->retirement_invalid=1;continue;
        }
        if(!lookup) {
            unsigned ancestors=e->phase?gameplay_depth:gameplay_depth-1;
            const struct gameplay_pending *owner=ancestors?&gameplay_pending[ancestors-1]:NULL;
            if(!owner||owner->kind!=GP_LOOKUP_RETIRE||!owner->logged||
               owner->call_id!=proof->lookup_call_id||owner->frame!=r->lookup_stack||
               owner->parent_call_id!=r->lookup_parent||owner->args[0]!=r->manager||
               owner->args[1]!=r->identity.ref||owner->observed_frame!=proof->frame||
               e->parent_call_id!=proof->lookup_call_id||e->caller!=0x081127aeu||
               gameplay_functions[e->kind].address!=proof->d0_source_pc) {
                r->retirement_invalid=1;continue;
            }
            if(!e->phase) {
                if(r->retirement_stage!=1||e->serial!=e->call_id||
                   e->serial<=proof->lookup_enter_serial||
                   !gameplay_retained_identity(r,&e->object[0],2)) {r->retirement_invalid=1;continue;}
                proof->d0_call_id=e->call_id;proof->d0_enter_serial=e->serial;
                proof->d0_caller_pc=e->caller;r->d0_stack=p->frame;r->retirement_stage=2;
            } else {
                if(e->phase!=1||r->retirement_stage!=2||e->call_id!=proof->d0_call_id||
                   p->frame!=r->d0_stack||e->serial<=proof->d0_enter_serial||
                   gameplay_return_sites[e->kind]!=proof->d0_return_pc||
                   e->object[0].available||e->object[0].issue!=8||
                   e->object[0].address!=r->identity.address||
                   e->object[0].ref!=r->identity.ref||e->object[0].type!=r->identity.type) {
                    r->retirement_invalid=1;continue;
                }
                proof->d0_return_serial=e->serial;r->retirement_stage=3;
            }
        } else {
            if(e->phase!=1||r->retirement_stage!=3||e->call_id!=proof->lookup_call_id||
               p->frame!=r->lookup_stack||e->parent_call_id!=r->lookup_parent||
               e->args[0]!=r->manager||e->caller!=proof->lookup_caller_pc||
               e->serial<=proof->d0_return_serial||
               gameplay_return_sites[e->kind]!=proof->lookup_return_pc) {
                r->retirement_invalid=1;continue;
            }
            proof->lookup_return_serial=e->serial;proof->slot_value=value;r->retirement_stage=4;
        }
    }
}
static void gameplay_drain(void);
/* PUSHFD/PUSHAD saved ESP is entryESP-4. Preserve source cdecl words and
 * explicit raw register/FX witnesses; never traverse opaque SDK internals. */
__attribute__((cdecl,noinline,used)) static void gameplay_hook_event(unsigned kind,unsigned phase,const uint32_t *r,const unsigned char *fx) {
    int saved_errno=errno;
    if(!gameplay_installed||gameplay_disabled)goto out;
    pid_t tid=(pid_t)syscall(SYS_gettid);
    if(tid!=gameplay_thread){gameplay_owner_fault=1;gameplay_bad(64);goto out;}
    if(kind>=GP_FUNCTION_COUNT||phase>2||gameplay_depth>GP_DEPTH_CAP) {
        gameplay_owner_fault=1;gameplay_bad(8);goto out;
    }
    /* This pure game-owned leaf has no calls or writes; active-art ancestry
     * cannot change between its entry and return. Avoid unrelated frame reads. */
    if(kind==GP_ART_ATTACK_METADATA&&!gameplay_active_art(0))goto out;
    struct gameplay_pending point,*p=NULL;
    if(phase==2) {
        memset(&point,0,sizeof(point));point.kind=kind;point.frame=r[2];p=&point;
        if(kind>=GP_DAMAGE_PREHIT) {
            if(!gameplay_extra_point(kind,r,p))goto out;
        } else
        if(kind==GP_CONTROL_PROMOTE_COMMITTED) {
            if(!read_exact(r[2]+8,&p->args[0],4)){gameplay_bad(1);goto out;}
        } else if(kind==GP_TOT1_VARIABLE_STORE) {
            if(!gameplay_tot1())goto out;
            p->args[0]=r[5];p->args[1]=r[7];
        } else if(kind>=GP_POTION_LATCH_PRESS_TEST&&kind<=GP_POTION_LATCH_RELEASE_STORE) {
            p->args[0]=r[1];p->args[1]=r[0];p->args[2]=r[8];
        } else if(kind==GP_ART_RETARGET_ALIVE_RESULT||kind==GP_ART_PHASE_OUTPUTS||
                  kind==GP_ART_ATTACK_COMPARE) {
            struct gameplay_pending *owner=gameplay_active_art(r[2]);
            if(!owner||owner->kind!=GP_ART_SECONDARY)goto out;
            p->parent_call_id=owner->call_id;
            if(kind==GP_ART_RETARGET_ALIVE_RESULT) {
                if(!read_exact(r[3]+4,&p->args[0],4)){gameplay_bad(1);goto out;}
                p->args[1]=r[7];p->args[2]=r[3]+4;
            } else {
                p->args[0]=owner->args[0];p->args[1]=r[2];p->args[2]=owner->args[1];
            }
        } else if(kind==GP_ART_DIRECT_RESULT||kind==GP_ART_PATH_RESULT) {
            struct gameplay_pending *owner=NULL;
            for(unsigned i=gameplay_depth;i;i--) {
                struct gameplay_pending *candidate=&gameplay_pending[i-1];
                if(candidate->logged&&candidate->kind==GP_ART_TARGET_ADMISSION&&candidate->frame==r[2]){
                    owner=candidate;break;
                }
            }
            if(!owner)goto out;
            p->parent_call_id=owner->call_id;
            p->args[0]=owner->args[0];p->args[1]=r[7];p->args[2]=r[3]+4;
        } else {p->args[0]=r[4];p->args[1]=r[7];
            if(!read_exact(r[2]+8,&p->args[2],4)){gameplay_bad(1);goto out;}}
    } else if(!phase) {
        if(gameplay_depth==GP_DEPTH_CAP){gameplay_bad(32);gameplay_disabled=1;goto out;}
        p=&gameplay_pending[gameplay_depth];memset(p,0,sizeof(*p));p->kind=kind;
        /* These disjoint interior entries follow the prologues already owned
         * by the balance observer; their original cdecl frame is live in EBP. */
        p->frame=(kind==GP_SAVE_STREAM_FILE_OPEN||kind==GP_SAVE_STREAM_FILE_CLOSE)?r[2]:r[3];
        if(!read_exact(p->frame+4,&p->caller,4)||
           !read_exact(p->frame+8,p->args+(kind==GP_ART_RETARGET_RADIUS?1:0),
                       (kind==GP_ART_RETARGET_RADIUS?2:gameplay_functions[kind].argc)*4)) {
            gameplay_bad(1);gameplay_disabled=1;goto out;
        }
        if(kind==GP_ART_RETARGET_RADIUS)p->args[0]=r[7];
        p->logged=gameplay_select(kind,p->args);
        if(gameplay_depth){p->parent_call_id=gameplay_pending[gameplay_depth-1].call_id;p->generator_call_id=gameplay_pending[gameplay_depth-1].generator_call_id;}
        gameplay_depth++;
    } else {
        if(!gameplay_depth){
            gameplay_owner_fault=1;
            gameplay_bad(8);
            if(kind==GP_BALANCE_LINE_PARSE)gameplay_disabled=1;
            goto out;
        }
        p=&gameplay_pending[gameplay_depth-1];
        if(p->kind!=kind||p->frame!=r[2]){gameplay_bad(8);gameplay_disabled=1;goto out;}
        gameplay_depth--;if(!p->logged)goto out;
    }
    if(!phase&&!p->logged)goto out;
    if(gameplay_count==GP_EVENT_CAP){gameplay_bad(128);gameplay_dropped++;gameplay_disabled=1;goto out;}
    struct gameplay_event *e=&gameplay_events[gameplay_count++];
    /* Payload arrays are overwritten only when available; do not clear 30KiB
     * of unused callback/item storage for each ordinary HP tick. */
    memset(e,0,offsetof(struct gameplay_event,object));
    for(unsigned j=0;j<2;j++)memset(&e->object[j],0,offsetof(struct gameplay_object,raw));
    e->record_length=e->record_available=e->inventory_available=e->glow_count=0;
    e->record_address=e->inventory_address=e->cursor=e->globals_available_mask=e->callback_count=0;
    memset(e->globals,0,sizeof(e->globals));e->runtime_available=e->callbacks_available=0;
    e->operand_count=0;
    e->kind=kind;e->phase=phase;e->serial=++gameplay_serial;e->frame=gameplay_presented_frame+1;
    e->frame_authority=gameplay_presented_frame!=0;
    if(!e->frame_authority)e->issues|=16;
    if(!phase){p->call_id=e->serial;if(kind==GP_GENERATED_ITEM)p->generator_call_id=p->call_id;}
    e->call_id=p->call_id;e->parent_call_id=p->parent_call_id;e->generator_call_id=p->generator_call_id;
    memcpy(e->return_st0_80,fx+32,10);
    e->caller=p->caller;e->ebp=r[2];memcpy(e->args,p->args,sizeof(e->args));e->result=r[7];
    if(kind==GP_ART_TARGET_ADMISSION&&!phase) {
        e->globals[0]=fx[4];e->globals[1]=(uint32_t)fx[2]|((uint32_t)fx[3]<<8);
        e->globals_available_mask=3; /* Actual entry availability, not an inferred ST0 argument. */
    }
    if(phase==2&&kind==GP_TOT1_VARIABLE_STORE) {
        gameplay_record_read(e,p->args[0],36);
    } else if(phase==2&&(kind==GP_HEALING_CONFIG_STORE||kind==GP_POTION_DIV_STORE)) {
        unsigned base=kind==GP_HEALING_CONFIG_STORE?0:3,limit=base?5:3;
        if(p->args[0]>=limit)e->issues|=4;
        else {gameplay_config_values[base+p->args[0]]=p->args[1];gameplay_config_serials[base+p->args[0]]=e->serial;}
        gameplay_record_read(e,p->args[2],64);
    } else gameplay_observe(e,p,phase==1);
    gameplay_extra_after(e,p,phase);
    if(phase==2&&(kind==GP_ART_PHASE_OUTPUTS||kind==GP_ART_ATTACK_COMPARE)) {
        e->globals[0]=u16(fx,0);e->globals[1]=u16(fx,2);
        e->globals[2]=fx[4];e->globals[3]=u32(fx,24);e->globals_available_mask=15;
        if(kind==GP_ART_ATTACK_COMPARE)memcpy(e->record+8,fx+48,10);
    }
    if(phase<=1)p->source_issues|=e->issues;
    if((kind==GP_SAVE_WRITER||kind==GP_SAVE_READER)&&e->issues&&phase==1)
        gameplay_owner_fault=1;
    gameplay_retained_event(e,p);
    if(e->issues)gameplay_bad(e->issues);
    gameplay_records++;
    if((phase==1||(phase==2&&(kind==GP_SAVE_OBJECT_REGISTER||kind==GP_DIALOGUE_COPY_COMMIT||
        kind==GP_RECOVERY_DISPATCH)))&&gameplay_installed&&!gameplay_disabled&&gameplay_count>=GP_EVENT_CAP/2) {
        gameplay_pressure_drains++;gameplay_drain();
    }
out:
    errno=saved_errno;
}
static const char *gameplay_bool(int b){return b?"true":"false";}
static void gameplay_hex(FILE *f,const void *data,size_t n) {
    const unsigned char *p=data;fputc('"',f);for(size_t i=0;i<n;i++)fprintf(f,"%02x",p[i]);fputc('"',f);
}
static void gameplay_object_json(FILE *f,const struct gameplay_object *o) {
    fprintf(f,"{\"available\":%s,\"issues\":%u,\"address\":%u,\"ref\":%u,\"type\":%u,\"vtable\":%u,\"family\":%u,\"raw_length\":%u,\"raw_hex\":",
        gameplay_bool(o->available),o->issue,o->address,o->ref,o->type,o->vtable,o->family,o->length);
    if(o->available)gameplay_hex(f,o->raw,o->length);else fputs("null",f);
    fprintf(f,",\"identity_basis\":\"%s\",\"generation_byte56\":%u,"
        "\"retiring_d0_call_id\":%lu,\"retiring_lookup_call_id\":%lu,"
        "\"lookup_manager_address\":%u,\"lookup_slot_address\":%u,\"lookup_slot_value\":%u",
        !o->available?"unavailable":o->identity_basis==1?"live_manager_roundtrip":
        o->identity_basis==2?"deleting_entry_pointer_header":"live_retiring_D0_ancestor",
        o->generation,o->retiring_d0_call_id,o->retiring_lookup_call_id,
        o->lookup_manager_address,o->lookup_slot_address,o->lookup_slot_value);
    fprintf(f,",\"type_remap_call_id\":%lu",o->type_remap_call_id);
    fprintf(f,",\"retirement_prefix_only\":%s,\"modifier_records_available\":%s",
        gameplay_bool(o->available&&o->identity_basis==3),
        gameplay_bool(o->available&&o->identity_basis!=3&&o->length==484));
    fputs(",\"context19\":{\"available\":",f);fputs(gameplay_bool(o->available&&o->context19_available),f);
    fputs(",\"shared_fallback_byte\":",f);fputs(gameplay_bool(o->context19_shared_fallback),f);
    fputs(",\"value\":",f);if(o->available&&o->context19_available)fprintf(f,"%u",o->context19);else fputs("null",f);
    fputs(",\"native_getter_invoked\":false}",f);
    fputs(",\"creature_tuple\":",f);
    if(o->available&&(o->family==2||o->family==3||o->family==32)) {
        const unsigned char *p=o->raw;
        fprintf(f,"{\"hp_cache\":%d,\"hp_cap\":%d,\"hp_live\":%d,\"level\":%u,\"xp\":%u,\"state\":[%u,%u,%u,%u],\"active\":[%u,%u,%u],\"pending\":[%u,%u,%u],\"deadline_bits\":[%u,%u],\"rate713_bits\":%u,\"flags512\":%u,\"linked492\":%u,\"attack396\":%u,\"primary256_hex\":",
            (int32_t)u32(p,1224),(int32_t)u32(p,1228),(int32_t)u32(p,1232),u16(p,1022),u32(p,948),u16(p,252),u16(p,254),u16(p,336),u16(p,338),u32(p,72),u32(p,76),u32(p,80),u32(p,565),u32(p,569),u32(p,573),u32(p,557),u32(p,561),u32(p,713),u32(p,512),u32(p,492),u32(p,396));
        gameplay_hex(f,p+256,36);fputs(",\"secondary340_hex\":",f);gameplay_hex(f,p+340,36);fputs(",\"worn420\":[",f);
        for(unsigned j=0;j<19;j++)fprintf(f,"%s%u",j?",":"",u32(p,420+j*4));
        fputs("]}",f);
    } else fputs("null",f);
    fputs(",\"art_records22_hex\":[",f);if(o->available)for(unsigned j=0;j<o->arts_count;j++){if(j)fputc(',',f);gameplay_hex(f,o->arts[j],22);}fputs("],\"modifier_records130_hex\":[",f);
    if(o->available)for(unsigned j=0;j<o->mods_count;j++){if(j)fputc(',',f);gameplay_hex(f,o->mods[j],130);}
    fputs("]}",f);
}
/* These are game-owned cEvent template constants, not SDK objects/getters.
 * Installation binds the four complete ten-byte constant-return bodies. */
static void gameplay_event_operand_json(FILE *f,const struct gameplay_event *e) {
    int packet=e->kind==GP_CREATURE_RECEIVE||e->kind==GP_POTION_RECEIVE||e->kind==GP_DAMAGE;
    if(!packet||!e->record_available||e->record_length<36){fputs("null",f);return;}
    uint32_t vt=u32(e->record,0),cls=0,type=0;
    if(vt==0x08727988){cls=7;type=35;}
    else if(vt==0x08727ca8){cls=6;type=34;}
    fprintf(f,"{\"vtable\":%u,\"class_binding_available\":%s,\"class\":",vt,gameplay_bool(cls!=0));
    if(cls)fprintf(f,"%u",cls);else fputs("null",f);
    fputs(",\"type\":",f);if(cls)fprintf(f,"%u",type);else fputs("null",f);
    fprintf(f,",\"selector\":%u,\"word8\":%u,\"word12\":%u,\"target16\":%u,"
        "\"subtype20\":%u,\"payload24\":%u,\"mode44\":",
        u32(e->record,4),u32(e->record,8),u32(e->record,12),u32(e->record,16),
        u32(e->record,20),u32(e->record,24));
    if(e->record_length>=48)fprintf(f,"%u",u32(e->record,44));else fputs("null",f);
    fputs(",\"art48\":",f);if(e->record_length>=52)fprintf(f,"%u",u32(e->record,48));else fputs("null",f);
    fputs(",\"native_getter_invoked\":false}",f);
}
static void gameplay_event_json(FILE *f,const struct gameplay_event *e) {
    fprintf(f,"{\"event\":\"gameplay_observation\",\"schema\":1,\"kind\":\"%s\",\"phase\":\"%s\",\"source_pc\":%u,\"serial\":%lu,\"call_id\":%lu,\"parent_call_id\":%lu,\"generator_call_id\":%lu,\"frame\":%lu,\"exactframe\":%s,\"issues\":%u,\"source_gate_qualified\":false,\"native_route_qualified\":false,\"caller_pc\":%u,\"frame_pointer\":%u,\"args_u32\":[",
        gameplay_functions[e->kind].name,e->phase==0?"enter":e->phase==1?"return":"source_point",
        (unsigned)(e->phase==1?gameplay_return_sites[e->kind]:gameplay_functions[e->kind].address),
        e->serial,e->call_id,e->parent_call_id,e->generator_call_id,e->frame,gameplay_bool(e->frame_authority),e->issues,e->caller,e->ebp);
    unsigned argc=e->phase==2?(e->kind>=GP_DEFAULT_RESET?10:
        (e->kind==GP_SAVE_OBJECT_REGISTER||e->kind>=GP_SAVE_MENU_CHILD_NORMAL_0)?4:3):gameplay_functions[e->kind].argc;
    for(unsigned j=0;j<argc;j++)fprintf(f,"%s%u",j?",":"",e->args[j]);
    fprintf(f,"],\"return_eax\":");if(e->phase==1)fprintf(f,"%u",e->result);else fputs("null",f);
    fputs(",\"return_st0_80_hex\":",f);if(e->phase==1)gameplay_hex(f,e->return_st0_80,10);else fputs("null",f);
    fputs(",\"entry_st0_80_hex\":",f);
    if(e->kind==GP_ART_TARGET_ADMISSION&&e->phase==0)gameplay_hex(f,e->return_st0_80,10);
    else fputs("null",f);
    fputs(",\"comparison_st0_80_hex\":",f);
    if(e->kind==GP_ART_ATTACK_COMPARE&&e->record_available)gameplay_hex(f,e->return_st0_80,10);
    else fputs("null",f);
    fputs(",\"comparison_st1_80_hex\":",f);
    if(e->kind==GP_ART_ATTACK_COMPARE&&e->record_available)gameplay_hex(f,e->record+8,10);
    else fputs("null",f);
    fputs(",\"sourcepoint_st0_80_hex\":",f);
    if(e->phase==2&&e->kind>=GP_DAMAGE_PREHIT)gameplay_hex(f,e->return_st0_80,10);
    else fputs("null",f);
    fputs(",\"objects\":[",f);gameplay_object_json(f,&e->object[0]);fputc(',',f);gameplay_object_json(f,&e->object[1]);
    fprintf(f,"],\"record_address\":%u,\"record_length\":%u,\"record_hex\":",e->record_address,e->record_length);
    if(e->record_available)gameplay_hex(f,e->record,e->record_length);else fputs("null",f);
    fputs(",\"event_operand\":",f);gameplay_event_operand_json(f,e);
    fprintf(f,",\"cursor\":%u,\"source_globals_available_mask\":%u,\"source_globals_u32\":[",e->cursor,e->globals_available_mask);
    for(unsigned j=0;j<6;j++){if(j)fputc(',',f);if(e->globals_available_mask&(1u<<j))fprintf(f,"%u",e->globals[j]);else fputs("null",f);}
    fprintf(f,"],\"inventory_address\":%u,\"inventory_hex\":",e->inventory_address);
    if(e->inventory_available)gameplay_hex(f,e->inventory,sizeof(e->inventory));else fputs("null",f);
    fputs(",\"glow_records20_hex\":[",f);if(e->inventory_available)for(unsigned j=0;j<e->glow_count;j++){if(j)fputc(',',f);gameplay_hex(f,e->glow[j],20);}
    fputs("],\"runtime_procedure84_hex\":",f);if(e->runtime_available)gameplay_hex(f,e->runtime_record,84);else fputs("null",f);
    fprintf(f,",\"callbacks_available\":%s,\"callback_records68_hex\":[",gameplay_bool(e->callbacks_available));
    if(e->callbacks_available)for(unsigned j=0;j<e->callback_count;j++){if(j)fputc(',',f);gameplay_hex(f,e->callbacks[j],68);}
    fputs("]",f);
    gameplay_operand_json(f,e);
}
static void gameplay_drain(void) {
    if(!gameplay_log)return;
    for(unsigned i=0;i<gameplay_count;i++){gameplay_event_json(gameplay_log,&gameplay_events[i]);fputc('\n',gameplay_log);gameplay_logged++;}
    gameplay_count=0;
    if(ferror(gameplay_log)){gameplay_disabled=1;gameplay_bad(1);}
    fflush(gameplay_log);
}
static void gameplay_context_json(FILE *f) {
    fprintf(f,"{\"schema\":1,\"requested\":%s,\"installed\":%s,\"disabled\":%s,\"parser_coverage_fail_closed\":true,\"required_operands_schema\":1,\"semantic_argument_words\":10,\"operand_blocks_per_event\":%u,\"operand_block_bytes\":%u,\"detour_kind_count\":%u,\"extra_SDK_queries\":false,\"native_getter_calls\":false,\"forced_data_state\":false,\"RNG_calls\":false,\"original_file_mutated\":false,\"source_gate_qualified\":false,\"native_route_qualified\":false,\"event_capacity\":%u,\"nesting_capacity\":%u,\"records\":%lu,\"logged\":%lu,\"dropped\":%lu,\"refusals\":%lu}",
        gameplay_bool(gameplay_requested),gameplay_bool(gameplay_installed),gameplay_bool(gameplay_disabled),
        GP_OPERAND_CAP,GP_OPERAND_BYTES,(unsigned)GP_FUNCTION_COUNT,GP_EVENT_CAP,GP_DEPTH_CAP,
        gameplay_records,gameplay_logged,gameplay_dropped,gameplay_refusals);
}
__attribute__((visibility("default"))) void sacred_route_gameplay_frame(unsigned long frame) {
    int saved_errno=errno;
    if(gameplay_installed) {
        if(!frame||frame!=gameplay_presented_frame+1){gameplay_bad(16);gameplay_disabled=1;}
        gameplay_presented_frame=frame;gameplay_drain();
    }
    errno=saved_errno;
}
static void gameplay_capture_hero_json(FILE *f,uint32_t address) {
    struct gameplay_object object;
    memset(&object,0,offsetof(struct gameplay_object,raw));
    gameplay_object_read(&object,address,0,NULL,0);
    gameplay_object_json(f,&object);
}
static void gameplay_capture_json(FILE *f,unsigned long frame,uint32_t hero_address) {
    int saved_errno=errno;
    fputs("{\"scope\":",f);gameplay_context_json(f);
    fprintf(f,",\"frame\":%lu,\"exactframe\":%s,\"pending_records\":%u,\"unfinished_calls\":%u,\"observations\":[",frame,gameplay_bool(gameplay_installed&&!gameplay_disabled&&frame&&frame==gameplay_presented_frame),gameplay_count,gameplay_depth);
    for(unsigned i=0;i<gameplay_count;i++){if(i)fputc(',',f);gameplay_event_json(f,&gameplay_events[i]);}fputs("],\"healing_config\":[",f);
    for(unsigned i=0;i<8;i++) {
        uint32_t value=0;int available=gameplay_installed&&read_exact(0x08b8a610+i*4,&value,4);
        fprintf(f,"%s{\"address\":%u,\"available\":%s,\"value\":",i?",":"",0x08b8a610+i*4,gameplay_bool(available));
        if(available)fprintf(f,"%u",value);else fputs("null",f);
        fprintf(f,",\"observed_parser_store_serial\":%lu,\"observed_override_winner_matches_live\":%s,\"unobserved_base_load_origin_qualified\":false}",gameplay_config_serials[i],gameplay_bool(available&&gameplay_config_serials[i]&&value==gameplay_config_values[i]));
    }
    uint32_t difficulty=0;int available=gameplay_installed&&read_exact(0x08906cd0,&difficulty,4);
    fputs("],\"difficulty\":",f);if(available)fprintf(f,"%u",difficulty);else fputs("null",f);
    fputs(",\"hero_source\":",f);
    if(gameplay_installed&&!gameplay_disabled&&frame==gameplay_presented_frame&&hero_address) {
        fprintf(f,"{\"frame\":%lu,\"exactframe\":true,\"object\":",frame);
        gameplay_capture_hero_json(f,hero_address);fputc('}',f);
    } else fputs("null",f);
    fputs("}",f);
    gameplay_drain();errno=saved_errno;
}

/* Literal own-image .text replay; no CALL/Jcc relocation in these spans. */
__attribute__((naked,used)) static void gameplay_hook_0(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $0; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x80bee35; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_1(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $0; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_2(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $1; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x8341d61; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_3(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $1; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_4(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $2; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x819c35f; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_5(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $2; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_6(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $3; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x83625d9; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_7(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $3; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_8(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $4; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x816c249; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_9(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $4; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_10(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $5; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x81e90f1; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_11(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $5; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_12(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $6; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x82d81e3; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_13(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $6; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_14(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $7; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x81f0dab; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_15(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $7; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_16(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $8; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x81fac35; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_17(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $8; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_18(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $9; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x821369f; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_19(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $9; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_20(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $10; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x82140ef; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_21(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $10; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_22(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $11; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x53,0x83,0xec,0x10; pushl $0x825e225; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_23(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $11; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8b,0x5d,0xfc,0xc9,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_24(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $12; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x825d7a7; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_25(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $12; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_26(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $13; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x81b0bc5; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_27(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $13; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_28(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $14; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x81ade9d; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_29(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $14; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_30(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $15; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x81a98c3; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_31(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $15; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_32(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $16; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x8113df3; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_33(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $16; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_34(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $17; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x8341a5f; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_35(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $17; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_36(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $18; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x833c7cf; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_37(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $18; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_38(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $19; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x834431f; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_39(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $19; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_40(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $20; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x53,0x83,0xec,0x04; pushl $0x811277d; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_41(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $20; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8b,0x5d,0xfc,0xc9,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_42(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $21; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x56,0x53; pushl $0x816c061; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_43(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $21; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8d,0x65,0xf8,0x5b,0x5e,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_44(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $22; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x56,0x53; pushl $0x8348dd7; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_45(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $22; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8d,0x65,0xf8,0x5b,0x5e,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_46(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $23; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x56,0x53; pushl $0x836727f; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_47(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $23; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8d,0x65,0xf8,0x5b,0x5e,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_48(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $24; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x53,0x83,0xec,0x10; pushl $0x8692ff5; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_49(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $24; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8b,0x5d,0xfc,0xc9,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_50(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $25; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x83cfd01; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_51(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $25; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_52(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $26; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x56,0x53; pushl $0x81a0093; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_53(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $26; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8d,0x65,0xf8,0x5b,0x5e,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_54(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $27; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x81a944d; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_55(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $27; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_56(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $28; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x835070b; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_57(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $28; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_58(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $29; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x82a77c5; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_59(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $29; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_60(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $30; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x82ae591; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_61(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $30; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_62(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $31; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x82c9f07; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_63(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $31; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_64(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $32; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x8340855; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_65(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $32; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_66(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $33; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x811351b; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_67(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $33; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_68(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $34; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x811acc3; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_69(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $34; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_70(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $35; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x834ff23; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_71(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $35; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_72(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $36; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x82bf565; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_73(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $36; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_74(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $37; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x82527a9; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_75(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $37; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_76(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $38; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x824c4fb; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_77(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $38; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_78(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $39; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x830852b; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_79(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $39; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_80(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $40; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x8312c21; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_81(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $40; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_82(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $41; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x826da05; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_83(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $41; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_84(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $42; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x89,0x04,0x9d,0x10,0xa6,0xb8,0x08; pushl $0x8132fea; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_85(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $43; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x89,0x04,0x9d,0x1c,0xa6,0xb8,0x08; pushl $0x81330d6; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_86(void) {
    __asm__ volatile(".byte 0x89,0x43,0x64; pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $44; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x83,0xc4,0x20; pushl $0x82d81c4; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_87(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $45; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x56,0x53; pushl $0x815d451; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_88(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $45; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x83,0xc4,0x20,0x5b,0x5e,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_89(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $46; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x820465b; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_90(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $46; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_91(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $47; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x81f118f; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_92(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $47; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_93(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $48; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x89,0x42,0x20,0x80,0x3d,0x44,0xe6,0x4f,0x09,0x00; pushl $0x82ae7db; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_94(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $49; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x825d5c3; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_95(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $49; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
/* Additional source witnesses use the same save/replay contract. Metadata's
 * native FLD must execute before its output observation, not after it. */
#define GP_EXTRA_HOOK(index,kind,phase,prefix,replay) \
__attribute__((naked,used)) static void gameplay_hook_##index(void) { \
    __asm__ volatile(prefix \
    "pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp;" \
    "movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax;" \
    "pushl $" #phase "; pushl $" #kind "; call gameplay_hook_event; addl $16,%esp;" \
    "fxrstor (%esp); movl 512(%esp),%esp; popal; popfl;" replay); }
GP_EXTRA_HOOK(96,50,0,"",".byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x08218779; ret;")
GP_EXTRA_HOOK(97,50,1,"",".byte 0x83,0xc4,0x08,0x5b,0x5e; pushl $0x08218819; ret;")
GP_EXTRA_HOOK(98,51,0,"",".byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x082f3845; ret;")
GP_EXTRA_HOOK(99,51,1,"",".byte 0x8d,0x65,0xf4,0x5b,0x5e; pushl $0x082f42f1; ret;")
GP_EXTRA_HOOK(100,52,0,"",".byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x081988f1; ret;")
GP_EXTRA_HOOK(101,52,1,"",".byte 0x8d,0x65,0xf4,0x5b,0x5e; pushl $0x08198a32; ret;")
GP_EXTRA_HOOK(102,53,0,"",".byte 0x55,0x89,0xe5,0x8b,0x4d,0x08; pushl $0x0810eefa; ret;")
GP_EXTRA_HOOK(103,53,1,".byte 0xd9,0x84,0x90,0x80,0x00,0x00,0x00; ",".byte 0x5d,0xc3;")
GP_EXTRA_HOOK(104,54,0,"",".byte 0x55,0x89,0xe5,0x56,0x53; pushl $0x0819a937; ret;")
GP_EXTRA_HOOK(105,54,1,"",".byte 0x8d,0x65,0xf8,0x5b,0x5e; pushl $0x0819a971; ret;")
GP_EXTRA_HOOK(106,55,0,"",".byte 0x55,0x89,0xe5,0x56,0x53; pushl $0x08180527; ret;")
GP_EXTRA_HOOK(107,55,1,"",".byte 0x8d,0x65,0xf8,0x5b,0x5e; pushl $0x081805b8; ret;")
GP_EXTRA_HOOK(108,56,0,"",".byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x081d2477; ret;")
GP_EXTRA_HOOK(109,56,1,"",".byte 0x8d,0x65,0xf4,0x5b,0x5e; pushl $0x081d2576; ret;")
GP_EXTRA_HOOK(110,57,2,"",".byte 0x83,0xc4,0x10,0x84,0xc0; pushl $0x08314461; ret;")
GP_EXTRA_HOOK(111,58,2,"",".byte 0x80,0xbe,0xc8,0x01,0x00,0x00,0x00; pushl $0x080c8201; ret;")
GP_EXTRA_HOOK(112,59,2,"",".byte 0xc6,0x86,0xc8,0x01,0x00,0x00,0x01; pushl $0x080c820a; ret;")
GP_EXTRA_HOOK(113,60,2,"",".byte 0x80,0xbe,0xc8,0x01,0x00,0x00,0x00; pushl $0x080c8e32; ret;")
GP_EXTRA_HOOK(114,61,2,"",".byte 0xc6,0x86,0xc8,0x01,0x00,0x00,0x00; pushl $0x080c8e3f; ret;")
GP_EXTRA_HOOK(115,62,2,"",".byte 0xff,0xb5,0xec,0xfd,0xff,0xff; pushl $0x0831429f; ret;")
GP_EXTRA_HOOK(116,63,2,"",".byte 0xde,0xd9,0xdf,0xe0,0xf6,0xc4,0x05; pushl $0x08314625; ret;")
GP_EXTRA_HOOK(117,64,2,"",".byte 0x83,0xc4,0x30,0x3c,0x01; pushl $0x082f3f92; ret;")
GP_EXTRA_HOOK(118,65,2,"",".byte 0x83,0xc4,0x20,0x85,0xc0; pushl $0x082f3fe8; ret;")
GP_EXTRA_HOOK(119,66,0,"",".byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x0812ba09; ret;")
GP_EXTRA_HOOK(120,66,1,"",".byte 0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3;")
#undef GP_EXTRA_HOOK

struct gameplay_site {uintptr_t address;unsigned length;unsigned char signature[10];void *hook;};
#include "native_gameplay_operand_hooks.c"
static const struct gameplay_site gameplay_sites[]={
    {0x080bee30u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_0},
    {0x080bf10fu,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_1},
    {0x08341d5cu,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_2},
    {0x08342085u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_3},
    {0x0819c35au,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_4},
    {0x0819c4d5u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_5},
    {0x083625d4u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_6},
    {0x0836345cu,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_7},
    {0x0816c244u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_8},
    {0x081804c6u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_9},
    {0x081e90ecu,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_10},
    {0x081e9731u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_11},
    {0x082d81deu,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_12},
    {0x082d85afu,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_13},
    {0x081f0da6u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_14},
    {0x081f1185u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_15},
    {0x081fac30u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_16},
    {0x08204651u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_17},
    {0x0821369au,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_18},
    {0x08213ed1u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_19},
    {0x082140eau,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_20},
    {0x0821628fu,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_21},
    {0x0825e21eu,7,{0x55,0x89,0xe5,0x53,0x83,0xec,0x10},(void*)gameplay_hook_22},
    {0x0825e257u,5,{0x8b,0x5d,0xfc,0xc9,0xc3},(void*)gameplay_hook_23},
    {0x0825d7a2u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_24},
    {0x0825e219u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_25},
    {0x081b0bc0u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_26},
    {0x081b59dbu,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_27},
    {0x081ade98u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_28},
    {0x081afaaeu,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_29},
    {0x081a98beu,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_30},
    {0x081aa9d5u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_31},
    {0x08113deeu,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_32},
    {0x081153e5u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_33},
    {0x08341a5au,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_34},
    {0x08341b49u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_35},
    {0x0833c7cau,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_36},
    {0x0833c8dbu,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_37},
    {0x0834431au,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_38},
    {0x08345af6u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_39},
    {0x08112776u,7,{0x55,0x89,0xe5,0x53,0x83,0xec,0x04},(void*)gameplay_hook_40},
    {0x081127b1u,5,{0x8b,0x5d,0xfc,0xc9,0xc3},(void*)gameplay_hook_41},
    {0x0816c05cu,5,{0x55,0x89,0xe5,0x56,0x53},(void*)gameplay_hook_42},
    {0x0816c0edu,7,{0x8d,0x65,0xf8,0x5b,0x5e,0x5d,0xc3},(void*)gameplay_hook_43},
    {0x08348dd2u,5,{0x55,0x89,0xe5,0x56,0x53},(void*)gameplay_hook_44},
    {0x08348e51u,7,{0x8d,0x65,0xf8,0x5b,0x5e,0x5d,0xc3},(void*)gameplay_hook_45},
    {0x0836727au,5,{0x55,0x89,0xe5,0x56,0x53},(void*)gameplay_hook_46},
    {0x08367310u,7,{0x8d,0x65,0xf8,0x5b,0x5e,0x5d,0xc3},(void*)gameplay_hook_47},
    {0x08692feeu,7,{0x55,0x89,0xe5,0x53,0x83,0xec,0x10},(void*)gameplay_hook_48},
    {0x0869300fu,5,{0x8b,0x5d,0xfc,0xc9,0xc3},(void*)gameplay_hook_49},
    {0x083cfcfcu,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_50},
    {0x083cfe23u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_51},
    {0x081a008eu,5,{0x55,0x89,0xe5,0x56,0x53},(void*)gameplay_hook_52},
    {0x081a011cu,7,{0x8d,0x65,0xf8,0x5b,0x5e,0x5d,0xc3},(void*)gameplay_hook_53},
    {0x081a9448u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_54},
    {0x081a96afu,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_55},
    {0x08350706u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_56},
    {0x083509d2u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_57},
    {0x082a77c0u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_58},
    {0x082a8ae1u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_59},
    {0x082ae58cu,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_60},
    {0x082af511u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_61},
    {0x082c9f02u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_62},
    {0x082ca882u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_63},
    {0x08340850u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_64},
    {0x0834113eu,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_65},
    {0x08113516u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_66},
    {0x08113ddeu,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_67},
    {0x0811acbeu,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_68},
    {0x0811af77u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_69},
    {0x0834ff1eu,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_70},
    {0x08350147u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_71},
    {0x082bf560u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_72},
    {0x082bfd0bu,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_73},
    {0x082527a4u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_74},
    {0x0825328cu,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_75},
    {0x0824c4f6u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_76},
    {0x0824c5a8u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_77},
    {0x08308526u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_78},
    {0x0830aff8u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_79},
    {0x08312c1cu,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_80},
    {0x08316f47u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_81},
    {0x0826da00u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_82},
    {0x08271270u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_83},
    {0x08132fe3u,7,{0x89,0x04,0x9d,0x10,0xa6,0xb8,0x08},(void*)gameplay_hook_84},
    {0x081330cfu,7,{0x89,0x04,0x9d,0x1c,0xa6,0xb8,0x08},(void*)gameplay_hook_85},
    {0x082d81beu,6,{0x89,0x43,0x64,0x83,0xc4,0x20},(void*)gameplay_hook_86},
    {0x0815d44cu,5,{0x55,0x89,0xe5,0x56,0x53},(void*)gameplay_hook_87},
    {0x0815d5e4u,7,{0x83,0xc4,0x20,0x5b,0x5e,0x5d,0xc3},(void*)gameplay_hook_88},
    {0x08204656u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_89},
    {0x082047cfu,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_90},
    {0x081f118au,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_91},
    {0x081f3597u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_92},
    {0x082ae7d1u,10,{0x89,0x42,0x20,0x80,0x3d,0x44,0xe6,0x4f,0x09,0x00},(void*)gameplay_hook_93},
    {0x0825d5beu,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_94},
    {0x0825d611u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_95},
    {0x08218774u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_96},
    {0x08218814u,5,{0x83,0xc4,0x08,0x5b,0x5e},(void*)gameplay_hook_97},
    {0x082f3840u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_98},
    {0x082f42ecu,5,{0x8d,0x65,0xf4,0x5b,0x5e},(void*)gameplay_hook_99},
    {0x081988ecu,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_100},
    {0x08198a2du,5,{0x8d,0x65,0xf4,0x5b,0x5e},(void*)gameplay_hook_101},
    {0x0810eef4u,6,{0x55,0x89,0xe5,0x8b,0x4d,0x08},(void*)gameplay_hook_102},
    {0x0810ef1fu,9,{0xd9,0x84,0x90,0x80,0x00,0x00,0x00,0x5d,0xc3},(void*)gameplay_hook_103},
    {0x0819a932u,5,{0x55,0x89,0xe5,0x56,0x53},(void*)gameplay_hook_104},
    {0x0819a96cu,5,{0x8d,0x65,0xf8,0x5b,0x5e},(void*)gameplay_hook_105},
    {0x08180522u,5,{0x55,0x89,0xe5,0x56,0x53},(void*)gameplay_hook_106},
    {0x081805b3u,5,{0x8d,0x65,0xf8,0x5b,0x5e},(void*)gameplay_hook_107},
    {0x081d2472u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_108},
    {0x081d2571u,5,{0x8d,0x65,0xf4,0x5b,0x5e},(void*)gameplay_hook_109},
    {0x0831445cu,5,{0x83,0xc4,0x10,0x84,0xc0},(void*)gameplay_hook_110},
    {0x080c81fau,7,{0x80,0xbe,0xc8,0x01,0x00,0x00,0x00},(void*)gameplay_hook_111},
    {0x080c8203u,7,{0xc6,0x86,0xc8,0x01,0x00,0x00,0x01},(void*)gameplay_hook_112},
    {0x080c8e2bu,7,{0x80,0xbe,0xc8,0x01,0x00,0x00,0x00},(void*)gameplay_hook_113},
    {0x080c8e38u,7,{0xc6,0x86,0xc8,0x01,0x00,0x00,0x00},(void*)gameplay_hook_114},
    {0x08314299u,6,{0xff,0xb5,0xec,0xfd,0xff,0xff},(void*)gameplay_hook_115},
    {0x0831461eu,7,{0xde,0xd9,0xdf,0xe0,0xf6,0xc4,0x05},(void*)gameplay_hook_116},
    {0x082f3f8du,5,{0x83,0xc4,0x30,0x3c,0x01},(void*)gameplay_hook_117},
    {0x082f3fe3u,5,{0x83,0xc4,0x20,0x85,0xc0},(void*)gameplay_hook_118},
    {0x0812ba04u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)gameplay_hook_119},
    {0x08134a0fu,8,{0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3},(void*)gameplay_hook_120},
    #include "native_gameplay_operand_sites.inc"
};
#define GP_SITE_COUNT (sizeof(gameplay_sites)/sizeof(gameplay_sites[0]))

static void gameplay_finalledger(FILE *f,const char *event) {
    fprintf(f,"{\"event\":\"%s\",\"scope\":",event);gameplay_context_json(f);
    fprintf(f,",\"presented_frame\":%lu,\"buffered_records\":%u,\"unfinished_calls\":%u,\"pressure_drains\":%lu,\"counts_consistent\":%s,\"log_write_error\":%s,\"refusal_counts\":{",gameplay_presented_frame,gameplay_count,gameplay_depth,gameplay_pressure_drains,gameplay_bool(gameplay_records==gameplay_logged+gameplay_count),gameplay_bool(gameplay_log&&ferror(gameplay_log)));
    for(unsigned i=0;i<8;i++)fprintf(f,"%s\"%s\":%lu",i?",":"",gameplay_issue_names[i],gameplay_issue_counts[i]);
    fputs("},\"unfinished_call_kinds\":[",f);
    for(unsigned i=0;i<gameplay_depth;i++)fprintf(f,"%s\"%s\"",i?",":"",gameplay_functions[gameplay_pending[i].kind].name);
    fputs("]}\n",f);
}
static void gameplay_install_refuse(const char *reason) {
    gameplay_disabled=1;gameplay_refusals++;
    fprintf(stderr,"[gameplay-trace] REFUSED: %s\n",reason);
    if(gameplay_log) {fprintf(gameplay_log,"{\"event\":\"installation_refused\",\"reason\":\"%s\"}\n",reason);
        gameplay_finalledger(gameplay_log,"trace_end");fclose(gameplay_log);gameplay_log=NULL;}
    _exit(2);
}
__attribute__((constructor)) static void install_gameplay_trace(void) {
    const char *enabled=getenv("SACRED_ROUTE_GAMEPLAY_TRACE");
    gameplay_requested=enabled&&!strcmp(enabled,"1");if(!gameplay_requested)return;
    const char *dir=getenv("SACRED_ROUTE_DIR");if(!dir||!*dir)gameplay_install_refuse("owned route directory required");
    long page=sysconf(_SC_PAGESIZE);if(page<=0||(page&(page-1)))gameplay_install_refuse("invalid page size");
    uintptr_t pages[GP_SITE_COUNT];unsigned page_count=0;
    unsigned char current[10];
    /* ALL checks precede writable-page/code mutation. */
    static const uintptr_t event_methods[4]={0x086499a4,0x0864999a,0x0865e7a2,0x0865e798};
    static const unsigned char event_constants[4]={7,35,6,34};
    static const uintptr_t event_vtables[2]={0x08727988,0x08727ca8};
    for(unsigned i=0;i<4;i++) {
        unsigned char signature[10]={0x55,0x89,0xe5,0xb8,event_constants[i],0,0,0,0x5d,0xc3};
        uint32_t method=0;
        if(!read_exact(event_vtables[i/2]+8+(i%2)*4,&method,4)||method!=event_methods[i]||
           !read_exact(method,current,10)||memcmp(current,signature,10))
            gameplay_install_refuse("game-owned event class/type constant binding mismatch");
    }
    for(unsigned i=0;i<GP_SITE_COUNT;i++) {
        const struct gameplay_site *s=&gameplay_sites[i];
        if(!read_exact(s->address,current,s->length)||memcmp(current,s->signature,s->length))gameplay_install_refuse("own-image source instruction signature mismatch");
        uintptr_t start=s->address&~((uintptr_t)page-1);
        if(((s->address+s->length-1)&~((uintptr_t)page-1))!=start)gameplay_install_refuse("source hook spans pages");
        unsigned j=0;while(j<page_count&&pages[j]!=start)j++;if(j==page_count)pages[page_count++]=start;
    }
    gameplay_events=mmap(NULL,sizeof(*gameplay_events)*GP_EVENT_CAP,PROT_READ|PROT_WRITE,
        MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
    if(gameplay_events==MAP_FAILED) {gameplay_events=NULL;gameplay_install_refuse("bounded event storage mapping");}
    char path[PATH_MAX];int n=snprintf(path,sizeof(path),"%s/gameplay-trace.jsonl",dir);
    if(n<0||(size_t)n>=sizeof(path))gameplay_install_refuse("log path overflow");
    gameplay_log=native_trace_open_exclusive(path);if(!gameplay_log)gameplay_install_refuse("exclusive trace log required");
    if(setvbuf(gameplay_log,gameplay_log_buffer,_IOFBF,sizeof(gameplay_log_buffer)))
        gameplay_install_refuse("preallocated trace stream buffer");
    for(unsigned i=0;i<page_count;i++)if(mprotect((void*)pages[i],(size_t)page,PROT_READ|PROT_WRITE))gameplay_install_refuse("temporary writable source page");
    for(unsigned i=0;i<GP_SITE_COUNT;i++) {
        const struct gameplay_site *s=&gameplay_sites[i];unsigned char jump[5];
        correction_jump(s->address,s->hook,jump);memcpy((void*)s->address,jump,5);
        if(s->length>5)memset((void*)(s->address+5),0x90,s->length-5);
    }
    for(unsigned i=0;i<page_count;i++) {
        __builtin___clear_cache((char*)pages[i],(char*)(pages[i]+page));
        if(mprotect((void*)pages[i],(size_t)page,PROT_READ|PROT_EXEC))gameplay_install_refuse("restore executable source page");
    }
    gameplay_thread=(pid_t)syscall(SYS_gettid);gameplay_installed=1;
    fputs("{\"event\":\"trace_installed\",\"scope\":",gameplay_log);gameplay_context_json(gameplay_log);
    fputs(",\"sites\":[",gameplay_log);
    for(unsigned i=0;i<GP_SITE_COUNT;i++)fprintf(gameplay_log,"%s%u",i?",":"",(unsigned)gameplay_sites[i].address);
    fputs("],\"hook_transparency\":\"PUSHFD/PUSHAD/CLD/aligned_FXSAVE/FXRSTOR/original_DF_and_errno\",\"protocol\":\"native_gameplay_trace.protocol.json\",\"byte_provenance\":\"native_gameplay_trace.sites.json\"}\n",gameplay_log);fflush(gameplay_log);
}
__attribute__((destructor)) static void gameplay_trace_end(void) {
    if(!gameplay_log)return;
    gameplay_drain();gameplay_finalledger(gameplay_log,"trace_end");fclose(gameplay_log);gameplay_log=NULL;
    if(gameplay_events) {munmap(gameplay_events,sizeof(*gameplay_events)*GP_EVENT_CAP);gameplay_events=NULL;}
}
#undef GP_EVENT_CAP
#undef GP_DEPTH_CAP
#undef GP_ART_CAP
#undef GP_MOD_CAP
#undef GP_GLOW_CAP
#undef GP_CALLBACK_CAP
#undef GP_RECORD_CAP
#undef GP_OPERAND_CAP
#undef GP_OPERAND_BYTES
#undef GP_FUNCTION_COUNT
#undef GP_SITE_COUNT
