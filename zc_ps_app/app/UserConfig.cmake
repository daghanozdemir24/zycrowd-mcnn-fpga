# =============================================================================
# zc_ps_app/app/UserConfig.cmake -- Vitis Unified IDE 2024.1 uygulama bileseni kullanici ayarlari
# Bu dosya create_ws.py tarafindan bilesenin src/ klasorune kopyalanir ve @ZC_ROOT@ yer tutucusu
# repo kokunun mutlak yoluyla degistirilir. Degisken adlari 2024.1 "Hello World" sablonunun
# urettigi UserConfig.cmake ile birebir ayni olmalidir; ilk olusturmada sablon dosyasiyla
# karsilastirin (Vitis surumu degisirse adlar degisebilir).
# Uygulama kaynaklari (src/ alt klasorleri) sablonun CMakeLists.txt'si tarafindan toplanir;
# burada yalniz repo DISINDAKI ortak sozlesme kaynaklari eklenir.
# =============================================================================

# Gorevi: ortak sozlesme C kaynaklari (HLS TB ile ayni kod) | Bagimlilik: zc_contract/src
set(USER_COMPILE_SOURCES
    "@ZC_ROOT@/zc_contract/src/layer_scheduler.c"
    "@ZC_ROOT@/zc_contract/src/zc_crc32.c"
)

# Gorevi: -I yollari (sozlesme basliklari + uygulama alt klasorleri)
set(USER_INCLUDE_DIRECTORIES
    "@ZC_ROOT@/zc_contract/include"
    "${CMAKE_CURRENT_SOURCE_DIR}"
    "${CMAKE_CURRENT_SOURCE_DIR}/hal"
    "${CMAKE_CURRENT_SOURCE_DIR}/mem"
    "${CMAKE_CURRENT_SOURCE_DIR}/storage"
    "${CMAKE_CURRENT_SOURCE_DIR}/sched"
    "${CMAKE_CURRENT_SOURCE_DIR}/cam"
    "${CMAKE_CURRENT_SOURCE_DIR}/post"
    "${CMAKE_CURRENT_SOURCE_DIR}/util"
)

# Gorevi: -D derleme bayraklari | Bagimlilik: src/main.c varsayilanlari
#   ZC_IMAGE_SOURCE: 0 = SD PGM, 1 = desen, 2 = HDMI (Faz 7, ZC_ENABLE_HDMI gerekir)
#   ZC_ENABLE_HDMI: 1 = VDMA surucusu derlenir (HDMI'li XSA gerekir). create_ws.py bu degeri ve
#   ZC_IMAGE_SOURCE'u ortamdan (Makefile) gelirse ezer; Vivado da ayni ortam degiskenini okur.
#   ZC_USE_EMBEDDED_MODEL: 1 = generated/model_params.h (SD'siz ilk test)
#   ZC_LOG_LAYER_CRC: 1 = Faz 5 bit-exact dokumu ; ZC_USE_IRQ: 1 = Faz 6 kesme
set(USER_COMPILE_DEFINITIONS
    "ZC_IMAGE_SOURCE=1"
    "ZC_USE_EMBEDDED_MODEL=1"
    "ZC_LOG_LAYER_CRC=0"
    "ZC_USE_IRQ=1"
    "ZC_ENABLE_HDMI=0"
    "ZC_MAX_FRAMES=0"
)

# Gorevi: -U (kullanilmiyor)
set(USER_UNDEFINED_SYMBOLS
)

# Gorevi: uyari ve optimizasyon (fuse float dongusu ve x8 uretimi icin -O2)
set(USER_COMPILE_WARNINGS_ALL -Wall)
set(USER_COMPILE_WARNINGS_EXTRA -Wextra)
set(USER_COMPILE_OPTIMIZATION_LEVEL -O2)
set(USER_COMPILE_DEBUG_LEVEL -g3)

# Gorevi: baglanacak kutuphaneler (m: float yardimcilari) | Bagimlilik: post/zc_fuse.c
set(USER_LINK_LIBRARIES
    m
)

# Gorevi: ozel linker script (ps7_ddr_0 LENGTH = 0x17F00000) | Bagimlilik: mem/zc_memmap.h LINKER_DDR_LEN
set(USER_LINKER_SCRIPT "${CMAKE_CURRENT_SOURCE_DIR}/lscript.ld")
