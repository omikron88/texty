# HDMI 440 Hz pro Waveshare RP2350-PiZero

Barevné pruhy, stupnice šedi, vzory pro kontrolu ostrosti a nepřetržitý sinusový tón do obou kanálů. Zvuk jde po stejném kabelu jako obraz. Není potřeba SD karta ani úprava desky.

| Soubor | HDMI (progresivně) | Pole RGB565 | Pixelový takt | Takt RP2350B | Vzorků L+R za snímek |
|---|---|---|---|---|---|
| hdmi440_50hz.uf2 | 720 × 576 při 50 Hz | 360 × 288 | 27 MHz | 270 MHz | 882 |
| hdmi440_60hz.uf2 | 640 × 480 při 60 Hz | 320 × 240 | 25,2 MHz | 252 MHz | 735 |

Oba režimy používají **přetaktování nad jmenovitých 150 MHz** a nastavují napětí jádra na 1,20 V. Stabilita závisí na konkrétním čipu, napájení i teplotě. Nahrání přepíše původní program ve flash. Chcete-li se k němu vrátit, nejdřív si zajistěte jeho zálohu.

## První spuštění

1. Připojte desku přes micro HDMI přímo k televizoru nebo monitoru s podporou zvuku přes HDMI. Zvolte odpovídající vstup a ztlumte hlasitost.
2. Držte BOOT, připojte datovým kabelem hlavní USB-C k počítači a BOOT uvolněte. Pokud už je deska napájená, držte BOOT, krátce stiskněte RESET a pak uvolněte BOOT.
3. Na nově zobrazený USB disk zkopírujte **jeden** vybraný soubor UF2. Po restartu disk zmizí. Pro změnu režimu krok zopakujte s druhým souborem.
4. Porovnejte obraz s příslušným souborem preview_50hz.png nebo preview_60hz.png. V nabídce přijímače ověřte vstupní frekvenci a pomalu přidejte hlasitost. Zvuk je 16bitový LPCM, 44,1 kHz, špička přibližně −20 dBFS.

Při potížích s 576p50 zkuste 480p60 a krátký kabel. Mnoho počítačových monitorů nepřijímá 50 Hz. Při chybějícím zvuku zkuste TV s reproduktory, bez redukce na DVI a bez režimu DVI na vstupu. Demo nečte EDID, nepřepíná režim automaticky a nevytváří USB sériový port. Poměr stran je v obou případech 4∶3. U 576p proto může TV náhled mírně roztáhnout na šířku.

## Kde začít s úpravami

- V souboru `signal_demo.h` změňte `TONE_HZ` na celé číslo v rozsahu 1 až 22049. Hodnota `TONE_PEAK` určuje amplitudu, 0 znamená ticho. Po změně znovu sestavte projekt.
- Funkce `draw_pattern()` v `signal_demo.c` vykreslí obraz jednou při startu. Pro vlastní grafiku pište do `p[y][x]` pomocí `rgb(r, g, b)` se složkami 0 až 255. Každý bod se zobrazí jako 2 × 2 pixely. Obrázek zabere 207 360 nebo 153 600 bajtů.
- Funkce `tone_next()` generuje jeden vzorek. Ve `fill_audio()` v `main.c` můžete levému a pravému kanálu přiřadit rozdílné hodnoty. Neměňte samotný SAMPLE_RATE bez úpravy časování a stavových bitů zvuku.
- Jádro 0 doplňuje zvukový buffer a předává ukazatele na řádky. Jádro 1 kóduje obraz a obsluhuje přerušení DMA. Pro plynulé video nenechávejte jádro 0 dlouho čekat při výpočtu nové grafiky.

## Sestavení

Ověřeno s Raspberry Pi Pico SDK 2.2.0, Arm GNU Toolchain 14.2.1, picotool 2.2.0, CMake 3.31 a Ninja. Potřebujete i Python 3 a běžný hostitelský překladač C/C++ pro pioasm. PicoDVI je přibaleno. V terminálu v adresáři s CMakeLists.txt spusťte následující příkazy po nastavení cesty k rozbalenému [Pico SDK](https://github.com/raspberrypi/pico-sdk/tree/2.2.0).

```sh
cmake -S . -B build -G Ninja -DPICO_SDK_PATH=/cesta/k/pico-sdk -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel
```

Obě nová UF2 najdete v adresáři `build`. Pro samostatný cíl použijte například `cmake --build build --target hdmi440_50hz`. Sestavujte s optimalizací Release. Pokud SDK nenajde picotool, může ho při prvním sestavení stáhnout a sestavit ze zdrojů.

Samostatný test obrazce a generátoru na PC s GCC (bez SDK) pro výchozí tón spustíte takto. Pro druhý režim změňte 50 na 60.

```sh
gcc -O2 -DVIDEO_HZ=50 -I. signal_demo.c tests/check.c -lm -o check
./check > screen.rgb565
```

## Časování a zapojení

- 576p50 používá `dvi_timing_720x576p_50hz`. Včetně zatemnění je to 864 × 625 bodů. 27 000 000 / (864 × 625) = 50 Hz. HDMI VIC 17, N = 6272, CTS = 30000.
- 480p60 používá `dvi_timing_640x480p_60hz`. 25 200 000 / (800 × 525) = 60 Hz. HDMI VIC 1, N = 6272, CTS = 28000.
- PIO0 se základnou GPIO 16 řídí D0 na GPIO 36/37, D1 na 34/35 a D2 na 32/33. PWM generuje hodinový pár na 38/39. HSTX se nepoužívá. Přenos zabírá tři stavové automaty PIO0, šest kanálů DMA a DMA_IRQ_0.

[Schéma desky](https://files.waveshare.com/wiki/RP2350-PiZero/RP2350-PiZero.pdf) · [Waveshare](https://www.waveshare.com/wiki/RP2350-PiZero) · [Referenční projekt pro tuto desku](https://github.com/fruit-bat/pico-zxspectrum/blob/main/docs/ZxSpectrumRP2350PiZero.md)

Přibalená knihovna vychází z [fruit-bat/PicoDVI, větev audio](https://github.com/fruit-bat/PicoDVI/tree/7ecd692ffab903f5a70aeb4b50fc493ab638657a/software/libdvi) od Luka Wrena s podporou zvuku od ikjordan. Místní úpravy zahrnují 64bitové masky PIO, nastavení platnosti PCM, přesné dávkování vzorků, inicializaci prvního paketu a pravidelné vysílání ACR a InfoFrames. Licenční texty jsou v `third_party`.

Oba soubory UF2 byly sestaveny a zkontrolovány nástrojem picotool. Při softwarové kontrole jedné sekundy paketů obou režimů vyšlo 44 100 stereo vzorků a 440 period. Náhledy pocházejí z framebufferu. Výstup na fyzické desce a kompatibilita s konkrétním přijímačem nebyly ověřeny.
