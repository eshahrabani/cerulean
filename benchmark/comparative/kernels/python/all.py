import sys, time, math, os

MOD=1000000007
IM=139968; IA=3877; IC=29573

def now(): return time.perf_counter_ns()

def lcg_next(seed):
    return (seed*IA+IC)%IM

def gen_dna(n):
    seed=42; out=bytearray(n)
    for i in range(n):
        seed=lcg_next(seed)
        v=seed/IM
        out[i]=97 if v<0.25 else 99 if v<0.5 else 103 if v<0.75 else 116
    return out

def binary_trees():
    class Node:
        __slots__=('l','r')
        def __init__(self,l=None,r=None): self.l=l; self.r=r
    def make(d):
        if d==0: return Node()
        return Node(make(d-1),make(d-1))
    def check(n):
        if n.l is None: return 1
        return 1+check(n.l)+check(n.r)
    c=0
    for _ in range(8):
        c=(c*31+check(make(14)))%MOD
    return c

def fannkuch(n=8):
    perm1=list(range(n)); perm=[0]*n; count=[0]*n
    maxf=0; checksum=0; pc=0; r=n; first=0
    while True:
        while r!=1:
            count[r-1]=r; r-=1
        perm[:]=perm1
        flips=0
        while perm[0]!=0:
            k=perm[0]
            perm[:k+1]=reversed(perm[:k+1])
            flips+=1
        if flips>maxf: maxf=flips
        checksum += flips if pc%2==0 else -flips
        pc+=1
        while True:
            if r==n: return checksum
            first=perm1[0]
            perm1[:r]=perm1[1:r+1]
            perm1[r]=first
            count[r]-=1
            if count[r]>0: break
            r+=1

def fasta():
    seed=42; h=5381
    for _ in range(500000):
        seed=(seed*IA+IC)%IM
        v=seed/IM
        b=97 if v<0.25 else 99 if v<0.5 else 103 if v<0.75 else 116
        h=(h*33+b)%MOD
    return h

def k_nucleotide():
    dna=gen_dna(100000)
    two={}; four={}
    for i in range(len(dna)-1):
        k=bytes(dna[i:i+2]); two[k]=two.get(k,0)+1
    for i in range(len(dna)-3):
        k=bytes(dna[i:i+4]); four[k]=four.get(k,0)+1
    a=b'acgt'; c=0
    for x in a:
        for y in a:
            c=(c*31+two.get(bytes([x,y]),0))%MOD
    for x in a:
        for y in a:
            for z in a:
                for w in a:
                    c=(c*31+four.get(bytes([x,y,z,w]),0))%MOD
    return c

def mandelbrot():
    c=0; size=400; lim=50
    for y in range(size):
        ci=2.0*y/size-1.0; row=0
        for x in range(size):
            cr=2.0*x/size-1.5; zr=zi=0.0; inside=True
            for _ in range(lim):
                zr2=zr*zr; zi2=zi*zi
                if zr2+zi2>4.0: inside=False; break
                zi=2.0*zr*zi+ci; zr=zr2-zi2+cr
            row=(row*31+(1 if inside else 0))%MOD
        c=(c*31+row)%MOD
    return c

PI=3.141592653589793
SOLAR_MASS=4.0*PI*PI
DAYS=365.24
STEPS=100000

def make_bodies():
    return [
      [0.0,0.0,0.0,0.0,0.0,0.0,SOLAR_MASS],
      [4.84143144246472090e+00,-1.16032004402742839e+00,-1.03622044471123109e-01,1.66007664274403694e-03*DAYS,7.69901118419740425e-03*DAYS,-6.90460016972063023e-05*DAYS,9.54791938424326609e-04*SOLAR_MASS],
      [8.34336671824457987e+00,4.12479856412430479e+00,-4.03523417114321381e-01,-2.76742510726862411e-03*DAYS,4.99852801234917238e-03*DAYS,2.30417297573763929e-05*DAYS,2.85885980666130812e-04*SOLAR_MASS],
      [1.28943695621391310e+01,-1.51111514016986312e+01,-2.23307578892655734e-01,2.96460137564761618e-03*DAYS,2.37847173959480950e-03*DAYS,-2.96589568540237556e-05*DAYS,4.36624404335156298e-05*SOLAR_MASS],
      [1.53796971148509165e+01,-2.59193146099879641e+01,1.79258772950371181e-01,2.68067772490389322e-03*DAYS,1.62824170038242295e-03*DAYS,-9.51592254519715870e-05*DAYS,5.15138902046611451e-05*SOLAR_MASS],
    ]

def nbody():
    b=make_bodies()
    px=py=pz=0.0
    for x in b:
        px+=x[3]*x[6]; py+=x[4]*x[6]; pz+=x[5]*x[6]
    m=b[0][6]; b[0][3]=-px/m; b[0][4]=-py/m; b[0][5]=-pz/m
    for _ in range(STEPS):
        n=len(b)
        for i in range(n):
            bi=b[i]
            for j in range(i+1,n):
                bj=b[j]
                dx=bi[0]-bj[0]; dy=bi[1]-bj[1]; dz=bi[2]-bj[2]
                d2=dx*dx+dy*dy+dz*dz
                dist=math.sqrt(d2); mag=0.01/(d2*dist)
                bjm=bj[6]*mag
                bi[3]-=dx*bjm; bi[4]-=dy*bjm; bi[5]-=dz*bjm
                bim=bi[6]*mag
                bj[3]+=dx*bim; bj[4]+=dy*bim; bj[5]+=dz*bim
            bi[0]+=0.01*bi[3]; bi[1]+=0.01*bi[4]; bi[2]+=0.01*bi[5]
    e=0.0; n=len(b)
    for i in range(n):
        bi=b[i]
        e+=0.5*bi[6]*(bi[3]*bi[3]+bi[4]*bi[4]+bi[5]*bi[5])
        for j in range(i+1,n):
            bj=b[j]; dx=bi[0]-bj[0]; dy=bi[1]-bj[1]; dz=bi[2]-bj[2]
            e-=bi[6]*bj[6]/math.sqrt(dx*dx+dy*dy+dz*dz)
    return int(e*1000000000.0)

def pidigits(digits=500):
    a=[2]*(digits+1); out=[]; nines=0; predigit=0
    for j in range(1,digits+1):
        q=0
        for i in range(digits,0,-1):
            x=10*a[i-1]+q*i; den=2*i-1
            a[i-1]=x%den; q=x//den
        a[0]=q%10; q=q//10
        if q==9: nines+=1
        elif q==10:
            out.append(str(predigit+1)); out.extend('0'*nines); predigit=0; nines=0
        else:
            out.append(str(predigit)); predigit=q; out.extend('9'*nines); nines=0
    out.append(str(predigit))
    h=5381
    for ch in ''.join(out).encode():
        h=(h*33+ch)%MOD
    return h

def parse_branch(s):
    toks=[]; i=0
    while i<len(s):
        ch=s[i]
        if ch=='[':
            mem=[]; i+=1
            while i<len(s) and s[i]!=']':
                mem.append(s[i]); i+=1
            toks.append(('class',''.join(mem)))
        else: toks.append(('lit',ch))
        i+=1
    return toks

def match_branch(branch,data,start):
    pos=start
    for kind,val in branch:
        if pos>=len(data): return 0
        b=data[pos]
        if kind=='lit':
            if ord(val)!=b: return 0
        else:
            if b not in val.encode(): return 0
        pos+=1
    return pos-start

def match_at(patterns,data,start):
    for br in patterns:
        n=match_branch(br,data,start)
        if n>0: return n
    return 0

def regex_redux():
    data=gen_dna(100000)
    pats=["agggtaaa|tttaccct","[cgt]gggtaaa|tttaccc[acg]","a[act]ggtaaa|tttacc[agt]t","ag[act]gtaaa|tttac[agt]ct","agg[act]taaa|ttta[agt]cct","aggg[acg]aaa|ttt[cgt]ccct","agggt[cgt]aa|tt[acg]accct","agggta[cgt]a|t[acg]taccct","agggtaa[cgt]|[acg]ttaccct"]
    patterns=[[parse_branch(p) for p in pat.split('|')] for pat in pats]
    c=0
    for pat in patterns:
        count=0; pos=0
        while pos<len(data):
            n=match_at(pat,data,pos)
            if n>0: count+=1; pos+=n
            else: pos+=1
        c=(c*31+count)%MOD
    out=bytearray(); pos=0; last=patterns[8]
    while pos<len(data):
        n=match_at(last,data,pos)
        if n>0: out.append(45); pos+=n
        else: out.append(data[pos]); pos+=1
    h=5381
    for b in out: h=(h*33+b)%MOD
    return c*MOD+h

def reverse_complement():
    data=gen_dna(500000)
    comp={97:116,99:103,103:99,116:97}
    h=5381
    for b in reversed(data):
        h=(h*33+comp.get(b,b))%MOD
    return h

def spectral_norm():
    N=100
    def a(i,j):
        fi=float(i); fj=float(j)
        return 1.0/(((fi+fj)*(fi+fj+1.0)/2.0)+fi+1.0)
    u=[1.0]*N; v=[0.0]*N
    for _ in range(10):
        for i in range(N):
            t=0.0
            for j in range(N): t+=a(i,j)*u[j]
            v[i]=t
        for i in range(N):
            t=0.0
            for j in range(N): t+=a(j,i)*v[j]
            u[i]=t
    vbv=sum(u[i]*v[i] for i in range(N)); vv=sum(v[i]*v[i] for i in range(N))
    return int(math.sqrt(vbv/vv)*1000000000.0)

N_INT=2000000; N_FLOAT=1000000.0; N_MEM=100000; N_SORT=20000; N_TEXT=1024; N_PAR=400000
PATTERN=b'0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef'

def integer_work():
    t=0
    for i in range(N_INT): t += (i*3+1)%1000003
    return t

def float_work():
    x=0.0; i=0.0
    while i<N_FLOAT:
        x=x+(i/1000000.0+1.0)*0.999; i+=1.0
    return int(x*1000.0)

def memory_work():
    xs=[0]*N_MEM; value=3
    for i in range(N_MEM):
        xs[i]=value; value+=17
        if value>=1000003: value-=1000003
    return sum(xs)

def sort_work():
    xs=[0]*N_SORT; x=1
    for i in range(N_SORT):
        x=(x*1103515245+12345)%2147483647; xs[i]=x
    def sift(start,end):
        root=start
        while root*2+1<=end:
            child=root*2+1
            if child+1<=end and xs[child]<xs[child+1]: child+=1
            if xs[root]<xs[child]: xs[root],xs[child]=xs[child],xs[root]; root=child
            else: return
    start=N_SORT//2
    while start>0:
        start-=1; sift(start,N_SORT-1)
    end=N_SORT-1
    while end>0:
        xs[0],xs[end]=xs[end],xs[0]; end-=1
        if end>0: sift(0,end)
    t=0
    for v in xs: t=(t*31+v)%MOD
    return t

def text_work():
    h=5381
    for _ in range(N_TEXT):
        for b in PATTERN: h=(h*33+b)%MOD
    return h

def map_work():
    m={}
    for i in range(10000):
        k=(i*7919)%100003; m[k]=m.get(k,0)+i
    t=0
    for i in range(10000):
        k=(i*7919)%100003; t+=m.get(k,0)
    return t

def chunk_sum(start, count):
    total = 0
    for i in range(count):
        total += (start + i) % 97
    return total

def concurrency_work():
    from concurrent.futures import ProcessPoolExecutor
    quarter = N_PAR // 4
    with ProcessPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(chunk_sum, quarter * i, quarter) for i in range(4)]
        return sum(future.result() for future in futures)

def io_work(path):
    data=open(path,'rb').read(); h=0
    for b in data: h=(h*31+b)%MOD
    return h

DOMAINS={
 'binary_trees':binary_trees,'fannkuch_redux':fannkuch,'fasta':fasta,'k_nucleotide':k_nucleotide,
 'mandelbrot':mandelbrot,'nbody':nbody,'pidigits':pidigits,'regex_redux':regex_redux,
 'reverse_complement':reverse_complement,'spectral_norm':spectral_norm,
 'integer':integer_work,'float':float_work,'memory':memory_work,'sort':sort_work,'text':text_work,'map':map_work,'concurrency':concurrency_work,'io':io_work,
}
if __name__=='__main__':
    d=sys.argv[1] if len(sys.argv)>1 else 'startup'
    s=now()
    if d=='startup': v=0
    elif d=='io': v=io_work('build/comparative/io.txt')
    else: v=DOMAINS[d]()
    e=now()-s
    print(f'RESULT {v} {e}')
