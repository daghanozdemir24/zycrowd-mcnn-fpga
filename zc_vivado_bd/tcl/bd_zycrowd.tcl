# =====================================================================
# zc_vivado_bd/tcl/bd_zycrowd.tcl -- ZyCrowd block design (Faz 0-6 + Faz 7 HDMI)
# =====================================================================
set ZC_FCLK0_MHZ    100
set ZC_HP_WIDTH     64
set ZC_CTRL_BASE    0x40000000
set ZC_CTRL_RANGE   64K
set ZC_HLS_VLNV     xilinx.com:hls:conv_engine:1.0
set ZC_PS7_VLNV     xilinx.com:ip:processing_system7:5.5
set ZC_INTC_IP      {New AXI Interconnect}

proc zc_axi_auto {master slave target {intc_ip ""}} {
    global ZC_INTC_IP
    if {$intc_ip eq ""} { set intc_ip $ZC_INTC_IP }
    set clk /processing_system7_0/FCLK_CLK0
    apply_bd_automation -rule xilinx.com:bd_rule:axi4 \
        -config [list Clk_master $clk Clk_slave $clk Clk_xbar $clk Master $master Slave $slave \
            ddr_seg Auto intc_ip $intc_ip master_apm 0] $target
}

proc zc_create_bd {bd_name {enable_hdmi 0}} {
    global ZC_FCLK0_MHZ ZC_HP_WIDTH ZC_CTRL_BASE ZC_CTRL_RANGE ZC_HLS_VLNV ZC_PS7_VLNV
    create_bd_design $bd_name

    set ps [create_bd_cell -type ip -vlnv $ZC_PS7_VLNV processing_system7_0]
    apply_bd_automation -rule xilinx.com:bd_rule:processing_system7 \
        -config {make_external "FIXED_IO, DDR" apply_board_preset "1" Master "Disable" Slave "Disable"} $ps
    set_property -dict [list \
        CONFIG.PCW_USE_M_AXI_GP0              {1} \
        CONFIG.PCW_USE_S_AXI_HP0              {1} \
        CONFIG.PCW_S_AXI_HP0_DATA_WIDTH       $ZC_HP_WIDTH \
        CONFIG.PCW_USE_S_AXI_HP1              {1} \
        CONFIG.PCW_S_AXI_HP1_DATA_WIDTH       $ZC_HP_WIDTH \
        CONFIG.PCW_FPGA0_PERIPHERAL_FREQMHZ   $ZC_FCLK0_MHZ \
        CONFIG.PCW_USE_FABRIC_INTERRUPT       {1} \
        CONFIG.PCW_IRQ_F2P_INTR               {1} ] $ps

    set cnn [create_bd_cell -type ip -vlnv $ZC_HLS_VLNV conv_engine_0]

    zc_axi_auto /processing_system7_0/M_AXI_GP0 /conv_engine_0/s_axi_control [get_bd_intf_pins conv_engine_0/s_axi_control]
    zc_axi_auto /conv_engine_0/m_axi_gmem0 /processing_system7_0/S_AXI_HP0 [get_bd_intf_pins processing_system7_0/S_AXI_HP0]
    zc_axi_auto /conv_engine_0/m_axi_gmem1 /processing_system7_0/S_AXI_HP1 [get_bd_intf_pins processing_system7_0/S_AXI_HP1]

    if {!$enable_hdmi} {
        connect_bd_net [get_bd_pins conv_engine_0/interrupt] [get_bd_pins processing_system7_0/IRQ_F2P]
    } else {
        set rst100 [lindex [get_bd_cells -filter {VLNV =~ *proc_sys_reset*}] 0]

        # HP2 (64-bit VDMA S2MM) + FCLK_CLK1 (200 MHz dvi2rgb RefClk)
        set_property -dict [list \
            CONFIG.PCW_USE_S_AXI_HP2              {1} \
            CONFIG.PCW_S_AXI_HP2_DATA_WIDTH       $ZC_HP_WIDTH \
            CONFIG.PCW_EN_CLK1_PORT               {1} \
            CONFIG.PCW_FPGA1_PERIPHERAL_FREQMHZ   {200} ] $ps

        set rst200 [create_bd_cell -type ip -vlnv xilinx.com:ip:proc_sys_reset:5.0 rst_ps7_200M]
        connect_bd_net [get_bd_pins processing_system7_0/FCLK_CLK1] [get_bd_pins rst_ps7_200M/slowest_sync_clk]
        connect_bd_net [get_bd_pins processing_system7_0/FCLK_RESET0_N] [get_bd_pins rst_ps7_200M/ext_reset_in]

        set const1 [create_bd_cell -type ip -vlnv xilinx.com:ip:xlconstant:1.1 const_1]
        set_property -dict [list CONFIG.CONST_WIDTH {1} CONFIG.CONST_VAL {1}] $const1
        set const0 [create_bd_cell -type ip -vlnv xilinx.com:ip:xlconstant:1.1 const_0]
        set_property -dict [list CONFIG.CONST_WIDTH {1} CONFIG.CONST_VAL {0}] $const0

        # Digilent dvi2rgb: EDID (dgl_720p_cea) kaynaga tercihli kip olarak 1280x720@60 (74,25 MHz) ilan eder.
        # kClkRange=2 -> MMCM >=60 MHz piksel saati icin ayarlanir (CLKIN1_PERIOD = 2*6 = 12 ns).
        # EDID ile kClkRange ve zycrowd_hdmi.xdc saati AYNI kipi gostermeli; aksi halde PLL kilitlenmez.
        set dvi [create_bd_cell -type ip -vlnv digilentinc.com:ip:dvi2rgb:2.0 dvi2rgb_0]
        set_property -dict [list \
            CONFIG.kEmulateDDC    {true} \
            CONFIG.kRstActiveHigh {false} \
            CONFIG.kAddBUFG       {true} \
            CONFIG.kClkRange      {2} \
            CONFIG.kEdidFileName  {dgl_720p_cea.data} \
            CONFIG.kDebug         {false} ] $dvi

        connect_bd_net [get_bd_pins processing_system7_0/FCLK_CLK1] [get_bd_pins dvi2rgb_0/RefClk]
        connect_bd_net [get_bd_pins rst_ps7_200M/peripheral_aresetn] [get_bd_pins dvi2rgb_0/aRst_n]
        connect_bd_net [get_bd_pins const_1/dout] [get_bd_pins dvi2rgb_0/pRst_n]

        # Dis HDMI portlari (zycrowd_hdmi.xdc ile birebir ayni isimler)
        set p_tmds [create_bd_intf_port -mode Slave -vlnv digilentinc.com:interface:tmds_rtl:1.0 hdmi_in]
        connect_bd_intf_net $p_tmds [get_bd_intf_pins dvi2rgb_0/TMDS]

        set p_ddc [create_bd_intf_port -mode Master -vlnv xilinx.com:interface:iic_rtl:1.0 hdmi_in_ddc]
        connect_bd_intf_net [get_bd_intf_pins dvi2rgb_0/DDC] $p_ddc

        set p_hpd [create_bd_port -dir O -from 0 -to 0 hdmi_in_hpd]
        connect_bd_net [get_bd_pins const_1/dout] $p_hpd

        set p_oen [create_bd_port -dir O -from 0 -to 0 hdmi_out_en]
        connect_bd_net [get_bd_pins const_0/dout] $p_oen

        # pLocked=0 iken v_vid_in_axi4s reset'te tutulur
        set inv [create_bd_cell -type ip -vlnv xilinx.com:ip:util_vector_logic:2.0 inv_plocked]
        set_property -dict [list CONFIG.C_OPERATION {not} CONFIG.C_SIZE {1}] $inv
        connect_bd_net [get_bd_pins dvi2rgb_0/pLocked] [get_bd_pins inv_plocked/Op1]

        # Video In to AXI4-Stream (asenkron PixelClk -> 100 MHz FCLK_CLK0)
        set vid [create_bd_cell -type ip -vlnv xilinx.com:ip:v_vid_in_axi4s:5.0 v_vid_in_axi4s_0]
        set_property -dict [list \
            CONFIG.C_HAS_ASYNC_CLK         {1} \
            CONFIG.C_M_AXIS_VIDEO_FORMAT   {2} \
            CONFIG.C_ADDR_WIDTH            {10} ] $vid

        connect_bd_intf_net [get_bd_intf_pins dvi2rgb_0/RGB] [get_bd_intf_pins v_vid_in_axi4s_0/vid_io_in]
        connect_bd_net [get_bd_pins dvi2rgb_0/PixelClk] [get_bd_pins v_vid_in_axi4s_0/vid_io_in_clk]
        connect_bd_net [get_bd_pins const_1/dout] [get_bd_pins v_vid_in_axi4s_0/vid_io_in_ce]
        connect_bd_net [get_bd_pins inv_plocked/Res] [get_bd_pins v_vid_in_axi4s_0/vid_io_in_reset]
        connect_bd_net [get_bd_pins processing_system7_0/FCLK_CLK0] [get_bd_pins v_vid_in_axi4s_0/aclk]
        connect_bd_net [get_bd_pins const_1/dout] [get_bd_pins v_vid_in_axi4s_0/aclken]
        connect_bd_net [get_bd_pins const_1/dout] [get_bd_pins v_vid_in_axi4s_0/axis_enable]
        connect_bd_net [get_bd_pins ${rst100}/peripheral_aresetn] [get_bd_pins v_vid_in_axi4s_0/aresetn]

        # AXI VDMA (yalniz S2MM, 3 kare halkasi, 24-bit RGB -> 64-bit HP2)
        set vdma [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_vdma:6.3 axi_vdma_0]
        set_property -dict [list \
            CONFIG.c_include_mm2s              {0} \
            CONFIG.c_include_s2mm              {1} \
            CONFIG.c_num_fstores               {3} \
            CONFIG.c_m_axi_s2mm_data_width     {64} \
            CONFIG.c_s2mm_max_burst_length     {16} \
            CONFIG.c_s2mm_linebuffer_depth     {2048} \
            CONFIG.c_s2mm_genlock_mode         {0} \
            CONFIG.c_include_s2mm_dre          {0} \
            CONFIG.c_s_axis_s2mm_tdata_width   {24} ] $vdma

        connect_bd_intf_net [get_bd_intf_pins v_vid_in_axi4s_0/video_out] [get_bd_intf_pins axi_vdma_0/S_AXIS_S2MM]
        connect_bd_net [get_bd_pins processing_system7_0/FCLK_CLK0] [get_bd_pins axi_vdma_0/s_axis_s2mm_aclk]

        zc_axi_auto /processing_system7_0/M_AXI_GP0 /axi_vdma_0/S_AXI_LITE [get_bd_intf_pins axi_vdma_0/S_AXI_LITE] Auto
        zc_axi_auto /axi_vdma_0/M_AXI_S2MM /processing_system7_0/S_AXI_HP2 [get_bd_intf_pins processing_system7_0/S_AXI_HP2]

        # IRQ birlestirme: In0 = conv_engine (GIC ID 61), In1 = axi_vdma (GIC ID 62)
        set irqcat [create_bd_cell -type ip -vlnv xilinx.com:ip:xlconcat:2.1 xlconcat_0]
        set_property -dict [list CONFIG.NUM_PORTS {2}] $irqcat
        connect_bd_net [get_bd_pins conv_engine_0/interrupt] [get_bd_pins xlconcat_0/In0]
        connect_bd_net [get_bd_pins axi_vdma_0/s2mm_introut] [get_bd_pins xlconcat_0/In1]
        connect_bd_net [get_bd_pins xlconcat_0/dout] [get_bd_pins processing_system7_0/IRQ_F2P]
    }

    assign_bd_address
    set seg [get_bd_addr_segs -of_objects [get_bd_addr_spaces processing_system7_0/Data] -filter {NAME =~ *conv_engine_0*}]
    if {[llength $seg]} {
        set_property offset $ZC_CTRL_BASE $seg
        set_property range  $ZC_CTRL_RANGE $seg
    }
    validate_bd_design
    save_bd_design
}
