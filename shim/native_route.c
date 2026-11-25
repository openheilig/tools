/* Native-route observer for the owned LGP 1.0.02 oracle.
 * Read-only game-state samples at autopilot's presented-frame capture point.
 * Fixed globals/layouts: research describes the owning manager/table joins;
 * no native getters are invoked (several allocate or repair references).
 * SACRED_ORACLE_HOME isolates passwd-based LGP userdata, not game rules.
 * SACRED_ROUTE_DIR is an existing caller-owned private directory.
 * The launcher must verify the exact live ELF hash before using these offsets.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <limits.h>
#include <pwd.h>
#include <sys/types.h>
#include <sys/uio.h>
#include <sys/syscall.h>
#include <unistd.h>

struct passwd *getpwuid(uid_t uid) {
    static struct passwd *(*real_getpwuid)(uid_t);
    static __thread struct passwd owned;
    if (!real_getpwuid) real_getpwuid = dlsym(RTLD_NEXT, "getpwuid");
    if (!real_getpwuid) return NULL;
    struct passwd *result = real_getpwuid(uid);
    const char *home = getenv("SACRED_ORACLE_HOME");
    if (!result || uid != geteuid() || !home || !*home) return result;
    owned = *result;
    owned.pw_dir = (char *)home;
    return &owned;
}

static int read_exact(uintptr_t address, void *dst, size_t length) {
    if (!address || !length || length > UINTPTR_MAX - address) return 0;
    struct iovec local = {dst, length}, remote = {(void *)address, length};
    return syscall(SYS_process_vm_readv, getpid(), &local, 1, &remote, 1, 0) == (ssize_t)length;
}
static uint32_t u32(const unsigned char *p, size_t offset) {
    uint32_t value; memcpy(&value, p + offset, sizeof(value)); return value;
}
static uint16_t u16(const unsigned char *p, size_t offset) {
    uint16_t value; memcpy(&value, p + offset, sizeof(value)); return value;
}
struct vector { uint32_t begin, end, capacity; };
static int vector_at(uintptr_t address, struct vector *v, uint32_t stride, uint32_t limit) {
    return read_exact(address, v, sizeof(*v)) && v->begin && v->begin <= v->end && v->end <= v->capacity &&
        (v->end - v->begin) % stride == 0 && (v->end - v->begin) / stride <= limit;
}
static int actor_at(const struct vector *v, uint32_t ref, uint32_t *address, unsigned char *raw, size_t length) {
    if (!ref || ref >= (v->end - v->begin) / 4 || !read_exact(v->begin + ref * 4, address, 4) || !*address) return 0;
    return read_exact(*address, raw, length) && u32(raw, 12) == ref;
}
static float world_to_cell;
static void position_json(FILE *f, const unsigned char *raw) {
    /* 0x080d6154 FILD signed world coordinates, FMUL the native float at
     * 0x086d7164, then FISTP with rounding toward zero. Keep that operation.
     * byte36 is a support-chain ordinal, not physical height.
     */
    int32_t x=(int32_t)u32(raw,28),y=(int32_t)u32(raw,32);
    int32_t cx=(int32_t)((long double)x*world_to_cell),cy=(int32_t)((long double)y*world_to_cell);
    fprintf(f,"{\"cached_sector\":%u,\"world_x\":%d,\"world_y\":%d,\"cell_x\":%d,\"cell_y\":%d,\"support_state\":%u}",u16(raw,24),x,y,cx,cy,raw[36]);
}
static void actor_json(FILE *f, uint32_t address, const unsigned char *raw) {
    uint32_t flags=u32(raw,20),relation=u32(raw,44);
    fprintf(f,"{\"address\":%u,\"ref\":%u,\"type\":%u,\"flags\":%u,\"position\":",address,u32(raw,12),u32(raw,16),flags);
    position_json(f,raw);
    fprintf(f,",\"owner_ref\":%u,\"support_ref\":%u,\"motion\":%u,\"active\":[%u,%u,%u],\"dialogue_index\":%u,\"native_state\":{\"state252\":%u,\"substate254\":%u,\"state336\":%u,\"substate338\":%u},\"worn_refs\":[",
        flags&0x400?relation:0,flags&0x400?0:relation,u32(raw,100),u32(raw,72),u32(raw,76),u32(raw,80),u32(raw,581),u16(raw,252),u16(raw,254),u16(raw,336),u16(raw,338));
    /* 0x081a98be / 0x081aa9da: 19 refs; hands 12/13, linked creature 18. */
    for (uint32_t slot=0;slot<19;slot++) fprintf(f,"%s%u",slot?",":"",u32(raw,420+slot*4));
    fprintf(f,"]}");
}
static void stats_json(FILE *f, const unsigned char *raw) {
    /* 0x081f118a eases cached toward live; 0x081fac30 stores live.
     * This boolean reproduces 0x0819aa32, not a cached-HP heuristic.
     */
    fprintf(f,"{\"level\":%u,\"xp\":%u,\"currency\":%u,\"hp_cached\":%d,\"hp_max\":%d,\"hp_live\":%d,\"alive_predicate\":%s}",
        u16(raw,1022),u32(raw,948),u32(raw,1006),(int32_t)u32(raw,1224),(int32_t)u32(raw,1228),(int32_t)u32(raw,1232),
        u16(raw,252)!=9 && u16(raw,336)!=6 && u32(raw,1232)!=0?"true":"false");
}
static int relevant_quest(uint32_t id) { return id == 1 || id == 9 || id == 11; }
static const char *vars[] = {"09","10","09gruppe","PoolDLG","40","atmos10"};
static int wanted_var(const unsigned char *raw, const char **name) {
    for (size_t i=0;i<sizeof(vars)/sizeof(vars[0]);i++) {
        size_t length = strlen(vars[i]);
        if (!memcmp(raw,vars[i],length) && !raw[length]) { *name=vars[i]; return 1; }
    }
    return 0;
}

enum { ITEM_CAP=4096, FOLLOWED_REF_CAP=8192, TOT1_CAP=64, MODIFIER_CAP=16 };
enum { READ_ISSUE=1, LAYOUT_ISSUE=2, CAP_ISSUE=4, IDENTITY_ISSUE=8 };
struct identity { uint32_t ref, address, type; };
struct sample_refs {
    struct identity entries[FOLLOWED_REF_CAP];
    uint32_t count, issues;
};
struct inventory_capture {
    uint32_t root;
    unsigned char raw[4480];
    struct { uint32_t ref, slot; } carried[256];
    uint32_t carried_count;
    int available;
};
struct retained_actor {
    struct identity identity;
    long first_seen_ms;
    unsigned long first_seen_frame;
};
static struct retained_actor retained_tot1[TOT1_CAP];
static uint32_t retained_tot1_count;
static int retained_tot1_overflow;

static int remember_ref(struct sample_refs *sample, uint32_t ref, uint32_t address, uint32_t type) {
    if (sample->count==FOLLOWED_REF_CAP) { sample->issues|=CAP_ISSUE; return 0; }
    sample->entries[sample->count++] = (struct identity){ref,address,type};
    return 1;
}
static int observe_actor(const struct vector *objects, struct sample_refs *sample, uint32_t ref,
                         uint32_t *address, unsigned char *raw, size_t length) {
    if (!actor_at(objects,ref,address,raw,length)) { sample->issues|=READ_ISSUE; return 0; }
    return remember_ref(sample,ref,*address,u32(raw,16));
}
static int revalidate_refs(const struct vector *objects, struct sample_refs *sample) {
    int valid=1;
    for (uint32_t index=0;index<sample->count;index++) {
        const struct identity *identity=&sample->entries[index];
        uint32_t address=0; unsigned char raw[24];
        if (!actor_at(objects,identity->ref,&address,raw,sizeof(raw)) ||
            address!=identity->address || u32(raw,16)!=identity->type) {
            sample->issues|=IDENTITY_ISSUE; valid=0;
        }
    }
    return valid;
}
static int descriptor_at(uint32_t root, uint32_t type, unsigned char *raw, struct sample_refs *sample) {
    /* 0x08136218 / 0x081365c0 / 0x08136782: 128-byte owning rows,
     * types 1..32351, flags at row+0, family at row+46.
     */
    if (!root || !type || type>32351 || 16+type*128+47>UINTPTR_MAX-root) {
        sample->issues|=LAYOUT_ISSUE; return 0;
    }
    if (!read_exact(root+16+type*128,raw,47)) { sample->issues|=READ_ISSUE; return 0; }
    return 1;
}
static int item_family(unsigned char family) {
    /* Factory 0x0816a194 and each constructor prove the cItemBase prefix.
     * Family 27 has a larger tail (0x0834a40a), but the same base layout.
     * In particular, family 16 is not a blanket gold classification.
     */
    switch (family) {
        case 5: case 6: case 7: case 8: case 9: case 13: case 15: case 16:
        case 17: case 18: case 19: case 20: case 21: case 22: case 23: case 24:
        case 25: case 26: case 27: case 28: case 29: case 30: case 31: case 33:
            return 1;
        case 1: case 2: case 3: case 4: case 10: case 11: case 12: case 14:
        case 32: case 34:
            return 0;
        default: return -1;
    }
}
static int item_json(FILE *f, const struct vector *objects, struct sample_refs *sample, uint32_t ref) {
    uint32_t address=0; unsigned char item[24];
    int resolved=observe_actor(objects,sample,ref,&address,item,sizeof(item));
    fprintf(f,"\"ref\":%u,\"item\":",ref);
    if (resolved) fprintf(f,"{\"address\":%u,\"ref\":%u,\"type\":%u,\"flags\":%u}",address,u32(item,12),u32(item,16),u32(item,20));
    else fprintf(f,"null");
    return resolved;
}
static int inventory_json(FILE *f, const struct vector *objects, struct sample_refs *sample,
                          uint32_t hero_ref, struct inventory_capture *capture) {
    /* Read the existing root, never call allocating singleton 0x083477cc.
     * 0x08347858 selects one of 32 entries; owner+4448 checks the join.
     */
    unsigned char *raw=capture->raw;
    if (hero_ref>=32 || !read_exact(0x08bb4594,&capture->root,4) || !capture->root ||
        hero_ref*4480>UINTPTR_MAX-capture->root || sizeof(capture->raw)>UINTPTR_MAX-(capture->root+hero_ref*4480) ||
        !read_exact(capture->root+hero_ref*4480,raw,sizeof(capture->raw)) || u16(raw,4448)!=hero_ref) {
        sample->issues|=READ_ISSUE; fprintf(f,"null"); return 0;
    }
    capture->available=1;
    capture->carried_count=0;
    fprintf(f,"{\"slot\":%u,\"owner_ref\":%u,\"headers\":[%u,%u,%u,%u,%u,%u],\"selected_weapon_set\":%u,\"selected_action_slot\":%u,\"action_bank\":%u,\"scalar4456\":%u,\"carried\":[",
        hero_ref,u16(raw,4448),u16(raw,4444),u16(raw,4446),u16(raw,4448),u16(raw,4450),u16(raw,4452),u16(raw,4454),
        u16(raw,3416),u16(raw,3418),(u16(raw,4450)&2)!=0,u32(raw,4456));
    int valid=1,comma=0;
    for (uint32_t slot=0;slot<256;slot++) {
        uint32_t ref=u32(raw,24+slot*12);
        if (!ref) continue;
        capture->carried[capture->carried_count].ref=ref;
        capture->carried[capture->carried_count++].slot=slot;
        fprintf(f,"%s{\"slot\":%u,\"slot_flags\":%u,\"width\":%u,\"height\":%u,\"cached_type\":%u,",comma++?",":"",slot,raw[28+slot*12],raw[29+slot*12],raw[30+slot*12],u16(raw,32+slot*12));
        if (!item_json(f,objects,sample,ref)) valid=0;
        fprintf(f,"}");
    }
    fprintf(f,"],\"hand_sets\":["); comma=0;
    for (uint32_t set=0;set<5;set++) for (uint32_t hand=0;hand<2;hand++) {
        uint32_t offset=3096+set*24+hand*12,ref=u32(raw,offset);
        if (!ref) continue;
        fprintf(f,"%s{\"set\":%u,\"hand\":%u,\"slot_flags\":%u,\"width\":%u,\"height\":%u,\"cached_type\":%u,",comma++?",":"",set,hand,raw[offset+4],raw[offset+5],raw[offset+6],u16(raw,offset+8));
        if (!item_json(f,objects,sample,ref)) valid=0;
        fprintf(f,"}");
    }
    /* 0x0833ec66 writes ten 20-byte action descriptors, not item refs.
     * 0x0833fa10 / 0x083404a4 establish the two u16 selection indices.
     * +4456 remains raw merchant-selection context, not a currency pool.
     */
    fprintf(f,"],\"action_slots\":["); comma=0;
    for (uint32_t slot=0;slot<5;slot++) for (uint32_t bank=0;bank<2;bank++) {
        uint32_t offset=3216+slot*40+bank*20;
        fprintf(f,"%s{\"slot\":%u,\"bank\":%u,\"kind\":%u,\"aux\":%u,\"payload\":[%u,%u,%u,%u]}",
            comma++?",":"",slot,bank,u16(raw,offset),u16(raw,offset+2),u32(raw,offset+4),u32(raw,offset+8),u32(raw,offset+12),u32(raw,offset+16));
    }
    fprintf(f,"]}");
    return valid;
}
static void bytes_json(FILE *f, const unsigned char *raw, size_t length) {
    static const char hex[]="0123456789abcdef";
    fputc('"',f);
    for (size_t index=0;index<length;index++) { fputc(hex[raw[index]>>4],f); fputc(hex[raw[index]&15],f); }
    fputc('"',f);
}
static int modifiers_json(FILE *f, uint32_t address, const unsigned char *raw, struct sample_refs *sample) {
    /* 0x0834f94e initializes the vector at +256; 0x08350bac indexes
     * 130-byte rows from begin+256/end+260. 0x086928c4 initializes all
     * three pointers to zero. Read bytes only: the native getter mutates.
     */
    struct vector modifiers={u32(raw,256),u32(raw,260),u32(raw,264)};
    if (modifiers.begin>modifiers.end || modifiers.end>modifiers.capacity ||
        (!modifiers.begin && (modifiers.end || modifiers.capacity)) ||
        (modifiers.end-modifiers.begin)%130 || (modifiers.capacity-modifiers.begin)%130) {
        sample->issues|=LAYOUT_ISSUE; fprintf(f,"null"); return 0;
    }
    uint32_t count=(modifiers.end-modifiers.begin)/130;
    if (count>MODIFIER_CAP) { sample->issues|=CAP_ISSUE; fprintf(f,"null"); return 0; }
    fprintf(f,"[");
    int valid=1;
    for (uint32_t index=0;index<count;index++) {
        unsigned char row[130],after[130];
        if (!read_exact(modifiers.begin+index*130,row,sizeof(row))) {
            sample->issues|=READ_ISSUE; valid=0; fprintf(f,"%snull",index?",":""); break;
        }
        fprintf(f,"%s",index?",":""); bytes_json(f,row,sizeof(row));
        if (!read_exact(modifiers.begin+index*130,after,sizeof(after)) || memcmp(row,after,sizeof(row))) {
            sample->issues|=IDENTITY_ISSUE; valid=0;
        }
    }
    struct vector after;
    if (!read_exact(address+256,&after,sizeof(after)) || memcmp(&modifiers,&after,sizeof(after))) {
        sample->issues|=IDENTITY_ISSUE; valid=0;
    }
    fprintf(f,"]");
    return valid;
}
static int item_census_json(FILE *f, const struct vector *objects, struct sample_refs *sample,
                            uint32_t descriptor_root, uint32_t hero_ref, const unsigned char *hero,
                            const struct inventory_capture *inventory) {
    uint32_t count=0,scanned=0,failures=0; int comma=0,valid=1;
    uint32_t slots=(objects->end-objects->begin)/4;
    fprintf(f,"{\"scope\":\"all_cItemBase_instances_in_manager\",\"item_cap\":%u,\"modifier_cap\":%u,\"descriptor_root\":%u,\"items\":[",ITEM_CAP,MODIFIER_CAP,descriptor_root);
    /* Discovery retains even destroyed/off-world instances, not just new refs
     * or nearby objects. World/carried/equipped predicates are separate joins.
     */
    for (uint32_t ref=1;ref<slots;ref++) {
        uint32_t address=0; unsigned char header[24],descriptor[47];
        scanned=ref;
        if (!read_exact(objects->begin+ref*4,&address,4)) {
            sample->issues|=READ_ISSUE; valid=0; failures++;
            fprintf(f,"%s{\"ref\":%u,\"qualified\":false,\"reason\":\"unreadable_manager_slot\"}",comma++?",":"",ref); continue;
        }
        if (!address) continue;
        if (!observe_actor(objects,sample,ref,&address,header,sizeof(header)) ||
            !descriptor_at(descriptor_root,u32(header,16),descriptor,sample)) {
            valid=0; failures++;
            fprintf(f,"%s{\"ref\":%u,\"address\":%u,\"qualified\":false,\"reason\":\"unresolved_identity_or_descriptor\"}",comma++?",":"",ref,address); continue;
        }
        int family=item_family(descriptor[46]);
        if (!family) continue;
        if (family<0) {
            sample->issues|=LAYOUT_ISSUE; valid=0; failures++;
            fprintf(f,"%s{\"ref\":%u,\"type\":%u,\"family\":%u,\"qualified\":false,\"reason\":\"unsupported_family\"}",comma++?",":"",ref,u32(header,16),descriptor[46]); continue;
        }
        if (count==ITEM_CAP) { sample->issues|=CAP_ISSUE; valid=0; failures++; break; }
        count++;
        unsigned char raw[484],after[484],descriptor_after[47];
        if (!read_exact(address,raw,sizeof(raw)) || u32(raw,12)!=ref || u32(raw,16)!=u32(header,16)) {
            sample->issues|=READ_ISSUE; valid=0; failures++;
            fprintf(f,"%s{\"ref\":%u,\"address\":%u,\"qualified\":false,\"reason\":\"unreadable_or_changed_item_base\"}",comma++?",":"",ref,address); continue;
        }
        uint32_t flags=u32(raw,20),relationship=u32(raw,44),owner=u32(raw,480);
        int tagged=(flags&0x400)!=0,carried=0,equipped=0,slot_comma=0;
        int position_nonzero=u16(raw,24)||u32(raw,28)||u32(raw,32)||raw[36];
        /* +44 without tag 0x400 may be world support, not actor ownership.
         * Ground candidate is conservative, not proof of native pickup
         * acceptance or of generation by a particular victim.
         */
        int ground=position_nonzero && !(flags&(0x2|0x10|0x20|0x400)) && !owner && !(u32(descriptor,0)&(1u<<22));
        fprintf(f,"%s{\"ref\":%u,\"address\":%u,\"type\":%u,\"family\":%u,\"descriptor_flags\":%u,\"flags\":%u,\"position\":",comma++?",":"",ref,address,u32(raw,16),descriptor[46],u32(descriptor,0),flags);
        position_json(f,raw);
        fprintf(f,",\"relationship44\":%u,\"ownership_tag400\":%s,\"container52\":%u,\"inventory_owner480\":%u,\"destroyed\":%s,\"vanishing\":%s,\"offworld\":%s,\"position_nonzero\":%s,\"ground_candidate\":%s,\"hero_carried_slots\":[",
            relationship,tagged?"true":"false",u32(raw,52),owner,flags&0x10?"true":"false",flags&0x20?"true":"false",flags&2?"true":"false",position_nonzero?"true":"false",ground?"true":"false");
        if (inventory->available) for (uint32_t index=0;index<inventory->carried_count;index++) {
            if (inventory->carried[index].ref!=ref) continue;
            fprintf(f,"%s%u",slot_comma++?",":"",inventory->carried[index].slot);
            if (owner==hero_ref) carried=1;
        }
        fprintf(f,"],\"hero_worn_slots\":["); slot_comma=0;
        for (uint32_t slot=0;slot<19;slot++) {
            if (u32(hero,420+slot*4)!=ref) continue;
            fprintf(f,"%s%u",slot_comma++?",":"",slot);
            if (slot<18 && tagged && relationship==hero_ref) equipped=1;
        }
        fprintf(f,"],\"carried_join\":%s,\"equipped_join\":%s,\"instance_block280\":",carried?"true":"false",equipped?"true":"false");
        bytes_json(f,raw+280,130);
        fprintf(f,",\"modifier_vector\":[%u,%u,%u],\"modifiers\":",u32(raw,256),u32(raw,260),u32(raw,264));
        int item_valid=modifiers_json(f,address,raw,sample);
        if (!read_exact(address,after,sizeof(after)) || memcmp(raw,after,sizeof(raw)) ||
            !descriptor_at(descriptor_root,u32(raw,16),descriptor_after,sample) || memcmp(descriptor,descriptor_after,sizeof(descriptor))) {
            sample->issues|=IDENTITY_ISSUE; item_valid=0;
        }
        fprintf(f,",\"qualified\":%s}",item_valid?"true":"false");
        if (!item_valid) { valid=0; failures++; }
    }
    fprintf(f,"],\"captured\":%u,\"scanned_ref_slots\":%u,\"failures\":%u,\"complete\":%s}",count,scanned,failures,valid && scanned+1==slots?"true":"false");
    return valid && scanned+1==slots;
}

static int creature_at(const struct vector *objects, struct sample_refs *sample, uint32_t descriptor_root,
                       uint32_t ref, uint32_t *address, unsigned char *raw) {
    unsigned char header[24],descriptor[47];
    if (!actor_at(objects,ref,address,header,sizeof(header))) { sample->issues|=READ_ISSUE; return 0; }
    if (!descriptor_at(descriptor_root,u32(header,16),descriptor,sample)) return 0;
    if (descriptor[46]!=2 && descriptor[46]!=3 && descriptor[46]!=32) {
        sample->issues|=LAYOUT_ISSUE; return 0;
    }
    if (!observe_actor(objects,sample,ref,address,raw,1236)) return 0;
    if (u32(raw,16)!=u32(header,16)) { sample->issues|=IDENTITY_ISSUE; return 0; }
    return 1;
}
static FILE *frame_clock;

/* 83D012E owns the clock object; 83D0214 updates these four fields together.
 * This samples without invoking the getter or changing the clock. One sample
 * per swap, with tick gaps left visible rather than interpolated.
 */
void sacred_route_clock(long actual_ms, unsigned long frame, unsigned long completed_steps,
                        unsigned long queued_events, unsigned long delivered_events) {
    uint32_t clock = 0;
    unsigned char raw[36];
    if (!read_exact(0x094bdf78, &clock, sizeof(clock)) ||
        !read_exact(clock ? clock + 16 : 0, raw, sizeof(raw))) return;
    int64_t stamp, frequency, interval;
    memcpy(&stamp, raw, sizeof(stamp));
    memcpy(&frequency, raw + 16, sizeof(frequency));
    memcpy(&interval, raw + 24, sizeof(interval));
    if (stamp <= 0 || frequency != 1000) return;
    if (!frame_clock) {
        frame_clock = fopen(getenv("SACRED_ROUTE_CLOCK"), "wx");
        if (!frame_clock) {
            fprintf(stderr, "[native-route] exclusive frame clock open failed\n");
            _exit(2);
        }
    }
    fprintf(frame_clock, "%lu\t%ld\t%u\t%lld\t%lld\t%lu\t%lu\t%lu\n",
            frame, actual_ms, u32(raw, 32), (long long)stamp, (long long)interval,
            completed_steps, queued_events, delivered_events);
}

void sacred_route_snapshot(long wanted_ms, long actual_ms, unsigned long frame, unsigned long completed_steps, unsigned long queued_events, unsigned long delivered_events) {
    if (frame_clock && fflush(frame_clock) != 0) {
        fprintf(stderr, "[native-route] frame clock flush failed\n");
        _exit(2);
    }
    const char *dir = getenv("SACRED_ROUTE_DIR");
    if (!dir || !*dir) return;
    char path[PATH_MAX];
    int size = snprintf(path,sizeof(path),"%s/state-%ld.json",dir,wanted_ms);
    if (size < 0 || (size_t)size >= sizeof(path)) return;
    FILE *f = fopen(path,"wx");
    if (!f) { fprintf(stderr,"[native-route] exclusive state open failed: %s\n",path); return; }
    uint32_t game=0,manager=0,hero_ref=0,hero_address=0,descriptor_root=0;
    struct vector objects,definitions,variables,quests,journal,callbacks;
    struct sample_refs sample;
    sample.count=0; sample.issues=0;
    struct inventory_capture inventory;
    inventory.root=0; inventory.available=0;
    unsigned char hero[1236];
    int valid = queued_events==delivered_events && read_exact(0x086d7164,&world_to_cell,sizeof(world_to_cell)) && world_to_cell>0.0f && world_to_cell<1.0f &&
        read_exact(0x094fe640,&game,4) && game && read_exact(game+24,&hero_ref,4) &&
        read_exact(0x08b89240,&manager,4) && manager && vector_at(manager+4,&objects,4,65536) &&
        observe_actor(&objects,&sample,hero_ref,&hero_address,hero,sizeof(hero)) && u32(hero,16)==1 &&
        read_exact(0x08b8ad60,&descriptor_root,4) && descriptor_root &&
        vector_at(0x08ba8c00+30044,&definitions,80,4096) && vector_at(0x08ba8c00+30032,&variables,36,65536) &&
        vector_at(0x08b8b378,&quests,292,4096) && vector_at(0x08ba8c00+1060,&journal,372,4096) &&
        vector_at(0x08ba8c00+856,&callbacks,68,65536);
    fprintf(f,"{\"schema\":2,\"wanted_ms\":%ld,\"actual_ms\":%ld,\"frame\":%lu,\"input\":{\"completed_steps\":%lu,\"queued_events\":%lu,\"delivered_events\":%lu},\"valid\":%s",wanted_ms,actual_ms,frame,completed_steps,queued_events,delivered_events,valid?"true":"false");
    if (!valid) { fprintf(f,",\"qualified\":false,\"stable_roots\":false,\"reason\":\"undrained input, native roots, vector or hero identity unavailable\"}\n"); fclose(f); return; }
    fprintf(f,",\"game\":%u,\"manager\":%u,\"object_count\":%u,\"hero\":",game,manager,(objects.end-objects.begin)/4);
    actor_json(f,hero_address,hero);
    fprintf(f,",\"hero_raw_stats\":"); stats_json(f,hero);
    fprintf(f,",\"hero_worn\":["); int comma=0;
    for (uint32_t slot=0;slot<19;slot++) {
        uint32_t ref=u32(hero,420+slot*4);
        if (!ref) continue;
        fprintf(f,"%s{\"slot\":%u,",comma++?",":"",slot);
        if (!item_json(f,&objects,&sample,ref)) valid=0;
        fprintf(f,"}");
    }
    fprintf(f,"],\"inventory\":");
    if (!inventory_json(f,&objects,&sample,hero_ref,&inventory)) valid=0;
    fprintf(f,",\"dialogues\":["); comma=0;
    unsigned char row[372];
    for (uint32_t index=0;index<(definitions.end-definitions.begin)/80;index++) {
        if (!read_exact(definitions.begin+index*80,row,80)) { sample.issues|=READ_ISSUE; valid=0; break; }
        const char *name = !memcmp(row+4,"auftrag10\0",10)?"auftrag10":(!memcmp(row+4,"auftrag09\0",10)?"auftrag09":NULL);
        if (!name) continue;
        uint32_t ref=u32(row,76),address=0; unsigned char actor[585];
        int resolved=ref && observe_actor(&objects,&sample,ref,&address,actor,sizeof(actor));
        int bound=resolved && u32(actor,581)==index && u32(actor,16)==679;
        fprintf(f,"%s{\"index\":%u,\"name\":\"%s\",\"procedure\":%u,\"state\":%u,\"ref\":%u,\"round_trip\":%s,\"actor\":",comma++?",":"",index,name,u32(row,68),u32(row,72),ref,bound?"true":"false");
        if (resolved) actor_json(f,address,actor); else fprintf(f,"null");
        fprintf(f,"}");
        if (ref && !bound) { sample.issues|=IDENTITY_ISSUE; valid=0; }
    }
    fprintf(f,"],\"variables\":["); comma=0;
    for (uint32_t index=0;index<(variables.end-variables.begin)/36;index++) {
        if (!read_exact(variables.begin+index*36,row,36)) { sample.issues|=READ_ISSUE; valid=0; break; }
        const char *name;
        if (wanted_var(row,&name)) fprintf(f,"%s{\"index\":%u,\"name\":\"%s\",\"value\":%u}",comma++?",":"",index,name,u32(row,32));
    }
    fprintf(f,"],\"quests\":["); comma=0;
    for (uint32_t index=0;index<(quests.end-quests.begin)/292;index++) {
        if (!read_exact(quests.begin+index*292,row,292)) { sample.issues|=READ_ISSUE; valid=0; break; }
        if (relevant_quest(u32(row,0))) fprintf(f,"%s{\"index\":%u,\"id\":%u,\"flags\":%u,\"hooks\":[%u,%u,%u,%u,%u]}",comma++?",":"",index,u32(row,0),u32(row,288),u32(row,268),u32(row,272),u32(row,276),u32(row,280),u32(row,284));
    }
    fprintf(f,"],\"journal\":["); comma=0;
    for (uint32_t index=0;index<(journal.end-journal.begin)/372;index++) {
        if (!read_exact(journal.begin+index*372,row,372)) { sample.issues|=READ_ISSUE; valid=0; break; }
        if (relevant_quest(u32(row,8))) fprintf(f,"%s{\"index\":%u,\"category\":%u,\"status\":%u,\"id\":%u,\"x\":%u,\"y\":%u}",comma++?",":"",index,u32(row,0),u32(row,4),u32(row,8),u32(row,16),u32(row,20));
    }
    /* 0x082527a4 removes the death callback before 0x0825e21e executes it.
     * Retain observed identities independently; never invent an initial six
     * or claim that a first capture after objective progress was complete.
     */
    struct retained_actor pending[TOT1_CAP];
    uint32_t pending_count=retained_tot1_count;
    if (pending_count) memcpy(pending,retained_tot1,pending_count*sizeof(pending[0]));
    int pending_overflow=retained_tot1_overflow;
    int callbacks_valid=1;
    fprintf(f,"],\"death_callbacks\":["); comma=0;
    for (uint32_t index=0;index<(callbacks.end-callbacks.begin)/68;index++) {
        if (!read_exact(callbacks.begin+index*68,row,68)) { sample.issues|=READ_ISSUE; callbacks_valid=0; valid=0; break; }
        if (memcmp(row+4,"tot1\0",5)) continue;
        uint32_t ref=u32(row,0),address=0; unsigned char actor[1236];
        int resolved=creature_at(&objects,&sample,descriptor_root,ref,&address,actor);
        fprintf(f,"%s{\"index\":%u,\"procedure\":\"tot1\",\"ref\":%u,\"actor\":",comma++?",":"",index,ref);
        if (resolved) {
            actor_json(f,address,actor);
            fprintf(f,",\"stats\":"); stats_json(f,actor);
            uint32_t retained=0;
            while (retained<pending_count && !(pending[retained].identity.ref==ref &&
                pending[retained].identity.address==address && pending[retained].identity.type==u32(actor,16))) retained++;
            if (retained==pending_count) {
                if (pending_count==TOT1_CAP) { pending_overflow=1; sample.issues|=CAP_ISSUE; valid=0; }
                else pending[pending_count++] = (struct retained_actor){{ref,address,u32(actor,16)},wanted_ms,frame};
            }
        } else { fprintf(f,"null"); callbacks_valid=0; valid=0; }
        fprintf(f,"}");
    }
    fprintf(f,"],\"tot1_actors\":{\"capture_cap\":%u,\"origin_completeness\":\"unknown\",\"overflow\":%s,\"actors\":[",TOT1_CAP,pending_overflow?"true":"false");
    for (uint32_t index=0;index<pending_count;index++) {
        const struct retained_actor *retained=&pending[index];
        uint32_t address=0; unsigned char actor[1236];
        int resolved=creature_at(&objects,&sample,descriptor_root,retained->identity.ref,&address,actor);
        int match=resolved && address==retained->identity.address && u32(actor,16)==retained->identity.type;
        fprintf(f,"%s{\"ref\":%u,\"bound_address\":%u,\"bound_type\":%u,\"first_seen_ms\":%ld,\"first_seen_frame\":%lu,\"identity_match\":%s,\"actor\":",
            index?",":"",retained->identity.ref,retained->identity.address,retained->identity.type,retained->first_seen_ms,retained->first_seen_frame,match?"true":"false");
        if (match) { actor_json(f,address,actor); fprintf(f,",\"stats\":"); stats_json(f,actor); }
        else { fprintf(f,"null"); sample.issues|=IDENTITY_ISSUE; valid=0; }
        fprintf(f,"}");
    }
    fprintf(f,"]},\"item_census\":");
    if (!item_census_json(f,&objects,&sample,descriptor_root,hero_ref,hero,&inventory)) valid=0;
    int refs_stable=revalidate_refs(&objects,&sample);
    uint32_t game_after=0,manager_after=0,hero_ref_after=0,inventory_after=0,descriptor_after=0;
    struct vector objects_after,definitions_after,variables_after,quests_after,journal_after,callbacks_after;
    unsigned char hero_after[1236],inventory_raw_after[4480];
    int roots_stable = read_exact(0x094fe640,&game_after,4) && game_after==game &&
        read_exact(game+24,&hero_ref_after,4) && hero_ref_after==hero_ref &&
        read_exact(0x08b89240,&manager_after,4) && manager_after==manager &&
        read_exact(manager+4,&objects_after,sizeof(objects_after)) && !memcmp(&objects,&objects_after,sizeof(objects)) &&
        read_exact(0x08b8ad60,&descriptor_after,4) && descriptor_after==descriptor_root &&
        read_exact(0x08ba8c00+30044,&definitions_after,sizeof(definitions_after)) && !memcmp(&definitions,&definitions_after,sizeof(definitions)) &&
        read_exact(0x08ba8c00+30032,&variables_after,sizeof(variables_after)) && !memcmp(&variables,&variables_after,sizeof(variables)) &&
        read_exact(0x08b8b378,&quests_after,sizeof(quests_after)) && !memcmp(&quests,&quests_after,sizeof(quests)) &&
        read_exact(0x08ba8c00+1060,&journal_after,sizeof(journal_after)) && !memcmp(&journal,&journal_after,sizeof(journal)) &&
        read_exact(0x08ba8c00+856,&callbacks_after,sizeof(callbacks_after)) && !memcmp(&callbacks,&callbacks_after,sizeof(callbacks)) &&
        read_exact(0x08bb4594,&inventory_after,4) && inventory_after==inventory.root &&
        read_exact(hero_address,hero_after,sizeof(hero_after)) && !memcmp(hero,hero_after,sizeof(hero)) &&
        inventory.available && read_exact(inventory.root+hero_ref*4480,inventory_raw_after,sizeof(inventory_raw_after)) &&
        !memcmp(inventory.raw,inventory_raw_after,sizeof(inventory.raw));
    if (!roots_stable) sample.issues|=IDENTITY_ISSUE;
    if (pending_overflow) sample.issues|=CAP_ISSUE;
    valid = valid && roots_stable && refs_stable && !sample.issues;
    /* An unrelated census qualification failure must not discard a
     * source-validated callback identity before its native row is removed.
     */
    if (callbacks_valid && roots_stable && refs_stable && !pending_overflow) {
        if (pending_count>retained_tot1_count)
            memcpy(retained_tot1+retained_tot1_count,pending+retained_tot1_count,(pending_count-retained_tot1_count)*sizeof(pending[0]));
        retained_tot1_count=pending_count;
    }
    if (pending_overflow) retained_tot1_overflow=1;
    fprintf(f,",\"followed_ref_cap\":%u,\"followed_ref_count\":%u,\"issues\":{\"unresolved_or_short_read\":%s,\"unsupported_layout\":%s,\"capture_overflow\":%s,\"identity_changed\":%s},\"qualified\":%s,\"stable_roots\":%s}\n",
        FOLLOWED_REF_CAP,sample.count,sample.issues&READ_ISSUE?"true":"false",sample.issues&LAYOUT_ISSUE?"true":"false",
        sample.issues&CAP_ISSUE?"true":"false",sample.issues&IDENTITY_ISSUE?"true":"false",valid?"true":"false",valid?"true":"false");
    fclose(f);
    fprintf(stderr,"[native-route] sampled %s stable=%d\n",path,valid);
}
