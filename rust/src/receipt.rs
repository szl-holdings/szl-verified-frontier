//! Reader and digest parity for `szl-receipt/v1`.
//!
//! Legacy is Python's `json.dumps(..., sort_keys=True, separators=(",", ":"))`
//! (including `ensure_ascii=True` and Python float repr). Jcs is RFC 8785.
//! Neither algorithm is inferred from a pointer: callers select the scheme used
//! to create it. Digests cover the parsed object, never source-file whitespace.

use ryu_js::Buffer as RyuBuffer;
use sha2::{Digest, Sha256};
use std::collections::BTreeMap;
use std::fs;
use std::path::Path;

const SCHEMA: &str = "szl-receipt/v1";
const REQUIRED: [&str; 13] = [
    "schema",
    "kind",
    "contract_id",
    "kernel_version",
    "toolchain",
    "inputs_sha256",
    "fp_mode",
    "backend",
    "result",
    "tolerances",
    "assumptions",
    "prior_receipt",
    "created_at",
];

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum DigestAlgorithm {
    Legacy,
    Jcs,
}

#[derive(Clone, Debug, PartialEq)]
enum Json {
    Null,
    Bool(bool),
    Number(Number),
    String(String),
    Array(Vec<Json>),
    Object(BTreeMap<String, Json>),
}

#[derive(Clone, Debug, PartialEq)]
enum Number {
    // JSON integers are arbitrary precision in Python. Keep their validated
    // decimal spelling for legacy; JCS checks its interoperable range.
    Integer(String),
    Float(f64),
}

/// A syntactically valid, required-field-checked `szl-receipt/v1` document.
#[derive(Clone, Debug)]
pub struct Receipt {
    object: BTreeMap<String, Json>,
}

impl Receipt {
    pub fn from_slice(input: &[u8]) -> Result<Self, String> {
        let text = std::str::from_utf8(input).map_err(|_| "receipt is not UTF-8".to_string())?;
        let mut parser = Parser::new(text);
        let value = parser.document()?;
        let Json::Object(object) = value else {
            return Err("receipt is not a JSON object".to_string());
        };
        validate(&object)?;
        Ok(Self { object })
    }

    pub fn from_file(path: impl AsRef<Path>) -> Result<Self, String> {
        let path = path.as_ref();
        let bytes =
            fs::read(path).map_err(|error| format!("cannot read {}: {error}", path.display()))?;
        Self::from_slice(&bytes)
    }

    pub fn canonical_bytes(&self, algorithm: DigestAlgorithm) -> Result<Vec<u8>, String> {
        let mut out = String::new();
        write_object(&self.object, algorithm, &mut out)?;
        Ok(out.into_bytes())
    }

    pub fn digest(&self, algorithm: DigestAlgorithm) -> Result<String, String> {
        Ok(hex(&Sha256::digest(&self.canonical_bytes(algorithm)?)))
    }

    /// `None` is a chain head. A present pointer is exactly 64 lowercase hex
    /// characters, as required by the established legacy/JCS digest functions.
    pub fn prior_receipt(&self) -> Option<&str> {
        match self.object.get("prior_receipt") {
            Some(Json::String(pointer)) => Some(pointer),
            _ => None,
        }
    }
}

/// Verify an ordered parent/child chain under one explicitly selected scheme.
/// Returns the recomputed digests; no receipt or pointer is modified.
pub fn verify_chain(
    receipts: &[Receipt],
    algorithm: DigestAlgorithm,
) -> Result<Vec<String>, String> {
    let Some(head) = receipts.first() else {
        return Err("empty receipt chain".to_string());
    };
    if head.prior_receipt().is_some() {
        return Err("chain head has a prior_receipt pointer".to_string());
    }
    let mut digests = Vec::with_capacity(receipts.len());
    for receipt in receipts {
        digests.push(receipt.digest(algorithm)?);
    }
    for (index, pair) in receipts.windows(2).enumerate() {
        let expected = pair[1]
            .prior_receipt()
            .ok_or_else(|| format!("receipt {} has no parent pointer", index + 1))?;
        if expected != digests[index] {
            return Err(format!(
                "receipt {} pointer does not match parent digest",
                index + 1
            ));
        }
    }
    Ok(digests)
}

fn validate(object: &BTreeMap<String, Json>) -> Result<(), String> {
    for field in REQUIRED {
        if !object.contains_key(field) {
            return Err(format!("missing required field: {field}"));
        }
    }
    if object.get("schema") != Some(&Json::String(SCHEMA.to_string())) {
        return Err("receipt schema is not szl-receipt/v1".to_string());
    }
    for field in ["kind", "contract_id", "fp_mode", "backend", "created_at"] {
        if !matches!(object.get(field), Some(Json::String(_))) {
            return Err(format!("field {field} is not a string"));
        }
    }
    for field in ["toolchain", "inputs_sha256", "result", "tolerances"] {
        if !matches!(object.get(field), Some(Json::Object(_))) {
            return Err(format!("field {field} is not an object"));
        }
    }
    let Some(Json::Number(Number::Integer(version))) = object.get("kernel_version") else {
        return Err("kernel_version is not an integer".to_string());
    };
    if version.parse::<u64>().map_or(true, |version| version < 1) {
        return Err("kernel_version is not a positive supported integer".to_string());
    }
    let Some(Json::Array(assumptions)) = object.get("assumptions") else {
        return Err("assumptions is not an array".to_string());
    };
    if !assumptions
        .iter()
        .all(|item| matches!(item, Json::String(_)))
    {
        return Err("assumptions contains a non-string".to_string());
    }
    match object.get("prior_receipt") {
        Some(Json::Null) => {}
        Some(Json::String(pointer))
            if pointer.len() == 64
                && pointer
                    .bytes()
                    .all(|byte| byte.is_ascii_digit() || (b'a'..=b'f').contains(&byte)) => {}
        _ => return Err("prior_receipt is not null or a lowercase SHA-256 digest".to_string()),
    }
    Ok(())
}

fn write_object(
    object: &BTreeMap<String, Json>,
    algorithm: DigestAlgorithm,
    out: &mut String,
) -> Result<(), String> {
    out.push('{');
    // BTreeMap<String> orders Unicode scalar values, as Python does for legacy.
    // JCS instead compares UTF-16 code units, including surrogate pairs.
    let mut entries: Vec<_> = object.iter().collect();
    if algorithm == DigestAlgorithm::Jcs {
        entries.sort_by(|(left, _), (right, _)| {
            let mut left = left.encode_utf16();
            let mut right = right.encode_utf16();
            loop {
                match (left.next(), right.next()) {
                    (Some(a), Some(b)) if a == b => {}
                    (a, b) => return a.cmp(&b),
                }
            }
        });
    }
    for (index, (key, value)) in entries.into_iter().enumerate() {
        if index > 0 {
            out.push(',');
        }
        write_string(key, algorithm, out);
        out.push(':');
        write_json(value, algorithm, out)?;
    }
    out.push('}');
    Ok(())
}

fn write_json(value: &Json, algorithm: DigestAlgorithm, out: &mut String) -> Result<(), String> {
    match value {
        Json::Null => out.push_str("null"),
        Json::Bool(value) => out.push_str(if *value { "true" } else { "false" }),
        Json::String(value) => write_string(value, algorithm, out),
        Json::Number(Number::Integer(value)) => {
            if algorithm == DigestAlgorithm::Jcs {
                let integer = value
                    .parse::<i64>()
                    .map_err(|_| "JCS integer is outside the supported range".to_string())?;
                if integer.unsigned_abs() > 9_007_199_254_740_991 {
                    return Err("JCS integer exceeds the interoperable IEEE-754 range".to_string());
                }
            }
            out.push_str(value);
        }
        Json::Number(Number::Float(value)) => {
            out.push_str(&float_text(*value, algorithm)?);
        }
        Json::Array(values) => {
            out.push('[');
            for (index, value) in values.iter().enumerate() {
                if index > 0 {
                    out.push(',');
                }
                write_json(value, algorithm, out)?;
            }
            out.push(']');
        }
        Json::Object(object) => write_object(object, algorithm, out)?,
    }
    Ok(())
}

fn write_string(value: &str, algorithm: DigestAlgorithm, out: &mut String) {
    out.push('"');
    for character in value.chars() {
        match character {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\u{08}' => out.push_str("\\b"),
            '\t' => out.push_str("\\t"),
            '\n' => out.push_str("\\n"),
            '\u{0c}' => out.push_str("\\f"),
            '\r' => out.push_str("\\r"),
            character if character <= '\u{1f}' => {
                out.push_str(&format!("\\u{:04x}", character as u32));
            }
            character
                if algorithm == DigestAlgorithm::Legacy
                    && (!character.is_ascii() || character == '\u{7f}') =>
            {
                let mut units = [0u16; 2];
                for unit in character.encode_utf16(&mut units) {
                    out.push_str(&format!("\\u{unit:04x}"));
                }
            }
            character => out.push(character),
        }
    }
    out.push('"');
}

fn float_text(value: f64, algorithm: DigestAlgorithm) -> Result<String, String> {
    if !value.is_finite() {
        return Err("non-finite number has no JSON digest representation".to_string());
    }
    if algorithm == DigestAlgorithm::Jcs && value == 0.0 {
        return Ok("0".to_string());
    }
    if algorithm == DigestAlgorithm::Legacy && value == 0.0 {
        return Ok(if value.is_sign_negative() {
            "-0.0"
        } else {
            "0.0"
        }
        .to_string());
    }
    let mut buffer = RyuBuffer::new();
    let text = buffer.format_finite(value);
    let (mantissa, exponent) = text
        .split_once('e')
        .map_or((text, 0), |(mantissa, exponent)| {
            (mantissa, exponent.parse::<i32>().expect("ryu exponent"))
        });
    let negative = mantissa.starts_with('-');
    let mantissa = mantissa.trim_start_matches('-');
    let dot = mantissa.find('.');
    let integer_len = dot.map_or(mantissa.len(), |dot| dot) as i32;
    let raw_digits: String = mantissa
        .chars()
        .filter(|character| *character != '.')
        .collect();
    let leading_zeros = raw_digits.bytes().take_while(|byte| *byte == b'0').count();
    let digits = raw_digits[leading_zeros..]
        .trim_end_matches('0')
        .to_string();
    let position = integer_len + exponent - leading_zeros as i32;
    let sign = if negative { "-" } else { "" };
    match algorithm {
        DigestAlgorithm::Jcs => Ok(format_notation(
            sign,
            &digits,
            position,
            -6 < position && position <= 21,
            false,
        )),
        DigestAlgorithm::Legacy => Ok(format_notation(
            sign,
            &digits,
            position,
            -3 <= position && position <= 16,
            true,
        )),
    }
}

fn format_notation(
    sign: &str,
    digits: &str,
    position: i32,
    fixed: bool,
    python_float: bool,
) -> String {
    if fixed {
        if position <= 0 {
            format!("{sign}0.{}{}", "0".repeat(-position as usize), digits)
        } else if position as usize >= digits.len() {
            let zeros = "0".repeat(position as usize - digits.len());
            if python_float {
                format!("{sign}{digits}{zeros}.0")
            } else {
                format!("{sign}{digits}{zeros}")
            }
        } else {
            format!(
                "{sign}{}.{}",
                &digits[..position as usize],
                &digits[position as usize..]
            )
        }
    } else {
        let mut out = format!("{sign}{}", &digits[..1]);
        if digits.len() > 1 {
            out.push('.');
            out.push_str(&digits[1..]);
        }
        let exponent = position - 1;
        out.push('e');
        out.push(if exponent >= 0 { '+' } else { '-' });
        if python_float && exponent.abs() < 10 {
            out.push('0');
        }
        out.push_str(&exponent.abs().to_string());
        out
    }
}

fn hex(bytes: &[u8]) -> String {
    bytes.iter().map(|byte| format!("{byte:02x}")).collect()
}

struct Parser<'a> {
    bytes: &'a [u8],
    position: usize,
    depth: usize,
}

impl<'a> Parser<'a> {
    fn new(input: &'a str) -> Self {
        Self {
            bytes: input.as_bytes(),
            position: 0,
            depth: 0,
        }
    }

    fn document(&mut self) -> Result<Json, String> {
        self.whitespace();
        let value = self.value()?;
        self.whitespace();
        if self.position != self.bytes.len() {
            return self.fail("trailing content");
        }
        Ok(value)
    }

    fn value(&mut self) -> Result<Json, String> {
        if self.depth >= 128 {
            return self.fail("JSON nesting exceeds 128 levels");
        }
        self.depth += 1;
        let result = match self.peek() {
            Some(b'n') => {
                self.literal(b"null")?;
                Ok(Json::Null)
            }
            Some(b't') => {
                self.literal(b"true")?;
                Ok(Json::Bool(true))
            }
            Some(b'f') => {
                self.literal(b"false")?;
                Ok(Json::Bool(false))
            }
            Some(b'"') => self.string().map(Json::String),
            Some(b'[') => self.array(),
            Some(b'{') => self.object(),
            Some(b'-' | b'0'..=b'9') => self.number().map(Json::Number),
            _ => self.fail("expected a JSON value"),
        };
        self.depth -= 1;
        result
    }

    fn array(&mut self) -> Result<Json, String> {
        self.position += 1;
        self.whitespace();
        let mut values = Vec::new();
        if self.take(b']') {
            return Ok(Json::Array(values));
        }
        loop {
            values.push(self.value()?);
            self.whitespace();
            if self.take(b']') {
                return Ok(Json::Array(values));
            }
            self.expect(b',')?;
            self.whitespace();
        }
    }

    fn object(&mut self) -> Result<Json, String> {
        self.position += 1;
        self.whitespace();
        let mut values = BTreeMap::new();
        if self.take(b'}') {
            return Ok(Json::Object(values));
        }
        loop {
            if self.peek() != Some(b'"') {
                return self.fail("object key is not a string");
            }
            let key = self.string()?;
            self.whitespace();
            self.expect(b':')?;
            self.whitespace();
            let value = self.value()?;
            if values.insert(key, value).is_some() {
                return self.fail("duplicate object key");
            }
            self.whitespace();
            if self.take(b'}') {
                return Ok(Json::Object(values));
            }
            self.expect(b',')?;
            self.whitespace();
        }
    }

    fn string(&mut self) -> Result<String, String> {
        self.expect(b'"')?;
        let mut out = String::new();
        loop {
            let byte = self
                .peek()
                .ok_or_else(|| self.error("unterminated string"))?;
            match byte {
                b'"' => {
                    self.position += 1;
                    return Ok(out);
                }
                b'\\' => {
                    self.position += 1;
                    let escape = self
                        .peek()
                        .ok_or_else(|| self.error("unterminated escape"))?;
                    self.position += 1;
                    match escape {
                        b'"' => out.push('"'),
                        b'\\' => out.push('\\'),
                        b'/' => out.push('/'),
                        b'b' => out.push('\u{08}'),
                        b'f' => out.push('\u{0c}'),
                        b'n' => out.push('\n'),
                        b'r' => out.push('\r'),
                        b't' => out.push('\t'),
                        b'u' => {
                            let first = self.hex4()?;
                            let scalar = if (0xd800..=0xdbff).contains(&first) {
                                if self.bytes.get(self.position..self.position + 2) != Some(b"\\u")
                                {
                                    return self.fail("lone high surrogate in string");
                                }
                                self.position += 2;
                                let second = self.hex4()?;
                                if !(0xdc00..=0xdfff).contains(&second) {
                                    return self.fail("invalid low surrogate in string");
                                }
                                0x10000 + ((first as u32 - 0xd800) << 10) + (second as u32 - 0xdc00)
                            } else if (0xdc00..=0xdfff).contains(&first) {
                                return self.fail("lone low surrogate in string");
                            } else {
                                first as u32
                            };
                            out.push(
                                char::from_u32(scalar)
                                    .ok_or_else(|| self.error("invalid Unicode scalar"))?,
                            );
                        }
                        _ => return self.fail("unknown string escape"),
                    }
                }
                0x00..=0x1f => return self.fail("unescaped control character"),
                0x20..=0x7f => {
                    out.push(byte as char);
                    self.position += 1;
                }
                _ => {
                    let remaining = std::str::from_utf8(&self.bytes[self.position..])
                        .map_err(|_| self.error("invalid UTF-8 in string"))?;
                    let character = remaining
                        .chars()
                        .next()
                        .ok_or_else(|| self.error("empty string tail"))?;
                    out.push(character);
                    self.position += character.len_utf8();
                }
            }
        }
    }

    fn hex4(&mut self) -> Result<u16, String> {
        let bytes = self
            .bytes
            .get(self.position..self.position + 4)
            .ok_or_else(|| self.error("truncated Unicode escape"))?;
        self.position += 4;
        let mut value = 0u16;
        for byte in bytes {
            let digit = match byte {
                b'0'..=b'9' => byte - b'0',
                b'a'..=b'f' => byte - b'a' + 10,
                b'A'..=b'F' => byte - b'A' + 10,
                _ => return self.fail("invalid Unicode escape"),
            };
            value = value * 16 + digit as u16;
        }
        Ok(value)
    }

    fn number(&mut self) -> Result<Number, String> {
        let start = self.position;
        let negative = self.take(b'-');
        match self.peek() {
            Some(b'0') => {
                self.position += 1;
                if matches!(self.peek(), Some(b'0'..=b'9')) {
                    return self.fail("number has a leading zero");
                }
            }
            Some(b'1'..=b'9') => self.digits(),
            _ => return self.fail("number has no integer digits"),
        }
        let mut float = false;
        if self.take(b'.') {
            float = true;
            if !matches!(self.peek(), Some(b'0'..=b'9')) {
                return self.fail("fraction has no digits");
            }
            self.digits();
        }
        if matches!(self.peek(), Some(b'e' | b'E')) {
            float = true;
            self.position += 1;
            if matches!(self.peek(), Some(b'+' | b'-')) {
                self.position += 1;
            }
            if !matches!(self.peek(), Some(b'0'..=b'9')) {
                return self.fail("exponent has no digits");
            }
            self.digits();
        }
        let text = std::str::from_utf8(&self.bytes[start..self.position]).expect("ASCII number");
        if float {
            let value = text
                .parse::<f64>()
                .map_err(|_| self.error("invalid binary64 number"))?;
            if !value.is_finite() {
                return self.fail("number overflows binary64");
            }
            let significand = text.split(['e', 'E']).next().expect("number significand");
            if value == 0.0
                && significand
                    .bytes()
                    .any(|byte| (b'1'..=b'9').contains(&byte))
            {
                return self.fail("nonzero number underflows binary64");
            }
            // The largest safe integer is not exactly representable as f64;
            // use the exactly representable first forbidden magnitude instead.
            if value != 0.0 && value.fract() == 0.0 && value.abs() >= 9_007_199_254_740_992.0 {
                return self.fail("integer-valued binary64 number exceeds the safe range");
            }
            Ok(Number::Float(value))
        } else {
            debug_assert!(negative == text.starts_with('-'));
            let integer = text
                .parse::<i64>()
                .map_err(|_| self.error("integer is outside the supported range"))?;
            if integer.unsigned_abs() > 9_007_199_254_740_991 {
                return self.fail("integer exceeds the safe binary64 range");
            }
            Ok(Number::Integer(
                if text == "-0" { "0" } else { text }.to_string(),
            ))
        }
    }

    fn digits(&mut self) {
        while matches!(self.peek(), Some(b'0'..=b'9')) {
            self.position += 1;
        }
    }

    fn literal(&mut self, literal: &[u8]) -> Result<(), String> {
        if self.bytes.get(self.position..self.position + literal.len()) == Some(literal) {
            self.position += literal.len();
            Ok(())
        } else {
            self.fail("invalid literal")
        }
    }

    fn whitespace(&mut self) {
        while matches!(self.peek(), Some(b' ' | b'\n' | b'\r' | b'\t')) {
            self.position += 1;
        }
    }

    fn expect(&mut self, byte: u8) -> Result<(), String> {
        if self.take(byte) {
            Ok(())
        } else {
            self.fail("unexpected JSON punctuation")
        }
    }

    fn take(&mut self, byte: u8) -> bool {
        if self.peek() == Some(byte) {
            self.position += 1;
            true
        } else {
            false
        }
    }

    fn peek(&self) -> Option<u8> {
        self.bytes.get(self.position).copied()
    }

    fn error(&self, message: &str) -> String {
        format!("{message} at byte {}", self.position)
    }

    fn fail<T>(&self, message: &str) -> Result<T, String> {
        Err(self.error(message))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const APPENDIX_B: [(&str, &str); 24] = [
        ("0000000000000000", "0"),
        ("8000000000000000", "0"),
        ("0000000000000001", "5e-324"),
        ("8000000000000001", "-5e-324"),
        ("7fefffffffffffff", "1.7976931348623157e+308"),
        ("ffefffffffffffff", "-1.7976931348623157e+308"),
        ("4340000000000000", "9007199254740992"),
        ("c340000000000000", "-9007199254740992"),
        ("4430000000000000", "295147905179352830000"),
        ("44b52d02c7e14af5", "9.999999999999997e+22"),
        ("44b52d02c7e14af6", "1e+23"),
        ("44b52d02c7e14af7", "1.0000000000000001e+23"),
        ("444b1ae4d6e2ef4e", "999999999999999700000"),
        ("444b1ae4d6e2ef4f", "999999999999999900000"),
        ("444b1ae4d6e2ef50", "1e+21"),
        ("3eb0c6f7a0b5ed8c", "9.999999999999997e-7"),
        ("3eb0c6f7a0b5ed8d", "0.000001"),
        ("41b3de4355555553", "333333333.3333332"),
        ("41b3de4355555554", "333333333.33333325"),
        ("41b3de4355555555", "333333333.3333333"),
        ("41b3de4355555556", "333333333.3333334"),
        ("41b3de4355555557", "333333333.33333343"),
        ("becbf647612f3696", "-0.0000033333333333333333"),
        ("43143ff3c1cb0959", "1424953923781206.2"),
    ];

    #[test]
    fn rfc8785_appendix_b_binary64() {
        for (bits, expected) in APPENDIX_B {
            let value = f64::from_bits(u64::from_str_radix(bits, 16).unwrap());
            assert_eq!(
                float_text(value, DigestAlgorithm::Jcs).unwrap(),
                expected,
                "bits {bits}"
            );
        }
        assert!(float_text(f64::NAN, DigestAlgorithm::Jcs).is_err());
        assert!(float_text(f64::INFINITY, DigestAlgorithm::Jcs).is_err());
    }

    #[test]
    fn python_legacy_float_forms_and_escapes() {
        for (value, expected) in [
            (1.0, "1.0"),
            (-0.0, "-0.0"),
            (1e-4, "0.0001"),
            (1e-5, "1e-05"),
            (1e15, "1000000000000000.0"),
            (1e16, "1e+16"),
            (1e20, "1e+20"),
            (5e-324, "5e-324"),
        ] {
            assert_eq!(
                float_text(value, DigestAlgorithm::Legacy).unwrap(),
                expected
            );
        }
        let mut out = String::new();
        write_string("café 𐀀\u{7f}", DigestAlgorithm::Legacy, &mut out);
        assert_eq!(out, "\"caf\\u00e9 \\ud800\\udc00\\u007f\"");
    }

    #[test]
    fn jcs_orders_supplementary_keys_by_utf16() {
        let mut parser = Parser::new(r#"{"":2,"z":3,"\ud800\udc00":1}"#);
        let Json::Object(object) = parser.document().unwrap() else {
            panic!()
        };
        let mut out = String::new();
        write_object(&object, DigestAlgorithm::Jcs, &mut out).unwrap();
        assert_eq!(out, "{\"z\":3,\"𐀀\":1,\"\":2}");
        let mut legacy = String::new();
        write_object(&object, DigestAlgorithm::Legacy, &mut legacy).unwrap();
        assert_eq!(legacy, "{\"z\":3,\"\\ue000\":2,\"\\ud800\\udc00\":1}");
    }

    #[test]
    fn malformed_json_and_duplicate_keys_fail_closed() {
        for malformed in [
            "",
            "{} {}",
            "{\"a\":1,\"a\":2}",
            "{a:1}",
            "{\"a\":\"\\ud800\"}",
            "{\"a\":\"\\udfff\"}",
            "{\"a\":\"\\ud800\\u0041\"}",
            "{\"a\":01}",
            "{\"a\":1.}",
            "{\"a\":1e}",
            "{\"a\":+1}",
            "{\"a\":1e400}",
            "{\"a\":tru}",
            "{\"a\":\"\n\"}",
        ] {
            assert!(
                Parser::new(malformed).document().is_err(),
                "accepted {malformed:?}"
            );
        }
    }

    #[test]
    fn unsafe_integer_overflow_and_underflow_fail_closed() {
        for input in [
            "{\"n\":9007199254740992}",
            "{\"n\":-9007199254740992}",
            "{\"n\":9007199254740992.0}",
            "{\"n\":9007199254740992.1}",
            "{\"n\":1e400}",
            "{\"n\":1e-4000}",
            "{\"n\":2e-324}",
        ] {
            assert!(Parser::new(input).document().is_err(), "accepted {input}");
        }
        for input in [
            "{\"n\":9007199254740991}",
            "{\"n\":1.0}",
            "{\"n\":0e1}",
            "{\"n\":0.0e-1}",
            "{\"n\":-0e999}",
        ] {
            assert!(Parser::new(input).document().is_ok(), "rejected {input}");
        }
    }

    #[test]
    fn real_receipt_legacy_and_jcs_digests() {
        let receipt = Receipt::from_slice(include_bytes!(
            "../../receipts/phase1-demo-certificate-20261201.json"
        ))
        .unwrap();
        assert_eq!(
            receipt.digest(DigestAlgorithm::Legacy).unwrap(),
            "050e870fde2288cc892dce9cb0080e1c8540bd24b991b211c1a7462a253c0ee6"
        );
        assert_eq!(
            receipt.digest(DigestAlgorithm::Jcs).unwrap(),
            "8ca15ac714d32f9123283a772b539c3597ecf588067df6f47b730e8357938c36"
        );
        assert_eq!(
            hex(&Sha256::digest(include_bytes!(
                "../../receipts/phase1-demo-certificate-20261201.json"
            ))),
            "85cfc0f47e219a72b4c9f0fff1b8dd9a0deb18216be0e3b8032e7aa7ee41554d"
        );
        assert_eq!(receipt.prior_receipt(), None);
        for invalid in ["null", "[]", "{\"schema\":\"other\"}", "{}"] {
            assert!(Receipt::from_slice(invalid.as_bytes()).is_err());
        }
    }
}
