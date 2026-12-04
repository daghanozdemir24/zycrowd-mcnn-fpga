# =============================================================================
# zc_vivado_bd/tcl/build.tcl -- ZyCrowd Vivado 2024.1 tekrar uretilebilir proje (yalniz batch)
# Kullanim (repo kokunden):  vivado -mode batch -source zc_vivado_bd/tcl/build.tcl
# On kosul: build/hls/ip_repo/conv_engine (zc_hls_conv/run_hls.sh package) ve Digilent board dosyalari
#           (~/.Xilinx/Vivado/Vivado_init.tcl icinde board.repoPaths).
# Cikti: build/vivado/zycrowd.xsa, build/vivado/zycrowd.bit, timing.rpt, util.rpt
# =============================================================================
set ZC_ROOT        [file normalize [file join [file dirname [info script]] .. ..]] ;# Gorevi: repo koku | Birim: mutlak yol
set ZC_PROJ_NAME   zycrowd                                                ;# Gorevi: Vivado proje adi | Bagimlilik: export_xsa.tcl, Makefile
set ZC_BUILD_DIR   [file join $ZC_ROOT build vivado]                      ;# Gorevi: proje/cikti klasoru (git disi) | Bagimlilik: .gitignore build/
set ZC_PART        xc7z010clg400-1                                        ;# Gorevi: ZYBO rev. B FPGA parcasi | Bagimlilik: zc_hls_conv/hls_config.cfg part
set ZC_BOARD_GLOB  {digilentinc.com:zybo:*}                               ;# Gorevi: ZYBO rev. B board_part deseni (Zybo Z7 DEGIL) | Bagimlilik: Digilent vivado-boards
set ZC_IP_REPO     [file join $ZC_ROOT build hls ip_repo]                 ;# Gorevi: HLS IP deposu | Bagimlilik: zc_hls_conv/run_hls.sh IP_REPO
set ZC_BD_NAME     zycrowd_bd                                             ;# Gorevi: block design adi | Bagimlilik: bd_zycrowd.tcl
set ZC_JOBS        4                                                      ;# Gorevi: paralel implementasyon isi | Birim: is parcacigi

file mkdir $ZC_BUILD_DIR
create_project $ZC_PROJ_NAME $ZC_BUILD_DIR -part $ZC_PART -force

set bp_list [lsort [get_board_parts -quiet $ZC_BOARD_GLOB]]
if {[llength $bp_list] == 0} {
    error "ZYBO board dosyasi bulunamadi: Vivado_init.tcl icinde set_param board.repoPaths ayarlayin"
}
set ZC_BOARD_PART [lindex $bp_list end]                                   ;# Gorevi: secilen board_part (surum sabit kodlanmaz)
puts "\[zycrowd\] board_part = $ZC_BOARD_PART"
set_property board_part $ZC_BOARD_PART [current_project]

if {![file isdirectory [file join $ZC_IP_REPO conv_engine]]} {
    error "HLS IP yok: once 'make hls' (zc_hls_conv/run_hls.sh package)"
}
set_property ip_repo_paths [list $ZC_IP_REPO] [current_project]
update_ip_catalog -rebuild

source [file join $ZC_ROOT zc_vivado_bd tcl bd_zycrowd.tcl]
zc_create_bd $ZC_BD_NAME

set bd_file [get_files ${ZC_BD_NAME}.bd]
generate_target all $bd_file
make_wrapper -files $bd_file -top -import
set_property top ${ZC_BD_NAME}_wrapper [current_fileset]

launch_runs impl_1 -to_step write_bitstream -jobs $ZC_JOBS
wait_on_run impl_1
if {[get_property PROGRESS [get_runs impl_1]] ne "100%"} { error "implementasyon basarisiz" }
open_run impl_1
report_timing_summary -file [file join $ZC_BUILD_DIR timing.rpt]
report_utilization    -file [file join $ZC_BUILD_DIR util.rpt]
set wns [get_property SLACK [get_timing_paths -max_paths 1 -nworst 1 -setup]]   ;# Gorevi: en kotu setup marji | Birim: ns
set whs [get_property SLACK [get_timing_paths -max_paths 1 -nworst 1 -hold]]    ;# Gorevi: en kotu hold marji | Birim: ns
puts "\[zycrowd\] WNS=$wns ns WHS=$whs ns"
if {$wns < 0 || $whs < 0} { puts "\[zycrowd\] UYARI: zamanlama kapanmadi (Faz 5 bitti kriteri: WNS>=0, WHS>=0)" }

source [file join $ZC_ROOT zc_vivado_bd tcl export_xsa.tcl]
zc_export_xsa $ZC_BUILD_DIR $ZC_PROJ_NAME
