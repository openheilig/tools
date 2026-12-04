/* Private include-only i386 observer. Reuses native_route read_exact,
 * bytes_json and correction_jump; include after oracle_clock_precision.c.
 * No source/SDK getters, additional stream reads, or game-state writes.
 * File-object lifetimes and source-call frames, not OS identities, join events.
 * Read native_balance_trace.protocol.json before consuming this trace. */
#include <errno.h>
#if !defined(__i386__)
#error "balance observation requires i386 cdecl"
#endif
#define BAL_EVENT_CAP 256u
#define BAL_DEPTH_CAP 16u
#define BAL_LIFE_CAP 16u
#define BAL_NAME_CAP 280u
struct balance_lifetime {
    unsigned long id;
    uint32_t object,handle,owner_ebp,open_caller,import_caller;
    unsigned arm,name_available,initialized;
    char name[BAL_NAME_CAP];
};
struct balance_pending {
    unsigned long id;
    uint32_t ebp,owner_ebp,caller,destination,object;
    unsigned arm;
    struct balance_lifetime life;
};
struct balance_event {
    unsigned site,issues,arm,name_available,object_available,coefficients_available;
    unsigned length_available,filename_lifetime_join,read_method_available;
    unsigned long serial,frame,presented_frame,load_id,lifetime_id;
    uint32_t caller,owner_ebp,importer_ebp,object,object_words[2],destination;
    uint32_t result,requested_length,read_destination,read_method,length_word;
    uint32_t coefficients[8];
    char name[BAL_NAME_CAP];
};
struct balance_storage {
    struct balance_event events[BAL_EVENT_CAP],last_payload;
    struct balance_lifetime lives[BAL_LIFE_CAP];
    struct balance_pending opens[BAL_DEPTH_CAP],imports[BAL_DEPTH_CAP];
    char log_buffer[32768];
};
static struct balance_storage *balance_storage;
static FILE *balance_log;
static int balance_requested,balance_installed,balance_disabled,balance_write_error;
static pid_t balance_thread;
static unsigned balance_count,balance_open_depth,balance_import_depth;
static unsigned long balance_serial,balance_records,balance_logged,balance_dropped;
static unsigned long balance_refusals,balance_presented_frame,balance_pressure_drains;
static unsigned long balance_foreign_threads;
static const char *const balance_site_names[]={
    "file_open_entry","file_open_return","file_close_entry","import_entry",
    "length_read_return","payload_read_return","import_return"
};
static const uintptr_t balance_addresses[]={
    0x083c5ca0,0x083c5d5b,0x083c5d66,0x086607dc,
    0x0866080b,0x0866081d,0x08660c8c
};
static const char *balance_bool(int value){return value?"true":"false";}
static unsigned balance_open_arm(uint32_t caller) {
    return caller==0x0812b4f5?1:caller==0x08571016?2:0;
}
static unsigned balance_import_arm(uint32_t caller) {
    return caller==0x0812b51c?1:caller==0x0857102b?2:3;
}
static int balance_read(uintptr_t address,void *out,size_t length,struct balance_event *e) {
    if(read_exact(address,out,length))return 1;
    e->issues|=1;return 0;
}
static int balance_name(uint32_t address,char *name) {
    for(unsigned i=0;i<BAL_NAME_CAP;i++) {
        if(!read_exact((uintptr_t)address+i,&name[i],1))return 0;
        if(!name[i])return 1;
    }
    return 0;
}
static void balance_string(FILE *f,const char *s) {
    fputc('"',f);
    for(unsigned i=0;i<BAL_NAME_CAP&&s[i];i++) {
        unsigned char c=(unsigned char)s[i];
        if(c=='"'||c=='\\'){fputc('\\',f);fputc(c,f);}
        else if(c<32||c>=127)fprintf(f,"\\u%04x",c);
        else fputc(c,f);
    }
    fputc('"',f);
}
static void balance_event_json(FILE *f,const struct balance_event *e) {
    fprintf(f,"{\"event\":\"balance_source\",\"serial\":%lu,\"site\":\"%s\",\"instruction\":%u,\"source_owner\":%u,\"caller\":%u,\"owner_ebp\":%u,\"importer_ebp\":%u,\"source_arm\":%u,\"load_id\":%lu,\"lifetime_id\":%lu,\"presented_frame_at_hook\":%lu,\"interval_frame\":%lu,\"presented_frame_authority\":false,\"issues\":%u,\"filename_available\":%s,\"filename\":",
        e->serial,balance_site_names[e->site],(unsigned)balance_addresses[e->site],
        e->arm==1?0x0812b3e6u:e->arm==2?0x08570fc2u:0u,e->caller,e->owner_ebp,
        e->importer_ebp,e->arm,e->load_id,e->lifetime_id,e->presented_frame,e->frame,
        e->issues,balance_bool(e->name_available));
    if(e->name_available)balance_string(f,e->name);else fputs("null",f);
    fprintf(f,",\"filename_lifetime_join\":%s,\"file_object\":%u,\"object_words_available\":%s,\"object_words\":[%u,%u],\"destination\":%u,\"result_word\":%u,\"read_method_available\":%s,\"read_method\":%u,\"length_available\":%s,\"length_word\":%u,\"read_destination\":%u,\"requested_length\":%u,\"coefficients_available\":%s,\"coefficient_base\":%u,\"coefficient_words\":[",
        balance_bool(e->filename_lifetime_join),e->object,balance_bool(e->object_available),
        e->object_words[0],e->object_words[1],e->destination,e->result,
        balance_bool(e->read_method_available),e->read_method,balance_bool(e->length_available),
        e->length_word,e->read_destination,e->requested_length,
        balance_bool(e->coefficients_available),0x08b8a610u);
    for(unsigned i=0;i<8;i++)fprintf(f,"%s%u",i?",":"",e->coefficients[i]);
    fputs("],\"source_gate_qualified\":false,\"native_route_qualified\":false}\n",f);
}
static void balance_drain(void) {
    if(!balance_log||!balance_storage)return;
    for(unsigned i=0;i<balance_count;i++) {
        balance_event_json(balance_log,&balance_storage->events[i]);
        balance_logged++;
    }
    balance_count=0;
    if(fflush(balance_log)||ferror(balance_log)){balance_write_error=1;balance_disabled=1;}
}
static void balance_snapshot(struct balance_event *e) {
    if(e->object) {
        e->object_available=balance_read(e->object,e->object_words,8,e);
        if(e->object_available)
            e->read_method_available=balance_read((uintptr_t)e->object_words[0]+8,&e->read_method,4,e);
    }
    e->coefficients_available=balance_read(0x08b8a610,e->coefficients,sizeof(e->coefficients),e);
}
static struct balance_lifetime *balance_life(uint32_t object) {
    for(unsigned i=0;i<BAL_LIFE_CAP;i++)
        if(balance_storage->lives[i].id&&balance_storage->lives[i].object==object)
            return &balance_storage->lives[i];
    return NULL;
}
static void balance_copy_life(struct balance_event *e,const struct balance_lifetime *l) {
    if(!l||!l->id)return;
    e->lifetime_id=l->id;e->name_available=l->name_available;
    if(l->name_available)memcpy(e->name,l->name,sizeof(e->name));
}
/* PUSHAD layout: edi,esi,ebp,saved-esp,ebx,edx,ecx,eax,eflags.
 * Entry original ESP = saved-esp+4. Return points retain the callee EBP. */
__attribute__((used,noinline)) static void balance_hook_event(unsigned site,const uint32_t *r) {
    int saved_errno=errno;
    if(!balance_installed||balance_disabled)goto out;
    if((pid_t)syscall(SYS_gettid)!=balance_thread) {
        __atomic_fetch_add(&balance_foreign_threads,1,__ATOMIC_RELAXED);
        __atomic_fetch_add(&balance_refusals,1,__ATOMIC_RELAXED);goto out;
    }
    struct balance_event e;memset(&e,0,sizeof(e));e.site=site;
    uint32_t args[5]={0},ebp=r[2];
    int entry=site==0||site==2||site==3;
    if(!balance_read(entry?(uintptr_t)r[3]+4:(uintptr_t)ebp+4,args,
                     site==0?sizeof(args):site==2?8:site==3?12:4,&e)) {balance_refusals++;balance_disabled=1;goto out;}
    e.caller=args[0];e.result=site==1?r[5]:r[7]; /* EDX -> EAX replay at open return */
    e.presented_frame=balance_presented_frame;
    /* Frame zero is explicitly pre-presentation; later events only name the
     * prospective interval, never an already presented exact frame. */
    e.frame=balance_presented_frame?balance_presented_frame+1:0;
    if(site<=1) {
        e.arm=balance_open_arm(e.caller);
        if(!e.arm) {
            /* A non-source reopening still ends a tracked lifetime, including
             * address/handle reuse. Its filename is never adopted. */
            struct balance_lifetime *old=site==0?balance_life(args[1]):NULL;
            if(!old)goto out;
            e.object=old->object;e.owner_ebp=old->owner_ebp;
            balance_copy_life(&e,old);memset(old,0,sizeof(*old));
            e.issues|=8;goto record;
        }
        if(site==0) {
            if(balance_open_depth==BAL_DEPTH_CAP){e.issues|=2;balance_disabled=1;goto record;}
            struct balance_pending *p=&balance_storage->opens[balance_open_depth++];
            memset(p,0,sizeof(*p));p->id=balance_serial+1;p->caller=e.caller;
            p->owner_ebp=ebp;p->object=args[1];p->arm=e.arm;
            p->life.id=p->id;p->life.object=p->object;p->life.owner_ebp=ebp;
            p->life.open_caller=e.caller;p->life.import_caller=e.arm==1?0x0812b51c:0x0857102b;
            p->life.arm=e.arm;p->life.name_available=balance_name(args[2],p->life.name);
            if(!p->life.name_available)e.issues|=1;
            e.object=p->object;e.owner_ebp=ebp;balance_copy_life(&e,&p->life);
            /* No assumed initialization: record what the caller actually set. */
            p->life.initialized=read_exact(p->object,e.object_words,8)&&e.object_words[0]==0x08728c08&&!e.object_words[1];
            if(!p->life.initialized)e.issues|=4;
            struct balance_lifetime *old=balance_life(p->object);if(old)memset(old,0,sizeof(*old));
        } else {
            if(!balance_open_depth){e.issues|=8;balance_disabled=1;goto record;}
            struct balance_pending *p=&balance_storage->opens[--balance_open_depth];
            uint32_t owner=0;
            if(!balance_read(ebp,&owner,4,&e)||p->caller!=e.caller||owner!=p->owner_ebp){e.issues|=8;balance_disabled=1;}
            e.object=p->object;e.owner_ebp=p->owner_ebp;balance_copy_life(&e,&p->life);
            balance_snapshot(&e);
            if(!p->life.initialized)e.issues|=4;
            if(!p->life.name_available)e.issues|=1;
            if(!e.issues&&(e.result&255)==1&&e.object_available&&
               e.object_words[0]==0x08728c08&&e.object_words[1]) {
                unsigned i=0;while(i<BAL_LIFE_CAP&&balance_storage->lives[i].id)i++;
                if(i==BAL_LIFE_CAP){e.issues|=2;balance_disabled=1;}
                else {p->life.handle=e.object_words[1];balance_storage->lives[i]=p->life;e.filename_lifetime_join=1;}
            }
        }
    } else if(site==2) {
        struct balance_lifetime *l=balance_life(args[1]);if(!l)goto out;
        e.arm=l->arm;e.object=l->object;e.owner_ebp=l->owner_ebp;
        balance_copy_life(&e,l);balance_snapshot(&e);
        e.filename_lifetime_join=e.object_available&&e.object_words[0]==0x08728c08&&e.object_words[1]==l->handle;
        if(!e.filename_lifetime_join)e.issues|=8;
        memset(l,0,sizeof(*l)); /* lifetime invalidated before source close */
    } else if(site==3) {
        e.arm=balance_import_arm(e.caller);e.owner_ebp=ebp;
        e.object=args[2];e.destination=args[1];
        if(balance_import_depth==BAL_DEPTH_CAP){e.issues|=2;balance_disabled=1;goto record;}
        struct balance_pending *p=&balance_storage->imports[balance_import_depth++];
        memset(p,0,sizeof(*p));p->id=balance_serial+1;p->caller=e.caller;
        p->owner_ebp=ebp;p->object=e.object;p->destination=e.destination;p->arm=e.arm;
        struct balance_lifetime *l=balance_life(e.object);
        if(l&&l->owner_ebp==ebp&&l->import_caller==e.caller&&l->arm==e.arm)p->life=*l;
        e.load_id=p->id;balance_copy_life(&e,&p->life);balance_snapshot(&e);
        e.filename_lifetime_join=p->life.id&&e.object_available&&e.object_words[0]==0x08728c08&&e.object_words[1]==p->life.handle;
        if(e.arm!=3&&!e.filename_lifetime_join)e.issues|=8;
        /* Network/other source arm is deliberately unqualified, not a filename. */
    } else {
        if(!balance_import_depth){e.issues|=8;balance_disabled=1;goto record;}
        struct balance_pending *p=&balance_storage->imports[balance_import_depth-1];
        uint32_t owner=0;
        if(!balance_read(ebp,&owner,4,&e)||p->caller!=e.caller||owner!=p->owner_ebp||
           (p->ebp&&p->ebp!=ebp)){e.issues|=8;balance_disabled=1;}
        p->ebp=ebp;e.importer_ebp=ebp;e.owner_ebp=p->owner_ebp;
        e.arm=p->arm;e.load_id=p->id;e.destination=p->destination;e.object=p->object;
        balance_copy_life(&e,&p->life);balance_snapshot(&e);
        struct balance_lifetime *l=balance_life(e.object);
        e.filename_lifetime_join=p->life.id&&l&&l->id==p->life.id&&
            e.object_available&&e.object_words[0]==0x08728c08&&e.object_words[1]==p->life.handle;
        if(e.arm!=3&&!e.filename_lifetime_join)e.issues|=8;
        if(site==4||site==5) {
            uint32_t read_args[3]={0};
            if(balance_read((uintptr_t)r[3]+4,read_args,sizeof(read_args),&e)) {
                e.read_destination=read_args[1];e.requested_length=read_args[2];
                if(read_args[0]!=e.object)e.issues|=8;
            }
            e.length_available=balance_read((uintptr_t)ebp-0x5c,&e.length_word,4,&e);
            if(site==4&&(e.requested_length!=4||e.read_destination!=ebp-0x5c))e.issues|=8;
            if(site==5&&(e.read_destination!=e.destination||!e.length_available||e.requested_length!=e.length_word))e.issues|=8;
        } else balance_import_depth--;
    }
record:
    if(site==0)balance_snapshot(&e);
    e.serial=++balance_serial;
    if(e.issues)balance_refusals++;
    if(balance_count==BAL_EVENT_CAP){balance_dropped++;balance_disabled=1;goto out;}
    balance_storage->events[balance_count++]=e;balance_records++;
    if(site==5)balance_storage->last_payload=e;
    /* Completed game-owned open/read/import returns bound startup pressure I/O. */
    if((site==1||site>=4)&&balance_count>=BAL_EVENT_CAP/2){balance_pressure_drains++;balance_drain();}
out:
    errno=saved_errno;
}
static void balance_context_json(FILE *f) {
    int saved_errno=errno;
    fprintf(f,"{\"schema\":1,\"requested\":%s,\"installed\":%s,\"disabled\":%s,\"source_gate_qualified\":false,\"native_route_qualified\":false,\"native_getter_calls\":false,\"additional_stream_reads\":false,\"forced_data_state\":false,\"records\":%lu,\"logged\":%lu,\"dropped\":%lu,\"refusals\":%lu,\"foreign_thread_refusals\":%lu,\"event_capacity\":%u,\"log_write_error\":%s}",
        balance_bool(balance_requested),balance_bool(balance_installed),balance_bool(balance_disabled),
        balance_records,balance_logged,balance_dropped,balance_refusals,balance_foreign_threads,
        BAL_EVENT_CAP,balance_bool(balance_write_error));
    errno=saved_errno;
}
__attribute__((visibility("default"))) void sacred_route_balance_frame(unsigned long frame) {
    int saved_errno=errno;
    if(balance_installed) {
        if((pid_t)syscall(SYS_gettid)!=balance_thread){balance_refusals++;balance_disabled=1;}
        else {
            if(!frame||frame!=balance_presented_frame+1){balance_refusals++;balance_disabled=1;}
            balance_presented_frame=frame;balance_drain();
        }
    }
    errno=saved_errno;
}
static void balance_capture_json(FILE *f,unsigned long frame) {
    int saved_errno=errno;
    fputs("{\"scope\":",f);balance_context_json(f);
    fprintf(f,",\"frame\":%lu,\"exactframe\":%s,\"last_payload_serial\":%lu,\"last_payload_load_id\":%lu,\"live_coefficient_words\":[",
        frame,balance_bool(balance_installed&&!balance_disabled&&frame&&frame==balance_presented_frame),
        balance_storage?balance_storage->last_payload.serial:0,
        balance_storage?balance_storage->last_payload.load_id:0);
    uint32_t words[8]={0};int available=balance_installed&&read_exact(0x08b8a610,words,sizeof(words));
    for(unsigned i=0;i<8;i++){if(i)fputc(',',f);if(available)fprintf(f,"%u",words[i]);else fputs("null",f);}
    fprintf(f,"],\"live_words_available\":%s,\"base_load_origin_qualified\":false}",balance_bool(available));
    errno=saved_errno;
}
#define BAL_HOOK(N,BYTES,RESUME) \
__attribute__((naked,used)) static void balance_hook_##N(void) { \
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); subl $8,%esp; pushl %eax; pushl $" #N "; call balance_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; " BYTES RESUME); \
}
BAL_HOOK(0,".byte 0x55,0x89,0xe5,0x57,0x56; ","pushl $0x083c5ca5; ret;")
BAL_HOOK(1,".byte 0x89,0xd0,0x8d,0x65,0xf4; ","pushl $0x083c5d60; ret;")
BAL_HOOK(2,".byte 0x55,0x89,0xe5,0x53,0x83,0xec,0x04; ","pushl $0x083c5d6d; ret;")
BAL_HOOK(3,".byte 0x55,0x89,0xe5,0x57,0x56; ","pushl $0x086607e1; ret;")
BAL_HOOK(4,".byte 0x83,0xc4,0x0c,0x8b,0x06; ","pushl $0x08660810; ret;")
BAL_HOOK(5,".byte 0x83,0xc4,0x0c,0x8b,0x16; ","pushl $0x08660822; ret;")
BAL_HOOK(6,".byte 0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3; ","")
#undef BAL_HOOK
struct balance_site {uintptr_t address;unsigned length;unsigned char signature[8];void *hook;};
static const struct balance_site balance_sites[]={
    {0x083c5ca0,5,{0x55,0x89,0xe5,0x57,0x56},balance_hook_0},
    {0x083c5d5b,5,{0x89,0xd0,0x8d,0x65,0xf4},balance_hook_1},
    {0x083c5d66,7,{0x55,0x89,0xe5,0x53,0x83,0xec,0x04},balance_hook_2},
    {0x086607dc,5,{0x55,0x89,0xe5,0x57,0x56},balance_hook_3},
    {0x0866080b,5,{0x83,0xc4,0x0c,0x8b,0x06},balance_hook_4},
    {0x0866081d,5,{0x83,0xc4,0x0c,0x8b,0x16},balance_hook_5},
    {0x08660c8c,8,{0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3},balance_hook_6}
};
#define BAL_SITE_COUNT (sizeof(balance_sites)/sizeof(balance_sites[0]))
struct balance_guard {uintptr_t address;unsigned length;unsigned char signature[46];};
static const struct balance_guard balance_guards[]={
    {0x0812b4f0,5,{0xe8,0xab,0xa7,0x29,0x00}},
    {0x0812b517,5,{0xe8,0xc0,0x52,0x53,0x00}},
    {0x08571011,5,{0xe8,0x8a,0x4c,0xe5,0xff}},
    {0x08571026,5,{0xe8,0xb1,0xf7,0x0e,0x00}},
    {0x08660808,3,{0xff,0x52,0x08}},
    {0x0866081a,3,{0xff,0x50,0x08}},
    {0x083c5d96,46,{0x55,0x89,0xe5,0x53,0x83,0xec,0x08,0x8b,0x5d,0x08,0x6a,0x01,0x6a,0x00,0xff,0x73,0x04,0xe8,0xd8,0x84,0x23,0x00,0x83,0xc4,0x10,0xff,0x73,0x04,0xff,0x75,0x10,0x6a,0x01,0xff,0x75,0x0c,0xe8,0xad,0x84,0x23,0x00,0x8b,0x5d,0xfc,0xc9,0xc3}}
};
static void balance_ledger(FILE *f,const char *event) {
    fprintf(f,"{\"event\":\"%s\",\"scope\":",event);balance_context_json(f);
    fprintf(f,",\"buffered_records\":%u,\"unfinished_open_calls\":%u,\"unfinished_import_calls\":%u,\"presented_frame\":%lu,\"pressure_drains\":%lu,\"counts_consistent\":%s}\n",
        balance_count,balance_open_depth,balance_import_depth,balance_presented_frame,balance_pressure_drains,
        balance_bool(balance_records==balance_logged+balance_count));
}
static void balance_install_refuse(const char *reason) {
    balance_disabled=1;balance_refusals++;
    fprintf(stderr,"[balance-trace] REFUSED: %s\n",reason);
    if(balance_log){fprintf(balance_log,"{\"event\":\"installation_refused\",\"reason\":\"%s\"}\n",reason);balance_ledger(balance_log,"trace_end");fclose(balance_log);balance_log=NULL;}
    _exit(2);
}
__attribute__((constructor)) static void install_balance_trace(void) {
    int saved_errno=errno;
    const char *enabled=getenv("SACRED_ROUTE_GAMEPLAY_TRACE");
    balance_requested=enabled&&!strcmp(enabled,"1");if(!balance_requested){errno=saved_errno;return;}
    const char *dir=getenv("SACRED_ROUTE_DIR");if(!dir||!*dir)balance_install_refuse("owned route directory required");
    long page=sysconf(_SC_PAGESIZE);if(page<=0||(page&(page-1)))balance_install_refuse("invalid page size");
    uintptr_t pages[BAL_SITE_COUNT];unsigned page_count=0;unsigned char bytes[46];
    for(unsigned i=0;i<sizeof(balance_guards)/sizeof(balance_guards[0]);i++) {
        const struct balance_guard *g=&balance_guards[i];
        if(!read_exact(g->address,bytes,g->length)||memcmp(bytes,g->signature,g->length))balance_install_refuse("source caller/read output binding mismatch");
    }
    for(unsigned i=0;i<BAL_SITE_COUNT;i++) {
        const struct balance_site *s=&balance_sites[i];
        if(!read_exact(s->address,bytes,s->length)||memcmp(bytes,s->signature,s->length))balance_install_refuse("source instruction signature mismatch");
        uintptr_t start=s->address&~((uintptr_t)page-1);
        if(((s->address+s->length-1)&~((uintptr_t)page-1))!=start)balance_install_refuse("source hook spans pages");
        unsigned j=0;while(j<page_count&&pages[j]!=start)j++;if(j==page_count)pages[page_count++]=start;
    }
    uint32_t method=0;
    if(!read_exact(0x08728c10,&method,4)||method!=0x083c5d96)balance_install_refuse("original file vtable read binding mismatch");
    balance_storage=mmap(NULL,sizeof(*balance_storage),PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
    if(balance_storage==MAP_FAILED){balance_storage=NULL;balance_install_refuse("bounded storage mapping");}
    char path[PATH_MAX];int n=snprintf(path,sizeof(path),"%s/balance-trace.jsonl",dir);
    if(n<0||(size_t)n>=sizeof(path))balance_install_refuse("log path overflow");
    balance_log=fopen(path,"wx");if(!balance_log)balance_install_refuse("exclusive trace log required");
    if(setvbuf(balance_log,balance_storage->log_buffer,_IOFBF,sizeof(balance_storage->log_buffer)))balance_install_refuse("bounded stream buffer");
    for(unsigned i=0;i<page_count;i++)if(mprotect((void*)pages[i],page,PROT_READ|PROT_WRITE))balance_install_refuse("temporary writable source page");
    for(unsigned i=0;i<BAL_SITE_COUNT;i++) {
        const struct balance_site *s=&balance_sites[i];unsigned char jump[5];
        correction_jump(s->address,s->hook,jump);memcpy((void*)s->address,jump,5);
        if(s->length>5)memset((void*)(s->address+5),0x90,s->length-5);
    }
    for(unsigned i=0;i<page_count;i++) {
        __builtin___clear_cache((char*)pages[i],(char*)(pages[i]+page));
        if(mprotect((void*)pages[i],page,PROT_READ|PROT_EXEC))balance_install_refuse("restore executable source page");
    }
    balance_thread=(pid_t)syscall(SYS_gettid);balance_installed=1;
    balance_ledger(balance_log,"trace_installed");balance_drain();errno=saved_errno;
}
__attribute__((destructor)) static void balance_trace_end(void) {
    int saved_errno=errno;
    if(!balance_log){errno=saved_errno;return;}
    balance_installed=0;balance_drain();balance_ledger(balance_log,"trace_end");
    fclose(balance_log);balance_log=NULL;
    munmap(balance_storage,sizeof(*balance_storage));balance_storage=NULL;errno=saved_errno;
}
#undef BAL_EVENT_CAP
#undef BAL_DEPTH_CAP
#undef BAL_LIFE_CAP
#undef BAL_NAME_CAP
#undef BAL_SITE_COUNT
