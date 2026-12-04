/* Private include-only original-call output observer; source/protocol companions
 * are authoritative. Default off. No native getters, SDK calls, game writes or
 * hook allocations. Installation allocates bounded storage and stream buffers.
 * Owner-thread completed-return pressure drains include immutable copies only;
 * their I/O can perturb timing. No whole-future-state noninterference claim. */
#include <errno.h>
#include <stddef.h>
#include <link.h>
#include <sys/mman.h>
#if !defined(__i386__)
#error "font observation requires i386 source stack ABI"
#endif
#define FONT_EVENT_CAP 256u
#define FONT_DEPTH_CAP 64u
#define FONT_PAYLOAD_CAP 270336u
#define FONT_TEXT_CAP 4096u
#define FONT_PIECE_CAP 40u
#define FONT_INSTANCE_CAP 64u
#define FONT_KIND_COUNT 43u
#define FONT_REQUEST_CAP 32u
#define FONT_LOG_BUDGET 134217728ul
#define FONT_LOG_RESERVE 65536ul
struct font_function {const char *name;uint32_t address,end;unsigned argc;};
static const struct font_function font_functions[FONT_KIND_COUNT]={
    {"textlines",0x085ea9c0u,0x085eb38fu,2},
    {"construct",0x083bbdacu,0x083bc025u,5},
    {"draw",0x083bc5bau,0x083be7f7u,6},
    {"metrics",0x080540d0u,0x08054254u,3},
    {"kerning",0x080547f2u,0x08054845u,3},
    {"raster",0x08054a98u,0x08054c4fu,4},
    {"cache",0x083bf31au,0x083bf423u,2},
    {"replace",0x083bf488u,0x083bf636u,3},
    {"settings_init",0x08095788u,0x0809673eu,0},
    {"pages",0x080a0f64u,0x080a13e5u,0},
    {"register",0x083b8a5au,0x083b8aa2u,3},
    {"resolve",0x083b8aa2u,0x083b8acfu,2},
    {"factory",0x0809673eu,0x0809745bu,1},
    {"glyph_new",0x083bc026u,0x083bc44cu,2},
    {"text_entry",0x086d02a0u,0x086d02b3u,2},
    {"glyph_record",0x0869f856u,0x0869f869u,2},
    {"setting_read",0x083b275au,0x083b27deu,3},
    {"draw_wrapper",0x083b7140u,0x083b728bu,6},
    {"factory_ttf",0x083bb902u,0x083bbaebu,5},
    {"glyph_quad",0x08053254u,0x08053385u,4},
    {"texture",0x083d082cu,0x083d08bcu,2},
    {"raster_upload",0x08054c31u,0x08054c37u,9},
    {"static_text",0x08530a82u,0x08530d7cu,2},
    {"static_text_fx",0x08532378u,0x085328e5u,2},
    {"tooltip_draw",0x085edd44u,0x085ee26eu,2},
    {"book_body",0x0855ca58u,0x0855d683u,4},
    {"book_page",0x0855d684u,0x0855e27eu,3},
    {"statistics_char",0x0854af5eu,0x0854e207u,2},
    {"statistics_helper",0x0854a62au,0x0854af5du,10},
    {"forward_raw",0x083b6fd4u,0x083b6ff4u,6},
    {"forward_percent07",0x083b72ecu,0x083b7483u,6},
    {"forward_percent08",0x083b7484u,0x083b761bu,6},
    {"forward_wstring",0x083be8a2u,0x083be936u,6},
    {"statistics_creature",0x0854b010u,0x0854b016u,0},
    {"inventory_draw",0x08569472u,0x0856953au,2},
    {"headline",0x084fd040u,0x084fd717u,3},
    {"headline_prepare",0x084fd718u,0x084fd746u,2},
    {"headline_commit",0x080be183u,0x080be189u,2},
    {"manager_new",0x084f4db4u,0x084f51a7u,1},
    {"manager_end_base",0x084f51a8u,0x084f5512u,1},
    {"manager_end",0x084f5512u,0x084f587cu,1},
    {"manager_delete",0x084f587cu,0x084f5bf1u,1},
    {"floating",0x080f62c8u,0x080f671au,7}
};

static const uint32_t font_return_pc[FONT_KIND_COUNT]={0x85eb387u,0x83bc01du,0x83be7efu,0x805424cu,0x805483eu,0x8054c47u,0x83bf41bu,0x83bf62eu,0x8096737u,0x80a13ddu,0x83b8a9bu,0x83b8acau,0x8097453u,0x83bc444u,0x86d02aeu,0x869f864u,0x83b27d5u,0x83b7283u,0x83bba9cu,0x805337eu,0x83d08b7u,0x0u,0x8530d74u,0x85328ddu,0x85ee266u,0x855d67bu,0x855e276u,0x854e1ffu,0x854af55u,0,0x83b747bu,0x83b7613u,0x83be92eu,0,0x8569533u,0x84fd70fu,0,0,0,0,0,0,0x080f6712u};
/* The point-only preparation and lifecycle sites do not open font capture
 * windows or provenance depth. Headline and floating draws have distinct scopes. */
enum font_kind {FONT_TEXTLINES,FONT_CONSTRUCT,FONT_DRAW,FONT_METRICS,FONT_KERNING,
    FONT_RASTER,FONT_CACHE,FONT_REPLACE,FONT_SETTINGS_INIT,FONT_PAGES,FONT_REGISTER,
    FONT_RESOLVE,FONT_FACTORY,FONT_GLYPH_NEW,FONT_TEXT_ENTRY,FONT_GLYPH_RECORD,
    FONT_SETTING_READ,FONT_DRAW_WRAPPER,FONT_FACTORY_TTF,FONT_GLYPH_QUAD,FONT_TEXTURE,
    FONT_RASTER_UPLOAD,FONT_STATIC_TEXT,FONT_STATIC_TEXT_FX,FONT_TOOLTIP_DRAW,FONT_BOOK_BODY,FONT_BOOK_PAGE,
    FONT_STATISTICS_CHAR,FONT_STATISTICS_HELPER,FONT_FORWARD_RAW,FONT_FORWARD_PERCENT07,
    FONT_FORWARD_PERCENT08,FONT_FORWARD_WSTRING,FONT_STATISTICS_CREATURE,FONT_INVENTORY_DRAW,
    FONT_HEADLINE,FONT_HEADLINE_PREPARE,FONT_HEADLINE_COMMIT,FONT_MANAGER_NEW,
    FONT_MANAGER_END_BASE,FONT_MANAGER_END,FONT_MANAGER_DELETE,FONT_FLOATING};
static int font_ui_kind(unsigned kind){
    return kind==FONT_TEXTLINES||(kind>=FONT_STATIC_TEXT&&kind<=FONT_STATISTICS_CHAR)||kind==FONT_INVENTORY_DRAW;
}
static int font_draw_kind(unsigned kind){
    return kind==FONT_DRAW||kind==FONT_DRAW_WRAPPER||
        (kind>=FONT_FORWARD_RAW&&kind<=FONT_FORWARD_WSTRING);
}
struct font_headline_link {
    unsigned long manager_instance_id,prepare_serial,commit_serial;
    uint32_t producer_ebp,draw_ebp;
};
static struct {
    uint32_t manager,creature,descriptor_address;
    unsigned alive,copy_pending;
    unsigned long prepare_frame;
    unsigned char descriptor[52];
    struct font_headline_link link;
} font_headline;
/* Original engine loop operands, not an actor or persistent record generation.
 * A reused record is bound anew by each entered render call and exact slot. */
struct font_floating_link {
    uint32_t engine,engine_ebp,slot,render_ebp;
};
struct font_piece {const char *name;uint32_t address,offset,length;};
struct font_event {
    unsigned kind,phase,issues,pieces,length,frame_authority;
    unsigned long serial,call_id,parent_call_id,draw_call_id,textlines_call_id,construct_call_id,frame;
    uint32_t source_pc,caller,ebp,caller_ebp,args[10],result,language;
    uint32_t font_id,font_address,text_entry_address,text_entry_index,text_entry_vector;
    unsigned long text_entry_serial,resolve_serial;
    uint32_t ui_owner,ui_kind;unsigned long ui_call_id;
    uint32_t selected_creature;unsigned long creature_serial,register_serial;
    uint32_t call_frames[4][4];unsigned call_frame_count;
    struct font_headline_link headline;
    struct font_floating_link floating;
    uint32_t entry_esp;
    unsigned char st0_80[10];
    struct font_piece piece[FONT_PIECE_CAP];
    unsigned char data[FONT_PAYLOAD_CAP];
};
struct font_pending {
    unsigned kind,selected;uint32_t entry_esp,caller,caller_ebp,args[10];
    unsigned long call_id,parent_call_id,draw_call_id,textlines_call_id,construct_call_id;
    uint32_t font_id,font_address,text_entry_address,text_entry_index,text_entry_vector,text_data;
    unsigned long text_entry_serial,resolve_serial;
    uint32_t ui_owner,ui_kind;unsigned long ui_call_id;
    uint32_t selected_creature;unsigned long creature_serial,register_serial;
    struct font_headline_link headline;
    struct font_floating_link floating;
};
struct font_instance {
    uint32_t address,font_id,size,aa,filter;
    unsigned long construct_call_id,register_serial,resolve_serial,resolve_ui_call_id;
};
static struct font_instance font_instances[FONT_INSTANCE_CAP];static unsigned font_instance_count;
static struct font_pending font_pending[FONT_DEPTH_CAP];
static struct font_event *font_events;static unsigned font_count,font_depth;
static FILE *font_log;static char font_log_buffer[65536];
static char font_library_path[PATH_MAX];static uintptr_t font_library_base;
static int font_requested,font_installed,font_disabled,font_frame_bound;
static pid_t font_thread;
static unsigned long font_frame,font_serial,font_records,font_logged,font_dropped,font_pressure_drains;
static unsigned long font_frame_first,font_frame_last,font_previous_boundary_serial;
/* UI/glyph observation is a declared finite set of presented frames. Other
 * frames have only construction/preferences provenance, not missing pixels
 * silently replaced by another run/font. This flag is also the naked-hook
 * fast-path gate; flags are restored before either original replay path. */
static unsigned long font_requests[FONT_REQUEST_CAP];
static unsigned char font_request_fulfilled[FONT_REQUEST_CAP];
static unsigned font_request_count,font_provenance_depth;
static int font_window_active;
static volatile int font_capture_active;
static volatile int font_boundary_open;
static unsigned long font_requested_presented,font_unrequested_presented,font_budget_dropped;
static const char *font_stop_reason;
static int font_provenance_kind(unsigned kind){
    return kind==FONT_CONSTRUCT||kind==FONT_SETTINGS_INIT||kind==FONT_PAGES||
        kind==FONT_REGISTER||kind==FONT_FACTORY||kind==FONT_FACTORY_TTF||
        kind==FONT_CACHE||kind==FONT_REPLACE||kind==FONT_GLYPH_NEW;
}
static int font_request_index(unsigned long frame){
    for(unsigned i=0;i<font_request_count;i++)if(font_requests[i]==frame)return (int)i;
    return -1;
}
static unsigned long font_refusals,font_issue_counts[8],font_entry_counts[FONT_KIND_COUNT],font_return_counts[FONT_KIND_COUNT],font_point_counts[FONT_KIND_COUNT];
static const char *const font_issue_names[8]={"source_operand_unreadable","bounded_payload_overflow",
    "source_call_pair_mismatch","required_source_join_missing","frame_authority_discontinuous",
    "observer_nesting_overflow","foreign_thread_refused","event_storage_overflow"};
static const char *font_bool(int v){return v?"true":"false";}
static void font_bad(unsigned bits){
    __atomic_fetch_add(&font_refusals,1,__ATOMIC_RELAXED);
    for(unsigned i=0;i<8;i++)if(bits&(1u<<i))__atomic_fetch_add(&font_issue_counts[i],1,__ATOMIC_RELAXED);
}
static int font_read(struct font_event *e,uint32_t a,void *out,unsigned n){
    if(!n)return 1;
    if(a&&n<=UINT32_MAX-a&&read_exact(a,out,n))return 1;
    e->issues|=1;return 0;
}
static void font_piece_copy(struct font_event *e,const char *name,uint32_t a,unsigned n){
    if(e->pieces==FONT_PIECE_CAP||n>FONT_PAYLOAD_CAP-e->length){e->issues|=2;return;}
    if(!font_read(e,a,e->data+e->length,n))return;
    struct font_piece *s=&e->piece[e->pieces++];s->name=name;s->address=a;s->offset=e->length;s->length=n;e->length+=n;
}
static const unsigned char *font_piece_find(const struct font_event *e,const char *name,unsigned *n){
    for(unsigned i=0;i<e->pieces;i++)if(!strcmp(e->piece[i].name,name)){
        *n=e->piece[i].length;return e->data+e->piece[i].offset;
    }
    *n=0;return NULL;
}
static void font_cstring(struct font_event *e,const char *name,uint32_t a,unsigned cap){
    unsigned begin=e->length,n=0;unsigned char c=0;
    if(a>UINT32_MAX-cap){e->issues|=1;return;}
    if(e->pieces==FONT_PIECE_CAP||cap>FONT_PAYLOAD_CAP-begin){e->issues|=2;return;}
    while(n<cap){if(!font_read(e,a+n,&c,1))return;e->data[begin+n++]=c;if(!c)break;}
    if(c){e->issues|=2;return;}
    struct font_piece *s=&e->piece[e->pieces++];s->name=name;s->address=a;s->offset=begin;s->length=n;e->length+=n;
}
/* cFontTTF2::draw consumes a raw wchar_t* via original wcslen, including
 * substring/temporary buffers without a preceding GNU string Rep. */
static void font_raw_wide(struct font_event *e,const char *name,uint32_t data,unsigned cap){
    unsigned before=e->length,n=0;uint32_t word=0;
    if(data>UINT32_MAX-(uint64_t)(cap+1)*4){e->issues|=1;return;}
    if(e->pieces==FONT_PIECE_CAP||(uint64_t)(cap+1)*4>FONT_PAYLOAD_CAP-before){e->issues|=2;return;}
    do {
        if(!font_read(e,data+n*4,&word,4))return;
        memcpy(e->data+before+n*4,&word,4);n++;
    } while(word&&n<=cap);
    if(word){e->issues|=2;return;}
    struct font_piece *piece=&e->piece[e->pieces++];
    piece->name=name;piece->address=data;piece->offset=before;piece->length=n*4;e->length+=n*4;
}
/* GNU libstdc++ COW string representation is source-owned at these specific
 * APIs: copied std::wstring lowers to its data pointer, wchar_t is 4 bytes.
 * Retain the original Rep length/capacity/refcount, not observer wcslen shaping. */
static void font_string_data(struct font_event *e,const char *name,uint32_t data,unsigned unit,unsigned cap){
    uint32_t rep[3];if(data<12){e->issues|=1;return;}
    if(!font_read(e,data-12,rep,12))return;
    if(rep[0]>cap||rep[0]>rep[1]||(uint64_t)(rep[0]+1)*unit>FONT_PAYLOAD_CAP-e->length){e->issues|=2;return;}
    unsigned before=e->pieces;font_piece_copy(e,name,data,(rep[0]+1)*unit);
    if(e->pieces!=before){
        const struct font_piece *s=&e->piece[e->pieces-1];
        for(unsigned j=0;j<unit;j++)if(e->data[s->offset+rep[0]*unit+j])e->issues|=8;
    }
    font_piece_copy(e,unit==4?"wide_rep":"byte_rep",data-12,12);
}
static void font_string_object(struct font_event *e,const char *name,uint32_t a,unsigned unit,unsigned cap){
    uint32_t data=0;if(font_read(e,a,&data,4))font_string_data(e,name,data,unit,cap);
}
static struct font_instance *font_instance(uint32_t a,int create){
    for(unsigned i=0;i<font_instance_count;i++)if(font_instances[i].address==a)return &font_instances[i];
    if(!create)return NULL;
    if(font_instance_count==FONT_INSTANCE_CAP){font_bad(2);return NULL;}
    struct font_instance *v=&font_instances[font_instance_count++];memset(v,0,sizeof(*v));v->address=a;v->font_id=UINT32_MAX;return v;
}
static struct font_pending *font_ancestor(unsigned kind){
    for(unsigned i=font_depth;i;i--)if(font_pending[i-1].kind==kind&&font_pending[i-1].selected)return &font_pending[i-1];
    return NULL;
}
static void font_wrapper_snapshot(struct font_event *e,uint32_t wrapper){
    unsigned before=e->pieces;font_piece_copy(e,"font_wrapper",wrapper,36);
    if(e->pieces!=before){const unsigned char *raw=e->data+e->piece[e->pieces-1].offset;
        font_cstring(e,"face_path",u32(raw,4),PATH_MAX);
    }
}
static void font_snapshot(struct font_event *e,uint32_t a){
    uint32_t vtable=0;e->font_address=a;
    if(a>UINT32_MAX-131320u){e->issues|=1;return;}
    if(!font_read(e,a,&vtable,4))return;
    font_piece_copy(e,"font_vtable",a,4);
    if(vtable!=0x08728a68u){e->issues|=8;return;}
    font_piece_copy(e,"font_head",a,180);font_piece_copy(e,"font_tail",a+131252u,68);
    unsigned n=0;const unsigned char *tail=font_piece_find(e,"font_tail",&n);
    if(!tail)return;
    font_wrapper_snapshot(e,u32(tail,16));
    font_piece_copy(e,"page_geometry",u32(tail,24),16);
    struct vector wrap;if(!font_read(e,a+156,&wrap,sizeof(wrap)))return;
    if(wrap.begin>wrap.end||wrap.end>wrap.capacity||(wrap.end-wrap.begin)%4||
       (wrap.end-wrap.begin)/4>FONT_TEXT_CAP){e->issues|=2;return;}
    if(wrap.end>wrap.begin)font_piece_copy(e,"wrap_lines",wrap.begin,wrap.end-wrap.begin);
}
static void font_cache_scalar(struct font_event *e,uint32_t a,uint32_t scalar){
    if(a>UINT32_MAX-131320u){e->issues|=1;return;}
    if(scalar>65535){e->issues|=8;return;}
    uint16_t index=0;if(!font_read(e,a+180+scalar*2,&index,2))return;
    font_piece_copy(e,"scalar_mapping",a+180+scalar*2,2);
    struct vector v;if(!font_read(e,a+168,&v,12))return;
    if(v.begin>v.end||v.end>v.capacity||(v.end-v.begin)%40||index>=(v.end-v.begin)/40){e->issues|=8;return;}
    font_piece_copy(e,"glyph_record",v.begin+40*index,40);
}
static void font_caller_frames(struct font_event *e,uint32_t ebp){
    for(unsigned i=0;i<4&&ebp;i++){
        if(ebp>UINT32_MAX-16||!read_exact(ebp,e->call_frames[i],16))break;
        e->call_frame_count++;
        uint32_t next=e->call_frames[i][0];if(next<=ebp||next-ebp>1048576u)break;ebp=next;
    }
}
/* These are actual entered UI source owners, never caller-frame guesses.
 * Parent pointer+72 and local rect+28/+32/+36/+38 are the original
 * 850DFF4 arithmetic. Typed entry/return detours bind the owner lifetime. */
static void font_ui_snapshot(struct font_event *e){
    if(e->ui_kind==FONT_FLOATING){
        const struct font_floating_link *s=&e->floating;
        uint32_t parent_engine=0,member=0,draw=0,font_api=0;
        if(!s->engine||s->engine>UINT32_MAX-316u||s->slot>=32||
           s->engine_ebp<0xb0u||s->engine_ebp>UINT32_MAX-16u||
           !e->ui_owner||e->ui_owner>UINT32_MAX-48u){e->issues|=8;return;}
        font_piece_copy(e,"floating_engine_frame",s->engine_ebp,16);
        font_piece_copy(e,"floating_engine_draw",s->engine_ebp-0xb0u,4);
        font_piece_copy(e,"floating_engine_slot",s->engine+188u+4u*s->slot,4);
        font_piece_copy(e,"floating_font_api",0x08906cf0u,4);
        font_piece_copy(e,"floating_record",e->ui_owner,48);
        if(!font_read(e,s->engine_ebp+8u,&parent_engine,4)||parent_engine!=s->engine||
           !font_read(e,s->engine+188u+4u*s->slot,&member,4)||member!=e->ui_owner||
           !font_read(e,s->engine_ebp-0xb0u,&draw,4)||
           !font_read(e,0x08906cf0u,&font_api,4))e->issues|=8;
        /* Neither the engine nor this48-byte record is a window. */
        return;
    }
    if(e->ui_kind==FONT_HEADLINE){
        if(!e->ui_owner||e->ui_owner>UINT32_MAX-272u){e->issues|=1;return;}
        font_piece_copy(e,"manager_vtable",e->ui_owner,4);
        font_piece_copy(e,"manager_singleton",0x09500ea4u,4);
        font_piece_copy(e,"headline_gate132",e->ui_owner+132,4);
        font_piece_copy(e,"headline_gate200",e->ui_owner+200,4);
        font_piece_copy(e,"headline_descriptor",e->ui_owner+220,52);
        unsigned n=0;const unsigned char *v=font_piece_find(e,"headline_gate132",&n);
        if(v)font_piece_copy(e,"headline_gate132_flags",u32(v,0)+8,4);
        v=font_piece_find(e,"headline_gate200",&n);
        if(v)font_piece_copy(e,"headline_gate200_flags",u32(v,0)+8,4);
        /* Manager is not a window: in particular never follow manager+72. */
        return;
    }
    uint32_t owner=e->ui_owner;if(!owner){if(e->ui_call_id)e->issues|=1;return;}
    if(owner>UINT32_MAX-8620u){e->issues|=1;return;}
    if(e->ui_kind==FONT_TEXTLINES)font_piece_copy(e,"ui_owner",owner,356);
    else if(e->ui_kind==FONT_STATIC_TEXT){
        font_piece_copy(e,"ui_owner",owner,140);
        unsigned n=0;const unsigned char *head=font_piece_find(e,"ui_owner",&n);
        if(head&&(u32(head,8)&1)&&!u32(head,124))font_string_object(e,"ui_literal_text",owner+128,4,FONT_TEXT_CAP);
    }else if(e->ui_kind==FONT_STATIC_TEXT_FX)font_piece_copy(e,"ui_owner",owner,136);
    else if(e->ui_kind==FONT_TOOLTIP_DRAW){
        font_piece_copy(e,"ui_owner",owner,308);
        font_piece_copy(e,"tooltip_text_choices",owner+8504,116);
        unsigned n=0;const unsigned char *head=font_piece_find(e,"ui_owner",&n);
        if(head&&(u32(head,8)&1))font_string_object(e,"ui_body_text",owner+8504,4,FONT_TEXT_CAP);
    }else if(e->ui_kind==FONT_STATISTICS_CHAR)font_piece_copy(e,"ui_owner",owner,312);
    else if(e->ui_kind==FONT_INVENTORY_DRAW)font_piece_copy(e,"ui_owner",owner,488);
    else font_piece_copy(e,"ui_owner",owner,320);
    uint32_t seen[8]={owner};unsigned count=1;
    while(count<8){
        uint32_t parent=0;
        if(!font_read(e,owner+72,&parent,4)||!parent)return;
        for(unsigned i=0;i<count;i++)if(seen[i]==parent){e->issues|=8;return;}
        if(parent>UINT32_MAX-76){e->issues|=1;return;}
        font_piece_copy(e,"ui_parent_header",parent,76);seen[count++]=parent;owner=parent;
    }
    uint32_t parent=0;if(font_read(e,owner+72,&parent,4)&&parent)e->issues|=2;
}
static unsigned font_select(unsigned kind,const struct font_pending *p){
    if(font_provenance_kind(kind))return 1;
    if(kind==FONT_SETTING_READ)return font_ancestor(FONT_SETTINGS_INIT)||font_ancestor(FONT_FACTORY)||font_ancestor(FONT_PAGES);
    if(kind==FONT_METRICS)return font_window_active||font_provenance_depth;
    if(!font_window_active&&!font_provenance_depth)return 0;
    if(kind==FONT_TEXT_ENTRY)return p->caller>=0x085ea9c0u&&p->caller<0x085eb38fu;
    if(kind==FONT_GLYPH_RECORD){
        struct font_pending *d=font_ancestor(FONT_DRAW),*g=font_ancestor(FONT_CACHE);
        if(!g)g=font_ancestor(FONT_REPLACE);
        if(!g)g=font_ancestor(FONT_GLYPH_NEW);
        return (d&&p->args[0]==d->args[0]+168)||(g&&p->args[0]==g->args[0]+168);
    }
    if(kind==FONT_GLYPH_QUAD)return font_ancestor(FONT_DRAW)!=NULL;
    if(kind==FONT_TEXTURE)return font_ancestor(FONT_DRAW)||font_ancestor(FONT_GLYPH_NEW)||font_ancestor(FONT_REPLACE);
    return 1;
}
static void font_observe(struct font_event *e,struct font_pending *p,const uint32_t *r){
    const uint32_t *a=p->args;int exiting=e->phase==1;
    font_read(e,0x08bbb660u,&e->language,4);
    if(e->kind>=FONT_MANAGER_NEW&&e->kind<=FONT_MANAGER_DELETE){
        if(e->kind==FONT_MANAGER_NEW){
            memset(&font_headline,0,sizeof(font_headline));font_headline.manager=a[0];
            font_headline.alive=1;font_headline.link.manager_instance_id=e->serial;
        }else if(font_headline.manager==a[0])font_headline.alive=0;
        e->headline=font_headline.link;return;
    }
    if(e->kind==FONT_HEADLINE_PREPARE){
        font_headline.link.prepare_serial=font_headline.link.commit_serial=0;
        font_headline.copy_pending=0;
        e->headline=font_headline.link;e->selected_creature=r[1];e->creature_serial=e->serial;
        e->headline.producer_ebp=r[2];
        font_piece_copy(e,"manager_singleton",0x09500ea4u,4);
        font_piece_copy(e,"manager_vtable",a[0],4);
        if(a[1])font_piece_copy(e,"headline_prepared_descriptor",a[1],52);
        font_piece_copy(e,"headline_final_creature",r[1],24);
        if(r[2]>=0xd4)font_piece_copy(e,"headline_unmapped_creature",r[2]-0xd4,4);
        uint32_t singleton=0,vtable=0;
        unsigned n=0;const unsigned char *descriptor=font_piece_find(e,"headline_prepared_descriptor",&n);
        if(!font_headline.alive||a[0]!=font_headline.manager||p->caller!=0x080be180u||
           r[2]<0xa8||a[1]!=r[2]-0xa8||!r[1]||!descriptor||n!=52||
           !font_read(e,0x09500ea4u,&singleton,4)||singleton!=a[0]||
           !font_read(e,a[0],&vtable,4)||vtable!=0x0872dbf0u)e->issues|=8;
        if(!e->issues){
            font_headline.creature=r[1];font_headline.descriptor_address=a[1];
            memcpy(font_headline.descriptor,descriptor,52);
            font_headline.link.prepare_serial=e->serial;font_headline.link.producer_ebp=r[2];
            font_headline.copy_pending=1;font_headline.prepare_frame=e->frame;
            e->headline=font_headline.link;
        }
        return;
    }
    if(e->kind==FONT_HEADLINE_COMMIT){
        /* This is the common continuation after the original stack cleanup,
         * also reached when the producer bypasses the setter. Only its fresh
         * one-shot setter-entry token permits a completed-copy observation. */
        unsigned copy_pending=font_headline.copy_pending;font_headline.copy_pending=0;
        e->headline=font_headline.link;e->selected_creature=r[1];
        e->creature_serial=font_headline.link.prepare_serial;
        font_piece_copy(e,"headline_descriptor",a[0]+220,52);
        unsigned n=0;const unsigned char *descriptor=font_piece_find(e,"headline_descriptor",&n);
        if(!font_headline.alive||!font_headline.link.prepare_serial||
           !copy_pending||font_headline.prepare_frame!=e->frame||
           font_headline.link.commit_serial||a[0]!=font_headline.manager||
           a[1]!=font_headline.descriptor_address||r[1]!=font_headline.creature||
           r[2]!=font_headline.link.producer_ebp||!descriptor||n!=52||
           memcmp(descriptor,font_headline.descriptor,52))e->issues|=8;
        if(!e->issues){font_headline.link.commit_serial=e->serial;e->headline=font_headline.link;}
        else font_headline.link.commit_serial=0;
        return;
    }
    if(e->kind==FONT_HEADLINE){
        font_ui_snapshot(e);
        font_piece_copy(e,"headline_render_parent",p->caller_ebp,16);
        uint32_t parent[4]={0},singleton=0;
        if(p->caller!=0x084f9d5au||!font_read(e,p->caller_ebp,parent,16)||
           parent[2]!=a[0]||parent[3]!=a[1]||
           !font_headline.alive||a[0]!=font_headline.manager||
           e->headline.manager_instance_id!=font_headline.link.manager_instance_id||
           !font_read(e,0x09500ea4u,&singleton,4)||singleton!=a[0])e->issues|=8;
        return;
    }
    if(e->kind==FONT_FLOATING){
        font_ui_snapshot(e);
        if(p->caller!=0x080b8644u||p->caller_ebp!=e->floating.engine_ebp||
           (exiting&&r[2]!=e->floating.render_ebp))e->issues|=8;
        uint32_t draw=0,font_api=0;
        if(!font_read(e,e->floating.engine_ebp-0xb0u,&draw,4)||draw!=a[1]||
           !font_read(e,0x08906cf0u,&font_api,4)||font_api!=a[2]||
           a[6]!=e->floating.engine_ebp-0x48u)e->issues|=8;
        return;
    }
    if(font_ui_kind(e->kind)){
        font_ui_snapshot(e);
        if(e->kind==FONT_BOOK_BODY)font_piece_copy(e,"book_body_resources",a[2],64);
        if(e->kind==FONT_BOOK_PAGE){
            unsigned n=0;const unsigned char *head=font_piece_find(e,"ui_owner",&n);
            if(head&&!a[2]&&u16(head,318)!=3){
                unsigned tab=u16(head,310),page=u16(head,314);struct vector v;
                if(tab>=7){e->issues|=2;return;}
                font_piece_copy(e,"book_page_vector",a[0]+2300+12*tab,12);
                if(font_read(e,a[0]+2300+12*tab,&v,12)){
                    if(v.begin>v.end||v.end>v.capacity||(v.end-v.begin)%28||page>=(v.end-v.begin)/28)e->issues|=8;
                    else font_piece_copy(e,"book_page_resources",v.begin+28*page,28);
                }
            }
        }
        return;
    }
    if(e->kind==FONT_STATISTICS_CREATURE){
        struct font_pending *owner=font_ancestor(FONT_STATISTICS_CHAR);
        if(!owner||owner->entry_esp!=r[2])e->issues|=8;
        else{owner->selected_creature=r[7];owner->creature_serial=e->serial;
            e->selected_creature=r[7];e->creature_serial=e->serial;}
        return;
    }
    if(e->kind==FONT_STATISTICS_HELPER){
        font_ui_snapshot(e);e->font_address=a[6];
        if(e->ui_kind!=FONT_STATISTICS_CHAR||e->ui_owner!=a[0]||
           !e->creature_serial||e->selected_creature!=a[7])e->issues|=8;
        return;
    }
    if(e->kind==FONT_CONSTRUCT||e->kind==FONT_FACTORY_TTF){
        if(!exiting)font_cstring(e,"constructor_face_path",a[1],PATH_MAX);
        else{font_snapshot(e,a[0]);struct font_instance *v=font_instance(a[0],1);
            if(v){v->size=a[2]&65535;v->aa=a[3]&255;v->filter=a[4]&255;
                if(e->kind==FONT_CONSTRUCT){v->construct_call_id=p->call_id;e->construct_call_id=p->call_id;v->font_id=UINT32_MAX;v->register_serial=v->resolve_serial=v->resolve_ui_call_id=0;}}}
        if(e->kind==FONT_FACTORY_TTF&&!exiting&&p->caller==0x08097113u){
            uint32_t slot=0;if(p->caller_ebp>=0xd4&&font_read(e,p->caller_ebp-0xd4,&slot,4)&&slot<8){
                e->font_id=slot;font_piece_copy(e,"rawname_record",0x08731d00u+68*slot,68);
            }else e->issues|=8;
        }
        return;
    }
    if(e->kind==FONT_REGISTER){
        e->font_id=a[1]&65535;e->font_address=a[2];
        if(e->font_id<8)font_piece_copy(e,"rawname_record",0x08731d00u+68*e->font_id,68);
        else e->issues|=8;
        if(exiting){struct font_instance *v=font_instance(a[2],1);if(v){v->font_id=e->font_id;v->register_serial=e->serial;e->construct_call_id=v->construct_call_id;}}
        return;
    }
    if(e->kind==FONT_RESOLVE){
        e->font_id=a[1]&65535;if(exiting){e->font_address=e->result;
            struct font_pending *t=font_ancestor(FONT_TEXTLINES);if(t){t->font_id=e->font_id;t->font_address=e->result;t->resolve_serial=e->serial;}
            if(e->result){struct font_instance *v=font_instance(e->result,1);
                if(v){v->font_id=e->font_id;v->resolve_serial=e->serial;v->resolve_ui_call_id=p->ui_call_id;}}}
        return;
    }
    if(font_draw_kind(e->kind)){
        font_piece_copy(e,"rect",a[2],12);font_caller_frames(e,p->caller_ebp);
        if(e->kind==FONT_DRAW||e->kind==FONT_FORWARD_RAW)font_raw_wide(e,"wide_text",a[3],FONT_TEXT_CAP);
        else if(e->kind==FONT_DRAW_WRAPPER||e->kind==FONT_FORWARD_WSTRING)font_string_object(e,"wide_text",a[3],4,FONT_TEXT_CAP);
        else font_piece_copy(e,"forward_numeric_value",a[3],4);
        if(e->kind==FONT_DRAW)font_snapshot(e,a[0]);
        font_ui_snapshot(e);
        if(e->ui_kind==FONT_HEADLINE){
            struct font_pending *headline=font_ancestor(FONT_HEADLINE);
            if(headline&&headline->entry_esp>=0x2080u){
                uint32_t source_ebp=headline->entry_esp,source_font=0,source_colour=0;
                font_piece_copy(e,"headline_source_rect",source_ebp-0x2038u,12);
                font_piece_copy(e,"headline_source_font",source_ebp-0x2078u,4);
                font_piece_copy(e,"headline_source_colour",source_ebp-0x2080u,4);
                /*84FD040 formats directly into its local wchar_t buffer;
                 * virtual slot+12 calls83BC5BA with that raw buffer, not a
                 * GNU wstring object/Rep or the83BE8A2 forwarder. */
                font_raw_wide(e,"headline_source_text",source_ebp-0x2018u,FONT_TEXT_CAP);
                unsigned sn=0,dn=0;const unsigned char *source=font_piece_find(e,"headline_source_text",&sn);
                const unsigned char *draw=font_piece_find(e,"wide_text",&dn);
                if(!font_read(e,source_ebp-0x2078u,&source_font,4)||source_font!=a[0]||
                   !font_read(e,source_ebp-0x2080u,&source_colour,4)||source_colour!=a[4]||a[5]||
                   a[1]!=headline->args[1]||a[2]!=source_ebp-0x2038u||
                   !source||!draw||sn!=dn||memcmp(source,draw,sn))e->issues|=8;
            }else e->issues|=8;
            if(!headline||headline->call_id!=p->ui_call_id||
               !font_headline.alive||!p->headline.commit_serial||
               p->headline.commit_serial!=font_headline.link.commit_serial||
               p->selected_creature!=font_headline.creature)e->issues|=8;
            if(e->kind!=FONT_DRAW||p->caller!=0x084fd4a8u||
               !headline||p->caller_ebp!=headline->entry_esp||
               a[3]!=headline->entry_esp-0x2018u)e->issues|=8;
        }
        if(e->ui_kind==FONT_FLOATING){
            struct font_pending *owner=font_ancestor(FONT_FLOATING);
            uint32_t b=e->floating.render_ebp,font=0,colour=0;
            if(!owner||owner->call_id!=p->ui_call_id||b<0x64u||
               owner->entry_esp!=b||owner->caller!=0x080b8644u)e->issues|=8;
            else{
                font_piece_copy(e,"floating_render_args",b+8u,28);
                font_piece_copy(e,"floating_source_font",b-0x64u,4);
                font_piece_copy(e,"floating_source_rect",b-0x38u,12);
                font_piece_copy(e,"floating_source_text_object",b-0x28u,4);
                font_piece_copy(e,"floating_copy_text_object",b-0x48u,4);
                font_string_object(e,"floating_source_text",b-0x28u,4,FONT_TEXT_CAP);
                font_string_object(e,"floating_copy_text",b-0x48u,4,FONT_TEXT_CAP);
                if(owner->args[6])font_piece_copy(e,"floating_clip",owner->args[6],12);
                uint32_t values[2]={0};
                if(font_read(e,e->ui_owner,values,8)){
                    uint32_t format=!values[0]?0x086d8060u:values[1]?0x086d8048u:0x086d8038u;
                    font_raw_wide(e,"floating_format",format,64);
                }
                unsigned sn=0,cn=0,dn=0;
                const unsigned char *source=font_piece_find(e,"floating_source_text",&sn);
                const unsigned char *copy=font_piece_find(e,"floating_copy_text",&cn);
                const unsigned char *draw=font_piece_find(e,"wide_text",&dn);
                if(!font_read(e,b-0x64u,&font,4)||font!=a[0]||
                   !font_read(e,e->ui_owner+40u,&colour,4)||colour!=a[4]||a[5]!=1||
                   a[1]!=owner->args[1]||a[2]!=b-0x38u||
                   !source||!copy||!draw||sn!=cn||sn!=dn||
                   memcmp(source,copy,sn)||memcmp(source,draw,sn))e->issues|=8;
                struct font_pending *forward=font_ancestor(FONT_FORWARD_WSTRING);
                if(e->kind==FONT_FORWARD_WSTRING){
                    if(p->caller!=0x080f64fbu||p->caller_ebp!=b||a[3]!=b-0x48u)e->issues|=8;
                }else if(e->kind==FONT_DRAW){
                    unsigned tn=0;const unsigned char *tail=font_piece_find(e,"font_tail",&tn);
                    if(!tail||tn!=68||u32(tail,56)!=a[3])e->issues|=8;
                    if(!forward||p->caller!=0x083be92eu||p->caller_ebp!=forward->entry_esp||
                       forward->caller!=0x080f64fbu||forward->caller_ebp!=b)e->issues|=8;
                }else e->issues|=8;
            }
        }
        struct font_pending *helper=font_ancestor(FONT_STATISTICS_HELPER);
        if(helper&&(helper->ui_call_id!=p->ui_call_id||helper->args[0]!=p->ui_owner||
           helper->args[6]!=a[0]||helper->args[7]!=p->selected_creature))e->issues|=8;
        if(!p->ui_call_id||(!p->resolve_serial&&!p->register_serial)||
           (p->textlines_call_id&&!p->resolve_serial))e->issues|=8;
        else if(p->textlines_call_id){
            struct font_pending *t=font_ancestor(FONT_TEXTLINES);
            if(!t||!t->text_entry_serial||t->font_address!=a[0])e->issues|=8;
            else {
                /* TextLines copies its original entry into a temporary
                 * std::wstring before the original virtual draw (85EA9C0).
                 * Bind the source bytes, not allocator pointer equality. */
                font_string_data(e,"textlines_source_text",t->text_data,4,FONT_TEXT_CAP);
                unsigned source_length=0,draw_length=0;
                const unsigned char *source=font_piece_find(e,"textlines_source_text",&source_length);
                const unsigned char *draw=font_piece_find(e,"wide_text",&draw_length);
                if(!source||!draw||source_length!=draw_length||memcmp(source,draw,source_length))e->issues|=8;
            }
        }
        return;
    }
    if(e->kind==FONT_TEXT_ENTRY&&exiting){
        if(e->result>UINT32_MAX-20){e->issues|=1;return;}
        font_piece_copy(e,"text_entry",e->result,20);font_string_object(e,"wide_text",e->result+16,4,FONT_TEXT_CAP);
        struct font_pending *t=font_ancestor(FONT_TEXTLINES);unsigned n=0;
        const unsigned char *raw=font_piece_find(e,"text_entry",&n);
        if(t&&raw){t->text_entry_address=e->result;t->text_entry_index=a[1];t->text_entry_vector=a[0];
            t->text_entry_serial=e->serial;uint32_t data=u32(raw,16);t->text_data=data;
            e->text_entry_address=e->result;e->text_entry_index=a[1];e->text_entry_vector=a[0];e->text_entry_serial=e->serial;}
        return;
    }
    if(e->kind==FONT_METRICS||e->kind==FONT_KERNING||e->kind==FONT_RASTER){
        font_wrapper_snapshot(e,a[0]);
        if(e->kind==FONT_METRICS&&exiting)font_piece_copy(e,"metrics_out",a[2],16);
        return;
    }
    if(e->kind==FONT_CACHE||e->kind==FONT_REPLACE||e->kind==FONT_GLYPH_NEW){
        uint32_t scalar=0,ptr=a[e->kind==FONT_REPLACE?2:1];
        font_snapshot(e,a[0]);if(font_read(e,ptr,&scalar,4)){font_piece_copy(e,"scalar",ptr,4);font_cache_scalar(e,a[0],scalar);}
        return;
    }
    if(e->kind==FONT_GLYPH_RECORD&&exiting){font_piece_copy(e,"glyph_record",e->result,40);return;}
    if(e->kind==FONT_SETTING_READ){
        font_string_object(e,"settings_key",a[2],1,1024);
        if(exiting)font_string_object(e,"settings_value",a[0],1,1024);
        return;
    }
    if(e->kind==FONT_FACTORY&&exiting){font_piece_copy(e,"font_settings_table",0x08731d00u,8*68);return;}
    if(e->kind==FONT_GLYPH_QUAD&&!exiting){font_piece_copy(e,"render_vertices",a[3],128);return;}
    if(e->kind==FONT_TEXTURE&&exiting&&e->result){
        if(e->result>UINT32_MAX-24){e->issues|=1;return;}
        font_piece_copy(e,"texture_header",e->result,24);
        uint32_t surface=0;if(font_read(e,e->result+20,&surface,4)&&surface)font_piece_copy(e,"texture_surface",surface,16);
        return;
    }
    if(e->kind==FONT_RASTER_UPLOAD){
        font_piece_copy(e,"raster_upload_args",r[3]+4,36);
        uint64_t bytes=(uint64_t)a[4]*a[5]*4;
        if(a[0]!=3553||a[1]!=0||a[4]>256||a[5]>256||a[6]!=6408||a[7]!=5121||bytes>262144u){e->issues|=8;return;}
        if(bytes)font_piece_copy(e,"raster_rgba",a[8],(unsigned)bytes);
        return;
    }
}
static void font_event_json(FILE *f,const struct font_event *e){
    fprintf(f,"{\"event\":\"font_observation\",\"kind\":\"%s\",\"phase\":%u,\"serial\":%lu,\"call_id\":%lu,\"parent_call_id\":%lu,\"draw_call_id\":%lu,\"textlines_call_id\":%lu,\"construct_call_id\":%lu,\"frame\":%lu,\"frame_authority\":%s,\"source_pc\":%u,\"caller_pc\":%u,\"ebp\":%u,\"caller_ebp\":%u,\"issues\":%u,\"language_code\":%u,\"font_id\":",
        font_functions[e->kind].name,e->phase,e->serial,e->call_id,e->parent_call_id,e->draw_call_id,e->textlines_call_id,e->construct_call_id,e->frame,font_bool(e->frame_authority),e->source_pc,e->caller,e->ebp,e->caller_ebp,e->issues,e->language);
    if(e->font_id==UINT32_MAX)fputs("null",f);else fprintf(f,"%u",e->font_id);
    fprintf(f,",\"ui_owner_address\":%u,\"ui_source_kind\":\"%s\",\"ui_call_id\":%lu,\"typed_ui_source_join\":%s",
        e->ui_owner,e->ui_call_id?font_functions[e->ui_kind].name:"unbound",e->ui_call_id,font_bool(e->ui_call_id!=0));
    fprintf(f,",\"selected_creature_address\":%u,\"selected_creature_serial\":%lu,\"register_serial\":%lu,\"font_binding\":\"%s\"",
        e->selected_creature,e->creature_serial,e->register_serial,e->resolve_serial?"same_ui_resolution":e->register_serial?"registered_instance":"unbound");
    fprintf(f,",\"manager_instance_id\":%lu,\"headline_prepare_serial\":%lu,\"headline_commit_serial\":%lu,\"headline_producer_ebp\":%u,\"headline_draw_ebp\":%u",
        e->headline.manager_instance_id,e->headline.prepare_serial,e->headline.commit_serial,e->headline.producer_ebp,e->headline.draw_ebp);
    fprintf(f,",\"headline_commit_operands_from_preparation\":%s",font_bool(e->kind==FONT_HEADLINE_COMMIT));
    fprintf(f,",\"entry_esp\":%u",e->entry_esp);
    fprintf(f,",\"floating_engine_address\":%u,\"floating_engine_ebp\":%u,\"floating_slot\":%u,\"floating_render_ebp\":%u",
        e->floating.engine,e->floating.engine_ebp,e->floating.slot,e->floating.render_ebp);
    fprintf(f,",\"font_address\":%u,\"text_entry_address\":%u,\"text_entry_index\":%u,\"text_entry_vector\":%u,\"text_entry_serial\":%lu,\"resolve_serial\":%lu,\"result_eax_u32\":%u,\"args_u32\":[",e->font_address,e->text_entry_address,e->text_entry_index,e->text_entry_vector,e->text_entry_serial,e->resolve_serial,e->result);
    for(unsigned i=0;i<font_functions[e->kind].argc;i++)fprintf(f,"%s%u",i?",":"",e->args[i]);
    fputs("],\"caller_frames\":[",f);
    for(unsigned i=0;i<e->call_frame_count;i++)fprintf(f,"%s[%u,%u,%u,%u]",i?",":"",e->call_frames[i][0],e->call_frames[i][1],e->call_frames[i][2],e->call_frames[i][3]);
    fputs("],\"pieces\":[",f);
    static const char hex[]="0123456789abcdef";
    for(unsigned i=0;i<e->pieces;i++){
        const struct font_piece *s=&e->piece[i];fprintf(f,"%s{\"name\":\"%s\",\"address\":%u,\"length\":%u,\"hex\":\"",i?",":"",s->name,s->address,s->length);
        for(unsigned j=0;j<s->length;j++){unsigned char v=e->data[s->offset+j];fputc(hex[v>>4],f);fputc(hex[v&15],f);}fputs("\"}",f);
    }
    fputs("],\"return_st0_80_hex\":\"",f);for(unsigned i=0;i<10;i++){unsigned v=e->st0_80[i];fputc(hex[v>>4],f);fputc(hex[v&15],f);}
    fputs("\",\"missing_join_source\":",f);
    if(e->issues&8)fprintf(f,"{\"owner_source\":%u,\"callsite_return_pc\":%u,\"text_entry_source\":140421568,\"font_virtual_draw_source\":138134970,\"reason\":\"required_caller_UI_class_or_entry_font_backend_scalar_join_not_source_qualified\"}",font_functions[e->kind].address,e->caller);
    else fputs("null",f);
    fputs(",\"source_gate_qualified\":false,\"native_route_qualified\":false}",f);
}
static void font_drain(void){
    if(!font_log)return;
    off_t position=ftello(font_log);
    if(position<0){font_bad(1);font_disabled=1;font_capture_active=0;return;}
    for(unsigned i=0;i<font_count;i++){
        /* Conservative complete-record size, with space reserved for the
         * explicit final refusal/requests/count/nesting ledger. Never write
         * half a record merely to consume the remaining byte budget. */
        uint64_t maximum=(uint64_t)font_events[i].length*2+16384u;
        if((uint64_t)position+maximum>FONT_LOG_BUDGET-FONT_LOG_RESERVE){
            unsigned lost=font_count-i;font_budget_dropped+=lost;font_dropped+=lost;
            font_stop_reason="owned_log_byte_budget_exhausted";
            font_bad(128);font_disabled=1;font_capture_active=0;break;
        }
        font_event_json(font_log,&font_events[i]);fputc('\n',font_log);font_logged++;
        position+=(off_t)maximum;
    }
    font_count=0;
    if(fflush(font_log)||ferror(font_log)){font_bad(1);font_disabled=1;font_capture_active=0;}
    if(!font_stop_reason&&ftello(font_log)>=(off_t)(FONT_LOG_BUDGET-FONT_LOG_RESERVE)){
        font_stop_reason="owned_log_byte_budget_exhausted";
        font_bad(128);font_disabled=1;font_capture_active=0;
    }
}
__attribute__((cdecl,noinline,used)) static void font_hook_event(unsigned kind,unsigned phase,const uint32_t *r,const unsigned char *fx){
    int saved_errno=errno;
    if(!font_installed||font_disabled)goto out;
    if((pid_t)syscall(SYS_gettid)!=font_thread){font_bad(64);goto out;}
    if(kind==FONT_HEADLINE_COMMIT&&!font_headline.copy_pending)goto out;
    struct font_pending point,*p;
    if(!phase){
        if(font_depth==FONT_DEPTH_CAP){font_bad(32);font_disabled=1;goto out;}
        p=&font_pending[font_depth];memset(p,0,sizeof(*p));p->kind=kind;p->entry_esp=r[3];p->caller_ebp=r[2];p->font_id=UINT32_MAX;
        if(!read_exact(r[3]+4,&p->caller,4)||(font_functions[kind].argc&&!read_exact(r[3]+8,p->args,font_functions[kind].argc*4))){font_bad(1);font_disabled=1;goto out;}
        p->selected=font_select(kind,p);
        if(font_depth){const struct font_pending *parent=&font_pending[font_depth-1];p->parent_call_id=parent->call_id;p->draw_call_id=parent->draw_call_id;p->textlines_call_id=parent->textlines_call_id;p->font_id=parent->font_id;p->font_address=parent->font_address;p->construct_call_id=parent->construct_call_id;p->text_entry_address=parent->text_entry_address;p->text_entry_index=parent->text_entry_index;p->text_entry_vector=parent->text_entry_vector;p->text_entry_serial=parent->text_entry_serial;p->resolve_serial=parent->resolve_serial;}
        if(font_depth){const struct font_pending *parent=&font_pending[font_depth-1];
            p->ui_owner=parent->ui_owner;p->ui_kind=parent->ui_kind;p->ui_call_id=parent->ui_call_id;}
        if(font_depth){const struct font_pending *parent=&font_pending[font_depth-1];
            p->selected_creature=parent->selected_creature;p->creature_serial=parent->creature_serial;p->register_serial=parent->register_serial;}
        if(font_depth)p->headline=font_pending[font_depth-1].headline;
        if(font_depth)p->floating=font_pending[font_depth-1].floating;
        if(kind==FONT_FLOATING){
            p->selected_creature=0;p->creature_serial=0;
            memset(&p->headline,0,sizeof(p->headline));
            p->floating.engine=r[0];p->floating.slot=r[4];
            p->floating.engine_ebp=r[2];p->floating.render_ebp=p->entry_esp;
        }
        /* Stream parentage is the nearest retained original invocation;
         * an intentionally unselected helper is not a fabricated call_id0
         * parent. Actual machine caller_pc/EBP remain unchanged. */
        p->parent_call_id=0;
        for(unsigned i=font_depth;i;i--)if(font_pending[i-1].selected){
            p->parent_call_id=font_pending[i-1].call_id;break;
        }
        struct font_pending *t=font_ancestor(FONT_TEXTLINES);
        if(t){p->font_id=t->font_id;p->font_address=t->font_address;p->text_entry_address=t->text_entry_address;p->text_entry_index=t->text_entry_index;p->text_entry_vector=t->text_entry_vector;p->text_entry_serial=t->text_entry_serial;p->resolve_serial=t->resolve_serial;}
        struct font_instance *v=font_instance(p->args[0],0);
        if(v){
            p->construct_call_id=v->construct_call_id;
            if(font_draw_kind(kind)){
                p->font_id=v->font_id;
                p->resolve_serial=v->resolve_ui_call_id==p->ui_call_id?v->resolve_serial:0;
                p->register_serial=v->register_serial;
            }else if(p->font_id==UINT32_MAX)p->font_id=v->font_id;
        }
        if(font_draw_kind(kind)||kind==FONT_CONSTRUCT||kind==FONT_CACHE||kind==FONT_REPLACE||kind==FONT_GLYPH_NEW)p->font_address=p->args[0];
        if(font_provenance_kind(kind)){
            font_provenance_depth++;
            font_capture_active=1;
        }
        font_depth++;
    }else if(phase==1){
        if(!font_depth){font_bad(4);font_disabled=1;goto out;}
        p=&font_pending[font_depth-1];
        if(p->kind!=kind||p->entry_esp!=r[2]){font_bad(4);font_disabled=1;goto out;}
        font_depth--;
        if(font_provenance_kind(kind)){
            if(!font_provenance_depth){font_bad(4);font_disabled=1;goto out;}
            font_provenance_depth--;
            font_capture_active=font_window_active||font_provenance_depth;
        }
    }else{
        memset(&point,0,sizeof(point));p=&point;p->kind=kind;
        p->selected=kind>=FONT_HEADLINE_PREPARE||font_window_active||font_provenance_depth;
        p->font_id=UINT32_MAX;p->caller_ebp=r[2];
        if(kind==FONT_FORWARD_RAW||kind==FONT_HEADLINE_PREPARE||kind>=FONT_MANAGER_NEW){
            if(!read_exact(r[3]+4,&p->caller,4)||!read_exact(r[3]+8,p->args,font_functions[kind].argc*4)){font_bad(1);goto out;}
        }else if(kind==FONT_HEADLINE_COMMIT){
            /* ADD ESP,16 has already run. These are explicitly the original
             * retained setter operands, not invented current-stack arguments. */
            p->args[0]=font_headline.manager;p->args[1]=font_headline.descriptor_address;
            p->caller=0x080be180u;
        }else if(kind==FONT_RASTER_UPLOAD&&!read_exact(r[3]+4,p->args,36)){font_bad(1);goto out;}
        if(font_depth){struct font_pending *parent=&font_pending[font_depth-1];p->parent_call_id=parent->call_id;p->draw_call_id=parent->draw_call_id;p->textlines_call_id=parent->textlines_call_id;
            if(kind==FONT_RASTER_UPLOAD)p->caller=parent->caller;}
        p->parent_call_id=0;
        for(unsigned i=font_depth;i;i--)if(font_pending[i-1].selected){
            p->parent_call_id=font_pending[i-1].call_id;break;
        }
        if(font_depth){const struct font_pending *parent=&font_pending[font_depth-1];
            p->ui_owner=parent->ui_owner;p->ui_kind=parent->ui_kind;p->ui_call_id=parent->ui_call_id;
            p->font_id=parent->font_id;p->font_address=parent->font_address;p->construct_call_id=parent->construct_call_id;
            p->resolve_serial=parent->resolve_serial;}
        if(font_depth){const struct font_pending *parent=&font_pending[font_depth-1];
            p->selected_creature=parent->selected_creature;p->creature_serial=parent->creature_serial;p->register_serial=parent->register_serial;}
        if(font_depth)p->headline=font_pending[font_depth-1].headline;
        if(font_depth)p->floating=font_pending[font_depth-1].floating;
        if(kind==FONT_FORWARD_RAW){
            struct font_instance *v=font_instance(p->args[0],0);p->font_address=p->args[0];
            if(v){p->font_id=v->font_id;p->construct_call_id=v->construct_call_id;
                p->resolve_serial=v->resolve_ui_call_id==p->ui_call_id?v->resolve_serial:0;p->register_serial=v->register_serial;}
        }
    }
    if(!p->selected)goto out;
    if(font_count==FONT_EVENT_CAP){font_bad(128);font_dropped++;font_disabled=1;goto out;}
    struct font_event *e=&font_events[font_count++];memset(e,0,offsetof(struct font_event,data));
    e->kind=kind;e->phase=phase;e->serial=++font_serial;e->frame=font_frame+1;e->frame_authority=font_frame_bound;
    if(!phase){p->call_id=e->serial;if(kind==FONT_DRAW)p->draw_call_id=p->call_id;if(kind==FONT_TEXTLINES)p->textlines_call_id=p->call_id;if(kind==FONT_CONSTRUCT)p->construct_call_id=p->call_id;font_entry_counts[kind]++;}
    else if(phase==1)font_return_counts[kind]++;else{p->call_id=e->serial;font_point_counts[kind]++;}
    if(!phase&&(font_ui_kind(kind)||kind==FONT_HEADLINE||kind==FONT_FLOATING)){
        p->ui_owner=p->args[0];p->ui_kind=kind;p->ui_call_id=p->call_id;
        if(kind==FONT_HEADLINE){
            p->headline=font_headline.link;p->headline.draw_ebp=p->entry_esp;p->selected_creature=font_headline.creature;
            p->creature_serial=font_headline.link.prepare_serial;
        }
    }
    e->call_id=p->call_id;e->parent_call_id=p->parent_call_id;e->draw_call_id=p->draw_call_id;e->textlines_call_id=p->textlines_call_id;e->construct_call_id=p->construct_call_id;
    e->font_id=p->font_id;e->font_address=p->font_address;e->text_entry_address=p->text_entry_address;e->text_entry_index=p->text_entry_index;e->text_entry_vector=p->text_entry_vector;e->text_entry_serial=p->text_entry_serial;e->resolve_serial=p->resolve_serial;
    e->ui_owner=p->ui_owner;e->ui_kind=p->ui_kind;e->ui_call_id=p->ui_call_id;
    e->selected_creature=p->selected_creature;e->creature_serial=p->creature_serial;e->register_serial=p->register_serial;
    e->headline=p->headline;
    e->floating=p->floating;
    e->entry_esp=p->entry_esp;
    e->caller=p->caller;e->ebp=r[2];e->caller_ebp=p->caller_ebp;memcpy(e->args,p->args,sizeof(e->args));memcpy(e->st0_80,fx+32,10);
    e->source_pc=phase==1?font_return_pc[kind]:font_functions[kind].address;e->result=r[7];
    /* Observe the already-computed result at LEA/MOV epilogues, without
     * calling a getter or guessing any floating-point argument. */
    if(phase==1&&kind==FONT_RESOLVE)e->result=r[4];
    if(phase==1&&kind==FONT_TEXT_ENTRY)e->result=r[5]+r[7]*4;
    if(phase==1&&kind==FONT_GLYPH_RECORD)e->result=r[5]+r[7]*8;
    font_observe(e,p,r);if(e->issues)font_bad(e->issues);font_records++;
    if((phase==1||(phase==2&&kind==FONT_HEADLINE_COMMIT))&&font_count>=FONT_EVENT_CAP/2){font_pressure_drains++;font_drain();}
out:
    if(font_disabled)font_capture_active=0;
    errno=saved_errno;
}
/* Cursor owns both83D082C patches. Its existing saved-register callback
 * forwards here before cursor selection filtering; no original call is
 * duplicated and no observer installs a second detour on the same bytes. */
static void font_texture_observe(unsigned phase,const uint32_t *r,const unsigned char *fx){
    if(font_installed&&font_capture_active)font_hook_event(FONT_TEXTURE,phase,r,fx);
}
/* Cursor also owns the actually reached Inventory3 vf06 pair. Observe its
 * original stack/EBP lifetime before cursor filters, never install it twice. */
static void font_inventory_observe(unsigned phase,const uint32_t *r,const unsigned char *fx){
    if(font_installed&&font_capture_active)font_hook_event(FONT_INVENTORY_DRAW,phase,r,fx);
}
static void font_context_json(FILE *f){
    fprintf(f,"{\"schema\":1,\"requested\":%s,\"installed\":%s,\"disabled\":%s,\"frame_callback_bound\":%s,\"extra_SDK_queries\":false,\"native_getter_calls\":false,\"game_state_writes\":false,\"RNG_calls\":false,\"original_file_mutated\":false,\"source_gate_qualified\":false,\"native_route_qualified\":false,\"event_capacity\":%u,\"nesting_capacity\":%u,\"payload_capacity\":%u,\"records\":%lu,\"logged\":%lu,\"dropped\":%lu,\"refusals\":%lu,\"pressure_drains\":%lu,\"freetype_loaded_module_path_hex\":\"",font_bool(font_requested),font_bool(font_installed),font_bool(font_disabled),font_bool(font_frame_bound),FONT_EVENT_CAP,FONT_DEPTH_CAP,FONT_PAYLOAD_CAP,font_records,font_logged,font_dropped,font_refusals,font_pressure_drains);
    static const char hex[]="0123456789abcdef";for(unsigned i=0;font_library_path[i];i++){unsigned char v=font_library_path[i];fputc(hex[v>>4],f);fputc(hex[v&15],f);}
    fprintf(f,"\",\"freetype_loaded_module_base\":%lu,\"library_identity_available\":%s,\"library_implementation_decoded\":false,\"observation_mode\":\"declared_frames_with_construction_provenance\",\"request_capacity\":%u,\"log_budget_bytes\":%lu,\"budget_dropped_records\":%lu,\"requested_presented_frames\":%lu,\"unrequested_presented_frames\":%lu,\"outside_window_font_call_count_known\":false,\"stop_reason\":",(unsigned long)font_library_base,font_bool(font_library_path[0]!=0),FONT_REQUEST_CAP,FONT_LOG_BUDGET,font_budget_dropped,font_requested_presented,font_unrequested_presented);
    if(font_stop_reason)fprintf(f,"\"%s\"",font_stop_reason);else fputs("null",f);
    fprintf(f,",\"headline_copy_pending\":%s",font_bool(font_headline.copy_pending));
    fputs(",\"observation_requests\":[",f);
    for(unsigned i=0;i<font_request_count;i++)fprintf(f,"%s{\"frame\":%lu,\"fulfilled\":%s}",i?",":"",font_requests[i],font_bool(font_request_fulfilled[i]));
    fputs("]}",f);
}
/* A request cannot retroactively certify earlier font calls in its frame.
 * N+1 is accepted only at the open presented boundary; every original font
 * detour closes it without touching source registers/flags/FP state. */
__attribute__((visibility("default"))) int sacred_route_font_request(unsigned long frame){
    int saved_errno=errno,accepted=0;
    if(!font_installed||font_disabled)goto out;
    if((pid_t)syscall(SYS_gettid)!=font_thread){font_bad(64);goto out;}
    if(!frame||frame<=font_frame){font_bad(16);goto out;}
    if(font_request_index(frame)>=0){accepted=1;goto out;}
    if(font_depth||(frame==font_frame+1&&!font_boundary_open)){font_bad(16);goto out;}
    if(font_request_count==FONT_REQUEST_CAP){font_bad(2);goto out;}
    font_requests[font_request_count++]=frame;
    if(frame==font_frame+1){font_window_active=1;font_capture_active=1;}
    fprintf(font_log,"{\"event\":\"observation_request\",\"frame\":%lu,\"declared_after_frame\":%lu,\"accepted\":true}\n",frame,font_frame);
    accepted=1;
out:errno=saved_errno;return accepted;
}
__attribute__((visibility("default"))) void sacred_route_font_frame(unsigned long frame){
    int saved_errno=errno;
    if(font_installed){
        if((pid_t)syscall(SYS_gettid)!=font_thread){font_bad(64);goto out;}
        if(!frame||frame!=font_frame+1||font_depth||font_headline.copy_pending){font_bad(16);font_disabled=1;}
        int request=font_request_index(frame);
        font_frame_first=font_previous_boundary_serial+1;font_frame_last=font_serial;font_previous_boundary_serial=font_serial;
        font_frame=frame;font_frame_bound=1;font_drain();
        if(request>=0){font_requested_presented++;font_request_fulfilled[request]=!font_disabled&&!font_depth;}
        else font_unrequested_presented++;
        if(!font_stop_reason)fprintf(font_log,"{\"event\":\"presented_frame\",\"frame\":%lu,\"first_serial\":%lu,\"last_serial\":%lu,\"unfinished_calls\":%u,\"pressure_drains\":%lu,\"capture_requested\":%s,\"capture_fulfilled\":%s}\n",frame,font_frame_first,font_frame_last,font_depth,font_pressure_drains,font_bool(request>=0),font_bool(request>=0&&font_request_fulfilled[request]));
        font_window_active=frame!=ULONG_MAX&&font_request_index(frame+1)>=0;
        font_capture_active=!font_disabled&&(font_window_active||font_provenance_depth);
        font_boundary_open=!font_disabled&&!font_depth;
    }
out:errno=saved_errno;
}
static void font_capture_json(FILE *f,unsigned long frame){
    int saved_errno=errno,request=font_request_index(frame);fputs("{\"scope\":",f);font_context_json(f);
    int exact=font_installed&&!font_disabled&&font_frame_bound&&frame==font_frame;
    fprintf(f,",\"frame\":%lu,\"exactframe\":%s,\"capture_requested\":%s,\"capture_fulfilled\":%s,\"window_available\":%s,\"first_serial\":%lu,\"last_serial\":%lu,\"pending_records\":%u,\"unfinished_calls\":%u,\"owned_trace\":\"font-trace.jsonl\",\"observations\":[",frame,font_bool(exact),font_bool(request>=0),font_bool(request>=0&&font_request_fulfilled[request]),font_bool(exact&&request>=0&&font_request_fulfilled[request]),font_frame_first,font_frame_last,font_count,font_depth);
    for(unsigned i=0;i<font_count;i++){if(i)fputc(',',f);font_event_json(f,&font_events[i]);}fputs("]}",f);errno=saved_errno;
}

/* Every hook has the same aligned four-argument C boundary. PUSHAD's saved ESP
 * is source ESP-4; the 512-byte FXSAVE area cannot overlap its pointer slot.
 * The absolute original GL transfer retains the original return PC. */
#define FONT_SAVE_CALL(kind,phase) \
    "pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $" #phase "; pushl $" #kind "; call font_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; "
#define FONT_HOOK(index,kind,phase,replay,continuation) \
__attribute__((naked,used)) static void font_hook_##index(void){ \
    __asm__ volatile("movl $0,font_boundary_open; " FONT_SAVE_CALL(kind,phase) replay continuation); \
}
#define FONT_WINDOW_HOOK(index,kind,phase,replay,continuation) \
__attribute__((naked,used)) static void font_hook_##index(void){ \
    __asm__ volatile("movl $0,font_boundary_open; pushfl; cmpl $0,font_capture_active; jne 1f; popfl; " replay continuation \
        "1: popfl; " FONT_SAVE_CALL(kind,phase) replay continuation); \
}
FONT_WINDOW_HOOK(0,0,0,".byte 0x55,0x89,0xe5,0x57,0x56; ","pushl $0x85ea9c5; ret;")
FONT_WINDOW_HOOK(1,0,1,".byte 0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3; ","")
FONT_HOOK(2,1,0,".byte 0x55,0x89,0xe5,0x57,0x56; ","pushl $0x83bbdb1; ret;")
FONT_HOOK(3,1,1,".byte 0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3; ","")
FONT_WINDOW_HOOK(4,2,0,".byte 0x55,0x89,0xe5,0x57,0x56; ","pushl $0x83bc5bf; ret;")
FONT_WINDOW_HOOK(5,2,1,".byte 0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3; ","")
FONT_WINDOW_HOOK(6,3,0,".byte 0x55,0x89,0xe5,0x57,0x56; ","pushl $0x80540d5; ret;")
FONT_WINDOW_HOOK(7,3,1,".byte 0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3; ","")
FONT_WINDOW_HOOK(8,4,0,".byte 0x55,0x89,0xe5,0x56,0x53; ","pushl $0x80547f7; ret;")
FONT_WINDOW_HOOK(9,4,1,".byte 0x8d,0x65,0xf8,0x5b,0x5e,0x5d,0xc3; ","")
FONT_WINDOW_HOOK(10,5,0,".byte 0x55,0x89,0xe5,0x57,0x56; ","pushl $0x8054a9d; ret;")
FONT_WINDOW_HOOK(11,5,1,".byte 0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3; ","")
FONT_HOOK(12,6,0,".byte 0x55,0x89,0xe5,0x57,0x56; ","pushl $0x83bf31f; ret;")
FONT_HOOK(13,6,1,".byte 0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3; ","")
FONT_HOOK(14,7,0,".byte 0x55,0x89,0xe5,0x57,0x56; ","pushl $0x83bf48d; ret;")
FONT_HOOK(15,7,1,".byte 0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3; ","")
FONT_HOOK(16,8,0,".byte 0x55,0x89,0xe5,0x56,0x53; ","pushl $0x809578d; ret;")
FONT_HOOK(17,8,1,".byte 0x8d,0x65,0xf8,0x5b,0x5e,0x5d,0xc3; ","")
FONT_HOOK(18,9,0,".byte 0x55,0x89,0xe5,0x57,0x56; ","pushl $0x80a0f69; ret;")
FONT_HOOK(19,9,1,".byte 0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3; ","")
FONT_HOOK(20,10,0,".byte 0x55,0x89,0xe5,0x56,0x53; ","pushl $0x83b8a5f; ret;")
FONT_HOOK(21,10,1,".byte 0x8d,0x65,0xf8,0x5b,0x5e,0x5d,0xc3; ","")
FONT_WINDOW_HOOK(22,11,0,".byte 0x55,0x89,0xe5,0x53,0x8b,0x55,0x08; ","pushl $0x83b8aa9; ret;")
FONT_WINDOW_HOOK(23,11,1,".byte 0x89,0xd8,0x5b,0x5d,0xc3; ","")
FONT_HOOK(24,12,0,".byte 0x55,0x89,0xe5,0x57,0x56; ","pushl $0x8096743; ret;")
FONT_HOOK(25,12,1,".byte 0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3; ","")
FONT_HOOK(26,13,0,".byte 0x55,0x89,0xe5,0x57,0x56; ","pushl $0x83bc02b; ret;")
FONT_HOOK(27,13,1,".byte 0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3; ","")
FONT_WINDOW_HOOK(28,14,0,".byte 0x55,0x89,0xe5,0x8b,0x45,0x0c; ","pushl $0x86d02a6; ret;")
FONT_WINDOW_HOOK(29,14,1,".byte 0x8d,0x04,0x82,0x5d,0xc3; ","")
FONT_WINDOW_HOOK(30,15,0,".byte 0x55,0x89,0xe5,0x8b,0x45,0x0c; ","pushl $0x869f85c; ret;")
FONT_WINDOW_HOOK(31,15,1,".byte 0x8d,0x04,0xc2,0x5d,0xc3; ","")
FONT_WINDOW_HOOK(32,16,0,".byte 0x55,0x89,0xe5,0x56,0x53; ","pushl $0x83b275f; ret;")
FONT_WINDOW_HOOK(33,16,1,".byte 0x8d,0x65,0xf8,0x5b,0x5e,0x5d,0xc2,0x04,0x00; ","")
FONT_WINDOW_HOOK(34,17,0,".byte 0x55,0x89,0xe5,0x57,0x56; ","pushl $0x83b7145; ret;")
FONT_WINDOW_HOOK(35,17,1,".byte 0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3; ","")
FONT_HOOK(36,18,0,".byte 0x55,0x89,0xe5,0x57,0x56; ","pushl $0x83bb907; ret;")
FONT_HOOK(37,18,1,".byte 0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3; ","")
FONT_WINDOW_HOOK(38,19,0,".byte 0x55,0x89,0xe5,0x56,0x53; ","pushl $0x8053259; ret;")
FONT_WINDOW_HOOK(39,19,1,".byte 0x8d,0x65,0xf8,0x5b,0x5e,0x5d,0xc3; ","")
FONT_WINDOW_HOOK(40,21,2,"","pushl $0x8054c37; jmp *0x9551dd4;")
FONT_WINDOW_HOOK(41,22,0,".byte 0x55,0x89,0xe5,0x57,0x56; ","pushl $0x8530a87; ret;")
FONT_WINDOW_HOOK(42,22,1,".byte 0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3; ","")
FONT_WINDOW_HOOK(43,23,0,".byte 0x55,0x89,0xe5,0x57,0x56; ","pushl $0x853237d; ret;")
FONT_WINDOW_HOOK(44,23,1,".byte 0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3; ","")
FONT_WINDOW_HOOK(45,24,0,".byte 0x55,0x89,0xe5,0x57,0x56; ","pushl $0x85edd49; ret;")
FONT_WINDOW_HOOK(46,24,1,".byte 0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3; ","")
FONT_WINDOW_HOOK(47,25,0,".byte 0x55,0x89,0xe5,0x57,0x56; ","pushl $0x855ca5d; ret;")
FONT_WINDOW_HOOK(48,25,1,".byte 0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3; ","")
FONT_WINDOW_HOOK(49,26,0,".byte 0x55,0x89,0xe5,0x57,0x56; ","pushl $0x855d689; ret;")
FONT_WINDOW_HOOK(50,26,1,".byte 0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3; ","")
FONT_WINDOW_HOOK(51,27,0,".byte 0x55,0x89,0xe5,0x57,0x56; ","pushl $0x854af63; ret;")
FONT_WINDOW_HOOK(52,27,1,".byte 0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3; ","")
FONT_WINDOW_HOOK(53,28,0,".byte 0x55,0x89,0xe5,0x57,0x56; ","pushl $0x854a62f; ret;")
FONT_WINDOW_HOOK(54,28,1,".byte 0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3; ","")
FONT_WINDOW_HOOK(55,29,2,".byte 0x55,0x89,0xe5,0x83,0xec,0x10; ","pushl $0x83b6fda; ret;")
FONT_WINDOW_HOOK(56,30,0,".byte 0x55,0x89,0xe5,0x57,0x56; ","pushl $0x83b72f1; ret;")
FONT_WINDOW_HOOK(57,30,1,".byte 0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3; ","")
FONT_WINDOW_HOOK(58,31,0,".byte 0x55,0x89,0xe5,0x57,0x56; ","pushl $0x83b7489; ret;")
FONT_WINDOW_HOOK(59,31,1,".byte 0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3; ","")
FONT_WINDOW_HOOK(60,32,0,".byte 0x55,0x89,0xe5,0x57,0x56; ","pushl $0x83be8a7; ret;")
FONT_WINDOW_HOOK(61,32,1,".byte 0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3; ","")
FONT_WINDOW_HOOK(62,33,2,".byte 0x89,0x85,0xf0,0xfe,0xff,0xff; ","pushl $0x854b016; ret;")
FONT_WINDOW_HOOK(63,35,0,".byte 0x55,0x89,0xe5,0x57,0x56; ","pushl $0x84fd045; ret;")
FONT_WINDOW_HOOK(64,35,1,".byte 0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3; ","")
FONT_HOOK(65,36,2,".byte 0x55,0x89,0xe5,0x57,0x56; ","pushl $0x84fd71d; ret;")
FONT_HOOK(66,37,2,".byte 0x8d,0x96,0xf0,0x01,0x00,0x00; ","pushl $0x80be189; ret;")
FONT_HOOK(67,38,2,".byte 0x55,0x89,0xe5,0x57,0x56; ","pushl $0x84f4db9; ret;")
FONT_HOOK(68,39,2,".byte 0x55,0x89,0xe5,0x57,0x56; ","pushl $0x84f51ad; ret;")
FONT_HOOK(69,40,2,".byte 0x55,0x89,0xe5,0x57,0x56; ","pushl $0x84f5517; ret;")
FONT_HOOK(70,41,2,".byte 0x55,0x89,0xe5,0x57,0x56; ","pushl $0x84f5881; ret;")
FONT_WINDOW_HOOK(71,42,0,".byte 0x55,0x89,0xe5,0x57,0x56; ","pushl $0x80f62cd; ret;")
FONT_WINDOW_HOOK(72,42,1,".byte 0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3; ","")
#undef FONT_HOOK
#undef FONT_WINDOW_HOOK
#undef FONT_SAVE_CALL
struct font_site {uintptr_t address;unsigned length;unsigned char signature[12];void *hook;};
static const struct font_site font_sites[]={
    {0x85ea9c0u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)font_hook_0},
    {0x85eb387u,8,{0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3},(void*)font_hook_1},
    {0x83bbdacu,5,{0x55,0x89,0xe5,0x57,0x56},(void*)font_hook_2},
    {0x83bc01du,8,{0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3},(void*)font_hook_3},
    {0x83bc5bau,5,{0x55,0x89,0xe5,0x57,0x56},(void*)font_hook_4},
    {0x83be7efu,8,{0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3},(void*)font_hook_5},
    {0x80540d0u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)font_hook_6},
    {0x805424cu,8,{0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3},(void*)font_hook_7},
    {0x80547f2u,5,{0x55,0x89,0xe5,0x56,0x53},(void*)font_hook_8},
    {0x805483eu,7,{0x8d,0x65,0xf8,0x5b,0x5e,0x5d,0xc3},(void*)font_hook_9},
    {0x8054a98u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)font_hook_10},
    {0x8054c47u,8,{0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3},(void*)font_hook_11},
    {0x83bf31au,5,{0x55,0x89,0xe5,0x57,0x56},(void*)font_hook_12},
    {0x83bf41bu,8,{0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3},(void*)font_hook_13},
    {0x83bf488u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)font_hook_14},
    {0x83bf62eu,8,{0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3},(void*)font_hook_15},
    {0x8095788u,5,{0x55,0x89,0xe5,0x56,0x53},(void*)font_hook_16},
    {0x8096737u,7,{0x8d,0x65,0xf8,0x5b,0x5e,0x5d,0xc3},(void*)font_hook_17},
    {0x80a0f64u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)font_hook_18},
    {0x80a13ddu,8,{0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3},(void*)font_hook_19},
    {0x83b8a5au,5,{0x55,0x89,0xe5,0x56,0x53},(void*)font_hook_20},
    {0x83b8a9bu,7,{0x8d,0x65,0xf8,0x5b,0x5e,0x5d,0xc3},(void*)font_hook_21},
    {0x83b8aa2u,7,{0x55,0x89,0xe5,0x53,0x8b,0x55,0x08},(void*)font_hook_22},
    {0x83b8acau,5,{0x89,0xd8,0x5b,0x5d,0xc3},(void*)font_hook_23},
    {0x809673eu,5,{0x55,0x89,0xe5,0x57,0x56},(void*)font_hook_24},
    {0x8097453u,8,{0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3},(void*)font_hook_25},
    {0x83bc026u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)font_hook_26},
    {0x83bc444u,8,{0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3},(void*)font_hook_27},
    {0x86d02a0u,6,{0x55,0x89,0xe5,0x8b,0x45,0x0c},(void*)font_hook_28},
    {0x86d02aeu,5,{0x8d,0x04,0x82,0x5d,0xc3},(void*)font_hook_29},
    {0x869f856u,6,{0x55,0x89,0xe5,0x8b,0x45,0x0c},(void*)font_hook_30},
    {0x869f864u,5,{0x8d,0x04,0xc2,0x5d,0xc3},(void*)font_hook_31},
    {0x83b275au,5,{0x55,0x89,0xe5,0x56,0x53},(void*)font_hook_32},
    {0x83b27d5u,9,{0x8d,0x65,0xf8,0x5b,0x5e,0x5d,0xc2,0x04,0x00},(void*)font_hook_33},
    {0x83b7140u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)font_hook_34},
    {0x83b7283u,8,{0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3},(void*)font_hook_35},
    {0x83bb902u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)font_hook_36},
    {0x83bba9cu,8,{0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3},(void*)font_hook_37},
    {0x8053254u,5,{0x55,0x89,0xe5,0x56,0x53},(void*)font_hook_38},
    {0x805337eu,7,{0x8d,0x65,0xf8,0x5b,0x5e,0x5d,0xc3},(void*)font_hook_39},
    {0x8054c31u,6,{0xff,0x15,0xd4,0x1d,0x55,0x09},(void*)font_hook_40},
    {0x8530a82u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)font_hook_41},
    {0x8530d74u,8,{0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3},(void*)font_hook_42},
    {0x8532378u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)font_hook_43},
    {0x85328ddu,8,{0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3},(void*)font_hook_44},
    {0x85edd44u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)font_hook_45},
    {0x85ee266u,8,{0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3},(void*)font_hook_46},
    {0x855ca58u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)font_hook_47},
    {0x855d67bu,8,{0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3},(void*)font_hook_48},
    {0x855d684u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)font_hook_49},
    {0x855e276u,8,{0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3},(void*)font_hook_50},
    {0x854af5eu,5,{0x55,0x89,0xe5,0x57,0x56},(void*)font_hook_51},
    {0x854e1ffu,8,{0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3},(void*)font_hook_52},
    {0x854a62au,5,{0x55,0x89,0xe5,0x57,0x56},(void*)font_hook_53},
    {0x854af55u,8,{0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3},(void*)font_hook_54},
    {0x83b6fd4u,6,{0x55,0x89,0xe5,0x83,0xec,0x10},(void*)font_hook_55},
    {0x83b72ecu,5,{0x55,0x89,0xe5,0x57,0x56},(void*)font_hook_56},
    {0x83b747bu,8,{0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3},(void*)font_hook_57},
    {0x83b7484u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)font_hook_58},
    {0x83b7613u,8,{0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3},(void*)font_hook_59},
    {0x83be8a2u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)font_hook_60},
    {0x83be92eu,8,{0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3},(void*)font_hook_61},
    {0x854b010u,6,{0x89,0x85,0xf0,0xfe,0xff,0xff},(void*)font_hook_62},
    {0x84fd040u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)font_hook_63},
    {0x84fd70fu,8,{0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3},(void*)font_hook_64},
    {0x84fd718u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)font_hook_65},
    {0x80be183u,6,{0x8d,0x96,0xf0,0x01,0x00,0x00},(void*)font_hook_66},
    {0x84f4db4u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)font_hook_67},
    {0x84f51a8u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)font_hook_68},
    {0x84f5512u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)font_hook_69},
    {0x84f587cu,5,{0x55,0x89,0xe5,0x57,0x56},(void*)font_hook_70},
    {0x80f62c8u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)font_hook_71},
    {0x80f6712u,8,{0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3},(void*)font_hook_72},
};
#define FONT_SITE_COUNT (sizeof(font_sites)/sizeof(font_sites[0]))
static unsigned char font_patches[FONT_SITE_COUNT][12];

static int font_module_identity(struct dl_phdr_info *info,size_t size,void *unused){
    (void)size;(void)unused;
    if(!info->dlpi_name||!strstr(info->dlpi_name,"libfreetype.so"))return 0;
    size_t n=strlen(info->dlpi_name);if(n>=sizeof(font_library_path))return 0;
    if(font_library_path[0]){font_library_path[0]=0;font_library_base=0;return 1;}
    memcpy(font_library_path,info->dlpi_name,n+1);font_library_base=info->dlpi_addr;return 0;
}
static void font_finalledger(FILE *f,const char *event){
    fprintf(f,"{\"event\":\"%s\",\"scope\":",event);font_context_json(f);
    fprintf(f,",\"presented_frame\":%lu,\"last_serial\":%lu,\"last_logged_serial\":%lu,\"buffered_records\":%u,\"unfinished_calls\":%u,\"counts_consistent\":%s,\"log_write_error\":%s,\"refusal_counts\":{",font_frame,font_serial,font_logged,font_count,font_depth,font_bool(font_records==font_logged+font_count+font_budget_dropped&&font_serial==font_records),font_bool(font_log&&ferror(font_log)));
    for(unsigned i=0;i<8;i++)fprintf(f,"%s\"%s\":%lu",i?",":"",font_issue_names[i],font_issue_counts[i]);
    fputs("},\"kind_counts\":[",f);
    for(unsigned i=0;i<FONT_KIND_COUNT;i++)fprintf(f,"%s{\"kind\":\"%s\",\"entry\":%lu,\"return\":%lu,\"point\":%lu}",i?",":"",font_functions[i].name,font_entry_counts[i],font_return_counts[i],font_point_counts[i]);
    fputs("],\"unfinished_call_ids\":[",f);
    for(unsigned i=0;i<font_depth;i++)fprintf(f,"%s{\"kind\":\"%s\",\"call_id\":%lu,\"selected\":%s}",i?",":"",font_functions[font_pending[i].kind].name,font_pending[i].call_id,font_bool(font_pending[i].selected));
    fputs("]}\n",f);
}
static void font_install_refuse(const char *reason){
    font_disabled=1;font_refusals++;fprintf(stderr,"[font-trace] REFUSED: %s\n",reason);
    if(font_log){fprintf(font_log,"{\"event\":\"installation_refused\",\"reason\":\"%s\"}\n",reason);font_finalledger(font_log,"trace_end");fclose(font_log);font_log=NULL;}
    _exit(2);
}
__attribute__((constructor)) static void install_font_trace(void){
    const char *enabled=getenv("SACRED_ROUTE_FONT_TRACE");font_requested=enabled&&!strcmp(enabled,"1");if(!font_requested)return;
    const char *cursor=getenv("SACRED_ROUTE_CURSOR_TRACE");
    if(!cursor||strcmp(cursor,"1"))font_install_refuse("shared original texture observer requires SACRED_ROUTE_CURSOR_TRACE=1");
    const char *dir=getenv("SACRED_ROUTE_DIR");if(!dir||!*dir)font_install_refuse("owned route directory required");
    long page=sysconf(_SC_PAGESIZE);if(page<=0||(page&(page-1)))font_install_refuse("invalid page size");
    const char *frames=getenv("SACRED_ROUTE_FONT_FRAMES");
    if(frames&&*frames){
        const char *p=frames;
        for(;;){
            if(*p<'0'||*p>'9')font_install_refuse("font frame list must contain positive decimal frames");
            unsigned long value=0;
            while(*p>='0'&&*p<='9'){
                unsigned digit=(unsigned)(*p++-'0');
                if(value>(ULONG_MAX-digit)/10)font_install_refuse("font frame list overflow");
                value=value*10+digit;
            }
            if(!value||font_request_index(value)>=0)font_install_refuse("font frame list contains zero or duplicate");
            if(font_request_count==FONT_REQUEST_CAP)font_install_refuse("font frame request capacity exceeded");
            font_requests[font_request_count++]=value;
            if(!*p)break;
            if(*p++!=',')font_install_refuse("font frame list delimiter");
        }
    }
    uintptr_t pages[FONT_SITE_COUNT];unsigned page_count=0;unsigned char current[12];
    /* Every source instruction/page/span check precedes ANY image mutation. */
    for(unsigned i=0;i<FONT_SITE_COUNT;i++){
        const struct font_site *s=&font_sites[i];
        if(!read_exact(s->address,current,s->length)||memcmp(current,s->signature,s->length))font_install_refuse("original source instruction signature mismatch");
        uintptr_t start=s->address&~((uintptr_t)page-1);
        if(((s->address+s->length-1)&~((uintptr_t)page-1))!=start)font_install_refuse("source hook spans pages");
        for(unsigned j=0;j<i;j++)if(s->address<font_sites[j].address+font_sites[j].length&&font_sites[j].address<s->address+s->length)font_install_refuse("overlapping owned source spans");
        unsigned j=0;while(j<page_count&&pages[j]!=start)j++;if(j==page_count)pages[page_count++]=start;
    }
    font_events=mmap(NULL,sizeof(*font_events)*FONT_EVENT_CAP,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
    if(font_events==MAP_FAILED){font_events=NULL;font_install_refuse("bounded observation storage mapping");}
    char path[PATH_MAX];int n=snprintf(path,sizeof(path),"%s/font-trace.jsonl",dir);
    if(n<0||(size_t)n>=sizeof(path))font_install_refuse("log path overflow");
    font_log=fopen(path,"wx");if(!font_log)font_install_refuse("exclusive trace log required");
    if(setvbuf(font_log,font_log_buffer,_IOFBF,sizeof(font_log_buffer)))font_install_refuse("preallocated trace stream buffer");
    dl_iterate_phdr(font_module_identity,NULL);if(!font_library_path[0])font_bad(8);
    for(unsigned i=0;i<page_count;i++)if(mprotect((void*)pages[i],(size_t)page,PROT_READ|PROT_WRITE))font_install_refuse("temporary writable source page");
    for(unsigned i=0;i<FONT_SITE_COUNT;i++){
        const struct font_site *s=&font_sites[i];unsigned char *patch=font_patches[i];
        correction_jump(s->address,s->hook,patch);memset(patch+5,0x90,s->length-5);
        memcpy((void*)s->address,patch,s->length);
    }
    for(unsigned i=0;i<page_count;i++){
        __builtin___clear_cache((char*)pages[i],(char*)(pages[i]+page));
        if(mprotect((void*)pages[i],(size_t)page,PROT_READ|PROT_EXEC))font_install_refuse("restore executable source page");
    }
    font_thread=(pid_t)syscall(SYS_gettid);font_installed=1;
    font_window_active=font_request_index(1)>=0;font_capture_active=font_window_active;
    fputs("{\"event\":\"trace_installed\",\"scope\":",font_log);font_context_json(font_log);
    fputs(",\"sites\":[",font_log);for(unsigned i=0;i<FONT_SITE_COUNT;i++)fprintf(font_log,"%s%u",i?",":"",(unsigned)font_sites[i].address);
    fputs("],\"protocol\":\"native_font_trace.protocol.json\",\"byte_provenance\":\"native_font_trace.sites.json\",\"transparency\":\"GPR_flags_DF_aligned_FXSAVE_FXRSTOR_errno\",\"timing_noninterference_claimed\":false}\n",font_log);fflush(font_log);
}
__attribute__((destructor)) static void font_trace_end(void){
    if(!font_log)return;
    font_drain();font_finalledger(font_log,"trace_end");fclose(font_log);font_log=NULL;
    /* Installed detours can still be reached by a later ELF destructor.
     * Do not let a closed observer dereference unmapped event storage. */
    font_installed=0;
    font_capture_active=0;font_boundary_open=0;
    if(font_events){munmap(font_events,sizeof(*font_events)*FONT_EVENT_CAP);font_events=NULL;}
}
#undef FONT_EVENT_CAP
#undef FONT_DEPTH_CAP
#undef FONT_PAYLOAD_CAP
#undef FONT_TEXT_CAP
#undef FONT_PIECE_CAP
#undef FONT_INSTANCE_CAP
#undef FONT_KIND_COUNT
#undef FONT_SITE_COUNT
#undef FONT_REQUEST_CAP
#undef FONT_LOG_BUDGET
#undef FONT_LOG_RESERVE
