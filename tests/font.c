#include <ft2build.h>
#include FT_FREETYPE_H
#include <stdio.h>

// AArch64 Bionic's static executable TLS block must be aligned to 64 bytes.
// Use a per-thread library as required when rendering without a shared lock.
_Alignas(64) static _Thread_local FT_Library library;

int main(int argc, char **argv) {
    FT_Face face;
    if (argc != 2 || FT_Init_FreeType(&library)) return 1;
    if (FT_New_Face(library, argv[1], 0, &face)) {
        FT_Done_FreeType(library);
        return 2;
    }
    unsigned ink = 0;
    if (!FT_Set_Pixel_Sizes(face, 0, 32) && FT_Get_Char_Index(face, 'A') &&
        !FT_Load_Char(face, 'A', FT_LOAD_RENDER)) {
        const FT_Bitmap *image = &face->glyph->bitmap;
        if (image->pixel_mode == FT_PIXEL_MODE_GRAY && image->pitch >= (int)image->width) {
            for (unsigned y = 0; y < image->rows; ++y)
                for (unsigned x = 0; x < image->width; ++x)
                    ink += image->buffer[y * image->pitch + x];
        }
        printf("FreeType %d.%d.%d %s glyph A %ux%u coverage %u\n",
               FREETYPE_MAJOR, FREETYPE_MINOR, FREETYPE_PATCH, face->family_name,
               image->width, image->rows, ink);
    }
    FT_Done_Face(face);
    FT_Done_FreeType(library);
    return ink ? 0 : 3;
}
