/* Separate build only. Observe the first 313 attack-to-idle promotion on the existing TALK sites. */
static struct {
    int pending, finished;
    uint32_t actor, ref, generation, caller, handle[3];
} outlaw;

static void outlaw_observe(unsigned kind, uint32_t actor, uint32_t caller, const unsigned char *raw) {
    if (outlaw.finished) return;
    if (kind == 2 && !outlaw.pending) {
        if (u32(raw,16) != 313 || u32(raw,100) != 104 || u32(raw,577) != 1 || !u32(raw,569)) return;
        if (!actor || !caller || !u32(raw,12) || !(u32(raw,557) | u32(raw,561))) {
            outlaw.finished = 1;
            talk_bad("invalid Outlaw promotion entry");
            return;
        }
        outlaw.actor = actor;
        outlaw.ref = u32(raw,12);
        outlaw.generation = raw[56];
        outlaw.caller = caller;
        memcpy(outlaw.handle,raw+565,12);
        outlaw.pending = 1;
        return;
    }
    if (!outlaw.pending) return;
    outlaw.finished = 1;
    outlaw.pending = 0;
    if (kind != 3 || actor != outlaw.actor || caller != outlaw.caller || raw[56] != outlaw.generation ||
        u32(raw,12) != outlaw.ref || u32(raw,16) != 313 || u32(raw,100) != 1 ||
        memcmp(outlaw.handle,raw+72,12) || memcmp(raw+557,(unsigned char[24]){0},24)) {
        talk_bad("unmatched Outlaw promotion");
        return;
    }
    const char *dir = getenv("SACRED_ROUTE_DIR");
    char path[PATH_MAX];
    int n = dir ? snprintf(path,sizeof(path),"%s/outlaw-promotion.json",dir) : -1;
    FILE *f = n > 0 && n < (int)sizeof(path) ? fopen(path,"wx") : NULL;
    if (!f) { talk_bad("exclusive Outlaw output unavailable"); return; }
    int written = fprintf(f,"{\"type\":313,\"ref\":%u,\"address\":%u,\"generation\":%u,\"caller_pc\":%u,"
        "\"previous_motion\":104,\"motion\":1,\"active\":[%u,%u,%u]}\n",outlaw.ref,actor,outlaw.generation,
        caller,outlaw.handle[0],outlaw.handle[1],outlaw.handle[2]);
    if (fclose(f) || written < 0) talk_bad("incomplete Outlaw output");
}
