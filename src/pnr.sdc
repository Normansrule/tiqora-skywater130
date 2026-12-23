# Tiny Tapeout build, place and route only (src/config.json PNR_SDC_FILE):
# LibreLane's own base.sdc, then a tighter slew target for the resizer.
# Signoff STA keeps base.sdc and the PDK's 0.75 ns (src/signoff.sdc).
source $::env(SCRIPTS_DIR)/base.sdc
set_max_transition 0.7 [current_design]
