/* Private RE3 B-BOOTSTRAP observation; include after native_route's read_exact.
 * Parent must enforce target-identity.json live-lgp SHA256 before launch.
 * No resolver/provider/getter call is made here. Startup source_frame is always 0.
 * APIs: bootstrap_context_json, bootstrap_capture_json,
 * bootstrap_trace_init (idempotent constructor), bootstrap_trace_shutdown.
 * Patching requires a single-threaded, quiescent lifecycle boundary. Parent may
 * call shutdown after game workers join; destructor is the final safety net.
 */
#ifndef SACRED_RE3_BOOTSTRAP_TRACE_INCLUDED
#define SACRED_RE3_BOOTSTRAP_TRACE_INCLUDED
#include <errno.h>
#include <dirent.h>
#include <sys/mman.h>
#if !defined(__i386__)
#error RE3 bootstrap observation requires the original i386 process
#endif

struct bootstrap_invocation {
    unsigned long invocation_id;
    uint32_t tid,entry_esp,entry_eax,entry_edx,stack_glu,caller_pc;
    uint32_t return_eax,epilogue_pc,outputs_words[7],resolver_slots[3];
    int entry_read,outputs_read,context_read,frame_match,caller_match;
};
static FILE *bootstrap_log;
static int bootstrap_requested,bootstrap_initialized,bootstrap_installed;
static int bootstrap_shutdown_restored,bootstrap_lock_word;
static unsigned long bootstrap_entries,bootstrap_results,bootstrap_refusals;
static unsigned long bootstrap_active,bootstrap_completed;
static struct bootstrap_invocation bootstrap_last;
static __thread struct bootstrap_invocation bootstrap_stack[16];
static __thread unsigned bootstrap_depth,bootstrap_overflow;
static const uintptr_t bootstrap_sites[2]={0x08624508,0x086250e6};
static const unsigned char bootstrap_original[2][6]={
    {0x55,0x89,0xe5,0x57,0x56,0x53},{0x8d,0x65,0xf4,0x5b,0x5e,0}
};
static const size_t bootstrap_lengths[2]={6,5};
static unsigned char bootstrap_patches[2][6];
static uintptr_t bootstrap_pages[2];
static size_t bootstrap_page_size;
static void bootstrap_lock(void) {
    while(__sync_lock_test_and_set(&bootstrap_lock_word,1))__asm__ volatile("pause");
}
static void bootstrap_unlock(void) {__sync_lock_release(&bootstrap_lock_word);}
static const char *bootstrap_bool(int value) {return value?"true":"false";}
static void bootstrap_prefix(FILE *f,const char *event) {
    fprintf(f,"{\"schema\":1,\"event\":\"%s\",\"source_frame\":0,\"current_frame_authority\":false,"
        "\"native_getter_calls\":false,\"extra_SDK_queries\":false,\"game_state_writes\":false,"
        "\"original_file_mutated\":false,\"source_gate_qualified\":false,\"native_route_qualified\":false,\"R0\":false",event);
}
static void bootstrap_bad(const char *reason) {
    ++bootstrap_refusals;
    if(bootstrap_log) {
        bootstrap_prefix(bootstrap_log,"trace_refused");
        fprintf(bootstrap_log,",\"reason\":\"%s\",\"entries\":%lu,\"results\":%lu,\"unfinished\":%lu}\n",
            reason,bootstrap_entries,bootstrap_results,bootstrap_active);
        fflush(bootstrap_log);
    }
    fprintf(stderr,"[bootstrap-trace] REFUSED: %s\n",reason);
}
static void bootstrap_fatal(const char *reason) {bootstrap_bad(reason);_exit(2);}
static int bootstrap_single_thread(void) {
    DIR *dir=opendir("/proc/self/task");
    if(!dir)return 0;
    unsigned count=0;struct dirent *entry;
    while((entry=readdir(dir)))if(entry->d_name[0]!='.')++count;
    closedir(dir);return count==1;
}
static int bootstrap_rx_page(uintptr_t address) {
    FILE *f=fopen("/proc/self/maps","r");if(!f)return 0;
    char line[1024],permissions[5];unsigned long begin,end;int found=0;
    while(fgets(line,sizeof(line),f))
        if(sscanf(line,"%lx-%lx %4s",&begin,&end,permissions)==3 &&
           begin<=address && address+bootstrap_page_size<=end) {
            found=!strcmp(permissions,"r-xp");break;
        }
    fclose(f);return found;
}
static void bootstrap_invocation_json(FILE *f,const struct bootstrap_invocation *v,int result) {
    fprintf(f,"\"invocation_id\":%lu,\"tid\":%u,\"entry_esp\":%u,\"entry_eax\":%u,\"entry_edx\":%u,"
        "\"stack_glu\":%u,\"caller_pc\":%u,\"resolver_path\":\"%s\",\"entry_read\":%s,\"caller_match\":%s",
        v->invocation_id,v->tid,v->entry_esp,v->entry_eax,v->entry_edx,v->stack_glu,v->caller_pc,
        v->entry_eax?"SDL_GL_GetProcAddress":"dlsym",bootstrap_bool(v->entry_read),bootstrap_bool(v->caller_match));
    if(!result)return;
    fprintf(f,",\"return_eax\":%u,\"epilogue_pc\":%u,\"frame_match\":%s,\"outputs_read\":%s,\"context_read\":%s,\"outputs_words\":",
        v->return_eax,v->epilogue_pc,bootstrap_bool(v->frame_match),bootstrap_bool(v->outputs_read),bootstrap_bool(v->context_read));
    if(v->outputs_read) {
        fputc('[',f);for(unsigned i=0;i<7;i++)fprintf(f,"%s%u",i?",":"",v->outputs_words[i]);fputc(']',f);
    } else fputs("null",f);
    fputs(",\"resolver_slots\":",f);
    if(v->context_read)fprintf(f,"[%u,%u,%u]",v->resolver_slots[0],v->resolver_slots[1],v->resolver_slots[2]);
    else fputs("null",f);
}
/* PUSHFD then PUSHAD: EDI ESI EBP oldESP EBX EDX ECX EAX flags.
 * oldESP includes the pushed flags, hence original entry ESP = r[3]+4.
 */
__attribute__((cdecl,noinline,used)) static void bootstrap_event(uint32_t kind,const uint32_t *r) {
    int saved_errno=errno;
    bootstrap_lock();
    if(!bootstrap_installed){bootstrap_unlock();errno=saved_errno;return;}
    if(kind==1) {
        unsigned long id=++bootstrap_entries;++bootstrap_active;
        if(bootstrap_depth==16) {
            ++bootstrap_overflow;bootstrap_bad("invocation nesting overflow");
            bootstrap_unlock();errno=saved_errno;return;
        }
        struct bootstrap_invocation *v=&bootstrap_stack[bootstrap_depth++];
        memset(v,0,sizeof(*v));v->invocation_id=id;v->tid=(uint32_t)syscall(SYS_gettid);
        v->entry_esp=r[3]+4;v->entry_eax=r[7];v->entry_edx=r[5];
        uint32_t stack[2];v->entry_read=read_exact(v->entry_esp,stack,sizeof(stack));
        if(v->entry_read){v->caller_pc=stack[0];v->stack_glu=stack[1];}
        v->caller_match=v->entry_read &&
            ((v->caller_pc==0x0862634e && v->entry_eax!=0 && v->entry_edx==0 && v->stack_glu==0) ||
             (v->caller_pc==0x0862645e && v->entry_eax==0));
        bootstrap_prefix(bootstrap_log,"bootstrap_entry");fputc(',',bootstrap_log);
        bootstrap_invocation_json(bootstrap_log,v,0);fputs("}\n",bootstrap_log);
        if(!v->entry_read)bootstrap_bad("entry stack unavailable");
        if(!v->caller_match)bootstrap_bad("unqualified normal-entry caller or resolver operands");
    } else {
        ++bootstrap_results;
        if(bootstrap_overflow) {
            --bootstrap_overflow;if(bootstrap_active)--bootstrap_active;
            bootstrap_bad("overflow invocation result unbound");
        } else if(!bootstrap_depth)bootstrap_bad("common epilogue without this-thread normal entry");
        else {
            struct bootstrap_invocation *v=&bootstrap_stack[--bootstrap_depth];
            uint32_t stack[2];
            v->return_eax=r[7];v->epilogue_pc=0x086250e6;
            v->frame_match=r[2]+4==v->entry_esp && read_exact((uintptr_t)r[2]+4,stack,sizeof(stack)) &&
                stack[0]==v->caller_pc && stack[1]==v->stack_glu;
            v->outputs_read=read_exact(0x0952fb60,v->outputs_words,sizeof(v->outputs_words));
            v->context_read=read_exact(0x09551db8,&v->resolver_slots[0],4) &&
                read_exact(0x0952fb84,&v->resolver_slots[1],8);
            if(bootstrap_active)--bootstrap_active;
            bootstrap_prefix(bootstrap_log,"bootstrap_result");fputc(',',bootstrap_log);
            bootstrap_invocation_json(bootstrap_log,v,1);fputs("}\n",bootstrap_log);
            if(!v->frame_match)bootstrap_bad("entry and common-epilogue stack join differs");
            if(!v->outputs_read || !v->context_read)bootstrap_bad("capability outputs or resolver globals unreadable");
            bootstrap_last=*v;++bootstrap_completed;
        }
    }
    fflush(bootstrap_log);bootstrap_unlock();errno=saved_errno;
}
/* Save before altering flags/DF; isolate observer FP environment too. The C call
 * is 16-byte aligned. No game return address is replaced. Displaced code runs
 * exactly once; continuation50EB is outside the5-byte patch, never its interior.
 */
#define BOOTSTRAP_SAVE(kind) \
    "pushfl; pushal; movl %esp,%eax; subl $528,%esp; andl $-16,%esp;" \
    "movl %eax,512(%esp); fxsave (%esp); fninit; movl $0x1f80,516(%esp); ldmxcsr 516(%esp); cld;" \
    "subl $8,%esp; pushl %eax; pushl $" #kind "; call bootstrap_event; addl $16,%esp;" \
    "fxrstor (%esp); movl 512(%esp),%esp; popal; popfl;"
/* File-scope assembly prevents -fPIC from inserting a compiler PIC thunk before
 * PUSHFD/PUSHAD in a C naked function. These hidden labels are never interposed. */
void bootstrap_entry_hook(void) __attribute__((visibility("hidden")));
void bootstrap_result_hook(void) __attribute__((visibility("hidden")));
__asm__(".text\n.p2align 4\n.globl bootstrap_entry_hook\n.hidden bootstrap_entry_hook\n"
    ".type bootstrap_entry_hook,@function\nbootstrap_entry_hook:\n"
    BOOTSTRAP_SAVE(1)
    "pushl %ebp; movl %esp,%ebp; pushl %edi; pushl %esi; pushl %ebx; pushl $0x0862450e; ret;\n"
    ".size bootstrap_entry_hook,.-bootstrap_entry_hook\n"
    ".p2align 4\n.globl bootstrap_result_hook\n.hidden bootstrap_result_hook\n"
    ".type bootstrap_result_hook,@function\nbootstrap_result_hook:\n"
    BOOTSTRAP_SAVE(2)
    "leal -12(%ebp),%esp; popl %ebx; popl %esi; pushl $0x086250eb; ret;\n"
    ".size bootstrap_result_hook,.-bootstrap_result_hook\n");
#undef BOOTSTRAP_SAVE
static int bootstrap_signature(uintptr_t address,const unsigned char *bytes,size_t size) {
    unsigned char actual[32];return size<=sizeof(actual) && read_exact(address,actual,size) && !memcmp(actual,bytes,size);
}
__attribute__((constructor)) static void bootstrap_trace_init(void) {
    int saved_errno=errno;
    if(bootstrap_initialized){errno=saved_errno;return;}bootstrap_initialized=1;
    const char *enabled=getenv("SACRED_ROUTE_BOOTSTRAP_TRACE");
    bootstrap_requested=enabled && !strcmp(enabled,"1");
    if(!bootstrap_requested){errno=saved_errno;return;}
    const char *dir=getenv("SACRED_ROUTE_DIR");
    if(!dir || !*dir)bootstrap_fatal("owned route directory required");
    char path[PATH_MAX];int n=snprintf(path,sizeof(path),"%s/bootstrap-trace.jsonl",dir);
    if(n<0 || (size_t)n>=sizeof(path))bootstrap_fatal("trace path overflow");
    bootstrap_log=fopen(path,"wx");if(!bootstrap_log)bootstrap_fatal("exclusive trace log required");
    if(!bootstrap_single_thread())bootstrap_fatal("installation requires single-threaded startup");
    long page=sysconf(_SC_PAGESIZE);
    if(page<=0 || (page&(page-1)))bootstrap_fatal("page size unavailable");
    bootstrap_page_size=(size_t)page;
    static const unsigned char gap[]={0x90,0x90,0x90,0x90,0x90,0x90};
    static const unsigned char sdl[]={0x31,0xd2,0x6a,0x00,0xb0,0x01,0xe8,0xba,0xe1,0xff,0xff};
    static const unsigned char dl[]={0x89,0xc2,0x31,0xc0,0xe8,0xaa,0xe0,0xff,0xff};
    static const unsigned char tail[]={0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0xc9,0xc3};
    if(!bootstrap_signature(0x086250e0,gap,sizeof(gap)) ||
       !bootstrap_signature(0x08626343,sdl,sizeof(sdl)) ||
       !bootstrap_signature(0x08626455,dl,sizeof(dl)) ||
       !bootstrap_signature(0x086250e6,tail,sizeof(tail)))bootstrap_fatal("selected caller or epilogue guard differs");
    void *hooks[2]={(void*)bootstrap_entry_hook,(void*)bootstrap_result_hook};
    for(unsigned i=0;i<2;i++) {
        if(!bootstrap_signature(bootstrap_sites[i],bootstrap_original[i],bootstrap_lengths[i]))
            bootstrap_fatal("original observation bytes differ");
        bootstrap_pages[i]=bootstrap_sites[i]&~((uintptr_t)page-1);
        if(((bootstrap_sites[i]+bootstrap_lengths[i]-1)&~((uintptr_t)page-1))!=bootstrap_pages[i] ||
           !bootstrap_rx_page(bootstrap_pages[i]))bootstrap_fatal("observation page is not original RX span");
        memset(bootstrap_patches[i],0x90,sizeof(bootstrap_patches[i]));bootstrap_patches[i][0]=0xe9;
        uint32_t delta=(uint32_t)(uintptr_t)hooks[i]-(uint32_t)(bootstrap_sites[i]+5);
        memcpy(bootstrap_patches[i]+1,&delta,4);
    }
    /* Validate every site before the first mutation; constructor is single-threaded. */
    for(unsigned i=0;i<2;i++) {
        if(mprotect((void*)bootstrap_pages[i],bootstrap_page_size,PROT_READ|PROT_WRITE))
            bootstrap_fatal("source page write protection refused");
        memcpy((void*)bootstrap_sites[i],bootstrap_patches[i],bootstrap_lengths[i]);
        __builtin___clear_cache((char*)bootstrap_sites[i],(char*)(bootstrap_sites[i]+bootstrap_lengths[i]));
        if(mprotect((void*)bootstrap_pages[i],bootstrap_page_size,PROT_READ|PROT_EXEC))
            bootstrap_fatal("source page executable restoration failed");
    }
    bootstrap_installed=1;bootstrap_prefix(bootstrap_log,"trace_installed");
    fprintf(bootstrap_log,",\"sites\":[%u,%u],\"lengths\":[6,5],\"continuations\":[%u,%u],"
        "\"forced_data_state\":false,"
        "\"startup_lifecycle_only\":true,\"output_base\":%u,\"output_words\":7}\n",
        (unsigned)bootstrap_sites[0],(unsigned)bootstrap_sites[1],0x0862450e,0x086250eb,0x0952fb60);
    fflush(bootstrap_log);errno=saved_errno;
}
static void bootstrap_context_json(FILE *f) {
    int saved_errno=errno;bootstrap_lock();
    fprintf(f,"{\"schema\":1,\"requested\":%s,\"installed\":%s,\"source_frame\":0,\"current_frame_authority\":false,"
        "\"startup_lifecycle_only\":true,\"entries\":%lu,\"results\":%lu,\"refusals\":%lu,\"unfinished\":%lu,"
        "\"shutdown_restored\":%s,\"extra_SDK_queries\":false,\"forced_data_state\":false,\"original_file_mutated\":false,"
        "\"native_getter_calls\":false,\"game_state_writes\":false,\"source_gate_qualified\":false,\"native_route_qualified\":false,\"R0\":false}",
        bootstrap_bool(bootstrap_requested),bootstrap_bool(bootstrap_installed),bootstrap_entries,bootstrap_results,
        bootstrap_refusals,bootstrap_active,bootstrap_bool(bootstrap_shutdown_restored));
    bootstrap_unlock();errno=saved_errno;
}
static void bootstrap_capture_json(FILE *f,unsigned long current_frame) {
    int saved_errno=errno;bootstrap_lock();
    fprintf(f,"{\"schema\":1,\"capture_frame\":%lu,\"source_frame\":0,\"current_frame_authority\":false,"
        "\"startup_lifecycle_only\":true,\"native_getter_calls\":false,\"extra_SDK_queries\":false,\"game_state_writes\":false,"
        "\"original_file_mutated\":false,\"source_gate_qualified\":false,\"native_route_qualified\":false,\"R0\":false,"
        "\"completed\":%lu,\"invocation\":",current_frame,bootstrap_completed);
    if(bootstrap_completed){fputc('{',f);bootstrap_invocation_json(f,&bootstrap_last,1);fputc('}',f);}
    else fputs("null",f);
    fputc('}',f);bootstrap_unlock();errno=saved_errno;
}
__attribute__((destructor)) static void bootstrap_trace_shutdown(void) {
    int saved_errno=errno;bootstrap_lock();
    if(!bootstrap_log){bootstrap_unlock();errno=saved_errno;return;}
    if(bootstrap_installed) {
        if(bootstrap_active || !bootstrap_single_thread())bootstrap_fatal("shutdown requires quiescent joined game threads");
        for(unsigned i=0;i<2;i++)if(!bootstrap_signature(bootstrap_sites[i],bootstrap_patches[i],bootstrap_lengths[i]))
            bootstrap_fatal("shutdown patch ownership conflict; foreign bytes left untouched");
        for(unsigned i=0;i<2;i++) {
            if(mprotect((void*)bootstrap_pages[i],bootstrap_page_size,PROT_READ|PROT_WRITE))
                bootstrap_fatal("shutdown writable page refused");
            memcpy((void*)bootstrap_sites[i],bootstrap_original[i],bootstrap_lengths[i]);
            __builtin___clear_cache((char*)bootstrap_sites[i],(char*)(bootstrap_sites[i]+bootstrap_lengths[i]));
            if(mprotect((void*)bootstrap_pages[i],bootstrap_page_size,PROT_READ|PROT_EXEC))
                bootstrap_fatal("shutdown executable page restoration failed");
        }
        bootstrap_installed=0;bootstrap_shutdown_restored=1;
    }
    bootstrap_prefix(bootstrap_log,"trace_end");
    fprintf(bootstrap_log,",\"entries\":%lu,\"results\":%lu,\"completed\":%lu,\"refusals\":%lu,"
        "\"unfinished\":%lu,\"shutdown_restored\":%s}\n",bootstrap_entries,bootstrap_results,
        bootstrap_completed,bootstrap_refusals,bootstrap_active,bootstrap_bool(bootstrap_shutdown_restored));
    fclose(bootstrap_log);bootstrap_log=NULL;bootstrap_unlock();errno=saved_errno;
}
#endif
