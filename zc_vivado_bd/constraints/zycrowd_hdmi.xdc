## =============================================================================
## zc_vivado_bd/constraints/zycrowd_hdmi.xdc -- YALNIZ FAZ 7 (HDMI-in: dvi2rgb + VDMA)
## Faz 0-6'da bu dosya projeye EKLENMEZ (PS pinleri FIXED_IO ile board preset'ten gelir).
## Pin numaralarini Digilent'in ZYBO (rev. B) master XDC dosyasindan birebir kopyalayin
## (Digilent digilent-xdc deposu, ZYBO_Master.xdc). Asagidaki port adlari bd_zycrowd.tcl'nin
## Faz 7 ekindeki dis port adlariyla ayni olmalidir.
## =============================================================================
## Gorevi: TMDS saat cifti (dvi2rgb TMDS_Clk_p/n) | IOSTANDARD: TMDS_33
# set_property -dict { PACKAGE_PIN <ZYBO_Master.xdc: hdmi_clk_p> IOSTANDARD TMDS_33 } [get_ports hdmi_in_clk_p]
# set_property -dict { PACKAGE_PIN <ZYBO_Master.xdc: hdmi_clk_n> IOSTANDARD TMDS_33 } [get_ports hdmi_in_clk_n]
## Gorevi: TMDS veri ciftleri 0..2
# set_property -dict { PACKAGE_PIN <hdmi_d_p[0]> IOSTANDARD TMDS_33 } [get_ports {hdmi_in_data_p[0]}]
# set_property -dict { PACKAGE_PIN <hdmi_d_n[0]> IOSTANDARD TMDS_33 } [get_ports {hdmi_in_data_n[0]}]
# set_property -dict { PACKAGE_PIN <hdmi_d_p[1]> IOSTANDARD TMDS_33 } [get_ports {hdmi_in_data_p[1]}]
# set_property -dict { PACKAGE_PIN <hdmi_d_n[1]> IOSTANDARD TMDS_33 } [get_ports {hdmi_in_data_n[1]}]
# set_property -dict { PACKAGE_PIN <hdmi_d_p[2]> IOSTANDARD TMDS_33 } [get_ports {hdmi_in_data_p[2]}]
# set_property -dict { PACKAGE_PIN <hdmi_d_n[2]> IOSTANDARD TMDS_33 } [get_ports {hdmi_in_data_n[2]}]
## Gorevi: DDC (EDID) I2C, hot-plug, HDMI_OUT_EN = 0 (Sink rolu, ZYBO RM Tablo 6) | IOSTANDARD: LVCMOS33
# set_property -dict { PACKAGE_PIN <hdmi_scl> IOSTANDARD LVCMOS33 } [get_ports hdmi_in_ddc_scl_io]
# set_property -dict { PACKAGE_PIN <hdmi_sda> IOSTANDARD LVCMOS33 } [get_ports hdmi_in_ddc_sda_io]
# set_property -dict { PACKAGE_PIN <hdmi_hpd> IOSTANDARD LVCMOS33 } [get_ports {hdmi_in_hpd[0]}]
# set_property -dict { PACKAGE_PIN <hdmi_out_en> IOSTANDARD LVCMOS33 } [get_ports {hdmi_out_en[0]}]
