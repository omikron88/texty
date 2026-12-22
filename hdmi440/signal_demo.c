#include "signal_demo.h"
#include <math.h>

_Static_assert(TONE_HZ > 0 && TONE_HZ < SAMPLE_RATE / 2, "TONE_HZ");
_Static_assert(TONE_PEAK >= 0 && TONE_PEAK <= 32767, "TONE_PEAK");

static int16_t sine[2048];
static unsigned phase;

void tone_init(void) {
    for (unsigned i = 0; i < 2048; ++i)
        sine[i] = (int16_t)lround(TONE_PEAK * sin(6.283185307179586 * i / 2048));
    phase = 0;
}

// Fáze je v jednotkách 1/44100 periody. Po sekundě se přesně vrátí na 0.
int16_t tone_next(void) {
    int16_t sample = sine[phase * 2048 / SAMPLE_RATE];
    phase += TONE_HZ;
    if (phase >= SAMPLE_RATE) phase -= SAMPLE_RATE;
    return sample;
}

static uint16_t rgb(unsigned r, unsigned g, unsigned b) {
    return ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3);
}

// Tři bity na řádek, pět řádků na znak.
static const uint8_t glyph[][5] = {
    {7,5,5,5,7}, {2,6,2,2,7}, {7,1,7,4,7}, {7,1,7,1,7}, {5,5,7,1,1},
    {7,4,7,1,7}, {7,4,7,5,7}, {7,1,2,2,2}, {7,5,7,5,7}, {7,5,7,1,7},
    {0,5,2,5,0}, {5,5,7,5,5}, {7,1,2,4,7}, {0,0,0,0,0}
};

static void label(uint16_t p[HEIGHT][WIDTH], int x, const char *s, uint16_t ink) {
    for (; *s; ++s, x += 12) {
        unsigned k = *s == 'x' ? 10 : *s == 'H' ? 11 : *s == 'Z' ? 12 :
                     *s == ' ' ? 13 : *s - '0';
        for (int j = 0; j < 15; ++j)
            for (int i = 0; i < 9; ++i)
                if (glyph[k][j / 3] & (4 >> (i / 3)))
                    p[HEIGHT - 100 + j][x + i] = ink;
    }
}

#define STR_IMPL(x) #x
#define STR(x) STR_IMPL(x)

void draw_pattern(uint16_t p[HEIGHT][WIDTH]) {
    // RGB565: bílá, žlutá, azurová, zelená, purpurová, červená, modrá, černá.
    static const uint16_t bars[] = {
        0xffff, 0xffe0, 0x07ff, 0x07e0, 0xf81f, 0xf800, 0x001f, 0x0000
    };
    for (int y = 0; y < HEIGHT; ++y) {
        for (int x = 0; x < WIDTH; ++x) {
            uint16_t c = rgb(12, 18, 30);
            if (y < HEIGHT - 128) {
                c = bars[x * 8 / WIDTH];
            } else if (y < HEIGHT - 112) {
                c = bars[7 - x * 8 / WIDTH];
            } else if (y >= HEIGHT - 72 && y < HEIGHT - 40) {
                unsigned v = (x * 16 / WIDTH) * 17;
                c = rgb(v, v, v);
            } else if (y >= HEIGHT - 40) {
                // Kontrola ostrosti a škálování, zleva svislé, šachovnice, vodorovné.
                int n = x < WIDTH/4 ? x : x < WIDTH/2 ? x + y : x < 3*WIDTH/4 ? (x + 2*y) / 2 : y;
                c = (n & 1) ? 0xffff : 0;
            }
            if (x == 0 || x == WIDTH-1 || y == 0 || y == HEIGHT-1) c = 0xffff;
            p[y][x] = c;
        }
    }
    label(p, WIDTH/2 - 134, VIDEO_LABEL, 0xffff);
    label(p, WIDTH/2 + 50, STR(TONE_HZ) "HZ", rgb(72, 235, 206));
    for (int y = HEIGHT - 103; y < HEIGHT - 82; ++y) p[y][WIDTH/2 + 26] = rgb(79, 94, 110);
}
