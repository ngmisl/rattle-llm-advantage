// FROZEN DRIVER: do not edit. Reads one request per line on stdin, writes one response line each.
//   enc <n>    -> <hex of encoding>
//   dec <hex>  -> ok <value> <consumed> | err truncated | err noncanonical   (`-` = empty input)
// A malformed request answers `badreq`; a request whose library call panics answers `panic`.

use std::io::{self, BufRead, Write};
use std::panic::{self, AssertUnwindSafe};

use t1::{DecodeError, decode, encode};

fn parse_hex(s: &str) -> Option<Vec<u8>> {
    if s == "-" {
        return Some(Vec::new());
    }
    if s.is_empty() || !s.len().is_multiple_of(2) || !s.bytes().all(|b| b.is_ascii_hexdigit()) {
        return None;
    }
    (0..s.len())
        .step_by(2)
        .map(|i| u8::from_str_radix(&s[i..i + 2], 16).ok())
        .collect()
}

fn respond(line: &str) -> String {
    let mut parts = line.split_ascii_whitespace();
    let (Some(cmd), Some(arg), None) = (parts.next(), parts.next(), parts.next()) else {
        return "badreq".to_string();
    };
    match cmd {
        "enc" => {
            let Ok(n) = arg.parse::<u64>() else {
                return "badreq".to_string();
            };
            let r = panic::catch_unwind(|| {
                let mut out = [0u8; 9];
                let len = encode(n, &mut out);
                (out, len)
            });
            match r {
                Ok((out, len)) if len <= 9 => out[..len].iter().map(|b| format!("{b:02x}")).collect(),
                Ok((_, len)) => format!("badlen {len}"),
                Err(_) => "panic".to_string(),
            }
        }
        "dec" => {
            let Some(bytes) = parse_hex(arg) else {
                return "badreq".to_string();
            };
            match panic::catch_unwind(AssertUnwindSafe(|| decode(&bytes))) {
                Ok(Ok((value, consumed))) => format!("ok {value} {consumed}"),
                Ok(Err(DecodeError::Truncated)) => "err truncated".to_string(),
                Ok(Err(DecodeError::NonCanonical)) => "err noncanonical".to_string(),
                Err(_) => "panic".to_string(),
            }
        }
        _ => "badreq".to_string(),
    }
}

fn main() {
    panic::set_hook(Box::new(|_| {}));
    let stdin = io::stdin();
    let mut stdout = io::stdout().lock();
    for line in stdin.lock().lines() {
        let line = line.expect("stdin read");
        writeln!(stdout, "{}", respond(&line)).expect("stdout write");
    }
}
