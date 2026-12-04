/* Authored i386-only synthetic memory regression. Never load a game/SDK image.
 * Parent builds with -m32 -fPIE -pie -I tools/shim and -ldl; override
 * RETIREMENT_ROUTE_SOURCE with the preserved before/native_route.c for red.
 * Run with all SACRED_ROUTE_* observer opt-ins absent; this fixture initializes
 * authored observer storage directly, then invokes the actual hook and sampler.
 * argv: existing empty output directory, scenario (see proposal JSON).
 */
#define _GNU_SOURCE
#include <errno.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <sys/uio.h>
#include <unistd.h>
static uintptr_t freed_begin,freed_end;
static unsigned post_free_reads,fixture_read_calls;
static long fixture_syscall(long number,...);
#ifndef RETIREMENT_ROUTE_SOURCE
#define RETIREMENT_ROUTE_SOURCE "../../shim/native_route.c"
#endif
#define syscall fixture_syscall
#include RETIREMENT_ROUTE_SOURCE
#undef syscall
static long fixture_syscall(long number,...) {
    if(number==SYS_gettid)return syscall(number);
    if(number!=SYS_process_vm_readv) { fprintf(stderr,"unsupported fixture syscall %ld\n",number); _exit(90); }
    fixture_read_calls++;
    va_list ap;va_start(ap,number);
    uintptr_t pid=va_arg(ap,uintptr_t),local=va_arg(ap,uintptr_t),lc=va_arg(ap,uintptr_t);
    uintptr_t remote=va_arg(ap,uintptr_t),rc=va_arg(ap,uintptr_t),flags=va_arg(ap,uintptr_t);
    va_end(ap);
    const struct iovec *v=(const struct iovec *)remote;
    for(uintptr_t i=0;i<rc;i++) {
        uintptr_t a=(uintptr_t)v[i].iov_base;
        if(freed_begin&&a<freed_end&&v[i].iov_len>freed_begin-a&&a<freed_begin)post_free_reads++;
        else if(freed_begin&&a>=freed_begin&&a<freed_end)post_free_reads++;
    }
    return syscall(number,pid,local,lc,remote,rc,flags);
}
static void require(int ok,const char *why) { if(!ok) {fprintf(stderr,"fixture prerequisite/assertion: %s\n",why);exit(90);} }
static uint32_t ptr(const void *p) {return (uint32_t)(uintptr_t)p;}
static void word(uintptr_t a,uint32_t v) {memcpy((void *)a,&v,4);}
static void vec(uintptr_t a,uint32_t b,uint32_t e,uint32_t c) {uint32_t v[3]={b,e,c};memcpy((void *)a,v,sizeof(v));}
static unsigned char *page_at(uintptr_t a,size_t n) {
    void *p=mmap((void *)a,n,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS|MAP_FIXED_NOREPLACE,-1,0);
    require(p==(void *)a,"synthetic fixed memory mapping");return p;
}
static uint32_t callframe[8][16];
static unsigned char fxstate[512];
static void event(unsigned kind,unsigned phase,unsigned slot,uint32_t caller,uint32_t a,uint32_t b) {
    uint32_t r[9]={0};
    if(!phase) {callframe[slot][1]=caller;callframe[slot][2]=a;callframe[slot][3]=b;}
    r[3]=ptr(callframe[slot]);r[2]=ptr(callframe[slot]);
    errno=EDOM;gameplay_hook_event(kind,phase,r,fxstate);
    require(errno==EDOM,"gameplay hook preserves errno");
}
static char snapshot_bytes[131072];
static char *snapshot(const char *dir,long wanted,unsigned long frame) {
    sacred_route_snapshot(wanted,wanted,frame,0,0,0,0);
    char path[4096];snprintf(path,sizeof(path),"%s/state-%ld.json",dir,wanted);
    FILE *f=fopen(path,"rb");require(f!=NULL,"actual sampler output exists");
    size_t n=fread(snapshot_bytes,1,sizeof(snapshot_bytes)-1,f);require(!ferror(f)&&feof(f),"bounded sampler output read");fclose(f);
    snapshot_bytes[n]=0;return snapshot_bytes;
}
static int aggregate_ok(const char *s) {return strstr(s,"\"qualified\":true,\"stable_roots\":true")!=NULL;}
static int mode(const char *s,const char *name) {return !strcmp(s,name);}
int main(int argc,char **argv) {
    require(sizeof(void *)==4&&argc==3,"i386 executable and output directory/scenario operands");
    const char *dir=argv[1],*scenario=argv[2];
    const char *known[]={"complete","nested_listener_refusal","unknown","missing_lookup","missing_d0","missing_d0_return","missing_lookup_return","wrong_ref","wrong_address","wrong_type","wrong_generation","wrong_manager","wrong_caller","wrong_parent","wrong_serial","wrong_frame","source_error","disabled","uninstalled","unrequested","foreign_owner","nonzero_slot","reused_slot","current_callback","callback_missing_actor","generation_reuse_live","ref_reuse_live","census_error","root_error","unreadable_slot"};
    int recognized=0;for(size_t i=0;i<sizeof(known)/sizeof(known[0]);i++)recognized|=mode(scenario,known[i]);
    require(recognized,"known scenario");
    require(!getenv("SACRED_ROUTE_GAMEPLAY_TRACE")&&!getenv("SACRED_ROUTE_FONT_TRACE")&&!getenv("BRIDGE_SCENE"),"no native observer constructor opt-ins");
    require(setenv("SACRED_ROUTE_DIR",dir,1)==0,"owned synthetic output directory");
    page_at(0x086d7000u,0x00e2a000u);
    unsigned char *arena=page_at(0x10000000u,0x00200000u);
    unsigned char *hero=arena+0x10000,*actor=page_at(0x11000000u,4096),*other=arena+0x12000;
    uint32_t manager=ptr(arena),slots=ptr(arena+0x1000),descriptor=ptr(arena+0x20000);
    uint32_t callback=ptr(arena+0x2000),inventory=ptr(arena+0x4000),game=ptr(arena+0x3000);
    word(0x094fe640,game);word(game+24,1);word(0x08b89240,manager);
    vec(manager+4,slots,slots+16,slots+16);word(slots+4,ptr(hero));word(slots+8,ptr(actor));
    word(ptr(hero)+12,1);word(ptr(hero)+16,1);hero[56]=7;word(ptr(hero)+1232,10);
    word(ptr(actor)+12,2);word(ptr(actor)+16,313);actor[56]=178;word(ptr(actor)+1232,1);
    memcpy(other,actor,1280);
    word(0x08b8ad60,descriptor);arena[0x20000+16+128+46]=2;arena[0x20000+16+313*128+46]=3;
    float scale=0.25f;memcpy((void *)0x086d7164,&scale,4);
    word(0x08bb4594,inventory);uint16_t owner=1;memcpy((void *)(inventory+4480+4448),&owner,2);
    uint32_t empty=ptr(arena+0x18000);
    vec(0x08ba8c00+30044,empty,empty,empty);vec(0x08ba8c00+30032,empty,empty,empty);
    vec(0x08b8b378,empty,empty,empty);vec(0x08ba8c00+1060,empty,empty,empty);
    vec(0x08ba8c00+856,callback,callback+68,callback+68);word(callback,2);memcpy((void *)(callback+4),"tot1",5);
    gameplay_events=mmap(NULL,sizeof(*gameplay_events)*512,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
    require(gameplay_events!=MAP_FAILED,"authored bounded gameplay event storage");
    gameplay_log=NULL;gameplay_requested=gameplay_installed=1;gameplay_thread=(pid_t)syscall(SYS_gettid);
    gameplay_presented_frame=1;
    char *before=snapshot(dir,100,1);
    require(aggregate_ok(before),"before/live snapshot qualifies");
    require(strstr(before,"\"bound_type\":313")&&strstr(before,"\"identity_match\":true"),"before binds actual retained actor");
    vec(0x08ba8c00+856,callback,callback,callback+68);
    if(mode(scenario,"generation_reuse_live")||mode(scenario,"ref_reuse_live")) {
        if(mode(scenario,"generation_reuse_live"))actor[56]++;
        else {other[56]++;word(slots+8,ptr(other));}
        vec(0x08ba8c00+856,callback,callback+68,callback+68);
    } else {
        int lookup=!mode(scenario,"unknown")&&!mode(scenario,"missing_lookup");
        int d0=!mode(scenario,"unknown")&&!mode(scenario,"missing_d0");
        if(lookup)event(GP_LOOKUP_RETIRE,0,0,0x08111942,manager,mode(scenario,"wrong_ref")?3:2);
        word(slots+8,0);
        if(mode(scenario,"wrong_address"))word(ptr(other)+12,2);
        if(mode(scenario,"wrong_type"))word(ptr(actor)+16,314);
        if(mode(scenario,"wrong_generation"))actor[56]++;
        if(mode(scenario,"wrong_manager")) {vec(manager+0x100+4,slots,slots+16,slots+16);word(0x08b89240,manager+0x100);}
        if(mode(scenario,"wrong_frame"))gameplay_presented_frame++;
        if(mode(scenario,"source_error"))word(0x08b8ad60,0);
        if(d0)event(GP_CREATURE_D0,0,1,mode(scenario,"wrong_caller")?0x081127aa:0x081127ae,mode(scenario,"wrong_address")?ptr(other):ptr(actor),0);
        if(mode(scenario,"source_error"))word(0x08b8ad60,descriptor);
        if(mode(scenario,"nested_listener_refusal")) {
            event(GP_LISTENER_REMOVE,0,2,0x0815f98du,ptr(arena+0x14000),ptr(actor));
            event(GP_LISTENER_REMOVE,1,2,0,0,0);
            require(gameplay_refusals==2,"unavailable nested listener evidence stays disclosed");
        }
        if(mode(scenario,"wrong_parent")&&gameplay_depth)gameplay_pending[gameplay_depth-1].parent_call_id++;
        if(mode(scenario,"wrong_serial"))gameplay_serial--;
        freed_begin=ptr(actor);freed_end=freed_begin+4096;
        require(mprotect(actor,4096,PROT_NONE)==0,"deleted receiver inaccessible before destructor return");
        if(d0&&!mode(scenario,"missing_d0_return"))event(GP_CREATURE_D0,1,1,0,0,0);
        if(lookup&&!mode(scenario,"missing_lookup_return")&&!mode(scenario,"missing_d0_return"))event(GP_LOOKUP_RETIRE,1,0,0,0,0);
        if(mode(scenario,"disabled"))gameplay_disabled=1;
        if(mode(scenario,"uninstalled"))gameplay_installed=0;
        if(mode(scenario,"unrequested"))gameplay_requested=0;
        if(mode(scenario,"foreign_owner"))gameplay_thread++;
        if(mode(scenario,"nonzero_slot")||mode(scenario,"reused_slot"))word(slots+8,ptr(other));
        if(mode(scenario,"current_callback")||mode(scenario,"callback_missing_actor"))vec(0x08ba8c00+856,callback,callback+68,callback+68);
        if(mode(scenario,"current_callback"))word(slots+8,ptr(other));
        if(mode(scenario,"census_error")) {word(slots+12,ptr(other));word(ptr(other)+12,3);word(ptr(other)+16,314);}
        if(mode(scenario,"root_error"))word(0x08b8ad60,0);
        if(mode(scenario,"unreadable_slot"))require(mprotect((void *)slots,4096,PROT_NONE)==0,"unreadable current slot");
    }
    gameplay_presented_frame=3;
    char *after=snapshot(dir,200,3);
    int expected=mode(scenario,"complete")||mode(scenario,"nested_listener_refusal"),qualified=aggregate_ok(after);
    int historical=!expected||(strstr(after,"\"lifecycle_schema\":1")&&strstr(after,"\"retired\":true")&&strstr(after,"\"retirement\":{")&&strstr(after,"\"identity_match\":false,\"actor\":null"));
    int no_reads=post_free_reads==0;
    printf("{\"synthetic\":true,\"scenario\":\"%s\",\"before_live_qualified\":true,\"after_qualified\":%s,\"expected_qualified\":%s,\"historical_retirement_shape\":%s,\"post_free_reads\":%u,\"source_records\":%lu,\"source_refusals\":%lu}\n",scenario,qualified?"true":"false",expected?"true":"false",historical?"true":"false",post_free_reads,gameplay_records,gameplay_refusals);
    return qualified==expected&&historical&&no_reads?0:1;
}
