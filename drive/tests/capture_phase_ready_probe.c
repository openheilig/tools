/* Authored actual exported producer-helper regression; no game/SDK execution.
 * Parent builds: cc -m32 -fPIE -pie -O0 -I tools/shim this.c -ldl -o probe
 * Run in an environment with every SACRED_ROUTE_* opt-in absent at startup.
 * Reuse only the authored memory/ABI/syscall-forwarding fixture utilities.
 */
#define main retirement_fixture_main
#include "retirement_snapshot_probe.c"
#undef main
static unsigned phase_checks;
static void phase_check(int expected,const char *name) {
    unsigned reads=fixture_read_calls;errno=ERANGE;
    int got=sacred_route_capture_phase_ready();
    if(got!=expected||errno!=ERANGE||fixture_read_calls!=reads) {
        fprintf(stderr,"phase %s: got=%d expected=%d errno=%d source_reads=%u\n",name,got,expected,errno,fixture_read_calls-reads);
        exit(1);
    }
    phase_checks++;
}
static void source_reset(void) {
    gameplay_requested=gameplay_installed=1;gameplay_disabled=gameplay_owner_fault=0;
    gameplay_depth=gameplay_count=0;gameplay_serial=gameplay_records=gameplay_logged=0;
    gameplay_dropped=gameplay_refusals=0;gameplay_presented_frame=1;
    gameplay_thread=(pid_t)syscall(SYS_gettid);memset(gameplay_pending,0,sizeof(gameplay_pending));
}
int main(void) {
    require(sizeof(void *)==4&&!getenv("SACRED_ROUTE_GAMEPLAY_TRACE"),"i386 authored-only startup");
    gameplay_events=mmap(NULL,sizeof(*gameplay_events)*512,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
    require(gameplay_events!=MAP_FAILED,"bounded authored event storage");
    source_reset();phase_check(1,"ordinary_ready");
    gameplay_requested=0;gameplay_installed=0;gameplay_disabled=1;phase_check(1,"unrequested_ordinary_capture");
    source_reset();
    event(GP_CREATE,0,0,0x08123456,0,0);phase_check(1,"actual_filtered_owner_zero_call_id");
    event(GP_CREATE,1,0,0,0,0);phase_check(1,"actual_filtered_owner_return");
    /* Kind zero is a real logged kind, not an unknown enum sentinel. */
    gameplay_depth=1;gameplay_serial=1;
    gameplay_pending[0]=(struct gameplay_pending){.kind=0,.logged=1,.frame=ptr(callframe[0]),.caller=0x08123456,.call_id=1,.observed_frame=2};
    phase_check(1,"logged_kind_zero");
    static const char path[]="SAVE/AUTHORED.PAK";
    source_reset();event(GP_SAVE_WRITER,0,0,0x08123456,0,ptr(path));phase_check(0,"actual_writer_entry");
    event(GP_CREATE,0,1,0x08123457,0,0);phase_check(0,"writer_nested_filtered_owner");
    event(GP_CREATE,1,1,0,0,0);phase_check(0,"writer_after_nested_filtered_return");
    event(GP_SAVE_READER,0,1,0x08123458,0,ptr(path));phase_check(0,"nested_actual_reader_entry");
    event(GP_SAVE_READER,1,1,0,0,0);phase_check(0,"nested_reader_return_writer_still_busy");
    event(GP_SAVE_WRITER,1,0,0,0,0);phase_check(1,"actual_writer_return");
    source_reset();event(GP_SAVE_READER,0,0,0x08123456,0,ptr(path));phase_check(0,"actual_reader_entry");
    event(GP_SAVE_READER,1,0,0,0,0);phase_check(1,"actual_reader_return");
    source_reset();gameplay_disabled=1;phase_check(-1,"disabled");
    source_reset();gameplay_installed=0;phase_check(-1,"requested_uninstalled");
    source_reset();gameplay_thread++;phase_check(-1,"wrong_owner");
    source_reset();struct gameplay_event *storage=gameplay_events;gameplay_events=NULL;phase_check(-1,"missing_storage");gameplay_events=storage;
    source_reset();gameplay_depth=65;phase_check(-1,"invalid_depth");
    source_reset();gameplay_count=513;phase_check(-1,"invalid_event_count");
    source_reset();gameplay_dropped=1;phase_check(-1,"dropped_event");
    source_reset();gameplay_owner_fault=1;phase_check(-1,"ownership_fault");
    source_reset();event(GP_SAVE_WRITER,0,0,0x08123456,0,ptr(path));gameplay_pending[0].logged=0;gameplay_pending[0].call_id=0;phase_check(-1,"unlogged_save_owner");
    source_reset();event(GP_SAVE_WRITER,0,0,0x08123456,0,ptr(path));gameplay_pending[0].parent_call_id=99;phase_check(-1,"malformed_save_ancestry");
    source_reset();event(GP_SAVE_WRITER,0,0,0x08123456,0,ptr(path));gameplay_pending[0].call_id=0;phase_check(-1,"missing_save_call_id");
    source_reset();event(GP_SAVE_WRITER,0,0,0x08123456,0,ptr(path));gameplay_pending[0].kind=999;phase_check(-1,"unknown_owner_kind");
    source_reset();event(GP_SAVE_WRITER,0,0,0x08123456,0,ptr(path));gameplay_pending[0].observed_frame=0;phase_check(-1,"missing_save_frame_authority");
    source_reset();event(GP_SAVE_WRITER,0,0,0x08123456,0,1);phase_check(-1,"actual_save_entry_source_refusal");
    source_reset();event(GP_SAVE_WRITER,0,0,0x08123456,0,ptr(path));gameplay_thread++;phase_check(-1,"wrong_owner_precedes_busy");
    source_reset();event(GP_SAVE_WRITER,1,0,0,0,0);phase_check(-1,"actual_orphan_return_refusal");
    printf("{\"synthetic\":true,\"actual_exported_readiness\":true,\"checks\":%u,\"errno_preserved\":true,\"readiness_source_reads\":0}\n",phase_checks);
    return 0;
}
