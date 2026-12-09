# =====================================================================
# zc_vivado_bd/tcl/build.tcl -- ZyCrowd Vivado 2024.1 tekrar uretilebilir proje (yalniz batch)
# Kullanim (repo kokunden):
#   Faz 0-6: vivado -mode batch -source zc_vivado_bd/tcl/build.tcl
#   Faz 7  : ZC_ENABLE_HDMI=1 vivado -mode batch -source zc_vivado_bd/tcl/build.tcl
# =====================================================================
set ZC_ROOT         [file normalize [file join [file dirname [info script]] .. ..]]
set ZC_PROJ_NAME    zycrowd
set ZC_BUILD_DIR    [file join $ZC_ROOT build vivado]
set ZC_PART         xc7z010clg400-1
set ZC_BOARD_GLOB   {digilentinc.com:zybo:*}
set ZC_IP_REPO      [file join $ZC_ROOT build hls ip_repo]
set ZC_BD_NAME      zycrowd_bd
set ZC_JOBS         4
set ZC_ENABLE_HDMI  [expr {[info exists ::env(ZC_ENABLE_HDMI)] ? $::env(ZC_ENABLE_HDMI) : 0}]
set ZC_DIGILENT_LIB [expr {[info exists ::env(ZC_DIGILENT_LIB)] ? $::env(ZC_DIGILENT_LIB) : [file normalize "~/vivado-library"]}]

file mkdir $ZC_BUILD_DIR
create_project $ZC_PROJ_NAME $ZC_BUILD_DIR -part $ZC_PART -force

set bp_list [lsort [get_board_parts -quiet $ZC_BOARD_GLOB]]
if {[llength $bp_list] == 0} {
    error "ZYBO board dosyasi bulunamadi: Vivado_init.tcl icinde set_param board.repoPaths ayarlayin"
}
set ZC_BOARD_PART [lindex $bp_list end]
puts "\[zycrowd\] board_part = $ZC_BOARD_PART | ZC_ENABLE_HDMI = $ZC_ENABLE_HDMI"
set_property board_part $ZC_BOARD_PART [current_project]

if {![file isdirectory [file join $ZC_IP_REPO conv_engine]]} {
    error "HLS IP yok: once 'make hls' (zc_hls_conv/run_hls.sh package)"
}

set ip_repos [list $ZC_IP_REPO]
if {$ZC_ENABLE_HDMI} {
    if {![file isdirectory [file join $ZC_DIGILENT_LIB ip dvi2rgb]]} {
        error "Digilent dvi2rgb IP yok: $ZC_DIGILENT_LIB/ip/dvi2rgb"
    }
    lappend ip_repos $ZC_DIGILENT_LIB
}
set_property ip_repo_paths $ip_repos [current_project]
update_ip_catalog -rebuild

if {$ZC_ENABLE_HDMI} {
    add_files -fileset constrs_1 -norecurse [file join $ZC_ROOT zc_vivado_bd constraints zycrowd_hdmi.xdc]
}

source [file join $ZC_ROOT zc_vivado_bd tcl bd_zycrowd.tcl]
zc_create_bd $ZC_BD_NAME $ZC_ENABLE_HDMI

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
set wns [get_property SLACK [get_timing_paths -max_paths 1 -nworst 1 -setup]]
set whs [get_property SLACK [get_timing_paths -max_paths 1 -nworst 1 -hold]]
puts "\[zycrowd\] WNS=$wns ns WHS=$whs ns"
if {$wns < 0 || $whs < 0} { puts "\[zycrowd\] UYARI: zamanlama kapanmadi" }

source [file join $ZC_ROOT zc_vivado_bd tcl export_xsa.tcl]
zc_export_xsa $ZC_BUILD_DIR $ZC_PROJ_NAME
