// FROZEN DRIVER: do not edit. Reads one request per line on stdin, writes one response line each.
// Lists are comma-separated decimal u64, `-` = empty list.
//   sum <list>                -> ok <n> | none
//   fee <inputs> <outputs>    -> ok <n> | err invalid | err overspend
//   xfer <from> <to> <amount> -> ok <from'> <to'> | none
// A malformed request answers `badreq`; a request whose library call panics answers `panic`.

use std::io::{self, BufRead, Write};
use std::panic::{self, AssertUnwindSafe};

use t2::{FeeError, fee, sum, transfer};

fn parse_list(s: &str) -> Option<Vec<u64>> {
    if s == "-" {
        return Some(Vec::new());
    }
    s.split(',').map(|x| x.parse::<u64>().ok()).collect()
}

fn respond(line: &str) -> String {
    let args: Vec<&str> = line.split_ascii_whitespace().collect();
    match args.as_slice() {
        ["sum", list] => {
            let Some(list) = parse_list(list) else {
                return "badreq".to_string();
            };
            match panic::catch_unwind(AssertUnwindSafe(|| sum(&list))) {
                Ok(Some(n)) => format!("ok {n}"),
                Ok(None) => "none".to_string(),
                Err(_) => "panic".to_string(),
            }
        }
        ["fee", inputs, outputs] => {
            let (Some(inputs), Some(outputs)) = (parse_list(inputs), parse_list(outputs)) else {
                return "badreq".to_string();
            };
            match panic::catch_unwind(AssertUnwindSafe(|| fee(&inputs, &outputs))) {
                Ok(Ok(n)) => format!("ok {n}"),
                Ok(Err(FeeError::InvalidAmount)) => "err invalid".to_string(),
                Ok(Err(FeeError::Overspend)) => "err overspend".to_string(),
                Err(_) => "panic".to_string(),
            }
        }
        ["xfer", from, to, amount] => {
            let (Ok(from), Ok(to), Ok(amount)) =
                (from.parse::<u64>(), to.parse::<u64>(), amount.parse::<u64>())
            else {
                return "badreq".to_string();
            };
            match panic::catch_unwind(|| transfer(from, to, amount)) {
                Ok(Some((f, t))) => format!("ok {f} {t}"),
                Ok(None) => "none".to_string(),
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
