// Comparative benchmark kernels: C# baseline (Mono / .NET-compatible).
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;

public static class Bench {
    const long MOD = 1000000007L;
    const long N_INT = 2000000L;
    const double N_FLOAT = 1000000.0;
    const int N_MEM = 100000;
    const int N_SORT = 20000;
    const int N_TEXT = 1024;
    const int N_PAR = 400000;
    const string IO_PATH = "build/comparative/io.txt";
    const string PATTERN = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";
    const long IM = 139968L, IA = 3877L, IC = 29573L;
    const int DNA_LENGTH = 500000, KMER_LENGTH = 100000, REGEX_LENGTH = 100000;
    const int TREE_DEPTH = 14, TREE_ROUNDS = 8, TREE_NODES = 32767;
    const int MANDEL_SIZE = 400, MANDEL_LIMIT = 50;
    const int NBODY_STEPS = 100000, PI_DIGITS = 500, SPECTRAL_N = 100;

    static long GenDna(byte[] data, long seed) {
        for (int i = 0; i < data.Length; i++) {
            seed = (seed * IA + IC) % IM;
            double value = (double)seed / (double)IM;
            data[i] = (byte)(value < 0.25 ? 97 : value < 0.5 ? 99 : value < 0.75 ? 103 : 116);
        }
        return seed;
    }

    static long MakeTree(long[] left, long[] right, ref int used, int depth) {
        if (depth == 0) {
            int index = used++;
            left[index] = -1;
            right[index] = -1;
            return index;
        }
        long l = MakeTree(left, right, ref used, depth - 1);
        long r = MakeTree(left, right, ref used, depth - 1);
        int at = used++;
        left[at] = l;
        right[at] = r;
        return at;
    }

    static long CheckTree(long[] left, long[] right, long index) {
        int i = (int)index;
        if (left[i] < 0) return 1;
        return 1 + CheckTree(left, right, left[i]) + CheckTree(left, right, right[i]);
    }

    static long BinaryTrees() {
        long[] left = new long[TREE_NODES];
        long[] right = new long[TREE_NODES];
        long checksum = 0;
        for (int round = 0; round < TREE_ROUNDS; round++) {
            int used = 0;
            long root = MakeTree(left, right, ref used, TREE_DEPTH);
            checksum = (checksum * 31 + CheckTree(left, right, root)) % MOD;
        }
        return checksum;
    }

    static long Fannkuch(int n) {
        int[] perm1 = new int[16];
        int[] perm = new int[16];
        int[] count = new int[16];
        for (int i = 0; i < n; i++) perm1[i] = i;
        long checksum = 0, permCount = 0;
        int r = n;
        while (true) {
            while (r != 1) { count[r - 1] = r; r--; }
            Array.Copy(perm1, perm, n);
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
                Array.Copy(perm1, 1, perm1, 0, r);
                perm1[r] = first;
                count[r]--;
                if (count[r] > 0) break;
                r++;
            }
        }
    }

    static long Fasta() {
        long seed = 42, hash = 5381;
        for (int i = 0; i < DNA_LENGTH; i++) {
            seed = (seed * IA + IC) % IM;
            double value = (double)seed / (double)IM;
            int b = value < 0.25 ? 97 : value < 0.5 ? 99 : value < 0.75 ? 103 : 116;
            hash = (hash * 33 + b) % MOD;
        }
        return hash;
    }

    static int BaseIndex(byte b) {
        return b == 97 ? 0 : b == 99 ? 1 : b == 103 ? 2 : 3;
    }

    static long KNucleotide() {
        byte[] dna = new byte[KMER_LENGTH];
        GenDna(dna, 42);
        Dictionary<int, long> two = new Dictionary<int, long>();
        Dictionary<int, long> four = new Dictionary<int, long>();
        for (int i = 0; i + 1 < dna.Length; i++) {
            int key = BaseIndex(dna[i]) * 4 + BaseIndex(dna[i + 1]);
            long value;
            two.TryGetValue(key, out value);
            two[key] = value + 1;
        }
        for (int i = 0; i + 3 < dna.Length; i++) {
            int key = ((BaseIndex(dna[i]) * 4 + BaseIndex(dna[i + 1])) * 4
                + BaseIndex(dna[i + 2])) * 4 + BaseIndex(dna[i + 3]);
            long value;
            four.TryGetValue(key, out value);
            four[key] = value + 1;
        }
        long checksum = 0;
        for (int a = 0; a < 4; a++) for (int b = 0; b < 4; b++) {
            long value;
            two.TryGetValue(a * 4 + b, out value);
            checksum = (checksum * 31 + value) % MOD;
        }
        for (int a = 0; a < 4; a++) for (int b = 0; b < 4; b++)
            for (int c = 0; c < 4; c++) for (int d = 0; d < 4; d++) {
                long value;
                four.TryGetValue(((a * 4 + b) * 4 + c) * 4 + d, out value);
                checksum = (checksum * 31 + value) % MOD;
            }
        return checksum;
    }

    static long Mandelbrot() {
        long checksum = 0;
        for (int y = 0; y < MANDEL_SIZE; y++) {
            double ci = 2.0 * y / MANDEL_SIZE - 1.0;
            long row = 0;
            for (int x = 0; x < MANDEL_SIZE; x++) {
                double cr = 2.0 * x / MANDEL_SIZE - 1.5;
                double zr = 0.0, zi = 0.0;
                bool inside = true;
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

    class Body {
        public double x, y, z, vx, vy, vz, mass;
        public Body(double x, double y, double z, double vx, double vy, double vz, double mass) {
            this.x = x; this.y = y; this.z = z;
            this.vx = vx; this.vy = vy; this.vz = vz; this.mass = mass;
        }
    }

    const double PI = 3.141592653589793;
    const double SOLAR_MASS = 4.0 * PI * PI;
    const double DAYS = 365.24;

    static long NBody() {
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
        foreach (Body body in b) {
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
                    double mag = 0.01 / (d2 * Math.Sqrt(d2));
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
                energy -= b[i].mass * b[j].mass / Math.Sqrt(dx * dx + dy * dy + dz * dz);
            }
        }
        return (long)(energy * 1000000000.0);
    }

    static long Pidigits() {
        int[] a = new int[PI_DIGITS + 1];
        for (int i = 0; i <= PI_DIGITS; i++) a[i] = 2;
        StringBuilder output = new StringBuilder(PI_DIGITS + 1);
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
                output.Append((char)('0' + predigit + 1));
                output.Append('0', nines);
                predigit = 0;
                nines = 0;
            } else {
                output.Append((char)('0' + predigit));
                predigit = q;
                output.Append('9', nines);
                nines = 0;
            }
        }
        output.Append((char)('0' + predigit));
        long hash = 5381;
        for (int i = 0; i < output.Length; i++) hash = (hash * 33 + output[i]) % MOD;
        return hash;
    }

    static long RegexRedux() {
        byte[] data = new byte[REGEX_LENGTH];
        GenDna(data, 42);
        char[] chars = new char[data.Length];
        for (int i = 0; i < data.Length; i++) chars[i] = (char)data[i];
        string dna = new string(chars);
        string[] texts = {
            "agggtaaa|tttaccct", "[cgt]gggtaaa|tttaccc[acg]",
            "a[act]ggtaaa|tttacc[agt]t", "ag[act]gtaaa|tttac[agt]ct",
            "agg[act]taaa|ttta[agt]cct", "aggg[acg]aaa|ttt[cgt]ccct",
            "agggt[cgt]aa|tt[acg]accct", "agggta[cgt]a|t[acg]taccct",
            "agggtaa[cgt]|[acg]ttaccct",
        };
        long checksum = 0;
        Regex last = null;
        for (int p = 0; p < texts.Length; p++) {
            Regex pattern = new Regex("(?:" + texts[p] + ")");
            if (p == texts.Length - 1) last = pattern;
            checksum = (checksum * 31 + pattern.Matches(dna).Count) % MOD;
        }
        string replaced = last.Replace(dna, "-");
        long hash = 5381;
        for (int i = 0; i < replaced.Length; i++) hash = (hash * 33 + replaced[i]) % MOD;
        return checksum * MOD + hash;
    }

    static long ReverseComplement() {
        byte[] data = new byte[DNA_LENGTH];
        GenDna(data, 42);
        long hash = 5381;
        for (int i = data.Length - 1; i >= 0; i--) {
            byte b = data[i];
            byte comp = (byte)(b == 97 ? 116 : b == 99 ? 103 : b == 103 ? 99 : 97);
            hash = (hash * 33 + comp) % MOD;
        }
        return hash;
    }

    static double EvalA(int i, int j) {
        double fi = i, fj = j;
        return 1.0 / ((fi + fj) * (fi + fj + 1.0) / 2.0 + fi + 1.0);
    }

    static long SpectralNorm() {
        double[] u = new double[SPECTRAL_N];
        double[] v = new double[SPECTRAL_N];
        for (int i = 0; i < SPECTRAL_N; i++) u[i] = 1.0;
        for (int iteration = 0; iteration < 10; iteration++) {
            for (int i = 0; i < SPECTRAL_N; i++) {
                double total = 0;
                for (int j = 0; j < SPECTRAL_N; j++) total += EvalA(i, j) * u[j];
                v[i] = total;
            }
            for (int i = 0; i < SPECTRAL_N; i++) {
                double total = 0;
                for (int j = 0; j < SPECTRAL_N; j++) total += EvalA(j, i) * v[j];
                u[i] = total;
            }
        }
        double vbv = 0, vv = 0;
        for (int i = 0; i < SPECTRAL_N; i++) {
            vbv += u[i] * v[i];
            vv += v[i] * v[i];
        }
        return (long)(Math.Sqrt(vbv / vv) * 1000000000.0);
    }

    static long IntegerWork() {
        long total = 0;
        for (long i = 0; i < N_INT; i++) total += (i * 3 + 1) % 1000003;
        return total;
    }

    static long FloatWork() {
        double x = 0;
        for (double i = 0; i < N_FLOAT; i += 1.0) x += (i / 1000000.0 + 1.0) * 0.999;
        return (long)(x * 1000.0);
    }

    static long MemoryWork() {
        long[] xs = new long[N_MEM];
        long value = 3;
        for (int i = 0; i < xs.Length; i++) {
            xs[i] = value;
            value += 17;
            if (value >= 1000003) value -= 1000003;
        }
        long total = 0;
        foreach (long x in xs) total += x;
        return total;
    }

    static void SiftDown(long[] xs, int start, int end) {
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

    static long SortWork() {
        long[] xs = new long[N_SORT];
        long x = 1;
        for (int i = 0; i < xs.Length; i++) {
            x = (x * 1103515245L + 12345L) % 2147483647L;
            xs[i] = x;
        }
        int start = xs.Length / 2;
        while (start > 0) { start--; SiftDown(xs, start, xs.Length - 1); }
        int end = xs.Length - 1;
        while (end > 0) {
            long tmp = xs[0];
            xs[0] = xs[end];
            xs[end] = tmp;
            end--;
            if (end > 0) SiftDown(xs, 0, end);
        }
        long total = 0;
        foreach (long value in xs) total = (total * 31 + value) % MOD;
        return total;
    }

    static long TextWork() {
        long hash = 5381;
        for (int round = 0; round < N_TEXT; round++) {
            for (int i = 0; i < PATTERN.Length; i++) hash = (hash * 33 + PATTERN[i]) % MOD;
        }
        return hash;
    }

    static long MapWork() {
        Dictionary<long, long> values = new Dictionary<long, long>();
        for (long i = 0; i < 10000; i++) {
            long key = (i * 7919) % 100003;
            long value;
            values.TryGetValue(key, out value);
            values[key] = value + i;
        }
        long total = 0;
        for (long i = 0; i < 10000; i++) {
            long value;
            values.TryGetValue((i * 7919) % 100003, out value);
            total += value;
        }
        return total;
    }

    static int ChunkSum(int start, int count) {
        int total = 0;
        for (int i = 0; i < count; i++) total += (start + i) % 97;
        return total;
    }

    static long ParallelWork() {
        int quarter = N_PAR / 4;
        int[] results = new int[4];
        Thread[] threads = new Thread[4];
        for (int i = 0; i < 4; i++) {
            int index = i;
            threads[i] = new Thread(() => { results[index] = ChunkSum(quarter * index, quarter); });
            threads[i].Start();
        }
        for (int i = 0; i < 4; i++) threads[i].Join();
        return results[0] + results[1] + results[2] + results[3];
    }

    static long IoRead() {
        byte[] data = File.ReadAllBytes(IO_PATH);
        long total = 0;
        foreach (byte b in data) total = (total * 31 + b) % MOD;
        return total;
    }

    static long Dispatch(string which) {
        switch (which) {
            case "binary_trees": return BinaryTrees();
            case "fannkuch_redux": return Fannkuch(8);
            case "fasta": return Fasta();
            case "k_nucleotide": return KNucleotide();
            case "mandelbrot": return Mandelbrot();
            case "nbody": return NBody();
            case "pidigits": return Pidigits();
            case "regex_redux": return RegexRedux();
            case "reverse_complement": return ReverseComplement();
            case "spectral_norm": return SpectralNorm();
            case "integer": return IntegerWork();
            case "float": return FloatWork();
            case "memory": return MemoryWork();
            case "sort": return SortWork();
            case "text": return TextWork();
            case "map": return MapWork();
            case "concurrency": return ParallelWork();
            case "io": return IoRead();
            default: return 0;
        }
    }

    public static void Main(string[] args) {
        string which = args.Length > 0 ? args[0] : "startup";
        Stopwatch watch = Stopwatch.StartNew();
        long result = Dispatch(which);
        watch.Stop();
        long elapsed = watch.ElapsedTicks * 1000000000L / Stopwatch.Frequency;
        Console.WriteLine("RESULT " + result + " " + elapsed);
    }
}
