# =============================================================================
# zc_vivado_bd/tcl/export_xsa.tcl -- XSA (bitstream dahil) ve .bit kopyasi
# Cikti: build/vivado/zycrowd.xsa -> zc_ps_app/scripts/create_ws.py ZC_XSA
# =============================================================================
proc zc_export_xsa {build_dir proj_name} {
    set xsa [file join $build_dir ${proj_name}.xsa]     ;# Gorevi: Vitis platform girdisi | Bagimlilik: create_ws.py ZC_XSA
    set bit [file join $build_dir ${proj_name}.bit]     ;# Gorevi: bitstream kopyasi (Releases icin)
    write_hw_platform -fixed -include_bit -force -file $xsa
    set run_bit [glob -nocomplain [file join [get_property DIRECTORY [get_runs impl_1]] *.bit]]
    if {[llength $run_bit]} { file copy -force [lindex $run_bit 0] $bit }
    puts "\[zycrowd\] XSA: $xsa"
}
