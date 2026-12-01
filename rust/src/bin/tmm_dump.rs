//! tmm_dump: bit-level witness for the coffee_tmm_1d:v1 differential harness.
//! Stdin format (whitespace-separated f64 tokens):
//!   Z0 N LAYERS... M FREQS...
//! Layers: N groups of "density sound_speed loss_factor thickness_m".
//! The exact frequency grid is fed by the harness (python computes it via the
//! canonical solver path), isolating the kernel differential from grid
//! arithmetic. Prints M alphas, one per line, at 17 significant digits.
//! Fail-closed: any parse or kernel panic aborts with nonzero exit.

use std::io::Read;

fn main() {
    let mut raw = String::new();
    std::io::stdin().read_to_string(&mut raw).expect("stdin read");
    let mut tok = raw.split_whitespace();
    let mut next = || tok.next().expect("unexpected EOF").parse::<f64>().expect("f64 parse");
    let z0 = next();
    let n_layers = next() as usize;
    let mut layers = Vec::with_capacity(n_layers);
    for _ in 0..n_layers {
        let rho = next();
        let c = next();
        let eta = next();
        let d = next();
        layers.push((rho, c, eta, d));
    }
    let m = next() as usize;
    let mut freqs = Vec::with_capacity(m);
    for _ in 0..m {
        freqs.push(next());
    }
    for f in freqs {
        let a = szl_verified_frontier::tmm::absorption_at(&layers, z0, f);
        println!("{:.17e}", a);
    }
}
