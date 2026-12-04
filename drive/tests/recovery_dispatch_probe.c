/* Authored process-memory controls for unconditional recovery-dispatch evidence.
 * No game/SDK execution. Pass a NEW private JSONL path for600-record pressure. */
#include "../../shim/native_route.c"
#define REQUIRE(c, label) do { if (!(c)) { printf("{\"ok\":false,\"check\":\"%s\"}\n", label); return 1; } } while (0)
static struct gameplay_event probe_events[4];
int main(int argc,char **argv) {
    unsigned char *global = mmap((void *)0x08b89000,4096,PROT_READ|PROT_WRITE,
        MAP_PRIVATE|MAP_ANONYMOUS|MAP_FIXED_NOREPLACE,-1,0);
    REQUIRE(global==(void *)0x08b89000,"authored global page");
    unsigned char *arena = mmap(NULL,16384,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
    REQUIRE(arena!=MAP_FAILED,"authored arena");
    uint32_t manager=(uint32_t)(arena+0x100), vector=(uint32_t)(arena+0x200), actor=(uint32_t)(arena+0x300);
    uint32_t *header=(uint32_t *)manager, *slots=(uint32_t *)vector, *frame=(uint32_t *)(arena+0x1000);
    *(uint32_t *)0x08b89240=manager;
    header[1]=vector;header[2]=vector+8;header[3]=vector+8;slots[1]=actor;
    *(uint32_t *)(actor+12)=1;*(uint32_t *)(actor+16)=1;*(unsigned char *)(actor+56)=2;
    frame[0]=(uint32_t)frame+0x100;frame[1]=0x08162000;
    uint32_t args[6]={actor,0x30003330,0,0x40000000,7,0x40007800};
    memcpy(frame+2,args,sizeof(args));
    uint32_t regs[10]={0};regs[2]=(uint32_t)frame;regs[8]=0x647;
    struct gameplay_pending point={0};point.kind=136;point.frame=regs[2];
    REQUIRE(gameplay_extra_point(136,regs,&point)==1,"every entered effects dispatcher must be recorded");
    unsigned char before[180];memcpy(before,(void *)actor,sizeof(before));
    gameplay_installed=1;gameplay_disabled=0;gameplay_thread=(pid_t)syscall(SYS_gettid);
    gameplay_presented_frame=100;gameplay_events=probe_events;gameplay_count=0;gameplay_depth=0;
    unsigned char fx[512]={0};errno=EDOM;
    gameplay_hook_event(136,2,regs,fx);
    REQUIRE(gameplay_count==1&&gameplay_records==1&&gameplay_events[0].issues==0,"original point produces one qualified record");
    REQUIRE(!memcmp(gameplay_events[0].args,args,sizeof(args))&&gameplay_events[0].args[6]==regs[2]&&gameplay_events[0].caller==frame[1],"actual six words and caller frame");
    REQUIRE(errno==EDOM&&!memcmp(before,(void *)actor,sizeof(before)),"observer preserves errno and actor memory");
    REQUIRE(gameplay_events[0].operand_count==4,"complete frame actor manager and slot evidence");
    frame[4]=4; /* A requested4 must be retained, never filtered into a false exclusion. */
    gameplay_hook_event(136,2,regs,fx);
    REQUIRE(gameplay_count==2&&gameplay_events[1].args[2]==4&&gameplay_events[1].issues==0,"entered action4 remains visible");
    slots[1]=actor+4;
    gameplay_hook_event(136,2,regs,fx);
    REQUIRE(gameplay_count==3&&gameplay_events[2].issues!=0,"changed manager slot is an explicit refused record");
    slots[1]=actor;regs[2]=1;
    gameplay_hook_event(136,2,regs,fx);
    REQUIRE(gameplay_count==4&&gameplay_events[3].issues!=0,"unreadable source frame is retained not silently skipped");
    REQUIRE(gameplay_dropped==0&&gameplay_depth==0,"no drops or fabricated owner");
    if(argc==2) {
        struct gameplay_event *ring=mmap(NULL,sizeof(*ring)*512,PROT_READ|PROT_WRITE,
            MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
        REQUIRE(ring!=MAP_FAILED,"bounded stress ring");
        gameplay_log=fopen(argv[1],"wx");
        REQUIRE(gameplay_log!=NULL,"private stress output");
        setvbuf(gameplay_log,gameplay_log_buffer,_IOFBF,sizeof(gameplay_log_buffer));
        gameplay_events=ring;gameplay_count=0;gameplay_records=gameplay_logged=gameplay_serial=0;
        regs[2]=(uint32_t)frame;frame[4]=0;
        for(unsigned i=0;i<600;i++)gameplay_hook_event(136,2,regs,fx);
        gameplay_drain();
        REQUIRE(gameplay_records==600&&gameplay_logged==600&&gameplay_count==0&&
                gameplay_dropped==0&&!gameplay_disabled,"all entered records survive unchanged512 capacity");
        REQUIRE(!fclose(gameplay_log),"private stress output flush");gameplay_log=NULL;
        munmap(ring,sizeof(*ring)*512);gameplay_events=NULL;
        puts("{\"pressure_records\":600,\"dropped\":0,\"event_capacity\":512,\"native_or_SDK_execution\":false}");
    }
    puts("{\"ok\":true,\"actual_C_observer_records\":4,\"source_unreadable_retained\":true,\"wrong_manager_slot_refused\":true,\"action4_not_filtered\":true,\"actor_unmodified\":true,\"native_or_SDK_execution\":false}");
    return 0;
}
