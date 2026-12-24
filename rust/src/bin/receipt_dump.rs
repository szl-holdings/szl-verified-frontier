//! Read real `szl-receipt/v1` files for independent Python/Rust acceptance.
//! Usage: receipt_dump legacy|jcs RECEIPT.json [RECEIPT.json ...]
//! or: receipt_dump reject RECEIPT.json
//! Canonical UTF-8 bytes are emitted before the lowercase digest on stdout.

use std::path::Path;
use szl_verified_frontier::receipt::{verify_chain, DigestAlgorithm, Receipt};

fn main() {
    if let Err(error) = run() {
        eprintln!("receipt_dump: {error}");
        std::process::exit(2);
    }
}

fn run() -> Result<(), String> {
    let mut args = std::env::args().skip(1);
    let command = args.next().ok_or_else(|| usage())?;
    let paths: Vec<_> = args.collect();
    if paths.is_empty() {
        return Err(usage());
    }
    if command == "reject" {
        if paths.len() != 1 {
            return Err("reject accepts exactly one receipt".to_string());
        }
        let path = Path::new(&paths[0]);
        let bytes = std::fs::read(path)
            .map_err(|error| format!("cannot read {}: {error}", path.display()))?;
        match Receipt::from_slice(&bytes) {
            Ok(_) => Err("malformed or unsafe receipt was accepted".to_string()),
            Err(error) => {
                println!("REJECT_OK {error}");
                Ok(())
            }
        }
    } else {
        let algorithm = match command.as_str() {
            "legacy" => DigestAlgorithm::Legacy,
            "jcs" => DigestAlgorithm::Jcs,
            _ => return Err(usage()),
        };
        let receipts = paths
            .iter()
            .map(Receipt::from_file)
            .collect::<Result<Vec<_>, _>>()?;
        if receipts.len() == 1 {
            let canonical = receipts[0].canonical_bytes(algorithm)?;
            let canonical = std::str::from_utf8(&canonical)
                .map_err(|_| "canonical receipt is not UTF-8".to_string())?;
            println!("{canonical}");
            println!("{}", receipts[0].digest(algorithm)?);
        } else {
            let digests = verify_chain(&receipts, algorithm)?;
            for digest in digests {
                println!("{digest}");
            }
            println!("CHAIN_OK {}", receipts.len());
        }
        Ok(())
    }
}

fn usage() -> String {
    "usage: receipt_dump legacy|jcs RECEIPT.json [RECEIPT.json ...] | receipt_dump reject RECEIPT.json".to_string()
}
