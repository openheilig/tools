/* Emit a private font cache using the owned LGP FreeType ABI.
 * LGP 83BBDAC / 80540D0 / 80547F2 / 8054A98: 21 ppem, fitted metrics,
 * bitmap emboldening and gray-alpha upload. */
#include <inttypes.h>
#include <stdio.h>
#include <ft2build.h>
#include FT_FREETYPE_H
#include FT_GLYPH_H
#include FT_BITMAP_H
#include <string.h>

static int glyph_alpha(FT_Library library, FT_Face face, FT_UInt glyph,
        int strength, int top, unsigned width, unsigned rows) {
    if (FT_Load_Glyph(face, glyph, FT_LOAD_RENDER)) return 0;
    FT_GlyphSlot slot = face->glyph;
    FT_Bitmap *bitmap = &slot->bitmap;
    if (bitmap->width && bitmap->rows && (FT_GlyphSlot_Own_Bitmap(slot)
        || FT_Bitmap_Embolden(library, bitmap, strength, strength))) return 0;
    int start = top - slot->bitmap_top;
    if (start < 0 || (unsigned)start > rows || bitmap->rows > rows - (unsigned)start
        || bitmap->width > width || (bitmap->width && (bitmap->pixel_mode != FT_PIXEL_MODE_GRAY
        || bitmap->pitch < (int)bitmap->width))) return 0;
    // GL filters color as well as coverage: bitmap pixels have white RGB,
    // including zero ink; the surrounding upload slot has black RGB.
    printf("%u,%d,%u,\"", bitmap->width, start, bitmap->rows);
    unsigned char alpha[64 * 64] = {0};
    for (unsigned y = 0; y < bitmap->rows; ++y)
        memcpy(alpha + ((unsigned)start + y) * width, bitmap->buffer + y * bitmap->pitch, bitmap->width);
    static const char hex[] = "0123456789abcdef";
    for (unsigned i = 0; i < width * rows; ++i) {
        putchar(hex[alpha[i] >> 4]);
        putchar(hex[alpha[i] & 15]);
    }
    return !ferror(stdout);
}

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
        || FT_Request_Size(face, &request) || face->num_glyphs > 512) {
        fputs("requires an owned LGP TrueType face with at most 512 glyphs\n", stderr);
        return 1;
    }
    int height = (face->size->metrics.height + 63) >> 6;
    float weight = 0.008 * height;
    int strength = (int)(weight + 0.5f);
    int top = (FT_MulFix(face->bbox.yMax, face->size->metrics.y_scale) + 63) >> 6;
    int right_edge = (FT_MulFix(face->bbox.xMax, face->size->metrics.x_scale) + 63) >> 6;
    int bottom = FT_MulFix(face->bbox.yMin, face->size->metrics.y_scale) >> 6;
    int left = FT_MulFix(face->bbox.xMin, face->size->metrics.x_scale) >> 6;
    // Bound the upload independently of the rounded logical glyph advance.
    int padding = 3 + (int)weight + (weight > (int)weight);
    int width = right_edge - left + padding, rows = top - bottom + padding;
    if (width < 3 || width > 64 || rows < 4 || rows > 64 || height < 1 || height > 256) {
        fputs("font slot dimensions are outside the LGP tooltip format\n", stderr);
        return 2;
    }
    printf("{\"schema\":3,\"height\":%d,\"slot\":[%d,%d],\"glyphs\":{", height, width, rows);
    FT_UInt id;
    const char *delimiter = "";
    unsigned glyph_count = 0;
    for (FT_ULong c = FT_Get_First_Char(face, &id); id; c = FT_Get_Next_Char(face, c, &id)) {
        if (c > 0x10ffff || ++glyph_count > 512) {
            fputs("font character map exceeds the cache format\n", stderr);
            return 2;
        }
        FT_Glyph glyph;
        FT_BBox box;
        if (FT_Load_Glyph(face, id, FT_LOAD_DEFAULT) || FT_Get_Glyph(face->glyph, &glyph)) {
            fputs("cannot load a mapped glyph\n", stderr);
            return 2;
        }
        FT_Glyph_Get_CBox(glyph, FT_GLYPH_BBOX_GRIDFIT, &box);
        long right = (box.xMax + 63) >> 6;
        long advance = (face->glyph->advance.x + 63) >> 6;
        long ink_width = right + strength + 2;
        printf("%s\"%lu\":[%ld,%ld,", delimiter, c, ink_width,
            (right > advance ? right : advance) + strength);
        delimiter = ",";
        FT_Done_Glyph(glyph);
        if (ink_width < 2 || ink_width > width
            || !glyph_alpha(library, face, id, (int)(64.0f * weight), top, width, rows)) {
            fputs("cannot reproduce raster slot for mapped glyph\n", stderr);
            return 2;
        }
        printf("\"]");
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
