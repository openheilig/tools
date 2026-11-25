/* Emit a private data-only metrics cache using the owned LGP FreeType ABI.
 * LGP 83BBDAC / 80540D0 / 80547F2: nominal 21 ppem, grid-fitted
 * outline CBox, rounded synthetic weight and default fitted kerning. */
#include <inttypes.h>
#include <stdio.h>
#include <ft2build.h>
#include FT_FREETYPE_H
#include FT_GLYPH_H

int main(int argc, char **argv) {
    FT_Library library;
    FT_Face face;
    FT_Size_RequestRec request = {FT_SIZE_REQUEST_TYPE_NOMINAL, 0, 21 * 64, 72, 72};
    if (argc != 2 || FT_Init_FreeType(&library)) {
        fputs("usage: lgp_font_metrics owned-font.ttf\n", stderr);
        return 1;
    }
    FT_Int major, minor, patch;
    FT_Library_Version(library, &major, &minor, &patch);
    if (major != 2 || minor != 3 || patch != 6) {
        fputs("requires the matching owned LGP FreeType 2.3.6 library\n", stderr);
        return 1;
    }
    if (FT_New_Face(library, argv[1], 0, &face)
        || FT_Request_Size(face, &request) || face->num_glyphs > 4096) {
        fputs("requires an owned LGP TrueType face with at most 4096 glyphs\n", stderr);
        return 1;
    }
    int height = (face->size->metrics.height + 63) >> 6;
    int strength = (int)(0.008 * height + 0.5);
    printf("{\"schema\":1,\"height\":%d,\"glyphs\":{", height);
    FT_UInt id;
    const char *delimiter = "";
    for (FT_ULong c = FT_Get_First_Char(face, &id); id; c = FT_Get_Next_Char(face, c, &id)) {
        FT_Glyph glyph;
        FT_BBox box;
        if (FT_Load_Glyph(face, id, FT_LOAD_DEFAULT) || FT_Get_Glyph(face->glyph, &glyph)) {
            fputs("cannot load a mapped glyph\n", stderr);
            return 2;
        }
        FT_Glyph_Get_CBox(glyph, FT_GLYPH_BBOX_GRIDFIT, &box);
        long right = (box.xMax + 63) >> 6;
        long advance = (face->glyph->advance.x + 63) >> 6;
        printf("%s\"%lu\":[%ld,%ld]", delimiter, c, right + strength + 2,
            (right > advance ? right : advance) + strength);
        delimiter = ",";
        FT_Done_Glyph(glyph);
    }
    printf("},\"kerning\":{");
    delimiter = "";
    for (FT_ULong c = FT_Get_First_Char(face, &id); id; c = FT_Get_Next_Char(face, c, &id)) {
        FT_UInt next;
        for (FT_ULong d = FT_Get_First_Char(face, &next); next; d = FT_Get_Next_Char(face, d, &next)) {
            FT_Vector kern;
            if (FT_Get_Kerning(face, id, next, FT_KERNING_DEFAULT, &kern)) {
                fputs("cannot read fitted kerning\n", stderr);
                return 3;
            }
            int adjustment = (kern.x + 63) >> 6;
            if (adjustment) {
                printf("%s\"%" PRIu64 "\":%d", delimiter, (uint64_t)c * 0x110000 + d, adjustment);
                delimiter = ",";
            }
        }
    }
    puts("}}");
    FT_Done_Face(face);
    FT_Done_FreeType(library);
    return fflush(stdout) || ferror(stdout) ? 4 : 0;
}
