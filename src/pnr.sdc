# Place-and-route constraints: the flow's own base.sdc plus a tighter slew limit.
# Signoff STA keeps base.sdc (0.75 ns, MAX_TRANSITION_CONSTRAINT); only the resizer
# steps see 0.65 ns, so what it repairs keeps headroom against the routed wires.
source $::env(SCRIPTS_DIR)/base.sdc
set_max_transition 0.65 [current_design]
