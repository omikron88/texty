#include "pico/stdlib.h"
#include "pico/multicore.h"
#include "hardware/clocks.h"
#include "hardware/dma.h"
#include "hardware/vreg.h"
#include "dvi.h"
#include "signal_demo.h"

#if !PICO_RP2350 || PICO_RP2350A || !PICO_PIO_USE_GPIO_BASE
#error "Required: RP2350B, PICO_PIO_USE_GPIO_BASE=1"
#endif

static struct dvi_inst hdmi;
static _Alignas(4) uint16_t screen[HEIGHT][WIDTH];
static audio_sample_t pcm[1024];  // délka musí být mocnina dvou

// Jádro 1 kóduje vždy WIDTH pixelů RGB565 do 2 × WIDTH symbolů na kanál.
// Přerušení DMA posílá každý řádek dvakrát a vkládá zvukové pakety.
static void video_core(void) {
    dvi_register_irqs_this_core(&hdmi, DMA_IRQ_0);
    dvi_start(&hdmi);
    dvi_scanbuf_main_16bpp(&hdmi);
}

static void fill_audio(void) {
    audio_ring_t *ring = &hdmi.audio_ring;
    // false omezuje zápis na souvislý úsek před koncem bufferu.
    uint32_t count = get_write_size(ring, false);
    audio_sample_t *out = get_write_pointer(ring);
    for (uint32_t i = 0; i < count; ++i) {
        int16_t value = tone_next();
        out[i].channels[0] = value;
        out[i].channels[1] = value;
    }
    __dmb();  // zveřejnit index až po zápisu všech vzorků
    increase_write_pointer(ring, count);
}

int main(void) {
    draw_pattern(screen);
    tone_init();

    // PIO posílá jeden bit za takt. Přetaktování na 270 nebo 252 MHz.
    hdmi.timing = &TIMING;
    vreg_set_voltage(VREG_VOLTAGE_1_20);
    sleep_ms(10);
    set_sys_clock_khz(hdmi.timing->bit_clk_khz, true);

    hdmi.ser_cfg = (struct dvi_serialiser_cfg) {
        .pio = pio0,
        .sm_tmds = {0, 1, 2},
        .pins_tmds = {36, 34, 32},  // D0, D1, D2; vždy + a následující −
        .pins_clk = 38,             // PWM na GPIO 38/39
        .invert_diffpairs = false
    };
    if (pio_set_gpio_base(pio0, 16) != PICO_OK) panic("PIO GPIO base");
    dvi_init(&hdmi, next_striped_spin_lock_num(), next_striped_spin_lock_num());

#if SAMPLE_RATE == 44100
    enum { N = 6272 };
#elif SAMPLE_RATE == 48000
    enum { N = 6144 };
#else
    #error "Unsupported sample rate"
#endif

    enum { CTS = (1ULL * PIXEL_HZ * N) / (128ULL * SAMPLE_RATE) };
    _Static_assert(1ULL * PIXEL_HZ * N ==
               128ULL * CTS * SAMPLE_RATE,
               "HDMI audio clock");
    dvi_audio_sample_buffer_set(&hdmi, pcm, count_of(pcm));
    dvi_set_audio_freq(&hdmi, SAMPLE_RATE, CTS, N);
    fill_audio();

    // Posíláme pouze ukazatele do stálého framebufferu. Vrácený ukazatel
    // slouží jako signál, že můžeme přidat další řádek.
    unsigned y = 0;
    for (; y < 5; ++y) {
        uint16_t *line = screen[y];
        queue_add_blocking(&hdmi.q_colour_valid, &line);
    }
    multicore_launch_core1(video_core);
    while (true) {
        uint16_t *line;
        queue_remove_blocking(&hdmi.q_colour_free, &line);
        line = screen[y];
        queue_add_blocking(&hdmi.q_colour_valid, &line);
        if (++y == HEIGHT) y = 0;
        fill_audio();
    }
}
