## =====================================================================
## zc_vivado_bd/constraints/zycrowd_hdmi.xdc -- YALNIZ FAZ 7 (HDMI-in)
## Kaynak: Digilent Zybo-Master.xdc (ZYBO Rev. B)
## =====================================================================
## TMDS saat cifti
set_property -dict { PACKAGE_PIN H16 IOSTANDARD TMDS_33 } [get_ports hdmi_in_clk_p]
set_property -dict { PACKAGE_PIN H17 IOSTANDARD TMDS_33 } [get_ports hdmi_in_clk_n]

## TMDS veri ciftleri 0..2
set_property -dict { PACKAGE_PIN D19 IOSTANDARD TMDS_33 } [get_ports {hdmi_in_data_p[0]}]
set_property -dict { PACKAGE_PIN D20 IOSTANDARD TMDS_33 } [get_ports {hdmi_in_data_n[0]}]
set_property -dict { PACKAGE_PIN C20 IOSTANDARD TMDS_33 } [get_ports {hdmi_in_data_p[1]}]
set_property -dict { PACKAGE_PIN B20 IOSTANDARD TMDS_33 } [get_ports {hdmi_in_data_n[1]}]
set_property -dict { PACKAGE_PIN B19 IOSTANDARD TMDS_33 } [get_ports {hdmi_in_data_p[2]}]
set_property -dict { PACKAGE_PIN A20 IOSTANDARD TMDS_33 } [get_ports {hdmi_in_data_n[2]}]

## DDC (EDID) I2C, hot-plug (HPD=1), HDMI_OUT_EN=0 (Sink rolu)
set_property -dict { PACKAGE_PIN G17 IOSTANDARD LVCMOS33 } [get_ports hdmi_in_ddc_scl_io]
set_property -dict { PACKAGE_PIN G18 IOSTANDARD LVCMOS33 } [get_ports hdmi_in_ddc_sda_io]
set_property -dict { PACKAGE_PIN E18 IOSTANDARD LVCMOS33 } [get_ports {hdmi_in_hpd[0]}]
set_property -dict { PACKAGE_PIN F17 IOSTANDARD LVCMOS33 } [get_ports {hdmi_out_en[0]}]

## TMDS piksel saati (kClkRange=5 -> CLKIN1_PERIOD=30 ns, 640x480@60Hz=25.175 MHz)
create_clock -period 30.000 -name hdmi_in_clk [get_ports hdmi_in_clk_p]
