/* Authored i386 frames only. No retail executable, hook installation or SDK. */
#define OPENHEILIG_OUTLAW_OBSERVER
#include "../native_route.c"
#include <assert.h>

static unsigned char actor[1236];
static uint32_t frame[3], regs[8];
static void word(unsigned offset, uint32_t value) { memcpy(actor+offset,&value,4); }
static void begin(void) {
    memset(&outlaw,0,sizeof(outlaw));
    memset(actor,0,sizeof(actor));
    word(12,705); word(16,313); actor[56]=178; word(100,104);
    word(561,1072693248); word(565,101); word(569,102); word(573,103); word(577,1);
    frame[1]=0x12345678; frame[2]=(uintptr_t)actor; regs[2]=(uintptr_t)frame;
}
static void promote(void) {
    memcpy(actor+72,actor+565,12); word(100,1); memset(actor+557,0,24);
}
int main(void) {
    _Static_assert(sizeof(void*)==4,"i386 required");
    assert(!talk_installed && getenv("SACRED_ROUTE_DIR"));
    talk_log=fopen("/dev/null","w"); assert(talk_log); talk_installed=1;
    begin(); word(16,308); talk_event(2,regs); assert(!outlaw.pending);
    begin(); word(577,2); talk_event(2,regs); assert(!outlaw.pending);
    begin(); word(100,27); talk_event(2,regs); assert(!outlaw.pending);
    for (int i=0;i<6;i++) {
        begin(); talk_event(2,regs); assert(outlaw.pending); promote();
        if(i==0)frame[1]++;
        if(i==1)actor[56]++;
        if(i==2)word(12,707);
        if(i==3)word(76,99);
        if(i==4)word(577,1);
        if(i==5)word(100,104);
        talk_event(3,regs); assert(talk_refusals==(unsigned)i+1 && !outlaw.pending);
    }
    begin(); talk_event(2,regs); promote(); talk_event(3,regs);
    assert(outlaw.finished && talk_refusals==6);
    talk_event(2,regs); assert(!outlaw.pending);
    begin(); talk_event(2,regs); promote(); talk_event(3,regs); assert(talk_refusals==7);
    fclose(talk_log); talk_log=NULL;
    puts("PASS authored i386 promotion, scope, identity, caller, handle, selector, cleanup and exclusive output");
}
