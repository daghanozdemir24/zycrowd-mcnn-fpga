# ZyCrowd Değişken ve Sembol Sözlüğü (v0.7.0)

Proje genelindeki kritik sabitler, değişkenler ve veri yapıları. Aynı satırda birden fazla dosya geçiyorsa bu semboller **birebir aynı değerde** kalmak zorundadır. Python ↔ C eşitliği `zc_verify/tests/test_contract_layout.py` ile otomatik denetlenir. Bir değer değiştiğinde bu tablo, `model_format.h` ve `zc_quant/fmt.py` aynı commit'te güncellenir.

## 1. Sözleşme kimliği ve dosya yerleşimi

| Değişken/Sembol Adı | Dosya(lar) | Tip / Değer | Görevi ve Donanım/Algoritma Nedeni |
| :--- | :--- | :--- | :--- |
| `ZC_MAGIC` | `model_format.h`, `zc_quant/fmt.py` | uint32 / `0x4E4E434D` ("MCNN") | `model.bin` kimliği; yanlış dosyanın PL'ye verilmesini engeller |
| `ZC_FORMAT_VERSION` | `model_format.h`, `fmt.py` | uint16 / `0x0100` | Sözleşme sürümü; alan değişince artırılır, eski ELF yeni dosyayı reddeder |
| `ZC_N_LAYERS` | `model_format.h`, `fmt.py` | `13` | 12 PL konvolüsyonu + 1 PS fuse tanımlayıcısı |
| `ZC_N_PL_LAYERS` | `model_format.h`, `fmt.py` | `12` | PL'de `conv_engine` ile çalışan katman sayısı (L1..S4) |
| `ZC_ALIGN` | `model_format.h`, `fmt.py`, `zc_memmap.h` (`ZC_BUF_ALIGN`) | `64` bayt | Bölüm/tampon hizalaması; Cortex-A9 32 B cache satırının katı, m_axi burst dostu |
| `ZC_HDR_BYTES`, `ZC_DESC_BYTES` | `model_format.h`, `fmt.py` | `64`, `64` bayt | Header ve tanımlayıcı boyutu (`_Static_assert` + `struct.calcsize`) |
| `ZC_DESC_OFF` | `model_format.h`, `fmt.py` | `64` | İlk tanımlayıcının dosya ofseti |
| `ZC_BLOB_OFF` | `model_format.h`, `fmt.py` | `896` (= 64 + 13·64) | Ağırlık/requant/fuse bloklarının başlangıcı |
| `ZC_MODEL_MAX_BYTES` | `model_format.h`, `fmt.py`, `zc_memmap.h` (`MODEL_MAX_BYTES`) | `0x40000` (256 KB) | `MODEL_BASE` alanı; gri MCNN ≈ 146 KB |
| `HDR_FMT` | `fmt.py` | `"<IHHHHBBHIIII8I"` | `zc_model_header_t` için `struct` biçimi |
| `DESC_FMT` | `fmt.py` | `"<8B4H2I3I2BH2f4I"` | `zc_layer_desc_t` için `struct` biçimi |
| `zc_model_header_t` | `model_format.h`, `fmt.ModelHeader` | 64 B struct | magic, version, n_layers, in_w, in_h, tn, tm, density_scale, desc_off, blob_off, blob_bytes, crc32, reserved[8] |
| `zc_layer_desc_t` | `model_format.h`, `fmt.LayerDesc` | 64 B struct | column, index, k, flags, kx_step, kx_taps, pad_in, pad_out, cin_pad, cout_pad, w, h, in_stride, out_stride, w_off, w_bytes, q_off, in_slot, out_slot, reserved0, s_in, s_out, reserved[4] |
| `crc32` (alan) / `ZC_CRC32_*` | `model_format.h`, `zc_crc32.h/.c`, `golden.check_blob` | poly `0xEDB88320`, init/xorout `0xFFFFFFFF` | `[desc_off, blob_off+blob_bytes)` bütünlüğü; Python `zlib.crc32` ile aynı |
| `MODEL_BIN_NAME`, `PARAMS_H_NAME`, `PARAMS_ARRAY` | `zc_quant/export.py` | `model.bin`, `model_params.h`, `zc_model_bin` | Üretilen dosya adları ve C dizi adı (`zc_ps_app` gömülü model) |

## 2. Ağ, giriş ve algoritma sabitleri

| Değişken/Sembol Adı | Dosya(lar) | Tip / Değer | Görevi ve Donanım/Algoritma Nedeni |
| :--- | :--- | :--- | :--- |
| `IMG_W` / `ZC_IMG_W` | `zc_ml/config.py`, `model_format.h`, `fmt.py`, `configs/mcnn_gray_160x120.yaml` (`data.in_w`) | `160` piksel | Ağ giriş genişliği; 320×240'ta ~3,4 FPS, 160×120'de ~11–14 FPS (analitik) |
| `IMG_H` / `ZC_IMG_H` | aynı dosyalar (`data.in_h`) | `120` piksel | Ağ giriş yüksekliği; 4'ün katı (iki 2×2 pool) |
| `OUT_STRIDE` | `zc_ml/config.py`, `density.downsample_sum` | `4` | Yoğunluk haritası çözünürlük oranı (1/4) |
| `DENSITY_SCALE` / `ZC_DENSITY_SCALE` | `config.py` (float 100.0), `model_format.h` / `fmt.py` (100), yaml, `zc_fuse.c` (header alanı) | `100` | Yoğunluk ×100: UINT8 çıkışların 0'a yuvarlanıp sistematik eksik sayım yapmasını önler |
| `PIXEL_SCALE` / `S_IN0` | `config.py`, `calibrate.py` | `255.0` / `1/255` | x = piksel/255 → q_in = piksel; PS'te giriş kuantizasyonu gerekmez |
| `GAUSS_BETA`, `GAUSS_K` | `config.py`, `density.py` | `0.3`, `3` | Geometri-uyarlamalı σ = β·ortalama k-NN mesafesi (MCNN makalesi) |
| `GAUSS_SIGMA_PART_B`, `PART_B_SRC_W` | `config.py`, `density.py` | `15.0` px @ `1024` px | Part B sabit σ, hedef çözünürlüğe orantılı ölçeklenir (160 px'te ≈ 2,3) |
| `MCNN_LAYERS`, `LayerSpec` | `zc_ml/config.py` | 13 kayıt | Tek katman tablosu: model, export, golden ve tanımlayıcılar bundan türetilir |
| `LAYER_ORDER` / `LAYER_NAMES` / `zc_layer_e` | `config.py`, `fmt.py`, `model_format.h`, `zc_log.c`, `tb_conv_engine.cpp` | `L1..L4, M1..M4, S1..S4, F` | Çalışma sırası = tanımlayıcı indeksi = vektör dosya adı |
| `COL_L/M/S/FUSE` / `zc_column_e` | `config.py`, `fmt.py`, `model_format.h` | `0, 1, 2, 3` | Sütun kimliği |
| `FUSE_CH` / `ZC_FUSE_CH` | `config.py`, `model_format.h`, `fmt.py` | `30` (8+10+12) | Fuse giriş kanalı; MCNN-½'de de korunur |
| `ZC_FUSE_W_LEN` | `model_format.h`, `fmt.py`, `export.py`, `zc_fuse.c` | `32` float32 | Dosyadaki fuse ağırlık dizisi (30 kullanılır, 64 B hizalama için 2 dolgu) |
| `FUSE_COL_CH` / `ZC_FUSE_N_L/M/S` | `calibrate.py`, `zc_fuse.h` | `(0,8)`, `(8,18)`, `(18,30)` / 8, 10, 12 | Fuse kanalının hangi sütundan geldiği; ölçek katlama |
| `layer_specs("mcnn_half")` | `config.py` | 36.279 parametre | Hedef FPS tutmazsa yedek model (ara kanallar yarıya) |

## 3. Kuantizasyon ve requant

| Değişken/Sembol Adı | Dosya(lar) | Tip / Değer | Görevi ve Donanım/Algoritma Nedeni |
| :--- | :--- | :--- | :--- |
| `ACC_MAX` / `ZC_REQ_ACC_MAX` | `requant.py`, `model_format.h`, `conv_engine.cpp` | `2^24 − 1` | Çarpım öncesi doyurma; 24×15 bit çarpım tek DSP48E1'e (25×18) sığar |
| `M_MIN`, `M_MAX` / `ZC_REQ_M_MIN/MAX` | `requant.py`, `model_format.h` | `16384`, `32767` | Requant çarpanı m ∈ [2^14, 2^15) (15 bit) |
| `SH_MIN`, `SH_MAX` / `ZC_REQ_SH_MIN/MAX` | `requant.py`, `model_format.h` | `1`, `47` | Kaydırma; `2^(sh−1)` yuvarlama terimi için ≥ 1, 40-bit çarpım için ≤ 47 |
| `M_FRAC_BITS` | `requant.py` | `15` | M_norm ∈ [0,5, 1) → m = M_norm·2^15 |
| `mq` / `ZC_MQ_PACK(sh, m)` / `pack_mq` | `model_format.h`, `requant.py`, `conv_engine.cpp` (`mq.range(14,0)`, `(21,16)`) | uint32 = `(sh<<16)\|m` | Kanal başına requant parametresi; q bloğunda bias'tan sonra |
| `M` | `calibrate.build_qparams` | float = s_in·s_w[c]/s_out | Gerçek requant çarpanı; `compute_mq` ile (m, sh)'e çevrilir; `255/M < 2^24` denetlenir |
| `W_QMAX` | `calibrate.py` | `127` | Simetrik INT8 ağırlık [−127, 127] (−128 kullanılmaz) |
| `A_QMAX`, `UINT8_MAX` | `calibrate.py`, `requant.py` | `255` | UINT8 aktivasyon üst sınırı |
| `ACT_PERCENTILE` | `calibrate.py`, `configs/quant_int8.yaml` | `99.99` | s_out = yüzdelik/255; aykırı değerleri kırpar |
| `N_CALIB` | `calibrate.py`, yaml `n_calib` | `200` | Kalibrasyon görüntü sayısı |
| `max_mae_degradation` / `MAX_INT8_DEGRADATION` | yaml, `report.py` | `0.05` | Faz 2 bitti kriteri: INT8 MAE en fazla %5 kötü |
| `QAT_EPOCHS`, `QAT_LR` | `qat.py`, yaml `qat` | `20`, `1e-5` | Brevitas ince ayar |
| `RANDOM_TARGET_P`, `RANDOM_TARGET_Y` | `export.py` | `99.5`, `200.0` | Rastgele bring-up modelinde M seçimi (çıkışlar doymasın) |

## 4. Paketleme ve DDR düzeni

| Değişken/Sembol Adı | Dosya(lar) | Tip / Değer | Görevi ve Donanım/Algoritma Nedeni |
| :--- | :--- | :--- | :--- |
| `ZC_TN` / `TN` | `model_format.h`, `fmt.py`, `config.py`, `conv_engine.h` | `8` | Giriş kanalı paralelliği; 64-bit word = 8 × INT8 |
| `ZC_TM` / `TM` | aynı dosyalar | `8` | Çıkış kanalı paralelliği (8 lane); 8×8 = 64 MAC, kanal sayıları 8'e yakın olduğu için en az dolgu kaybı |
| `WORD_BYTES` | `pack.py` | `8` | 64-bit word = HP0/HP1 veri genişliği |
| `cin_pad`, `cout_pad` | `zc_layer_desc_t`, `fmt.LayerDesc` | 8'in katı | Dolgulu kanal sayısı; x8 katmanında `cin_pad = 8` |
| `taps` / `ZC_DESC_TAPS(d)` | `model_format.h`, `fmt.LayerDesc.taps`, `conv_engine.cpp` | `k · kx_taps · cin_g` | Lane başına dokunuş; ağırlık adresi `g·taps + t` |
| Ağırlık sırası | `pack.pack_weights`, `conv_engine.cpp load_weights` | `(G,Ky,Kx,Hc,Tm,Tn)` | Kelime i → lane `i % 8`, adres `i / 8`; HLS tek burst ile okur |
| NCHW8c | `pack.to_nchw8c`, `golden.py`, `conv_engine.cpp` | düzlem × satır × stride × 8 B | Her 8 kanallık grup ayrı düzlem → çıkış grubu tek sürekli burst ile yazılır |
| `ZC_X8_PAD` / `MAX_PAD` | `model_format.h`, `fmt.py`, `pack.make_x8`, `zc_x8.h`, `conv_engine.h` | `4` | x8 tamponunun dolgusu (= 9//2); küçük K'lı ilk katmanlar ofsetle okur |
| `ZC_X8_STRIDE`, `ZC_X8_ROWS`, `ZC_X8_BYTES` | `zc_x8.h` | `168`, `128`, `172032` | x8 boyutları; `vectors/<img>/x8.bin` ile aynı |
| `kx_step`, `kx_taps` | `zc_layer_desc_t`, `conv_engine.cpp` | normal `1, K` / x8 `8, ⌈K/8⌉` | İlk katmanda yatay dokunuşları kanal boyutuna paketler (Cin=1 verim kaybını giderir) |
| `in_stride`, `out_stride` | `zc_layer_desc_t`, `conv_engine.cpp` | word | Düzlem satır uzunluğu = genişlik + 2·dolgu |
| `pad_in`, `pad_out` | `zc_layer_desc_t`, `conv_engine.cpp` | piksel | `K//2` / sonraki katmanın `K//2`; motor çıkış dolgusunu sıfırla yazar |
| `zc_x8_offset_bytes(d)` | `layer_scheduler.c` | `((4−pad_in)·in_stride + (4−pad_in))·8` | M1/S1'in ortak x8 tamponunda okuma başlangıcı |
| `out_bytes` / `zc_desc_out_bytes` | `fmt.LayerDesc.out_bytes`, `zc_backend_pl.c`, `tb_conv_engine.cpp` | `cout_g · out_rows · out_stride · 8` | Katman çıkış bayt sayısı (cache bakım aralığı, CRC ve memcmp boyu) |

## 5. DDR slotları ve PS bellek haritası

| Değişken/Sembol Adı | Dosya(lar) | Tip / Değer | Görevi ve Donanım/Algoritma Nedeni |
| :--- | :--- | :--- | :--- |
| `ZC_FM_SLOTS` | `model_format.h`, `fmt.py` | `8` | Öznitelik haritası slot sayısı |
| `ZC_FM_SLOT_BYTES` / `FM_SLOT_BYTES` | `model_format.h`, `fmt.py`, `zc_memmap.h` | `0x80000` (512 KB) | Slot boyutu; en büyük harita x8 = 172 KB |
| `ZC_SLOT_X8` | `model_format.h`, `fmt.py`, `export.build_descs`, `main.c` | `0` | x8 girişi (L1/M1/S1) |
| `ZC_SLOT_TMP_A`, `ZC_SLOT_TMP_B` | aynı | `1`, `2` | Sütun içi ara haritalar (seviye 0→A, 1→B, 2→A) |
| `ZC_SLOT_X8_ALT`, `ZC_SLOT_SPARE` | aynı | `3`, `4` | Çift tamponlu x8 (Faz 6), yedek |
| `ZC_SLOT_OUT_L/M/S` | aynı, `layer_scheduler.c` | `5`, `6`, `7` | L4/M4/S4 çıkışları = fuse girdisi |
| `LINKER_DDR_BASE`, `LINKER_DDR_LEN` | `zc_memmap.h`, `lscript.ld` | `0x00100000`, `0x17F00000` | Bağlayıcı bölgesi; `0x1800_0000` üstü tamponlara ayrılır |
| `MODEL_BASE` | `zc_memmap.h`, `main.c`, `zc_sd.c` | `0x18000000` | `model.bin` kopyası; CPU ve PL aynı fiziksel adresi görür (1:1 MMU) |
| `FM_BASE`, `FM_SLOT(i)`, `FM_END` | `zc_memmap.h` | `0x18100000`, `+ i·0x80000`, `0x18500000` | Slot adresleri |
| `FRAME_BASE`, `FRAME_BYTES`, `FRAME_COUNT`, `FRAME_ADDR(i)` | `zc_memmap.h`, `zc_src_hdmi.c` | `0x19000000`, `1 MB`, `3` | Faz 7 VDMA kare halka tamponu |
| `CACHE_LINE_BYTES` | `zc_memmap.h`, `zc_cache.c` | `32` | Cortex-A9 L1/L2 satırı; invalidate aralıkları bunun katı olmalı |
| `zc_cache_align_errors` | `zc_cache.c/.h`, `main.c` | `volatile uint32_t` | Hizasız flush/invalidate sayacı (0 olmalı) |
| `TB_MODEL_ADDR`, `TB_SLOT_BASE`, `TB_DDR_BYTES` | `tb_conv_engine.cpp` | `0`, `0x40000`, `4,25 MB` | Testbench'in simüle DDR yerleşimi |

## 6. Vitis HLS (`zc_hls_conv`)

| Değişken/Sembol Adı | Dosya(lar) | Tip / Değer | Görevi ve Donanım/Algoritma Nedeni |
| :--- | :--- | :--- | :--- |
| `word_t` | `conv_engine.h` | `ap_uint<64>` | AXI/DDR kelimesi = 8 kanal |
| `act_t`, `wt_t` | `conv_engine.h` | `ap_uint<8>`, `ap_int<8>` | UINT8 aktivasyon, INT8 ağırlık |
| `prod_t`, `psum_t`, `acc_t` | `conv_engine.h` | `ap_int<17>`, `ap_int<20>`, `ap_int<32>` | Çarpım (255·127), 8'li toplam, kanal birikimi |
| `mq_t`, `accs_t`, `rqm_t`, `rqsh_t`, `rqp_t` | `conv_engine.h` | `ap_uint<32/24/15/6/40>` | Requant alanları ve ara çarpım |
| `TH` | `conv_engine.h` | `8` | Döşeme başına çıkış satırı (pool için çift) |
| `MAX_W`, `MAX_K` | `conv_engine.h` (`ZC_MAX_W`, `ZC_MAX_K`) | `160`, `9` | Tampon boyutlarını belirleyen sentez sabitleri; 240×180'e geçilirse `ZC_MAX_W = 240` |
| `MAX_STRIDE` | `conv_engine.h` | `168` | En uzun düzlem satırı |
| `IBUF_DEPTH` | `conv_engine.h` | `3072` word | Giriş döşemesi (en büyük M2: 3·12·84 = 3024) ≈ 6 BRAM36 |
| `WBUF_DEPTH` | `conv_engine.h` | `512` word/lane | Ağırlık tamponu (en büyük L2/L3: 392) → 8 BRAM36 |
| `OBUF_DEPTH` | `conv_engine.h` | `1280` word | Bir grubun döşeme sonucu ≈ 3 BRAM36 |
| `MAX_COUT`, `MAX_COUT_G`, `MAX_CIN_G` | `conv_engine.h` | `48`, `6`, `6` | bias/mq tablo boyutu ve döngü üst sınırları |
| `DEPTH_FM`, `DEPTH_W`, `DEPTH_Q` | `conv_engine.h` | `65536`, `4096`, `64` | Yalnız co-sim m_axi derinliği |
| `t`, `hc`, `kxi`, `ky`, `x`, `y` | `compute_tile` | int sayaç | Düzleştirilmiş döngü sayaçları (hc en içte) |
| `acc[TM]`, `packed`, `wbase`, `total`, `ia` | `compute_tile` | `acc_t[8]`, `word_t`, int | Lane birikimleri, 8 lane'lik çıkış kelimesi, ağırlık tabanı, döngü uzunluğu, ibuf adresi |
| `wbuf[TM][WBUF_DEPTH]`, `bq[48]`, `mqb[48]`, `ibuf`, `obuf` | `conv_engine.cpp` | static BRAM dizileri | `ARRAY_PARTITION complete dim=1` (wbuf), `cyclic factor=8` (bq/mqb) |
| `gmem0`, `gmem1`, `control` | `conv_engine.cpp`, `bd_zycrowd.tcl` | AXI bundle | gmem0 → HP0 okuma, gmem1 → HP1 yazma, control → GP0 |
| `part`, `clock`, `clock_uncertainty`, `syn.interface.m_axi_addr64` | `hls_config.cfg` | `xc7z010clg400-1`, `10ns`, `27%`, `false` | Hedef parça ve saat; 32-bit adres (Zynq-7000) |
| `ZC_TB_DATA` / `TB_DATA_ENV` | `run_hls.sh`, `tb_conv_engine.cpp` | yol | Testbench veri klasörü |
| `TB_COUNT_TOL` / `COUNT_TOL` | `tb_conv_engine.cpp`, `compare_dump.py` | `0.01` kişi | Float toplam sırası farkı toleransı |

## 7. Vivado (`zc_vivado_bd`)

| Değişken/Sembol Adı | Dosya(lar) | Tip / Değer | Görevi ve Donanım/Algoritma Nedeni |
| :--- | :--- | :--- | :--- |
| `ZC_PART` | `build.tcl` | `xc7z010clg400-1` | ZYBO rev. B FPGA parçası (`hls_config.cfg` ile aynı) |
| `ZC_BOARD_GLOB` / `ZC_BOARD_PART` | `build.tcl` | `digilentinc.com:zybo:*` | ZYBO rev. B board preset'i (DDR3 ayarları); Zybo Z7 değil |
| `ZC_IP_REPO` / `IP_REPO` | `build.tcl`, `run_hls.sh` | `build/hls/ip_repo` | HLS IP deposu |
| `ZC_PROJ_NAME`, `ZC_BD_NAME` | `build.tcl`, `export_xsa.tcl` | `zycrowd`, `zycrowd_bd` | Proje ve BD adları; XSA `build/vivado/zycrowd.xsa` |
| `ZC_FCLK0_MHZ` / `FCLK_MHZ` | `bd_zycrowd.tcl`, `bench_uart.py` | `100` (hedef 125) | PL saati (IO PLL 1000/10) |
| `ZC_HP_WIDTH` | `bd_zycrowd.tcl` | `64` | HP0/HP1 veri genişliği = `word_t` |
| `ZC_CTRL_BASE`, `ZC_CTRL_RANGE` | `bd_zycrowd.tcl`, `zc_conv_drv.h` (`ZC_CONV_BASEADDR`) | `0x40000000`, `64K` | `s_axi_control` adresi (GP0) |
| `ZC_HLS_VLNV` | `bd_zycrowd.tcl` | `xilinx.com:hls:conv_engine:1.0` | HLS IP kimliği |
| `ZC_INTC_IP` | `bd_zycrowd.tcl` | `New AXI Interconnect` | SmartConnect yerine hafif AXI Interconnect |

## 8. Bare-metal PS (`zc_ps_app`)

| Değişken/Sembol Adı | Dosya(lar) | Tip / Değer | Görevi ve Donanım/Algoritma Nedeni |
| :--- | :--- | :--- | :--- |
| `ZC_CONV_BASEADDR` | `zc_conv_drv.h` | `XPAR_CONV_ENGINE_0_BASEADDR` veya `XPAR_XCONV_ENGINE_0_BASEADDR` | SDT: `LookupConfig(BaseAddress)`; ikisi de yoksa `#error` |
| `g_cnn` | `zc_conv_drv.c` | `XConv_engine` | HLS sürücü örneği |
| `ZC_CONV_TIMEOUT_US`, `ZC_CONV_AP_DONE_MASK` | `zc_conv_drv.h` | `200000` µs, `0x1` | Katman zaman aşımı; ap_done kesme biti |
| `ZC_CONV_IRQ_ID`, `ZC_IRQ_PRIORITY`, `ZC_IRQ_TRIG_LEVEL_H` | `zc_irq.h` | `61`, `0xA0`, `0x1` | IRQ_F2P[0] GIC ID'si; seviye-yüksek tetik (HLS kesmesi temizlenene kadar yüksek) |
| `zc_irq_conv_done` | `zc_irq.c/.h`, `zc_conv_drv.c` | `volatile uint32_t` | ISR'in kurduğu "katman bitti" bayrağı |
| `ZC_SD_MODEL_PATH`, `ZC_SD_IMG_FMT` | `zc_sd.h`, `zc_sync.sh` | `0:/ZYCROWD/MODEL.BIN`, `0:/ZYCROWD/IMG%04u.PGM` | SD kart düzeni (8.3 adlar) |
| `zc_pl_ctx_t` | `zc_backend_pl.h` | struct (model, frame_id, use_irq, log_crc, last_error) | Scheduler backend durumu |
| `zc_src_ops_t`, `ZC_SRC_SDFILE/PATTERN/HDMI` | `zc_src.h`, `main.c` | ops tablosu, `0/1/2` | Görüntü kaynağı seçimi |
| `ZC_HDMI_W/H/BPP/DOWN` | `zc_src_hdmi.c` | `1280`, `720`, `3`, `6` | Faz 7 HDMI karesi (EDID `dgl_720p_cea` tercihli kipi) ve 6×6 blok ortalama |
| `ZC_HDMI_CROP_W`, `ZC_HDMI_X0` | `zc_src_hdmi.c` | `960`, `160` | Ortadaki 4:3 bölge; en-boy oranı eğitimle aynı kalır |
| `kClkRange`, `hdmi_in_clk` | `bd_zycrowd.tcl`, `zycrowd_hdmi.xdc` | `2`, `13.468 ns` | dvi2rgb MMCM aralığı (≥ 60 MHz) ve 74,25 MHz piksel saati kısıtı; EDID ile aynı kip |
| `FRAME_BYTES` | `zc_memmap.h` | `0x00400000` | 1280×720×3 = 2,64 MB kare, 4 MB'a yuvarlı; 3 kare `0x1900_0000–0x19BF_FFFF` |
| `ZC_GTIMER_BASE`, `ZC_GTIMER_CTRL`, `ZC_GTIMER_CTRL_EN`, `zc_prof_timer_enable()` | `zc_prof.h/.c`, `zc_conv_drv.c` | `0xF8F00200`, `0xF8F00208`, `0x1` | Cortex-A9 global timer; xiltimer açmadığı için tek yerden açılır |
| `ZC_GRAY_R/G/B_Q8` / `GRAY_*_Q8` | `zc_src_hdmi.c`, `transforms.py` | `77`, `150`, `29` | Tamsayı gri formülü; eğitim ile kart aynı ön işleme |
| `ZC_LOG_TAG_CRC/CNT/PROF` / `TAG_*` | `zc_log.h`, `compare_dump.py`, `bench_uart.py` | `ZC_CRC`, `ZC_CNT`, `ZC_PROF` | UART satır protokolü |
| `zc_prof_us[]`, `ZC_PROF_GRAB`, `ZC_PROF_FRAME` | `zc_prof.h/.c` | `uint32_t[15]`, `13`, `14` | Katman süreleri, görüntü alma + x8 süresi (`ZC_PROF GRAB`) ve kare süresi (µs) |
| `ZC_IMAGE_SOURCE`, `ZC_USE_EMBEDDED_MODEL`, `ZC_LOG_LAYER_CRC`, `ZC_USE_IRQ`, `ZC_MAX_FRAMES`, `ZC_ENABLE_HDMI` | `main.c`, `UserConfig.cmake` | derleme bayrakları | Faz bazlı davranış (SD/desen/HDMI, gömülü model, CRC dökümü, kesme, kare sınırı) |
| `USER_COMPILE_SOURCES`, `USER_INCLUDE_DIRECTORIES`, `USER_LINK_LIBRARIES`, `USER_LINKER_SCRIPT` | `UserConfig.cmake` | CMake değişkenleri | Ortak sözleşme kaynakları, -I yolları, `m`, `lscript.ld` |
| `_STACK_SIZE`, `_HEAP_SIZE` | `lscript.ld` | `0x10000`, `0x100000` | Stack 64 KB, heap 1 MB |
| `ZC_ENV_FLAGS`, `render_user_config()`, `check_inputs()` | `create_ws.py`, `Makefile` | `("ZC_ENABLE_HDMI", "ZC_IMAGE_SOURCE")` | Ortamdaki değer UserConfig'e yazılır (Vivado ile aynı anahtar); gömülü model yoksa erken hata |
| `ZC_WS`, `ZC_XSA`, `ZC_PLATFORM`, `ZC_APP`, `ZC_DOMAIN`, `ZC_LIBS` | `create_ws.py` | `build/vitis_ws`, `build/vivado/zycrowd.xsa`, `zc_platform`, `zc_ps_app`, `standalone_ps7_cortexa9_0`, `["xilffs"]` | Vitis workspace üretimi |

## 9. Python eğitim ve doğrulama

| Değişken/Sembol Adı | Dosya(lar) | Tip / Değer | Görevi ve Donanım/Algoritma Nedeni |
| :--- | :--- | :--- | :--- |
| `DataCfg`, `ModelCfg`, `TrainCfg`, `ZcConfig` | `zc_ml/config.py`, `configs/*.yaml` | dataclass | YAML konfigürasyonu; bilinmeyen anahtar hata verir |
| `epochs`, `batch`, `lr`, `weight_decay`, `seed`, `amp` | `TrainCfg`, yaml `train` | `400`, `8`, `1e-4`, `1e-4`, `1234`, `true` | Eğitim hiperparametreleri (RTX 4050) |
| `CKPT_NAME`, `LOG_NAME`, `REPORT_NAME` | `train.py`, `evaluate.py`, `evaluate_int8.py` | `mcnn_float.pt`, `train_log.csv`, `float_eval.csv`, `int8_eval.csv` | Çıktı dosyaları |
| `fuse_relu` / `F_relu` / `QuantFuse.relu` | `ModelCfg`, yaml `model`, `calibrate.py`, `export.py` | `true` | Fuse çıktısına piksel başına ReLU (orijinal MCNN); export F tanımlayıcısına `ZC_FLAG_RELU` koyar, `zc_fuse.c` ve golden uygular. Eski npz'de anahtar yoksa `False` |
| `EVIDENCE_DIR`, `LOGS` | `Makefile`, `scripts/zc_evidence.sh`, `run_hls.sh` | `docs/evidence`, `build/hls/zc_conv/logs` | `make evidence`: HLS log/rapor, Vivado raporları ve pytest çıktısı tam haliyle |
| `UART_BAUD`, `DEFAULT_PORT` | `bench_uart.py` | `115200`, `/dev/ttyUSB1` | ZYBO UART1 (ttyUSB0 = JTAG kanalı) |
| `EXPECTED_CYCLES_M` | `bench_uart.py` | dict (L1 0,69 … S4 0,06) | Analitik çevrim tahmini; ölçülen/beklenen > 1,3 ise döşeme yükü baskın |
| `PGM_MAXVAL` | `vectors.py` | `255` | P5 PGM; `zc_src_sdfile.c` okur |
