// Standardized Cerulean cross-language benchmark kernels.
// Keep constants and algorithms aligned with the C, C++, and Cerulean kernels.
use std::collections::HashMap;
use std::fs;
use std::time::Instant;

const N_INT: i64 = 2_000_000;
const N_FLOAT: f64 = 1_000_000.0;
const N_MEM: usize = 100_000;
const N_SORT: usize = 20_000;
const N_TEXT: usize = 1024;
const N_PAR: i32 = 400_000;
const IO_PATH: &str = "build/bench/io.txt";
const PATTERN: &str = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";

fn integer_work() -> i64 {
    let mut total = 0i64;
    for i in 0..N_INT {
        total = total + (i * 3 + 1) % 1_000_003;
    }
    total
}

fn float_work() -> i64 {
    let mut x = 0.0f64;
    let mut i = 0.0f64;
    while i < N_FLOAT {
        x = x + (i / 1_000_000.0 + 1.0) * 0.999;
        i += 1.0;
    }
    (x * 1000.0) as i64
}

fn memory_work() -> i64 {
    let mut xs = vec![0i64; N_MEM];
    let mut value = 3i64;
    for slot in xs.iter_mut() {
        *slot = value;
        value += 17;
        if value >= 1_000_003 {
            value -= 1_000_003;
        }
    }
    xs.iter().sum()
}

fn sift_down(xs: &mut [i64], start: usize, end: usize) {
    let mut root = start;
    while root * 2 + 1 <= end {
        let mut child = root * 2 + 1;
        if child + 1 <= end && xs[child] < xs[child + 1] {
            child += 1;
        }
        if xs[root] < xs[child] {
            xs.swap(root, child);
            root = child;
        } else {
            return;
        }
    }
}

fn heap_sort(xs: &mut [i64]) {
    if xs.len() < 2 {
        return;
    }
    let mut start = xs.len() / 2;
    while start > 0 {
        start -= 1;
        sift_down(xs, start, xs.len() - 1);
    }
    let mut end = xs.len() - 1;
    while end > 0 {
        xs.swap(0, end);
        end -= 1;
        if end > 0 {
            sift_down(xs, 0, end);
        }
    }
}

fn sort_work() -> i64 {
    let mut xs = Vec::with_capacity(N_SORT);
    let mut x = 1i64;
    for _ in 0..N_SORT {
        x = (x * 1_103_515_245 + 12_345) % 2_147_483_647;
        xs.push(x);
    }
    heap_sort(&mut xs);
    let mut total = 0i64;
    for value in xs {
        total = (total * 31 + value) % 1_000_000_007;
    }
    total
}

fn text_work() -> i64 {
    let bytes = PATTERN.as_bytes();
    let mut hash = 5381i64;
    for _ in 0..N_TEXT {
        for byte in bytes {
            hash = (hash * 33 + i64::from(*byte)) % 1_000_000_007;
        }
    }
    hash
}

fn map_work() -> i64 {
    let mut values: HashMap<i64, i64> = HashMap::new();
    for i in 0..10_000i64 {
        let key = (i * 7919) % 100_003;
        *values.entry(key).or_insert(0) += i;
    }
    let mut total = 0i64;
    for i in 0..10_000i64 {
        let key = (i * 7919) % 100_003;
        total += values.get(&key).copied().unwrap_or(0);
    }
    total
}

fn chunk_sum(start: i32, count: i32) -> i32 {
    let mut total = 0i32;
    for i in 0..count {
        total += (start + i) % 97;
    }
    total
}

fn parallel_work() -> i64 {
    let quarter = N_PAR / 4;
    let mut handles = Vec::with_capacity(4);
    for i in 0..4 {
        handles.push(std::thread::spawn(move || chunk_sum(quarter * i, quarter)));
    }
    let mut total = 0i64;
    for handle in handles {
        total += i64::from(handle.join().unwrap());
    }
    total
}

fn io_read() -> i64 {
    let data = match fs::read(IO_PATH) {
        Ok(bytes) => bytes,
        Err(_) => return -1,
    };
    let mut total = 0i64;
    for byte in data {
        total = (total * 31 + i64::from(byte)) % 1_000_000_007;
    }
    total
}

fn dispatch(which: &str) -> i64 {
    match which {
        "integer" => integer_work(),
        "float" => float_work(),
        "memory" => memory_work(),
        "sort" => sort_work(),
        "text" => text_work(),
        "map" => map_work(),
        "concurrency" => parallel_work(),
        "io" => io_read(),
        _ => 0,
    }
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let which = args.get(1).map(String::as_str).unwrap_or("startup");
    let start = Instant::now();
    let result = dispatch(which);
    let elapsed = start.elapsed().as_nanos() as i64;
    println!("RESULT {} {}", result, elapsed);
}
