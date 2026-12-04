/* Include-only, opt-in observation after an existing game-owned body draw.
 * No SDK code, getter, control write, forced pose, or original-file mutation.
 * This is a two-vertex prefix witness, NOT a geometry/pose/parity capture.
 * Cache entries are tied to autopilot's exact SwapBuffers frame counter;
 * consumers also match actor identity/state/control/model-sequence fields.
 */
#include <errno.h>
#if !defined(__i386__)
#error "sample observation hooks require 32-bit cdecl"
#endif

#define SAMPLE_SITE ((uintptr_t)0x080fc959)
#define SAMPLE_STRIDE_MAX 64u
#define SAMPLE_VERTEX_MAX 65536u
static FILE *sample_log;
static int sample_requested,sample_installed;
static unsigned long sample_records,sample_refusals;
static unsigned long sample_presented_frame;
static void (*sample_bridge_body_draw)(const uint32_t *);

enum sample_issue {
    SAMPLE_FRAME, SAMPLE_ACTOR, SAMPLE_LAYOUT, SAMPLE_ARRAY,
    SAMPLE_NONFINITE, SAMPLE_CHANGED, SAMPLE_ISSUE_COUNT
};
static const char *const sample_issue_names[SAMPLE_ISSUE_COUNT]={
    "guarded_body_frame_join_unavailable", "actor_span_or_identity_unavailable",
    "consumed_vertex_layout_outside_disclosed_bounds",
    "consumed_vertex_prefix_unavailable", "nonfinite_consumed_vertex_coordinate",
    "snapshot_actor_identity_state_control_or_model_sequence_changed"
};
static unsigned long sample_issue_counts[SAMPLE_ISSUE_COUNT];
static unsigned long sample_issue_reported[SAMPLE_ISSUE_COUNT];

struct sample_identity {
    uint32_t actor_address,ref,type,state[4],motion,model_sequence[2];
    uint32_t active[3],pending[3],pending_selector,deadline_words[2];
};
struct sample_body {
    struct sample_identity identity;
    unsigned long serial,frame;
    uint32_t vertex_stride_words,vertex_count,first_vertices_u32[2][3];
    int available;
};
/* Exactly one latest body draw for each scoped actor type, never unbounded. */
static struct sample_body sample_cache[2];

static void sample_bad(enum sample_issue issue) {
    sample_refusals++;
    sample_issue_counts[issue]++;
}
/* Called only outside the draw hook: no hook-time logging or allocation. */
static void sample_log_refusals(void) {
    if(!sample_log)return;
    for(unsigned i=0;i<SAMPLE_ISSUE_COUNT;i++) {
        unsigned long count=sample_issue_counts[i]-sample_issue_reported[i];
        if(count)fprintf(sample_log,"{\"event\":\"trace_refused\",\"reason\":\"%s\",\"count\":%lu}\n",sample_issue_names[i],count);
        sample_issue_reported[i]=sample_issue_counts[i];
    }
}
static void sample_context_json(FILE *f) {
    fprintf(f,"{\"requested\":%s,\"installed\":%s,\"extra_SDK_queries\":false,\"forced_data_state\":false,\"original_file_mutated\":false}",sample_requested?"true":"false",sample_installed?"true":"false");
}
static void sample_end_log(void) {
    if(!sample_log)return;
    sample_log_refusals();
    fprintf(sample_log,"{\"event\":\"trace_end\",\"records\":%lu,\"refusals\":%lu}\n",sample_records,sample_refusals);
    fclose(sample_log);sample_log=NULL;
}
static void sample_refuse(const char *reason) {
    fprintf(stderr,"[sample-trace] REFUSED: %s\n",reason);
    sample_refusals++;
    if(sample_log)fprintf(sample_log,"{\"event\":\"trace_refused\",\"reason\":\"%s\",\"count\":1}\n",reason);
    sample_end_log();
    _exit(2);
}
static int sample_direct_call(uint32_t return_pc,uint32_t target) {
    unsigned char call[5];
    if(return_pc<5||!read_exact(return_pc-5,call,sizeof(call))||call[0]!=0xe8)return 0;
    return return_pc+u32(call,1)==target;
}
static int sample_parent(uint32_t frame,uint32_t parent) {
    return parent>frame&&parent-frame<=0x10000;
}
/* Start at the current cGranny renderer EBP. This is the exact guarded
 * actor_pose_probe.c:472-504 chain with the already-returned draw removed.
 * Direct E8 destinations and monotonically increasing <=64KiB links only;
 * no stack scans, names, ROI joins, SDK objects, or alternate render routes.
 */
static int sample_body_actor(uint32_t frame,uint32_t *address,unsigned char raw[1236]) {
    uint32_t renderer[8],route[4],effects[4],object[4];
    if(!read_exact(frame,renderer,sizeof(renderer))||
       !sample_parent(frame,renderer[0])||renderer[1]!=0x081610e3||
       !sample_direct_call(renderer[1],0x080fc268)||
       !read_exact(renderer[0],route,sizeof(route))||
       !sample_parent(renderer[0],route[0])||
       route[1]<0x081610ee||route[1]>=0x08161d48||
       !sample_direct_call(route[1],0x08160f72)||
       !read_exact(route[0],effects,sizeof(effects))||
       !sample_parent(route[0],effects[0])||
       effects[1]<0x08161d48||effects[1]>=0x08162606||
       !sample_direct_call(effects[1],0x081610ee)||
       !read_exact(effects[0],object,sizeof(object))||
       route[2]!=effects[2]||effects[2]!=object[2]||
       renderer[3]!=route[3]||route[3]!=effects[3]||effects[3]!=object[3]||
       !read_exact(object[2],raw,1236)||
       u32(raw,64)!=renderer[4]||u32(raw,68)!=renderer[5])return 0;
    *address=object[2];return 1;
}
static void sample_identity_from(struct sample_identity *identity,uint32_t address,const unsigned char *raw) {
    memset(identity,0,sizeof(*identity));
    identity->actor_address=address;identity->ref=u32(raw,12);identity->type=u32(raw,16);
    identity->state[0]=u16(raw,252);identity->state[1]=u16(raw,254);
    identity->state[2]=u16(raw,336);identity->state[3]=u16(raw,338);
    identity->motion=u32(raw,100);
    for(unsigned i=0;i<2;i++)identity->model_sequence[i]=u32(raw,64+i*4);
    for(unsigned i=0;i<3;i++) {
        identity->active[i]=u32(raw,72+i*4);
        identity->pending[i]=u32(raw,565+i*4);
    }
    identity->pending_selector=u32(raw,577);
    identity->deadline_words[0]=u32(raw,557);identity->deadline_words[1]=u32(raw,561);
}
static void sample_invalidate(void) {
    sample_cache[0].available=0;sample_cache[1].available=0;
}
/* Called once by autopilot before each capture/SwapBuffers presentation.
 * The draw hook labels the upcoming frame; stale prior-frame caches are
 * discarded even when actor/control words happen to remain identical.
 */
__attribute__((visibility("default"))) void sacred_route_sample_frame(unsigned long frame) {
    if(!sample_installed)return;
    if(!frame||frame!=sample_presented_frame+1) {
        sample_bad(SAMPLE_FRAME);sample_invalidate();
    }
    sample_presented_frame=frame;
    for(unsigned i=0;i<2;i++)
        if(sample_cache[i].available&&sample_cache[i].frame!=frame)
            sample_cache[i].available=0;
}
/* PUSHAD: EDI,ESI,EBP,oldESP,EBX,EDX,ECX,EAX. Only already-consumed
 * caller locals are read: float stride in words at -0xb4, count at -0xb0,
 * vertex pointer at -0xa8; mesh index -0x16c must be zero (body).
 */
__attribute__((cdecl,noinline,used)) static void sample_after_draw(const uint32_t *r) {
    int saved_errno=errno;
    if(!sample_installed){errno=saved_errno;return;}
    if(sample_bridge_body_draw)sample_bridge_body_draw(r);
    /* Other cGranny callers (menus/previews) are not actor-body observations. */
    uint32_t frame=r[2],mesh=0,address=0,stride=0,count=0,vertices=0,caller=0;
    unsigned char raw[1236];
    if(!read_exact((uintptr_t)frame+4,&caller,4)) {
        sample_bad(SAMPLE_FRAME);sample_invalidate();goto out;
    }
    if(caller!=0x081610e3)goto out;
    if(frame<0x16c||!read_exact(frame-0x16c,&mesh,4)) {
        sample_bad(SAMPLE_FRAME);sample_invalidate();goto out;
    }
    if(mesh!=0)goto out;
    if(!sample_body_actor(frame,&address,raw)) {
        sample_bad(SAMPLE_FRAME);sample_invalidate();goto out;
    }
    uint32_t type=u32(raw,16);
    if(type!=1&&type!=679)goto out;
    struct sample_body *body=&sample_cache[type==1?0:1];
    body->available=0;
    if(!u32(raw,12)){sample_bad(SAMPLE_ACTOR);goto out;}
    if(!read_exact(frame-0xb4,&stride,4)||!read_exact(frame-0xb0,&count,4)||
       !read_exact(frame-0xa8,&vertices,4)||stride<3||stride>SAMPLE_STRIDE_MAX||
       !count||count>SAMPLE_VERTEX_MAX||!vertices||
       (uint64_t)vertices+(uint64_t)count*stride*4>UINTPTR_MAX) {
        sample_bad(SAMPLE_LAYOUT);goto out;
    }
    /* Explicit prefix observation, never substitute a truncated vertex_count.
     * Unknown/oversized layouts above are refused, rather than silently capped.
     * Coordinates remain IEEE bit patterns; never emit/synthesize float JSON.
     */
    unsigned observed=count<2?count:2;
    for(unsigned i=0;i<observed;i++) {
        if(!read_exact(vertices+i*stride*4,body->first_vertices_u32[i],12)) {
            sample_bad(SAMPLE_ARRAY);goto out;
        }
        for(unsigned j=0;j<3;j++)if((body->first_vertices_u32[i][j]&0x7f800000u)==0x7f800000u) {
            sample_bad(SAMPLE_NONFINITE);goto out;
        }
    }
    sample_identity_from(&body->identity,address,raw);
    body->vertex_stride_words=stride;body->vertex_count=count;
    body->frame=sample_presented_frame+1;body->available=1;
out:
    errno=saved_errno;
}
/* Preserve flags/GPRs and x87/SSE state. Clear DF only inside the C call;
 * restore it with POPFD. Aligned FXSAVE area and 16-byte cdecl call boundary.
 * Replay exactly add esp,0x14; lea eax,[ebp-0xe8], then resume at 80FC962.
 */
__attribute__((naked,used)) static void sample_draw_hook(void) {
    __asm__ volatile(
        "pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp;"
        "movl %eax,512(%esp); fxsave (%esp); subl $12,%esp; pushl %eax;"
        "call sample_after_draw; addl $16,%esp; fxrstor (%esp);"
        "movl 512(%esp),%esp; popal; popfl;"
        "addl $0x14,%esp; leal -0xe8(%ebp),%eax; pushl $0x80fc962; ret;"
    );
}
static const unsigned char sample_signature[9]={0x83,0xc4,0x14,0x8d,0x85,0x18,0xff,0xff,0xff};
__attribute__((constructor)) static void install_sample_trace(void) {
    const char *enabled=getenv("SACRED_ROUTE_SAMPLE_TRACE");
    sample_requested=enabled&&!strcmp(enabled,"1");
    if(!sample_requested)return;
    const char *dir=getenv("SACRED_ROUTE_DIR");
    if(!dir||!*dir)sample_refuse("owned route directory required");
    const char *bridge=getenv("BRIDGE_SCENE");
    if(bridge&&!strcmp(bridge,"1")) {
        sample_bridge_body_draw=dlsym(RTLD_DEFAULT,"bridge_scene_owned_body_draw");
        if(!sample_bridge_body_draw)sample_refuse("requested bridge body-output consumer unavailable");
    }
    unsigned char current[sizeof(sample_signature)];
    /* ALL byte/call/page checks precede any writable-page/code mutation. */
    if(!read_exact(SAMPLE_SITE,current,sizeof(current))||
       memcmp(current,sample_signature,sizeof(current))||
       !sample_direct_call((uint32_t)SAMPLE_SITE,0x08053772))
        sample_refuse("original game-owned post-draw observation signature");
    long page=sysconf(_SC_PAGESIZE);
    if(page<=0||(page&(page-1)))sample_refuse("page size");
    uintptr_t start=SAMPLE_SITE&~((uintptr_t)page-1);
    if(((SAMPLE_SITE+sizeof(sample_signature)-1)&~((uintptr_t)page-1))!=start)
        sample_refuse("site page span");
    char path[PATH_MAX];int n=snprintf(path,sizeof(path),"%s/sample-trace.jsonl",dir);
    if(n<0||(size_t)n>=sizeof(path))sample_refuse("log path");
    sample_log=fopen(path,"wx");if(!sample_log)sample_refuse("exclusive trace log");
    unsigned char jump[5];correction_jump(SAMPLE_SITE,(void *)sample_draw_hook,jump);
    if(mprotect((void *)start,(size_t)page,PROT_READ|PROT_WRITE))
        sample_refuse("temporary writable source page");
    memcpy((void *)SAMPLE_SITE,jump,sizeof(jump));
    memset((void *)(SAMPLE_SITE+sizeof(jump)),0x90,sizeof(sample_signature)-sizeof(jump));
    __builtin___clear_cache((char *)SAMPLE_SITE,(char *)(SAMPLE_SITE+sizeof(sample_signature)));
    if(mprotect((void *)start,(size_t)page,PROT_READ|PROT_EXEC))
        sample_refuse("restore executable source page");
    sample_installed=1;
    fputs("{\"event\":\"trace_installed\",\"extra_SDK_queries\":false,\"forced_data_state\":false,\"original_file_mutated\":false,\"sites\":[\"0x80fc959\"],\"geometry_caps\":{\"vertex_stride_words_min\":3,\"vertex_stride_words_max\":64,\"vertex_count_max\":65536,\"observed_vertices_max\":2}}\n",sample_log);
    fflush(sample_log);
}
static int sample_revalidate(const struct sample_body *body) {
    uint32_t manager=0,address=0;struct vector objects;
    unsigned char raw[1236];struct sample_identity current;
    if(!read_exact(0x08b89240,&manager,4)||!manager||
       manager>UINTPTR_MAX-4||!vector_at(manager+4,&objects,4,65536)||
       !actor_at(&objects,body->identity.ref,&address,raw,sizeof(raw))||
       address!=body->identity.actor_address)return 0;
    sample_identity_from(&current,address,raw);
    return !memcmp(&current,&body->identity,sizeof(current));
}
static void sample_body_json(FILE *f,const struct sample_body *body,int event) {
    const struct sample_identity *s=&body->identity;
    fprintf(f,"{%s\"serial\":%lu,\"frame\":%lu,\"actor_address\":%u,\"ref\":%u,\"type\":%u,"
        "\"state\":[%u,%u,%u,%u],\"motion\":%u,\"model_sequence\":[%u,%u],"
        "\"active\":[%u,%u,%u],\"pending\":[%u,%u,%u],\"pending_selector\":%u,"
        "\"deadline_words\":[%u,%u],\"vertex_stride_words\":%u,\"vertex_count\":%u,\"first_vertices_u32\":[",
        event?"\"event\":\"sample\",":"",body->serial,body->frame,s->actor_address,s->ref,s->type,
        s->state[0],s->state[1],s->state[2],s->state[3],s->motion,s->model_sequence[0],s->model_sequence[1],
        s->active[0],s->active[1],s->active[2],s->pending[0],s->pending[1],s->pending[2],s->pending_selector,
        s->deadline_words[0],s->deadline_words[1],body->vertex_stride_words,body->vertex_count);
    for(unsigned i=0;i<(body->vertex_count<2?body->vertex_count:2);i++)
        fprintf(f,"%s[%u,%u,%u]",i?",":"",body->first_vertices_u32[i][0],body->first_vertices_u32[i][1],body->first_vertices_u32[i][2]);
    fputs("],\"presentation_boundary\":\"after_game_owned_draw_before_unlock\",\"sample_time_argument\":null}",f);
}
static void sample_capture_payload(FILE *f,const struct sample_body *bodies,unsigned count,int event,unsigned long frame) {
    fprintf(f,"{%s\"scope\":",event?"\"event\":\"sample_capture\",":"");
    sample_context_json(f);
    fprintf(f,",\"frame\":%lu,\"records\":%lu,\"refusals\":%lu,\"samples\":[",frame,sample_records,sample_refusals);
    for(unsigned i=0;i<count;i++){if(i)fputc(',',f);sample_body_json(f,&bodies[i],0);}
    fputs("]}",f);
}
static void sample_capture_json(FILE *f,unsigned long frame) {
    int saved_errno=errno;
    struct sample_body bodies[2];unsigned count=0;
    if(sample_installed&&frame!=sample_presented_frame) {
        sample_bad(SAMPLE_FRAME);sample_invalidate();
    }
    if(sample_installed)for(unsigned i=0;i<2;i++)
        if(sample_cache[i].available&&sample_cache[i].frame==frame) {
        if(sample_revalidate(&sample_cache[i])) {
            bodies[count]=sample_cache[i];bodies[count].serial=++sample_records;count++;
        } else sample_bad(SAMPLE_CHANGED);
    }
    /* Never reuse an old body witness in a subsequent snapshot. */
    sample_invalidate();
    sample_capture_payload(f,count?bodies:NULL,count,0,frame);
    if(sample_log) {
        sample_log_refusals();
        for(unsigned i=0;i<count;i++){sample_body_json(sample_log,&bodies[i],1);fputc('\n',sample_log);}
        sample_capture_payload(sample_log,count?bodies:NULL,count,1,frame);fputc('\n',sample_log);fflush(sample_log);
    }
    errno=saved_errno;
}
__attribute__((destructor)) static void sample_trace_end(void) {
    sample_end_log();
}
#undef SAMPLE_SITE
#undef SAMPLE_STRIDE_MAX
#undef SAMPLE_VERTEX_MAX
