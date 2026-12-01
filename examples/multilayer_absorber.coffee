# COFFEE v0.1 — broadband rigid-backed multilayer absorber
# Porous foam layer + air gap in front of a rigid wall.
# Reference slice for szl-verified-frontier Phase 1.

material air {
    density: 1.2 kg/m3,
    sound_speed: 343 m/s,
}

# Light, slow effective-foam layer over an air gap in front of a rigid wall.
# Design selected by grid sweep: certified absorption band 690-2000 Hz.
material porous_foam {
    density: 8 kg/m3,
    sound_speed: 80 m/s,
    loss_factor: 0.6,
}

stack absorber {
    layer porous_foam 0.10 m,
    layer air 0.15 m,
    backing rigid,
}

band broadband {
    from: 200 Hz,
    to: 2000 Hz,
    points: 361,
}

target high_absorption {
    absorption_min: 0.90,
}

program broadband_absorber {
    medium: air,
    stack: absorber,
    band: broadband,
    target: high_absorption,
}
