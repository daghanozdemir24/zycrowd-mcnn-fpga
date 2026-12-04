"""zc_ps_app/scripts/create_ws.py -- Vitis Unified IDE 2024.1 calisma alanini repodan uretir.

Calistirma (repo kokunden, Vitis ortami yuklu):
    vitis -s zc_ps_app/scripts/create_ws.py
Uretilenler (git disi):
    build/vitis_ws/zc_platform   : XSA -> SDT -> standalone BSP (+ xilffs), FSBL
    build/vitis_ws/zc_ps_app     : uygulama bileseni; src/ altindaki dosyalar repodaki
                                   zc_ps_app/app/src dosyalarina SEMBOLIK BAGLANTIDIR (tek kaynak)
NOT: Vitis Python API cagri adlari, IDE'de bir kez elle yapilan islemin kaydettigi
build/vitis_ws/logs/builder.py dosyasiyla karsilastirilip gerekirse birebir duzeltilmelidir
(Vitis-Tutorials 2024.1 Getting_Started: GUI islemleri builder.py'ye kaydedilir).
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

import vitis  # Vitis 2024.1 Python API (yalniz 'vitis -s' altinda mevcuttur)

ZC_ROOT = Path(__file__).resolve().parents[2]                  # Gorevi: repo koku
ZC_WS = ZC_ROOT / "build" / "vitis_ws"                          # Gorevi: Vitis workspace (git disi) | Bagimlilik: .gitignore build/
ZC_XSA = ZC_ROOT / "build" / "vivado" / "zycrowd.xsa"           # Gorevi: donanim platformu | Bagimlilik: export_xsa.tcl
ZC_PLATFORM = "zc_platform"                                     # Gorevi: platform bileseni adi
ZC_APP = "zc_ps_app"                                            # Gorevi: uygulama bileseni adi | Bagimlilik: Makefile, Releases (zc_ps_app.elf)
ZC_CPU = "ps7_cortexa9_0"                                       # Gorevi: hedef cekirdek
ZC_OS = "standalone"                                            # Gorevi: isletim sistemi (bare-metal)
ZC_DOMAIN = "standalone_ps7_cortexa9_0"                         # Gorevi: BSP domain adi
ZC_LIBS = ["xilffs"]                                            # Gorevi: BSP kutuphaneleri (SD FAT32) | Bagimlilik: storage/zc_sd.c
ZC_APP_SRC = ZC_ROOT / "zc_ps_app" / "app" / "src"              # Gorevi: repo uygulama kaynaklari
ZC_USER_CFG = ZC_ROOT / "zc_ps_app" / "app" / "UserConfig.cmake"  # Gorevi: @ZC_ROOT@ sablonu
ZC_LSCRIPT = ZC_ROOT / "zc_ps_app" / "app" / "lscript.ld"       # Gorevi: linker script


def main() -> None:
    if not ZC_XSA.exists():
        raise SystemExit(f"XSA yok: {ZC_XSA} (once 'make vivado')")
    ZC_WS.mkdir(parents=True, exist_ok=True)
    client = vitis.create_client()
    client.set_workspace(path=str(ZC_WS))

    platform = client.create_platform_component(name=ZC_PLATFORM, hw_design=str(ZC_XSA), os=ZC_OS,
                                                cpu=ZC_CPU, domain_name=ZC_DOMAIN)
    domain = platform.get_domain(name=ZC_DOMAIN)
    for lib in ZC_LIBS:
        domain.set_lib(lib_name=lib)
    platform.build()

    xpfm = ZC_WS / ZC_PLATFORM / "export" / ZC_PLATFORM / f"{ZC_PLATFORM}.xpfm"
    app = client.create_app_component(name=ZC_APP, platform=str(xpfm), domain=ZC_DOMAIN,
                                      template="empty_application")
    comp_src = ZC_WS / ZC_APP / "src"
    comp_src.mkdir(parents=True, exist_ok=True)
    for p in ZC_APP_SRC.rglob("*"):
        if p.is_file() and p.suffix in (".c", ".h"):
            dst = comp_src / p.relative_to(ZC_APP_SRC)
            dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.exists() or dst.is_symlink():
                dst.unlink()
            os.symlink(p, dst)
    (comp_src / "UserConfig.cmake").write_text(
        ZC_USER_CFG.read_text(encoding="utf-8").replace("@ZC_ROOT@", str(ZC_ROOT)), encoding="utf-8")
    shutil.copyfile(ZC_LSCRIPT, comp_src / "lscript.ld")
    cmake_txt = comp_src / "CMakeLists.txt"
    cm = cmake_txt.read_text(encoding="utf-8")
    cm = cm.replace(
        "aux_source_directory(${CMAKE_SOURCE_DIR} _sources)",
        'file(GLOB_RECURSE _sources "${CMAKE_SOURCE_DIR}/*.c")\nlist(APPEND _sources ${USER_COMPILE_SOURCES})',
    )
    cmake_txt.write_text(cm, encoding="utf-8")
    app.build()
    print(f"[create_ws] {ZC_WS / ZC_APP} hazir; ELF: build/vitis_ws/{ZC_APP}/build/{ZC_APP}.elf")
    vitis.dispose()


if __name__ == "__main__":
    main()
