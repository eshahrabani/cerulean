<?php
// Comparative benchmark kernels: PHP baseline.
const MOD = 1000000007;
const N_INT = 2000000;
const N_FLOAT = 1000000.0;
const N_MEM = 100000;
const N_SORT = 20000;
const N_TEXT = 1024;
const N_PAR = 400000;
const IO_PATH = "build/comparative/io.txt";
const PATTERN = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";
const IM = 139968;
const IA = 3877;
const IC = 29573;
const DNA_LENGTH = 500000;
const KMER_LENGTH = 100000;
const REGEX_LENGTH = 100000;
const TREE_DEPTH = 14;
const TREE_ROUNDS = 8;
const TREE_NODES = 32767;
const MANDEL_SIZE = 400;
const MANDEL_LIMIT = 50;
const NBODY_STEPS = 100000;
const PI_DIGITS = 500;
const SPECTRAL_N = 100;

function gen_dna(int $length, int $seed): string {
    $out = "";
    for ($i = 0; $i < $length; $i++) {
        $seed = ($seed * IA + IC) % IM;
        $value = $seed / IM;
        $out .= $value < 0.25 ? "a" : ($value < 0.5 ? "c" : ($value < 0.75 ? "g" : "t"));
    }
    return $out;
}

function make_tree(array &$left, array &$right, int &$used, int $depth): int {
    if ($depth === 0) {
        $index = $used++;
        $left[$index] = -1;
        $right[$index] = -1;
        return $index;
    }
    $l = make_tree($left, $right, $used, $depth - 1);
    $r = make_tree($left, $right, $used, $depth - 1);
    $index = $used++;
    $left[$index] = $l;
    $right[$index] = $r;
    return $index;
}

function check_tree(array &$left, array &$right, int $index): int {
    if ($left[$index] < 0) return 1;
    return 1 + check_tree($left, $right, $left[$index]) + check_tree($left, $right, $right[$index]);
}

function binary_trees(): int {
    $left = array_fill(0, TREE_NODES, 0);
    $right = array_fill(0, TREE_NODES, 0);
    $checksum = 0;
    for ($round = 0; $round < TREE_ROUNDS; $round++) {
        $used = 0;
        $checksum = ($checksum * 31 + check_tree($left, $right, make_tree($left, $right, $used, TREE_DEPTH))) % MOD;
    }
    return $checksum;
}

function fannkuch(int $n): int {
    $perm1 = array_fill(0, 16, 0);
    $perm = array_fill(0, 16, 0);
    $count = array_fill(0, 16, 0);
    for ($i = 0; $i < $n; $i++) $perm1[$i] = $i;
    $checksum = 0;
    $permCount = 0;
    $r = $n;
    for (;;) {
        while ($r !== 1) { $count[$r - 1] = $r; $r--; }
        for ($i = 0; $i < $n; $i++) $perm[$i] = $perm1[$i];
        $flips = 0;
        while ($perm[0] !== 0) {
            $k = $perm[0];
            for ($i = 0; $i < intdiv($k + 1, 2); $i++) {
                $tmp = $perm[$i];
                $perm[$i] = $perm[$k - $i];
                $perm[$k - $i] = $tmp;
            }
            $flips++;
        }
        $checksum += $permCount % 2 === 0 ? $flips : -$flips;
        $permCount++;
        for (;;) {
            if ($r === $n) return $checksum;
            $first = $perm1[0];
            for ($i = 0; $i < $r; $i++) $perm1[$i] = $perm1[$i + 1];
            $perm1[$r] = $first;
            $count[$r]--;
            if ($count[$r] > 0) break;
            $r++;
        }
    }
}

function fasta(): int {
    $seed = 42;
    $hash = 5381;
    for ($i = 0; $i < DNA_LENGTH; $i++) {
        $seed = ($seed * IA + IC) % IM;
        $value = $seed / IM;
        $b = $value < 0.25 ? 97 : ($value < 0.5 ? 99 : ($value < 0.75 ? 103 : 116));
        $hash = ($hash * 33 + $b) % MOD;
    }
    return $hash;
}

function base_index(string $b): int {
    return $b === "a" ? 0 : ($b === "c" ? 1 : ($b === "g" ? 2 : 3));
}

function k_nucleotide(): int {
    $dna = gen_dna(KMER_LENGTH, 42);
    $two = [];
    $four = [];
    for ($i = 0; $i + 1 < strlen($dna); $i++) {
        $key = base_index($dna[$i]) * 4 + base_index($dna[$i + 1]);
        $two[$key] = ($two[$key] ?? 0) + 1;
    }
    for ($i = 0; $i + 3 < strlen($dna); $i++) {
        $key = ((base_index($dna[$i]) * 4 + base_index($dna[$i + 1])) * 4
            + base_index($dna[$i + 2])) * 4 + base_index($dna[$i + 3]);
        $four[$key] = ($four[$key] ?? 0) + 1;
    }
    $checksum = 0;
    for ($a = 0; $a < 4; $a++) for ($b = 0; $b < 4; $b++)
        $checksum = ($checksum * 31 + ($two[$a * 4 + $b] ?? 0)) % MOD;
    for ($a = 0; $a < 4; $a++) for ($b = 0; $b < 4; $b++)
        for ($c = 0; $c < 4; $c++) for ($d = 0; $d < 4; $d++) {
            $key = (($a * 4 + $b) * 4 + $c) * 4 + $d;
            $checksum = ($checksum * 31 + ($four[$key] ?? 0)) % MOD;
        }
    return $checksum;
}

function mandelbrot(): int {
    $checksum = 0;
    for ($y = 0; $y < MANDEL_SIZE; $y++) {
        $ci = 2.0 * $y / MANDEL_SIZE - 1.0;
        $row = 0;
        for ($x = 0; $x < MANDEL_SIZE; $x++) {
            $cr = 2.0 * $x / MANDEL_SIZE - 1.5;
            $zr = 0.0;
            $zi = 0.0;
            $inside = true;
            for ($i = 0; $i < MANDEL_LIMIT; $i++) {
                $zr2 = $zr * $zr;
                $zi2 = $zi * $zi;
                if ($zr2 + $zi2 > 4.0) { $inside = false; break; }
                $zi = 2.0 * $zr * $zi + $ci;
                $zr = $zr2 - $zi2 + $cr;
            }
            $row = ($row * 31 + ($inside ? 1 : 0)) % MOD;
        }
        $checksum = ($checksum * 31 + $row) % MOD;
    }
    return $checksum;
}

function nbody(): int {
    $pi = 3.141592653589793;
    $solar = 4.0 * $pi * $pi;
    $days = 365.24;
    $b = [
        [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, $solar],
        [4.84143144246472090e+00, -1.16032004402742839e+00, -1.03622044471123109e-01,
            1.66007664274403694e-03 * $days, 7.69901118419740425e-03 * $days,
            -6.90460016972063023e-05 * $days, 9.54791938424326609e-04 * $solar],
        [8.34336671824457987e+00, 4.12479856412430479e+00, -4.03523417114321381e-01,
            -2.76742510726862411e-03 * $days, 4.99852801234917238e-03 * $days,
            2.30417297573763929e-05 * $days, 2.85885980666130812e-04 * $solar],
        [1.28943695621391310e+01, -1.51111514016986312e+01, -2.23307578892655734e-01,
            2.96460137564761618e-03 * $days, 2.37847173959480950e-03 * $days,
            -2.96589568540237556e-05 * $days, 4.36624404335156298e-05 * $solar],
        [1.53796971148509165e+01, -2.59193146099879641e+01, 1.79258772950371181e-01,
            2.68067772490389322e-03 * $days, 1.62824170038242295e-03 * $days,
            -9.51592254519715870e-05 * $days, 5.15138902046611451e-05 * $solar],
    ];
    $px = $py = $pz = 0.0;
    foreach ($b as $body) {
        $px += $body[3] * $body[6];
        $py += $body[4] * $body[6];
        $pz += $body[5] * $body[6];
    }
    $b[0][3] = -$px / $b[0][6];
    $b[0][4] = -$py / $b[0][6];
    $b[0][5] = -$pz / $b[0][6];
    for ($step = 0; $step < NBODY_STEPS; $step++) {
        for ($i = 0; $i < 5; $i++) {
            for ($j = $i + 1; $j < 5; $j++) {
                $dx = $b[$i][0] - $b[$j][0];
                $dy = $b[$i][1] - $b[$j][1];
                $dz = $b[$i][2] - $b[$j][2];
                $d2 = $dx * $dx + $dy * $dy + $dz * $dz;
                $mag = 0.01 / ($d2 * sqrt($d2));
                $bj = $b[$j][6] * $mag;
                $b[$i][3] -= $dx * $bj;
                $b[$i][4] -= $dy * $bj;
                $b[$i][5] -= $dz * $bj;
                $bi = $b[$i][6] * $mag;
                $b[$j][3] += $dx * $bi;
                $b[$j][4] += $dy * $bi;
                $b[$j][5] += $dz * $bi;
            }
            $b[$i][0] += 0.01 * $b[$i][3];
            $b[$i][1] += 0.01 * $b[$i][4];
            $b[$i][2] += 0.01 * $b[$i][5];
        }
    }
    $energy = 0.0;
    for ($i = 0; $i < 5; $i++) {
        $energy += 0.5 * $b[$i][6] * ($b[$i][3] * $b[$i][3] + $b[$i][4] * $b[$i][4] + $b[$i][5] * $b[$i][5]);
        for ($j = $i + 1; $j < 5; $j++) {
            $dx = $b[$i][0] - $b[$j][0];
            $dy = $b[$i][1] - $b[$j][1];
            $dz = $b[$i][2] - $b[$j][2];
            $energy -= $b[$i][6] * $b[$j][6] / sqrt($dx * $dx + $dy * $dy + $dz * $dz);
        }
    }
    return (int)($energy * 1000000000.0);
}

function pidigits(): int {
    $a = array_fill(0, PI_DIGITS + 1, 2);
    $out = "";
    $nines = 0;
    $predigit = 0;
    for ($j = 1; $j <= PI_DIGITS; $j++) {
        $q = 0;
        for ($i = PI_DIGITS; $i >= 1; $i--) {
            $x = 10 * $a[$i - 1] + $q * $i;
            $den = 2 * $i - 1;
            $a[$i - 1] = $x % $den;
            $q = intdiv($x, $den);
        }
        $a[0] = $q % 10;
        $q = intdiv($q, 10);
        if ($q === 9) $nines++;
        else if ($q === 10) {
            $out .= (string)($predigit + 1);
            $out .= str_repeat("0", $nines);
            $predigit = 0;
            $nines = 0;
        } else {
            $out .= (string)$predigit;
            $predigit = $q;
            $out .= str_repeat("9", $nines);
            $nines = 0;
        }
    }
    $out .= (string)$predigit;
    $hash = 5381;
    for ($i = 0; $i < strlen($out); $i++) $hash = ($hash * 33 + ord($out[$i])) % MOD;
    return $hash;
}

function regex_redux(): int {
    $data = gen_dna(REGEX_LENGTH, 42);
    $texts = [
        "agggtaaa|tttaccct", "[cgt]gggtaaa|tttaccc[acg]",
        "a[act]ggtaaa|tttacc[agt]t", "ag[act]gtaaa|tttac[agt]ct",
        "agg[act]taaa|ttta[agt]cct", "aggg[acg]aaa|ttt[cgt]ccct",
        "agggt[cgt]aa|tt[acg]accct", "agggta[cgt]a|t[acg]taccct",
        "agggtaa[cgt]|[acg]ttaccct",
    ];
    $checksum = 0;
    foreach ($texts as $p => $text) {
        preg_match_all("/(?:" . $text . ")/", $data, $matches);
        $checksum = ($checksum * 31 + count($matches[0])) % MOD;
    }
    $replaced = preg_replace("/(?:" . $texts[8] . ")/", "-", $data);
    $hash = 5381;
    for ($i = 0; $i < strlen($replaced); $i++) $hash = ($hash * 33 + ord($replaced[$i])) % MOD;
    return $checksum * MOD + $hash;
}

function reverse_complement(): int {
    $data = gen_dna(DNA_LENGTH, 42);
    $hash = 5381;
    for ($i = strlen($data) - 1; $i >= 0; $i--) {
        $b = $data[$i];
        $comp = $b === "a" ? 116 : ($b === "c" ? 103 : ($b === "g" ? 99 : 97));
        $hash = ($hash * 33 + $comp) % MOD;
    }
    return $hash;
}

function eval_a(int $i, int $j): float {
    $fi = (float)$i;
    $fj = (float)$j;
    return 1.0 / (($fi + $fj) * ($fi + $fj + 1.0) / 2.0 + $fi + 1.0);
}

function spectral_norm(): int {
    $u = array_fill(0, SPECTRAL_N, 1.0);
    $v = array_fill(0, SPECTRAL_N, 0.0);
    for ($iteration = 0; $iteration < 10; $iteration++) {
        for ($i = 0; $i < SPECTRAL_N; $i++) {
            $total = 0.0;
            for ($j = 0; $j < SPECTRAL_N; $j++) $total += eval_a($i, $j) * $u[$j];
            $v[$i] = $total;
        }
        for ($i = 0; $i < SPECTRAL_N; $i++) {
            $total = 0.0;
            for ($j = 0; $j < SPECTRAL_N; $j++) $total += eval_a($j, $i) * $v[$j];
            $u[$i] = $total;
        }
    }
    $vbv = $vv = 0.0;
    for ($i = 0; $i < SPECTRAL_N; $i++) {
        $vbv += $u[$i] * $v[$i];
        $vv += $v[$i] * $v[$i];
    }
    return (int)(sqrt($vbv / $vv) * 1000000000.0);
}

function integer_work(): int {
    $total = 0;
    for ($i = 0; $i < N_INT; $i++) $total += ($i * 3 + 1) % 1000003;
    return $total;
}

function float_work(): int {
    $x = 0.0;
    for ($i = 0.0; $i < N_FLOAT; $i += 1.0) $x += ($i / 1000000.0 + 1.0) * 0.999;
    return (int)($x * 1000.0);
}

function memory_work(): int {
    $xs = array_fill(0, N_MEM, 0);
    $value = 3;
    for ($i = 0; $i < N_MEM; $i++) {
        $xs[$i] = $value;
        $value += 17;
        if ($value >= 1000003) $value -= 1000003;
    }
    $total = 0;
    foreach ($xs as $x) $total += $x;
    return $total;
}

function sift_down(array &$xs, int $start, int $end): void {
    $root = $start;
    while ($root * 2 + 1 <= $end) {
        $child = $root * 2 + 1;
        if ($child + 1 <= $end && $xs[$child] < $xs[$child + 1]) $child++;
        if ($xs[$root] < $xs[$child]) {
            $tmp = $xs[$root];
            $xs[$root] = $xs[$child];
            $xs[$child] = $tmp;
            $root = $child;
        } else return;
    }
}

function sort_work(): int {
    $xs = array_fill(0, N_SORT, 0);
    $x = 1;
    for ($i = 0; $i < N_SORT; $i++) {
        $x = ($x * 1103515245 + 12345) % 2147483647;
        $xs[$i] = $x;
    }
    $start = intdiv(N_SORT, 2);
    while ($start > 0) { $start--; sift_down($xs, $start, N_SORT - 1); }
    $end = N_SORT - 1;
    while ($end > 0) {
        $tmp = $xs[0];
        $xs[0] = $xs[$end];
        $xs[$end] = $tmp;
        $end--;
        if ($end > 0) sift_down($xs, 0, $end);
    }
    $total = 0;
    foreach ($xs as $value) $total = ($total * 31 + $value) % MOD;
    return $total;
}

function text_work(): int {
    $hash = 5381;
    for ($round = 0; $round < N_TEXT; $round++) {
        for ($i = 0; $i < strlen(PATTERN); $i++) $hash = ($hash * 33 + ord(PATTERN[$i])) % MOD;
    }
    return $hash;
}

function map_work(): int {
    $values = [];
    for ($i = 0; $i < 10000; $i++) {
        $key = ($i * 7919) % 100003;
        $values[$key] = ($values[$key] ?? 0) + $i;
    }
    $total = 0;
    for ($i = 0; $i < 10000; $i++) $total += $values[($i * 7919) % 100003] ?? 0;
    return $total;
}

function chunk_sum(int $start, int $count): int {
    $total = 0;
    for ($i = 0; $i < $count; $i++) $total += ($start + $i) % 97;
    return $total;
}

function parallel_work(): int {
    $quarter = intdiv(N_PAR, 4);
    $children = [];
    for ($i = 0; $i < 4; $i++) {
        $pair = stream_socket_pair(STREAM_PF_UNIX, STREAM_SOCK_STREAM, STREAM_IPPROTO_IP);
        if ($pair === false) return chunk_sum(0, $quarter) + chunk_sum($quarter, $quarter)
            + chunk_sum($quarter * 2, $quarter) + chunk_sum($quarter * 3, $quarter);
        $pid = pcntl_fork();
        if ($pid === 0) {
            fclose($pair[0]);
            fwrite($pair[1], (string)chunk_sum($quarter * $i, $quarter));
            fclose($pair[1]);
            exit(0);
        }
        fclose($pair[1]);
        $children[] = [$pid, $pair[0]];
    }
    $total = 0;
    foreach ($children as [$pid, $socket]) {
        $total += (int)stream_get_contents($socket);
        fclose($socket);
        pcntl_waitpid($pid, $status);
    }
    return $total;
}

function io_read(): int {
    $data = file_get_contents(IO_PATH);
    if ($data === false) return -1;
    $total = 0;
    for ($i = 0; $i < strlen($data); $i++) $total = ($total * 31 + ord($data[$i])) % MOD;
    return $total;
}

function dispatch(string $which): int {
    switch ($which) {
        case "binary_trees": return binary_trees();
        case "fannkuch_redux": return fannkuch(8);
        case "fasta": return fasta();
        case "k_nucleotide": return k_nucleotide();
        case "mandelbrot": return mandelbrot();
        case "nbody": return nbody();
        case "pidigits": return pidigits();
        case "regex_redux": return regex_redux();
        case "reverse_complement": return reverse_complement();
        case "spectral_norm": return spectral_norm();
        case "integer": return integer_work();
        case "float": return float_work();
        case "memory": return memory_work();
        case "sort": return sort_work();
        case "text": return text_work();
        case "map": return map_work();
        case "concurrency": return parallel_work();
        case "io": return io_read();
        default: return 0;
    }
}

$which = $argv[1] ?? "startup";
$start = hrtime(true);
$result = dispatch($which);
$elapsed = hrtime(true) - $start;
echo "RESULT $result $elapsed\n";
