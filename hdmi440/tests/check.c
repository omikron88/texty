// Spustitelné na PC bez Pico SDK. Výstup je RGB565, viz README.
#include "signal_demo.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <math.h>

static uint16_t screen[HEIGHT][WIDTH];

int main(void) {
    draw_pattern(screen);
    assert(screen[50][20] == 0xffff && screen[50][WIDTH-20] == 0);
    assert(screen[50][WIDTH*11/16] == 0xf800 && screen[50][WIDTH*13/16] == 0x001f);
    assert(screen[50][WIDTH*7/16] == 0x07e0);
    assert(screen[HEIGHT-25][100] != screen[HEIGHT-24][100]);
    tone_init();
    int prev = 0, cycles = 0, peak = 0;
    for (int i = 0; i < SAMPLE_RATE; ++i) {
        int sample = tone_next();
        double ideal = TONE_PEAK * sin(6.283185307179586 * i * TONE_HZ / SAMPLE_RATE);
        assert(fabs(sample - ideal) <= TONE_PEAK * 0.0031 + 0.51);
        if (prev <= 0 && sample > 0) ++cycles;
        if (abs(sample) > peak) peak = abs(sample);
        prev = sample;
    }
    assert(tone_next() == 0);
    if (TONE_PEAK) assert(cycles == TONE_HZ);
    fprintf(stderr, "%d Hz, peak %d, %dx%d RGB565\n", cycles, peak, WIDTH, HEIGHT);
    return fwrite(screen, sizeof screen, 1, stdout) == 1 ? 0 : 1;
}
