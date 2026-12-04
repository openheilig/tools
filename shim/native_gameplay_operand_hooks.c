/* Include-only literal own-image replay; generated from the mapped source spans. */
__attribute__((naked,used)) static void gameplay_hook_121(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $67; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x89,0x95,0xb8,0xfc,0xff,0xff; pushl $0x82017e0; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_122(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $68; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x89,0xc2,0xb8,0xe8,0x03,0x00,0x00; pushl $0x81fc5ff; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_123(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $69; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x89,0xc2,0xb8,0xe8,0x03,0x00,0x00; pushl $0x81fc717; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_124(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $70; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0xff,0x84,0x90,0x5c,0x77,0x00,0x00; pushl $0x82ae73d; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_125(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $71; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x835ea4d; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_126(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $71; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8d,0x65,0xf4,0x5b,0x5e; pushl $0x83602a4; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_127(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $72; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x835673b; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_128(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $72; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8d,0x65,0xf4,0x5b,0x5e; pushl $0x8356ec4; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_129(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $73; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x83711ab; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_130(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $73; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8d,0x65,0xf4,0x5b,0x5e; pushl $0x8371bb5; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_131(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $74; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x56,0x53; pushl $0x835dcc5; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_132(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $74; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8d,0x65,0xf8,0x5b,0x5e; pushl $0x835e069; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_133(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $75; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x53,0x83,0xec,0x04; pushl $0x81655ff; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_134(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $75; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8b,0x5d,0xfc,0xc9,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_135(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $76; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x89,0xc6,0x66,0x8b,0x45,0xda; pushl $0x82136ce; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_136(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $77; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x53,0x83,0xec,0x14; pushl $0x81a7cff; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_137(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $77; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x83,0xc4,0x14,0x5b,0x5d; pushl $0x81a7dce; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_138(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $78; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x53,0x83,0xec,0x10; pushl $0x81a625d; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_139(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $78; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8b,0x5d,0xfc,0xc9,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_140(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $79; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x8213edb; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_141(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $79; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8d,0x65,0xf4,0x5b,0x5e; pushl $0x82140e6; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_142(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $80; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0xba,0x00,0x00,0x00,0x00; pushl $0x82139c9; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_143(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $81; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x80c9fcb; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_144(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $81; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8d,0x65,0xf4,0x5b,0x5e; pushl $0x80cca1c; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_145(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $82; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x80cca25; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_146(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $82; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8d,0x65,0xf4,0x5b,0x5e; pushl $0x80ce69b; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_147(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $83; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x80afce3; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_148(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $83; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8d,0x65,0xf4,0x5b,0x5e; pushl $0x80b33f9; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_149(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $84; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x811cd79; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_150(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $84; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8d,0x65,0xf4,0x5b,0x5e; pushl $0x811d519; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_151(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $85; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x8347b55; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_152(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $85; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8d,0x65,0xf4,0x5b,0x5e; pushl $0x8347d70; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_153(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $86; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x8254a07; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_154(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $86; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8d,0x65,0xf4,0x5b,0x5e; pushl $0x825c542; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_155(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $87; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x83c593f; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_156(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $87; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8d,0x65,0xf4,0x5b,0x5e; pushl $0x83c5a0e; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_157(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $88; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x53,0x83,0xec,0x18,0x8b,0x7d,0x08; pushl $0x83c5cac; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_158(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $88; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x5b,0x5e,0x5f,0x5d,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_159(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $89; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x53,0x83,0xec,0x08; pushl $0x83c5dcb; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_160(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $89; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8b,0x5d,0xfc,0xc9,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_161(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $90; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8b,0x5d,0x08,0x83,0x7b,0x04,0x00; pushl $0x83c5d74; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_162(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $90; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8b,0x5d,0xfc,0xc9,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_163(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $91; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x53,0x83,0xec,0x04; pushl $0x83c5ab1; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_164(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $91; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8b,0x5d,0xfc,0xc9,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_165(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $92; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x53,0x83,0xec,0x10; pushl $0x83c58cd; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_166(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $92; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8b,0x5d,0xfc,0xc9,0xc3; ");
}
__attribute__((naked,used)) static void gameplay_hook_167(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $93; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x8122139; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_168(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $93; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8d,0x65,0xf4,0x5b,0x5e; pushl $0x81222b2; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_169(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $94; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x85d8bbd; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_170(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $94; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8d,0x65,0xf4,0x5b,0x5e; pushl $0x85d91ae; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_171(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $95; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x85d91b7; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_172(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $95; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8d,0x65,0xf4,0x5b,0x5e; pushl $0x85d97b3; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_173(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $96; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x56,0x53; pushl $0x85d97bb; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_174(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $96; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8d,0x65,0xf8,0x5b,0x5e; pushl $0x85d985f; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_175(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $97; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x86cf19d; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_176(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $97; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8d,0x65,0xf4,0x5b,0x5e; pushl $0x86cf26a; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_177(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $98; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x86cf135; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_178(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $98; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8d,0x65,0xf4,0x5b,0x5e; pushl $0x86cf195; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_179(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $99; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x56,0x53; pushl $0x8503f0f; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_180(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $99; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8d,0x65,0xf8,0x5b,0x5e; pushl $0x8503f74; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_181(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $100; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x852cf61; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_182(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $100; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8d,0x65,0xf4,0x5b,0x5e; pushl $0x852d023; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_183(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $101; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x85f8ca3; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_184(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $101; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8d,0x65,0xf4,0x5b,0x5e; pushl $0x85f8dda; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_185(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $102; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x83,0xc4,0x20,0xd9,0x85,0x78,0xfa,0xff,0xff; pushl $0x8178152; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_186(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $103; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8b,0x43,0x14,0xa8,0x02; pushl $0x811d03e; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_187(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $104; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0xc7,0x43,0x04,0x00,0x00,0x00,0x00; pushl $0x83c5d88; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_188(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $105; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x83,0xec,0x0c,0x8b,0x03; pushl $0x85d8f21; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_189(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $106; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x83,0xec,0x0c,0x8b,0x03; pushl $0x85d8f6b; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_190(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $107; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x83,0xec,0x0c,0x8b,0x03; pushl $0x85d8fa1; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_191(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $108; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x83,0xec,0x0c,0x8b,0x03; pushl $0x85d8fd7; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_192(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $109; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x83,0xec,0x0c,0x8b,0x03; pushl $0x85d900d; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_193(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $110; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x83,0xec,0x0c,0x8b,0x03; pushl $0x85d9043; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_194(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $111; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x83,0xec,0x0c,0x8b,0x03; pushl $0x85d951b; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_195(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $112; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x83,0xec,0x0c,0x8b,0x03; pushl $0x85d9565; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_196(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $113; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x83,0xec,0x0c,0x8b,0x03; pushl $0x85d959b; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_197(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $114; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x83,0xec,0x0c,0x8b,0x03; pushl $0x85d95d1; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_198(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $115; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x83,0xec,0x0c,0x8b,0x03; pushl $0x85d9607; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_199(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $116; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x83,0xec,0x0c,0x8b,0x03; pushl $0x85d963d; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_200(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $117; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x83,0xc4,0x10,0x85,0xc0; pushl $0x85fe5e9; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_201(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $118; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x83,0xc4,0x10,0x85,0xc0; pushl $0x85fe658; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_202(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $119; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x89,0xc7,0x83,0xc4,0x10; pushl $0x85fe7cc; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_203(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $120; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x83,0xc4,0x10,0x85,0xc0; pushl $0x85fe7e2; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_204(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $121; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x83,0xc4,0x10,0x85,0xc0; pushl $0x85fe816; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_205(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $122; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x83,0xc4,0x10,0x85,0xc0; pushl $0x85fe840; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_206(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $123; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x83,0xc4,0x10,0x85,0xc0; pushl $0x85fe86f; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_207(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $124; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x83,0xc4,0x10,0x85,0xc0; pushl $0x85fe888; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_208(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $125; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x83,0xc4,0x10,0x85,0xc0; pushl $0x85fe8b5; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_209(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $126; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x89,0xc7,0x83,0xc4,0x10; pushl $0x85fe8d8; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_210(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $127; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x83,0xc4,0x10,0x85,0xc0; pushl $0x85fe8f5; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_211(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $128; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x83,0xc4,0x10,0x85,0xc0; pushl $0x85fe910; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_212(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $129; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x81ab669; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_213(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $129; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8d,0x65,0xf4,0x5b,0x5e; pushl $0x81ac6b5; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_214(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $130; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x89,0x84,0x9a,0xa4,0x01,0x00,0x00; pushl $0x81ac6ab; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_215(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $131; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8b,0x9d,0xb8,0xfc,0xff,0xff; pushl $0x825897d; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_216(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $132; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x83,0xec,0x08,0xff,0xb5,0xac,0xfd,0xff,0xff; pushl $0x82589f2; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_217(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $133; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x83,0xec,0x0c,0x8d,0x75,0x88; pushl $0x8258a38; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_218(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $134; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8d,0x14,0x9b,0xc1,0xe2,0x04; pushl $0x8258cab; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_219(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $135; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0xff,0x85,0xb0,0xfb,0xff,0xff; pushl $0x8258d27; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_220(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $2; pushl $136; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x57,0x56,0x53,0x83,0xec,0x1c; pushl $0x81610f7; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_221(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $133; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x8371bbd; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_222(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $0; pushl $134; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x836137f; ret;");
}
__attribute__((naked,used)) static void gameplay_hook_223(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $133; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3;");
}
__attribute__((naked,used)) static void gameplay_hook_224(void) {
    __asm__ volatile("pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); movl %esp,%edx; pushl %edx; pushl %eax; pushl $1; pushl $134; call gameplay_hook_event; addl $16,%esp; fxrstor (%esp); movl 512(%esp),%esp; popal; popfl; .byte 0x8d,0x65,0xf4,0x5b,0x5e,0x5f,0x5d,0xc3;");
}
