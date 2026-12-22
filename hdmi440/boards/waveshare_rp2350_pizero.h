#ifndef WAVESHARE_RP2350_PIZERO_H
#define WAVESHARE_RP2350_PIZERO_H

#ifndef __ASSEMBLER__
pico_board_cmake_set(PICO_PLATFORM, rp2350)
#endif
#define WAVESHARE_RP2350_PIZERO 1
#define PICO_RP2350A 0
#define PICO_BOOT_STAGE2_CHOOSE_W25Q080 1
// 252 MHz / 6 = 42 MHz (60 Hz), 270 MHz / 6 = 45 MHz (50 Hz)
#define PICO_FLASH_SPI_CLKDIV 6
#ifndef __ASSEMBLER__
pico_board_cmake_set_default(PICO_FLASH_SIZE_BYTES, (16 * 1024 * 1024))
#endif
#define PICO_FLASH_SIZE_BYTES (16 * 1024 * 1024)
#ifndef __ASSEMBLER__
pico_board_cmake_set_default(PICO_RP2350_A2_SUPPORTED, 1)
#endif
#define PICO_RP2350_A2_SUPPORTED 1
#endif
