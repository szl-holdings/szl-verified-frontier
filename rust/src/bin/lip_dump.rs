//! lip_dump: witness for the lip_write_interp_v1 differential harness.
//! Protocol: stdin carries one case per line:
//!   alpha d h0..h{d-1} delta0..delta{d-1}
//! For each case print one line:
//!   d 16-hex f64 bit patterns of interp_reference, then " | ", then
//!   d 16-hex bit patterns of interp_fused.
//! Stdlib only. Fail-closed on malformed input (exit 2, no partial output
//! for the malformed line).

use std::io::{BufRead, Write};

fn main() {
    let stdin = std::io::stdin();
    let stdout = std::io::stdout();
    let mut out = stdout.lock();
    for (idx, line) in stdin.lock().lines().enumerate() {
        let line = line.expect("stdin read");
        let toks: Vec<&str> = line.split_whitespace().collect();
        if toks.len() < 2 {
            eprintln!("case {}: expected alpha d and vectors", idx);
            std::process::exit(2);
        }
        let alpha: f64 = match toks[0].parse() {
            Ok(v) => v,
            Err(_) => {
                eprintln!("case {}: bad alpha", idx);
                std::process::exit(2);
            }
        };
        let d: usize = match toks[1].parse() {
            Ok(v) => v,
            Err(_) => {
                eprintln!("case {}: bad d", idx);
                std::process::exit(2);
            }
        };
        if toks.len() != 2 + 2 * d {
            eprintln!("case {}: token count {} != {}", idx, toks.len(), 2 + 2 * d);
            std::process::exit(2);
        }
        let h: Vec<f64> = toks[2..2 + d]
            .iter()
            .map(|t| t.parse::<f64>().expect("h f64 parse"))
            .collect();
        let delta: Vec<f64> = toks[2 + d..]
            .iter()
            .map(|t| t.parse::<f64>().expect("delta f64 parse"))
            .collect();
        let ref_o = match szl_verified_frontier::lip_write::interp_reference(&h, &delta, alpha) {
            Ok(v) => v,
            Err(e) => {
                eprintln!("case {}: interp_reference error: {}", idx, e);
                std::process::exit(3);
            }
        };
        let fused = match szl_verified_frontier::lip_write::interp_fused(&h, &delta, alpha) {
            Ok(v) => v,
            Err(e) => {
                eprintln!("case {}: interp_fused error: {}", idx, e);
                std::process::exit(3);
            }
        };
        for (i, x) in ref_o.iter().enumerate() {
            if i > 0 {
                write!(out, " ").expect("write");
            }
            write!(out, "{:016x}", x.to_bits()).expect("write");
        }
        write!(out, " | ").expect("write");
        for (i, x) in fused.iter().enumerate() {
            if i > 0 {
                write!(out, " ").expect("write");
            }
            write!(out, "{:016x}", x.to_bits()).expect("write");
        }
        writeln!(out).expect("write");
    }
}
