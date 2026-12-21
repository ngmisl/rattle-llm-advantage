// FROZEN DRIVER: do not edit. Reads one request per line on stdin, writes one response line each.
//   br <a>     -> <barrett_reduce(a)>
//   canon <a>  -> <to_canonical(a)>      (a is any decimal i16)
// A malformed request answers `badreq`; a request whose library call panics answers `panic`.

use std::io::{self, BufRead, Write};
use std::panic;

use t3::{barrett_reduce, to_canonical};

fn respond(line: &str) -> String {
    let mut parts = line.split_ascii_whitespace();
    let (Some(cmd), Some(arg), None) = (parts.next(), parts.next(), parts.next()) else {
        return "badreq".to_string();
    };
    let Ok(a) = arg.parse::<i16>() else {
        return "badreq".to_string();
    };
    let r = match cmd {
        "br" => panic::catch_unwind(|| barrett_reduce(a).to_string()),
        "canon" => panic::catch_unwind(|| to_canonical(a).to_string()),
        _ => return "badreq".to_string(),
    };
    r.unwrap_or_else(|_| "panic".to_string())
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
