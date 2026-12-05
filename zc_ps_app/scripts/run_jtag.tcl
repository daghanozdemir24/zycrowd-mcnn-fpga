connect
puts "=== JTAG HEDEFLERI ==="
puts [targets]
targets -set -nocase -filter {name =~ "*APU*"}
rst -system
after 1000
puts "=== BITSTREAM YUKLENIYOR ==="
fpga -file build/vivado/zycrowd.bit
source build/vitis_ws/zc_platform/export/zc_platform/hw/sdt/ps7_init.tcl
ps7_init
ps7_post_config
targets -set -nocase -filter {name =~ "*A9*#0"}
puts "=== ELF YUKLENIYOR ==="
dow build/vitis_ws/zc_ps_app/build/zc_ps_app.elf
con
puts "=== CALISIYOR ==="
