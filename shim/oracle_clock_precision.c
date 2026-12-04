/* Include-only runtime for native_route.c, after read_exact and bytes_json.
 * Promoted from private native22 game-owned hooks; SDK code is not inspected
 * or patched. Explicit opt-in only, with the qualified core unchanged.
 */
#include "oracle_clock_precision.h"
#include <sys/mman.h>
#if !defined(__i386__)
#error "oracle clock hooks require 32-bit cdecl and x87 float returns"
#endif
static struct oracle_pause_precision pause_precision;
static uint32_t corrected_clock;
static FILE *correction_log;
static unsigned long correction_sets,correction_gets;
static int correction_requested,correction_installed;
static void correction_refuse(const char *reason){fprintf(stderr,"[oracle-clock] REFUSED: %s\n",reason);_exit(2);}
static double correction_now(void){double now;memcpy(&now,(const void *)0x94bdf80,8);return now;}
static void correction_bind(unsigned char *clock){
    uint32_t root=0;if(!read_exact(0x94bdf78,&root,4)||!root||root!=(uintptr_t)clock||(corrected_clock&&corrected_clock!=root))correction_refuse("unexpected clock instance");
    corrected_clock=root;
}
static void correction_event(const char *name,unsigned char *clock,double now,double before,uint8_t flag,float duration){
    uint64_t n,b,a;uint32_t d;memcpy(&n,&now,8);memcpy(&b,&before,8);memcpy(&a,&pause_precision.baseline,8);memcpy(&d,&duration,4);
    fprintf(correction_log,"{\"event\":\"%s\",\"clock\":%u,\"flag\":%u,\"clock_byte0\":%u,\"now_bits\":\"0x%016llx\",\"baseline_before_bits\":\"0x%016llx\",\"baseline_after_bits\":\"0x%016llx\",\"returned_or_cached_duration_bits\":\"0x%08x\"}\n",name,(uint32_t)(uintptr_t)clock,flag,clock[0],(unsigned long long)n,(unsigned long long)b,(unsigned long long)a,d);fflush(correction_log);
}
__attribute__((cdecl,noinline))static void corrected_pause_set(unsigned char *clock,uint8_t paused){
    correction_bind(clock);double now=correction_now(),before=pause_precision.baseline;
    oracle_pause_set(&pause_precision,clock,now,paused);correction_sets++;
    float duration;memcpy(&duration,clock+76,4);correction_event("pause_set",clock,now,before,paused,duration);
}
__attribute__((cdecl,noinline))static float corrected_pause_get(unsigned char *clock,uint8_t reset){
    correction_bind(clock);double now=correction_now(),before=pause_precision.baseline;
    float cached=oracle_pause_get(&pause_precision,clock,now,reset);correction_gets++;
    if(cached!=0.0f||(reset&&clock[0]))correction_event("pause_get",clock,now,before,reset,cached);
    return cached;
}
static void correction_jump(uintptr_t target,void *replacement,unsigned char jump[5]){
    jump[0]=0xe9;uint32_t displacement=(uint32_t)(uintptr_t)replacement-(uint32_t)(target+5);memcpy(jump+1,&displacement,4);
}
__attribute__((constructor))static void install_clock_precision(void){
    const char *enabled=getenv("SACRED_ORACLE_CLOCK_PRECISION");
    correction_requested=enabled&&!strcmp(enabled,"1");if(!correction_requested)return;
    const char *dir=getenv("SACRED_ROUTE_DIR");if(!dir||!*dir)correction_refuse("owned route directory required");
    char path[PATH_MAX];int n=snprintf(path,sizeof(path),"%s/clock-correction.jsonl",dir);if(n<0||(size_t)n>=sizeof(path))correction_refuse("log path");
    static const unsigned char getter_sig[8]={0x55,0x89,0xe5,0x83,0xec,0x08,0x8b,0x55};
    static const unsigned char setter_sig[8]={0x55,0x89,0xe5,0x53,0x83,0xec,0x04,0x8b};
    unsigned char getter[8],setter[8];
    if(!read_exact(0x83d03d0,getter,8)||memcmp(getter,getter_sig,8)||!read_exact(0x83d03fc,setter,8)||memcmp(setter,setter_sig,8))correction_refuse("original game-owned signatures");
    correction_log=fopen(path,"wx");if(!correction_log)correction_refuse("exclusive correction log");
    long page=sysconf(_SC_PAGESIZE);if(page<=0||(page&(page-1)))correction_refuse("page size");
    uintptr_t start=0x83d03d0&~((uintptr_t)page-1);if((0x83d0401&~((uintptr_t)page-1))!=start)correction_refuse("target page span");
    unsigned char gj[5],sj[5];correction_jump(0x83d03d0,(void *)corrected_pause_get,gj);correction_jump(0x83d03fc,(void *)corrected_pause_set,sj);
    if(mprotect((void *)start,(size_t)page,PROT_READ|PROT_WRITE))correction_refuse("temporary writable code page");
    memcpy((void *)0x83d03d0,gj,5);memcpy((void *)0x83d03fc,sj,5);
    __builtin___clear_cache((char *)0x83d03d0,(char *)0x83d0401);
    if(mprotect((void *)start,(size_t)page,PROT_READ|PROT_EXEC))correction_refuse("restore executable code page");
    fputs("{\"event\":\"correction_installed\",\"corrected_oracle\":true,\"original_file_mutated\":false,\"clock_epoch_changed\":false,\"game_owned_targets\":[\"0x83d03d0\",\"0x83d03fc\"],\"getter_jump_hex\":",correction_log);bytes_json(correction_log,gj,5);fputs(",\"setter_jump_hex\":",correction_log);bytes_json(correction_log,sj,5);fputs("}\n",correction_log);fflush(correction_log);
    correction_installed=1;
}
__attribute__((destructor))static void correction_end(void){if(correction_log){fprintf(correction_log,"{\"event\":\"correction_end\",\"sets\":%lu,\"gets\":%lu,\"clock\":%u}\n",correction_sets,correction_gets,corrected_clock);fclose(correction_log);}}
static void oracle_context_json(FILE *f){
    fprintf(f,"{\"mode\":\"%s\",\"clock_precision_requested\":%s,\"corrected_oracle\":%s,\"original_file_mutated\":false,\"clock_epoch_changed\":false,\"game_owned_targets\":%s}",
        correction_installed?"corrected-clock-precision":"unmodified",correction_requested?"true":"false",correction_installed?"true":"false",
        correction_installed?"[\"0x83d03d0\",\"0x83d03fc\"]":"[]");
}
