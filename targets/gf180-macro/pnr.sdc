# EXPERIMENT: place-and-route constraints tighter than signoff. LibreLane's
# base SDC, then a stricter max transition and capacitance so the resizer
# repairs with room for the extracted wire load. Signoff keeps the PDK limits.
source $::env(SCRIPTS_DIR)/base.sdc
set_max_transition 2.0 [current_design]
set_max_capacitance 0.15 [current_design]
