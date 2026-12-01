//! Read Z0, layer count, layer parameters, frequency count and frequencies.
//! Print one finite model absorption value per frequency.
use std::io::{self, Read};
use std::str::SplitWhitespace;

fn scalar(tokens: &mut SplitWhitespace<'_>) -> Result<f64, &'static str> {
    let value: f64 = tokens.next().ok_or("missing value")?.parse().map_err(|_| "invalid f64")?;
    if value.is_finite() { Ok(value) } else { Err("non-finite input") }
}

fn count(tokens: &mut SplitWhitespace<'_>) -> Result<usize, &'static str> {
    let value = tokens.next().ok_or("missing count")?.parse::<usize>().map_err(|_| "invalid count")?;
    if value > 0 { Ok(value) } else { Err("empty layer or frequency list") }
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mut raw = String::new();
    io::stdin().read_to_string(&mut raw)?;
    let mut tokens = raw.split_whitespace();
    let z0 = scalar(&mut tokens)?;
    let n_layers = count(&mut tokens)?;
    let mut layers = Vec::new();
    for _ in 0..n_layers {
        layers.push((scalar(&mut tokens)?, scalar(&mut tokens)?, scalar(&mut tokens)?, scalar(&mut tokens)?));
    }
    let n_freq = count(&mut tokens)?;
    for _ in 0..n_freq {
        let frequency = scalar(&mut tokens)?;
        let alpha = szl_verified_frontier::tmm::absorption_at(&layers, z0, frequency);
        if !alpha.is_finite() {
            return Err("non-finite absorption".into());
        }
        println!("{alpha:.17e}");
    }
    if tokens.next().is_some() {
        return Err("trailing input".into());
    }
    Ok(())
}
