#!/usr/bin/env Rscript
# Comparative benchmark kernels: R baseline.

MOD <- 1000000007
N_INT <- 2000000
N_FLOAT <- 1000000
N_MEM <- 100000
N_SORT <- 20000
N_TEXT <- 1024
N_PAR <- 400000
IO_PATH <- "build/comparative/io.txt"
PATTERN <- "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
IM <- 139968
IA <- 3877
IC <- 29573
DNA_LENGTH <- 500000
KMER_LENGTH <- 100000
REGEX_LENGTH <- 100000
TREE_DEPTH <- 14
TREE_ROUNDS <- 8
TREE_NODES <- 32767
MANDEL_SIZE <- 400
MANDEL_LIMIT <- 50
NBODY_STEPS <- 100000
PI_DIGITS <- 500
SPECTRAL_N <- 100

now_ns <- function() as.numeric(Sys.time()) * 1e9

gen_dna <- function(n, seed) {
    out <- integer(n)
    for (i in seq_len(n)) {
        seed <- (seed * IA + IC) %% IM
        value <- seed / IM
        out[i] <- if (value < 0.25) 97 else if (value < 0.5) 99 else if (value < 0.75) 103 else 116
    }
    out
}

tree_left <- integer(TREE_NODES)
tree_right <- integer(TREE_NODES)
tree_used <- 0
make_tree <- function(depth) {
    if (depth == 0) {
        index <- tree_used
        tree_used <<- tree_used + 1
        tree_left[index + 1] <<- -1
        tree_right[index + 1] <<- -1
        return(index)
    }
    l <- make_tree(depth - 1)
    r <- make_tree(depth - 1)
    index <- tree_used
    tree_used <<- tree_used + 1
    tree_left[index + 1] <<- l
    tree_right[index + 1] <<- r
    index
}
check_tree <- function(index) {
    if (tree_left[index + 1] < 0) return(1)
    1 + check_tree(tree_left[index + 1]) + check_tree(tree_right[index + 1])
}
binary_trees <- function() {
    checksum <- 0
    for (round in seq_len(TREE_ROUNDS)) {
        tree_used <<- 0
        checksum <- (checksum * 31 + check_tree(make_tree(TREE_DEPTH))) %% MOD
    }
    checksum
}

fannkuch <- function(n) {
    perm1 <- 0:(n - 1)
    perm <- integer(n)
    count <- integer(n)
    checksum <- 0
    perm_count <- 0
    r <- n
    repeat {
        while (r != 1) { count[r] <- r; r <- r - 1 }
        perm <- perm1
        flips <- 0
        while (perm[1] != 0) {
            k <- perm[1] + 1
            if (k > 1) perm[1:k] <- rev(perm[1:k])
            flips <- flips + 1
        }
        checksum <- checksum + if (perm_count %% 2 == 0) flips else -flips
        perm_count <- perm_count + 1
        repeat {
            if (r == n) return(checksum)
            first <- perm1[1]
            if (r > 0) perm1[1:r] <- perm1[2:(r + 1)]
            perm1[r + 1] <- first
            count[r + 1] <- count[r + 1] - 1
            if (count[r + 1] > 0) break
            r <- r + 1
        }
    }
}

fasta <- function() {
    seed <- 42
    hash <- 5381
    for (i in seq_len(DNA_LENGTH)) {
        seed <- (seed * IA + IC) %% IM
        value <- seed / IM
        b <- if (value < 0.25) 97 else if (value < 0.5) 99 else if (value < 0.75) 103 else 116
        hash <- (hash * 33 + b) %% MOD
    }
    hash
}

k_nucleotide <- function() {
    dna <- gen_dna(KMER_LENGTH, 42)
    idx <- match(dna, c(97, 99, 103, 116)) - 1
    n <- length(idx)
    key2 <- idx[1:(n - 1)] * 4 + idx[2:n]
    key4 <- ((idx[1:(n - 3)] * 4 + idx[2:(n - 2)]) * 4 + idx[3:(n - 1)]) * 4 + idx[4:n]
    two <- tabulate(key2 + 1, nbins = 16)
    four <- tabulate(key4 + 1, nbins = 256)
    checksum <- 0
    for (a in 0:3) for (b in 0:3) checksum <- (checksum * 31 + two[a * 4 + b + 1]) %% MOD
    for (a in 0:3) for (b in 0:3) for (c in 0:3) for (d in 0:3) {
        checksum <- (checksum * 31 + four[((a * 4 + b) * 4 + c) * 4 + d + 1]) %% MOD
    }
    checksum
}

mandelbrot <- function() {
    checksum <- 0
    xs <- 0:(MANDEL_SIZE - 1)
    for (y in 0:(MANDEL_SIZE - 1)) {
        ci <- 2.0 * y / MANDEL_SIZE - 1.0
        cr <- 2.0 * xs / MANDEL_SIZE - 1.5
        zr <- numeric(MANDEL_SIZE)
        zi <- numeric(MANDEL_SIZE)
        inside <- rep(TRUE, MANDEL_SIZE)
        for (iter in seq_len(MANDEL_LIMIT)) {
            zr2 <- zr * zr
            zi2 <- zi * zi
            escaped <- inside & (zr2 + zi2 > 4.0)
            inside[escaped] <- FALSE
            active <- inside
            zi[active] <- 2.0 * zr[active] * zi[active] + ci
            zr[active] <- zr2[active] - zi2[active] + cr[active]
        }
        row <- 0
        for (x in seq_len(MANDEL_SIZE)) row <- (row * 31 + if (inside[x]) 1 else 0) %% MOD
        checksum <- (checksum * 31 + row) %% MOD
    }
    checksum
}

nbody <- function() {
    pi <- 3.141592653589793
    solar <- 4.0 * pi * pi
    days <- 365.24
    b <- list(
        c(0, 0, 0, 0, 0, 0, solar),
        c(4.84143144246472090e+00, -1.16032004402742839e+00, -1.03622044471123109e-01,
          1.66007664274403694e-03 * days, 7.69901118419740425e-03 * days,
          -6.90460016972063023e-05 * days, 9.54791938424326609e-04 * solar),
        c(8.34336671824457987e+00, 4.12479856412430479e+00, -4.03523417114321381e-01,
          -2.76742510726862411e-03 * days, 4.99852801234917238e-03 * days,
          2.30417297573763929e-05 * days, 2.85885980666130812e-04 * solar),
        c(1.28943695621391310e+01, -1.51111514016986312e+01, -2.23307578892655734e-01,
          2.96460137564761618e-03 * days, 2.37847173959480950e-03 * days,
          -2.96589568540237556e-05 * days, 4.36624404335156298e-05 * solar),
        c(1.53796971148509165e+01, -2.59193146099879641e+01, 1.79258772950371181e-01,
          2.68067772490389322e-03 * days, 1.62824170038242295e-03 * days,
          -9.51592254519715870e-05 * days, 5.15138902046611451e-05 * solar)
    )
    px <- py <- pz <- 0
    for (body in b) {
        px <- px + body[4] * body[7]
        py <- py + body[5] * body[7]
        pz <- pz + body[6] * body[7]
    }
    b[[1]][4] <- -px / b[[1]][7]
    b[[1]][5] <- -py / b[[1]][7]
    b[[1]][6] <- -pz / b[[1]][7]
    for (step in seq_len(NBODY_STEPS)) {
        for (i in 1:5) {
            if (i < 5) for (j in (i + 1):5) {
                if (j <= 5) {
                    dx <- b[[i]][1] - b[[j]][1]
                    dy <- b[[i]][2] - b[[j]][2]
                    dz <- b[[i]][3] - b[[j]][3]
                    d2 <- dx * dx + dy * dy + dz * dz
                    mag <- 0.01 / (d2 * sqrt(d2))
                    bj <- b[[j]][7] * mag
                    b[[i]][4] <- b[[i]][4] - dx * bj
                    b[[i]][5] <- b[[i]][5] - dy * bj
                    b[[i]][6] <- b[[i]][6] - dz * bj
                    bi <- b[[i]][7] * mag
                    b[[j]][4] <- b[[j]][4] + dx * bi
                    b[[j]][5] <- b[[j]][5] + dy * bi
                    b[[j]][6] <- b[[j]][6] + dz * bi
                }
            }
            b[[i]][1] <- b[[i]][1] + 0.01 * b[[i]][4]
            b[[i]][2] <- b[[i]][2] + 0.01 * b[[i]][5]
            b[[i]][3] <- b[[i]][3] + 0.01 * b[[i]][6]
        }
    }
    energy <- 0
    for (i in 1:5) {
        energy <- energy + 0.5 * b[[i]][7] * (b[[i]][4]^2 + b[[i]][5]^2 + b[[i]][6]^2)
        if (i < 5) for (j in (i + 1):5) {
            if (j <= 5) {
                dx <- b[[i]][1] - b[[j]][1]
                dy <- b[[i]][2] - b[[j]][2]
                dz <- b[[i]][3] - b[[j]][3]
                energy <- energy - b[[i]][7] * b[[j]][7] / sqrt(dx * dx + dy * dy + dz * dz)
            }
        }
    }
    as.integer(energy * 1e9)
}

pidigits <- function() {
    a <- rep(2, PI_DIGITS + 1)
    out <- character(PI_DIGITS + 1)
    out_len <- 0
    nines <- 0
    predigit <- 0
    for (j in seq_len(PI_DIGITS)) {
        q <- 0
        for (i in PI_DIGITS:1) {
            x <- 10 * a[i] + q * i
            den <- 2 * i - 1
            a[i] <- x %% den
            q <- x %/% den
        }
        a[1] <- q %% 10
        q <- q %/% 10
        if (q == 9) {
            nines <- nines + 1
        } else if (q == 10) {
            out_len <- out_len + 1
            out[out_len] <- as.character(predigit + 1)
            if (nines > 0) { out[(out_len + 1):(out_len + nines)] <- "0"; out_len <- out_len + nines }
            predigit <- 0
            nines <- 0
        } else {
            out_len <- out_len + 1
            out[out_len] <- as.character(predigit)
            predigit <- q
            if (nines > 0) { out[(out_len + 1):(out_len + nines)] <- "9"; out_len <- out_len + nines }
            nines <- 0
        }
    }
    out_len <- out_len + 1
    out[out_len] <- as.character(predigit)
    digits <- paste(out[1:out_len], collapse = "")
    hash <- 5381
    for (b in utf8ToInt(digits)) hash <- (hash * 33 + b) %% MOD
    hash
}

regex_redux <- function() {
    dna <- rawToChar(as.raw(gen_dna(REGEX_LENGTH, 42)))
    texts <- c(
        "agggtaaa|tttaccct", "[cgt]gggtaaa|tttaccc[acg]",
        "a[act]ggtaaa|tttacc[agt]t", "ag[act]gtaaa|tttac[agt]ct",
        "agg[act]taaa|ttta[agt]cct", "aggg[acg]aaa|ttt[cgt]ccct",
        "agggt[cgt]aa|tt[acg]accct", "agggta[cgt]a|t[acg]taccct",
        "agggtaa[cgt]|[acg]ttaccct"
    )
    checksum <- 0
    for (p in texts) {
        matches <- gregexpr(p, dna, perl = TRUE)[[1]]
        count <- if (matches[1] == -1) 0 else length(matches)
        checksum <- (checksum * 31 + count) %% MOD
    }
    replaced <- gsub(texts[9], "-", dna, perl = TRUE)
    hash <- 5381
    for (b in utf8ToInt(replaced)) hash <- (hash * 33 + b) %% MOD
    mul_add_decimal(checksum, MOD, hash)
}

# Exact decimal a*b+c for a,b,c < 1e9, because R doubles lose precision above 2^53.
mul_add_decimal <- function(a, b, c) {
    base <- 10000000
    limbs <- c(a %% base, (a %/% base) %% base, a %/% (base * base))
    blimbs <- c(b %% base, b %/% base)
    out <- integer(6)
    for (i in 1:3) for (j in 1:2) out[i + j - 1] <- out[i + j - 1] + limbs[i] * blimbs[j]
    carry <- c
    for (i in 1:6) {
        out[i] <- out[i] + carry
        carry <- out[i] %/% base
        out[i] <- out[i] %% base
    }
    while (carry > 0) {
        out <- c(out, carry %% base)
        carry <- carry %/% base
    }
    first <- length(out)
    while (first > 1 && out[first] == 0) first <- first - 1
    text <- as.character(out[first])
    if (first > 1) for (i in (first - 1):1) text <- paste0(text, sprintf("%07d", out[i]))
    text
}

reverse_complement <- function() {
    dna <- rawToChar(as.raw(gen_dna(DNA_LENGTH, 42)))
    comp <- chartr("acgt", "tgca", dna)
    reversed <- intToUtf8(rev(utf8ToInt(comp)))
    hash <- 5381
    for (b in utf8ToInt(reversed)) hash <- (hash * 33 + b) %% MOD
    hash
}

spectral_norm <- function() {
    eval_a <- function(i, j) {
        fi <- i - 1
        fj <- j - 1
        1.0 / ((fi + fj) * (fi + fj + 1.0) / 2.0 + fi + 1.0)
    }
    u <- rep(1.0, SPECTRAL_N)
    v <- numeric(SPECTRAL_N)
    for (iteration in seq_len(10)) {
        for (i in seq_len(SPECTRAL_N)) {
            total <- 0
            for (j in seq_len(SPECTRAL_N)) total <- total + eval_a(i, j) * u[j]
            v[i] <- total
        }
        for (i in seq_len(SPECTRAL_N)) {
            total <- 0
            for (j in seq_len(SPECTRAL_N)) total <- total + eval_a(j, i) * v[j]
            u[i] <- total
        }
    }
    vbv <- 0
    vv <- 0
    for (i in seq_len(SPECTRAL_N)) {
        vbv <- vbv + u[i] * v[i]
        vv <- vv + v[i] * v[i]
    }
    as.integer(sqrt(vbv / vv) * 1e9)
}

integer_work <- function() {
    sum(((0:(N_INT - 1)) * 3 + 1) %% 1000003)
}
float_work <- function() {
    x <- 0
    i <- 0
    while (i < N_FLOAT) {
        x <- x + (i / 1e6 + 1.0) * 0.999
        i <- i + 1.0
    }
    as.integer(x * 1000.0)
}
memory_work <- function() {
    xs <- integer(N_MEM)
    value <- 3
    for (i in seq_len(N_MEM)) {
        xs[i] <- value
        value <- value + 17
        if (value >= 1000003) value <- value - 1000003
    }
    sum(xs)
}
mulmod <- function(a, b, m) {
    result <- 0
    a <- a %% m
    while (b > 0) {
        if (b %% 2 == 1) result <- (result + a) %% m
        a <- (a * 2) %% m
        b <- b %/% 2
    }
    result
}
sort_work <- function() {
    xs <- numeric(N_SORT)
    x <- 1
    for (i in seq_len(N_SORT)) {
        x <- (mulmod(x, 1103515245, 2147483647) + 12345) %% 2147483647
        xs[i] <- x
    }
    xs <- sort(xs)
    total <- 0
    for (value in xs) total <- (total * 31 + value) %% MOD
    total
}
text_work <- function() {
    hash <- 5381
    for (round in seq_len(N_TEXT)) {
        for (b in utf8ToInt(PATTERN)) hash <- (hash * 33 + b) %% MOD
    }
    hash
}
map_work <- function() {
    values <- new.env(hash = TRUE, parent = emptyenv())
    for (i in 0:9999) {
        key <- as.character((i * 7919) %% 100003)
        previous <- if (exists(key, envir = values, inherits = FALSE)) get(key, envir = values) else 0
        assign(key, previous + i, envir = values)
    }
    total <- 0
    for (i in 0:9999) {
        key <- as.character((i * 7919) %% 100003)
        if (exists(key, envir = values, inherits = FALSE)) total <- total + get(key, envir = values)
    }
    total
}
chunk_sum <- function(start, count) {
    total <- 0
    for (i in 0:(count - 1)) total <- total + (start + i) %% 97
    total
}
parallel_work <- function() {
    quarter <- N_PAR %/% 4
    values <- parallel::mclapply(0:3, function(i) chunk_sum(quarter * i, quarter), mc.cores = 4)
    sum(unlist(values))
}
io_read <- function() {
    data <- readBin(IO_PATH, "raw", n = file.info(IO_PATH)$size)
    total <- 0
    for (b in as.integer(data)) total <- (total * 31 + b) %% MOD
    total
}

dispatch <- function(which) {
    switch(which,
        binary_trees = binary_trees(),
        fannkuch_redux = fannkuch(8),
        fasta = fasta(),
        k_nucleotide = k_nucleotide(),
        mandelbrot = mandelbrot(),
        nbody = nbody(),
        pidigits = pidigits(),
        regex_redux = regex_redux(),
        reverse_complement = reverse_complement(),
        spectral_norm = spectral_norm(),
        integer = integer_work(),
        float = float_work(),
        memory = memory_work(),
        sort = sort_work(),
        text = text_work(),
        map = map_work(),
        concurrency = parallel_work(),
        io = io_read(),
        0
    )
}

args <- commandArgs(trailingOnly = TRUE)
which <- if (length(args) > 0) args[1] else "startup"
start <- now_ns()
result <- dispatch(which)
elapsed <- now_ns() - start
if (is.character(result)) {
    cat(paste("RESULT", result, sprintf("%.0f", elapsed)), "\n", sep="")
} else {
    cat(paste("RESULT", sprintf("%.0f", result), sprintf("%.0f", elapsed)), "\n", sep="")
}
