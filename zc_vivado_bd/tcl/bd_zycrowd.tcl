# =============================================================================
# zc_vivado_bd/tcl/bd_zycrowd.tcl -- ZyCrowd block design
#   processing_system7_0 (ZYBO preset) : M_AXI_GP0, S_AXI_HP0 (64b), S_AXI_HP1 (64b), FCLK_CLK0, IRQ_F2P
#   conv_engine_0 (zc_hls_conv)        : s_axi_control <- GP0, m_axi_gmem0 -> HP0, m_axi_gmem1 -> HP1
#   AXI Interconnect x3 (SmartConnect DEGIL), Processor System Reset (otomatik)
# =============================================================================
set ZC_FCLK0_MHZ      100          ;# Gorevi: PL saati FCLK_CLK0 (hedef 125) | Birim: MHz | Bagimlilik: hls_config.cfg clock=10ns, bench_uart.py FCLK_MHZ
set ZC_HP_WIDTH       64           ;# Gorevi: HP0/HP1 veri genisligi | Birim: bit | Bagimlilik: conv_engine.h word_t
set ZC_CTRL_BASE      0x40000000   ;# Gorevi: conv_engine s_axi_control taban adresi (GP0) | Birim: adres | Bagimlilik: xparameters.h *_CONV_ENGINE_0_BASEADDR
set ZC_CTRL_RANGE     64K          ;# Gorevi: kontrol yazmac penceresi | Birim: bayt
set ZC_HLS_VLNV       xilinx.com:hls:conv_engine:1.0   ;# Gorevi: HLS IP VLNV (IP Catalog'da teyit edin) | Bagimlilik: hls_config.cfg syn.top
set ZC_PS7_VLNV       xilinx.com:ip:processing_system7:5.5 ;# Gorevi: PS7 IP surumu (Vivado 2024.1)
set ZC_INTC_IP        {New AXI Interconnect}           ;# Gorevi: otomasyonun SmartConnect yerine AXI Interconnect eklemesi

proc zc_axi_auto {master slave target} {
    # Gorevi: tek saat (FCLK_CLK0) ve AXI Interconnect ile baglanti otomasyonu
    global ZC_INTC_IP
    set clk /processing_system7_0/FCLK_CLK0
    apply_bd_automation -rule xilinx.com:bd_rule:axi4 \
        -config [list Clk_master $clk Clk_slave $clk Clk_xbar $clk Master $master Slave $slave \
                      ddr_seg Auto intc_ip $ZC_INTC_IP master_apm 0] $target
}

proc zc_create_bd {bd_name} {
    global ZC_FCLK0_MHZ ZC_HP_WIDTH ZC_CTRL_BASE ZC_CTRL_RANGE ZC_HLS_VLNV ZC_PS7_VLNV
    create_bd_design $bd_name

    set ps [create_bd_cell -type ip -vlnv $ZC_PS7_VLNV processing_system7_0]
    apply_bd_automation -rule xilinx.com:bd_rule:processing_system7 \
        -config {make_external "FIXED_IO, DDR" apply_board_preset "1" Master "Disable" Slave "Disable"} $ps
    set_property -dict [list \
        CONFIG.PCW_USE_M_AXI_GP0          {1} \
        CONFIG.PCW_USE_S_AXI_HP0          {1} \
        CONFIG.PCW_S_AXI_HP0_DATA_WIDTH   $ZC_HP_WIDTH \
        CONFIG.PCW_USE_S_AXI_HP1          {1} \
        CONFIG.PCW_S_AXI_HP1_DATA_WIDTH   $ZC_HP_WIDTH \
        CONFIG.PCW_FPGA0_PERIPHERAL_FREQMHZ $ZC_FCLK0_MHZ \
        CONFIG.PCW_USE_FABRIC_INTERRUPT   {1} \
        CONFIG.PCW_IRQ_F2P_INTR           {1} ] $ps

    set cnn [create_bd_cell -type ip -vlnv $ZC_HLS_VLNV conv_engine_0]

    zc_axi_auto /processing_system7_0/M_AXI_GP0 /conv_engine_0/s_axi_control [get_bd_intf_pins conv_engine_0/s_axi_control]
    zc_axi_auto /conv_engine_0/m_axi_gmem0 /processing_system7_0/S_AXI_HP0 [get_bd_intf_pins processing_system7_0/S_AXI_HP0]
    zc_axi_auto /conv_engine_0/m_axi_gmem1 /processing_system7_0/S_AXI_HP1 [get_bd_intf_pins processing_system7_0/S_AXI_HP1]

    # IRQ_F2P[0] -> GIC SPI ID 61 (XPS_FPGA0_INT_ID). Faz 7'de VDMA eklenince xlconcat konur (In0 = conv_engine).
    connect_bd_net [get_bd_pins conv_engine_0/interrupt] [get_bd_pins processing_system7_0/IRQ_F2P]

    assign_bd_address
    set seg [get_bd_addr_segs -of_objects [get_bd_addr_spaces processing_system7_0/Data] -filter {NAME =~ *conv_engine_0*}]
    if {[llength $seg]} {
        set_property offset $ZC_CTRL_BASE $seg
        set_property range  $ZC_CTRL_RANGE $seg
    }
    validate_bd_design
    save_bd_design
}
