//! dot_dump: bit-level witness for the dot_f64 differential harness.
//! Reads 2N whitespace-separated f64 values (a then b) from stdin,
//! computes szl_verified_frontier::dot_f64(a, b) and prints the result
//! as a 16-hex-digit u64 bit pattern. Stdlib only. No FMA, strict
//! left-to-right summation exactly as the library kernel does.

use std::io::Read;

fn main() {
    let mut raw = String::new();
    std::io::stdin().read_to_string(&mut raw).expect("stdin read");
    let vals: Vec<f64> = raw
        .split_whitespace()
        .map(|t| t.parse::<f64>().expect("f64 parse"))
        .collect();
    if vals.len() % 2 != 0 {
        panic!("odd token count: expected 2N values (a then b)");
    }
    let n = vals.len() / 2;
    let (a, b) = vals.split_at(n);
    match szl_verified_frontier::dot_f64(a, b) {
        Ok(x) => println!("{:016x}", x.to_bits()),
        Err(e) => {
            eprintln!("dot_f64 error: {}", e);
            std::process::exit(2);
        }
    }
}