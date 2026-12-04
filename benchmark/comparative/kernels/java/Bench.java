// Comparative benchmark kernels: Java baseline.
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.HashMap;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

public final class Bench {
    static final long MOD = 1_000_000_007L;
    static final long N_INT = 2_000_000L;
    static final double N_FLOAT = 1_000_000.0;
    static final int N_MEM = 100_000;
    static final int N_SORT = 20_000;
    static final int N_TEXT = 1024;
    static final int N_PAR = 400_000;
    static final String IO_PATH = "build/comparative/io.txt";
    static final String PATTERN = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";
    static final long IM = 139_968, IA = 3_877, IC = 29_573;
    static final int DNA_LENGTH = 500_000, KMER_LENGTH = 100_000, REGEX_LENGTH = 100_000;
    static final int TREE_DEPTH = 14, TREE_ROUNDS = 8, TREE_NODES = 32_767;
    static final int MANDEL_SIZE = 400, MANDEL_LIMIT = 50;
    static final int NBODY_STEPS = 100_000, PI_DIGITS = 500, SPECTRAL_N = 100;

    static long genDna(byte[] out, long seed) {
        for (int i = 0; i < out.length; i++) {
            seed = (seed * IA + IC) % IM;
            double value = (double) seed / (double) IM;
            out[i] = (byte) (value < 0.25 ? 97 : value < 0.5 ? 99 : value < 0.75 ? 103 : 116);
        }
        return seed;
    }

    static long makeTree(long[] left, long[] right, int[] used, int depth) {
        if (depth == 0) {
            long index = used[0]++;
            left[(int) index] = -1;
            right[(int) index] = -1;
            return index;
        }
        long l = makeTree(left, right, used, depth - 1);
        long r = makeTree(left, right, used, depth - 1);
        long index = used[0]++;
        left[(int) index] = l;
        right[(int) index] = r;
        return index;
    }

    static long checkTree(long[] left, long[] right, long index) {
        if (left[(int) index] < 0) return 1;
        return 1 + checkTree(left, right, left[(int) index])
                + checkTree(left, right, right[(int) index]);
    }

    static long binaryTrees() {
        long[] left = new long[TREE_NODES];
        long[] right = new long[TREE_NODES];
        long checksum = 0;
        for (int round = 0; round < TREE_ROUNDS; round++) {
            int[] used = new int[1];
            long root = makeTree(left, right, used, TREE_DEPTH);
            checksum = (checksum * 31 + checkTree(left, right, root)) % MOD;
        }
        return checksum;
    }

    static long fannkuch(int n) {
        int[] perm1 = new int[16];
        int[] perm = new int[16];
        int[] count = new int[16];
        for (int i = 0; i < n; i++) perm1[i] = i;
        long checksum = 0, permCount = 0;
        int r = n;
        while (true) {
            while (r != 1) { count[r - 1] = r; r--; }
            System.arraycopy(perm1, 0, perm, 0, n);
            int flips = 0;
            while (perm[0] != 0) {
                int k = perm[0];
                for (int i = 0; i < (k + 1) / 2; i++) {
                    int tmp = perm[i];
                    perm[i] = perm[k - i];
                    perm[k - i] = tmp;
                }
                flips++;
            }
            checksum += permCount % 2 == 0 ? flips : -flips;
            permCount++;
            while (true) {
                if (r == n) return checksum;
                int first = perm1[0];
                System.arraycopy(perm1, 1, perm1, 0, r);
                perm1[r] = first;
                count[r]--;
                if (count[r] > 0) break;
                r++;
            }
        }
    }

    static long fasta() {
        long seed = 42, hash = 5381;
        for (int i = 0; i < DNA_LENGTH; i++) {
            seed = (seed * IA + IC) % IM;
            double value = (double) seed / (double) IM;
            int b = value < 0.25 ? 97 : value < 0.5 ? 99 : value < 0.75 ? 103 : 116;
            hash = (hash * 33 + b) % MOD;
        }
        return hash;
    }

    static int baseIndex(byte b) {
        return b == 97 ? 0 : b == 99 ? 1 : b == 103 ? 2 : 3;
    }

    static long kNucleotide() {
        byte[] dna = new byte[KMER_LENGTH];
        genDna(dna, 42);
        Map<Integer, Long> two = new HashMap<>();
        Map<Integer, Long> four = new HashMap<>();
        for (int i = 0; i + 1 < dna.length; i++) {
            int key = baseIndex(dna[i]) * 4 + baseIndex(dna[i + 1]);
            two.merge(key, 1L, Long::sum);
        }
        for (int i = 0; i + 3 < dna.length; i++) {
            int key = ((baseIndex(dna[i]) * 4 + baseIndex(dna[i + 1])) * 4
                    + baseIndex(dna[i + 2])) * 4 + baseIndex(dna[i + 3]);
            four.merge(key, 1L, Long::sum);
        }
        long checksum = 0;
        for (int a = 0; a < 4; a++) for (int b = 0; b < 4; b++) {
            checksum = (checksum * 31 + two.getOrDefault(a * 4 + b, 0L)) % MOD;
        }
        for (int a = 0; a < 4; a++) for (int b = 0; b < 4; b++)
            for (int c = 0; c < 4; c++) for (int d = 0; d < 4; d++) {
                int key = ((a * 4 + b) * 4 + c) * 4 + d;
                checksum = (checksum * 31 + four.getOrDefault(key, 0L)) % MOD;
            }
        return checksum;
    }

    static long mandelbrot() {
        long checksum = 0;
        for (int y = 0; y < MANDEL_SIZE; y++) {
            double ci = 2.0 * y / MANDEL_SIZE - 1.0;
            long row = 0;
            for (int x = 0; x < MANDEL_SIZE; x++) {
                double cr = 2.0 * x / MANDEL_SIZE - 1.5;
                double zr = 0.0, zi = 0.0;
                boolean inside = true;
                for (int i = 0; i < MANDEL_LIMIT; i++) {
                    double zr2 = zr * zr, zi2 = zi * zi;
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

    static final class Body {
        double x, y, z, vx, vy, vz, mass;
        Body(double x, double y, double z, double vx, double vy, double vz, double mass) {
            this.x = x; this.y = y; this.z = z;
            this.vx = vx; this.vy = vy; this.vz = vz; this.mass = mass;
        }
    }

    static final double PI = 3.141592653589793;
    static final double SOLAR_MASS = 4.0 * PI * PI;
    static final double DAYS = 365.24;

    static long nbody() {
        Body[] b = {
            new Body(0, 0, 0, 0, 0, 0, SOLAR_MASS),
            new Body(4.84143144246472090e+00, -1.16032004402742839e+00, -1.03622044471123109e-01,
                    1.66007664274403694e-03 * DAYS, 7.69901118419740425e-03 * DAYS,
                    -6.90460016972063023e-05 * DAYS, 9.54791938424326609e-04 * SOLAR_MASS),
            new Body(8.34336671824457987e+00, 4.12479856412430479e+00, -4.03523417114321381e-01,
                    -2.76742510726862411e-03 * DAYS, 4.99852801234917238e-03 * DAYS,
                    2.30417297573763929e-05 * DAYS, 2.85885980666130812e-04 * SOLAR_MASS),
            new Body(1.28943695621391310e+01, -1.51111514016986312e+01, -2.23307578892655734e-01,
                    2.96460137564761618e-03 * DAYS, 2.37847173959480950e-03 * DAYS,
                    -2.96589568540237556e-05 * DAYS, 4.36624404335156298e-05 * SOLAR_MASS),
            new Body(1.53796971148509165e+01, -2.59193146099879641e+01, 1.79258772950371181e-01,
                    2.68067772490389322e-03 * DAYS, 1.62824170038242295e-03 * DAYS,
                    -9.51592254519715870e-05 * DAYS, 5.15138902046611451e-05 * SOLAR_MASS),
        };
        double px = 0, py = 0, pz = 0;
        for (Body body : b) {
            px += body.vx * body.mass;
            py += body.vy * body.mass;
            pz += body.vz * body.mass;
        }
        b[0].vx = -px / b[0].mass;
        b[0].vy = -py / b[0].mass;
        b[0].vz = -pz / b[0].mass;
        for (int step = 0; step < NBODY_STEPS; step++) {
            for (int i = 0; i < 5; i++) {
                for (int j = i + 1; j < 5; j++) {
                    double dx = b[i].x - b[j].x;
                    double dy = b[i].y - b[j].y;
                    double dz = b[i].z - b[j].z;
                    double d2 = dx * dx + dy * dy + dz * dz;
                    double mag = 0.01 / (d2 * Math.sqrt(d2));
                    double bjMass = b[j].mass * mag;
                    b[i].vx -= dx * bjMass;
                    b[i].vy -= dy * bjMass;
                    b[i].vz -= dz * bjMass;
                    double biMass = b[i].mass * mag;
                    b[j].vx += dx * biMass;
                    b[j].vy += dy * biMass;
                    b[j].vz += dz * biMass;
                }
                b[i].x += 0.01 * b[i].vx;
                b[i].y += 0.01 * b[i].vy;
                b[i].z += 0.01 * b[i].vz;
            }
        }
        double energy = 0;
        for (int i = 0; i < 5; i++) {
            energy += 0.5 * b[i].mass * (b[i].vx * b[i].vx + b[i].vy * b[i].vy + b[i].vz * b[i].vz);
            for (int j = i + 1; j < 5; j++) {
                double dx = b[i].x - b[j].x;
                double dy = b[i].y - b[j].y;
                double dz = b[i].z - b[j].z;
                energy -= b[i].mass * b[j].mass / Math.sqrt(dx * dx + dy * dy + dz * dz);
            }
        }
        return (long) (energy * 1_000_000_000.0);
    }

    static long pidigits() {
        int[] a = new int[PI_DIGITS + 1];
        java.util.Arrays.fill(a, 2);
        StringBuilder out = new StringBuilder(PI_DIGITS + 1);
        int nines = 0, predigit = 0;
        for (int j = 1; j <= PI_DIGITS; j++) {
            int q = 0;
            for (int i = PI_DIGITS; i >= 1; i--) {
                int x = 10 * a[i - 1] + q * i;
                int den = 2 * i - 1;
                a[i - 1] = x % den;
                q = x / den;
            }
            a[0] = q % 10;
            q /= 10;
            if (q == 9) nines++;
            else if (q == 10) {
                out.append((char) ('0' + predigit + 1));
                out.append("0".repeat(nines));
                predigit = 0;
                nines = 0;
            } else {
                out.append((char) ('0' + predigit));
                predigit = q;
                out.append("9".repeat(nines));
                nines = 0;
            }
        }
        out.append((char) ('0' + predigit));
        long hash = 5381;
        for (int i = 0; i < out.length(); i++) hash = (hash * 33 + out.charAt(i)) % MOD;
        return hash;
    }

    static long regexRedux() {
        byte[] data = new byte[REGEX_LENGTH];
        genDna(data, 42);
        String dna = new String(data, java.nio.charset.StandardCharsets.ISO_8859_1);
        String[] texts = {
            "agggtaaa|tttaccct", "[cgt]gggtaaa|tttaccc[acg]",
            "a[act]ggtaaa|tttacc[agt]t", "ag[act]gtaaa|tttac[agt]ct",
            "agg[act]taaa|ttta[agt]cct", "aggg[acg]aaa|ttt[cgt]ccct",
            "agggt[cgt]aa|tt[acg]accct", "agggta[cgt]a|t[acg]taccct",
            "agggtaa[cgt]|[acg]ttaccct",
        };
        long checksum = 0;
        Pattern last = null;
        for (int p = 0; p < texts.length; p++) {
            Pattern pattern = Pattern.compile("(?:" + texts[p] + ")");
            if (p == texts.length - 1) last = pattern;
            long count = 0;
            Matcher matcher = pattern.matcher(dna);
            while (matcher.find()) count++;
            checksum = (checksum * 31 + count) % MOD;
        }
        String replaced = last.matcher(dna).replaceAll("-");
        long hash = 5381;
        for (int i = 0; i < replaced.length(); i++) hash = (hash * 33 + replaced.charAt(i)) % MOD;
        return checksum * MOD + hash;
    }

    static long reverseComplement() {
        byte[] data = new byte[DNA_LENGTH];
        genDna(data, 42);
        long hash = 5381;
        for (int i = data.length - 1; i >= 0; i--) {
            byte b = data[i];
            byte comp = (byte) (b == 97 ? 116 : b == 99 ? 103 : b == 103 ? 99 : 97);
            hash = (hash * 33 + comp) % MOD;
        }
        return hash;
    }

    static double evalA(int i, int j) {
        double fi = i, fj = j;
        return 1.0 / ((fi + fj) * (fi + fj + 1.0) / 2.0 + fi + 1.0);
    }

    static long spectralNorm() {
        double[] u = new double[SPECTRAL_N];
        double[] v = new double[SPECTRAL_N];
        java.util.Arrays.fill(u, 1.0);
        for (int iteration = 0; iteration < 10; iteration++) {
            for (int i = 0; i < SPECTRAL_N; i++) {
                double total = 0;
                for (int j = 0; j < SPECTRAL_N; j++) total += evalA(i, j) * u[j];
                v[i] = total;
            }
            for (int i = 0; i < SPECTRAL_N; i++) {
                double total = 0;
                for (int j = 0; j < SPECTRAL_N; j++) total += evalA(j, i) * v[j];
                u[i] = total;
            }
        }
        double vbv = 0, vv = 0;
        for (int i = 0; i < SPECTRAL_N; i++) {
            vbv += u[i] * v[i];
            vv += v[i] * v[i];
        }
        return (long) (Math.sqrt(vbv / vv) * 1_000_000_000.0);
    }

    static long integerWork() {
        long total = 0;
        for (long i = 0; i < N_INT; i++) total += (i * 3 + 1) % 1_000_003;
        return total;
    }

    static long floatWork() {
        double x = 0;
        for (double i = 0; i < N_FLOAT; i += 1.0) x += (i / 1_000_000.0 + 1.0) * 0.999;
        return (long) (x * 1000.0);
    }

    static long memoryWork() {
        long[] xs = new long[N_MEM];
        long value = 3;
        for (int i = 0; i < xs.length; i++) {
            xs[i] = value;
            value += 17;
            if (value >= 1_000_003) value -= 1_000_003;
        }
        long total = 0;
        for (long x : xs) total += x;
        return total;
    }

    static void siftDown(long[] xs, int start, int end) {
        int root = start;
        while (root * 2 + 1 <= end) {
            int child = root * 2 + 1;
            if (child + 1 <= end && xs[child] < xs[child + 1]) child++;
            if (xs[root] < xs[child]) {
                long tmp = xs[root];
                xs[root] = xs[child];
                xs[child] = tmp;
                root = child;
            } else return;
        }
    }

    static long sortWork() {
        long[] xs = new long[N_SORT];
        long x = 1;
        for (int i = 0; i < xs.length; i++) {
            x = (x * 1_103_515_245L + 12_345) % 2_147_483_647L;
            xs[i] = x;
        }
        int start = xs.length / 2;
        while (start > 0) { start--; siftDown(xs, start, xs.length - 1); }
        int end = xs.length - 1;
        while (end > 0) {
            long tmp = xs[0];
            xs[0] = xs[end];
            xs[end] = tmp;
            end--;
            if (end > 0) siftDown(xs, 0, end);
        }
        long total = 0;
        for (long value : xs) total = (total * 31 + value) % MOD;
        return total;
    }

    static long textWork() {
        long hash = 5381;
        for (int round = 0; round < N_TEXT; round++) {
            for (int i = 0; i < PATTERN.length(); i++) {
                hash = (hash * 33 + PATTERN.charAt(i)) % MOD;
            }
        }
        return hash;
    }

    static long mapWork() {
        Map<Long, Long> values = new HashMap<>();
        for (long i = 0; i < 10_000; i++) {
            long key = (i * 7919) % 100_003;
            values.merge(key, i, Long::sum);
        }
        long total = 0;
        for (long i = 0; i < 10_000; i++) total += values.getOrDefault((i * 7919) % 100_003, 0L);
        return total;
    }

    static int chunkSum(int start, int count) {
        int total = 0;
        for (int i = 0; i < count; i++) total += (start + i) % 97;
        return total;
    }

    static long parallelWork() throws InterruptedException {
        int quarter = N_PAR / 4;
        Thread[] threads = new Thread[4];
        int[] results = new int[4];
        for (int i = 0; i < 4; i++) {
            final int index = i;
            threads[i] = new Thread(() -> results[index] = chunkSum(quarter * index, quarter));
            threads[i].start();
        }
        for (Thread thread : threads) thread.join();
        return results[0] + results[1] + results[2] + results[3];
    }

    static long ioRead() throws IOException {
        byte[] data = Files.readAllBytes(Path.of(IO_PATH));
        long total = 0;
        for (byte b : data) total = (total * 31 + b) % MOD;
        return total;
    }

    static long dispatch(String which) throws Exception {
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

    public static void main(String[] args) throws Exception {
        String which = args.length > 0 ? args[0] : "startup";
        long start = System.nanoTime();
        long result = dispatch(which);
        long elapsed = System.nanoTime() - start;
        System.out.printf("RESULT %d %d%n", result, elapsed);
    }
}
