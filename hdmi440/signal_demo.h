#pragma once
#include <stdint.h>

// Zde měňte tón. Nula v TONE_PEAK ztlumí oba kanály.
#define TONE_HZ 440
#define TONE_PEAK 3277  // přibližně -20 dBFS
#define SAMPLE_RATE 48000
#ifndef VIDEO_HZ
#define VIDEO_HZ 50
#endif
#if VIDEO_HZ == 50
#define WIDTH 360
#define HEIGHT 288
#define VIDEO_LABEL "720x576 50HZ"
#define TIMING dvi_timing_720x576p_50hz
#define PIXEL_HZ 27000000
#elif VIDEO_HZ == 60
#define WIDTH 320
#define HEIGHT 240
#define VIDEO_LABEL "640x480 60HZ"
#define TIMING dvi_timing_640x480p_60hz
#define PIXEL_HZ 25200000
#else
#error "VIDEO_HZ must be 50 or 60"
#endif

void draw_pattern(uint16_t pixels[HEIGHT][WIDTH]);
void tone_init(void);
int16_t tone_next(void);
