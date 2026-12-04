// Comparative benchmark kernels: Go baseline.
package main

import (
	"fmt"
	"math"
	"os"
	"strings"
	"sync"
	"time"
)

const (
	mod         int64 = 1000000007
	nInt        int64 = 2000000
	nFloat            = 1000000.0
	nMem              = 100000
	nSort             = 20000
	nText             = 1024
	nPar        int32 = 400000
	ioPath            = "build/comparative/io.txt"
	pattern           = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
	im          int64 = 139968
	ia          int64 = 3877
	ic          int64 = 29573
	dnaLength         = 500000
	kmerLength        = 100000
	regexLength       = 100000
	treeDepth         = 14
	treeRounds        = 8
	treeNodes         = 32767
	mandelSize        = 400
	mandelLimit       = 50
	nbodySteps        = 100000
	piDigits          = 500
	spectralN         = 100
)

func genDNA(out []byte, seed int64) int64 {
	for i := range out {
		seed = (seed*ia + ic) % im
		value := float64(seed) / float64(im)
		switch {
		case value < 0.25:
			out[i] = 97
		case value < 0.5:
			out[i] = 99
		case value < 0.75:
			out[i] = 103
		default:
			out[i] = 116
		}
	}
	return seed
}

func makeTree(left, right []int64, used *int, depth int) int64 {
	if depth == 0 {
		index := int64(*used)
		left[*used], right[*used] = -1, -1
		*used++
		return index
	}
	l := makeTree(left, right, used, depth-1)
	r := makeTree(left, right, used, depth-1)
	index := int64(*used)
	left[*used], right[*used] = l, r
	*used++
	return index
}

func checkTree(left, right []int64, index int64) int64 {
	if left[index] < 0 {
		return 1
	}
	return 1 + checkTree(left, right, left[index]) + checkTree(left, right, right[index])
}

func binaryTrees() int64 {
	left := make([]int64, treeNodes)
	right := make([]int64, treeNodes)
	var checksum int64
	for round := 0; round < treeRounds; round++ {
		used := 0
		root := makeTree(left, right, &used, treeDepth)
		checksum = (checksum*31 + checkTree(left, right, root)) % mod
	}
	return checksum
}

func fannkuch(n int) int64 {
	perm1 := make([]int, 16)
	perm := make([]int, 16)
	count := make([]int, 16)
	for i := 0; i < n; i++ {
		perm1[i] = i
	}
	var checksum, permCount int64
	r := n
	for {
		for r != 1 {
			count[r-1] = r
			r--
		}
		copy(perm, perm1[:n])
		var flips int64
		for perm[0] != 0 {
			k := perm[0]
			for i := 0; i < (k+1)/2; i++ {
				perm[i], perm[k-i] = perm[k-i], perm[i]
			}
			flips++
		}
		if permCount%2 == 0 {
			checksum += flips
		} else {
			checksum -= flips
		}
		permCount++
		for {
			if r == n {
				return checksum
			}
			first := perm1[0]
			for i := 0; i < r; i++ {
				perm1[i] = perm1[i+1]
			}
			perm1[r] = first
			count[r]--
			if count[r] > 0 {
				break
			}
			r++
		}
	}
}

func fasta() int64 {
	seed := int64(42)
	hash := int64(5381)
	for i := 0; i < dnaLength; i++ {
		seed = (seed*ia + ic) % im
		value := float64(seed) / float64(im)
		var b int64
		switch {
		case value < 0.25:
			b = 97
		case value < 0.5:
			b = 99
		case value < 0.75:
			b = 103
		default:
			b = 116
		}
		hash = (hash*33 + b) % mod
	}
	return hash
}

func baseIndex(b byte) int64 {
	switch b {
	case 97:
		return 0
	case 99:
		return 1
	case 103:
		return 2
	default:
		return 3
	}
}

func kNucleotide() int64 {
	dna := make([]byte, kmerLength)
	genDNA(dna, 42)
	two := make(map[int64]int64)
	four := make(map[int64]int64)
	for i := 0; i+1 < len(dna); i++ {
		two[baseIndex(dna[i])*4+baseIndex(dna[i+1])]++
	}
	for i := 0; i+3 < len(dna); i++ {
		key := ((baseIndex(dna[i])*4+baseIndex(dna[i+1]))*4+baseIndex(dna[i+2]))*4 + baseIndex(dna[i+3])
		four[key]++
	}
	var checksum int64
	for a := int64(0); a < 4; a++ {
		for b := int64(0); b < 4; b++ {
			checksum = (checksum*31 + two[a*4+b]) % mod
		}
	}
	for a := int64(0); a < 4; a++ {
		for b := int64(0); b < 4; b++ {
			for c := int64(0); c < 4; c++ {
				for d := int64(0); d < 4; d++ {
					checksum = (checksum*31 + four[((a*4+b)*4+c)*4+d]) % mod
				}
			}
		}
	}
	return checksum
}

func mandelbrot() int64 {
	var checksum int64
	for y := 0; y < mandelSize; y++ {
		ci := 2.0*float64(y)/mandelSize - 1.0
		var row int64
		for x := 0; x < mandelSize; x++ {
			cr := 2.0*float64(x)/mandelSize - 1.5
			zr, zi := 0.0, 0.0
			inside := true
			for i := 0; i < mandelLimit; i++ {
				zr2, zi2 := zr*zr, zi*zi
				if zr2+zi2 > 4.0 {
					inside = false
					break
				}
				zi = 2.0*zr*zi + ci
				zr = zr2 - zi2 + cr
			}
			if inside {
				row = (row*31 + 1) % mod
			} else {
				row = (row * 31) % mod
			}
		}
		checksum = (checksum*31 + row) % mod
	}
	return checksum
}

type body struct {
	x, y, z, vx, vy, vz, mass float64
}

const (
	pi        = 3.141592653589793
	solarMass = 4.0 * pi * pi
	days      = 365.24
)

func nbody() int64 {
	b := [5]body{
		{0, 0, 0, 0, 0, 0, solarMass},
		{4.84143144246472090e+00, -1.16032004402742839e+00, -1.03622044471123109e-01,
			1.66007664274403694e-03 * days, 7.69901118419740425e-03 * days,
			-6.90460016972063023e-05 * days, 9.54791938424326609e-04 * solarMass},
		{8.34336671824457987e+00, 4.12479856412430479e+00, -4.03523417114321381e-01,
			-2.76742510726862411e-03 * days, 4.99852801234917238e-03 * days,
			2.30417297573763929e-05 * days, 2.85885980666130812e-04 * solarMass},
		{1.28943695621391310e+01, -1.51111514016986312e+01, -2.23307578892655734e-01,
			2.96460137564761618e-03 * days, 2.37847173959480950e-03 * days,
			-2.96589568540237556e-05 * days, 4.36624404335156298e-05 * solarMass},
		{1.53796971148509165e+01, -2.59193146099879641e+01, 1.79258772950371181e-01,
			2.68067772490389322e-03 * days, 1.62824170038242295e-03 * days,
			-9.51592254519715870e-05 * days, 5.15138902046611451e-05 * solarMass},
	}
	var px, py, pz float64
	for i := range b {
		px += b[i].vx * b[i].mass
		py += b[i].vy * b[i].mass
		pz += b[i].vz * b[i].mass
	}
	b[0].vx, b[0].vy, b[0].vz = -px/b[0].mass, -py/b[0].mass, -pz/b[0].mass
	for step := 0; step < nbodySteps; step++ {
		for i := 0; i < 5; i++ {
			for j := i + 1; j < 5; j++ {
				dx := b[i].x - b[j].x
				dy := b[i].y - b[j].y
				dz := b[i].z - b[j].z
				d2 := dx*dx + dy*dy + dz*dz
				mag := 0.01 / (d2 * math.Sqrt(d2))
				bjMass := b[j].mass * mag
				b[i].vx -= dx * bjMass
				b[i].vy -= dy * bjMass
				b[i].vz -= dz * bjMass
				biMass := b[i].mass * mag
				b[j].vx += dx * biMass
				b[j].vy += dy * biMass
				b[j].vz += dz * biMass
			}
			b[i].x += 0.01 * b[i].vx
			b[i].y += 0.01 * b[i].vy
			b[i].z += 0.01 * b[i].vz
		}
	}
	var energy float64
	for i := 0; i < 5; i++ {
		energy += 0.5 * b[i].mass * (b[i].vx*b[i].vx + b[i].vy*b[i].vy + b[i].vz*b[i].vz)
		for j := i + 1; j < 5; j++ {
			dx := b[i].x - b[j].x
			dy := b[i].y - b[j].y
			dz := b[i].z - b[j].z
			energy -= b[i].mass * b[j].mass / math.Sqrt(dx*dx+dy*dy+dz*dz)
		}
	}
	return int64(energy * 1000000000.0)
}

func pidigits() int64 {
	a := make([]int64, piDigits+1)
	for i := range a {
		a[i] = 2
	}
	var out strings.Builder
	out.Grow(piDigits + 1)
	nines, predigit := 0, int64(0)
	for j := 1; j <= piDigits; j++ {
		q := int64(0)
		for i := piDigits; i >= 1; i-- {
			x := 10*a[i-1] + q*int64(i)
			den := int64(2*i - 1)
			a[i-1] = x % den
			q = x / den
		}
		a[0] = q % 10
		q /= 10
		if q == 9 {
			nines++
		} else if q == 10 {
			out.WriteByte(byte('0' + predigit + 1))
			out.WriteString(strings.Repeat("0", nines))
			predigit, nines = 0, 0
		} else {
			out.WriteByte(byte('0' + predigit))
			predigit = q
			out.WriteString(strings.Repeat("9", nines))
			nines = 0
		}
	}
	out.WriteByte(byte('0' + predigit))
	var hash int64 = 5381
	for _, b := range []byte(out.String()) {
		hash = (hash*33 + int64(b)) % mod
	}
	return hash
}

type regexToken struct {
	class   bool
	lit     byte
	members []byte
}
type regexBranch []regexToken
type regexPattern []regexBranch

func parseBranch(text string) regexBranch {
	var tokens regexBranch
	bytes := []byte(text)
	for i := 0; i < len(bytes); i++ {
		if bytes[i] == '[' {
			var members []byte
			i++
			for i < len(bytes) && bytes[i] != ']' {
				members = append(members, bytes[i])
				i++
			}
			tokens = append(tokens, regexToken{class: true, members: members})
		} else {
			tokens = append(tokens, regexToken{lit: bytes[i]})
		}
	}
	return tokens
}

func parsePattern(text string) regexPattern {
	parts := strings.Split(text, "|")
	out := make(regexPattern, len(parts))
	for i, part := range parts {
		out[i] = parseBranch(part)
	}
	return out
}

func matchBranch(b regexBranch, data []byte, start int) int {
	pos := start
	for _, t := range b {
		if pos >= len(data) {
			return 0
		}
		byteValue := data[pos]
		if !t.class {
			if t.lit != byteValue {
				return 0
			}
		} else {
			found := false
			for _, member := range t.members {
				if member == byteValue {
					found = true
					break
				}
			}
			if !found {
				return 0
			}
		}
		pos++
	}
	return pos - start
}

func matchAt(p regexPattern, data []byte, start int) int {
	for _, b := range p {
		if n := matchBranch(b, data, start); n > 0 {
			return n
		}
	}
	return 0
}

func regexRedux() int64 {
	data := make([]byte, regexLength)
	genDNA(data, 42)
	texts := []string{
		"agggtaaa|tttaccct", "[cgt]gggtaaa|tttaccc[acg]",
		"a[act]ggtaaa|tttacc[agt]t", "ag[act]gtaaa|tttac[agt]ct",
		"agg[act]taaa|ttta[agt]cct", "aggg[acg]aaa|ttt[cgt]ccct",
		"agggt[cgt]aa|tt[acg]accct", "agggta[cgt]a|t[acg]taccct",
		"agggtaa[cgt]|[acg]ttaccct",
	}
	patterns := make([]regexPattern, len(texts))
	for i, text := range texts {
		patterns[i] = parsePattern(text)
	}
	var checksum int64
	for _, p := range patterns {
		var count int64
		for pos := 0; pos < len(data); {
			if n := matchAt(p, data, pos); n > 0 {
				count++
				pos += n
			} else {
				pos++
			}
		}
		checksum = (checksum*31 + count) % mod
	}
	replaced := make([]byte, 0, len(data))
	for pos := 0; pos < len(data); {
		if n := matchAt(patterns[8], data, pos); n > 0 {
			replaced = append(replaced, '-')
			pos += n
		} else {
			replaced = append(replaced, data[pos])
			pos++
		}
	}
	var hash int64 = 5381
	for _, b := range replaced {
		hash = (hash*33 + int64(b)) % mod
	}
	return checksum*mod + hash
}

func reverseComplement() int64 {
	data := make([]byte, dnaLength)
	genDNA(data, 42)
	var hash int64 = 5381
	for i := len(data) - 1; i >= 0; i-- {
		b := data[i]
		var comp byte
		switch b {
		case 97:
			comp = 116
		case 99:
			comp = 103
		case 103:
			comp = 99
		default:
			comp = 97
		}
		hash = (hash*33 + int64(comp)) % mod
	}
	return hash
}

func evalA(i, j int) float64 {
	fi, fj := float64(i), float64(j)
	return 1.0 / ((fi+fj)*(fi+fj+1.0)/2.0 + fi + 1.0)
}

func spectralNorm() int64 {
	u := make([]float64, spectralN)
	v := make([]float64, spectralN)
	for i := range u {
		u[i] = 1.0
	}
	for iteration := 0; iteration < 10; iteration++ {
		for i := 0; i < spectralN; i++ {
			var total float64
			for j := 0; j < spectralN; j++ {
				total += evalA(i, j) * u[j]
			}
			v[i] = total
		}
		for i := 0; i < spectralN; i++ {
			var total float64
			for j := 0; j < spectralN; j++ {
				total += evalA(j, i) * v[j]
			}
			u[i] = total
		}
	}
	var vbv, vv float64
	for i := 0; i < spectralN; i++ {
		vbv += u[i] * v[i]
		vv += v[i] * v[i]
	}
	return int64(math.Sqrt(vbv/vv) * 1000000000.0)
}

func integerWork() int64 {
	var total int64
	for i := int64(0); i < nInt; i++ {
		total += (i*3 + 1) % 1000003
	}
	return total
}

func floatWork() int64 {
	x, i := 0.0, 0.0
	for i < nFloat {
		x += (i/1000000.0 + 1.0) * 0.999
		i++
	}
	return int64(x * 1000.0)
}

func memoryWork() int64 {
	xs := make([]int64, nMem)
	value := int64(3)
	for i := range xs {
		xs[i] = value
		value += 17
		if value >= 1000003 {
			value -= 1000003
		}
	}
	var total int64
	for _, x := range xs {
		total += x
	}
	return total
}

func siftDown(xs []int64, start, end int) {
	root := start
	for root*2+1 <= end {
		child := root*2 + 1
		if child+1 <= end && xs[child] < xs[child+1] {
			child++
		}
		if xs[root] < xs[child] {
			xs[root], xs[child] = xs[child], xs[root]
			root = child
		} else {
			return
		}
	}
}

func sortWork() int64 {
	xs := make([]int64, nSort)
	x := int64(1)
	for i := range xs {
		x = (x*1103515245 + 12345) % 2147483647
		xs[i] = x
	}
	start := len(xs) / 2
	for start > 0 {
		start--
		siftDown(xs, start, len(xs)-1)
	}
	end := len(xs) - 1
	for end > 0 {
		xs[0], xs[end] = xs[end], xs[0]
		end--
		if end > 0 {
			siftDown(xs, 0, end)
		}
	}
	var total int64
	for _, value := range xs {
		total = (total*31 + value) % mod
	}
	return total
}

func textWork() int64 {
	var hash int64 = 5381
	for round := 0; round < nText; round++ {
		for i := 0; i < len(pattern); i++ {
			hash = (hash*33 + int64(pattern[i])) % mod
		}
	}
	return hash
}

func mapWork() int64 {
	values := make(map[int64]int64, 16384)
	for i := int64(0); i < 10000; i++ {
		values[(i*7919)%100003] += i
	}
	var total int64
	for i := int64(0); i < 10000; i++ {
		total += values[(i*7919)%100003]
	}
	return total
}

func chunkSum(start, count int32) int32 {
	var total int32
	for i := int32(0); i < count; i++ {
		total += (start + i) % 97
	}
	return total
}

func parallelWork() int64 {
	quarter := nPar / 4
	var wg sync.WaitGroup
	results := make([]int32, 4)
	for i := 0; i < 4; i++ {
		wg.Add(1)
		go func(index int) {
			defer wg.Done()
			results[index] = chunkSum(quarter*int32(index), quarter)
		}(i)
	}
	wg.Wait()
	return int64(results[0] + results[1] + results[2] + results[3])
}

func ioRead() int64 {
	data, err := os.ReadFile(ioPath)
	if err != nil {
		return -1
	}
	var total int64
	for _, b := range data {
		total = (total*31 + int64(b)) % mod
	}
	return total
}

func dispatch(which string) int64 {
	switch which {
	case "binary_trees":
		return binaryTrees()
	case "fannkuch_redux":
		return fannkuch(8)
	case "fasta":
		return fasta()
	case "k_nucleotide":
		return kNucleotide()
	case "mandelbrot":
		return mandelbrot()
	case "nbody":
		return nbody()
	case "pidigits":
		return pidigits()
	case "regex_redux":
		return regexRedux()
	case "reverse_complement":
		return reverseComplement()
	case "spectral_norm":
		return spectralNorm()
	case "integer":
		return integerWork()
	case "float":
		return floatWork()
	case "memory":
		return memoryWork()
	case "sort":
		return sortWork()
	case "text":
		return textWork()
	case "map":
		return mapWork()
	case "concurrency":
		return parallelWork()
	case "io":
		return ioRead()
	}
	return 0
}

func main() {
	which := "startup"
	if len(os.Args) > 1 {
		which = os.Args[1]
	}
	start := time.Now()
	result := dispatch(which)
	elapsed := time.Since(start).Nanoseconds()
	fmt.Printf("RESULT %d %d\n", result, elapsed)
}
