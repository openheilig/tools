/* Include-only, opt-in game-owned call observation. No SDK query or state feed. */
#include <errno.h>
static FILE *talk_log;
static int talk_requested,talk_installed;
static unsigned long talk_records,talk_refusals;
static __thread uint32_t talk_cleanup[16];
static __thread unsigned talk_cleanup_depth;
static void talk_refuse(const char *reason) {
    fprintf(stderr,"[talk-trace] REFUSED: %s\n",reason);_exit(2);
}
static void talk_bad(const char *reason) {
    talk_refusals++;
    fprintf(talk_log,"{\"event\":\"trace_refused\",\"reason\":\"%s\"}\n",reason);
}
#ifdef OPENHEILIG_OUTLAW_OBSERVER
#include "native_outlaw.h"
#endif
/* PUSHAD order: EDI,ESI,EBP,oldESP,EBX,EDX,ECX,EAX; PUSHFD precedes it. */
__attribute__((cdecl,noinline,used)) static void talk_event(uint32_t kind,const uint32_t *r) {
    int saved_errno=errno;
    if(!talk_installed){errno=saved_errno;return;}
    uint32_t actor=0,caller=0,clock[2]={0},duration=0;
    int clock_valid=0;
    if(kind==1) {
        actor=r[4];
        if(!read_exact((uintptr_t)r[2]+4,&caller,4))talk_bad("request caller unavailable");
    }
    else if(kind==2||kind==3) {
        if(!read_exact((uintptr_t)r[2]+8,&actor,4)||!read_exact((uintptr_t)r[2]+4,&caller,4)) {
            talk_bad("promotion frame unavailable");errno=saved_errno;return;
        }
        /* Actual source caller just wrote this global, then tested its deadline. */
        if(caller==0x82d9668||caller==0x82d969c)
            clock_valid=read_exact(0x8bb4560,clock,8);
    } else actor=r[0];
    if(kind==5) {
        if(!talk_cleanup_depth||talk_cleanup[talk_cleanup_depth-1]!=actor){errno=saved_errno;return;}
        talk_cleanup_depth--;
    }
    unsigned char raw[1236];
    if(!read_exact(actor,raw,sizeof(raw))) {talk_bad("actor span unavailable");errno=saved_errno;return;}
#ifdef OPENHEILIG_OUTLAW_OBSERVER
    if(kind==2||kind==3)outlaw_observe(kind,actor,caller,raw);
#endif
    if(u32(raw,16)!=1&&u32(raw,16)!=679){errno=saved_errno;return;}
    if((kind==2||kind==3)&&(caller==0x82d9668||caller==0x82d969c)&&!clock_valid)
        talk_bad("authoritative promotion clock unavailable");
    if(kind==4) {
        if(talk_cleanup_depth==16){talk_bad("cleanup nesting overflow");errno=saved_errno;return;}
        talk_cleanup[talk_cleanup_depth++]=actor;
    }
    if(kind==1) {
        clock_valid=read_exact((uintptr_t)r[2]-96,clock,8)&&read_exact((uintptr_t)r[2]-108,&duration,4);
        if(!clock_valid)talk_bad("request clock output unavailable");
    }
    const char *event=kind==1?"request_clock":kind==2?"promotion_before":kind==3?"promotion_after":kind==4?"cleanup_logical":"cleanup_return";
    fprintf(talk_log,"{\"event\":\"%s\",\"serial\":%lu,\"actor_address\":%u,\"ref\":%u,\"type\":%u,\"caller_pc\":%u,"
        "\"state\":[%u,%u,%u,%u],\"motion\":%u,\"active\":[%u,%u,%u],\"pending\":[%u,%u,%u],\"pending_selector\":%u,"
        "\"deadline_words\":[%u,%u],\"flags176\":%u,\"flags512\":%u,\"task340\":[",
        event,++talk_records,actor,u32(raw,12),u32(raw,16),caller,
        u16(raw,252),u16(raw,254),u16(raw,336),u16(raw,338),u32(raw,100),
        u32(raw,72),u32(raw,76),u32(raw,80),u32(raw,565),u32(raw,569),u32(raw,573),u32(raw,577),
        u32(raw,557),u32(raw,561),u32(raw,176),u32(raw,512));
    for(unsigned i=0;i<8;i++)fprintf(talk_log,"%s%u",i?",":"",u32(raw,340+i*4));
    fprintf(talk_log,"],\"clock_authoritative\":%s,\"clock_words\":",clock_valid?"true":"false");
    if(clock_valid)fprintf(talk_log,"[%u,%u]",clock[0],clock[1]);else fputs("null",talk_log);
    if(kind==1)fprintf(talk_log,",\"duration_bits\":%u,\"requested_selector\":%u",duration,r[1]);
    if(kind==4||kind==5) {
        /* Selected S6 continuation8268634 resolves the peer as cObject3D,
         * then refuses a signed-negative dependency index at148. Capture
         * those operands without calling the lookup/cast/handler ourselves.
         */
        uint32_t selected_slot=0,manager=0,peer_address=0;
        unsigned char peer_raw[152];struct vector peers;
        int slot_read=read_exact(0x08bb3020,&selected_slot,4);
        int peer_read=read_exact(0x08b89240,&manager,4)&&manager&&
            vector_at(manager+4,&peers,4,65536)&&
            actor_at(&peers,u32(raw,340),&peer_address,peer_raw,sizeof(peer_raw));
        fputs(",\"selected_slot8bb3020\":",talk_log);
        if(slot_read)fprintf(talk_log,"%u",selected_slot);else fputs("null",talk_log);
        fputs(",\"peer_cleanup_operand\":",talk_log);
        if(peer_read)fprintf(talk_log,"{\"address\":%u,\"ref\":%u,\"type\":%u,\"dependency148\":%u}",
            peer_address,u32(peer_raw,12),u32(peer_raw,16),u16(peer_raw,148));
        else fputs("null",talk_log);
    }
    fputs("}\n",talk_log);fflush(talk_log);errno=saved_errno;
}
/* Preserve every GPR, flags, x87/SSE state, and the original stack before replay. */
#define TALK_SAVE(kind) \
    "pushfl; pushal; movl %esp,%eax; subl $528,%esp; andl $-16,%esp;" \
    "movl %eax,512(%esp); fxsave (%esp); pushl %eax; pushl $" #kind ";" \
    "call talk_event; addl $8,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl;"
__attribute__((naked,used)) static void talk_clock_hook(void) {
    __asm__ volatile(TALK_SAVE(1) "flds -108(%ebp); faddl -96(%ebp); pushl $0x82d8314; ret;");
}
__attribute__((naked,used)) static void talk_promote_before_hook(void) {
    __asm__ volatile(TALK_SAVE(2) "movl 8(%ebp),%ebx; fldz; pushl $0x82d8122; ret;");
}
__attribute__((naked,used)) static void talk_promote_after_hook(void) {
    __asm__ volatile(TALK_SAVE(3) "movl -4(%ebp),%ebx; leave; ret;");
}
__attribute__((naked,used)) static void talk_cleanup_hook(void) {
    __asm__ volatile(TALK_SAVE(4) "andl $0xffffff6f,512(%edi); pushl $0x82f220f; ret;");
}
__attribute__((naked,used)) static void talk_return_hook(void) {
    __asm__ volatile(TALK_SAVE(5) "leal -12(%ebp),%esp; popl %ebx; popl %esi; pushl $0x82f2aa6; ret;");
}
#undef TALK_SAVE
static const uintptr_t talk_sites[5]={0x82d830e,0x82d811d,0x82d81d8,0x82f2205,0x82f2aa1};
static const unsigned char talk_signatures[5][10]={
    {0xd9,0x45,0x94,0xdc,0x45,0xa0}, {0x8b,0x5d,0x08,0xd9,0xee},
    {0x8b,0x5d,0xfc,0xc9,0xc3}, {0x81,0xa7,0,2,0,0,0x6f,0xff,0xff,0xff},
    {0x8d,0x65,0xf4,0x5b,0x5e}
};
static const size_t talk_lengths[5]={6,5,5,10,5};
__attribute__((constructor)) static void install_talk_trace(void) {
    const char *enabled=getenv("SACRED_ROUTE_TALK_TRACE");talk_requested=enabled&&!strcmp(enabled,"1");
    if(!talk_requested)return;
    const char *dir=getenv("SACRED_ROUTE_DIR");if(!dir||!*dir)talk_refuse("owned route directory required");
    unsigned char current[10];
    for(unsigned i=0;i<5;i++)if(!read_exact(talk_sites[i],current,talk_lengths[i])||memcmp(current,talk_signatures[i],talk_lengths[i]))talk_refuse("original game-owned observation signatures");
    char path[PATH_MAX];int n=snprintf(path,sizeof(path),"%s/talk-trace.jsonl",dir);
    if(n<0||(size_t)n>=sizeof(path))talk_refuse("log path");
    talk_log=fopen(path,"wx");if(!talk_log)talk_refuse("exclusive trace log");
    void *hooks[5]={(void*)talk_clock_hook,(void*)talk_promote_before_hook,(void*)talk_promote_after_hook,(void*)talk_cleanup_hook,(void*)talk_return_hook};
    long page=sysconf(_SC_PAGESIZE);if(page<=0||(page&(page-1)))talk_refuse("page size");
    uintptr_t pages[2]={talk_sites[0]&~((uintptr_t)page-1),talk_sites[3]&~((uintptr_t)page-1)};
    for(unsigned i=0;i<5;i++)if((talk_sites[i]&~((uintptr_t)page-1))!=pages[i<3?0:1]||((talk_sites[i]+talk_lengths[i]-1)&~((uintptr_t)page-1))!=pages[i<3?0:1])talk_refuse("site page span");
    for(unsigned i=0;i<2;i++)if(mprotect((void*)pages[i],(size_t)page,PROT_READ|PROT_WRITE))talk_refuse("temporary writable source page");
    for(unsigned i=0;i<5;i++){unsigned char jump[5];correction_jump(talk_sites[i],hooks[i],jump);memcpy((void*)talk_sites[i],jump,5);if(talk_lengths[i]>5)memset((void*)(talk_sites[i]+5),0x90,talk_lengths[i]-5);}
    for(unsigned i=0;i<2;i++){__builtin___clear_cache((char*)pages[i],(char*)(pages[i]+page));if(mprotect((void*)pages[i],(size_t)page,PROT_READ|PROT_EXEC))talk_refuse("restore executable source page");}
    fputs("{\"event\":\"trace_installed\",\"extra_SDK_queries\":false,\"forced_data_state\":false,\"original_file_mutated\":false,\"sites\":[\"0x82d830e\",\"0x82d811d\",\"0x82d81d8\",\"0x82f2205\",\"0x82f2aa1\"]}\n",talk_log);fflush(talk_log);talk_installed=1;
}
static void talk_context_json(FILE *f) {
    fprintf(f,"{\"requested\":%s,\"installed\":%s,\"extra_SDK_queries\":false,\"forced_data_state\":false,\"original_file_mutated\":false}",talk_requested?"true":"false",talk_installed?"true":"false");
}
__attribute__((destructor)) static void talk_trace_end(void) {
#ifdef OPENHEILIG_OUTLAW_OBSERVER
    if(talk_log&&outlaw.pending)talk_bad("unfinished Outlaw promotion");
#endif
    if(talk_log){fprintf(talk_log,"{\"event\":\"trace_end\",\"records\":%lu,\"refusals\":%lu,\"unfinished_cleanup\":%u}\n",talk_records,talk_refusals,talk_cleanup_depth);fclose(talk_log);}
}
