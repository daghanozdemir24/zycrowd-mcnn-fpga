# ZyCrowd Faz Planı ve "Bitti" Kriterleri

Her faz bir Git etiketiyle kapanır (`v0.<faz>.<n>`). Bitti kriteri görülmeden bir sonraki faza geçilmez. Toplam süre tek kişi için yaklaşık 15–18 hafta. Faz 1–4 kart gerektirmez; HLS işi (Faz 3), Faz 1 eğitimi sürerken `make export-random` modeliyle başlayabilir.

| Faz | Süre | İş | Komutlar | Bitti kriteri | Etiket |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 0 — Ortam ve kart | 1 hafta | Python ortamı, Vivado/Vitis 2024.1, board dosyaları, JTAG/UART | `bash scripts/zc_setup.sh`, `make export-random vectors sync test` | `pytest` geçiyor; boş PS7 BD → XSA → Vitis Hello World JTAG ve SD açılışında UART'ta görüldü | `v0.0.x` |
| 1 — Float model | 2–3 hafta | Gri MCNN, ShanghaiTech B, ×100 yoğunluk; 160×120 / 240×180 / 320×240 deneyi | `make train eval` | Çözünürlük seçildi ve `docs/` altına yazıldı; `ZC_MAX_W` sabit | `v0.1.x` |
| 2 — INT8 + golden | 2 hafta | Kalibrasyon (gerekirse QAT), export, golden vektörler | `make calib export eval-int8 vectors sync test` | INT8 MAE ≤ float MAE × 1,05 (`int8_eval.csv`); tüm kanallarda `1 ≤ sh ≤ 47` ve `255/M < 2^24` | `v0.2.x` |
| 3 — HLS tek katman | 2 hafta | `conv_engine` C-sim, sentez, küçük co-sim | `make hls-csim`, `cd zc_hls_conv && bash run_hls.sh synth`, `make hls-cosim` | C-sim ve co-sim'de 0 hatalı bayt; `compute_tile` II = 1; tahmini saat ≤ 8 ns; DSP 64–76 | `v0.3.x` |
| 4 — HLS tam ağ | 1–2 hafta | 12 katman scheduler ile, IP paketleme | `make hls` | Tüm vektörlerde 12 katman bit-exact, sayım ±0,01; `build/hls/ip_repo/conv_engine` hazır | `v0.4.x` |
| 5 — Vivado + bare-metal | 2 hafta | BD, bitstream, XSA, `zc_ps_app` (yoklama), SD'den model ve görüntü | `make vivado vitis`, `ZC_SD_MOUNT=/media/$USER/SD make sync` | WNS ≥ 0, WHS ≥ 0; `zc_verify.compare_dump` kart CRC'leri = golden; kare süresi analitik tahminin ≤ 1,3 katı | `v0.5.x` |
| 6 — Performans | 2 hafta | Kesme, DATAFLOW ile yükle/hesapla/yaz örtüşmesi, PS–PL paralelliği (`ZC_SLOT_X8_ALT`), 125 MHz; gerekirse MCNN-½ | `make test hls vivado vitis`, `python -m zc_verify.bench_uart` | 160×120'de ≥ 10 FPS, hâlâ bit-exact, timing kapalı | `v0.6.x` |
| 7 — Kamera | 2–3 hafta | HDMI-in: dvi2rgb + Video In to AXI4-Stream + AXI VDMA → HP2, `zc_src_hdmi.c`, `zycrowd_hdmi.xdc` | `make vivado vitis ZC_ENABLE_HDMI=1 ZC_IMAGE_SOURCE=2` | Canlı 1280×720 görüntüden UART'a sayım ve FPS basılıyor | `v0.7.x` |
| 8 — Uçtan uca doğrulama | 1 hafta | Kayıtlı 100 karelik video PC'de ve kartta | `python -m zc_verify.report` | Aynı karelerde kart = PC sayımı; kendi sahnede MAE raporu; 1 saat kesintisiz çalışma | `v0.8.x` |

## Faz bazlı sık hatalar

- **Faz 0:** Ubuntu 22.04'te kurulum "Generating installed device list" adımında takılır → `sudo apt install libtinfo5 libncurses5`. `[Board 49-71]` → `Vivado_init.tcl` içinde `board.repoPaths`. "No hardware targets" → `install_drivers`, kabloyu çıkar-tak. Kart USB'den beslenip resetleniyor → 5 V ≥ 2,5 A adaptör, JP7 = WALL.
- **Faz 1:** `.mat` indeksleme hatası → nokta sayısını kontrol edin. Yoğunluk ölçeklenmezse model sıfır üretmeyi öğrenir. Eğitimdeki ölçekleme ile kartınki farklıysa kartta sistematik sapma olur (`transforms.py` ↔ `zc_src_hdmi.c`).
- **Faz 2:** `np.round` banker's rounding yapar (kullanılmaz). `int32` taşması → `int64`. Paketleme yanlışsa golden `.bin`'den okuduğu için MAE çöker; hata erken yakalanır.
- **Faz 3:** "limited memory ports" → eksik bölümleme. DSP raporu 0 → çarpımlar LUT'a gitmiş, `BIND_OP impl=dsp`. C-sim geçip co-sim geçmiyorsa → başlatılmamış `static` dizi veya sınır dışı erişim; m_axi `depth` küçükse co-sim hata verir. Include bulunamazsa `hls_config.cfg` içindeki `-I` yollarını mutlak yapın.
- **Faz 5:** HLS yeniden paketlendikten sonra Vivado eski IP'yi kullanır → `update_ip_catalog -rebuild`, `report_ip_status`, "Upgrade IP". XSA değişince Vitis platformunu yeniden oluşturun (`make vitis`). `XPAR_..._DEVICE_ID` yok → SDT, BaseAddress kullanın. `IsDone` dönmüyor → PL programlanmamış, FCLK kapalı veya reset tutuluyor. Sonuç her seferinde farklı → flush eksik; hep aynı eski sonuç → invalidate eksik. FSBL DDR'de takılıyor → yanlış board preset (Zybo Z7 seçilmiş).
- **Faz 6:** DATAFLOW kanonik değilse seri çalışır; co-sim'de kilitlenme. Kesme sürekli tetikleniyor → ISR'de temizlenmiyor veya kenar tetik seçilmiş. 125 MHz'de WNS negatif → HLS saatini 8 ns yapın.
- **Faz 7:** Digilent IP'leri 2024.1'de "locked" görünür → Upgrade IP. Kaynak cihaz EDID'in tercihli kipini (720p) gönderir: EDID, `kClkRange` ve XDC saati aynı kipi göstermeli, yoksa PLL kilitlenmez. Video hattı LUT'u CNN'e kalan payı azaltır. Piksel bayt sırası (`ZC_HDMI_R/G/B_OFS`) ilk karede doğrulanır.
- **Faz 8:** Kart ve PC farklıysa neredeyse her zaman ön işleme farklıdır (ölçekleme, gri formülü). Kameranın otomatik pozlaması sayımı oynatır; sabitleyin.
