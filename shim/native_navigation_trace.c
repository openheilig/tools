/* Include-only navigation witness for native_route.c, after clock precision.
 * Source: RE3 camera-read-evidence / steering-byte-evidence / checkpoint-protocol;
 * movement-qualification linux-8249872.asm, linux-80c6348.asm,
 * linux-80c6172.asm and bounded-movement-contract.json. No native/SDK getters.
 * Main must feed the SAME presented-frame boundary as the sample observer.
 * All record caps are observer bounds, not game-layout/admission claims.
 */
#include <errno.h>
#include <sys/mman.h>
#if !defined(__i386__)
#error "navigation hooks require 32-bit cdecl"
#endif
#define NAV_RING_CAP 64u
#define NAV_RECORD_CAP 12000ul
#define NAV_STEERING_CAP 65536ul
#define NAV_SELECTOR_CAP 16u
#define NAV_REFUSAL_RECORD_CAP 512ul
static FILE *navigation_log;
static int navigation_requested,navigation_installed,navigation_frame_bound;
static unsigned long navigation_frame,navigation_updates,navigation_steering_records;
static unsigned long navigation_hook_serial,navigation_refusals,navigation_dropped;
static unsigned long navigation_refusal_records,navigation_suppressed_refusals;
static unsigned long navigation_source_observations,navigation_source_records;
static unsigned long navigation_physical_observations,navigation_physical_records;
static unsigned long navigation_press_serial;
static int navigation_frame_fault;
static double navigation_first_clock,navigation_last_clock;
static int navigation_clock_bound;
static uint32_t navigation_clock_instance;
static int32_t navigation_published_cell[2];
static uint16_t navigation_published_primary,navigation_published_secondary,navigation_published_physical;

enum navigation_issue {
    NAV_FRAME,NAV_HERO,NAV_POINTER,NAV_PAN,NAV_CLOCK,NAV_RECIPROCAL,
    NAV_CHANGED,NAV_CALLER,NAV_PAIR,NAV_ARITHMETIC,NAV_OVERFLOW,NAV_LIMIT,NAV_PHYSICAL,NAV_ISSUE_COUNT
};
static const char *const navigation_issue_names[NAV_ISSUE_COUNT]={
    "presented_frame_authority_missing_or_discontinuous",
    "actual_hero_ref1_type1_identity_unavailable",
    "initialized_pointer_chain_unavailable",
    "initialized_pan_chain_or_selector_outside_observer_bound",
    "source_clock_nonfinite_unavailable_changed_or_nonmonotonic",
    "world_to_cell_reciprocal_nonfinite_or_out_of_range",
    "source_roots_identity_or_consumed_bytes_changed",
    "steering_caller_recipient_or_command_context_not_source_bound",
    "same_invocation_post_pan_witness_missing_or_changed",
    "executed_pointer_pan_or_goal_arithmetic_disagrees",
    "bounded_steering_ring_overflow",
    "bounded_log_record_limit",
    "physical_step_frame_or_operands_not_source_bound"
};
static unsigned long navigation_issue_counts[NAV_ISSUE_COUNT];
static unsigned long navigation_issue_reported[NAV_ISSUE_COUNT];
static void navigation_bad(enum navigation_issue issue) {
    navigation_refusals++;navigation_issue_counts[issue]++;
}
struct navigation_read {
    uint32_t game,manager,hero_ref,actor,pointer_root,pan_root,view,clock_root,controller_selected_ref;
    struct vector objects;
    unsigned char hero[1236],pointer[12];
    uint16_t selector;
    uint32_t pan[2],clock[2],press_bits,poll_press[2],reciprocal_bits;
    uint32_t main_logic_accumulator;
    unsigned long press_serial;
    int32_t cell[2];
    uint32_t point_vtable,point_pc,display_root,view_origin[2],view_zoom,point_basis[7];
    uint16_t display_width,display_height;
    int point_available,point_issue;
    int available,issue;
};
static struct navigation_read navigation_press_source;
static int navigation_press_available;
/* Observer-owned lineage, never a native timestamp/epoch or acceptance flag.
 * One entry/exit pair is bounded by the actual helper frame and header.
 */
struct navigation_movement_source {
    struct navigation_read source;
    unsigned long serial,frame,press_serial;
    uint32_t press_bits,controller,recipient,hero_ref,hero_type,manager,game,clock_root;
    struct vector objects;
    uint32_t helper_frame,producer_frame,header[5],callsite,return_pc,result;
    unsigned char before[68],after[68],recipient_before[364],recipient_after[364],call[5];
    uint32_t normalizer_args[7],normalizer_output[4],normalizer_result,normalizer_stack;
    int normalizer_seen;
    unsigned kind;
    int available;
};
struct navigation_physical_stack {
    uint32_t header[4],actor,ratio,effective,increment;
    uint16_t control;
    uint8_t flag;
};
struct navigation_physical_step {
    struct navigation_read source;
    struct navigation_physical_stack stack;
    unsigned long serial,frame;
    uint32_t ebp,esp,actor;
};
/* Both kinds spend the existing source queue and record allowance. */
struct navigation_source_record {
    int physical;
    union {
        struct navigation_movement_source movement;
        struct navigation_physical_step step;
    } data;
};
static struct navigation_movement_source navigation_source_pending,navigation_source_latest;
static struct navigation_source_record navigation_source_ring[NAV_RING_CAP];
static unsigned navigation_source_ring_count;
static int navigation_source_pending_available;
struct navigation_ray_stack {
    uint32_t header[4],args[2],actor,steps[2];
    unsigned char world[13],cell[13],previous[13];
};
struct navigation_passability_stack {
    uint32_t leaf[5],wrapper[4],args[4],candidate;
};
struct navigation_cell_lookup {
    uint32_t ordinal,frame,stack,eax,header[6],args[3];
    unsigned char cell[32];
};
struct navigation_passability_call {
    uint32_t ordinal,site,frame,stack,eax;
    struct navigation_passability_stack raw;
    struct navigation_cell_lookup lookup;
};
struct navigation_ray_check {
    unsigned count;
    int rejected;
    uint32_t stack,eax;
    struct navigation_ray_stack raw;
    struct navigation_passability_call inner;
};
struct navigation_steering {
    struct navigation_read source;
    unsigned long serial,frame,pan_serial;
    uint32_t site,ebp,parent,caller,recipient,command,pointer[2],pan[2],goal[2];
    uint32_t mode;
    unsigned char command_branch;
    int goal_available,corroborated;
    unsigned long goal_serial;
    uint32_t result_eax,frame_words[4];
    unsigned char command_result[61];
    int result_available;
    struct navigation_movement_source movement_source;
    struct navigation_ray_check ray;
};
static struct navigation_steering navigation_ring[NAV_RING_CAP];
static unsigned navigation_ring_count;
static struct navigation_steering navigation_pending_pan,navigation_latest_goal;
static int navigation_pending_available,navigation_latest_available;
static struct navigation_steering navigation_pending_result;
static int navigation_result_pending_available;
/* Original primary2 copy and enclosing EiMove invocation. Raw suffix/control
 * bytes remain observations, not immutable command fields or inferred aliases.
 */
struct navigation_promotion {
    struct navigation_read source;
    struct navigation_movement_source sender;
    unsigned long serial,frame;
    uint32_t ebp,header[3],esi,edi;
    int available;
};
struct navigation_path_return {
    struct navigation_read source;
    uint32_t site,args[6],result;
};
struct navigation_dispatch {
    struct navigation_read before,source;
    struct navigation_promotion promotion;
    struct navigation_path_return paths[2];
    unsigned long serial,frame,previous,latest_entry,latest_result,steering_entry,steering_result;
    unsigned long direct_results[2];
    uint32_t ebp,header[3],parent_actor,local_actor,result;
    unsigned path_count,direct_count;
    int promoted,available;
};
static struct navigation_promotion navigation_promotion_latest;
static struct navigation_dispatch navigation_dispatch_pending,navigation_dispatch_latest;
static struct navigation_dispatch navigation_dispatch_ring[NAV_RING_CAP];
static unsigned navigation_dispatch_ring_count;
static unsigned long navigation_promotion_serial,navigation_dispatch_serial,navigation_dispatch_records;
static int navigation_dispatch_same(const struct navigation_read *,const struct navigation_read *);
static void navigation_dispatch_child(const struct navigation_steering *);
static void navigation_dispatch_invalidate(void);
static void navigation_dispatch_json(FILE *,const struct navigation_dispatch *);
static void navigation_flush_dispatch(void);

static int navigation_add(uint32_t base,uint32_t offset,uint32_t *result) {
    if(!base||offset>UINT32_MAX-base)return 0;
    *result=base+offset;return 1;
}
static int navigation_u32_at(uint32_t base,uint32_t offset,uint32_t *result) {
    uint32_t address;return navigation_add(base,offset,&address)&&read_exact(address,result,4);
}
static int navigation_bytes_at(uint32_t base,uint32_t offset,void *result,size_t length) {
    uint32_t address;return navigation_add(base,offset,&address)&&read_exact(address,result,length);
}
/* Optional point-view operands. No native call or interpretation of unused
 * basis words; the same two-read snapshot below brackets these mutable bytes.
 * Other navigation remains observable when this selected view is unsupported.
 */
static void navigation_point_read(struct navigation_read *s) {
    s->point_issue=1;
    if(!navigation_u32_at(s->view,0,&s->point_vtable)||s->point_vtable!=0x08727b88||
       !navigation_u32_at(s->point_vtable,28,&s->point_pc)||s->point_pc!=0x080dfc28)return;
    s->point_issue=2;
    if(s->view>UINT32_MAX-2931u||
       !navigation_bytes_at(s->view,20,s->view_origin,sizeof(s->view_origin))||
       !navigation_u32_at(s->view,2928,&s->view_zoom)||
       !read_exact(0x08bbb7e0,&s->display_root,4)||!s->display_root||
       s->display_root>UINT32_MAX-25u||
       !navigation_bytes_at(s->display_root,20,&s->display_height,2)||
       !navigation_bytes_at(s->display_root,24,&s->display_width,2)||
       !read_exact(0x089089c0,s->point_basis,sizeof(s->point_basis)))return;
    s->point_available=1;s->point_issue=0;
}
/* Exactly the current hero-ref vector lookup; never scan actors or substitute
 * another player/linked owner. RE3's fresh Seraphim gate requires ref1/type1.
 */
static int navigation_read_once(struct navigation_read *s) {
    memset(s,0,sizeof(*s));s->issue=NAV_HERO;
    s->press_serial=navigation_press_serial;
    if(!read_exact(0x094fe640,&s->game,4)||!s->game||
       !navigation_u32_at(s->game,24,&s->hero_ref)||s->hero_ref!=1||
       !read_exact(0x08b89240,&s->manager,4)||!s->manager||
       s->manager>UINT32_MAX-4||!vector_at(s->manager+4,&s->objects,4,65536)||
       !actor_at(&s->objects,s->hero_ref,&s->actor,s->hero,sizeof(s->hero))||
       u32(s->hero,16)!=1)return 0;
    s->issue=NAV_POINTER;
    if(!read_exact(0x08bbd9a0,&s->pointer_root,4)||!s->pointer_root||
       !read_exact(s->pointer_root,s->pointer,sizeof(s->pointer)))return 0;
    s->issue=NAV_PAN;
    if(!read_exact(0x08906e18,&s->pan_root,4)||!s->pan_root||
       !navigation_u32_at(s->pan_root,0x13c,&s->controller_selected_ref)||
       !navigation_bytes_at(s->pan_root,0x48,&s->selector,2)||
       s->selector>=NAV_SELECTOR_CAP||
       !navigation_u32_at(s->pan_root,8+4*s->selector,&s->view)||!s->view||
       !navigation_bytes_at(s->view,0x24,s->pan,sizeof(s->pan)))return 0;
    navigation_point_read(s);
    s->issue=NAV_CLOCK;
    if(!read_exact(0x094bdf78,&s->clock_root,4)||!s->clock_root||
       !read_exact(0x094bdf80,s->clock,sizeof(s->clock))||
       (s->clock[1]&0x7ff00000u)==0x7ff00000u||
       !read_exact(0x08906e30,&s->main_logic_accumulator,4)||
       (s->main_logic_accumulator&0x7f800000u)==0x7f800000u||
       !read_exact(0x0890811c,&s->press_bits,4)||
       !read_exact(0x08906e50,s->poll_press,sizeof(s->poll_press)))return 0;
    s->issue=NAV_RECIPROCAL;
    if(!read_exact(0x086d7164,&s->reciprocal_bits,4)||
       !s->reciprocal_bits||(s->reciprocal_bits&0x80000000u)||
       (s->reciprocal_bits&0x7f800000u)==0x7f800000u)return 0;
    float reciprocal;memcpy(&reciprocal,&s->reciprocal_bits,4);
    for(unsigned i=0;i<2;i++) {
        long double value=(long double)(int32_t)u32(s->hero,28+4*i)*reciprocal;
        if(value<(long double)INT32_MIN||value>(long double)INT32_MAX)return 0;
        s->cell[i]=(int32_t)value; /* native signed x87 truncation toward zero */
    }
    s->available=1;s->issue=-1;return 1;
}
/* Two complete reads bracket every accepted observation, including all roots,
 * selector, view, ref vector, hero bytes, pointer/physical bits, clock/stamps.
 * Zeroed structures make padding deterministic; there are no assumed defaults.
 */
static int navigation_collect(struct navigation_read *s) {
    struct navigation_read after;
    if(!navigation_read_once(s))return 0;
    if(!navigation_read_once(&after)||memcmp(s,&after,sizeof(*s))) {
        s->available=0;s->issue=NAV_CHANGED;return 0;
    }
    return 1;
}
static void navigation_scope_json(FILE *f) {
    fputs("\"extra_SDK_queries\":false,\"native_getter_calls\":false,\"game_state_writes\":false,\"position_writes\":false,\"original_file_mutated\":false,\"source_admitted\":false,\"route_admitted\":false",f);
}
static void navigation_context_json(FILE *f) {
    fprintf(f,"{\"schema\":1,\"requested\":%s,\"installed\":%s,\"frame_callback_bound\":%s,\"nav_interval_ms\":50,\"nav_record_cap\":%lu,\"steering_record_cap\":%lu,\"movement_source_record_cap\":%lu,\"movement_source_ring_cap\":%u,\"ring_cap\":%u,\"selector_observer_cap\":%u,",
        navigation_requested?"true":"false",navigation_installed?"true":"false",
        navigation_frame_bound?"true":"false",NAV_RECORD_CAP,NAV_STEERING_CAP,NAV_STEERING_CAP,NAV_RING_CAP,NAV_RING_CAP,NAV_SELECTOR_CAP);
    fputs("\"physical_step_shares_movement_source_limits\":true,",f);
    navigation_scope_json(f);
    fprintf(f,",\"refusal_record_cap\":%lu,\"frame_authority_fault\":%s,\"oracle_clock\":",NAV_REFUSAL_RECORD_CAP,navigation_frame_fault?"true":"false");
    oracle_context_json(f);fputc('}',f);
}
static void navigation_point_json(FILE *f,const struct navigation_read *s) {
    if(!s->point_available) {
        fprintf(f,"{\"available\":false,\"missing_reason\":\"%s\"}",
            s->point_issue==1?"unsupported_view_vtable_or_point_slot":"point_view_display_or_basis_span_unreadable");
        return;
    }
    fprintf(f,"{\"available\":true,\"missing_reason\":null,\"view\":%u,\"view_vtable\":%u,\"source_pc\":%u,\"vector_pc\":%u,\"display_root\":%u,\"display_wh\":[%u,%u],\"origin_xy\":[%d,%d],\"origin_u32\":[%u,%u],\"zoom_f32_bits\":%u,\"basis_u32\":[",
        s->view,s->point_vtable,s->point_pc,0x080d624eu,s->display_root,s->display_width,s->display_height,
        (int32_t)s->view_origin[0],(int32_t)s->view_origin[1],s->view_origin[0],s->view_origin[1],s->view_zoom);
    for(unsigned i=0;i<7;i++)fprintf(f,"%s%u",i?",":"",s->point_basis[i]);
    fputs("]}",f);
}
static void navigation_read_json(FILE *f,const struct navigation_read *s,unsigned long frame) {
    fprintf(f,"{\"frame\":%lu,\"available\":%s,\"pre_post_stable\":%s,\"missing_reason\":",frame,s->available?"true":"false",s->available?"true":"false");
    if(!s->available) {
        fprintf(f,"\"%s\",\"hero\":null,\"pointer\":null,\"pan\":null,\"clock\":null,\"world_to_cell\":null,\"point_projection\":null}",navigation_issue_names[s->issue]);return;
    }
    uint32_t flags=u32(s->hero,20),relation=u32(s->hero,44);
    fprintf(f,"null,\"hero\":{\"game_root\":%u,\"manager_root\":%u,\"ref_vector\":[%u,%u,%u],\"address\":%u,\"ref\":%u,\"type\":1,\"flags\":%u,\"logic_period_u32_raw\":%u,\"logic_flags_u8_raw\":%u,\"logic_kind_u8_raw\":%u,\"world\":[%d,%d],\"world_u32\":[%u,%u],\"cell\":[%d,%d],\"support_ordinal\":%u,\"relation_raw\":%u,\"relation_is_owner\":%s,\"state\":[%u,%u,%u,%u],\"requested_u32\":[%u,%u,%u],\"action_target_u32\":[%u,%u,%u],\"action_mode_raw\":%u,\"physical_mode_raw\":%u,\"physical_mode_u32_raw\":%u,\"path_index\":%u,\"path_count\":%u,\"hp_live\":%u,\"physical_path_hex\":",
        s->game,s->manager,s->objects.begin,s->objects.end,s->objects.capacity,s->actor,s->hero_ref,flags,u32(s->hero,4),s->hero[8],s->hero[9],
        (int32_t)u32(s->hero,28),(int32_t)u32(s->hero,32),u32(s->hero,28),u32(s->hero,32),s->cell[0],s->cell[1],s->hero[36],relation,flags&0x400?"true":"false",
        u16(s->hero,252),u16(s->hero,254),u16(s->hero,336),u16(s->hero,338),
        u32(s->hero,260),u32(s->hero,264),u32(s->hero,268),u32(s->hero,344),u32(s->hero,348),u32(s->hero,352),u32(s->hero,356),s->hero[504],u32(s->hero,504),u32(s->hero,877),u32(s->hero,881),u32(s->hero,1232));
    bytes_json(f,s->hero+749,173);fputs("},",f);
    fprintf(f,"\"pointer\":{\"root\":%u,\"xy\":[%d,%d],\"xy_u32\":[%u,%u],\"physical_word\":%u,\"physical_left\":%s},\"pan\":{\"root\":%u,\"controller_selected_ref\":%u,\"selector\":%u,\"view\":%u,\"xy\":[%d,%d],\"xy_u32\":[%u,%u]},\"clock\":{\"root\":%u,\"seconds_words\":[%u,%u],\"producer_press_float_bits\":%u,\"producer_press_observation_serial\":%lu,\"poll_press_double_words\":[%u,%u],\"main_logic_accumulator_f32_bits\":%u},\"world_to_cell\":{\"address\":141390180,\"float32_bits\":%u,\"conversion\":\"signed_world_x87_product_trunc_toward_zero\"},\"point_projection\":",
        s->pointer_root,(int32_t)u32(s->pointer,4),(int32_t)u32(s->pointer,8),u32(s->pointer,4),u32(s->pointer,8),u16(s->pointer,0),s->pointer[1]&1?"true":"false",
        s->pan_root,s->controller_selected_ref,s->selector,s->view,(int32_t)s->pan[0],(int32_t)s->pan[1],s->pan[0],s->pan[1],s->clock_root,s->clock[0],s->clock[1],s->press_bits,s->press_serial,s->poll_press[0],s->poll_press[1],s->main_logic_accumulator,s->reciprocal_bits);
    navigation_point_json(f,s);fputc('}',f);
}
static int navigation_source_matches(const struct navigation_movement_source *p,const struct navigation_read *s) {
    return p->available&&s->available&&p->press_serial&&p->press_serial==s->press_serial&&
        p->press_bits==s->press_bits&&p->controller==s->pan_root&&p->recipient==s->actor&&
        p->game==s->game&&p->manager==s->manager&&p->clock_root==s->clock_root&&
        p->hero_ref==s->hero_ref&&p->hero_type==u32(s->hero,16)&&
        !memcmp(&p->objects,&s->objects,sizeof(s->objects));
}
static int navigation_press_matches(const struct navigation_read *s) {
    const struct navigation_read *p=&navigation_press_source;
    return navigation_press_available&&s->available&&p->press_serial==s->press_serial&&
        p->press_bits==s->press_bits&&p->pan_root==s->pan_root&&p->actor==s->actor&&
        p->game==s->game&&p->manager==s->manager&&p->clock_root==s->clock_root&&
        !memcmp(&p->objects,&s->objects,sizeof(s->objects));
}
static void navigation_source_json(FILE *f,const struct navigation_movement_source *p,
        const struct navigation_read *s,unsigned long frame) {
    int available=p->available&&frame>=p->frame&&(!s||navigation_source_matches(p,s));
    fprintf(f,"{\"available\":%s,\"frame\":%lu,\"source_origin_frame\":%lu,\"lineage_only\":%s,",
        available?"true":"false",frame,p->frame,available&&frame!=p->frame?"true":"false");
    if(!available) {
        fputs("\"missing_reason\":\"actual_helper_pair_or_current_root_press_lifetime_unavailable\",\"native_getter_called_by_probe\":false}",f);
        return;
    }
    fprintf(f,"\"missing_reason\":null,\"observer_serial\":%lu,\"press_observation_serial\":%lu,\"press_float_bits\":%u,\"kind\":\"%s\",\"source_callsite\":%u,\"native_api_return_pc\":%u,\"helper_entry\":%u,\"helper_result_site\":%u,\"same_original_invocation\":true,\"controller\":%u,\"recipient\":%u,\"hero_ref\":%u,\"hero_type\":%u,\"manager_root\":%u,\"game_root\":%u,\"clock_root\":%u,\"ref_vector_u32\":[%u,%u,%u],\"helper_frame\":%u,\"producer_frame\":%u,\"original_args_u32\":[%u,%u,%u],\"frame_words_u32\":[%u,%u,%u,%u,%u],\"record_before_hex\":",
        p->serial,p->press_serial,p->press_bits,p->kind==1?"held":p->kind==2?"release":p->kind==3?"point":"other",
        p->callsite,p->return_pc,0x080c6172u,0x080c62ceu,p->controller,p->recipient,p->hero_ref,p->hero_type,p->manager,p->game,p->clock_root,
        p->objects.begin,p->objects.end,p->objects.capacity,p->helper_frame,p->producer_frame,
        p->header[2],p->header[3],p->header[4],p->header[0],p->header[1],p->header[2],p->header[3],p->header[4]);
    bytes_json(f,p->before,sizeof(p->before));fputs(",\"record_after_hex\":",f);bytes_json(f,p->after,sizeof(p->after));
    fputs(",\"recipient_before_hex\":",f);bytes_json(f,p->recipient_before,sizeof(p->recipient_before));
    fputs(",\"recipient_after_hex\":",f);bytes_json(f,p->recipient_after,sizeof(p->recipient_after));
    fputs(",\"original_call_hex\":",f);bytes_json(f,p->call,sizeof(p->call));
    fputs(",\"normalization_return\":",f);
    if(p->normalizer_seen) {
        fprintf(f,"{\"frame\":%lu,\"source_observer_serial\":%lu,\"helper_frame\":%u,\"return_pc\":%u,\"original_stack_pointer\":%u,\"original_argument_words_u32\":[",
            p->frame,p->serial,p->helper_frame,0x080c61deu,p->normalizer_stack);
        for(unsigned i=0;i<7;i++)fprintf(f,"%s%u",i?",":"",p->normalizer_args[i]);
        fputs("],\"output_local_words_u32\":[",f);
        for(unsigned i=0;i<4;i++)fprintf(f,"%s%u",i?",":"",p->normalizer_output[i]);
        fprintf(f,"],\"result_eax_u32\":%u,\"original_call_hex\":\"e868f6ffff\",\"result_site_hex\":\"83c42084c0\"}",p->normalizer_result);
    } else fputs("null",f);
    fprintf(f,",\"controller_selected_ref\":%u,\"helper_entry_hex\":\"5589e55653\",\"helper_exit_hex\":\"8d65f85b5e\",\"result_eax_u32\":%u,\"native_getter_called_by_probe\":false,\"source\":",p->source.controller_selected_ref,p->result);
    navigation_read_json(f,&p->source,p->frame);fputc('}',f);
}
static void navigation_steering_json(FILE *f,const struct navigation_steering *s) {
    fprintf(f,"{\"kind\":\"%s\",\"serial\":%lu,\"frame\":%lu,\"pan_serial\":%lu,\"site_pc\":%u,\"ebp\":%u,\"parent_ebp\":%u,\"caller_pc\":%u,\"recipient\":%u,\"command\":%u,\"command_is_actor340\":true,\"command60_raw\":%u,\"command16_mode_raw\":%u,\"executed_pointer_u32\":[%u,%u],\"executed_pan_u32\":[%u,%u],\"corroborated\":%s,\"actual_goal_u32\":",
        s->result_available?"post_result":s->goal_available?"post_goal":"post_pan",s->serial,s->frame,s->pan_serial,s->site,s->ebp,s->parent,s->caller,s->recipient,s->command,s->command_branch,s->mode,s->pointer[0],s->pointer[1],s->pan[0],s->pan[1],s->corroborated?"true":"false");
    if(s->goal_available)fprintf(f,"[%u,%u]",s->goal[0],s->goal[1]);else fputs("null",f);
    if(s->result_available) {
        fprintf(f,",\"goal_serial\":%lu,\"result_eax_u32\":%u,\"frame_words_u32\":[%u,%u,%u,%u],\"result_site_hex\":\"8d65f45b5e5f5dc3\",\"command_result_hex\":",
            s->goal_serial,s->result_eax,s->frame_words[0],s->frame_words[1],s->frame_words[2],s->frame_words[3]);
        bytes_json(f,s->command_result,sizeof(s->command_result));
        const struct navigation_ray_check *q=&s->ray;
        fprintf(f,",\"ray_check\":{\"count\":%u,\"first_rejection\":",q->count);
        if(q->rejected) {
            const struct navigation_ray_stack *v=&q->raw;
            fprintf(f,"{\"frame\":%lu,\"goal_serial\":%lu,\"pan_serial\":%lu,\"callee_frame\":%u,\"return_pc\":%u,\"original_stack_pointer\":%u,\"frame_words_u32\":[%u,%u,%u,%u],\"original_argument_words_u32\":[%u,%u],\"result_eax_u32\":%u,\"ordinal\":%u,\"iteration\":%u,\"max_steps\":%u,\"candidate_world_hex\":",
                s->frame,s->goal_serial,s->pan_serial,s->ebp,0x08249c71u,q->stack,
                v->header[0],v->header[1],v->header[2],v->header[3],v->args[0],v->args[1],
                q->eax,q->count,v->steps[1],v->steps[0]);
            bytes_json(f,v->world,sizeof(v->world));fputs(",\"candidate_cell_after_hex\":",f);
            bytes_json(f,v->cell,sizeof(v->cell));fputs(",\"previous_cell_hex\":",f);
            bytes_json(f,v->previous,sizeof(v->previous));
            fputs(",\"passability_call\":",f);
            if(q->inner.ordinal==q->count) {
                const struct navigation_passability_call *c=&q->inner;
                const struct navigation_passability_stack *a=&c->raw;
                fprintf(f,"{\"frame\":%lu,\"ordinal\":%u,\"return_pc\":%u,\"callee_frame\":%u,\"wrapper_frame\":%u,\"original_stack_pointer\":%u,\"result_eax_u32\":%u,\"candidate_local_u32\":%u,",
                    s->frame,c->ordinal,c->site,c->frame,a->leaf[0],c->stack,c->eax,a->candidate);
                fprintf(f,"\"leaf_frame_words_u32\":[%u,%u,%u,%u,%u],\"wrapper_frame_words_u32\":[%u,%u,%u,%u],\"original_argument_words_u32\":[%u,%u,%u,%u],\"original_call_hex\":\"%s\",\"result_site_hex\":\"83c41084c0\",",
                    a->leaf[0],a->leaf[1],a->leaf[2],a->leaf[3],a->leaf[4],
                    a->wrapper[0],a->wrapper[1],a->wrapper[2],a->wrapper[3],
                    a->args[0],a->args[1],a->args[2],a->args[3],
                    c->site==0x0824578c?"e804b5feff":"e8dcb1feff");
                const struct navigation_cell_lookup *l=&c->lookup;
                fprintf(f,"\"cell_lookup\":{\"frame\":%lu,\"ordinal\":%u,\"return_pc\":%u,\"callee_frame\":%u,\"original_stack_pointer\":%u,\"result_eax_u32\":%u,",
                    s->frame,l->ordinal,0x08230cd0u,l->frame,l->stack,l->eax);
                fprintf(f,"\"frame_words_u32\":[%u,%u,%u,%u,%u,%u],\"original_argument_words_u32\":[%u,%u,%u],\"cell32_hex\":",
                    l->header[0],l->header[1],l->header[2],l->header[3],l->header[4],l->header[5],
                    l->args[0],l->args[1],l->args[2]);
                if(l->eax)bytes_json(f,l->cell,sizeof(l->cell));else fputs("null",f);
                fputs(",\"original_call_hex\":\"e822c5ebff\",\"result_site_hex\":\"89c383c410\"}}",f);
            } else fputs("null",f);
            fputs(",\"original_call_hex\":\"e879b8ffff\",\"result_site_hex\":\"83c41084c0\"}",f);
        } else fputs("null",f);
        fputc('}',f);
    }
    fputs(",\"movement_source\":",f);navigation_source_json(f,&s->movement_source,&s->source,s->frame);
    fputs(",\"source\":",f);navigation_read_json(f,&s->source,s->frame);fputc('}',f);
}
static void navigation_flush_refusals(void) {
    if(!navigation_log)return;
    for(unsigned i=0;i<NAV_ISSUE_COUNT;i++) {
        unsigned long count=navigation_issue_counts[i]-navigation_issue_reported[i];
        if(count) {
            if(navigation_refusal_records<NAV_REFUSAL_RECORD_CAP) {
                fprintf(navigation_log,"{\"event\":\"refusal\",\"frame\":%lu,\"reason\":\"%s\",\"count\":%lu}\n",navigation_frame,navigation_issue_names[i],count);
                navigation_refusal_records++;
            } else navigation_suppressed_refusals+=count;
        }
        navigation_issue_reported[i]=navigation_issue_counts[i];
    }
}
static void navigation_physical_json(FILE *f,const struct navigation_physical_step *p) {
    const struct navigation_physical_stack *s=&p->stack;
    fprintf(f,"{\"available\":true,\"stage\":\"before_budget_commit\",\"serial\":%lu,\"frame\":%lu,\"site\":%u,\"callee_frame\":%u,\"stack_pointer_u32\":%u,\"actor_register_u32\":%u,\"actor_local_u32\":%u,\"frame_words_u32\":[%u,%u,%u,%u],\"flag_u8\":%u,\"ratio_bits_u32\":%u,\"effective_ratio_bits_u32\":%u,\"computed_increment_u32\":%u,\"fpu_control_u16\":%u,\"source\":",
        p->serial,p->frame,0x082dac27u,p->ebp,p->esp,p->actor,s->actor,
        s->header[0],s->header[1],s->header[2],s->header[3],s->flag,s->ratio,s->effective,s->increment,s->control);
    navigation_read_json(f,&p->source,p->frame);fputc('}',f);
}
static void navigation_flush_steering(void) {
    if(!navigation_log)return;
    for(unsigned i=0;i<navigation_source_ring_count;i++) {
        if(navigation_source_records+navigation_physical_records==NAV_STEERING_CAP) {
            navigation_dropped++;navigation_bad(NAV_LIMIT);continue;
        }
        const struct navigation_source_record *record=&navigation_source_ring[i];
        if(record->physical) {
            fputs("{\"event\":\"physical_step\",\"observation\":",navigation_log);
            navigation_physical_json(navigation_log,&record->data.step);navigation_physical_records++;
        } else {
            fputs("{\"event\":\"movement_source\",\"observation\":",navigation_log);
            navigation_source_json(navigation_log,&record->data.movement,NULL,record->data.movement.frame);
            navigation_source_records++;
        }
        fputs("}\n",navigation_log);
    }
    navigation_source_ring_count=0;
    for(unsigned i=0;i<navigation_ring_count;i++) {
        if(navigation_steering_records==NAV_STEERING_CAP) {
            navigation_dropped++;navigation_bad(NAV_LIMIT);continue;
        }
        fputs("{\"event\":\"steering\",\"observation\":",navigation_log);
        navigation_steering_json(navigation_log,&navigation_ring[i]);fputs("}\n",navigation_log);
        navigation_steering_records++;
    }
    navigation_ring_count=0;
    navigation_flush_dispatch();
}
static void navigation_queue(const struct navigation_steering *s) {
    if(navigation_ring_count==NAV_RING_CAP) { navigation_dropped++;navigation_bad(NAV_OVERFLOW);return; }
    navigation_ring[navigation_ring_count++]=*s;
}
static int navigation_direct_call(uint32_t return_pc,uint32_t target) {
    static int (*scene_original_call)(uint32_t,unsigned char *);
    static int resolved;
    unsigned char code[5];
    if(return_pc<5)return 0;
    if(!resolved) {
        scene_original_call=dlsym(RTLD_DEFAULT,"bridge_original_call_bytes");
        resolved=1;
    }
    if(scene_original_call) {
        if(!scene_original_call(return_pc,code))return 0;
    } else if(!read_exact(return_pc-5,code,5))return 0;
    return code[0]==0xe8&&return_pc+u32(code,1)==target;
}
static int navigation_physical_stack_read(uint32_t frame,struct navigation_physical_stack *s) {
    memset(s,0,sizeof(*s));
    return frame>=1148&&frame<=UINT32_MAX-16&&read_exact(frame,s->header,sizeof(s->header))&&
        read_exact(frame-644,&s->actor,4)&&read_exact(frame-660,&s->ratio,4)&&
        read_exact(frame-772,&s->effective,4)&&read_exact(frame-740,&s->increment,4)&&
        read_exact(frame-626,&s->control,2)&&read_exact(frame-645,&s->flag,1);
}
__attribute__((cdecl,noinline,used)) static void navigation_physical_step(const uint32_t *r) {
    int saved_errno=errno;
    struct navigation_physical_step p;struct navigation_physical_stack after;
    uint32_t identity[2];memset(&p,0,sizeof(p));
    if(!navigation_installed)goto out;
    p.actor=r[5];
    if(!p.actor||p.actor>UINT32_MAX-20||!read_exact(p.actor+12,identity,sizeof(identity)))goto fail;
    if(identity[0]!=1||identity[1]!=1)goto out;
    if(!navigation_frame_bound){navigation_bad(NAV_FRAME);goto out;}
    p.ebp=r[2];p.frame=navigation_frame+1;p.serial=++navigation_physical_observations;
    if(!navigation_physical_stack_read(p.ebp,&p.stack)||r[3]!=p.ebp-1148)goto fail;
    p.esp=r[3]+4;
    uint32_t caller=p.stack.header[1],parent=p.stack.header[0];
    if(parent<=p.ebp||parent-p.ebp>0x10000||p.stack.header[2]!=p.actor||
       p.stack.actor!=p.actor||p.stack.flag!=(uint8_t)p.stack.header[3]||
       (caller!=0x080e6beb&&caller!=0x080e9759&&caller!=0x08183bcf&&caller!=0x082e19a8)||
       !navigation_direct_call(caller,0x082d9286))goto fail;
    if(!navigation_collect(&p.source)||p.source.actor!=p.actor||
       !navigation_physical_stack_read(p.ebp,&after)||memcmp(&p.stack,&after,sizeof(after)))goto fail;
    uint32_t ratio=p.stack.ratio&0x7fffffffu,effective=p.stack.effective&0x7fffffffu;
    if(ratio>=0x7f800000u||((p.stack.ratio&0x80000000u)&&ratio)||
       effective>0x3e99999au||((p.stack.effective&0x80000000u)&&effective))goto fail;
    if(navigation_source_ring_count==NAV_RING_CAP){navigation_dropped++;navigation_bad(NAV_OVERFLOW);goto out;}
    struct navigation_source_record *record=&navigation_source_ring[navigation_source_ring_count++];
    record->physical=1;record->data.step=p;goto out;
fail:
    navigation_bad(NAV_PHYSICAL);
out:
    errno=saved_errno;
}
/* Only original postcalls inside the two byte-bound direct movement callers.
 * EBP+8 recipient, EBP+12 command, EBP-252 recipient local; parent's actual
 * sole cdecl actor argument must agree. No frame or arbitrary memory scans.
 */
__attribute__((cdecl,noinline,used)) static void navigation_after_steering(const uint32_t *r,unsigned kind) {
    int saved_errno=errno;
    struct navigation_steering s;unsigned char command[61],command_after[61];
    uint32_t args[4],local_actor=0,parent_actor=0;
    memset(&s,0,sizeof(s));
    if(!navigation_installed)goto out;
    if(!navigation_frame_bound){navigation_bad(NAV_FRAME);goto out;}
    s.ebp=r[2];s.frame=navigation_frame+1;s.serial=++navigation_hook_serial;
    s.site=kind==1?0x08249964:0x082499b3;
    if(s.ebp<252||!read_exact(s.ebp,args,sizeof(args))||
       !read_exact(s.ebp-252,&local_actor,4)) {navigation_bad(NAV_CALLER);goto fail;}
    s.parent=args[0];s.caller=args[1];s.recipient=args[2];s.command=args[3];
    if((s.caller!=0x08241406&&s.caller!=0x082435c8)||
       !navigation_direct_call(s.caller,0x08249872)||
       s.parent<=s.ebp||s.parent-s.ebp>0x10000||
       !navigation_u32_at(s.parent,8,&parent_actor)||parent_actor!=s.recipient||
       local_actor!=s.recipient||s.recipient>UINT32_MAX-340||
       s.command!=s.recipient+340||!read_exact(s.command,command,sizeof(command))) {
        navigation_bad(NAV_CALLER);goto fail;
    }
    if(!navigation_collect(&s.source)){navigation_bad((enum navigation_issue)s.source.issue);goto fail;}
    if(s.recipient!=s.source.actor||command[60]){navigation_bad(NAV_CALLER);goto fail;}
    s.command_branch=command[60];s.mode=u32(command,16);
    if(!read_exact(s.ebp-240,s.pan,8)) {navigation_bad(NAV_PAIR);goto fail;}
    if(navigation_dispatch_pending.available&&navigation_dispatch_pending.ebp==s.parent)
        s.movement_source=navigation_dispatch_pending.promotion.sender;
    else memset(&s.movement_source,0,sizeof(s.movement_source));
    if(kind==1) {
        s.pointer[0]=r[0];s.pointer[1]=r[1];s.pan_serial=s.serial;
        if(s.pointer[0]!=u32(s.source.pointer,4)||s.pointer[1]!=u32(s.source.pointer,8)||
           s.pan[0]!=s.source.pan[0]||s.pan[1]!=s.source.pan[1]) {navigation_bad(NAV_ARITHMETIC);goto fail;}
        s.corroborated=1;
    } else {
        const struct navigation_steering *p=&navigation_pending_pan;
        if(!navigation_pending_available||p->frame!=s.frame||p->ebp!=s.ebp||
           p->parent!=s.parent||p->caller!=s.caller||p->recipient!=s.recipient||p->command!=s.command||
           p->source.game!=s.source.game||p->source.manager!=s.source.manager||
           memcmp(&p->source.objects,&s.source.objects,sizeof(s.source.objects))||
           p->source.pointer_root!=s.source.pointer_root||p->source.pan_root!=s.source.pan_root||
           p->source.selector!=s.source.selector||p->source.view!=s.source.view||
           memcmp(p->source.pointer,s.source.pointer,sizeof(s.source.pointer))||
           memcmp(p->source.pan,s.source.pan,sizeof(s.source.pan))||
           memcmp(p->pan,s.pan,sizeof(s.pan))||
           memcmp(p->source.hero+12,s.source.hero+12,24)) {navigation_bad(NAV_PAIR);goto fail;}
        s.pointer[0]=p->pointer[0];s.pointer[1]=p->pointer[1];s.pan_serial=p->serial;
        s.goal[0]=u32(command,4);s.goal[1]=u32(command,8);s.goal_available=1;
        uint32_t dx=s.pointer[0]+2u*s.pan[0]-512u,dy=s.pointer[1]+2u*s.pan[1]-384u;
        uint32_t goal_x=u32(s.source.hero,28)+dx+dy;
        uint32_t goal_y=u32(s.source.hero,32)+dy-(uint32_t)((int32_t)dx/2);
        if(s.goal[0]!=goal_x||s.goal[1]!=goal_y||r[7]!=goal_y||r[5]!=s.command) {navigation_bad(NAV_ARITHMETIC);goto fail;}
        s.corroborated=1;
    }
    if(!read_exact(s.command,command_after,sizeof(command_after))||memcmp(command,command_after,sizeof(command))) {
        navigation_bad(NAV_CHANGED);goto fail;
    }
    navigation_queue(&s);
    if(kind==1) {
        navigation_pending_pan=s;navigation_pending_available=1;
        navigation_result_pending_available=0;
    } else {
        navigation_latest_goal=s;navigation_latest_available=1;navigation_pending_available=0;
        navigation_pending_result=s;navigation_result_pending_available=1;
    }
    goto out;
fail:
    navigation_pending_available=0;
    navigation_result_pending_available=0;
    if(kind==2)navigation_latest_available=0;
out:
    errno=saved_errno;
}
static int navigation_ray_stack_read(uint32_t frame,struct navigation_ray_stack *s) {
    memset(s,0,sizeof(*s));
    return read_exact(frame,s->header,sizeof(s->header))&&
        read_exact(frame-376,s->args,sizeof(s->args))&&
        read_exact(frame-252,&s->actor,sizeof(s->actor))&&
        read_exact(frame-276,s->steps,sizeof(s->steps))&&
        read_exact(frame-88,s->world,sizeof(s->world))&&
        read_exact(frame-56,s->cell,sizeof(s->cell))&&
        read_exact(frame-40,s->previous,sizeof(s->previous));
}
static int navigation_passability_read(uint32_t frame,struct navigation_passability_stack *s) {
    memset(s,0,sizeof(*s));
    return frame>=140&&frame<=UINT32_MAX-20&&read_exact(frame,s->leaf,sizeof(s->leaf))&&
        s->leaf[0]>frame&&s->leaf[0]-frame<=0x10000&&s->leaf[0]<=UINT32_MAX-16&&
        read_exact(s->leaf[0],s->wrapper,sizeof(s->wrapper))&&
        read_exact(frame-136,s->args,sizeof(s->args))&&read_exact(frame-44,&s->candidate,4);
}
__attribute__((cdecl,noinline,used)) static void navigation_cell_lookup_result(const uint32_t *r) {
    int saved_errno=errno;
    struct navigation_steering *p=&navigation_pending_result;
    if(!navigation_installed||!navigation_result_pending_available||
       p->ray.rejected||r[0]!=p->recipient)goto out;
    struct navigation_cell_lookup c,after;
    struct navigation_passability_stack parent,parent_after;
    memset(&c,0,sizeof(c));c.frame=r[2];c.stack=r[3]+4;c.eax=r[7];
    if(c.frame<44||c.frame>UINT32_MAX-24||
       !read_exact(c.frame,c.header,sizeof(c.header))||
       !navigation_passability_read(c.header[0],&parent))goto fail;
    if(parent.leaf[1]!=0x082455f8||parent.wrapper[0]!=p->ebp)goto out;
    if(!navigation_frame_bound||p->frame!=navigation_frame+1||p->ebp<380||
       c.header[0]<188||c.frame!=c.header[0]-144||r[3]!=c.frame-44||
       c.header[0]>p->ebp-16||p->ebp-c.frame>0x10000||
       (c.header[1]!=0x0824578c&&c.header[1]!=0x08245ab4)||
       parent.wrapper[1]!=0x08249c71||parent.wrapper[2]!=p->recipient||
       parent.wrapper[3]!=p->ebp-56||parent.leaf[2]!=p->recipient||
       parent.leaf[3]!=p->ebp-56||parent.candidate!=p->ebp-56||
       c.header[2]!=p->recipient||c.header[3]!=p->ebp-56||r[1]!=p->ebp-56||
       c.header[4]!=(c.header[1]==0x0824578c?parent.leaf[4]:0)||c.header[5]!=1||
       memcmp(c.header+2,parent.args,sizeof(parent.args))||
       !read_exact(c.stack,c.args,sizeof(c.args))||
       c.args[1]!=p->ebp-56||c.args[2]!=c.header[4]||
       p->ray.count==NAV_STEERING_CAP||p->ray.inner.lookup.ordinal==p->ray.count+1||
       !navigation_direct_call(0x08230cd0,0x080ed1f2)||
       !navigation_direct_call(c.header[1],0x08230c90))goto fail;
    if(c.eax&&(c.eax>UINT32_MAX-31||!read_exact(c.eax,c.cell,sizeof(c.cell))))goto fail;
    after=c;
    if(!read_exact(c.frame,after.header,sizeof(after.header))||
       !read_exact(c.stack,after.args,sizeof(after.args))||
       (c.eax&&!read_exact(c.eax,after.cell,sizeof(after.cell)))||
       memcmp(&c,&after,sizeof(c))||
       !navigation_passability_read(c.header[0],&parent_after)||
       memcmp(&parent,&parent_after,sizeof(parent)))goto fail;
    c.ordinal=p->ray.count+1;p->ray.inner.lookup=c;goto out;
fail:
    navigation_result_pending_available=0;navigation_latest_available=0;navigation_bad(NAV_PAIR);
out:
    errno=saved_errno;
}
__attribute__((cdecl,noinline,used)) static void navigation_passability_result(const uint32_t *r,uint32_t site) {
    int saved_errno=errno;
    struct navigation_steering *p=&navigation_pending_result;
    if(!navigation_installed||!navigation_result_pending_available||
       p->ray.rejected||r[0]!=p->recipient)goto out;
    struct navigation_passability_call c;
    struct navigation_passability_stack after;
    memset(&c,0,sizeof(c));
    c.frame=r[2];c.site=site;c.stack=r[3]+4;c.eax=r[7];
    if(!navigation_passability_read(c.frame,&c.raw))goto fail;
    if(c.raw.leaf[1]!=0x082455f8||c.raw.wrapper[0]!=p->ebp)goto out;
    if(!navigation_frame_bound||p->frame!=navigation_frame+1||p->ebp<380||
       (site!=0x0824578c&&site!=0x08245ab4)||r[3]!=c.frame-140||
       c.raw.leaf[0]>p->ebp-16||p->ebp-c.frame>0x10000||
       c.raw.wrapper[1]!=0x08249c71||c.raw.wrapper[2]!=p->recipient||
       c.raw.wrapper[3]!=p->ebp-56||c.raw.leaf[2]!=p->recipient||
       c.raw.leaf[3]!=p->ebp-56||c.raw.candidate!=p->ebp-56||
       c.raw.args[0]!=p->recipient||c.raw.args[1]!=p->ebp-56||
       c.raw.args[2]!=(site==0x0824578c?c.raw.leaf[4]:0)||c.raw.args[3]!=1||
       p->ray.count==NAV_STEERING_CAP||p->ray.inner.ordinal==p->ray.count+1||
       !navigation_direct_call(site,0x08230c90)||
       !navigation_direct_call(0x082455f8,0x0824565c)||
       !navigation_direct_call(0x08249c71,0x082454ea)||
       !navigation_passability_read(c.frame,&after)||memcmp(&c.raw,&after,sizeof(after)))goto fail;
    c.lookup=p->ray.inner.lookup;
    if(c.lookup.ordinal!=p->ray.count+1||c.lookup.frame!=c.frame-144||
       c.lookup.header[0]!=c.frame||c.lookup.header[1]!=site||
       memcmp(c.lookup.header+2,c.raw.args,sizeof(c.raw.args)))goto fail;
    c.ordinal=p->ray.count+1;p->ray.inner=c;goto out;
fail:
    navigation_result_pending_available=0;navigation_latest_available=0;navigation_bad(NAV_PAIR);
out:
    errno=saved_errno;
}
/* Only the initial ray-loop postcall; nested observations join its exact ordinal.
 * Fallback-neighbor checks are separate and cannot replace the first rejection. */
__attribute__((cdecl,noinline,used)) static void navigation_ray_result(const uint32_t *r) {
    int saved_errno=errno;
    struct navigation_steering *p=&navigation_pending_result;
    if(!navigation_installed||!navigation_result_pending_available||p->ebp!=r[2])goto out;
    struct navigation_ray_check *q=&p->ray;
    if(!navigation_frame_bound||p->frame!=navigation_frame+1||p->ebp<380||
       r[3]!=p->ebp-380||q->rejected||q->count==NAV_STEERING_CAP)goto fail;
    q->count++;
    if(r[7]&0xffu)goto out;
    struct navigation_ray_stack after;
    if(!navigation_direct_call(0x08249c71,0x082454ea)||
       !navigation_ray_stack_read(p->ebp,&q->raw)||
       !navigation_ray_stack_read(p->ebp,&after)||memcmp(&q->raw,&after,sizeof(after)))goto fail;
    const struct navigation_ray_stack *v=&q->raw;
    if(v->header[0]!=p->parent||v->header[1]!=p->caller||
       v->header[2]!=p->recipient||v->header[3]!=p->command||v->actor!=p->recipient||
       v->args[0]!=p->recipient||v->args[1]!=p->ebp-56||
       !v->steps[0]||v->steps[0]>INT32_MAX||v->steps[1]>=v->steps[0]||
       q->count>v->steps[1]+1)goto fail;
    q->stack=r[3]+4;q->eax=r[7];q->rejected=1;goto out;
fail:
    navigation_result_pending_available=0;navigation_latest_available=0;navigation_bad(NAV_PAIR);
out:
    errno=saved_errno;
}

/* The one original common epilogue, before it restores ESP/EBP. The pending
 * arithmetic witness identifies this live invocation; no returned/dead stack
 * frame is read, and observed EAX is deliberately not an acceptance boolean.
 */
__attribute__((cdecl,noinline,used)) static void navigation_after_result(const uint32_t *r) {
    int saved_errno=errno;
    const struct navigation_steering *p=&navigation_pending_result;
    struct navigation_steering s;
    unsigned char after[61];
    if(!navigation_installed||!navigation_result_pending_available||p->ebp!=r[2])goto out;
    navigation_result_pending_available=0;
    if(!navigation_frame_bound||p->frame!=navigation_frame+1) {navigation_bad(NAV_FRAME);goto out;}
    s.serial=++navigation_hook_serial;s.frame=p->frame;s.pan_serial=p->pan_serial;
    s.site=0x0824aad0;s.ebp=p->ebp;s.parent=p->parent;s.caller=p->caller;
    s.recipient=p->recipient;s.command=p->command;
    memcpy(s.pointer,p->pointer,sizeof(s.pointer));memcpy(s.pan,p->pan,sizeof(s.pan));
    s.goal_available=p->goal_available;s.corroborated=p->corroborated;
    s.goal_serial=p->serial;s.result_eax=r[7];s.result_available=1;
    s.movement_source=p->movement_source;
    s.ray=p->ray;
    if(!read_exact(s.ebp,s.frame_words,sizeof(s.frame_words))||
       s.frame_words[0]!=s.parent||s.frame_words[1]!=s.caller||
       s.frame_words[2]!=s.recipient||s.frame_words[3]!=s.command) {
        navigation_bad(NAV_CALLER);goto out;
    }
    if(!navigation_collect(&s.source)) {navigation_bad((enum navigation_issue)s.source.issue);goto out;}
    if(s.source.actor!=s.recipient||s.source.game!=p->source.game||
       s.source.manager!=p->source.manager||s.source.hero_ref!=p->source.hero_ref||
       memcmp(&s.source.objects,&p->source.objects,sizeof(s.source.objects))||
       s.source.pointer_root!=p->source.pointer_root||s.source.pan_root!=p->source.pan_root||
       s.source.selector!=p->source.selector||s.source.view!=p->source.view||
       s.source.clock_root!=p->source.clock_root||s.source.press_serial!=p->source.press_serial||
       s.source.press_bits!=p->source.press_bits||
       memcmp(s.source.pointer,p->source.pointer,sizeof(s.source.pointer))||
       memcmp(s.source.pan,p->source.pan,sizeof(s.source.pan))) {
        navigation_bad(NAV_PAIR);goto out;
    }
    if(!read_exact(s.command,s.command_result,sizeof(s.command_result))||
       memcmp(s.command_result,s.source.hero+340,sizeof(s.command_result))||
       !read_exact(s.command,after,sizeof(after))||memcmp(s.command_result,after,sizeof(after))) {
        navigation_bad(NAV_CHANGED);goto out;
    }
    s.goal[0]=u32(s.command_result,4);s.goal[1]=u32(s.command_result,8);
    s.mode=u32(s.command_result,16);s.command_branch=s.command_result[60];
    navigation_queue(&s);
    navigation_dispatch_child(&s);
out:
    errno=saved_errno;
}

static int navigation_dispatch_same(const struct navigation_read *a,const struct navigation_read *b) {
    return a->available&&b->available&&a->game==b->game&&a->manager==b->manager&&
        a->actor==b->actor&&a->hero_ref==b->hero_ref&&u32(a->hero,16)==u32(b->hero,16)&&
        !memcmp(&a->objects,&b->objects,sizeof(a->objects))&&a->pointer_root==b->pointer_root&&
        a->pan_root==b->pan_root&&a->selector==b->selector&&a->view==b->view&&
        a->clock_root==b->clock_root&&a->press_serial==b->press_serial&&
        a->press_bits==b->press_bits&&a->reciprocal_bits==b->reciprocal_bits;
}
static void navigation_dispatch_invalidate(void) {
    navigation_promotion_latest.available=0;
    navigation_dispatch_pending.available=0;navigation_dispatch_latest.available=0;
}
__attribute__((cdecl,noinline,used)) static void navigation_after_promotion(const uint32_t *r) {
    int saved_errno=errno;
    struct navigation_read s;uint32_t header[3],parent_actor=0;
    if(!navigation_installed)goto out;
    if(!navigation_collect(&s))goto fail;
    if(r[4]!=s.actor)goto out; /* Other actors are not this route's source. */
    navigation_promotion_latest.available=0;
    unsigned mode=u32(s.hero,272);
    if(mode>1||(!mode&&(!navigation_source_latest.available||navigation_source_latest.kind!=3))) {
        navigation_dispatch_invalidate();goto out;
    }
    if(!navigation_frame_bound||!navigation_press_matches(&s)||
       !navigation_source_matches(&navigation_source_latest,&s)||
       navigation_source_latest.kind!=(mode?1u:3u)||
       !read_exact(r[2],header,sizeof(header))||header[2]!=s.actor||header[1]!=0x0818395e||
       header[0]<=r[2]||header[0]-r[2]>0x10000||header[0]<460||
       !read_exact(header[0]-460,&parent_actor,4)||parent_actor!=s.actor||
       !navigation_direct_call(header[1],0x08233c34)||
       r[1]!=s.actor+256||r[0]!=s.actor+340||u16(s.hero,252)!=2||u16(s.hero,254)||
       memcmp(s.hero+256,navigation_source_latest.recipient_after+256,64))goto fail;
    struct navigation_promotion *p=&navigation_promotion_latest;
    p->source=s;p->sender=navigation_source_latest;p->serial=++navigation_promotion_serial;
    p->frame=navigation_frame+1;p->ebp=r[2];memcpy(p->header,header,sizeof(header));
    p->esi=r[1];p->edi=r[0];p->available=1;goto out;
fail:
    navigation_dispatch_invalidate();navigation_bad(NAV_CALLER);
out:
    errno=saved_errno;
}
__attribute__((cdecl,noinline,used)) static void navigation_dispatch_entry(const uint32_t *r) {
    int saved_errno=errno;struct navigation_read s;uint32_t header[3],parent_actor=0;
    if(!navigation_installed)goto out;
    if(!read_exact(r[2],header,sizeof(header))||!navigation_collect(&s))goto fail;
    if(header[2]!=s.actor||u32(s.hero,356)>1)goto out;
    if(!u32(s.hero,356)&&
       !((navigation_promotion_latest.available&&navigation_promotion_latest.sender.kind==3)||
         (navigation_dispatch_latest.available&&navigation_dispatch_latest.promotion.sender.kind==3)))goto out;
    if(navigation_dispatch_pending.available)goto fail;
    if(!navigation_frame_bound||!navigation_press_matches(&s)||
       !navigation_source_matches(&navigation_source_latest,&s)||
       (navigation_source_latest.kind!=1&&navigation_source_latest.kind!=3)||
       header[1]!=0x08183a2f||header[0]<=r[2]||header[0]-r[2]>0x10000||header[0]<460||
       !read_exact(header[0]-460,&parent_actor,4)||parent_actor!=s.actor||
       !navigation_direct_call(header[1],0x08240032))goto fail;
    struct navigation_dispatch *p=&navigation_dispatch_pending;
    const struct navigation_promotion *promotion=&navigation_promotion_latest;
    const struct navigation_dispatch *previous=&navigation_dispatch_latest;
    memset(p,0,sizeof(*p));
    if(promotion->available&&promotion->frame==navigation_frame+1&&promotion->header[0]==header[0]&&
       navigation_dispatch_same(&promotion->source,&s)&&u16(s.hero,252)==0&&u16(s.hero,254)==0&&
       !memcmp(s.hero+340,promotion->source.hero+256,64)) {
        p->promotion=*promotion;p->promoted=1;
        navigation_promotion_latest.available=0; /* One entered owner consumes this observed copy. */
    } else if(previous->available&&navigation_dispatch_same(&previous->source,&s)&&
              !memcmp(s.hero+340,previous->source.hero+340,20)) {
        p->promotion=previous->promotion;p->previous=previous->serial;
    } else goto fail;
    p->before=s;p->frame=navigation_frame+1;p->serial=++navigation_dispatch_serial;p->ebp=r[2];
    memcpy(p->header,header,sizeof(header));p->parent_actor=parent_actor;
    p->latest_entry=navigation_source_latest.serial;p->steering_entry=navigation_hook_serial;
    p->available=1;goto out;
fail:
    navigation_dispatch_invalidate();navigation_bad(NAV_PAIR);
out:
    errno=saved_errno;
}
static void navigation_dispatch_child(const struct navigation_steering *s) {
    struct navigation_dispatch *p=&navigation_dispatch_pending;
    if(!p->available||p->ebp!=s->parent)return;
    if(p->frame!=s->frame||p->direct_count==2||
       !navigation_dispatch_same(&p->before,&s->source)) {
        navigation_dispatch_invalidate();navigation_bad(NAV_PAIR);return;
    }
    p->direct_results[p->direct_count++]=s->serial;
}
__attribute__((cdecl,noinline,used)) static void navigation_after_path(const uint32_t *r,uint32_t site) {
    int saved_errno=errno;struct navigation_dispatch *p=&navigation_dispatch_pending;
    uint32_t header[3],again[6];
    if(!navigation_installed||!p->available||p->ebp!=r[2])goto out;
    if(p->frame!=navigation_frame+1||p->path_count==2||r[3]>UINT32_MAX-28||
       (site!=0x082411d5&&site!=0x08242b65)||
       !navigation_direct_call(site,0x08244e3c)||
       !read_exact(r[2],header,sizeof(header))||memcmp(header,p->header,sizeof(header)))goto fail;
    struct navigation_path_return *path=&p->paths[p->path_count];
    if(!read_exact(r[3]+4,path->args,sizeof(path->args))||path->args[0]!=p->header[2]||
       !navigation_collect(&path->source)||!navigation_dispatch_same(&p->before,&path->source)||
       !read_exact(r[3]+4,again,sizeof(again))||memcmp(path->args,again,sizeof(again)))goto fail;
    path->site=site;path->result=r[7];p->path_count++;goto out;
fail:
    navigation_dispatch_invalidate();navigation_bad(NAV_PAIR);
out:
    errno=saved_errno;
}
__attribute__((cdecl,noinline,used)) static void navigation_dispatch_result(const uint32_t *r) {
    int saved_errno=errno;struct navigation_dispatch *p=&navigation_dispatch_pending;
    uint32_t header[3];
    if(!navigation_installed||!p->available||p->ebp!=r[2])goto out;
    if(p->frame!=navigation_frame+1||r[2]<672||
       !read_exact(r[2],header,sizeof(header))||memcmp(header,p->header,sizeof(header))||
       !read_exact(r[2]-672,&p->local_actor,4)||p->local_actor!=p->header[2]||
       !navigation_collect(&p->source)||!navigation_dispatch_same(&p->before,&p->source)||
       u32(p->source.hero,356)!=u32(p->before.hero,356)||
       u32(p->source.hero,352)!=u32(p->promotion.source.hero,268)||
       u32(p->source.hero,881)>15||u32(p->source.hero,877)>u32(p->source.hero,881)||
       !read_exact(r[2],header,sizeof(header))||memcmp(header,p->header,sizeof(header)))goto fail;
    p->result=r[7];p->latest_result=navigation_source_latest.serial;
    p->steering_result=navigation_hook_serial;
    if(navigation_dispatch_ring_count==NAV_RING_CAP) {
        navigation_dropped++;navigation_bad(NAV_OVERFLOW);goto fail;
    }
    navigation_dispatch_ring[navigation_dispatch_ring_count++]=*p;
    navigation_dispatch_latest=*p;p->available=0;goto out;
fail:
    navigation_dispatch_invalidate();navigation_bad(NAV_PAIR);
out:
    errno=saved_errno;
}
static void navigation_promotion_json(FILE *f,const struct navigation_promotion *p) {
    fprintf(f,"{\"serial\":%lu,\"frame\":%lu,\"site_pc\":%u,\"ebp\":%u,\"parent_ebp\":%u,\"caller_pc\":%u,\"recipient\":%u,\"esi_u32\":%u,\"edi_u32\":%u,\"frame_words_u32\":[%u,%u,%u],\"template_hex\":",
        p->serial,p->frame,0x08233fa4u,p->ebp,p->header[0],p->header[1],p->header[2],p->esi,p->edi,
        p->header[0],p->header[1],p->header[2]);
    bytes_json(f,p->source.hero+256,64);
    fputs(",\"copy_source_hex\":\"8dbb540100008db300010000fcb910000000f3a581a300020000fff7ffff66c783fc000000000066c783fe0000000000\",\"movement_source\":",f);
    navigation_source_json(f,&p->sender,NULL,p->sender.frame);
    fputs(",\"source\":",f);navigation_read_json(f,&p->source,p->frame);fputc('}',f);
}
static void navigation_dispatch_json(FILE *f,const struct navigation_dispatch *p) {
    fprintf(f,"{\"serial\":%lu,\"frame\":%lu,\"entry_pc\":%u,\"result_pc\":%u,\"ebp\":%u,\"parent_ebp\":%u,\"caller_pc\":%u,\"recipient\":%u,\"parent_actor_u32\":%u,\"local_actor_u32\":%u,\"frame_words_u32\":[%u,%u,%u],\"same_original_invocation\":true,\"native_getter_called_by_probe\":false,\"result_eax_u32\":%u,\"promotion_used_at_entry\":%s,\"previous_dispatch_serial\":%lu,\"latest_sender_at_entry\":%lu,\"latest_sender_at_result\":%lu,\"steering_serial_at_entry\":%lu,\"steering_serial_at_result\":%lu,\"direct_result_serials\":[",
        p->serial,p->frame,0x08240032u,0x082449f0u,p->ebp,p->header[0],p->header[1],p->header[2],
        p->parent_actor,p->local_actor,p->header[0],p->header[1],p->header[2],p->result,
        p->promoted?"true":"false",p->previous,p->latest_entry,p->latest_result,p->steering_entry,p->steering_result);
    for(unsigned i=0;i<p->direct_count;i++)fprintf(f,"%s%lu",i?",":"",p->direct_results[i]);
    fputs("],\"promotion\":",f);navigation_promotion_json(f,&p->promotion);
    fputs(",\"command_before_hex\":",f);bytes_json(f,p->before.hero+340,64);
    fputs(",\"command_result_hex\":",f);bytes_json(f,p->source.hero+340,64);
    fputs(",\"path_before_hex\":",f);bytes_json(f,p->before.hero+749,173);
    fputs(",\"path_result_hex\":",f);bytes_json(f,p->source.hero+749,173);
    fputs(",\"entry_source\":",f);navigation_read_json(f,&p->before,p->frame);
    fputs(",\"source\":",f);navigation_read_json(f,&p->source,p->frame);
    fputs(",\"path_calls\":[",f);
    for(unsigned i=0;i<p->path_count;i++) {
        const struct navigation_path_return *path=&p->paths[i];
        fprintf(f,"%s{\"site_pc\":%u,\"frame\":%lu,\"ebp\":%u,\"result_eax_u32\":%u,\"original_argument_words_u32\":[",
            i?",":"",path->site,p->frame,p->ebp,path->result);
        for(unsigned j=0;j<6;j++)fprintf(f,"%s%u",j?",":"",path->args[j]);
        fputs("],\"command_result_hex\":",f);bytes_json(f,path->source.hero+340,64);
        fputs(",\"path_result_hex\":",f);bytes_json(f,path->source.hero+749,173);
        fputs(",\"source\":",f);navigation_read_json(f,&path->source,p->frame);fputc('}',f);
    }
    fputs("]}",f);
}
static void navigation_flush_dispatch(void) {
    if(!navigation_log)return;
    for(unsigned i=0;i<navigation_dispatch_ring_count;i++) {
        if(navigation_dispatch_records==NAV_STEERING_CAP) {
            navigation_dropped++;navigation_bad(NAV_LIMIT);continue;
        }
        fputs("{\"event\":\"movement_result\",\"observation\":",navigation_log);
        navigation_dispatch_json(navigation_log,&navigation_dispatch_ring[i]);fputs("}\n",navigation_log);
        navigation_dispatch_records++;
    }
    navigation_dispatch_ring_count=0;
}

/* This is the actual event-type2 press branch after its FSTP float store.
 * Every observation invalidates old proof, including equal float32 stamps.
 */
__attribute__((cdecl,noinline,used)) static void navigation_after_press(const uint32_t *r) {
    int saved_errno=errno;
    if(navigation_installed) {
        navigation_press_serial++;
        navigation_source_latest.available=0;navigation_source_pending_available=0;navigation_press_available=0;
        navigation_result_pending_available=0;
        navigation_dispatch_invalidate();
        uint32_t controller=0,argument=0;
        if(!navigation_frame_bound||!read_exact(0x08906e18,&controller,4)||controller!=r[0]||
           !navigation_u32_at(r[2],8,&argument)||argument!=controller||
           !navigation_collect(&navigation_press_source))navigation_bad(NAV_CALLER);
        else navigation_press_available=1;
    }
    errno=saved_errno;
}
static unsigned navigation_message_kind(const unsigned char *message,uint32_t return_pc) {
    if(u32(message,0)!=0x08727988||u32(message,4)!=4)return 0;
    for(unsigned i=8;i<20;i+=4)if(u32(message,i))return 0;
    for(unsigned i=40;i<68;i+=4)if(u32(message,i))return 0;
    if((return_pc==0x080c7510||return_pc==0x080b9a1a)&&
       u32(message,20)==2&&u32(message,32)==1)return 1;
    if(return_pc==0x080c75f9&&u32(message,20)==2&&u32(message,32)==0)return 3;
    if(return_pc==0x080c7377) {
        for(unsigned i=20;i<40;i+=4)if(u32(message,i))return 0;
        return 2;
    }
    return 0;
}
__attribute__((cdecl,noinline,used)) static void navigation_source_entry(const uint32_t *r) {
    int saved_errno=errno;
    struct navigation_movement_source p;struct navigation_read s;
    memset(&p,0,sizeof(p));
    if(!navigation_installed)goto out;
    p.serial=++navigation_source_observations;p.frame=navigation_frame+1;p.helper_frame=r[2];
    if(navigation_source_pending_available) {navigation_bad(NAV_PAIR);navigation_source_latest.available=0;}
    navigation_source_pending_available=0;
    if(!read_exact(p.helper_frame,p.header,sizeof(p.header)))goto fail;
    /* Unrelated helper users must not displace the actual hero/controller proof. */
    if(!navigation_collect(&s))goto fail;
    if(p.header[2]!=s.pan_root&&p.header[3]!=s.actor)goto out;
    navigation_source_latest.available=0;
    p.controller=p.header[2];p.recipient=p.header[3];p.producer_frame=p.header[0];p.return_pc=p.header[1];
    /* Other ordinary messages are not malformed held/point/Stop observations.
     * They invalidate lineage without turning normal input into a refusal.
     */
    if(p.return_pc!=0x080c7510&&p.return_pc!=0x080c7377&&
       p.return_pc!=0x080b9a1a&&p.return_pc!=0x080c75f9)goto out;
    uint32_t producer_argument=0;
    if(!navigation_frame_bound||p.controller!=s.pan_root||r[0]!=p.controller||p.recipient!=s.actor||
       p.producer_frame<=p.helper_frame||p.producer_frame-p.helper_frame>0x10000||
       !navigation_u32_at(p.producer_frame,8,&producer_argument)||producer_argument!=p.controller||
       (p.return_pc==0x080b9a1a&&s.controller_selected_ref!=s.hero_ref)||
       !navigation_direct_call(p.return_pc,0x080c6172)||
       !read_exact(p.return_pc-5,p.call,5)||!read_exact(p.header[4],p.before,sizeof(p.before)))goto fail;
    p.kind=navigation_message_kind(p.before,p.return_pc);
    if(!p.kind||u32(p.before,36)||!s.press_serial||!navigation_press_matches(&s)||
       !read_exact(p.recipient,p.recipient_before,sizeof(p.recipient_before))||
       memcmp(p.recipient_before,s.hero,sizeof(p.recipient_before)))goto fail;
    p.source=s;
    p.callsite=p.return_pc-5;p.press_serial=s.press_serial;p.press_bits=s.press_bits;
    p.hero_ref=s.hero_ref;p.hero_type=u32(s.hero,16);p.manager=s.manager;p.game=s.game;
    p.clock_root=s.clock_root;p.objects=s.objects;p.available=1;
    navigation_source_pending=p;navigation_source_pending_available=1;goto out;
fail:
    navigation_source_latest.available=0;navigation_bad(NAV_CALLER);
out:
    errno=saved_errno;
}
__attribute__((cdecl,noinline,used)) static void navigation_normalizer_result(const uint32_t *r) {
    int saved_errno=errno;
    struct navigation_movement_source *p=&navigation_source_pending;
    uint32_t header[5];
    if(!navigation_installed||!navigation_source_pending_available)goto out;
    if(p->normalizer_seen||p->kind==2||p->helper_frame<108||
       p->helper_frame!=r[2]||p->frame!=navigation_frame+1||
       r[3]!=p->helper_frame-108||r[4]!=p->header[4]||r[1]!=p->recipient||
       !read_exact(p->helper_frame,header,sizeof(header))||memcmp(header,p->header,sizeof(header))||
       !navigation_direct_call(0x080c61de,0x080c5846)||
       !read_exact(p->helper_frame-104,p->normalizer_args,sizeof(p->normalizer_args))||
       !read_exact(p->helper_frame-56,p->normalizer_output,sizeof(p->normalizer_output)))goto fail;
    if(p->normalizer_args[0]!=p->controller||p->normalizer_args[1]!=p->helper_frame-56||
       p->normalizer_args[2]!=p->helper_frame-52||p->normalizer_args[3]!=p->helper_frame-48||
       p->normalizer_args[4]!=p->helper_frame-44||p->normalizer_args[5]!=p->recipient||
       p->normalizer_args[6])goto fail;
    p->normalizer_result=r[7];p->normalizer_stack=r[3]+4;p->normalizer_seen=1;
    goto out;
fail:
    navigation_source_pending_available=0;navigation_source_latest.available=0;navigation_bad(NAV_PAIR);
out:
    errno=saved_errno;
}
__attribute__((cdecl,noinline,used)) static void navigation_source_result(const uint32_t *r) {
    int saved_errno=errno;
    struct navigation_movement_source p=navigation_source_pending;
    struct navigation_read s;uint32_t header[5];
    if(!navigation_installed||!navigation_source_pending_available)goto out;
    navigation_source_pending_available=0;
    if((p.kind==2&&p.normalizer_seen)||(p.kind!=2&&!p.normalizer_seen))goto fail;
    if(p.helper_frame!=r[2]||p.frame!=navigation_frame+1||
       !read_exact(r[2],header,sizeof(header))||memcmp(header,p.header,sizeof(header))||
       !navigation_collect(&s)||!navigation_source_matches(&p,&s)||
       (p.return_pc==0x080b9a1a&&s.controller_selected_ref!=s.hero_ref)||
       !navigation_direct_call(p.return_pc,0x080c6172)||
       !read_exact(p.header[4],p.after,sizeof(p.after))||
       !read_exact(p.recipient,p.recipient_after,sizeof(p.recipient_after))||
       memcmp(p.recipient_after,s.hero,sizeof(p.recipient_after))||
       navigation_message_kind(p.after,p.return_pc)!=p.kind)goto fail;
    /* Mapping may change only xy/support; do not infer recipient acceptance. */
    for(unsigned i=0;i<68;i++)if((i<24||i>=40||(i>=32&&i<36))&&p.before[i]!=p.after[i])goto fail;
    if(p.kind==2&&memcmp(p.before,p.after,sizeof(p.before)))goto fail;
    p.result=r[7];
    if(navigation_source_ring_count==NAV_RING_CAP) {
        navigation_dropped++;navigation_bad(NAV_OVERFLOW);goto fail;
    }
    navigation_source_ring[navigation_source_ring_count].physical=0;
    navigation_source_ring[navigation_source_ring_count++].data.movement=p;navigation_source_latest=p;goto out;
fail:
    navigation_source_latest.available=0;navigation_bad(NAV_PAIR);
out:
    errno=saved_errno;
}
/* The observer computes signed cells: give it an empty, masked FP environment
 * instead of using the caller's possibly full x87 stack/unmasked exceptions.
 * FXRSTOR restores the exact incoming x87/SSE state before source replay.
 */
#define NAV_SAVE "pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); fninit; movl $0x1f80,516(%esp); ldmxcsr 516(%esp);"
#define NAV_RESTORE "fxrstor (%esp); movl 512(%esp),%esp; popal; popfl;"
__attribute__((naked,used)) static void navigation_pan_hook(void) {
    __asm__ volatile(NAV_SAVE "subl $8,%esp; pushl $1; pushl %eax; call navigation_after_steering; addl $16,%esp;" NAV_RESTORE
        "movl -240(%ebp),%edx; pushl $0x0824996a; ret;");
}
__attribute__((naked,used)) static void navigation_goal_hook(void) {
    __asm__ volatile(NAV_SAVE "subl $8,%esp; pushl $2; pushl %eax; call navigation_after_steering; addl $16,%esp;" NAV_RESTORE
        "movl %eax,-264(%ebp); pushl $0x082499b9; ret;");
}
__attribute__((naked,used)) static void navigation_press_hook(void) {
    __asm__ volatile(NAV_SAVE "subl $12,%esp; pushl %eax; call navigation_after_press; addl $16,%esp;" NAV_RESTORE
        "movl %esi,-176(%ebp); pushl $0x080c6513; ret;");
}
__attribute__((naked,used)) static void navigation_source_entry_hook(void) {
    __asm__ volatile("pushl %ebp; movl %esp,%ebp; pushl %esi; pushl %ebx;"
        NAV_SAVE "subl $12,%esp; pushl %eax; call navigation_source_entry; addl $16,%esp;" NAV_RESTORE
        "pushl $0x080c6177; ret;");
}
__attribute__((naked,used)) static void navigation_source_result_hook(void) {
    __asm__ volatile(NAV_SAVE "subl $12,%esp; pushl %eax; call navigation_source_result; addl $16,%esp;" NAV_RESTORE
        "leal -8(%ebp),%esp; popl %ebx; popl %esi; pushl $0x080c62d3; ret;");
}
__attribute__((naked,used)) static void navigation_normalizer_result_hook(void) {
    __asm__ volatile(NAV_SAVE "subl $12,%esp; pushl %eax; call navigation_normalizer_result; addl $16,%esp;" NAV_RESTORE
        "addl $32,%esp; testb %al,%al; pushl $0x080c61e3; ret;");
}
__attribute__((naked,used)) static void navigation_ray_result_hook(void) {
    __asm__ volatile(NAV_SAVE "subl $12,%esp; pushl %eax; call navigation_ray_result; addl $16,%esp;" NAV_RESTORE
        "addl $16,%esp; testb %al,%al; pushl $0x08249c76; ret;");
}
__attribute__((naked,used)) static void navigation_cell_lookup_hook(void) {
    __asm__ volatile(NAV_SAVE "subl $12,%esp; pushl %eax; call navigation_cell_lookup_result; addl $16,%esp;" NAV_RESTORE
        "movl %eax,%ebx; addl $16,%esp; pushl $0x08230cd5; ret;");
}
__attribute__((naked,used)) static void navigation_passability_surface_hook(void) {
    __asm__ volatile(NAV_SAVE "subl $8,%esp; pushl $0x0824578c; pushl %eax; call navigation_passability_result; addl $16,%esp;" NAV_RESTORE
        "addl $16,%esp; testb %al,%al; pushl $0x08245791; ret;");
}
__attribute__((naked,used)) static void navigation_passability_ground_hook(void) {
    __asm__ volatile(NAV_SAVE "subl $8,%esp; pushl $0x08245ab4; pushl %eax; call navigation_passability_result; addl $16,%esp;" NAV_RESTORE
        "addl $16,%esp; testb %al,%al; pushl $0x08245ab9; ret;");
}
__attribute__((naked,used)) static void navigation_result_hook(void) {
    __asm__ volatile(NAV_SAVE "subl $12,%esp; pushl %eax; call navigation_after_result; addl $16,%esp;" NAV_RESTORE
        "leal -12(%ebp),%esp; popl %ebx; popl %esi; pushl $0x0824aad5; ret;");
}
__attribute__((naked,used)) static void navigation_promotion_hook(void) {
    __asm__ volatile(NAV_SAVE "subl $12,%esp; pushl %eax; call navigation_after_promotion; addl $16,%esp;" NAV_RESTORE
        "movl $16,%ecx; pushl $0x08233fa9; ret;");
}
__attribute__((naked,used)) static void navigation_dispatch_entry_hook(void) {
    __asm__ volatile("pushl %ebp; movl %esp,%ebp; pushl %edi; pushl %esi; pushl %ebx;"
        NAV_SAVE "subl $12,%esp; pushl %eax; call navigation_dispatch_entry; addl $16,%esp;" NAV_RESTORE
        "pushl $0x08240038; ret;");
}
__attribute__((naked,used)) static void navigation_path_return1_hook(void) {
    __asm__ volatile(NAV_SAVE "subl $8,%esp; pushl $0x082411d5; pushl %eax; call navigation_after_path; addl $16,%esp;" NAV_RESTORE
        "addl $32,%esp; testl %eax,%eax; pushl $0x082411da; ret;");
}
__attribute__((naked,used)) static void navigation_path_return2_hook(void) {
    __asm__ volatile(NAV_SAVE "subl $8,%esp; pushl $0x08242b65; pushl %eax; call navigation_after_path; addl $16,%esp;" NAV_RESTORE
        "addl $32,%esp; testl %eax,%eax; pushl $0x08242b6a; ret;");
}
__attribute__((naked,used)) static void navigation_dispatch_result_hook(void) {
    __asm__ volatile(NAV_SAVE "subl $12,%esp; pushl %eax; call navigation_dispatch_result; addl $16,%esp;" NAV_RESTORE
        "leal -12(%ebp),%esp; popl %ebx; popl %esi; pushl $0x082449f5; ret;");
}
__attribute__((naked,used)) static void navigation_physical_step_hook(void) {
    __asm__ volatile(NAV_SAVE "subl $12,%esp; pushl %eax; call navigation_physical_step; addl $16,%esp;" NAV_RESTORE
        "movl -740(%ebp),%ecx; pushl $0x082dac2d; ret;");
}
#undef NAV_SAVE
#undef NAV_RESTORE
#define NAV_SITE_COUNT 17u
static const uintptr_t navigation_sites[NAV_SITE_COUNT] __attribute__((used))={0x08249964,0x082499b3,0x080c650d,0x080c6172,0x080c62ce,0x0824aad0,
    0x08233fa4,0x08240032,0x082411d5,0x08242b65,0x082449f0,0x080c61de,0x08249c71,0x082dac27,
    0x0824578c,0x08245ab4,0x08230cd0};
static const unsigned navigation_lengths[NAV_SITE_COUNT] __attribute__((used))={6,6,6,5,5,5,5,6,5,5,5,5,5,6,5,5,5};
static const unsigned char navigation_signatures[NAV_SITE_COUNT][6] __attribute__((used))={
    {0x8b,0x95,0x10,0xff,0xff,0xff},
    {0x89,0x85,0xf8,0xfe,0xff,0xff},
    {0x89,0xb5,0x50,0xff,0xff,0xff},
    {0x55,0x89,0xe5,0x56,0x53},
    {0x8d,0x65,0xf8,0x5b,0x5e},
    {0x8d,0x65,0xf4,0x5b,0x5e},
    {0xb9,0x10,0,0,0},
    {0x55,0x89,0xe5,0x57,0x56,0x53},
    {0x83,0xc4,0x20,0x85,0xc0},
    {0x83,0xc4,0x20,0x85,0xc0},
    {0x8d,0x65,0xf4,0x5b,0x5e},
    {0x83,0xc4,0x20,0x84,0xc0},
    {0x83,0xc4,0x10,0x84,0xc0},
    {0x8b,0x8d,0x1c,0xfd,0xff,0xff},
    {0x83,0xc4,0x10,0x84,0xc0},
    {0x83,0xc4,0x10,0x84,0xc0},
    {0x89,0xc3,0x83,0xc4,0x10}
};
static void *const navigation_hooks[NAV_SITE_COUNT] __attribute__((used))={
    (void *)navigation_pan_hook,(void *)navigation_goal_hook,(void *)navigation_press_hook,
    (void *)navigation_source_entry_hook,(void *)navigation_source_result_hook,(void *)navigation_result_hook,
    (void *)navigation_promotion_hook,(void *)navigation_dispatch_entry_hook,(void *)navigation_path_return1_hook,
    (void *)navigation_path_return2_hook,(void *)navigation_dispatch_result_hook,(void *)navigation_normalizer_result_hook,
    (void *)navigation_ray_result_hook,(void *)navigation_physical_step_hook,
    (void *)navigation_passability_surface_hook,(void *)navigation_passability_ground_hook,
    (void *)navigation_cell_lookup_hook
};
static const unsigned char navigation_cell_lookup_source[69]={
    0x55,0x89,0xe5,0x57,0x56,0x53,0x83,0xec,0x0c,0x8b,0x7d,0x08,0x8b,0x75,0x0c,0x8a,
    0x45,0x14,0x88,0x45,0xef,0xc6,0x45,0xee,0x00,0x83,0x3d,0x68,0x8b,0xba,0x08,0x00,
    0x75,0x0c,0xa1,0x40,0x92,0xb8,0x08,0x8b,0x00,0xa3,0x68,0x8b,0xba,0x08,0x83,0xec,
    0x04,0xff,0x75,0x10,0x56,0xff,0x35,0x68,0x8b,0xba,0x08,0xe8,0x22,0xc5,0xeb,0xff,
    0x89,0xc3,0x83,0xc4,0x10
};
static const unsigned char navigation_ray_frame_source[21]={
    0x55,0x89,0xe5,0x57,0x56,0x53,0x81,0xec,0x5c,0x01,0x00,0x00,0x8b,0x45,0x08,0x89,
    0x85,0x04,0xff,0xff,0xff
};
static const unsigned char navigation_ray_check_source[91]={
    0x8d,0x45,0xa8,0x89,0x85,0xd0,0xfe,0xff,0xff,0x8b,0x95,0x04,0xff,0xff,0xff,0xb8,
    0x00,0x00,0x00,0x00,0x8a,0x42,0x24,0x66,0xc7,0x45,0xa8,0x00,0x00,0x8b,0x8d,0x00,
    0xff,0xff,0xff,0x89,0x4d,0xac,0x89,0x5d,0xb0,0x88,0x45,0xb4,0x83,0xec,0x08,0xff,
    0xb5,0xd0,0xfe,0xff,0xff,0x8d,0x45,0xc8,0x50,0xe8,0x41,0xc5,0xe8,0xff,0x83,0xc4,
    0x08,0x8d,0x55,0xc8,0x52,0xff,0xb5,0x04,0xff,0xff,0xff,0xe8,0x79,0xb8,0xff,0xff,
    0x83,0xc4,0x10,0x84,0xc0,0x0f,0x85,0xee,0x0d,0x00,0x00
};
static const unsigned char navigation_ray_cell_source[75]={
    0x55,0x89,0xe5,0x83,0xec,0x04,0x8b,0x4d,0x08,0x8b,0x55,0x0c,0x66,0x8b,0x02,0x66,
    0x89,0x01,0xdb,0x42,0x04,0xd9,0x05,0x68,0x71,0x6d,0x08,0xdc,0xc9,0xd9,0xc9,0xd9,
    0x7d,0xfe,0x66,0x8b,0x45,0xfe,0xb4,0x0c,0x66,0x89,0x45,0xfc,0xd9,0x6d,0xfc,0xdb,
    0x59,0x04,0xd9,0x6d,0xfe,0xdb,0x42,0x08,0xde,0xc9,0xd9,0x6d,0xfc,0xdb,0x59,0x08,
    0xd9,0x6d,0xfe,0x8a,0x42,0x0c,0x88,0x41,0x0c,0xc9,0xc3
};
static const unsigned char navigation_passability_wrapper_frame[18]={
    0x55,0x89,0xe5,0x57,0x56,0x53,0x83,0xec,0x2c,0x8b,0x75,0x08,0x8b,0x45,0x0c,0x89,0x45,0xd4
};
static const unsigned char navigation_passability_wrapper_call[30]={
    0x83,0xec,0x04,0x50,0xff,0x75,0xd4,0x56,0xe8,0x64,0x00,0x00,0x00,0xba,0x00,0x00,
    0x00,0x00,0x88,0xc2,0x89,0xd0,0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3
};
static const unsigned char navigation_passability_leaf_prefix[315]={
    0x55,0x89,0xe5,0x57,0x56,0x53,0x83,0xec,0x74,0x8b,0x7d,0x08,0x8b,0x45,0x0c,0x89,
    0x45,0xd4,0x50,0xff,0x35,0x68,0x8b,0xba,0x08,0xe8,0x1a,0x7b,0xea,0xff,0x89,0xc3,
    0x83,0xc4,0x10,0xb8,0x00,0x00,0x00,0x00,0x85,0xdb,0x0f,0x84,0xe5,0x06,0x00,0x00,
    0x68,0x60,0x89,0xba,0x08,0x68,0x24,0x8b,0xba,0x08,0xff,0x75,0xd4,0x53,0xe8,0xc9,
    0xfd,0xff,0xff,0x88,0x45,0xd3,0x83,0xc4,0x10,0xf6,0x87,0x00,0x02,0x00,0x00,0x08,
    0x75,0x2b,0x83,0x7f,0x0c,0x10,0x76,0x18,0x83,0xec,0x08,0xff,0x77,0x10,0xff,0x35,
    0x60,0xad,0xb8,0x08,0xe8,0xb3,0x13,0xef,0xff,0x83,0xc4,0x10,0x84,0xc0,0x75,0x0d,
    0xf6,0x87,0xf4,0x01,0x00,0x00,0xf0,0x0f,0x84,0x83,0x00,0x00,0x00,0xb8,0x00,0x00,
    0x00,0x00,0x8a,0x43,0x1f,0x83,0xe0,0x0f,0x83,0xf8,0x08,0x7f,0x0c,0x83,0xf8,0x05,
    0x7d,0x17,0x83,0xf8,0x03,0x74,0x12,0xeb,0x67,0x3d,0x90,0x00,0x00,0x00,0x74,0x2c,
    0x3d,0xa0,0x00,0x00,0x00,0x74,0x25,0xeb,0x57,0xb8,0x00,0x00,0x00,0x00,0xf6,0x05,
    0xc8,0x6c,0x90,0x08,0x04,0x0f,0x84,0x5a,0x06,0x00,0x00,0x83,0x7f,0x0c,0x10,0x0f,
    0x87,0x50,0x06,0x00,0x00,0xb0,0x01,0xe9,0x49,0x06,0x00,0x00,0x8b,0x87,0xf4,0x01,
    0x00,0x00,0xa8,0xf0,0x74,0x2a,0xa9,0x00,0x00,0x20,0x00,0x75,0x23,0xb8,0x00,0x00,
    0x00,0x00,0xf6,0x05,0xc8,0x6c,0x90,0x08,0x04,0x0f,0x84,0x26,0x06,0x00,0x00,0x83,
    0x7f,0x0c,0x10,0x0f,0x87,0x1c,0x06,0x00,0x00,0xb0,0x01,0xe9,0x15,0x06,0x00,0x00,
    0xf6,0x43,0x1e,0x01,0x0f,0x84,0x41,0x03,0x00,0x00,0x83,0xec,0x04,0x6a,0x00,0xff,
    0x75,0xd4,0xff,0x35,0x68,0x8b,0xba,0x08,0xe8,0xf7,0x7d,0xea,0xff,0x89,0xc3,0x83,
    0xc4,0x10,0x6a,0x01,0xff,0x75,0x10,0xff,0x75,0xd4,0x57,0xe8,0x04,0xb5,0xfe,0xff,
    0x83,0xc4,0x10,0x84,0xc0,0x0f,0x84,0xed,0x02,0x00,0x00
};
static const unsigned char navigation_passability_ground_source[24]={
    0x6a,0x01,0x6a,0x00,0xff,0x75,0xd4,0x57,0xe8,0xdc,0xb1,0xfe,0xff,0x83,0xc4,0x10,
    0x84,0xc0,0x0f,0x84,0x71,0x02,0x00,0x00
};
/* Full contiguous source-owned pointer/pan/goal arithmetic, including both
 * patched sites, must agree BEFORE installation. Original files stay intact.
 */
static const unsigned char navigation_steering_source[148]={
    0xc7,0x85,0x10,0xff,0xff,0xff,0x00,0x00,0x00,0x00,0xc7,0x85,0x14,0xff,0xff,0xff,
    0x00,0x00,0x00,0x00,0xe8,0x9c,0x87,0x17,0x00,0x8b,0x78,0x04,0x8b,0x70,0x08,0x83,
    0xec,0x04,0x8d,0x85,0x14,0xff,0xff,0xff,0x50,0x8d,0x85,0x10,0xff,0xff,0xff,0x50,
    0x6a,0xff,0xe8,0x64,0xd6,0xe6,0xff,0x89,0x04,0x24,0xe8,0x2c,0x2c,0xe7,0xff,0x8b,
    0x95,0x10,0xff,0xff,0xff,0x8d,0x94,0x57,0x00,0xfe,0xff,0xff,0x8b,0x8d,0x04,0xff,
    0xff,0xff,0x8b,0x41,0x1c,0x01,0xd0,0x8b,0x8d,0x14,0xff,0xff,0xff,0x8d,0x8c,0x4e,
    0x80,0xfe,0xff,0xff,0x01,0xc8,0x8b,0x75,0x0c,0x89,0x46,0x04,0x89,0x85,0xfc,0xfe,
    0xff,0xff,0x89,0xd0,0xc1,0xe8,0x1f,0x01,0xc2,0xd1,0xfa,0x8b,0xb5,0x04,0xff,0xff,
    0xff,0x8b,0x46,0x20,0x29,0xd0,0x01,0xc8,0x8b,0x55,0x0c,0x89,0x42,0x08,0x89,0x85,
    0xf8,0xfe,0xff,0xff
};
static const unsigned char navigation_camera_source[35]={
    0x55,0x89,0xe5,0x83,0xec,0x0c,0x8b,0x55,0x08,0xff,0x75,0x10,0xff,0x75,0x0c,0x66,
    0x8b,0x42,0x48,0x25,0xff,0xff,0x00,0x00,0xff,0x74,0x82,0x08,0xe8,0x8f,0xd9,0x01,
    0x00,0xc9,0xc3
};
static const unsigned char navigation_view_source[24]={
    0x55,0x89,0xe5,0x8b,0x4d,0x08,0x8b,0x51,0x24,0x8b,0x45,0x0c,0x89,0x10,0x8b,0x51,
    0x28,0x8b,0x45,0x10,0x89,0x10,0x5d,0xc3
};
static const unsigned char navigation_result_source[8]={0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3};
static const unsigned char navigation_dispatch_entry_source[21]={
    0x55,0x89,0xe5,0x57,0x56,0x53,0x81,0xec,0x9c,0x02,0,0,0x8b,0x45,0x08,0x89,0x85,0x60,0xfd,0xff,0xff
};
static const unsigned char navigation_promotion_source[48]={
    0x8d,0xbb,0x54,0x01,0,0,0x8d,0xb3,0,0x01,0,0,0xfc,0xb9,0x10,0,
    0,0,0xf3,0xa5,0x81,0xa3,0,0x02,0,0,0xff,0xf7,0xff,0xff,
    0x66,0xc7,0x83,0xfc,0,0,0,0,0,0x66,0xc7,0x83,0xfe,0,0,0,0,0
};
/* Full original caller binds the normalizer's stack locals and later lookup. */
static const unsigned char navigation_input_helper_source[355]={
    0x55,0x89,0xe5,0x56,0x53,0x83,0xec,0x40,0x8b,0x75,0x0c,0x8b,0x5d,0x10,0x8b,0x43,
    0x04,0x83,0xf8,0x04,0x0f,0x94,0xc2,0x3d,0x05,0x01,0x00,0x00,0x0f,0x94,0xc0,0x08,
    0xc2,0x0f,0x84,0x2b,0x01,0x00,0x00,0x83,0x7b,0x14,0x00,0x0f,0x84,0x21,0x01,0x00,
    0x00,0x83,0x7b,0x20,0x02,0x0f,0x84,0x17,0x01,0x00,0x00,0x8b,0x43,0x18,0x89,0x45,
    0xc8,0x8b,0x43,0x1c,0x89,0x45,0xcc,0xc7,0x45,0xd0,0x00,0x00,0x00,0x00,0x83,0xec,
    0x04,0x6a,0x00,0x56,0x8d,0x45,0xd4,0x50,0x8d,0x45,0xd0,0x50,0x8d,0x45,0xcc,0x50,
    0x8d,0x45,0xc8,0x50,0xff,0x75,0x08,0xe8,0x68,0xf6,0xff,0xff,0x83,0xc4,0x20,0x84,
    0xc0,0x0f,0x84,0xdb,0x00,0x00,0x00,0x8d,0x55,0xd8,0x66,0xc7,0x45,0xd8,0x00,0x00,
    0x8b,0x45,0xc8,0x89,0x45,0xdc,0x8b,0x45,0xcc,0x89,0x45,0xe0,0x8b,0x45,0xd0,0x88,
    0x45,0xe4,0x83,0xec,0x08,0x52,0x8d,0x45,0xe8,0x50,0xe8,0x43,0xff,0x00,0x00,0x83,
    0xc4,0x08,0x8b,0x55,0xf0,0xc1,0xe2,0x0d,0x0b,0x55,0xec,0x8b,0x45,0xd0,0xc1,0xe0,
    0x1a,0x09,0xc2,0x52,0x68,0x18,0x01,0xbb,0x08,0xe8,0x8a,0x34,0x58,0x00,0x89,0xc1,
    0x83,0xc4,0x10,0x85,0xc0,0x74,0x6a,0x8b,0x00,0x25,0xff,0x1f,0x00,0x00,0xba,0x00,
    0x00,0x00,0x00,0x52,0x50,0xdf,0x2c,0x24,0x8d,0x64,0x24,0x08,0xd9,0x05,0x00,0x65,
    0x6d,0x08,0xdc,0xc1,0xd9,0x05,0x04,0x65,0x6d,0x08,0xdc,0xca,0xd9,0xca,0xd9,0x7d,
    0xc6,0x66,0x8b,0x45,0xc6,0xb4,0x0c,0x66,0x89,0x45,0xc4,0xd9,0x6d,0xc4,0xdb,0x5d,
    0xc8,0xd9,0x6d,0xc6,0x8b,0x01,0xc1,0xe8,0x0d,0x25,0xff,0x1f,0x00,0x00,0xba,0x00,
    0x00,0x00,0x00,0x52,0x50,0xdf,0x2c,0x24,0x8d,0x64,0x24,0x08,0xde,0xc1,0xde,0xc9,
    0xd9,0x6d,0xc4,0xdb,0x5d,0xcc,0xd9,0x6d,0xc6,0x8b,0x01,0xc1,0xe8,0x1a,0x89,0x45,
    0xd0,0x8b,0x45,0xc8,0x89,0x43,0x18,0x8b,0x45,0xcc,0x89,0x43,0x1c,0x8b,0x45,0xd0,
    0x89,0x43,0x24,0x81,0x7b,0x04,0x05,0x01,0x00,0x00,0x75,0x06,0x8b,0x45,0xd4,0x89,
    0x43,0x20,0x83,0xec,0x08,0x8b,0x06,0x53,0x56,0xff,0x50,0x1c,0x8d,0x65,0xf8,0x5b,
    0x5e,0x5d,0xc3
};
/* Complete selected point projection and inverse-vector owners, immutable
 * linux1002 code bytes. These are guarded, not detoured or called.
 */
static const unsigned char navigation_point_source[179]={
    0x55,0x89,0xe5,0x57,0x56,0x53,0x83,0xec,0x3c,0x8b,0x5d,0x08,0x8b,0x75,0x14,0x8d,
    0x7d,0xc8,0x0f,0xbf,0x55,0x0c,0x8b,0x0d,0xe0,0xb7,0xbb,0x08,0x83,0xc1,0x0c,0x66,
    0x8b,0x41,0x0c,0x25,0xff,0xff,0x00,0x00,0xd1,0xf8,0x29,0xc2,0x52,0xdb,0x04,0x24,
    0xd8,0x8b,0x70,0x0b,0x00,0x00,0xdb,0x43,0x14,0xde,0xc1,0x0f,0xbf,0x55,0x10,0x66,
    0x8b,0x41,0x08,0x25,0xff,0xff,0x00,0x00,0xd1,0xf8,0x29,0xc2,0x89,0x14,0x24,0xdb,
    0x04,0x24,0x8d,0x64,0x24,0xfc,0xd8,0x8b,0x70,0x0b,0x00,0x00,0xdb,0x43,0x18,0xde,
    0xc1,0xd9,0xc9,0xd9,0x5d,0xc8,0xd9,0x5d,0xcc,0xb8,0x00,0x00,0x00,0x00,0x89,0x45,
    0xd0,0x57,0x8d,0x45,0xd8,0x50,0xe8,0xab,0x65,0xff,0xff,0xd9,0x7d,0xc6,0x66,0x8b,
    0x45,0xc6,0xb4,0x0c,0x66,0x89,0x45,0xc4,0xd9,0x45,0xd8,0xd9,0x6d,0xc4,0xdb,0x5e,
    0x04,0xd9,0x6d,0xc6,0xd9,0x45,0xdc,0xd9,0x6d,0xc4,0xdb,0x5e,0x08,0xd9,0x6d,0xc6,
    0x89,0x34,0x24,0xff,0x73,0x04,0xe8,0xb1,0xdb,0x00,0x00,0x8d,0x65,0xf4,0x5b,0x5e,
    0x5f,0x5d,0xc3
};
static const unsigned char navigation_point_vector_source[83]={
    0x55,0x89,0xe5,0x8b,0x45,0x08,0x8b,0x55,0x0c,0xd9,0x02,0xd9,0xc0,0xd8,0x0d,0xd0,
    0x89,0x90,0x08,0xd9,0x42,0x04,0xd9,0xc0,0xd8,0x0d,0xcc,0x89,0x90,0x08,0xde,0xea,
    0xd9,0xc9,0xd8,0x0d,0xd8,0x89,0x90,0x08,0xd9,0xc9,0xd8,0x0d,0xc0,0x89,0x90,0x08,
    0xd9,0xca,0xd8,0x0d,0xc4,0x89,0x90,0x08,0xde,0xea,0xd9,0xc9,0xd8,0x0d,0xd8,0x89,
    0x90,0x08,0xd9,0xc9,0x8b,0x52,0x08,0xd9,0x18,0xd9,0x58,0x04,0x89,0x50,0x08,0x5d,
    0xc2,0x04,0x00
};
static const unsigned char navigation_physical_entry_source[85]={
    0x55,0x89,0xe5,0x57,0x56,0x53,0x81,0xec,0x6c,0x04,0x00,0x00,0x8b,0x45,0x08,0x89,
    0x85,0x7c,0xfd,0xff,0xff,0x8a,0x55,0x0c,0x88,0x95,0x7b,0xfd,0xff,0xff,0xd9,0x40,
    0x7c,0xd9,0x9d,0x74,0xfd,0xff,0xff,0xd9,0x80,0x80,0x00,0x00,0x00,0xd9,0x9d,0x70,
    0xfd,0xff,0xff,0xe8,0x70,0x6e,0x0f,0x00,0xdf,0x68,0x28,0xd9,0x9d,0x68,0xfd,0xff,
    0xff,0xe8,0x62,0x6e,0x0f,0x00,0xdf,0x68,0x20,0xd8,0xbd,0x68,0xfd,0xff,0xff,0xd9,
    0x9d,0x6c,0xfd,0xff,0xff
};
static const unsigned char navigation_physical_budget_source[195]={
    0xd9,0x85,0x6c,0xfd,0xff,0xff,0xd9,0x9d,0xfc,0xfc,0xff,0xff,0x80,0xbd,0x7b,0xfd,
    0xff,0xff,0x00,0x75,0x3e,0x8b,0x1d,0x7c,0xdf,0x4b,0x09,0x89,0xd9,0x8b,0x85,0x7c,
    0xfd,0xff,0xff,0x2b,0x48,0x54,0x83,0xf9,0x02,0x76,0x28,0xba,0x00,0x00,0x00,0x00,
    0x52,0x51,0xdf,0x2c,0x24,0x8d,0x64,0x24,0x08,0xd8,0x8d,0x6c,0xfd,0xff,0xff,0xd9,
    0x9d,0xfc,0xfc,0xff,0xff,0x83,0xf9,0x14,0x76,0x09,0x8b,0x95,0x7c,0xfd,0xff,0xff,
    0x89,0x5a,0x54,0xd9,0x85,0xfc,0xfc,0xff,0xff,0xd8,0x1d,0x0c,0x16,0x6f,0x08,0xdf,
    0xe0,0xf6,0xc4,0x45,0x75,0x0c,0xd9,0x05,0x0c,0x16,0x6f,0x08,0xd9,0x9d,0xfc,0xfc,
    0xff,0xff,0x8b,0x95,0x7c,0xfd,0xff,0xff,0x8b,0x82,0x75,0x03,0x00,0x00,0xc1,0xe0,
    0x10,0x50,0xdb,0x04,0x24,0x8d,0x64,0x24,0x04,0xd8,0x8d,0xfc,0xfc,0xff,0xff,0xd9,
    0xbd,0x8e,0xfd,0xff,0xff,0x66,0x8b,0x85,0x8e,0xfd,0xff,0xff,0xb4,0x0c,0x66,0x89,
    0x85,0x8c,0xfd,0xff,0xff,0xd9,0xad,0x8c,0xfd,0xff,0xff,0xdb,0x9d,0x1c,0xfd,0xff,
    0xff,0xd9,0xad,0x8e,0xfd,0xff,0xff,0x8b,0x8d,0x1c,0xfd,0xff,0xff,0x01,0x8a,0x79,
    0x03,0x00,0x00
};
static const unsigned char navigation_physical_clamp_source[4]={0x9a,0x99,0x99,0x3e};
static int navigation_guard(uintptr_t address,const unsigned char *expected,size_t length) {
    unsigned char bytes[sizeof(navigation_point_source)];
    return length<=sizeof(bytes)&&read_exact(address,bytes,length)&&!memcmp(bytes,expected,length);
}
static void navigation_end_log(void) {
    if(!navigation_log)return;
    navigation_flush_steering();navigation_flush_refusals();
    fprintf(navigation_log,"{\"event\":\"shutdown\",\"frame\":%lu,\"nav_records\":%lu,\"steering_records\":%lu,\"hook_observations\":%lu,\"movement_source_observations\":%lu,\"movement_source_records\":%lu,\"press_observations\":%lu,\"refusals\":%lu,\"refusal_records\":%lu,\"suppressed_refusal_occurrences\":%lu,\"dropped\":%lu,\"pending_pan_without_goal\":%s,\"pending_source_without_result\":%s,\"pending_goal_without_result\":%s,",
        navigation_frame,navigation_updates,navigation_steering_records,navigation_hook_serial,navigation_source_observations,navigation_source_records,navigation_press_serial,navigation_refusals,navigation_refusal_records,navigation_suppressed_refusals,navigation_dropped,navigation_pending_available?"true":"false",navigation_source_pending_available?"true":"false",navigation_result_pending_available?"true":"false");
    fprintf(navigation_log,"\"physical_step_observations\":%lu,\"physical_step_records\":%lu,",
        navigation_physical_observations,navigation_physical_records);
    fprintf(navigation_log,"\"movement_result_records\":%lu,\"pending_dispatch_without_result\":%s,\"issue_counts\":{",
        navigation_dispatch_records,navigation_dispatch_pending.available?"true":"false");
    for(unsigned i=0;i<NAV_ISSUE_COUNT;i++)fprintf(navigation_log,"%s\"%s\":%lu",i?",":"",navigation_issue_names[i],navigation_issue_counts[i]);
    fputs("},\"source_admitted\":false,\"route_admitted\":false}\n",navigation_log);
    fclose(navigation_log);navigation_log=NULL;
}
static void navigation_refuse(const char *reason) {
    navigation_refusals++;
    fprintf(stderr,"[navigation-trace] REFUSED: %s\n",reason);
    if(navigation_log)fprintf(navigation_log,"{\"event\":\"refusal\",\"reason\":\"%s\",\"count\":1}\n",reason);
    navigation_end_log();_exit(2);
}
__attribute__((constructor)) static void install_navigation_trace(void) {
    const char *enabled=getenv("SACRED_ROUTE_NAV_TRACE");
    navigation_requested=enabled&&!strcmp(enabled,"1");
    if(!navigation_requested)return;
    const char *dir=getenv("SACRED_ROUTE_DIR");
    if(!dir||!*dir)navigation_refuse("owned route directory required");
    char path[PATH_MAX];int n=snprintf(path,sizeof(path),"%s/navigation-trace.jsonl",dir);
    if(n<0||(size_t)n>=sizeof(path))navigation_refuse("log path");
    navigation_log=fopen(path,"wx");if(!navigation_log)navigation_refuse("exclusive trace log");
    if(!navigation_guard(0x08249925,navigation_steering_source,sizeof(navigation_steering_source))||
       !navigation_guard(0x08249872,navigation_ray_frame_source,sizeof(navigation_ray_frame_source))||
       !navigation_guard(0x08249c21,navigation_ray_check_source,sizeof(navigation_ray_check_source))||
       !navigation_guard(0x080d61a0,navigation_ray_cell_source,sizeof(navigation_ray_cell_source))||
       !navigation_guard(0x082454ea,navigation_passability_wrapper_frame,sizeof(navigation_passability_wrapper_frame))||
       !navigation_guard(0x082455eb,navigation_passability_wrapper_call,sizeof(navigation_passability_wrapper_call))||
       !navigation_guard(0x0824565c,navigation_passability_leaf_prefix,179)||
       !navigation_guard(0x0824565c+179,navigation_passability_leaf_prefix+179,136)||
       !navigation_guard(0x08245aa7,navigation_passability_ground_source,sizeof(navigation_passability_ground_source))||
       !navigation_guard(0x08230c90,navigation_cell_lookup_source,sizeof(navigation_cell_lookup_source))||
       !navigation_guard(0x082d9286,navigation_physical_entry_source,sizeof(navigation_physical_entry_source))||
       !navigation_guard(0x082dab70,navigation_physical_budget_source,177)||
       !navigation_guard(0x082dac21,navigation_physical_budget_source+177,18)||
       !navigation_guard(0x086f160c,navigation_physical_clamp_source,sizeof(navigation_physical_clamp_source))||
       !navigation_guard(0x080bc590,navigation_camera_source,sizeof(navigation_camera_source))||
       !navigation_guard(0x080d9f40,navigation_view_source,sizeof(navigation_view_source))||
       !navigation_guard(0x0824aad0,navigation_result_source,sizeof(navigation_result_source))||
       !navigation_guard(0x08240032,navigation_dispatch_entry_source,sizeof(navigation_dispatch_entry_source))||
       !navigation_guard(0x082449f0,navigation_result_source,sizeof(navigation_result_source))||
       !navigation_guard(0x08233f97,navigation_promotion_source,sizeof(navigation_promotion_source))||
       /* Keep navigation_guard's original179-byte per-read stack bound. */
       !navigation_guard(0x080c6172,navigation_input_helper_source,179)||
       !navigation_guard(0x080c6172+179,navigation_input_helper_source+179,
                         sizeof(navigation_input_helper_source)-179)||
       !navigation_guard(0x080dfc28,navigation_point_source,sizeof(navigation_point_source))||
       !navigation_guard(0x080d624e,navigation_point_vector_source,sizeof(navigation_point_vector_source)))
        navigation_refuse("source-owned camera, steering, point projection/vector, promotion and complete movement ABI bytes");
    unsigned char current[6];
    for(unsigned i=0;i<NAV_SITE_COUNT;i++)if(!read_exact(navigation_sites[i],current,navigation_lengths[i])||
       memcmp(current,navigation_signatures[i],navigation_lengths[i]))
        navigation_refuse("original source-owned postcall/replay bytes");
    static const unsigned char press_store[6]={0xd9,0x1d,0x1c,0x81,0x90,0x08};
    static const unsigned char recipient_call[3]={0xff,0x50,0x1c};
    static const unsigned char helper_return[2]={0x5d,0xc3};
    if(!navigation_guard(0x080c6507,press_store,sizeof(press_store))||
       !navigation_guard(0x080c62cb,recipient_call,sizeof(recipient_call))||
       !navigation_guard(0x080c62d3,helper_return,sizeof(helper_return)))
        navigation_refuse("actual press store or helper recipient/return bytes");
    if(!navigation_direct_call(0x08249964,0x080bc590)||
       !navigation_direct_call(0x082d92be,0x083d012e)||
       !navigation_direct_call(0x082d92cc,0x083d012e)||
       !navigation_direct_call(0x080e6beb,0x082d9286)||
       !navigation_direct_call(0x080e9759,0x082d9286)||
       !navigation_direct_call(0x08183bcf,0x082d9286)||
       !navigation_direct_call(0x082e19a8,0x082d9286)||
       !navigation_direct_call(0x08241406,0x08249872)||
       !navigation_direct_call(0x082435c8,0x08249872)||
       !navigation_direct_call(0x080c7510,0x080c6172)||
       !navigation_direct_call(0x080c7377,0x080c6172)||
       !navigation_direct_call(0x080b9a1a,0x080c6172)||
       !navigation_direct_call(0x0818395e,0x08233c34)||
       !navigation_direct_call(0x08183a2f,0x08240032)||
       !navigation_direct_call(0x082411d5,0x08244e3c)||
       !navigation_direct_call(0x080c61de,0x080c5846)||
       !navigation_direct_call(0x08242b65,0x08244e3c))
        navigation_refuse("existing source caller destinations");
    long page=sysconf(_SC_PAGESIZE);
    if(page<=0||(page&(page-1)))navigation_refuse("page size");
    uintptr_t pages[NAV_SITE_COUNT];unsigned page_count=0;
    for(unsigned i=0;i<NAV_SITE_COUNT;i++) {
        uintptr_t start=navigation_sites[i]&~((uintptr_t)page-1);
        if(((navigation_sites[i]+navigation_lengths[i]-1)&~((uintptr_t)page-1))!=start)navigation_refuse("site page span");
        unsigned j=0;while(j<page_count&&pages[j]!=start)j++;
        if(j==page_count)pages[page_count++]=start;
    }
    /* All source/ABI/page guards pass before any in-process code mutation. */
    for(unsigned i=0;i<page_count;i++)if(mprotect((void *)pages[i],(size_t)page,PROT_READ|PROT_WRITE))navigation_refuse("temporary writable source page");
    for(unsigned i=0;i<NAV_SITE_COUNT;i++) {
        unsigned char jump[5];correction_jump(navigation_sites[i],navigation_hooks[i],jump);
        memcpy((void *)navigation_sites[i],jump,5);
        if(navigation_lengths[i]==6)*(unsigned char *)(navigation_sites[i]+5)=0x90;
        __builtin___clear_cache((char *)navigation_sites[i],(char *)(navigation_sites[i]+navigation_lengths[i]));
    }
    for(unsigned i=0;i<page_count;i++)if(mprotect((void *)pages[i],(size_t)page,PROT_READ|PROT_EXEC))navigation_refuse("restore executable source page");
    navigation_installed=1;
    fputs("{\"event\":\"installation\",\"schema\":1,\"sites\":[\"0x08249964\",\"0x082499b3\",\"0x080c650d\",\"0x080c6172\",\"0x080c62ce\",\"0x0824aad0\",\"0x08233fa4\",\"0x08240032\",\"0x082411d5\",\"0x08242b65\",\"0x082449f0\",\"0x080c61de\",\"0x08249c71\",\"0x082dac27\",\"0x0824578c\",\"0x08245ab4\"],\"context\":",navigation_log);
    navigation_context_json(navigation_log);fputs("}\n",navigation_log);fflush(navigation_log);
}
/* Autopilot calls this once before capture/SwapBuffers, just like sample_frame.
 * Hooks before this boundary belong to its upcoming frame. Clock interval is
 * the source seconds global; no new epoch or synthetic elapsed time is written.
 */
__attribute__((visibility("default"))) void sacred_route_navigation_frame(unsigned long frame) {
    int saved_errno=errno;
    if(!navigation_installed)goto out;
    if(navigation_frame_fault||!frame||(navigation_frame_bound&&frame!=navigation_frame+1)) {
        navigation_bad(NAV_FRAME);navigation_pending_available=0;navigation_latest_available=0;
        navigation_source_latest.available=0;navigation_source_pending_available=0;navigation_press_available=0;
        navigation_result_pending_available=0;
        navigation_dispatch_invalidate();
        navigation_frame_bound=0;navigation_frame_fault=1;
    }
    navigation_frame=frame;
    if(frame&&!navigation_frame_fault)navigation_frame_bound=1;
    if(navigation_latest_available&&navigation_latest_goal.frame!=frame)navigation_latest_available=0;
    if(navigation_result_pending_available&&navigation_pending_result.frame<=frame) {
        navigation_bad(NAV_PAIR);navigation_result_pending_available=0;
    }
    if(navigation_dispatch_pending.available&&navigation_dispatch_pending.frame<=frame) {
        navigation_bad(NAV_PAIR);navigation_dispatch_invalidate();
    }
    navigation_flush_steering();
    if(!navigation_frame_bound)goto flush;
    struct navigation_read s;
    if(!navigation_collect(&s)) {navigation_source_latest.available=0;navigation_press_available=0;navigation_bad((enum navigation_issue)s.issue);goto flush;}
    if(!navigation_source_matches(&navigation_source_latest,&s))navigation_source_latest.available=0;
    if(!navigation_press_matches(&s))navigation_press_available=0;
    double now;memcpy(&now,s.clock,8);
    if(!navigation_clock_bound) {
        navigation_clock_bound=1;navigation_clock_instance=s.clock_root;
        navigation_first_clock=now;navigation_last_clock=now-0.05;
    }
    if(s.clock_root!=navigation_clock_instance||now<navigation_first_clock||now<navigation_last_clock) {
        navigation_bad(NAV_CLOCK);goto flush;
    }
    uint16_t primary=u16(s.hero,336),secondary=u16(s.hero,338),physical=u16(s.pointer,0)&0x100u;
    if(navigation_updates&&now-navigation_last_clock<0.05&&
       s.cell[0]==navigation_published_cell[0]&&s.cell[1]==navigation_published_cell[1]&&
       primary==navigation_published_primary&&secondary==navigation_published_secondary&&
       physical==navigation_published_physical)goto flush;
    if(navigation_updates==NAV_RECORD_CAP){navigation_bad(NAV_LIMIT);goto flush;}
    navigation_last_clock=now;
    navigation_published_cell[0]=s.cell[0];navigation_published_cell[1]=s.cell[1];
    navigation_published_primary=primary;navigation_published_secondary=secondary;navigation_published_physical=physical;
    fprintf(navigation_log,"{\"event\":\"nav\",\"serial\":%lu,\"frame\":%lu,\"source\":",++navigation_updates,frame);
    navigation_read_json(navigation_log,&s,frame);
    fputs(",\"movement_source\":",navigation_log);
    navigation_source_json(navigation_log,&navigation_source_latest,&s,frame);
    unsigned long completed=navigation_dispatch_latest.available&&
        navigation_dispatch_same(&navigation_dispatch_latest.source,&s)?navigation_dispatch_latest.serial:0;
    fprintf(navigation_log,",\"movement_result_serial\":%lu",completed);
    fputs(",\"source_admitted\":false,\"route_admitted\":false}\n",navigation_log);
flush:
    navigation_flush_refusals();fflush(navigation_log);
out:
    errno=saved_errno;
}
static void navigation_capture_json(FILE *f,unsigned long frame) {
    int saved_errno=errno;struct navigation_read s;
    fputs("{\"context\":",f);navigation_context_json(f);
    int frame_ok=navigation_installed&&navigation_frame_bound&&frame==navigation_frame;
    if(!frame_ok){memset(&s,0,sizeof(s));s.issue=NAV_FRAME;if(navigation_requested)navigation_bad(NAV_FRAME);}
    else if(!navigation_collect(&s))navigation_bad((enum navigation_issue)s.issue);
    if (s.available) {
        double now;memcpy(&now,s.clock,8);
        if (!navigation_clock_bound || s.clock_root!=navigation_clock_instance ||
                now<navigation_first_clock || now<navigation_last_clock) {
            s.available=0;s.issue=NAV_CLOCK;navigation_bad(NAV_CLOCK);
        }
    }
    fputs(",\"source\":",f);navigation_read_json(f,&s,frame);
    if(!navigation_source_matches(&navigation_source_latest,&s))navigation_source_latest.available=0;
    if(!navigation_press_matches(&s))navigation_press_available=0;
    fputs(",\"movement_source\":",f);navigation_source_json(f,&navigation_source_latest,&s,frame);
    fputs(",\"movement_result\":",f);
    if(frame_ok&&navigation_dispatch_latest.available&&
       navigation_dispatch_same(&navigation_dispatch_latest.source,&s))
        navigation_dispatch_json(f,&navigation_dispatch_latest);
    else fputs("null",f);
    int joined=frame_ok&&s.available&&navigation_latest_available&&navigation_latest_goal.frame==frame&&
        navigation_latest_goal.recipient==s.actor&&navigation_latest_goal.source.game==s.game&&
        navigation_latest_goal.source.manager==s.manager&&navigation_latest_goal.source.pointer_root==s.pointer_root&&
        navigation_latest_goal.source.pan_root==s.pan_root&&navigation_latest_goal.source.selector==s.selector&&
        navigation_latest_goal.source.view==s.view;
    fprintf(f,",\"same_frame_steering_available\":%s,\"steering\":",joined?"true":"false");
    if(joined)navigation_steering_json(f,&navigation_latest_goal);else fputs("null",f);
    fprintf(f,",\"steering_missing_reason\":%s,\"source_admitted\":false,\"route_admitted\":false}",joined?"null":"\"no_matching_same_frame_source_bound_goal_observation\"");
    errno=saved_errno;
}
__attribute__((destructor)) static void navigation_shutdown(void) {navigation_end_log();}
