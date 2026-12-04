// Comparative benchmark kernels: Rust baseline.
use std::collections::HashMap;
use std::fs;
use std::time::Instant;

const MOD: i64 = 1_000_000_007;
const N_INT: i64 = 2_000_000;
const N_FLOAT: f64 = 1_000_000.0;
const N_MEM: usize = 100_000;
const N_SORT: usize = 20_000;
const N_TEXT: usize = 1024;
const N_PAR: i32 = 400_000;
const IO_PATH: &str = "build/comparative/io.txt";
const PATTERN: &str = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";
const IM: i64 = 139_968;
const IA: i64 = 3_877;
const IC: i64 = 29_573;
const DNA_LENGTH: usize = 500_000;
const KMER_LENGTH: usize = 100_000;
const REGEX_LENGTH: usize = 100_000;
const TREE_DEPTH: usize = 14;
const TREE_ROUNDS: usize = 8;
const TREE_NODES: usize = 32_767;
const MANDEL_SIZE: usize = 400;
const MANDEL_LIMIT: usize = 50;
const NBODY_STEPS: usize = 100_000;
const PI_DIGITS: usize = 500;
const SPECTRAL_N: usize = 100;

fn gen_dna(out: &mut [u8], seed: &mut i64) {
    for slot in out.iter_mut() {
        *seed = (*seed * IA + IC) % IM;
        let value = *seed as f64 / IM as f64;
        *slot = if value < 0.25 { 97 } else if value < 0.5 { 99 } else if value < 0.75 { 103 } else { 116 };
    }
}

fn make_tree(left: &mut [i64], right: &mut [i64], used: &mut usize, depth: usize) -> i64 {
    if depth == 0 {
        let index = *used as i64;
        left[*used] = -1;
        right[*used] = -1;
        *used += 1;
        return index;
    }
    let l = make_tree(left, right, used, depth - 1);
    let r = make_tree(left, right, used, depth - 1);
    let index = *used as i64;
    left[*used] = l;
    right[*used] = r;
    *used += 1;
    index
}

fn check_tree(left: &[i64], right: &[i64], index: i64) -> i64 {
    let i = index as usize;
    if left[i] < 0 {
        return 1;
    }
    1 + check_tree(left, right, left[i]) + check_tree(left, right, right[i])
}

fn binary_trees() -> i64 {
    let mut left = [0i64; TREE_NODES];
    let mut right = [0i64; TREE_NODES];
    let mut checksum = 0i64;
    for _ in 0..TREE_ROUNDS {
        let mut used = 0usize;
        let root = make_tree(&mut left, &mut right, &mut used, TREE_DEPTH);
        checksum = (checksum * 31 + check_tree(&left, &right, root)) % MOD;
    }
    checksum
}

fn fannkuch(n: usize) -> i64 {
    let mut perm1 = [0i32; 16];
    let mut perm = [0i32; 16];
    let mut count = [0i32; 16];
    for (i, slot) in perm1.iter_mut().take(n).enumerate() {
        *slot = i as i32;
    }
    let mut checksum = 0i64;
    let mut perm_count = 0i64;
    let mut r = n;
    loop {
        while r != 1 {
            count[r - 1] = r as i32;
            r -= 1;
        }
        perm[..n].copy_from_slice(&perm1[..n]);
        let mut flips = 0i64;
        while perm[0] != 0 {
            let k = perm[0] as usize;
            for i in 0..(k + 1) / 2 {
                perm.swap(i, k - i);
            }
            flips += 1;
        }
        if perm_count % 2 == 0 {
            checksum += flips;
        } else {
            checksum -= flips;
        }
        perm_count += 1;
        loop {
            if r == n {
                return checksum;
            }
            let first = perm1[0];
            for i in 0..r {
                perm1[i] = perm1[i + 1];
            }
            perm1[r] = first;
            count[r] -= 1;
            if count[r] > 0 {
                break;
            }
            r += 1;
        }
    }
}

fn fasta() -> i64 {
    let mut seed = 42i64;
    let mut hash = 5381i64;
    for _ in 0..DNA_LENGTH {
        seed = (seed * IA + IC) % IM;
        let value = seed as f64 / IM as f64;
        let byte = if value < 0.25 { 97 } else if value < 0.5 { 99 } else if value < 0.75 { 103 } else { 116 };
        hash = (hash * 33 + byte) % MOD;
    }
    hash
}

fn base_index(byte: u8) -> i64 {
    match byte {
        97 => 0,
        99 => 1,
        103 => 2,
        _ => 3,
    }
}

fn k_nucleotide() -> i64 {
    let mut dna = [0u8; KMER_LENGTH];
    let mut seed = 42i64;
    gen_dna(&mut dna, &mut seed);
    let mut two: HashMap<i64, i64> = HashMap::new();
    let mut four: HashMap<i64, i64> = HashMap::new();
    for i in 0..dna.len() - 1 {
        *two.entry(base_index(dna[i]) * 4 + base_index(dna[i + 1])).or_insert(0) += 1;
    }
    for i in 0..dna.len() - 3 {
        let key = ((base_index(dna[i]) * 4 + base_index(dna[i + 1])) * 4
            + base_index(dna[i + 2])) * 4 + base_index(dna[i + 3]);
        *four.entry(key).or_insert(0) += 1;
    }
    let mut checksum = 0i64;
    for a in 0..4 {
        for b in 0..4 {
            checksum = (checksum * 31 + *two.get(&(a * 4 + b)).unwrap_or(&0)) % MOD;
        }
    }
    for a in 0..4 {
        for b in 0..4 {
            for c in 0..4 {
                for d in 0..4 {
                    let key = ((a * 4 + b) * 4 + c) * 4 + d;
                    checksum = (checksum * 31 + *four.get(&key).unwrap_or(&0)) % MOD;
                }
            }
        }
    }
    checksum
}

fn mandelbrot() -> i64 {
    let mut checksum = 0i64;
    for y in 0..MANDEL_SIZE {
        let ci = 2.0 * y as f64 / MANDEL_SIZE as f64 - 1.0;
        let mut row = 0i64;
        for x in 0..MANDEL_SIZE {
            let cr = 2.0 * x as f64 / MANDEL_SIZE as f64 - 1.5;
            let mut zr = 0.0f64;
            let mut zi = 0.0f64;
            let mut inside = true;
            for _ in 0..MANDEL_LIMIT {
                let zr2 = zr * zr;
                let zi2 = zi * zi;
                if zr2 + zi2 > 4.0 {
                    inside = false;
                    break;
                }
                zi = 2.0 * zr * zi + ci;
                zr = zr2 - zi2 + cr;
            }
            row = (row * 31 + i64::from(inside)) % MOD;
        }
        checksum = (checksum * 31 + row) % MOD;
    }
    checksum
}

#[derive(Clone, Copy)]
struct Body {
    x: f64,
    y: f64,
    z: f64,
    vx: f64,
    vy: f64,
    vz: f64,
    mass: f64,
}

const PI: f64 = 3.141_592_653_589_793;
const SOLAR_MASS: f64 = 4.0 * PI * PI;
const DAYS: f64 = 365.24;

fn make_bodies() -> [Body; 5] {
    [
        Body { x: 0.0, y: 0.0, z: 0.0, vx: 0.0, vy: 0.0, vz: 0.0, mass: SOLAR_MASS },
        Body { x: 4.84143144246472090e+00, y: -1.16032004402742839e+00, z: -1.03622044471123109e-01,
            vx: 1.66007664274403694e-03 * DAYS, vy: 7.69901118419740425e-03 * DAYS,
            vz: -6.90460016972063023e-05 * DAYS, mass: 9.54791938424326609e-04 * SOLAR_MASS },
        Body { x: 8.34336671824457987e+00, y: 4.12479856412430479e+00, z: -4.03523417114321381e-01,
            vx: -2.76742510726862411e-03 * DAYS, vy: 4.99852801234917238e-03 * DAYS,
            vz: 2.30417297573763929e-05 * DAYS, mass: 2.85885980666130812e-04 * SOLAR_MASS },
        Body { x: 1.28943695621391310e+01, y: -1.51111514016986312e+01, z: -2.23307578892655734e-01,
            vx: 2.96460137564761618e-03 * DAYS, vy: 2.37847173959480950e-03 * DAYS,
            vz: -2.96589568540237556e-05 * DAYS, mass: 4.36624404335156298e-05 * SOLAR_MASS },
        Body { x: 1.53796971148509165e+01, y: -2.59193146099879641e+01, z: 1.79258772950371181e-01,
            vx: 2.68067772490389322e-03 * DAYS, vy: 1.62824170038242295e-03 * DAYS,
            vz: -9.51592254519715870e-05 * DAYS, mass: 5.15138902046611451e-05 * SOLAR_MASS },
    ]
}

fn nbody() -> i64 {
    let mut b = make_bodies();
    let mut px = 0.0;
    let mut py = 0.0;
    let mut pz = 0.0;
    for body in b.iter() {
        px += body.vx * body.mass;
        py += body.vy * body.mass;
        pz += body.vz * body.mass;
    }
    let sun_mass = b[0].mass;
    b[0].vx = -px / sun_mass;
    b[0].vy = -py / sun_mass;
    b[0].vz = -pz / sun_mass;
    for _ in 0..NBODY_STEPS {
        for i in 0..5 {
            for j in i + 1..5 {
                let dx = b[i].x - b[j].x;
                let dy = b[i].y - b[j].y;
                let dz = b[i].z - b[j].z;
                let d2 = dx * dx + dy * dy + dz * dz;
                let mag = 0.01 / (d2 * d2.sqrt());
                let bj_mass = b[j].mass * mag;
                b[i].vx -= dx * bj_mass;
                b[i].vy -= dy * bj_mass;
                b[i].vz -= dz * bj_mass;
                let bi_mass = b[i].mass * mag;
                b[j].vx += dx * bi_mass;
                b[j].vy += dy * bi_mass;
                b[j].vz += dz * bi_mass;
            }
            b[i].x += 0.01 * b[i].vx;
            b[i].y += 0.01 * b[i].vy;
            b[i].z += 0.01 * b[i].vz;
        }
    }
    let mut energy = 0.0;
    for i in 0..5 {
        energy += 0.5 * b[i].mass * (b[i].vx * b[i].vx + b[i].vy * b[i].vy + b[i].vz * b[i].vz);
        for j in i + 1..5 {
            let dx = b[i].x - b[j].x;
            let dy = b[i].y - b[j].y;
            let dz = b[i].z - b[j].z;
            energy -= b[i].mass * b[j].mass / (dx * dx + dy * dy + dz * dz).sqrt();
        }
    }
    (energy * 1_000_000_000.0) as i64
}

fn pidigits() -> i64 {
    let mut a = [2i64; PI_DIGITS + 1];
    let mut out = String::with_capacity(PI_DIGITS + 1);
    let mut nines = 0usize;
    let mut predigit = 0i64;
    for _ in 1..=PI_DIGITS {
        let mut q = 0i64;
        for i in (1..=PI_DIGITS).rev() {
            let x = 10 * a[i - 1] + q * i as i64;
            let den = (2 * i - 1) as i64;
            a[i - 1] = x % den;
            q = x / den;
        }
        a[0] = q % 10;
        q /= 10;
        if q == 9 {
            nines += 1;
        } else if q == 10 {
            out.push((b'0' + (predigit + 1) as u8) as char);
            for _ in 0..nines {
                out.push('0');
            }
            predigit = 0;
            nines = 0;
        } else {
            out.push((b'0' + predigit as u8) as char);
            predigit = q;
            for _ in 0..nines {
                out.push('9');
            }
            nines = 0;
        }
    }
    out.push((b'0' + predigit as u8) as char);
    let mut hash = 5381i64;
    for byte in out.bytes() {
        hash = (hash * 33 + i64::from(byte)) % MOD;
    }
    hash
}

#[derive(Clone)]
enum Token {
    Lit(u8),
    Class(Vec<u8>),
}
type Branch = Vec<Token>;
type Pattern = Vec<Branch>;

fn parse_branch(text: &str) -> Branch {
    let bytes = text.as_bytes();
    let mut tokens = Vec::new();
    let mut i = 0;
    while i < bytes.len() {
        if bytes[i] == b'[' {
            let mut members = Vec::new();
            i += 1;
            while i < bytes.len() && bytes[i] != b']' {
                members.push(bytes[i]);
                i += 1;
            }
            tokens.push(Token::Class(members));
        } else {
            tokens.push(Token::Lit(bytes[i]));
        }
        i += 1;
    }
    tokens
}

fn parse_pattern(text: &str) -> Pattern {
    text.split('|').map(parse_branch).collect()
}

fn match_branch(branch: &Branch, data: &[u8], start: usize) -> usize {
    let mut pos = start;
    for token in branch {
        if pos >= data.len() {
            return 0;
        }
        let byte = data[pos];
        match token {
            Token::Lit(value) => {
                if *value != byte {
                    return 0;
                }
            }
            Token::Class(members) => {
                if !members.contains(&byte) {
                    return 0;
                }
            }
        }
        pos += 1;
    }
    pos - start
}

fn match_at(pattern: &Pattern, data: &[u8], start: usize) -> usize {
    for branch in pattern {
        let length = match_branch(branch, data, start);
        if length > 0 {
            return length;
        }
    }
    0
}

fn regex_redux() -> i64 {
    let mut data = [0u8; REGEX_LENGTH];
    let mut seed = 42i64;
    gen_dna(&mut data, &mut seed);
    let texts = [
        "agggtaaa|tttaccct", "[cgt]gggtaaa|tttaccc[acg]",
        "a[act]ggtaaa|tttacc[agt]t", "ag[act]gtaaa|tttac[agt]ct",
        "agg[act]taaa|ttta[agt]cct", "aggg[acg]aaa|ttt[cgt]ccct",
        "agggt[cgt]aa|tt[acg]accct", "agggta[cgt]a|t[acg]taccct",
        "agggtaa[cgt]|[acg]ttaccct",
    ];
    let patterns: Vec<Pattern> = texts.iter().map(|text| parse_pattern(text)).collect();
    let mut checksum = 0i64;
    for pattern in &patterns {
        let mut count = 0i64;
        let mut pos = 0;
        while pos < data.len() {
            let length = match_at(pattern, &data, pos);
            if length > 0 {
                count += 1;
                pos += length;
            } else {
                pos += 1;
            }
        }
        checksum = (checksum * 31 + count) % MOD;
    }
    let last = &patterns[8];
    let mut replaced = Vec::with_capacity(data.len());
    let mut pos = 0;
    while pos < data.len() {
        let length = match_at(last, &data, pos);
        if length > 0 {
            replaced.push(b'-');
            pos += length;
        } else {
            replaced.push(data[pos]);
            pos += 1;
        }
    }
    let mut hash = 5381i64;
    for byte in replaced {
        hash = (hash * 33 + i64::from(byte)) % MOD;
    }
    checksum * MOD + hash
}

fn reverse_complement() -> i64 {
    let mut data = [0u8; DNA_LENGTH];
    let mut seed = 42i64;
    gen_dna(&mut data, &mut seed);
    let mut hash = 5381i64;
    for byte in data.iter().rev() {
        let comp = match *byte {
            97 => 116,
            99 => 103,
            103 => 99,
            _ => 97,
        };
        hash = (hash * 33 + comp) % MOD;
    }
    hash
}

fn eval_a(i: usize, j: usize) -> f64 {
    let fi = i as f64;
    let fj = j as f64;
    1.0 / ((fi + fj) * (fi + fj + 1.0) / 2.0 + fi + 1.0)
}

fn spectral_norm() -> i64 {
    let mut u = [1.0f64; SPECTRAL_N];
    let mut v = [0.0f64; SPECTRAL_N];
    for _ in 0..10 {
        for i in 0..SPECTRAL_N {
            let mut total = 0.0;
            for j in 0..SPECTRAL_N {
                total += eval_a(i, j) * u[j];
            }
            v[i] = total;
        }
        for i in 0..SPECTRAL_N {
            let mut total = 0.0;
            for j in 0..SPECTRAL_N {
                total += eval_a(j, i) * v[j];
            }
            u[i] = total;
        }
    }
    let mut vbv = 0.0;
    let mut vv = 0.0;
    for i in 0..SPECTRAL_N {
        vbv += u[i] * v[i];
        vv += v[i] * v[i];
    }
    ((vbv / vv).sqrt() * 1_000_000_000.0) as i64
}

fn integer_work() -> i64 {
    let mut total = 0i64;
    for i in 0..N_INT {
        total += (i * 3 + 1) % 1_000_003;
    }
    total
}

fn float_work() -> i64 {
    let mut x = 0.0f64;
    let mut i = 0.0f64;
    while i < N_FLOAT {
        x += (i / 1_000_000.0 + 1.0) * 0.999;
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

fn sort_work() -> i64 {
    let mut xs = vec![0i64; N_SORT];
    let mut x = 1i64;
    for slot in xs.iter_mut() {
        x = (x * 1_103_515_245 + 12_345) % 2_147_483_647;
        *slot = x;
    }
    let mut start = xs.len() / 2;
    while start > 0 {
        start -= 1;
        let end = xs.len() - 1;
        sift_down(&mut xs, start, end);
    }
    let mut end = xs.len() - 1;
    while end > 0 {
        xs.swap(0, end);
        end -= 1;
        if end > 0 {
            sift_down(&mut xs, 0, end);
        }
    }
    let mut total = 0i64;
    for value in xs {
        total = (total * 31 + value) % MOD;
    }
    total
}

fn text_work() -> i64 {
    let bytes = PATTERN.as_bytes();
    let mut hash = 5381i64;
    for _ in 0..N_TEXT {
        for byte in bytes {
            hash = (hash * 33 + i64::from(*byte)) % MOD;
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
        total = (total * 31 + i64::from(byte)) % MOD;
    }
    total
}

fn dispatch(which: &str) -> i64 {
    match which {
        "binary_trees" => binary_trees(),
        "fannkuch_redux" => fannkuch(8),
        "fasta" => fasta(),
        "k_nucleotide" => k_nucleotide(),
        "mandelbrot" => mandelbrot(),
        "nbody" => nbody(),
        "pidigits" => pidigits(),
        "regex_redux" => regex_redux(),
        "reverse_complement" => reverse_complement(),
        "spectral_norm" => spectral_norm(),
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
