// Comparative benchmark kernels: JavaScript (Node.js) baseline.
"use strict";
const fs = require("fs");
const { Worker, isMainThread, parentPort, workerData } = require("worker_threads");

const MOD = 1000000007;
const N_INT = 2000000;
const N_FLOAT = 1000000.0;
const N_MEM = 100000;
const N_SORT = 20000;
const N_TEXT = 1024;
const N_PAR = 400000;
const IO_PATH = "build/comparative/io.txt";
const PATTERN = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";
const IM = 139968, IA = 3877, IC = 29573;
const DNA_LENGTH = 500000, KMER_LENGTH = 100000, REGEX_LENGTH = 100000;
const TREE_DEPTH = 14, TREE_ROUNDS = 8, TREE_NODES = 32767;
const MANDEL_SIZE = 400, MANDEL_LIMIT = 50;
const NBODY_STEPS = 100000, PI_DIGITS = 500, SPECTRAL_N = 100;

function genDna(length, seed) {
    const out = Buffer.allocUnsafe(length);
    for (let i = 0; i < length; i++) {
        seed = (seed * IA + IC) % IM;
        const value = seed / IM;
        out[i] = value < 0.25 ? 97 : value < 0.5 ? 99 : value < 0.75 ? 103 : 116;
    }
    return out;
}

function binaryTrees() {
    const left = new Int32Array(TREE_NODES);
    const right = new Int32Array(TREE_NODES);
    let used = 0;
    function make(depth) {
        if (depth === 0) {
            const index = used++;
            left[index] = -1;
            right[index] = -1;
            return index;
        }
        const l = make(depth - 1);
        const r = make(depth - 1);
        const index = used++;
        left[index] = l;
        right[index] = r;
        return index;
    }
    function check(index) {
        if (left[index] < 0) return 1;
        return 1 + check(left[index]) + check(right[index]);
    }
    let checksum = 0;
    for (let round = 0; round < TREE_ROUNDS; round++) {
        used = 0;
        checksum = (checksum * 31 + check(make(TREE_DEPTH))) % MOD;
    }
    return checksum;
}

function fannkuch(n) {
    const perm1 = new Int32Array(16);
    const perm = new Int32Array(16);
    const count = new Int32Array(16);
    for (let i = 0; i < n; i++) perm1[i] = i;
    let checksum = 0, permCount = 0, r = n;
    for (;;) {
        while (r !== 1) { count[r - 1] = r; r--; }
        perm.set(perm1.subarray(0, n));
        let flips = 0;
        while (perm[0] !== 0) {
            const k = perm[0];
            for (let i = 0; i < (k + 1) / 2; i++) {
                const tmp = perm[i];
                perm[i] = perm[k - i];
                perm[k - i] = tmp;
            }
            flips++;
        }
        checksum += permCount % 2 === 0 ? flips : -flips;
        permCount++;
        for (;;) {
            if (r === n) return checksum;
            const first = perm1[0];
            for (let i = 0; i < r; i++) perm1[i] = perm1[i + 1];
            perm1[r] = first;
            count[r]--;
            if (count[r] > 0) break;
            r++;
        }
    }
}

function fasta() {
    let seed = 42, hash = 5381;
    for (let i = 0; i < DNA_LENGTH; i++) {
        seed = (seed * IA + IC) % IM;
        const value = seed / IM;
        const b = value < 0.25 ? 97 : value < 0.5 ? 99 : value < 0.75 ? 103 : 116;
        hash = (hash * 33 + b) % MOD;
    }
    return hash;
}

function baseIndex(b) {
    return b === 97 ? 0 : b === 99 ? 1 : b === 103 ? 2 : 3;
}

function kNucleotide() {
    const dna = genDna(KMER_LENGTH, 42);
    const two = new Map();
    const four = new Map();
    for (let i = 0; i + 1 < dna.length; i++) {
        const key = baseIndex(dna[i]) * 4 + baseIndex(dna[i + 1]);
        two.set(key, (two.get(key) || 0) + 1);
    }
    for (let i = 0; i + 3 < dna.length; i++) {
        const key = ((baseIndex(dna[i]) * 4 + baseIndex(dna[i + 1])) * 4
            + baseIndex(dna[i + 2])) * 4 + baseIndex(dna[i + 3]);
        four.set(key, (four.get(key) || 0) + 1);
    }
    let checksum = 0;
    for (let a = 0; a < 4; a++) for (let b = 0; b < 4; b++) {
        checksum = (checksum * 31 + (two.get(a * 4 + b) || 0)) % MOD;
    }
    for (let a = 0; a < 4; a++) for (let b = 0; b < 4; b++)
        for (let c = 0; c < 4; c++) for (let d = 0; d < 4; d++) {
            const key = ((a * 4 + b) * 4 + c) * 4 + d;
            checksum = (checksum * 31 + (four.get(key) || 0)) % MOD;
        }
    return checksum;
}

function mandelbrot() {
    let checksum = 0;
    for (let y = 0; y < MANDEL_SIZE; y++) {
        const ci = 2.0 * y / MANDEL_SIZE - 1.0;
        let row = 0;
        for (let x = 0; x < MANDEL_SIZE; x++) {
            const cr = 2.0 * x / MANDEL_SIZE - 1.5;
            let zr = 0.0, zi = 0.0, inside = true;
            for (let i = 0; i < MANDEL_LIMIT; i++) {
                const zr2 = zr * zr, zi2 = zi * zi;
                if (zr2 + zi2 > 4.0) { inside = false; break; }
                zi = 2.0 * zr * zi + ci;
                zr = zr2 - zi2 + cr;
            }
            row = (row * 31 + (inside ? 1 : 0)) % MOD;
        }
        checksum = (checksum * 31 + row) % MOD;
    }
    return checksum;
}

const PI = 3.141592653589793;
const SOLAR_MASS = 4.0 * PI * PI;
const DAYS = 365.24;

function nbody() {
    const b = [
        [0, 0, 0, 0, 0, 0, SOLAR_MASS],
        [4.84143144246472090e+00, -1.16032004402742839e+00, -1.03622044471123109e-01,
            1.66007664274403694e-03 * DAYS, 7.69901118419740425e-03 * DAYS,
            -6.90460016972063023e-05 * DAYS, 9.54791938424326609e-04 * SOLAR_MASS],
        [8.34336671824457987e+00, 4.12479856412430479e+00, -4.03523417114321381e-01,
            -2.76742510726862411e-03 * DAYS, 4.99852801234917238e-03 * DAYS,
            2.30417297573763929e-05 * DAYS, 2.85885980666130812e-04 * SOLAR_MASS],
        [1.28943695621391310e+01, -1.51111514016986312e+01, -2.23307578892655734e-01,
            2.96460137564761618e-03 * DAYS, 2.37847173959480950e-03 * DAYS,
            -2.96589568540237556e-05 * DAYS, 4.36624404335156298e-05 * SOLAR_MASS],
        [1.53796971148509165e+01, -2.59193146099879641e+01, 1.79258772950371181e-01,
            2.68067772490389322e-03 * DAYS, 1.62824170038242295e-03 * DAYS,
            -9.51592254519715870e-05 * DAYS, 5.15138902046611451e-05 * SOLAR_MASS],
    ];
    let px = 0, py = 0, pz = 0;
    for (const body of b) {
        px += body[3] * body[6];
        py += body[4] * body[6];
        pz += body[5] * body[6];
    }
    b[0][3] = -px / b[0][6];
    b[0][4] = -py / b[0][6];
    b[0][5] = -pz / b[0][6];
    for (let step = 0; step < NBODY_STEPS; step++) {
        for (let i = 0; i < 5; i++) {
            for (let j = i + 1; j < 5; j++) {
                const dx = b[i][0] - b[j][0];
                const dy = b[i][1] - b[j][1];
                const dz = b[i][2] - b[j][2];
                const d2 = dx * dx + dy * dy + dz * dz;
                const mag = 0.01 / (d2 * Math.sqrt(d2));
                const bjMass = b[j][6] * mag;
                b[i][3] -= dx * bjMass;
                b[i][4] -= dy * bjMass;
                b[i][5] -= dz * bjMass;
                const biMass = b[i][6] * mag;
                b[j][3] += dx * biMass;
                b[j][4] += dy * biMass;
                b[j][5] += dz * biMass;
            }
            b[i][0] += 0.01 * b[i][3];
            b[i][1] += 0.01 * b[i][4];
            b[i][2] += 0.01 * b[i][5];
        }
    }
    let energy = 0;
    for (let i = 0; i < 5; i++) {
        energy += 0.5 * b[i][6] * (b[i][3] * b[i][3] + b[i][4] * b[i][4] + b[i][5] * b[i][5]);
        for (let j = i + 1; j < 5; j++) {
            const dx = b[i][0] - b[j][0];
            const dy = b[i][1] - b[j][1];
            const dz = b[i][2] - b[j][2];
            energy -= b[i][6] * b[j][6] / Math.sqrt(dx * dx + dy * dy + dz * dz);
        }
    }
    return Math.trunc(energy * 1000000000.0);
}

function pidigits() {
    const a = new Int32Array(PI_DIGITS + 1).fill(2);
    const out = [];
    let nines = 0, predigit = 0;
    for (let j = 1; j <= PI_DIGITS; j++) {
        let q = 0;
        for (let i = PI_DIGITS; i >= 1; i--) {
            const x = 10 * a[i - 1] + q * i;
            const den = 2 * i - 1;
            a[i - 1] = x % den;
            q = Math.floor(x / den);
        }
        a[0] = q % 10;
        q = Math.floor(q / 10);
        if (q === 9) nines++;
        else if (q === 10) {
            out.push(String(predigit + 1));
            for (let k = 0; k < nines; k++) out.push("0");
            predigit = 0;
            nines = 0;
        } else {
            out.push(String(predigit));
            predigit = q;
            for (let k = 0; k < nines; k++) out.push("9");
            nines = 0;
        }
    }
    out.push(String(predigit));
    const digits = out.join("");
    let hash = 5381;
    for (let i = 0; i < digits.length; i++) hash = (hash * 33 + digits.charCodeAt(i)) % MOD;
    return hash;
}

function regexRedux() {
    const data = genDna(REGEX_LENGTH, 42);
    const dna = data.toString("latin1");
    const texts = [
        "agggtaaa|tttaccct", "[cgt]gggtaaa|tttaccc[acg]",
        "a[act]ggtaaa|tttacc[agt]t", "ag[act]gtaaa|tttac[agt]ct",
        "agg[act]taaa|ttta[agt]cct", "aggg[acg]aaa|ttt[cgt]ccct",
        "agggt[cgt]aa|tt[acg]accct", "agggta[cgt]a|t[acg]taccct",
        "agggtaa[cgt]|[acg]ttaccct",
    ];
    let checksum = 0;
    let last = null;
    for (let p = 0; p < texts.length; p++) {
        const pattern = new RegExp("(?:" + texts[p] + ")", "g");
        if (p === texts.length - 1) last = pattern;
        let count = 0;
        while (pattern.exec(dna) !== null) count++;
        checksum = (checksum * 31 + count) % MOD;
    }
    const replaced = dna.replace(last, "-");
    let hash = 5381;
    for (let i = 0; i < replaced.length; i++) hash = (hash * 33 + replaced.charCodeAt(i)) % MOD;
    return BigInt(checksum) * 1000000007n + BigInt(hash);
}

function reverseComplement() {
    const data = genDna(DNA_LENGTH, 42);
    let hash = 5381;
    for (let i = data.length - 1; i >= 0; i--) {
        const b = data[i];
        const comp = b === 97 ? 116 : b === 99 ? 103 : b === 103 ? 99 : 97;
        hash = (hash * 33 + comp) % MOD;
    }
    return hash;
}

function evalA(i, j) {
    const fi = i, fj = j;
    return 1.0 / ((fi + fj) * (fi + fj + 1.0) / 2.0 + fi + 1.0);
}

function spectralNorm() {
    const u = new Float64Array(SPECTRAL_N).fill(1.0);
    const v = new Float64Array(SPECTRAL_N);
    for (let iteration = 0; iteration < 10; iteration++) {
        for (let i = 0; i < SPECTRAL_N; i++) {
            let total = 0;
            for (let j = 0; j < SPECTRAL_N; j++) total += evalA(i, j) * u[j];
            v[i] = total;
        }
        for (let i = 0; i < SPECTRAL_N; i++) {
            let total = 0;
            for (let j = 0; j < SPECTRAL_N; j++) total += evalA(j, i) * v[j];
            u[i] = total;
        }
    }
    let vbv = 0, vv = 0;
    for (let i = 0; i < SPECTRAL_N; i++) {
        vbv += u[i] * v[i];
        vv += v[i] * v[i];
    }
    return Math.trunc(Math.sqrt(vbv / vv) * 1000000000.0);
}

function integerWork() {
    let total = 0;
    for (let i = 0; i < N_INT; i++) total += (i * 3 + 1) % 1000003;
    return total;
}

function floatWork() {
    let x = 0, i = 0;
    while (i < N_FLOAT) {
        x += (i / 1000000.0 + 1.0) * 0.999;
        i += 1.0;
    }
    return Math.trunc(x * 1000.0);
}

function memoryWork() {
    const xs = new Float64Array(N_MEM);
    let value = 3;
    for (let i = 0; i < xs.length; i++) {
        xs[i] = value;
        value += 17;
        if (value >= 1000003) value -= 1000003;
    }
    let total = 0;
    for (let i = 0; i < xs.length; i++) total += xs[i];
    return total;
}

function siftDown(xs, start, end) {
    let root = start;
    while (root * 2 + 1 <= end) {
        let child = root * 2 + 1;
        if (child + 1 <= end && xs[child] < xs[child + 1]) child++;
        if (xs[root] < xs[child]) {
            const tmp = xs[root];
            xs[root] = xs[child];
            xs[child] = tmp;
            root = child;
        } else return;
    }
}

function sortWork() {
    const xs = new Float64Array(N_SORT);
    let x = 1n;
    for (let i = 0; i < xs.length; i++) {
        x = (x * 1103515245n + 12345n) % 2147483647n;
        xs[i] = Number(x);
    }
    let start = Math.floor(xs.length / 2);
    while (start > 0) { start--; siftDown(xs, start, xs.length - 1); }
    let end = xs.length - 1;
    while (end > 0) {
        const tmp = xs[0];
        xs[0] = xs[end];
        xs[end] = tmp;
        end--;
        if (end > 0) siftDown(xs, 0, end);
    }
    let total = 0;
    for (let i = 0; i < xs.length; i++) total = (total * 31 + xs[i]) % MOD;
    return total;
}

function textWork() {
    let hash = 5381;
    for (let round = 0; round < N_TEXT; round++) {
        for (let i = 0; i < PATTERN.length; i++) hash = (hash * 33 + PATTERN.charCodeAt(i)) % MOD;
    }
    return hash;
}

function mapWork() {
    const values = new Map();
    for (let i = 0; i < 10000; i++) {
        const key = (i * 7919) % 100003;
        values.set(key, (values.get(key) || 0) + i);
    }
    let total = 0;
    for (let i = 0; i < 10000; i++) total += values.get((i * 7919) % 100003) || 0;
    return total;
}

function chunkSum(start, count) {
    let total = 0;
    for (let i = 0; i < count; i++) total += (start + i) % 97;
    return total;
}

async function parallelWork() {
    const quarter = N_PAR / 4;
    const jobs = [];
    for (let i = 0; i < 4; i++) {
        jobs.push(new Promise((resolve, reject) => {
            const worker = new Worker(__filename, {
                workerData: { start: quarter * i, count: quarter },
            });
            worker.once("message", resolve);
            worker.once("error", reject);
        }));
    }
    const results = await Promise.all(jobs);
    return results.reduce((total, value) => total + value, 0);
}

function ioRead() {
    const data = fs.readFileSync(IO_PATH);
    let total = 0;
    for (const byte of data) total = (total * 31 + byte) % MOD;
    return total;
}

function dispatch(which) {
    switch (which) {
        case "binary_trees": return binaryTrees();
        case "fannkuch_redux": return fannkuch(8);
        case "fasta": return fasta();
        case "k_nucleotide": return kNucleotide();
        case "mandelbrot": return mandelbrot();
        case "nbody": return nbody();
        case "pidigits": return pidigits();
        case "regex_redux": return regexRedux();
        case "reverse_complement": return reverseComplement();
        case "spectral_norm": return spectralNorm();
        case "integer": return integerWork();
        case "float": return floatWork();
        case "memory": return memoryWork();
        case "sort": return sortWork();
        case "text": return textWork();
        case "map": return mapWork();
        case "concurrency": return parallelWork();
        case "io": return ioRead();
        default: return 0;
    }
}

async function main() {
    const which = process.argv[2] || "startup";
    const start = process.hrtime.bigint();
    const result = await dispatch(which);
    const elapsed = process.hrtime.bigint() - start;
    console.log(`RESULT ${result} ${elapsed}`);
}

if (isMainThread) {
    main().catch((error) => {
        console.error(error);
        process.exit(1);
    });
} else {
    parentPort.postMessage(chunkSum(workerData.start, workerData.count));
}
