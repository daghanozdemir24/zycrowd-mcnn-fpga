# model.bin Biçimi (ZC_FORMAT_VERSION 0x0100)

`model.bin`, Python (üretici), HLS testbench ve Cortex-A9 bare-metal yazılımı (tüketiciler) arasındaki tek ikili sözleşmedir. Tanım kaynağı `zc_contract/include/model_format.h`, Python aynası `zc_quant/fmt.py`. Tüm alanlar little-endian, tüm bölümler 64 bayt hizalıdır.

## Dosya yerleşimi

| Aralık (bayt) | İçerik |
| :--- | :--- |
| `[0, 64)` | `zc_model_header_t` |
| `[64, 896)` | `zc_layer_desc_t[13]` (indeks = `zc_layer_e`) |
| `[896, 896 + blob_bytes)` | Blob: her PL katmanı için ağırlık bloğu + q bloğu, ardından F katmanının fuse blokları |

CRC32 (zlib ile aynı) `[desc_off, blob_off + blob_bytes)` üzerinden hesaplanır ve header'daki `crc32` alanına yazılır.

## Header (64 B, `"<IHHHHBBHIIII8I"`)

| Ofset | Alan | Tip | Değer / Anlam |
| ---: | :--- | :--- | :--- |
| 0 | `magic` | u32 | `0x4E4E434D` ("MCNN") |
| 4 | `version` | u16 | `0x0100` |
| 6 | `n_layers` | u16 | 13 |
| 8 | `in_w` | u16 | 160 |
| 10 | `in_h` | u16 | 120 |
| 12 | `tn` | u8 | 8 |
| 13 | `tm` | u8 | 8 |
| 14 | `density_scale` | u16 | 100 |
| 16 | `desc_off` | u32 | 64 |
| 20 | `blob_off` | u32 | 896 |
| 24 | `blob_bytes` | u32 | blob uzunluğu (64'ün katı) |
| 28 | `crc32` | u32 | CRC32 |
| 32 | `reserved[8]` | u32 | 0 |

## Katman tanımlayıcısı (64 B, `"<8B4H2I3I2BH2f4I"`)

| Ofset | Alan | Tip | Anlam |
| ---: | :--- | :--- | :--- |
| 0 | `column` | u8 | 0 = L, 1 = M, 2 = S, 3 = fuse |
| 1 | `index` | u8 | 0..12 (dizideki konumla aynı) |
| 2 | `k` | u8 | 3 / 5 / 7 / 9 (F: 1) |
| 3 | `flags` | u8 | bit0 POOL, bit1 RELU, bit2 X8IN, bit3 PSONLY |
| 4 | `kx_step` | u8 | 1 (x8: 8) |
| 5 | `kx_taps` | u8 | K (x8: ⌈K/8⌉) |
| 6 | `pad_in` | u8 | K//2 |
| 7 | `pad_out` | u8 | sonraki katmanın K//2, sütunun son katmanında 0 |
| 8 | `cin_pad` | u16 | 8'e dolgulu giriş kanalı (x8: 8) |
| 10 | `cout_pad` | u16 | 8'e dolgulu çıkış kanalı |
| 12 | `w` | u16 | konvolüsyon çıkış genişliği (pool öncesi) |
| 14 | `h` | u16 | konvolüsyon çıkış yüksekliği (pool öncesi, çift) |
| 16 | `in_stride` | u32 | giriş düzlemi satır uzunluğu (word) |
| 20 | `out_stride` | u32 | çıkış düzlemi satır uzunluğu (word) |
| 24 | `w_off` | u32 | ağırlık bloğu ofseti (F: float32[32]) |
| 28 | `w_bytes` | u32 | `cout_pad/8 · taps · 64` (F: 128) |
| 32 | `q_off` | u32 | int32 bias[cout_pad] + uint32 mq[cout_pad] (F: float32 bias) |
| 36 | `in_slot` | u8 | giriş DDR slotu |
| 37 | `out_slot` | u8 | çıkış DDR slotu |
| 38 | `reserved0` | u16 | 0 |
| 40 | `s_in` | f32 | giriş ölçeği (hata ayıklama) |
| 44 | `s_out` | f32 | çıkış ölçeği |
| 48 | `reserved[4]` | u32 | 0 |

## Gri MCNN için üretilen tanımlayıcılar (160×120)

| Ad | k | flags | cin_pad | cout_pad | w×h | in_stride | out_stride | pad in/out | slot | taps | w_bytes |
| :--- | ---: | :--- | ---: | ---: | :--- | ---: | ---: | :--- | :--- | ---: | ---: |
| L1 | 9 | POOL RELU X8IN | 8 | 16 | 160×120 | 168 | 86 | 4/3 | 0→1 | 18 | 2.304 |
| L2 | 7 | POOL RELU | 16 | 32 | 80×60 | 86 | 46 | 3/3 | 1→2 | 98 | 25.088 |
| L3 | 7 | RELU | 32 | 16 | 40×30 | 46 | 46 | 3/3 | 2→1 | 196 | 25.088 |
| L4 | 7 | RELU | 16 | 8 | 40×30 | 46 | 40 | 3/0 | 1→5 | 98 | 6.272 |
| M1 | 7 | POOL RELU X8IN | 8 | 24 | 160×120 | 168 | 84 | 3/2 | 0→1 | 7 | 1.344 |
| M2 | 5 | POOL RELU | 24 | 40 | 80×60 | 84 | 44 | 2/2 | 1→2 | 75 | 24.000 |
| M3 | 5 | RELU | 40 | 24 | 40×30 | 44 | 44 | 2/2 | 2→1 | 125 | 24.000 |
| M4 | 5 | RELU | 24 | 16 | 40×30 | 44 | 40 | 2/0 | 1→6 | 75 | 9.600 |
| S1 | 5 | POOL RELU X8IN | 8 | 24 | 160×120 | 168 | 82 | 2/1 | 0→1 | 5 | 960 |
| S2 | 3 | POOL RELU | 24 | 48 | 80×60 | 82 | 42 | 1/1 | 1→2 | 27 | 10.368 |
| S3 | 3 | RELU | 48 | 24 | 40×30 | 42 | 42 | 1/1 | 2→1 | 54 | 10.368 |
| S4 | 3 | RELU | 24 | 16 | 40×30 | 42 | 40 | 1/0 | 1→7 | 27 | 3.456 |
| F | 1 | PSONLY RELU | 32 | 1 | 40×30 | – | – | – | 5,6,7→PS | – | 128 |

Rastgele bring-up modeli için toplam dosya boyutu 146.240 bayttır. Değerler `python -m zc_verify.check_model artifacts/model/model.bin` ile yazdırılabilir.

## Bloklar

- **Ağırlık (PL katmanı):** `W[Cout,Cin,K,K]` → Cin ve Cout 8'e dolgulanır → `(G, Tm, Hc, Tn, Ky, Kx)` → `(G, Ky, Kx, Hc, Tm, Tn)` sırasına transpoze → düzleştirilir. Her 8 bayt, bir çıkış lane'inin 8 giriş kanalıdır (kanal 0 en düşük bayt). HLS kelime `i`'yi lane `i % 8`, adres `i / 8 = g·taps + t`'ye yazar.
- **Ağırlık (x8 katmanı):** `W'[co][j][ky][kxi] = W[co][0][ky][8·kxi + j]` (`8·kxi + j ≥ K` ise 0); Cin = 8, Kx = ⌈K/8⌉, Hc = 1.
- **q bloğu:** `int32 bias[cout_pad]` ardından `uint32 mq[cout_pad]`, `mq = (sh << 16) | m`. Dolgu kanallarında bias = 0, mq = `(1<<16) | 2^14`.
- **F:** `float32 w_eff[32]` (ilk 30 geçerli, `w_eff[c] = w_fuse[c] · s_out(sütun(c))`), ardından 64 bayta dolgulu `float32 bias`. F'de `cin_pad = 32` kanal değil, bu dizinin uzunluğudur (`ZC_FUSE_W_LEN`). `flags` içinde `RELU` varsa PS her piksel değerini `max(0, ·)` ile kırpar (orijinal MCNN gibi); bayrak yoksa (eski dosyalar) kırpma yapılmaz.

## DDR öznitelik haritası düzeni (NCHW8c)

Her 8 kanallık grup ayrı bir düzlemdir; düzlem `rows × stride` adet 64-bit word içerir ve dolgu sıfırdır. Düzlem `g`, satır `r`, sütun `c`, kanal `ch` için bayt adresi:

```
slot_base + ((g * rows + r) * stride + c) * 8 + (ch % 8)
```

`conv_engine` çıkış düzlemlerinin tamamını (dolgu dahil) yazar. x8 tamponu tek düzlemdir: `x8[Y][X][j] = gp[Y][X + j]`, `gp` = 4 piksel sıfır dolgulu gri (sağda +7 sıfır), boyut 128 × 168 word.

## Requant

```
y = clamp(((min(max(acc, 0), 2^24 - 1) * m + 2^(sh - 1)) >> sh), 0, 255)
```

Max-pool requant'tan sonra UINT8 üzerinde yapılır; requant monoton olduğu için sonuç "önce pool, sonra requant" ile aynıdır.
