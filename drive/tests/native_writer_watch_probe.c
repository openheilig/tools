/* Authored i386 data-layout fixture. No retail code/data or native getters. */
#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/mman.h>

struct __attribute__((packed)) actor_data {
    uint32_t vtable, period, flags8, ref, type, flags20;
    unsigned char bytes24[320];
    uint32_t x, y, z, mode;
    unsigned char bytes360[521];
    uint32_t count;
    unsigned char bytes885[351];
};
static volatile struct actor_data actor __attribute__((aligned(16)));
static uint32_t game[8], manager[4], objects[2], pointer_data[3], pan[96], view[32], clock_data[8];
volatile uint32_t navigation_frame = 1;
volatile uint32_t navigation_press_serial = 2;
static uint32_t marker_after;
extern char writer_after_x[];

static uint32_t address(const volatile void *p) { return (uint32_t)(uintptr_t)p; }
static void global_word(uintptr_t where, uint32_t value) {
    static uintptr_t pages[16];
    static unsigned count;
    uintptr_t page = where & ~(uintptr_t)4095;
    unsigned i;
    for (i = 0; i < count && pages[i] != page; ++i) {}
    if (i == count) {
        if (count == 16 || mmap((void *)page,4096,PROT_READ|PROT_WRITE,
            MAP_PRIVATE|MAP_ANONYMOUS|MAP_FIXED_NOREPLACE,-1,0) == MAP_FAILED) {
            perror("fixture mmap"); _exit(89);
        }
        pages[count++] = page;
    }
    *(volatile uint32_t *)where = value;
}

__attribute__((noinline)) static void write_x(uint32_t value) {
    register uint32_t marker __asm__("ebx") = 0x13579bdfu;
    __asm__ volatile("" : "+r"(marker));
    actor.x = value;
    __asm__ volatile(".globl writer_after_x\nwriter_after_x:" ::: "memory");
    __asm__ volatile("" : "+r"(marker));
    marker_after = marker;
}

int main(int argc, char **argv) {
    if (argc != 4 || sizeof(actor) != 1236) return 90;
    int input = atoi(argv[1]), output = atoi(argv[2]);
    const char *mode = argv[3];
    actor.vtable = 0x08727dc8; actor.ref = actor.type = 1;
    actor.x = 100; actor.y = 200; actor.mode = 1; actor.count = 2;
    game[6] = 1; objects[1] = address(&actor);
    manager[1] = address(objects); manager[2] = manager[3] = address(objects + 2);
    pan[2] = address(view); pan[0x13c/4] = 1;
    global_word(0x094fe640,address(game)); global_word(0x08b89240,address(manager));
    global_word(0x094bdf78,address(clock_data));
    global_word(0x094bdf80,0); global_word(0x094bdf84,0x40934a00);
    global_word(0x0890811c,0x3f800000);
    global_word(0x08bbd9a0,address(pointer_data)); global_word(0x08906e18,address(pan));
    dprintf(output,"{\"scope\":{\"source_frame\":1,\"actor\":%u,\"ref\":1,\"type\":1,\"game\":%u,\"manager\":%u,\"clock\":%u,\"pointer\":%u,\"pan\":%u,\"view\":%u,\"selector\":0,\"ref_vector\":[%u,%u,%u],\"press_serial\":2,\"press_bits\":1065353216}}\n",
        address(&actor),address(game),address(manager),address(clock_data),address(pointer_data),address(pan),address(view),manager[1],manager[2],manager[3]);
    char byte;
    if (read(input,&byte,1) != 1 || byte != 'A') return 91;
    if (!strcmp(mode,"fpu")) {
        uint16_t requested = 0x0b7f;
        __asm__ volatile("fldcw %0" : : "m"(requested));
    }
    if (!strcmp(mode,"hang")) for (;;) pause();
    uint16_t control_before,control_after;
    __asm__ volatile("fnstcw %0" : "=m"(control_before));
    if (!strcmp(mode,"prepress")) write_x(105);
    pointer_data[0] = 0x100; navigation_press_serial = 3; navigation_frame = 2;
    global_word(0x0890811c,0x40000000);
    if (!strcmp(mode,"identity")) actor.ref = 2;
    if (!strcmp(mode,"tail")) {
        for (unsigned i=0;i<80;++i) {
            write_x(1000+i); actor.y = 2000+i;
            if (!i) actor.count = 12;
        }
    } else {
        write_x(111);
        if (!strcmp(mode,"press")) navigation_press_serial = 4;
        if (!strcmp(mode,"bits")) global_word(0x0890811c,0x40400000);
        if (!strcmp(mode,"twogestures")) {
            pointer_data[0] = 0; navigation_press_serial = 4;
            global_word(0x0890811c,0x40400000);
            pointer_data[0] = 0x100;
            write_x(444); actor.y = 555;
        }
        actor.y = 222; actor.count = 12;
    }
    pointer_data[0] = 0; write_x(333);
    __asm__ volatile("fnstcw %0" : "=m"(control_after));
    dprintf(output,"{\"x\":%u,\"y\":%u,\"count\":%u,\"marker\":%u,\"fpu_before\":%u,\"fpu_after\":%u,\"writer_after_x\":%u}\n",
        actor.x,actor.y,actor.count,marker_after,control_before,control_after,address(writer_after_x));
    return 37;
}
