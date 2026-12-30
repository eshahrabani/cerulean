import Formal.Basic

namespace Cerulean

/-- A binary floating-point format. `emax` is the maximum unbiased exponent and the
IEEE bias; `emin = 1 - emax`; precision `prec` includes the implicit leading bit. -/
structure FloatFormat where
  prec : Nat
  emax : Int
  width : Nat
  deriving DecidableEq, Repr

/-- IEEE-754 binary32. -/
def f32Fmt : FloatFormat := ⟨24, 127, 32⟩

/-- IEEE-754 binary64. -/
def f64Fmt : FloatFormat := ⟨53, 1023, 64⟩

def FloatFormat.emin (f : FloatFormat) : Int := 1 - f.emax

def FloatFormat.minSubExp (f : FloatFormat) : Int :=
  f.emin - ((f.prec : Int) - 1)

def FloatFormat.maxNormExp (f : FloatFormat) : Int :=
  f.emax - ((f.prec : Int) - 1)

def FloatFormat.expBits (f : FloatFormat) : Nat := f.width - f.prec

/-- Exact power of two as a rational. -/
def pow2 (e : Int) : Rat := (2 : Rat) ^ e

/-- Decoded IEEE-754 binary value; canonical finite form and signed zero/infinity.
NaN payload bits are deliberately not represented. -/
inductive FVal where
  | zero (neg : Bool)
  | finite (neg : Bool) (mant : Nat) (exp : Int)
  | inf (neg : Bool)
  deriving DecidableEq, Repr

def FVal.neg? : FVal → Bool
  | .zero n => n
  | .finite n _ _ => n
  | .inf n => n

/-- Exact rational value of a finite `FVal`. -/
def FVal.toRat : FVal → Rat
  | .zero _ => 0
  | .finite neg m e => (if neg then -(m : Rat) else (m : Rat)) * pow2 e
  | .inf _ => 0

def FVal.isFinite : FVal → Bool
  | .inf _ => false
  | _ => true

/-- Canonical representability predicate for a format. Finite values are
`m * 2^e` with `e` the canonical exponent: `e = minSubExp` covers subnormals and
the minimum normal binade; `e > minSubExp` requires a normalized significand. -/
def FVal.Representable (f : FloatFormat) : FVal → Prop
  | .zero _ => True
  | .inf _ => True
  | .finite _ m e =>
      1 ≤ m ∧ m < 2 ^ f.prec ∧
      f.minSubExp ≤ e ∧ e ≤ f.maxNormExp ∧
      (e = f.minSubExp ∨ 2 ^ (f.prec - 1) ≤ m)

def FVal.FiniteRepresentable (f : FloatFormat) (v : FVal) : Prop :=
  v.Representable f ∧ v.isFinite = true

/-- Parity of the least significant significand bit (zero is even). -/
def FVal.lsbOdd : FVal → Bool
  | .zero _ => false
  | .finite _ m _ => m % 2 == 1
  | .inf _ => false

/-- Bit encoding of a finite or infinite value. -/
def FVal.toBits (f : FloatFormat) : FVal → Nat
  | .zero neg => if neg then 2 ^ (f.width - 1) else 0
  | .inf neg =>
      let sign := if neg then 2 ^ (f.width - 1) else 0
      let expAll := 2 ^ f.expBits - 1
      sign + expAll * 2 ^ (f.prec - 1)
  | .finite neg m e =>
      let sign := if neg then 2 ^ (f.width - 1) else 0
      if m < 2 ^ (f.prec - 1) then
        sign + m
      else
        let expField := (e + ((f.prec : Int) - 1) + f.emax).toNat
        let frac := m - 2 ^ (f.prec - 1)
        sign + expField * 2 ^ (f.prec - 1) + frac

/-- Bit decoding; NaN bit patterns decode to `none`. -/
def FVal.fromBits (f : FloatFormat) (bits : Nat) : Option FVal :=
  if bits ≥ 2 ^ f.width then none
  else
    let sign := bits / 2 ^ (f.width - 1) == 1
    let rest := bits % 2 ^ (f.width - 1)
    let expField := rest / 2 ^ (f.prec - 1)
    let frac := rest % 2 ^ (f.prec - 1)
    let expAll := 2 ^ f.expBits - 1
    if expField = expAll then
      if frac = 0 then some (.inf sign) else none
    else if expField = 0 then
      if frac = 0 then some (.zero sign)
      else some (.finite sign frac f.minSubExp)
    else
      let e := (expField : Int) - f.emax - ((f.prec : Int) - 1)
      some (.finite sign (2 ^ (f.prec - 1) + frac) e)

def halfRat : Rat := (1 : Rat) / 2

/-- Round a rational to the nearest integer, ties to even. -/
def roundEvenInt (r : Rat) : Int :=
  let fl := r.floor
  let frac := r - (fl : Rat)
  if frac < halfRat then fl
  else if halfRat < frac then fl + 1
  else if fl % 2 = 0 then fl else fl + 1

/-- Candidate exponent from numerator/denominator bit lengths. -/
def floorLog2Cand (x : Rat) : Int :=
  (x.num.natAbs.log2 : Int) - (x.den.log2 : Int)

/-- Floor of log2 of a positive rational. -/
def floorLog2 (x : Rat) : Int :=
  let c := floorLog2Cand x
  if pow2 c ≤ x then c else c - 1

/-- Unsigned magnitude shape produced by rounding. -/
inductive MagVal where
  | zero
  | finite (mant : Nat) (exp : Int)
  | inf
  deriving DecidableEq, Repr

def MagVal.toFVal (neg : Bool) : MagVal → FVal
  | .zero => .zero neg
  | .finite m e => .finite neg m e
  | .inf => .inf neg

/-- Round a positive rational magnitude into an unsigned shape. -/
def roundMagnitudeShape (f : FloatFormat) (x : Rat) : MagVal :=
  let k := floorLog2 x
  if k < f.emin then
    let q := pow2 f.minSubExp
    let m := roundEvenInt (x / q)
    if m = 0 then
      .zero
    else
      .finite m.toNat f.minSubExp
  else if k > f.emax then
    .inf
  else
    let q := pow2 (k - ((f.prec : Int) - 1))
    let m := roundEvenInt (x / q)
    if m = (2 ^ f.prec : Nat) then
      if k = f.emax then .inf
      else .finite (2 ^ (f.prec - 1)) (k + 1 - ((f.prec : Int) - 1))
    else
      .finite m.toNat (k - ((f.prec : Int) - 1))

/-- Round a positive rational magnitude into the format, tagging the sign with `neg`. -/
def roundMagnitude (f : FloatFormat) (x : Rat) (neg : Bool) : FVal :=
  (roundMagnitudeShape f x).toFVal neg

/-- Default round-to-nearest-ties-to-even of an exact rational, with explicit sign
for an exact zero. -/
def roundVal (f : FloatFormat) (x : Rat) (zeroNeg : Bool) : FVal :=
  if x = 0 then
    .zero zeroNeg
  else if 0 < x then
    roundMagnitude f x false
  else
    roundMagnitude f (-x) true

/-- Positive overflow threshold: magnitude at or above which round-to-nearest
overflows to infinity. -/
def overflowThreshold (f : FloatFormat) : Rat :=
  pow2 (f.emax + 1) - pow2 (f.emax - (f.prec : Int))

def ratAbs (x : Rat) : Rat := if x < 0 then -x else x

def ratDist (x y : Rat) : Rat := ratAbs (x - y)

/-- Sign of a result must match the sign of the exact value. -/
def FVal.SignMatches (v : FVal) (neg : Bool) : Prop :=
  v.neg? = neg

/-- Correct rounding specification for a format. -/
def CorrectlyRounded (f : FloatFormat) (x : Rat) (zeroNeg : Bool) (r : FVal) : Prop :=
  if x = 0 then
    r = .zero zeroNeg
  else
    let neg := decide (x < 0)
    if overflowThreshold f ≤ ratAbs x then
      r = .inf neg
    else
      r.FiniteRepresentable f ∧
      r.SignMatches neg ∧
      (∀ s : FVal, s.FiniteRepresentable f →
        ratDist x r.toRat ≤ ratDist x s.toRat) ∧
      (∀ s : FVal, s.FiniteRepresentable f →
        ratDist x r.toRat = ratDist x s.toRat → s ≠ r → r.lsbOdd = false)

/-- Exact rational result of a default binary floating-point operation. -/
inductive FloatOp where
  | add
  | sub
  | mul
  | div
  deriving DecidableEq, Repr

def FloatOp.exact : FloatOp → Rat → Rat → Rat
  | .add, a, b => a + b
  | .sub, a, b => a - b
  | .mul, a, b => a * b
  | .div, a, b => a / b

/-- Default-operation result for finite inputs. Exact-zero result signs follow the
IEEE sign rules for the operation on the operand signs; the precise sign is
provided by the caller for operations that produce an exact zero. -/
def defaultOp (f : FloatFormat) (op : FloatOp) (a b : FVal)
    (zeroNeg : Bool) : FVal :=
  roundVal f (op.exact a.toRat b.toRat) zeroNeg

section NumericLemmas

theorem rat_two_pos : (0 : Rat) < 2 := by decide
theorem rat_two_ne_zero : (2 : Rat) ≠ 0 := by decide
theorem halfRat_pos : (0 : Rat) < halfRat := by
  unfold halfRat
  rw [Rat.div_def]
  exact Rat.mul_pos rat_two_pos (Rat.inv_pos.mpr rat_two_pos)
theorem halfRat_add_half : halfRat + halfRat = 1 := by
  unfold halfRat
  rw [Rat.div_def]
  simp only [Rat.one_mul]
  have h2 : (2 : Rat) * (2 : Rat)⁻¹ = 1 := Rat.mul_inv_cancel 2 rat_two_ne_zero
  rw [← h2]
  have h3 : (1 : Rat) + 1 = 2 := by rw [Rat.add_def']; rfl
  rw [← h3, Rat.add_mul]
  simp
theorem pow2_pos (e : Int) : 0 < pow2 e := by
  unfold pow2
  exact Rat.zpow_pos rat_two_pos
theorem pow2_ne_zero (e : Int) : pow2 e ≠ 0 := (Rat.ne_of_lt (pow2_pos e)).symm
theorem pow2_zero : pow2 0 = 1 := by
  unfold pow2
  exact Rat.zpow_zero 2
theorem pow2_add (a b : Int) : pow2 (a + b) = pow2 a * pow2 b := by
  unfold pow2
  exact Rat.zpow_add rat_two_ne_zero a b
theorem pow2_neg (a : Int) : pow2 (-a) = (pow2 a)⁻¹ := by
  unfold pow2
  exact Rat.zpow_neg 2 a
theorem pow2_natCast (n : Nat) : pow2 (n : Int) = (2 : Rat) ^ n := by
  unfold pow2
  rfl
theorem pow2_sub (a b : Int) : pow2 (a - b) = pow2 a / pow2 b := by
  unfold pow2
  rw [Int.sub_eq_add_neg, Rat.zpow_add rat_two_ne_zero, Rat.zpow_neg, Rat.div_def]

theorem div_mul_comm_eq (a b c : Rat) : (a / b) * c = a * (c / b) := by
  rw [Rat.div_def, Rat.div_def, Rat.mul_assoc, Rat.mul_comm b⁻¹ c, ← Rat.mul_assoc]

theorem one_le_div_of_le {q d : Rat} (hq : 0 < q) (h : q ≤ d) : 1 ≤ d / q := by
  rw [Rat.div_def]
  have hqne : q ≠ 0 := (Rat.ne_of_lt hq).symm
  have hqinv : 0 < q⁻¹ := Rat.inv_pos.mpr hq
  have h1 := Rat.mul_le_mul_of_nonneg_right h (Rat.le_of_lt hqinv)
  have h2 : q * q⁻¹ = 1 := Rat.mul_inv_cancel q hqne
  rwa [h2] at h1

theorem div_lt_one_of_lt {d q : Rat} (hq : 0 < q) (h : d < q) : d / q < 1 := by
  rw [Rat.div_lt_iff hq]
  simpa [Rat.one_mul] using h

theorem le_div_of_mul_le {a b c : Rat} (hb : 0 < b) (h : a * b ≤ c) :
    a ≤ c / b := by
  have hbne : b ≠ 0 := (Rat.ne_of_lt hb).symm
  have hb' : 0 < b⁻¹ := Rat.inv_pos.mpr hb
  have h1 := Rat.mul_le_mul_of_nonneg_right h (Rat.le_of_lt hb')
  have h2 : a * b * b⁻¹ = a := by
    rw [Rat.mul_assoc, Rat.mul_inv_cancel b hbne, Rat.mul_one]
  rw [h2] at h1
  simpa [Rat.div_def] using h1

theorem pow2_cast_nat (k : Nat) : ((2 ^ k : Nat) : Rat) = pow2 (k : Int) := by
  rw [pow2_natCast]
  exact Rat.natCast_pow 2 k

theorem pow2_log2_le {n : Nat} (hn : n ≠ 0) : pow2 (n.log2 : Int) ≤ (n : Rat) := by
  rw [← pow2_cast_nat n.log2]
  have h := ((Nat.log2_eq_iff hn).1 rfl).1
  exact (Rat.natCast_le_natCast).2 h

theorem pow2_log2_gt {n : Nat} (hn : n ≠ 0) : (n : Rat) < pow2 ((n.log2 : Int) + 1) := by
  have h := ((Nat.log2_eq_iff hn).1 rfl).2
  rw [show ((n.log2 : Int) + 1) = ((n.log2 + 1 : Nat) : Int) by simp, ← pow2_cast_nat]
  exact (Rat.natCast_lt_natCast).2 h

theorem two_pow_pos (n : Nat) : 0 < 2 ^ n := Nat.pow_pos (by decide : 0 < 2)

theorem two_pow_ne_zero (n : Nat) : 2 ^ n ≠ 0 := by
  have := two_pow_pos n
  omega

theorem pow2_one : pow2 1 = 2 := by
  unfold pow2
  rw [Rat.zpow_one]

theorem pow2_nat_ge_one (n : Nat) : (1 : Rat) ≤ pow2 (n : Int) := by
  rw [pow2_natCast]
  have h : (1 : Nat) ≤ 2 ^ n := Nat.one_le_two_pow
  simpa using (Rat.natCast_le_natCast (a := 1) (b := 2 ^ n)).2 h

theorem pow2_mono {a b : Int} (h : a ≤ b) : pow2 a ≤ pow2 b := by
  have hd : 0 ≤ b - a := by omega
  have hb : b = a + (b - a) := by omega
  rw [hb, pow2_add]
  have hge : (1 : Rat) ≤ pow2 (b - a) := by
    have hto : ((b - a).toNat : Int) = b - a := Int.toNat_of_nonneg hd
    rw [← hto]
    exact pow2_nat_ge_one _
  have hpos : (0 : Rat) ≤ pow2 a := Rat.le_of_lt (pow2_pos a)
  calc pow2 a = pow2 a * 1 := by rw [Rat.mul_one]
    _ ≤ pow2 a * pow2 (b - a) := Rat.mul_le_mul_of_nonneg_left hge hpos

theorem pow2_strictMono {a b : Int} (h : a < b) : pow2 a < pow2 b := by
  have hd : 0 ≤ b - a := by omega
  have hb : b = a + (b - a) := by omega
  have hsub : (1 : Int) ≤ b - a := by omega
  rw [hb, pow2_add]
  have hge : (2 : Rat) ≤ pow2 (b - a) := by
    have h1 : pow2 (1 : Int) ≤ pow2 (b - a) := pow2_mono hsub
    rw [pow2_one] at h1
    exact h1
  have hpos : (0 : Rat) < pow2 a := pow2_pos a
  have hlt : pow2 a < pow2 a * 2 := by
    have h := Rat.mul_lt_mul_of_pos_left (by decide : (1 : Rat) < 2) hpos
    simpa using h
  have hle : pow2 a * 2 ≤ pow2 a * pow2 (b - a) := by
    rw [← pow2_one]
    exact Rat.mul_le_mul_of_nonneg_left hge (Rat.le_of_lt hpos)
  have htotal : pow2 a ≤ pow2 a * pow2 (b - a) := Rat.le_trans (Rat.le_of_lt hlt) hle
  have hne : pow2 a ≠ pow2 a * pow2 (b - a) := by
    intro heq
    have hle' : pow2 a * 2 ≤ pow2 a := by
      have h := hle
      rw [← heq] at h
      exact h
    exact (Rat.not_lt (a := pow2 a) (b := pow2 a * 2)).mpr hle' hlt
  exact Rat.lt_of_le_of_ne htotal hne

theorem ratAbs_nonneg (x : Rat) : 0 ≤ ratAbs x := by
  unfold ratAbs
  split
  · rename_i h
    have h' : (0 : Rat) < -x := by grind
    exact Rat.le_of_lt h'
  · rename_i h
    exact Rat.not_lt.mp h

theorem ratAbs_of_nonneg {x : Rat} (h : 0 ≤ x) : ratAbs x = x := by
  unfold ratAbs
  split
  · rename_i hlt
    exact absurd h (Rat.not_le.mpr hlt)
  · rfl

theorem ratAbs_of_neg {x : Rat} (h : x < 0) : ratAbs x = -x := by
  simp [ratAbs, h]

theorem ratAbs_neg (x : Rat) : ratAbs (-x) = ratAbs x := by
  by_cases h : x < 0
  · have hx : (0 : Rat) < -x := by grind
    rw [ratAbs_of_neg h, ratAbs_of_nonneg (Rat.le_of_lt hx)]
  · have hx : 0 ≤ x := Rat.not_lt.mp h
    by_cases hz : x = 0
    · subst hz
      simp [ratAbs]
    · have hneg : -x < 0 := by grind
      rw [ratAbs_of_nonneg hx, ratAbs_of_neg hneg, Rat.neg_neg]

theorem ratAbs_nonneg_eq {x : Rat} (h : 0 ≤ x) : ratAbs x = x := ratAbs_of_nonneg h

theorem ratDist_nonneg (x y : Rat) : 0 ≤ ratDist x y := ratAbs_nonneg _

theorem ratDist_comm (x y : Rat) : ratDist x y = ratDist y x := by
  unfold ratDist
  rw [← Rat.neg_sub x y, ratAbs_neg]

theorem floor_le_roundEvenInt (r : Rat) : r.floor ≤ roundEvenInt r := by
  unfold roundEvenInt
  dsimp only
  split
  · exact Int.le_refl _
  · split
    · omega
    · split <;> omega

theorem roundEvenInt_le_floor_add_one (r : Rat) : roundEvenInt r ≤ r.floor + 1 := by
  unfold roundEvenInt
  dsimp only
  split
  · omega
  · split
    · exact Int.le_refl _
    · split <;> omega

theorem roundEvenInt_ge_of_le {r : Rat} {k : Int} (h : (k : Rat) ≤ r) :
    k ≤ roundEvenInt r := by
  have hk : k ≤ r.floor := (Rat.le_floor_iff (x := k) (a := r)).2 h
  exact Int.le_trans hk (floor_le_roundEvenInt r)

theorem roundEvenInt_le_of_lt {r : Rat} {k : Int} (h : r < (k : Rat)) :
    roundEvenInt r ≤ k := by
  have hk : r.floor < k := (Rat.floor_lt_iff (a := r) (x := k)).2 h
  exact Int.le_trans (roundEvenInt_le_floor_add_one r) (by omega)

theorem roundEvenInt_nonneg {r : Rat} (h : 0 ≤ r) : 0 ≤ roundEvenInt r := by
  exact roundEvenInt_ge_of_le h

theorem ratDist_floor (r : Rat) :
    ratDist r ((r.floor : Int) : Rat) = r - (r.floor : Rat) := by
  unfold ratDist
  rw [ratAbs_of_nonneg]
  have := Rat.floor_le r
  grind

theorem ratDist_floor_succ (r : Rat) :
    ratDist r ((r.floor + 1 : Int) : Rat) =
      ((r.floor + 1 : Int) : Rat) - r := by
  unfold ratDist
  have h : r - ((r.floor + 1 : Int) : Rat) < 0 := by
    have := Rat.lt_floor_add_one r
    grind
  rw [ratAbs_of_neg h, Rat.neg_sub]

theorem ratDist_to_int_of_le_floor (r : Rat) (n : Int) (hn : n ≤ r.floor) :
    ratDist r (n : Rat) = r - (n : Rat) := by
  unfold ratDist
  rw [ratAbs_of_nonneg]
  have h1 : (n : Rat) ≤ (r.floor : Rat) :=
    (Rat.intCast_le_intCast (a := n) (b := r.floor)).2 hn
  have h2 := Rat.floor_le r
  grind

theorem ratDist_to_int_of_ge_succ (r : Rat) (n : Int) (hn : r.floor + 1 ≤ n) :
    ratDist r (n : Rat) = (n : Rat) - r := by
  unfold ratDist
  have h : r - (n : Rat) < 0 := by
    have h1 : ((r.floor + 1 : Int) : Rat) ≤ (n : Rat) :=
      (Rat.intCast_le_intCast (a := r.floor + 1) (b := n)).2 hn
    have h2 := Rat.lt_floor_add_one r
    grind
  rw [ratAbs_of_neg h, Rat.neg_sub]

theorem roundEvenInt_nearest (r : Rat) (n : Int) :
    ratDist r (roundEvenInt r) ≤ ratDist r n := by
  unfold roundEvenInt
  dsimp only
  split
  · rename_i hlt
    have hfrac_le : r - (r.floor : Rat) ≤ halfRat := Rat.le_of_lt hlt
    have hfl := Rat.floor_le r
    have hlt1 := Rat.lt_floor_add_one r
    by_cases hn : n ≤ r.floor
    · rw [ratDist_floor, ratDist_to_int_of_le_floor r n hn]
      have h1 : (n : Rat) ≤ (r.floor : Rat) :=
        (Rat.intCast_le_intCast (a := n) (b := r.floor)).2 hn
      grind
    · have hnge : r.floor + 1 ≤ n := by omega
      rw [ratDist_floor, ratDist_to_int_of_ge_succ r n hnge]
      have h1 : ((r.floor + 1 : Int) : Rat) ≤ (n : Rat) :=
        (Rat.intCast_le_intCast (a := r.floor + 1) (b := n)).2 hnge
      unfold halfRat at hfrac_le
      grind
  · split
    · rename_i h1 hlt1
      have hfrac_ge : halfRat ≤ r - (r.floor : Rat) := Rat.le_of_lt hlt1
      have hfl := Rat.floor_le r
      have hlt := Rat.lt_floor_add_one r
      by_cases hn : n ≤ r.floor
      · rw [ratDist_floor_succ, ratDist_to_int_of_le_floor r n hn]
        have h1 : (n : Rat) ≤ (r.floor : Rat) :=
          (Rat.intCast_le_intCast (a := n) (b := r.floor)).2 hn
        unfold halfRat at hfrac_ge
        grind
      · have hnge : r.floor + 1 ≤ n := by omega
        rw [ratDist_floor_succ, ratDist_to_int_of_ge_succ r n hnge]
        have h1 : ((r.floor + 1 : Int) : Rat) ≤ (n : Rat) :=
          (Rat.intCast_le_intCast (a := r.floor + 1) (b := n)).2 hnge
        grind
    · rename_i h1 h2
      have heq : r - (r.floor : Rat) = halfRat := by
        exact Rat.le_antisymm (Rat.not_lt.mp h2) (Rat.not_lt.mp h1)
      have hfl := Rat.floor_le r
      have hlt := Rat.lt_floor_add_one r
      split
      · rename_i heven
        by_cases hn : n ≤ r.floor
        · rw [ratDist_floor, ratDist_to_int_of_le_floor r n hn]
          have h1 : (n : Rat) ≤ (r.floor : Rat) :=
            (Rat.intCast_le_intCast (a := n) (b := r.floor)).2 hn
          unfold halfRat at heq
          grind
        · have hnge : r.floor + 1 ≤ n := by omega
          rw [ratDist_floor, ratDist_to_int_of_ge_succ r n hnge]
          have h1 : ((r.floor + 1 : Int) : Rat) ≤ (n : Rat) :=
            (Rat.intCast_le_intCast (a := r.floor + 1) (b := n)).2 hnge
          have hcast : ((r.floor + 1 : Int) : Rat) = (r.floor : Rat) + 1 := by simp
          rw [hcast] at h1
          unfold halfRat at heq
          have hhalf := halfRat_add_half
          grind
      · rename_i hodd
        by_cases hn : n ≤ r.floor
        · rw [ratDist_floor_succ, ratDist_to_int_of_le_floor r n hn]
          have h1 : (n : Rat) ≤ (r.floor : Rat) :=
            (Rat.intCast_le_intCast (a := n) (b := r.floor)).2 hn
          have hcast : ((r.floor + 1 : Int) : Rat) = (r.floor : Rat) + 1 := by simp
          rw [hcast]
          unfold halfRat at heq
          have hhalf := halfRat_add_half
          grind
        · have hnge : r.floor + 1 ≤ n := by omega
          rw [ratDist_floor_succ, ratDist_to_int_of_ge_succ r n hnge]
          have h1 : ((r.floor + 1 : Int) : Rat) ≤ (n : Rat) :=
            (Rat.intCast_le_intCast (a := r.floor + 1) (b := n)).2 hnge
          unfold halfRat at heq
          grind

theorem roundEvenInt_tie_even (r : Rat) (n : Int)
    (hdist : ratDist r (roundEvenInt r) = ratDist r n)
    (hne : n ≠ roundEvenInt r) :
    roundEvenInt r % 2 = 0 := by
  unfold roundEvenInt at hdist hne ⊢
  dsimp only at hdist hne ⊢
  split
  · rename_i hlt
    simp only [hlt, if_true] at hdist hne
    exfalso
    have hfrac_le : r - (r.floor : Rat) ≤ halfRat := Rat.le_of_lt hlt
    have hfl := Rat.floor_le r
    have hlt1 := Rat.lt_floor_add_one r
    have hhalf := halfRat_add_half
    by_cases hn : n ≤ r.floor
    · have hnlt : n < r.floor := by
        have : n ≠ r.floor := hne
        omega
      have hnle : n + 1 ≤ r.floor := by omega
      have h1 : ((n + 1 : Int) : Rat) ≤ (r.floor : Rat) :=
        (Rat.intCast_le_intCast (a := n + 1) (b := r.floor)).2 hnle
      have hcast : ((n + 1 : Int) : Rat) = (n : Rat) + 1 := by simp
      rw [hcast] at h1
      rw [ratDist_floor, ratDist_to_int_of_le_floor r n hn] at hdist
      grind
    · have hnge : r.floor + 1 ≤ n := by omega
      have h1 : ((r.floor + 1 : Int) : Rat) ≤ (n : Rat) :=
        (Rat.intCast_le_intCast (a := r.floor + 1) (b := n)).2 hnge
      have hcast : ((r.floor + 1 : Int) : Rat) = (r.floor : Rat) + 1 := by simp
      rw [hcast] at h1
      rw [ratDist_floor, ratDist_to_int_of_ge_succ r n hnge] at hdist
      grind
  · split
    · rename_i hlt1 hlt2
      simp only [hlt1, hlt2, if_true, if_false] at hdist hne
      exfalso
      have hfrac_ge : halfRat ≤ r - (r.floor : Rat) := Rat.le_of_lt hlt2
      have hfl := Rat.floor_le r
      have hlt := Rat.lt_floor_add_one r
      have hhalf := halfRat_add_half
      by_cases hn : n ≤ r.floor
      · rw [ratDist_floor_succ, ratDist_to_int_of_le_floor r n hn] at hdist
        have h1 : (n : Rat) ≤ (r.floor : Rat) :=
          (Rat.intCast_le_intCast (a := n) (b := r.floor)).2 hn
        grind
      · have hnge : r.floor + 1 ≤ n := by omega
        have hnne : n ≠ r.floor + 1 := hne
        have hnge2 : r.floor + 2 ≤ n := by omega
        have h1 : ((r.floor + 2 : Int) : Rat) ≤ (n : Rat) :=
          (Rat.intCast_le_intCast (a := r.floor + 2) (b := n)).2 hnge2
        have hcast2 : ((r.floor + 2 : Int) : Rat) = (r.floor : Rat) + 2 := by simp
        rw [hcast2] at h1
        rw [ratDist_floor_succ, ratDist_to_int_of_ge_succ r n hnge] at hdist
        grind
    · rename_i h1 h2
      split
      · rename_i heven
        exact heven
      · rename_i hodd
        omega

theorem rat_lt_of_lt_le {a b c : Rat} (h1 : a < b) (h2 : b ≤ c) : a < c := by
  have hle : a ≤ c := Rat.le_trans (Rat.le_of_lt h1) h2
  have hne : a ≠ c := by
    intro heq
    rw [← heq] at h2
    exact (Rat.not_lt (a := a) (b := b)).mpr h2 h1
  exact Rat.lt_of_le_of_ne hle hne

theorem rat_eq_num_div_den (x : Rat) :
    x = (x.num : Rat) / (x.den : Rat) := by
  have h := Rat.num_divInt_den x
  rw [Rat.divInt_eq_div] at h
  rw [Rat.intCast_natCast] at h
  exact h.symm

theorem rat_num_pos_of_pos {x : Rat} (hx : 0 < x) : 0 < x.num := by
  have hnn : 0 ≤ x.num := (Rat.num_nonneg).2 (Rat.le_of_lt hx)
  have hne : x.num ≠ 0 := by
    intro h0
    have hx0 : x = 0 := (Rat.num_eq_zero).1 h0
    have : (0 : Rat) < 0 := by rwa [hx0] at hx
    exact Rat.lt_irrefl this
  omega

theorem rat_eq_natAbs_div_den {x : Rat} (hx : 0 < x) :
    x = ((x.num.natAbs : Nat) : Rat) / ((x.den : Nat) : Rat) := by
  have hpos := rat_num_pos_of_pos hx
  have h := Int.natAbs_of_nonneg ((Rat.num_nonneg (q := x)).mpr (Rat.le_of_lt hx))
  have hcast : (x.num : Rat) = ((x.num.natAbs : Nat) : Rat) := by
    exact (congrArg (fun z : Int => (z : Rat)) h.symm).trans (Rat.intCast_natCast _)
  conv => lhs; rw [rat_eq_num_div_den x]
  conv => lhs; rw [hcast]

theorem floorLog2Cand_bounds {x : Rat} (hx : 0 < x) :
    pow2 (floorLog2Cand x - 1) ≤ x ∧ x < pow2 (floorLog2Cand x + 1) := by
  have hnum_pos : 0 < x.num := rat_num_pos_of_pos hx
  have hxeq : x = ((x.num.natAbs : Nat) : Rat) / ((x.den : Nat) : Rat) :=
    rat_eq_natAbs_div_den hx
  have hn : x.num.natAbs ≠ 0 := by
    intro h
    have h' : (x.num.natAbs : Int) = 0 := by simp [h]
    rw [Int.natAbs_of_nonneg ((Rat.num_nonneg (q := x)).mpr (Rat.le_of_lt hx))] at h'
    omega
  have hd : x.den ≠ 0 := Rat.den_nz x
  have hdpos : (0 : Rat) < (x.den : Rat) :=
    (Rat.natCast_pos (a := x.den)).2 (Rat.den_pos x)
  have hlower_n := pow2_log2_le hn
  have hupper_n := pow2_log2_gt hn
  have hlower_d := pow2_log2_le hd
  have hupper_d := pow2_log2_gt hd
  constructor
  · conv => rhs; rw [hxeq]
    have hc : floorLog2Cand x - 1 =
        (x.num.natAbs.log2 : Int) - ((x.den.log2 : Int) + 1) := by
      unfold floorLog2Cand
      omega
    rw [hc, pow2_sub]
    apply le_div_of_mul_le hdpos
    rw [div_mul_comm_eq]
    have hQpos : (0 : Rat) < pow2 ((x.den.log2 : Int) + 1) := pow2_pos _
    have hdivlt : ((x.den : Nat) : Rat) / pow2 ((x.den.log2 : Int) + 1) < 1 :=
      div_lt_one_of_lt hQpos hupper_d
    have hPpos : (0 : Rat) < pow2 (x.num.natAbs.log2 : Int) := pow2_pos _
    have hmul_lt :
        pow2 (x.num.natAbs.log2 : Int) *
          (((x.den : Nat) : Rat) / pow2 ((x.den.log2 : Int) + 1)) <
        pow2 (x.num.natAbs.log2 : Int) * 1 :=
      Rat.mul_lt_mul_of_pos_left hdivlt hPpos
    have hle1 : pow2 (x.num.natAbs.log2 : Int) ≤ ((x.num.natAbs : Nat) : Rat) :=
      hlower_n
    exact Rat.le_trans (Rat.le_of_lt hmul_lt) (by simpa using hle1)
  · conv => lhs; rw [hxeq]
    have hc : floorLog2Cand x + 1 =
        ((x.num.natAbs.log2 : Int) + 1) - (x.den.log2 : Int) := by
      unfold floorLog2Cand
      omega
    rw [hc, pow2_sub, Rat.div_lt_iff hdpos]
    rw [div_mul_comm_eq]
    have hge : (1 : Rat) ≤ ((x.den : Nat) : Rat) / pow2 (x.den.log2 : Int) :=
      one_le_div_of_le (pow2_pos _) hlower_d
    have hPnonneg : (0 : Rat) ≤ pow2 ((x.num.natAbs.log2 : Int) + 1) :=
      Rat.le_of_lt (pow2_pos _)
    have hle :
        pow2 ((x.num.natAbs.log2 : Int) + 1) ≤
          pow2 ((x.num.natAbs.log2 : Int) + 1) *
            (((x.den : Nat) : Rat) / pow2 (x.den.log2 : Int)) := by
      have h := Rat.mul_le_mul_of_nonneg_left hge hPnonneg
      simpa [Rat.mul_one] using h
    exact rat_lt_of_lt_le hupper_n hle

theorem floorLog2_spec {x : Rat} (hx : 0 < x) :
    pow2 (floorLog2 x) ≤ x ∧ x < pow2 (floorLog2 x + 1) := by
  have hb := floorLog2Cand_bounds hx
  unfold floorLog2
  dsimp only
  split
  · rename_i hle
    exact ⟨hle, hb.2⟩
  · rename_i hnot
    have hxlt : x < pow2 (floorLog2Cand x) :=
      (Rat.not_le (a := pow2 (floorLog2Cand x)) (b := x)).1 hnot
    have hc : floorLog2Cand x - 1 + 1 = floorLog2Cand x := by omega
    rw [hc]
    exact ⟨hb.1, hxlt⟩

theorem roundEvenInt_eq_floor_cases (r : Rat) :
    (roundEvenInt r = r.floor ∧
      (r - (r.floor : Rat) < halfRat ∨
        (r - (r.floor : Rat) = halfRat ∧ r.floor % 2 = 0))) ∨
    (roundEvenInt r = r.floor + 1 ∧
      (halfRat < r - (r.floor : Rat) ∨
        (r - (r.floor : Rat) = halfRat ∧ ¬r.floor % 2 = 0))) := by
  unfold roundEvenInt
  dsimp only
  split
  · rename_i h
    left
    exact ⟨rfl, Or.inl h⟩
  · split
    · rename_i h1 h2
      right
      exact ⟨rfl, Or.inl h2⟩
    · rename_i h1 h2
      have heq : r - (r.floor : Rat) = halfRat := by
        exact Rat.le_antisymm (Rat.not_lt.mp h2) (Rat.not_lt.mp h1)
      split
      · rename_i heven
        left
        exact ⟨rfl, Or.inr ⟨heq, heven⟩⟩
      · rename_i hodd
        right
        exact ⟨rfl, Or.inr ⟨heq, hodd⟩⟩
def FVal.flipNeg : FVal → FVal
  | .zero n => .zero (!n)
  | .finite n m e => .finite (!n) m e
  | .inf n => .inf (!n)

theorem FVal.flipNeg_involutive (v : FVal) : v.flipNeg.flipNeg = v := by
  cases v <;> simp [FVal.flipNeg]

theorem FVal.flipNeg_toRat (v : FVal) : v.flipNeg.toRat = -v.toRat := by
  cases v with
  | zero n =>
      cases n <;> simp [FVal.flipNeg, FVal.toRat]
  | inf n =>
      cases n <;> simp [FVal.flipNeg, FVal.toRat]
  | finite n m e =>
      cases n <;> simp [FVal.flipNeg, FVal.toRat, Rat.neg_mul]

theorem FVal.flipNeg_neg? (v : FVal) : v.flipNeg.neg? = !v.neg? := by
  cases v <;> simp [FVal.flipNeg, FVal.neg?]

theorem FVal.flipNeg_lsbOdd (v : FVal) : v.flipNeg.lsbOdd = v.lsbOdd := by
  cases v <;> simp [FVal.flipNeg, FVal.lsbOdd]

theorem FVal.flipNeg_representable (f : FloatFormat) {v : FVal}
    (h : v.Representable f) : v.flipNeg.Representable f := by
  cases v with
  | zero n => trivial
  | inf n => trivial
  | finite n m e =>
      simp only [FVal.Representable] at h ⊢
      exact h

theorem FVal.flipNeg_finiteRepresentable (f : FloatFormat) {v : FVal}
    (h : v.FiniteRepresentable f) : v.flipNeg.FiniteRepresentable f := by
  refine ⟨FVal.flipNeg_representable f h.1, ?_⟩
  cases v with
  | zero n => rfl
  | finite n m e => rfl
  | inf n => simp [FVal.FiniteRepresentable, FVal.isFinite] at h

theorem FVal.flipNeg_toFVal (neg : Bool) (m : MagVal) :
    (m.toFVal (!neg)) = (m.toFVal neg).flipNeg := by
  cases m <;> simp [MagVal.toFVal, FVal.flipNeg]

theorem roundMagnitude_flip (f : FloatFormat) (x : Rat) (neg : Bool) :
    roundMagnitude f x (!neg) = (roundMagnitude f x neg).flipNeg := by
  unfold roundMagnitude
  exact FVal.flipNeg_toFVal neg (roundMagnitudeShape f x)

theorem ratAbs_le_iff {x c : Rat} (hc : 0 ≤ c) :
    ratAbs x ≤ c ↔ -c ≤ x ∧ x ≤ c := by
  by_cases hx : x < 0
  · rw [ratAbs_of_neg hx]
    constructor
    · intro h
      constructor <;> grind
    · intro h
      grind
  · have hx0 : 0 ≤ x := Rat.not_lt.mp hx
    rw [ratAbs_of_nonneg hx0]
    constructor
    · intro h
      constructor <;> grind
    · intro h
      exact h.2

theorem roundEvenInt_dist_le_half (r : Rat) :
    ratDist r (roundEvenInt r) ≤ halfRat := by
  have hcases := roundEvenInt_eq_floor_cases r
  have hhalf := halfRat_add_half
  rcases hcases with ⟨hm, hlt | ⟨heq, hev⟩⟩ | ⟨hm, hgt | ⟨heq, hodd⟩⟩
  · rw [hm, ratDist_floor]
    exact Rat.le_of_lt hlt
  · rw [hm, ratDist_floor, heq]
    exact Rat.le_refl
  · rw [hm, ratDist_floor_succ]
    have hfl := Rat.floor_le r
    have hlt1 := Rat.lt_floor_add_one r
    grind
  · rw [hm, ratDist_floor_succ]
    have hcast : ((r.floor + 1 : Int) : Rat) = (r.floor : Rat) + 1 := by simp
    rw [hcast]
    have hfl := Rat.floor_le r
    have hlt1 := Rat.lt_floor_add_one r
    grind

theorem roundEvenInt_bounds_half (r : Rat) {k : Int} (hk : roundEvenInt r = k) :
    (k : Rat) - halfRat ≤ r ∧ r ≤ (k : Rat) + halfRat := by
  have hd := roundEvenInt_dist_le_half r
  rw [hk] at hd
  unfold ratDist at hd
  have h := (ratAbs_le_iff (Rat.le_of_lt halfRat_pos)).1 hd
  constructor <;> grind

end NumericLemmas


section T7NumericTheorems

theorem pow2_neg_one : pow2 (-1) = halfRat := by
  unfold pow2 halfRat
  rw [Rat.zpow_neg 2 1, Rat.zpow_one, Rat.div_def, Rat.one_mul]

theorem pow2_add_sub {a b : Int} (h : a ≤ b) : pow2 b = pow2 a * pow2 (b - a) := by
  conv => lhs; rw [show b = a + (b - a) by omega]
  rw [pow2_add]

theorem ratDist_mul_pos (q a b : Rat) (hq : 0 < q) :
    ratDist (a * q) (b * q) = ratDist a b * q := by
  unfold ratDist ratAbs
  by_cases h : a < b
  · have h2 : (a * q - b * q) < 0 := by
      have := Rat.mul_lt_mul_of_pos_right h hq
      grind
    have h3 : (a - b) < 0 := by grind
    simp [h2, h3]
    grind
  · have hle : b ≤ a := Rat.not_lt.mp h
    have h2 : ¬ (a * q - b * q) < 0 := by
      have := Rat.mul_le_mul_of_nonneg_right hle (Rat.le_of_lt hq)
      grind
    have h3 : ¬ (a - b) < 0 := by grind
    simp [h2, h3]
    grind

theorem ratDist_scaled (x q : Rat) (n : Int) (hq : 0 < q) :
    ratDist x ((n : Rat) * q) = ratDist (x / q) (n : Rat) * q := by
  have hqne : q ≠ 0 := (Rat.ne_of_lt hq).symm
  conv => lhs; rw [show x = (x / q) * q by rw [Rat.div_mul_cancel hqne]]
  exact ratDist_mul_pos q (x / q) (n : Rat) hq

theorem FVal.finite_toRat_eq_of_repr {f : FloatFormat} {v : FVal}
    (hv : v.FiniteRepresentable f) :
    match v with
    | .zero _ => v.toRat = 0
    | .finite neg m e =>
        v.toRat = (if neg then -((m : Nat) : Rat) else ((m : Nat) : Rat)) * pow2 e
    | .inf _ => False := by
  cases v with
  | zero n => simp [FVal.toRat]
  | inf n => simp [FVal.FiniteRepresentable, FVal.isFinite] at hv
  | finite n m e => simp [FVal.toRat]

theorem FVal.finite_toRat_ne_zero {neg : Bool} {m : Nat} {e : Int}
    (hm : 1 ≤ m) : (FVal.finite neg m e).toRat ≠ 0 := by
  have hmpos : (0 : Rat) < (m : Rat) := (Rat.natCast_pos).2 (by omega)
  have hp := pow2_pos e
  have hpos : (0 : Rat) < ((m : Nat) : Rat) * pow2 e := Rat.mul_pos hmpos hp
  intro h
  cases neg
  · simp [FVal.toRat] at h
    exact Rat.ne_of_gt hpos h
  · simp [FVal.toRat] at h
    have h' : ((m : Nat) : Rat) * pow2 e = 0 := by grind
    exact Rat.ne_of_gt hpos h'

theorem FVal.zero_toRat (n : Bool) : (FVal.zero n).toRat = 0 := rfl
theorem FVal.inf_toRat (n : Bool) : (FVal.inf n).toRat = 0 := rfl

theorem FVal.finite_toRat_neg_of_sign {neg m e} :
    (FVal.finite neg m e).toRat =
      (if neg then -((m : Nat) : Rat) else ((m : Nat) : Rat)) * pow2 e := rfl

theorem FVal.finiteRepresentable_toRat_multiple {f : FloatFormat} {v : FVal}
    (hv : v.FiniteRepresentable f) {d : Int}
    (he : ∀ neg m e, v = .finite neg m e → d ≤ e) :
    ∃ M : Int, v.toRat = (M : Rat) * pow2 d := by
  cases v with
  | zero n => exact ⟨0, by simp [FVal.toRat]⟩
  | inf n => simp [FVal.FiniteRepresentable, FVal.isFinite] at hv
  | finite neg m e =>
      have hd : d ≤ e := he neg m e rfl
      have hdiff : 0 ≤ e - d := by omega
      have hpow : pow2 e = pow2 d * pow2 (e - d) := by
        rw [← pow2_add]
        congr 1
        omega
      have hto : ((e - d).toNat : Int) = e - d := Int.toNat_of_nonneg hdiff
      have hpowNat : pow2 (e - d) = ((2 ^ (e - d).toNat : Nat) : Rat) := by
        rw [← hto]
        exact (pow2_cast_nat _).symm
      let N : Nat := m * 2 ^ (e - d).toNat
      have hN : (N : Rat) = ((m : Nat) : Rat) * ((2 ^ (e - d).toNat : Nat) : Rat) := by
        dsimp [N]
        exact Rat.natCast_mul m _
      have hbase : ((m : Nat) : Rat) * pow2 e = (N : Rat) * pow2 d := by
        rw [hpow, hpowNat]
        have hassoc : ((m : Nat) : Rat) * (pow2 d * ((2 ^ (e - d).toNat : Nat) : Rat))
            = (((m : Nat) : Rat) * ((2 ^ (e - d).toNat : Nat) : Rat)) * pow2 d := by
          grind
        rw [hassoc, ← hN]
      refine ⟨if neg then -(N : Int) else (N : Int), ?_⟩
      cases neg
      · simp only [Bool.false_eq_true, ↓reduceIte]
        rw [Rat.intCast_natCast]
        simpa [FVal.toRat] using hbase
      · simp only [↓reduceIte]
        rw [Rat.intCast_neg, Rat.intCast_natCast]
        change (-((m : Nat) : Rat)) * pow2 e = (-(N : Rat)) * pow2 d
        rw [Rat.neg_mul, hbase, Rat.neg_mul]

theorem two_pow_eq_mul (n : Nat) (h : 1 ≤ n) : 2 ^ n = 2 * 2 ^ (n - 1) := by
  calc
    2 ^ n = 2 ^ ((n - 1) + 1) := by congr 1; omega
    _ = 2 ^ (n - 1) * 2 := Nat.pow_succ _ _
    _ = 2 * 2 ^ (n - 1) := Nat.mul_comm _ _

theorem roundEvenInt_pow2_criterion {prec : Nat} (hprec : 1 ≤ prec) (r : Rat)
    (hr : r < ((2 ^ prec : Nat) : Rat)) :
    roundEvenInt r = (2 ^ prec : Int) ↔
      ((2 ^ prec : Nat) : Rat) - halfRat ≤ r := by
  let N : Int := (2 ^ prec : Int)
  have hNcast : (N : Rat) = ((2 ^ prec : Nat) : Rat) := by
    dsimp [N]
    exact Rat.intCast_natCast _
  have hNposRat : (0 : Rat) < (N : Rat) := by
    rw [hNcast]
    exact Rat.natCast_pos.mpr (two_pow_pos prec)
  have hNge2 : 2 ≤ N := by
    dsimp [N]
    have h1 : (1 : Nat) ≤ 2 ^ prec := Nat.one_le_two_pow
    have h2 : 2 ≤ 2 ^ prec := by
      rw [two_pow_eq_mul prec hprec]
      have hpos := two_pow_pos (prec - 1)
      omega
    exact (Int.ofNat_le).2 h2
  have hNeven : N % 2 = 0 := by
    have hpowEven : (2 ^ prec) % 2 = 0 := by
      rw [two_pow_eq_mul prec hprec, Nat.mul_mod_right]
    have : (2 ^ prec : Int) % 2 = (((2 ^ prec) % 2 : Nat) : Int) := by
      exact (Int.natCast_emod (2 ^ prec) 2).symm
    dsimp [N]
    rw [this, hpowEven]
    rfl
  have hNdiv : 2 * (N / 2) = N := by
    have h := Int.emod_add_mul_ediv N 2
    rw [hNeven] at h
    omega
  have hNodd : (N - 1) % 2 = 1 := by
    have hk : 1 ≤ N / 2 := by omega
    have heq : N - 1 = 1 + 2 * (N / 2 - 1) := by omega
    rw [heq, Int.add_mul_emod_self_left]
    exact Int.emod_eq_of_lt (by omega) (by omega)
  have hNsub1_ne : (N - 1) % 2 ≠ 0 := by rw [hNodd]; decide
  have hhalf_le_one : halfRat ≤ (1 : Rat) := by
    have hh := halfRat_add_half
    grind
  constructor
  · intro hm
    rcases roundEvenInt_eq_floor_cases r with hleft | hright
    · rcases hleft with ⟨hfl, hlt | ⟨heq, hev⟩⟩
      · rw [hfl] at hm
        have hfloor_lt : r.floor < N := (Rat.floor_lt_iff).2 (by simpa [hNcast] using hr)
        omega
      · rw [hfl] at hm
        have hfloor_lt : r.floor < N := (Rat.floor_lt_iff).2 (by simpa [hNcast] using hr)
        have hflN : r.floor = N := by omega
        have hfrac_lt : r - ((N : Int) : Rat) < 0 := by
          have : ((N : Int) : Rat) = (r.floor : Rat) := by rw [hflN]
          rw [this]
          have := Rat.lt_floor_add_one r
          grind
        -- contradiction since r < N even without frac
        exfalso
        have hleN : (N : Rat) ≤ r := by
          have := Rat.floor_le r
          rwa [hflN] at this
        grind
    · rcases hright with ⟨hfl, hgt | ⟨heq, hodd⟩⟩
      · rw [hfl] at hm
        have hfloor_eq : r.floor = N - 1 := by omega
        have hfrac_gt : halfRat < r - (((N - 1 : Int)) : Rat) := by
          have : (((N - 1 : Int)) : Rat) = (r.floor : Rat) := by rw [hfloor_eq]
          rw [this]
          exact hgt
        have hcast : (((N - 1 : Int)) : Rat) = (N : Rat) - 1 := by simp
        have hh := halfRat_add_half
        rw [← hNcast]
        grind
      · rw [hfl] at hm
        have hfloor_eq : r.floor = N - 1 := by omega
        have hfrac_eq : r - (((N - 1 : Int)) : Rat) = halfRat := by
          have : (((N - 1 : Int)) : Rat) = (r.floor : Rat) := by rw [hfloor_eq]
          rw [this]
          exact heq
        have hcast : (((N - 1 : Int)) : Rat) = (N : Rat) - 1 := by simp
        rw [← hNcast]
        have hh := halfRat_add_half
        grind
  · intro hge
    have hfloor_lt : r.floor < N := (Rat.floor_lt_iff).2 (by simpa [hNcast] using hr)
    have hfloor_eq : r.floor = N - 1 := by
      have hN1_le : ((N - 1 : Int) : Rat) ≤ r := by
        have hcast : ((N - 1 : Int) : Rat) = (N : Rat) - 1 := by simp
        rw [hcast, hNcast]
        grind [halfRat_add_half]
      have hfloor_ge : N - 1 ≤ r.floor := (Rat.le_floor_iff (x := N - 1) (a := r)).2 hN1_le
      omega
    unfold roundEvenInt
    dsimp only
    rw [hfloor_eq]
    have hfrac_ge : halfRat ≤ r - (((N - 1 : Int) : Rat)) := by
      have hcast : ((N - 1 : Int) : Rat) = (N : Rat) - 1 := by simp
      rw [hcast, hNcast]
      grind [halfRat_add_half]
    have hnotlt : ¬ (r - (((N - 1 : Int) : Rat)) < halfRat) := by grind
    rw [if_neg hnotlt]
    by_cases hgt : halfRat < r - (((N - 1 : Int) : Rat))
    · rw [if_pos hgt]
      omega
    · have heq : r - (((N - 1 : Int) : Rat)) = halfRat := by grind
      rw [if_neg hgt, if_neg hNsub1_ne]
      omega

theorem ratAbs_ge_self (x : Rat) : x ≤ ratAbs x := by
  unfold ratAbs
  split
  · rename_i h
    have h' : (0 : Rat) < -x := by grind
    grind
  · exact Rat.le_refl

theorem neg_le_ratAbs (x : Rat) : -x ≤ ratAbs x := by
  by_cases h : x < 0
  · have hx : ratAbs x = -x := ratAbs_of_neg h
    rw [hx]
    exact Rat.le_refl
  · have hx : 0 ≤ x := Rat.not_lt.mp h
    have hna : 0 ≤ ratAbs x := ratAbs_nonneg x
    have : -x ≤ 0 := by grind
    exact Rat.le_trans this hna

theorem ratDist_ge_sub_ratAbs (x y : Rat) (hx : 0 ≤ x) :
    x - ratAbs y ≤ ratDist x y := by
  unfold ratDist
  have hy : y ≤ ratAbs y := ratAbs_ge_self y
  have h1 : x - ratAbs y ≤ x - y := by grind
  have h2 : x - y ≤ ratAbs (x - y) := ratAbs_ge_self (x - y)
  exact Rat.le_trans h1 h2

theorem ratDist_eq_zero_iff (x y : Rat) : ratDist x y = 0 ↔ x = y := by
  unfold ratDist ratAbs
  constructor
  · intro h
    by_cases hlt : x - y < 0
    · rw [if_pos hlt] at h
      grind
    · rw [if_neg hlt] at h
      grind
  · intro h
    rw [h]
    have hz : y - y = 0 := by grind
    rw [hz]
    simp

theorem rat_mul_right_cancel_pos {a b q : Rat} (hq : 0 < q) (h : a * q = b * q) : a = b := by
  have hqne : q ≠ 0 := (Rat.ne_of_lt hq).symm
  have := congrArg (fun z => z * q⁻¹) h
  simp only [Rat.mul_assoc, Rat.mul_inv_cancel q hqne, Rat.mul_one] at this
  exact this

theorem ratDist_scaled_eq_zero {x q : Rat} (hq : 0 < q) (n : Int) :
    ratDist x ((n : Rat) * q) = 0 ↔ x = (n : Rat) * q := by
  rw [ratDist_eq_zero_iff]

theorem ratDist_roundEvenInt_scaled_le_half (q x : Rat) (hq : 0 < q) :
    ratDist x (((roundEvenInt (x / q) : Int) : Rat) * q) ≤ halfRat * q := by
  rw [ratDist_scaled x q (roundEvenInt (x / q)) hq]
  have h := roundEvenInt_dist_le_half (x / q)
  exact Rat.mul_le_mul_of_nonneg_right h (Rat.le_of_lt hq)

theorem ratDist_roundEvenInt_scaled_nearest (q x : Rat) (hq : 0 < q) (n : Int) :
    ratDist x (((roundEvenInt (x / q) : Int) : Rat) * q) ≤
      ratDist x ((n : Rat) * q) := by
  rw [ratDist_scaled x q (roundEvenInt (x / q)) hq, ratDist_scaled x q n hq]
  have h := roundEvenInt_nearest (x / q) n
  exact Rat.mul_le_mul_of_nonneg_right h (Rat.le_of_lt hq)

theorem roundEvenInt_scaled_tie (q x : Rat) (hq : 0 < q) (n : Int)
    (hd : ratDist x (((roundEvenInt (x / q) : Int) : Rat) * q) = ratDist x ((n : Rat) * q))
    (hne : n ≠ roundEvenInt (x / q)) :
    roundEvenInt (x / q) % 2 = 0 := by
  apply roundEvenInt_tie_even (x / q) n
  · rw [ratDist_scaled x q (roundEvenInt (x / q)) hq, ratDist_scaled x q n hq] at hd
    exact rat_mul_right_cancel_pos hq hd
  · exact hne

theorem half_mul_pos {q : Rat} (hq : 0 < q) : 0 < halfRat * q :=
  Rat.mul_pos halfRat_pos hq

theorem ratDist_roundEvenInt_scaled_le_half' (q x : Rat) (hq : 0 < q) :
    ratDist x (((roundEvenInt (x / q) : Int) : Rat) * q) ≤ halfRat * q :=
  ratDist_roundEvenInt_scaled_le_half q x hq


theorem overflowThreshold_eq (f : FloatFormat) (hprec : 1 ≤ f.prec) :
    overflowThreshold f =
      pow2 (f.emax - ((f.prec : Int) - 1)) *
        (((2 ^ f.prec : Nat) : Rat) - halfRat) := by
  unfold overflowThreshold
  let q := pow2 (f.emax - ((f.prec : Int) - 1))
  have hq2 : q * ((2 ^ f.prec : Nat) : Rat) = pow2 (f.emax + 1) := by
    dsimp [q]
    rw [pow2_cast_nat f.prec, ← pow2_add]
    congr 1
    omega
  have hqhalf : q * halfRat = pow2 (f.emax - (f.prec : Int)) := by
    dsimp [q]
    rw [← pow2_neg_one, ← pow2_add]
    congr 1
    omega
  have hdist : q * (((2 ^ f.prec : Nat) : Rat) - halfRat) =
      q * ((2 ^ f.prec : Nat) : Rat) - q * halfRat := by
    have : ((2 ^ f.prec : Nat) : Rat) - halfRat =
        ((2 ^ f.prec : Nat) : Rat) + (-halfRat) := by grind
    rw [this, Rat.mul_add, Rat.mul_neg]
    grind
  rw [hdist, hq2, hqhalf]

theorem half_lt_one : halfRat < (1 : Rat) := by
  have hh := halfRat_add_half
  have hp := halfRat_pos
  grind

theorem two_pow_pred_gt_half (n : Nat) (hn : 2 ≤ n) :
    halfRat < ((2 ^ (n - 1) : Nat) : Rat) := by
  have hge : 2 ≤ 2 ^ (n - 1) := by
    have h1 : 2 ^ (n - 1) = 2 * 2 ^ (n - 2) := by
      rw [show n - 1 = (n - 2) + 1 by omega, Nat.pow_succ']
    rw [h1]
    have hp := two_pow_pos (n - 2)
    omega
  have hgeR : (2 : Rat) ≤ ((2 ^ (n - 1) : Nat) : Rat) :=
    Rat.natCast_le_natCast.mpr hge
  have h1 : (1 : Rat) ≤ ((2 ^ (n - 1) : Nat) : Rat) :=
    Rat.le_trans (by decide : (1 : Rat) ≤ 2) hgeR
  exact rat_lt_of_lt_le half_lt_one h1

theorem pow2_emax_lt_overflowThreshold (f : FloatFormat) (hprec : 2 ≤ f.prec) :
    pow2 f.emax < overflowThreshold f := by
  rw [overflowThreshold_eq f (by omega)]
  let q := pow2 (f.emax - ((f.prec : Int) - 1))
  have hqpos : 0 < q := pow2_pos _
  have hpowSplit : pow2 f.emax = q * ((2 ^ (f.prec - 1) : Nat) : Rat) := by
    dsimp [q]
    rw [pow2_cast_nat (f.prec - 1), ← pow2_add]
    congr 1
    omega
  have hpowsplit : (2 ^ f.prec : Nat) = 2 * 2 ^ (f.prec - 1) :=
    two_pow_eq_mul f.prec (by omega)
  have hltHalf : halfRat < ((2 ^ (f.prec - 1) : Nat) : Rat) :=
    two_pow_pred_gt_half f.prec hprec
  have hcompare : ((2 ^ (f.prec - 1) : Nat) : Rat) <
      ((2 ^ f.prec : Nat) : Rat) - halfRat := by
    rw [hpowsplit]
    have hcast : (((2 * 2 ^ (f.prec - 1) : Nat)) : Rat) =
        (2 : Rat) * ((2 ^ (f.prec - 1) : Nat) : Rat) := by
      simpa using (Rat.natCast_mul 2 (2 ^ (f.prec - 1)))
    rw [hcast]
    grind
  rw [hpowSplit]
  exact Rat.mul_lt_mul_of_pos_left hcompare hqpos

theorem rat_lt_trans {a b c : Rat} (h1 : a < b) (h2 : b < c) : a < c :=
  rat_lt_of_lt_le h1 (Rat.le_of_lt h2)

theorem rat_lt_of_le_lt {a b c : Rat} (h1 : a ≤ b) (h2 : b < c) : a < c := by
  by_cases hab : a = b
  · subst hab; exact h2
  · exact rat_lt_of_lt_le (Rat.lt_of_le_of_ne h1 hab) (Rat.le_of_lt h2)

theorem overflowThreshold_pos (f : FloatFormat) (hprec : 2 ≤ f.prec) :
    0 < overflowThreshold f := by
  have h := pow2_emax_lt_overflowThreshold f hprec
  have hp := pow2_pos f.emax
  exact rat_lt_trans hp h

theorem pow2_emin_lt_overflowThreshold (f : FloatFormat) (hprec : 2 ≤ f.prec)
    (hemax : 1 ≤ f.emax) :
    pow2 f.emax < overflowThreshold f :=
  pow2_emax_lt_overflowThreshold f hprec


theorem FVal.finite_toRat_pos {m : Nat} {e : Int} (hm : 1 ≤ m) :
    0 < (FVal.finite false m e).toRat := by
  have hmpos : (0 : Rat) < (m : Rat) := (Rat.natCast_pos).2 (by omega)
  have hp := pow2_pos e
  have h := Rat.mul_pos hmpos hp
  simpa [FVal.toRat] using h

theorem FVal.finite_toRat_neg {m : Nat} {e : Int} (hm : 1 ≤ m) :
    (FVal.finite true m e).toRat < 0 := by
  have hmpos : (0 : Rat) < (m : Rat) := (Rat.natCast_pos).2 (by omega)
  have hp := pow2_pos e
  have hpos := Rat.mul_pos hmpos hp
  have hneg : -((m : Nat) : Rat) * pow2 e < 0 := by
    rw [Rat.neg_mul]
    grind
  simpa [FVal.toRat] using hneg

theorem nat_mul_pow2_contra {prec : Nat} (hprec : 1 ≤ prec) {m1 m2 d : Nat}
    (hd : 1 ≤ d) (hm1lt : m1 < 2 ^ prec) (hm2ge : 2 ^ (prec - 1) ≤ m2)
    (h : m1 = m2 * 2 ^ d) : False := by
  have hpowge : 2 ≤ 2 ^ d := by
    have : d = (d - 1) + 1 := by omega
    rw [this, Nat.pow_succ', Nat.mul_comm]
    have hp := two_pow_pos (d - 1)
    omega
  have h2prec : 2 ^ prec = 2 * 2 ^ (prec - 1) := two_pow_eq_mul prec hprec
  have hge1 : 2 ^ prec ≤ m2 * 2 := by
    rw [h2prec]
    have hm := Nat.mul_le_mul_left 2 hm2ge
    simpa [Nat.mul_comm] using hm
  have hge2 : m2 * 2 ≤ m2 * 2 ^ d := Nat.mul_le_mul_left m2 hpowge
  have hle : 2 ^ prec ≤ m1 := by
    rw [h]
    exact Nat.le_trans hge1 hge2
  omega

theorem FVal.finite_eq_of_toRat_eq {f : FloatFormat} (hprec : 1 ≤ f.prec)
    {neg1 neg2 : Bool} {m1 m2 : Nat} {e1 e2 : Int}
    (h1 : (FVal.finite neg1 m1 e1).Representable f)
    (h2 : (FVal.finite neg2 m2 e2).Representable f)
    (heq : (FVal.finite neg1 m1 e1).toRat = (FVal.finite neg2 m2 e2).toRat) :
    neg1 = neg2 ∧ m1 = m2 ∧ e1 = e2 := by
  simp only [FVal.Representable] at h1 h2
  rcases h1 with ⟨hm1, hm1lt, he1min, he1max, hnorm1⟩
  rcases h2 with ⟨hm2, hm2lt, he2min, he2max, hnorm2⟩
  have hsign : neg1 = neg2 := by
    cases neg1 <;> cases neg2
    · rfl
    · exfalso
      have hp := FVal.finite_toRat_pos (m := m1) (e := e1) hm1
      have hn := FVal.finite_toRat_neg (m := m2) (e := e2) hm2
      rw [heq] at hp
      grind
    · exfalso
      have hp := FVal.finite_toRat_pos (m := m2) (e := e2) hm2
      have hn := FVal.finite_toRat_neg (m := m1) (e := e1) hm1
      rw [← heq] at hp
      grind
    · rfl
  subst hsign
  have hmulEq : ((m1 : Nat) : Rat) * pow2 e1 = ((m2 : Nat) : Rat) * pow2 e2 := by
    cases neg1
    · simpa [FVal.toRat] using heq
    · have h := congrArg Neg.neg heq
      simp [FVal.toRat, Rat.neg_mul] at h ⊢
      exact h
  have hexp : e1 = e2 := by
    by_cases hEq : e1 = e2
    · exact hEq
    · exfalso
      have hcases : e1 < e2 ∨ e2 < e1 := by omega
      rcases hcases with hlt | hgt
      · have hdpos : 0 ≤ e2 - e1 := by omega
        have hdge : 1 ≤ e2 - e1 := by omega
        have hto : ((e2 - e1).toNat : Int) = e2 - e1 := Int.toNat_of_nonneg hdpos
        have hpowNat : pow2 (e2 - e1) = ((2 ^ (e2 - e1).toNat : Nat) : Rat) := by
          rw [← hto]
          exact (pow2_cast_nat _).symm
        have h' : ((m1 : Nat) : Rat) * pow2 e1 =
            (((m2 : Nat) : Rat) * pow2 (e2 - e1)) * pow2 e1 := by
          calc
            ((m1 : Nat) : Rat) * pow2 e1 = ((m2 : Nat) : Rat) * pow2 e2 := hmulEq
            _ = ((m2 : Nat) : Rat) * (pow2 e1 * pow2 (e2 - e1)) := by
                  rw [pow2_add_sub (a := e1) (b := e2) (by omega)]
            _ = (((m2 : Nat) : Rat) * pow2 e1) * pow2 (e2 - e1) := by
                  rw [← Rat.mul_assoc]
            _ = (pow2 e1 * ((m2 : Nat) : Rat)) * pow2 (e2 - e1) := by
                  rw [Rat.mul_comm ((m2 : Nat) : Rat) (pow2 e1)]
            _ = pow2 e1 * (((m2 : Nat) : Rat) * pow2 (e2 - e1)) := by
                  rw [Rat.mul_assoc]
            _ = (((m2 : Nat) : Rat) * pow2 (e2 - e1)) * pow2 e1 := by
                  rw [Rat.mul_comm]
        have hmulR : ((m1 : Nat) : Rat) = ((m2 : Nat) : Rat) * pow2 (e2 - e1) :=
          rat_mul_right_cancel_pos (pow2_pos e1) h'
        have hnatR : ((m1 : Nat) : Rat) = ((m2 * 2 ^ (e2 - e1).toNat : Nat) : Rat) := by
          rw [hmulR, hpowNat, Rat.natCast_mul]
        have hnat : m1 = m2 * 2 ^ (e2 - e1).toNat := Rat.natCast_inj.mp hnatR
        have hdNat : 1 ≤ (e2 - e1).toNat := by omega
        have hm2ge : 2 ^ (f.prec - 1) ≤ m2 := by
          rcases hnorm2 with hz | hge
          · omega
          · exact hge
        exact nat_mul_pow2_contra hprec hdNat hm1lt hm2ge hnat
      · have hdpos : 0 ≤ e1 - e2 := by omega
        have hdge : 1 ≤ e1 - e2 := by omega
        have hto : ((e1 - e2).toNat : Int) = e1 - e2 := Int.toNat_of_nonneg hdpos
        have hpowNat : pow2 (e1 - e2) = ((2 ^ (e1 - e2).toNat : Nat) : Rat) := by
          rw [← hto]
          exact (pow2_cast_nat _).symm
        have h' : ((m2 : Nat) : Rat) * pow2 e2 =
            (((m1 : Nat) : Rat) * pow2 (e1 - e2)) * pow2 e2 := by
          rw [← hmulEq]
          calc
            ((m1 : Nat) : Rat) * pow2 e1 =
                ((m1 : Nat) : Rat) * (pow2 e2 * pow2 (e1 - e2)) := by
                  rw [pow2_add_sub (a := e2) (b := e1) (by omega)]
            _ = (((m1 : Nat) : Rat) * pow2 e2) * pow2 (e1 - e2) := by
                  rw [← Rat.mul_assoc]
            _ = (pow2 e2 * ((m1 : Nat) : Rat)) * pow2 (e1 - e2) := by
                  rw [Rat.mul_comm ((m1 : Nat) : Rat) (pow2 e2)]
            _ = pow2 e2 * (((m1 : Nat) : Rat) * pow2 (e1 - e2)) := by
                  rw [Rat.mul_assoc]
            _ = (((m1 : Nat) : Rat) * pow2 (e1 - e2)) * pow2 e2 := by
                  rw [Rat.mul_comm]
        have hmulR : ((m2 : Nat) : Rat) = ((m1 : Nat) : Rat) * pow2 (e1 - e2) :=
          rat_mul_right_cancel_pos (pow2_pos e2) h'
        have hnatR : ((m2 : Nat) : Rat) = ((m1 * 2 ^ (e1 - e2).toNat : Nat) : Rat) := by
          rw [hmulR, hpowNat, Rat.natCast_mul]
        have hnat : m2 = m1 * 2 ^ (e1 - e2).toNat := Rat.natCast_inj.mp hnatR
        have hdNat : 1 ≤ (e1 - e2).toNat := by omega
        have hm1ge : 2 ^ (f.prec - 1) ≤ m1 := by
          rcases hnorm1 with hz | hge
          · omega
          · exact hge
        exact nat_mul_pow2_contra hprec hdNat hm2lt hm1ge hnat
  rw [← hexp] at hmulEq
  have hmreq : ((m1 : Nat) : Rat) = ((m2 : Nat) : Rat) := by
    exact rat_mul_right_cancel_pos (pow2_pos e1) hmulEq
  have hm : m1 = m2 := Rat.natCast_inj.mp hmreq
  exact ⟨rfl, hm, hexp⟩

theorem FVal.finiteRepresentable_components {f : FloatFormat} {neg : Bool} {m : Nat} {e : Int}
    (h : (FVal.finite neg m e).FiniteRepresentable f) :
    1 ≤ m ∧ m < 2 ^ f.prec ∧ f.minSubExp ≤ e ∧ e ≤ f.maxNormExp ∧
      (e = f.minSubExp ∨ 2 ^ (f.prec - 1) ≤ m) := by
  simpa [FVal.FiniteRepresentable, FVal.Representable, FVal.isFinite] using h

theorem FVal.zero_finiteRepresentable (f : FloatFormat) (neg : Bool) :
    (FVal.zero neg).FiniteRepresentable f := by
  simp [FVal.FiniteRepresentable, FVal.Representable, FVal.isFinite]

theorem FVal.inf_not_finiteRepresentable (f : FloatFormat) (neg : Bool) :
    ¬ (FVal.inf neg).FiniteRepresentable f := by
  simp [FVal.FiniteRepresentable, FVal.Representable, FVal.isFinite]

theorem nat_mod_two_eq_zero_of_int_even {m : Nat} (h : ((m : Int) % 2) = 0) :
    m % 2 = 0 := by
  have hcast : ((m % 2 : Nat) : Int) = 0 := by
    rw [Int.natCast_emod]
    simpa using h
  exact Int.natCast_eq_zero.mp hcast

theorem FVal.lsbOdd_finite_eq_false {neg : Bool} {m : Nat} {e : Int}
    (h : m % 2 = 0) : (FVal.finite neg m e).lsbOdd = false := by
  unfold FVal.lsbOdd
  simp [h]

theorem two_pow_even_mod_two (n : Nat) (hn : 1 ≤ n) : (2 ^ n) % 2 = 0 := by
  rw [two_pow_eq_mul n hn, Nat.mul_comm, Nat.mul_mod_left]

theorem FVal.lsbOdd_two_pow_mant_false {neg : Bool} {prec : Nat} {e : Int}
    (hprec : 2 ≤ prec) :
    (FVal.finite neg (2 ^ (prec - 1)) e).lsbOdd = false := by
  apply FVal.lsbOdd_finite_eq_false
  exact two_pow_even_mod_two (prec - 1) (by omega)

theorem pow2_emin_eq_minSubExp (f : FloatFormat) :
    pow2 f.emin = pow2 f.minSubExp * pow2 ((f.prec : Int) - 1) := by
  rw [← pow2_add]
  congr 1
  simp only [FloatFormat.emin, FloatFormat.minSubExp]
  omega

theorem pow2_emin_eq_minSubExp_cast (f : FloatFormat) (hprec : 1 ≤ f.prec) :
    pow2 f.emin = pow2 f.minSubExp * ((2 ^ (f.prec - 1) : Nat) : Rat) := by
  rw [pow2_emin_eq_minSubExp]
  have harg : ((f.prec : Int) - 1) = ((f.prec - 1 : Nat) : Int) := by
    simpa using (Int.natCast_sub (n := 1) (m := f.prec) hprec).symm
  rw [harg, pow2_cast_nat]

theorem rat_div_pos {a b : Rat} (ha : 0 < a) (hb : 0 < b) : 0 < a / b := by
  rw [Rat.div_def]
  exact Rat.mul_pos ha (Rat.inv_pos.mpr hb)

theorem le_div_of_le_mul {a b c : Rat} (hb : 0 < b) (h : a * b ≤ c) :
    a ≤ c / b := le_div_of_mul_le hb h

theorem div_lt_of_lt_mul {a b c : Rat} (hb : 0 < b) (h : a < c * b) :
    a / b < c := by
  rw [Rat.div_lt_iff hb]
  simpa [Rat.mul_comm] using h

theorem lt_div_of_mul_lt {a b c : Rat} (hb : 0 < b) (h : a * b < c) :
    a < c / b := by
  rw [Rat.lt_div_iff hb]
  simpa [Rat.mul_comm] using h

theorem FVal.finiteRepresentable_abs_le_of_exp_lt {f : FloatFormat} {v : FVal}
    (hv : v.FiniteRepresentable f) {d : Int}
    (he : ∀ neg m e, v = .finite neg m e → e < d) :
    ratAbs v.toRat ≤ ((2 ^ f.prec - 1 : Nat) : Rat) * pow2 (d - 1) := by
  have hcoef_nonneg : (0 : Rat) ≤ ((2 ^ f.prec - 1 : Nat) : Rat) := by
    have hnonneg : (0 : Nat) ≤ 2 ^ f.prec - 1 := by
      have := Nat.one_le_two_pow (n := f.prec)
      omega
    exact Rat.natCast_le_natCast.mpr hnonneg
  have hright_nonneg : (0 : Rat) ≤ pow2 (d - 1) := Rat.le_of_lt (pow2_pos _)
  cases v with
  | zero n =>
      simp only [FVal.toRat]
      unfold ratAbs
      simp
      exact Rat.mul_nonneg hcoef_nonneg hright_nonneg
  | inf n => simp [FVal.FiniteRepresentable, FVal.isFinite] at hv
  | finite neg m e =>
      have hlt : e < d := he neg m e rfl
      have hrep := hv.1
      simp only [FVal.Representable] at hrep
      rcases hrep with ⟨hm1, hmlt, hleMin, hleMax, hnorm⟩
      have hmpos : (0 : Rat) < (m : Rat) := (Rat.natCast_pos).2 (by omega)
      have hp_pos : (0 : Rat) < pow2 e := pow2_pos e
      have hprod_nonneg : (0 : Rat) ≤ (m : Rat) * pow2 e :=
        Rat.le_of_lt (Rat.mul_pos hmpos hp_pos)
      have hm_le_nat : m ≤ 2 ^ f.prec - 1 := by omega
      have hm_le : ((m : Nat) : Rat) ≤ ((2 ^ f.prec - 1 : Nat) : Rat) :=
        Rat.natCast_le_natCast.mpr hm_le_nat
      have hp_le : pow2 e ≤ pow2 (d - 1) := pow2_mono (by omega)
      have step1 : ((m : Nat) : Rat) * pow2 e ≤
          ((2 ^ f.prec - 1 : Nat) : Rat) * pow2 e :=
        Rat.mul_le_mul_of_nonneg_right hm_le (Rat.le_of_lt hp_pos)
      have step2 : ((2 ^ f.prec - 1 : Nat) : Rat) * pow2 e ≤
          ((2 ^ f.prec - 1 : Nat) : Rat) * pow2 (d - 1) :=
        Rat.mul_le_mul_of_nonneg_left hp_le hcoef_nonneg
      have hval_abs : ratAbs (FVal.finite neg m e).toRat = (m : Rat) * pow2 e := by
        cases neg
        · simp [FVal.toRat]
          exact ratAbs_of_nonneg hprod_nonneg
        · change ratAbs ((-((m : Nat) : Rat)) * pow2 e) = ((m : Nat) : Rat) * pow2 e
          rw [Rat.neg_mul, ratAbs_neg]
          exact ratAbs_of_nonneg hprod_nonneg
      rw [hval_abs]
      exact Rat.le_trans step1 step2

theorem roundMagnitude_eq_subnormal (f : FloatFormat) (x : Rat)
    (hklt : floorLog2 x < f.emin) :
    roundMagnitude f x false =
      (let q := pow2 f.minSubExp
       let m := roundEvenInt (x / q)
       if m = 0 then .zero false else .finite false m.toNat f.minSubExp) := by
  unfold roundMagnitude roundMagnitudeShape
  dsimp only
  rw [if_pos hklt]
  by_cases hm : roundEvenInt (x / pow2 f.minSubExp) = 0
  · simp [hm, MagVal.toFVal]
  · simp [hm, MagVal.toFVal]

theorem roundMagnitude_eq_overflow (f : FloatFormat) (x : Rat)
    (hems : 1 ≤ f.emax) (hkgt : floorLog2 x > f.emax) :
    roundMagnitude f x false = .inf false := by
  unfold roundMagnitude roundMagnitudeShape
  dsimp only
  by_cases hlt : floorLog2 x < f.emin
  · rw [if_pos hlt]
    exfalso
    have hem : f.emin < f.emax := by
      unfold FloatFormat.emin
      omega
    omega
  · rw [if_neg hlt, if_pos hkgt]
    rfl

theorem roundMagnitude_eq_normal_inf (f : FloatFormat) (x : Rat)
    (hnotlt : ¬ floorLog2 x < f.emin)
    (hnotgt : ¬ floorLog2 x > f.emax)
    (hm : roundEvenInt (x / pow2 (floorLog2 x - ((f.prec : Int) - 1))) =
      ((2 ^ f.prec : Nat) : Int))
    (hk : floorLog2 x = f.emax) :
    roundMagnitude f x false = .inf false := by
  unfold roundMagnitude roundMagnitudeShape
  dsimp only
  rw [if_neg hnotlt, if_neg hnotgt, if_pos hm, if_pos hk]
  rfl

theorem roundMagnitude_eq_normal_shift (f : FloatFormat) (x : Rat)
    (hnotlt : ¬ floorLog2 x < f.emin)
    (hnotgt : ¬ floorLog2 x > f.emax)
    (hm : roundEvenInt (x / pow2 (floorLog2 x - ((f.prec : Int) - 1))) =
      ((2 ^ f.prec : Nat) : Int))
    (hk : ¬ floorLog2 x = f.emax) :
    roundMagnitude f x false =
      .finite false (2 ^ (f.prec - 1)) (floorLog2 x + 1 - ((f.prec : Int) - 1)) := by
  unfold roundMagnitude roundMagnitudeShape
  dsimp only
  rw [if_neg hnotlt, if_neg hnotgt, if_pos hm, if_neg hk]
  rfl

theorem roundMagnitude_eq_normal_finite (f : FloatFormat) (x : Rat)
    (hnotlt : ¬ floorLog2 x < f.emin)
    (hnotgt : ¬ floorLog2 x > f.emax)
    (hm : ¬ roundEvenInt (x / pow2 (floorLog2 x - ((f.prec : Int) - 1))) =
      ((2 ^ f.prec : Nat) : Int)) :
    roundMagnitude f x false =
      .finite false
        (roundEvenInt (x / pow2 (floorLog2 x - ((f.prec : Int) - 1)))).toNat
        (floorLog2 x - ((f.prec : Int) - 1)) := by
  unfold roundMagnitude roundMagnitudeShape
  dsimp only
  rw [if_neg hnotlt, if_neg hnotgt, if_neg hm]
  rfl

theorem roundMagnitude_subnormal_spec (f : FloatFormat)
    (hprec : 2 ≤ f.prec) (hems : 1 ≤ f.emax)
    {x : Rat} (hx : 0 < x) (hklt : floorLog2 x < f.emin) :
    x < overflowThreshold f ∧
    (roundMagnitude f x false).FiniteRepresentable f ∧
    (roundMagnitude f x false).SignMatches false ∧
    (∀ s : FVal, s.FiniteRepresentable f →
      ratDist x (roundMagnitude f x false).toRat ≤ ratDist x s.toRat) ∧
    (∀ s : FVal, s.FiniteRepresentable f →
      ratDist x (roundMagnitude f x false).toRat = ratDist x s.toRat →
      s ≠ roundMagnitude f x false →
      (roundMagnitude f x false).lsbOdd = false) := by
  let q : Rat := pow2 f.minSubExp
  let m : Int := roundEvenInt (x / q)
  have hqpos : 0 < q := pow2_pos f.minSubExp
  have hshape : roundMagnitude f x false =
      if m = 0 then .zero false else .finite false m.toNat f.minSubExp :=
    roundMagnitude_eq_subnormal f x hklt
  have hprec1 : 1 ≤ f.prec := by omega
  have hminmax : f.minSubExp ≤ f.maxNormExp := by
    unfold FloatFormat.minSubExp FloatFormat.maxNormExp FloatFormat.emin
    omega
  -- overflow does not happen
  have hx_lt_emin : x < pow2 f.emin := by
    have hkplus : floorLog2 x + 1 ≤ f.emin := by omega
    exact rat_lt_of_lt_le (floorLog2_spec hx).2 (pow2_mono hkplus)
  have hx_lt_qcast : x < q * ((2 ^ (f.prec - 1) : Nat) : Rat) := by
    have h := hx_lt_emin
    rw [pow2_emin_eq_minSubExp_cast f hprec1] at h
    simpa [q] using h
  have hx_lt_noov : x < overflowThreshold f := by
    have hemaxpow : pow2 f.emax < overflowThreshold f :=
      pow2_emax_lt_overflowThreshold f hprec
    have hxle : x ≤ pow2 f.emax := by
      have hkplus : floorLog2 x + 1 ≤ f.emax := by
        have hemin_le_emax : f.emin < f.emax := by
          unfold FloatFormat.emin
          omega
        omega
      exact Rat.le_of_lt (rat_lt_of_lt_le (floorLog2_spec hx).2 (pow2_mono hkplus))
    exact rat_lt_of_le_lt hxle hemaxpow
  -- bounds on m
  have harg : ((f.prec : Int) - 1) = ((f.prec - 1 : Nat) : Int) := by
    simpa using (Int.natCast_sub (n := 1) (m := f.prec) hprec1).symm
  have hpow_cast : pow2 ((f.prec : Int) - 1) = ((2 ^ (f.prec - 1) : Nat) : Rat) := by
    rw [harg, ← pow2_cast_nat]
  have hxq_lt_cast : x / q < ((2 ^ (f.prec - 1) : Nat) : Rat) := by
    apply div_lt_of_lt_mul hqpos
    simpa [Rat.mul_comm] using hx_lt_qcast
  have hxqpos : 0 < x / q := rat_div_pos hx hqpos
  have hm_nonneg : 0 ≤ m := roundEvenInt_nonneg (Rat.le_of_lt hxqpos)
  have hm_le : m ≤ ((2 ^ (f.prec - 1) : Nat) : Int) :=
    roundEvenInt_le_of_lt hxq_lt_cast
  have hpowlt_nat : 2 ^ (f.prec - 1) < 2 ^ f.prec := by
    have h2 := two_pow_eq_mul f.prec hprec1
    have hp := two_pow_pos (f.prec - 1)
    rw [h2]
    omega
  have hpowlt_int : ((2 ^ (f.prec - 1) : Nat) : Int) < ((2 ^ f.prec : Nat) : Int) := by
    exact Int.ofNat_lt.mpr hpowlt_nat
  have hm_lt_prec : m < ((2 ^ f.prec : Nat) : Int) := by omega
  -- representability
  have hrepr : (roundMagnitude f x false).FiniteRepresentable f := by
    by_cases hm0 : m = 0
    · rw [hshape, if_pos hm0]
      exact FVal.zero_finiteRepresentable f false
    · rw [hshape, if_neg hm0]
      have hmpos : 0 < m := by omega
      have hto : (m.toNat : Int) = m := Int.toNat_of_nonneg hm_nonneg
      have h1 : 1 ≤ m.toNat := by omega
      have h2 : m.toNat < 2 ^ f.prec := by omega
      refine ⟨?_, rfl⟩
      change 1 ≤ m.toNat ∧ m.toNat < 2 ^ f.prec ∧
        f.minSubExp ≤ f.minSubExp ∧ f.minSubExp ≤ f.maxNormExp ∧
        (f.minSubExp = f.minSubExp ∨ 2 ^ (f.prec - 1) ≤ m.toNat)
      exact ⟨h1, h2, Int.le_refl _, hminmax, Or.inl rfl⟩
  have hsign : (roundMagnitude f x false).SignMatches false := by
    by_cases hm0 : m = 0
    · rw [hshape, if_pos hm0]; rfl
    · rw [hshape, if_neg hm0]; rfl
  -- arbitrary finite-representable s is an integer multiple of q
  have hmult : ∀ s : FVal, s.FiniteRepresentable f →
      ∃ M : Int, s.toRat = (M : Rat) * q := by
    intro s hs
    cases s with
    | zero n => exact ⟨0, by simp [FVal.toRat]⟩
    | inf n => exact (FVal.inf_not_finiteRepresentable f n hs).elim
    | finite neg m' e' =>
        have hcomp := FVal.finiteRepresentable_components hs
        have hmin : f.minSubExp ≤ e' := hcomp.2.2.1
        apply FVal.finiteRepresentable_toRat_multiple
          (v := FVal.finite neg m' e') hs (d := f.minSubExp)
        intro neg0 m0 e0 hv
        cases hv
        exact hmin
  -- r.toRat = m * q
  have hrat_r : (roundMagnitude f x false).toRat = ((m : Int) : Rat) * q := by
    by_cases hm0 : m = 0
    · rw [hshape, if_pos hm0]
      simp [FVal.toRat, hm0]
    · have hmpos : 0 < m := by omega
      have hto : (m.toNat : Int) = m := Int.toNat_of_nonneg hm_nonneg
      have hcastRat : ((m.toNat : Nat) : Rat) = ((m : Int) : Rat) := by
        rw [← Rat.intCast_natCast (m.toNat)]
        congr 1
      rw [hshape, if_neg hm0]
      change ((m.toNat : Nat) : Rat) * pow2 f.minSubExp = ((m : Int) : Rat) * q
      rw [hcastRat]
  have hnearest : ∀ s : FVal, s.FiniteRepresentable f →
      ratDist x (roundMagnitude f x false).toRat ≤ ratDist x s.toRat := by
    intro s hs
    obtain ⟨M, hM⟩ := hmult s hs
    have hbase := ratDist_roundEvenInt_scaled_nearest q x hqpos M
    have hbase' : ratDist x (((m : Int) : Rat) * q) ≤ ratDist x ((M : Rat) * q) := hbase
    rw [hrat_r, hM]
    exact hbase'
  have htie : ∀ s : FVal, s.FiniteRepresentable f →
      ratDist x (roundMagnitude f x false).toRat = ratDist x s.toRat →
      s ≠ roundMagnitude f x false →
      (roundMagnitude f x false).lsbOdd = false := by
    intro s hs hd hne
    by_cases hm0 : m = 0
    · rw [hshape, if_pos hm0]
      rfl
    · obtain ⟨M, hM⟩ := hmult s hs
      have hdscaled : ratDist x (((m : Int) : Rat) * q) = ratDist x ((M : Rat) * q) := by
        rw [← hrat_r, ← hM]
        exact hd
      by_cases hMm : M = m
      · exfalso
        apply hne
        have hseq : s.toRat = (roundMagnitude f x false).toRat := by
          rw [hM, hrat_r, hMm]
        cases s with
        | zero n =>
            have hmpos : 0 < m := by omega
            have hmposRat : (0 : Rat) < ((m : Int) : Rat) := by
              have h1 := (Rat.intCast_lt_intCast (a := 0) (b := m)).2 hmpos
              simpa using h1
            have hprod : (0 : Rat) < ((m : Int) : Rat) * q := Rat.mul_pos hmposRat hqpos
            rw [FVal.toRat] at hseq
            rw [hrat_r] at hseq
            grind
        | inf n => exact (FVal.inf_not_finiteRepresentable f n hs).elim
        | finite neg m' e' =>
            have hr_fin_repr : (FVal.finite false m.toNat f.minSubExp).FiniteRepresentable f := by
              have h2 : m.toNat < 2 ^ f.prec := by omega
              have h1 : 1 ≤ m.toNat := by omega
              have hto : (m.toNat : Int) = m := Int.toNat_of_nonneg hm_nonneg
              refine ⟨?_, rfl⟩
              change 1 ≤ m.toNat ∧ m.toNat < 2 ^ f.prec ∧
                f.minSubExp ≤ f.minSubExp ∧ f.minSubExp ≤ f.maxNormExp ∧
                (f.minSubExp = f.minSubExp ∨ 2 ^ (f.prec - 1) ≤ m.toNat)
              exact ⟨h1, h2, Int.le_refl _, hminmax, Or.inl rfl⟩
            have htoEq : (FVal.finite neg m' e').toRat =
                (FVal.finite false m.toNat f.minSubExp).toRat := by
              rw [hseq]
              exact congrArg FVal.toRat (by rw [hshape, if_neg hm0])
            have huniq := FVal.finite_eq_of_toRat_eq hprec1 hs.1 hr_fin_repr.1 htoEq
            rcases huniq with ⟨hneg, hmant, hexp⟩
            have hEqF : FVal.finite neg m' e' = FVal.finite false m.toNat f.minSubExp := by
              rw [hneg, hmant, hexp]
            have hrval : roundMagnitude f x false =
                .finite false m.toNat f.minSubExp := by rw [hshape, if_neg hm0]
            rw [hrval]
            exact hEqF
      · have hmeven : m % 2 = 0 := by
          apply roundEvenInt_scaled_tie q x hqpos M hdscaled
          intro h; exact hMm h
        have hmevenNat : m.toNat % 2 = 0 := by
          apply nat_mod_two_eq_zero_of_int_even (m := m.toNat)
          have hto : (m.toNat : Int) = m := Int.toNat_of_nonneg hm_nonneg
          rw [hto]
          exact hmeven
        rw [hshape, if_neg hm0]
        exact FVal.lsbOdd_finite_eq_false hmevenNat
  exact ⟨hx_lt_noov, hrepr, hsign, hnearest, htie⟩

theorem roundEvenInt_intCast (n : Int) : roundEvenInt (n : Rat) = n := by
  unfold roundEvenInt
  dsimp only
  rw [Rat.floor_intCast]
  have hzero : (n : Rat) - (n : Rat) = 0 := by grind
  rw [hzero, if_pos halfRat_pos]

theorem normal_finite_core (f : FloatFormat) (hprec : 2 ≤ f.prec)
    {x : Rat} (hx : 0 < x) (hk_ge : f.emin ≤ floorLog2 x)
    {r : FVal}
    (hRepr : r.FiniteRepresentable f)
    (hSign : r.SignMatches false)
    (hrToRat : r.toRat =
      ((roundEvenInt (x / pow2 (floorLog2 x - ((f.prec : Int) - 1))) : Int) : Rat) *
        pow2 (floorLog2 x - ((f.prec : Int) - 1)))
    (hrNonzero : r.toRat ≠ 0)
    (hlsbEven : roundEvenInt (x / pow2 (floorLog2 x - ((f.prec : Int) - 1))) % 2 = 0 →
      r.lsbOdd = false) :
    (∀ s : FVal, s.FiniteRepresentable f →
      ratDist x r.toRat ≤ ratDist x s.toRat) ∧
    (∀ s : FVal, s.FiniteRepresentable f →
      ratDist x r.toRat = ratDist x s.toRat → s ≠ r → r.lsbOdd = false) := by
  let k : Int := floorLog2 x
  let e : Int := k - ((f.prec : Int) - 1)
  let q : Rat := pow2 e
  let m : Int := roundEvenInt (x / q)
  have hk_eq : k = floorLog2 x := rfl
  have he_eq : e = floorLog2 x - ((f.prec : Int) - 1) := rfl
  have hq_eq : q = pow2 (floorLog2 x - ((f.prec : Int) - 1)) := rfl
  have hm_eq : m = roundEvenInt (x / pow2 (floorLog2 x - ((f.prec : Int) - 1))) := rfl
  have hqpos : 0 < q := pow2_pos e
  have hklo : pow2 k ≤ x := (floorLog2_spec hx).1
  have hprec1 : 1 ≤ f.prec := by omega
  have hqhalf_pos : 0 < pow2 (e - 1) := pow2_pos _
  have hhalf_q : halfRat * q = pow2 (e - 1) := by
    dsimp [q]
    rw [← pow2_neg_one, ← pow2_add]
    congr 1
    omega
  have hpow_cast : ((2 ^ f.prec : Nat) : Rat) = pow2 (f.prec : Int) := pow2_cast_nat f.prec
  have harg_pred : ((f.prec : Int) - 1) = ((f.prec - 1 : Nat) : Int) := by
    simpa using (Int.natCast_sub (n := 1) (m := f.prec) hprec1).symm
  have hpow_cast_pred : pow2 ((f.prec : Int) - 1) = ((2 ^ (f.prec - 1) : Nat) : Rat) := by
    rw [harg_pred]
    exact (pow2_cast_nat (f.prec - 1)).symm
  have hcoef_add : ((2 ^ f.prec - 1 : Nat) : Rat) + 1 = ((2 ^ f.prec : Nat) : Rat) := by
    have hnat : (2 ^ f.prec - 1) + 1 = 2 ^ f.prec := Nat.sub_add_cancel Nat.one_le_two_pow
    have hcast := congrArg (fun n : Nat => (n : Rat)) hnat
    rw [Rat.natCast_add] at hcast
    simpa using hcast
  have hprod_pow : ((2 ^ f.prec : Nat) : Rat) * pow2 (e - 1) = pow2 k := by
    rw [hpow_cast, ← pow2_add]
    congr 1
    omega
  have hbound_eq : ((2 ^ f.prec - 1 : Nat) : Rat) * pow2 (e - 1) =
      pow2 k - pow2 (e - 1) := by
    have hsum : ((2 ^ f.prec - 1 : Nat) : Rat) * pow2 (e - 1) + pow2 (e - 1) = pow2 k := by
      calc
        ((2 ^ f.prec - 1 : Nat) : Rat) * pow2 (e - 1) + pow2 (e - 1)
            = ((2 ^ f.prec - 1 : Nat) : Rat) * pow2 (e - 1) + 1 * pow2 (e - 1) := by
                rw [Rat.one_mul]
        _ = (((2 ^ f.prec - 1 : Nat) : Rat) + 1) * pow2 (e - 1) := by
                rw [← Rat.add_mul]
        _ = ((2 ^ f.prec : Nat) : Rat) * pow2 (e - 1) := by rw [hcoef_add]
        _ = pow2 k := hprod_pow
    grind
  have hrToRat' : r.toRat = ((m : Int) : Rat) * q := by
    rw [hm_eq, hq_eq]
    exact hrToRat
  have hgrid_near : ∀ n : Int,
      ratDist x r.toRat ≤ ratDist x ((n : Rat) * q) := by
    intro n
    rw [hrToRat']
    exact ratDist_roundEvenInt_scaled_nearest q x hqpos n
  have hr_dist_le : ratDist x r.toRat ≤ pow2 (e - 1) := by
    rw [hrToRat', ← hhalf_q]
    exact ratDist_roundEvenInt_scaled_le_half q x hqpos
  have hlower_bound : ∀ (s : FVal), s.FiniteRepresentable f →
      (∀ neg m' e', s = .finite neg m' e' → e' < e) →
      ratDist x r.toRat < ratDist x s.toRat := by
    intro s hs hlow
    have hb := FVal.finiteRepresentable_abs_le_of_exp_lt hs (d := e) hlow
    rw [hbound_eq] at hb
    have hxnonneg : 0 ≤ x := Rat.le_of_lt hx
    have hdist_ge : x - ratAbs s.toRat ≤ ratDist x s.toRat :=
      ratDist_ge_sub_ratAbs x s.toRat hxnonneg
    have hs_dist_ge : pow2 (e - 1) ≤ ratDist x s.toRat := by
      have h2 : x - ratAbs s.toRat ≥ pow2 (e - 1) := by
        have hx_ge : pow2 k ≤ x := hklo
        grind
      exact Rat.le_trans h2 hdist_ge
    by_cases hxeq : x = pow2 k
    · have hdiv : x / q = pow2 ((f.prec : Int) - 1) := by
        rw [hxeq]
        dsimp [q, e]
        rw [← pow2_sub]
        congr 1
        omega
      have hm_val : m = ((2 ^ (f.prec - 1) : Nat) : Int) := by
        rw [hm_eq, hdiv, hpow_cast_pred]
        exact roundEvenInt_intCast _
      have hr_eq_x : r.toRat = x := by
        rw [hrToRat', hm_val, hxeq]
        have hcastInt : (((2 ^ (f.prec - 1) : Nat) : Int) : Rat) =
            ((2 ^ (f.prec - 1) : Nat) : Rat) := by simp [Rat.intCast_natCast]
        rw [hcastInt]
        dsimp [q]
        rw [← hpow_cast_pred, ← pow2_add]
        congr 1
        dsimp [e]
        omega
      have hzero : ratDist x r.toRat = 0 := by
        rw [hr_eq_x]
        exact (ratDist_eq_zero_iff x x).2 rfl
      have hs_pos : 0 < ratDist x s.toRat :=
        rat_lt_of_lt_le hqhalf_pos hs_dist_ge
      rw [hzero]
      exact hs_pos
    · have hlt : pow2 k < x :=
        Rat.lt_of_le_of_ne hklo (by intro h; exact hxeq h.symm)
      have hdist_gt : pow2 (e - 1) < ratDist x s.toRat := by
        have h2 : pow2 (e - 1) < x - ratAbs s.toRat := by
          have hqhalf_pos' := hqhalf_pos
          grind
        exact rat_lt_of_lt_le h2 hdist_ge
      exact rat_lt_of_le_lt hr_dist_le hdist_gt
  constructor
  · intro s hs
    cases s with
    | zero n =>
        have hzero : (FVal.zero n).toRat = ((0 : Int) : Rat) * q := by
          simp [FVal.toRat]
        rw [hzero]
        exact hgrid_near 0
    | inf n => exact (FVal.inf_not_finiteRepresentable f n hs).elim
    | finite neg m' e' =>
        by_cases hee : e ≤ e'
        · have hefun : ∀ neg0 m0 e0, FVal.finite neg m' e' = .finite neg0 m0 e0 → e ≤ e0 := by
            intro neg0 m0 e0 hv
            cases hv
            exact hee
          obtain ⟨M, hM⟩ := FVal.finiteRepresentable_toRat_multiple
            (v := FVal.finite neg m' e') hs (d := e) hefun
          rw [hM]
          exact hgrid_near M
        · have hlow : ∀ neg0 m0 e0, FVal.finite neg m' e' = .finite neg0 m0 e0 → e0 < e := by
            intro neg0 m0 e0 hv
            cases hv
            omega
          exact Rat.le_of_lt (hlower_bound (FVal.finite neg m' e') hs hlow)
  · intro s hs hd hne
    cases s with
    | inf n => exact (FVal.inf_not_finiteRepresentable f n hs).elim
    | zero n =>
        have hzero : (FVal.zero n).toRat = ((0 : Int) : Rat) * q := by
          simp [FVal.toRat]
        have hdscaled : ratDist x (((m : Int) : Rat) * q) =
            ratDist x (((0 : Int) : Rat) * q) := by
          rw [← hrToRat', ← hzero]
          exact hd
        have hm_ne0 : (0 : Int) ≠ m := by
          intro h0
          apply hrNonzero
          rw [hrToRat']
          rw [← h0]
          simp
        have hmeven : m % 2 = 0 := by
          apply roundEvenInt_scaled_tie q x hqpos 0 hdscaled
          exact hm_ne0
        exact hlsbEven hmeven
    | finite neg m' e' =>
        by_cases hee : e ≤ e'
        · have hefun : ∀ neg0 m0 e0, FVal.finite neg m' e' = .finite neg0 m0 e0 → e ≤ e0 := by
            intro neg0 m0 e0 hv
            cases hv
            exact hee
          obtain ⟨M, hM⟩ := FVal.finiteRepresentable_toRat_multiple
            (v := FVal.finite neg m' e') hs (d := e) hefun
          have hdscaled : ratDist x (((m : Int) : Rat) * q) =
              ratDist x ((M : Rat) * q) := by
            rw [← hrToRat', ← hM]
            exact hd
          by_cases hMm : M = m
          · exfalso
            apply hne
            have hseq : (FVal.finite neg m' e').toRat = r.toRat := by
              rw [hM, hrToRat', hMm]
            cases r with
            | zero nr => exact (hrNonzero (by simp [FVal.toRat])).elim
            | inf nr => exact (FVal.inf_not_finiteRepresentable f nr hRepr).elim
            | finite nr mr er =>
                have htoEq : (FVal.finite neg m' e').toRat =
                    (FVal.finite nr mr er).toRat := hseq
                have huniq := FVal.finite_eq_of_toRat_eq hprec1
                  (f := f) (neg1 := neg) (neg2 := nr) (m1 := m') (m2 := mr)
                  (e1 := e') (e2 := er) hs.1 hRepr.1 htoEq
                rcases huniq with ⟨hneg, hmant, hexp⟩
                have hEq : FVal.finite neg m' e' = FVal.finite nr mr er := by
                  rw [hneg, hmant, hexp]
                exact hEq
          · have hmeven : m % 2 = 0 := by
              apply roundEvenInt_scaled_tie q x hqpos M hdscaled
              intro h
              exact hMm h
            exact hlsbEven hmeven
        · have hlow : ∀ neg0 m0 e0, FVal.finite neg m' e' = .finite neg0 m0 e0 → e0 < e := by
            intro neg0 m0 e0 hv
            cases hv
            omega
          have hstrict := hlower_bound (FVal.finite neg m' e') hs hlow
          exfalso
          rw [hd] at hstrict
          exact Rat.lt_irrefl hstrict

theorem roundMagnitude_normal_spec (f : FloatFormat)
    (hprec : 2 ≤ f.prec) (hems : 1 ≤ f.emax)
    {x : Rat} (hx : 0 < x)
    (hnotlt : ¬ floorLog2 x < f.emin)
    (hnotgt : ¬ floorLog2 x > f.emax) :
    (overflowThreshold f ≤ x → roundMagnitude f x false = .inf false) ∧
    (x < overflowThreshold f →
      (roundMagnitude f x false).FiniteRepresentable f ∧
      (roundMagnitude f x false).SignMatches false ∧
      (∀ s : FVal, s.FiniteRepresentable f →
        ratDist x (roundMagnitude f x false).toRat ≤ ratDist x s.toRat) ∧
      (∀ s : FVal, s.FiniteRepresentable f →
        ratDist x (roundMagnitude f x false).toRat = ratDist x s.toRat →
        s ≠ roundMagnitude f x false →
        (roundMagnitude f x false).lsbOdd = false)) := by
  let k : Int := floorLog2 x
  let e : Int := k - ((f.prec : Int) - 1)
  let q : Rat := pow2 e
  let m : Int := roundEvenInt (x / q)
  have hk_ge : f.emin ≤ k := by dsimp [k]; omega
  have hk_le : k ≤ f.emax := by dsimp [k]; omega
  have hprec1 : 1 ≤ f.prec := by omega
  have hklo : pow2 k ≤ x := (floorLog2_spec hx).1
  have hkhi : x < pow2 (k + 1) := (floorLog2_spec hx).2
  have hqpos : 0 < q := pow2_pos e
  have harg_pred : ((f.prec : Int) - 1) = ((f.prec - 1 : Nat) : Int) := by
    simpa using (Int.natCast_sub (n := 1) (m := f.prec) hprec1).symm
  have hpow_cast_prec : ((2 ^ f.prec : Nat) : Rat) = pow2 (f.prec : Int) :=
    pow2_cast_nat f.prec
  have hpow_cast_pred : pow2 ((f.prec : Int) - 1) = ((2 ^ (f.prec - 1) : Nat) : Rat) := by
    rw [harg_pred]
    exact (pow2_cast_nat (f.prec - 1)).symm
  have hm_eq : m = roundEvenInt (x / pow2 (floorLog2 x - ((f.prec : Int) - 1))) := rfl
  -- quotient bounds
  have hprod1 : pow2 ((f.prec : Int) - 1) * q = pow2 k := by
    dsimp [q, e]
    rw [← pow2_add]
    congr 1
    omega
  have hxq_ge_pow : pow2 ((f.prec : Int) - 1) ≤ x / q := by
    apply le_div_of_mul_le hqpos
    rw [hprod1]
    exact hklo
  have hxq_ge_cast : ((2 ^ (f.prec - 1) : Nat) : Rat) ≤ x / q := by
    rw [← hpow_cast_pred]
    exact hxq_ge_pow
  have hprod2 : pow2 (f.prec : Int) * q = pow2 (k + 1) := by
    dsimp [q, e]
    rw [← pow2_add]
    congr 1
    omega
  have hxq_lt_pow : x / q < pow2 (f.prec : Int) := by
    apply div_lt_of_lt_mul hqpos
    rw [hprod2]
    exact hkhi
  have hxq_lt_cast : x / q < ((2 ^ f.prec : Nat) : Rat) := by
    rw [hpow_cast_prec]
    exact hxq_lt_pow
  have hqpos' : 0 < q := hqpos
  have hm_ge : ((2 ^ (f.prec - 1) : Nat) : Int) ≤ m := by
    apply roundEvenInt_ge_of_le
    exact hxq_ge_cast
  have hm_le : m ≤ ((2 ^ f.prec : Nat) : Int) := by
    apply roundEvenInt_le_of_lt
    exact hxq_lt_cast
  have hm_nonneg : 0 ≤ m := by
    have hbase : (1 : Int) ≤ ((2 ^ (f.prec - 1) : Nat) : Int) := by
      have hnat : 1 ≤ 2 ^ (f.prec - 1) := Nat.one_le_two_pow
      exact Int.ofNat_le.mpr hnat
    omega
  have hcrit : m = ((2 ^ f.prec : Nat) : Int) ↔
      ((2 ^ f.prec : Nat) : Rat) - halfRat ≤ x / q := by
    dsimp [m, q]
    exact roundEvenInt_pow2_criterion (by omega) (x / pow2 e) (by
      dsimp [e] at hxq_lt_cast ⊢
      exact hxq_lt_cast)
  have hpow_half_lt : 2 ^ (f.prec - 1) < 2 ^ f.prec :=
    Nat.pow_lt_pow_right (by decide : 1 < 2) (by omega)
  have hpowlt_int : ((2 ^ (f.prec - 1) : Nat) : Int) < ((2 ^ f.prec : Nat) : Int) := by
    exact Int.ofNat_lt.mpr hpow_half_lt
  have hkm : k = floorLog2 x := rfl
  have hq_eq : q = pow2 (floorLog2 x - ((f.prec : Int) - 1)) := rfl
  have hth_eq_emax : k = f.emax →
      overflowThreshold f = q * (((2 ^ f.prec : Nat) : Rat) - halfRat) := by
    intro hke
    rw [overflowThreshold_eq f hprec1]
    dsimp [q, e]
    rw [hke]
  have hthreshold_gt_emax : pow2 f.emax < overflowThreshold f :=
    pow2_emax_lt_overflowThreshold f hprec
  -- facts if overflow condition holds
  have hover_to_inf : m = ((2 ^ f.prec : Nat) : Int) → k = f.emax →
      overflowThreshold f ≤ x := by
    intro hm2 hke
    have hgecrit : ((2 ^ f.prec : Nat) : Rat) - halfRat ≤ x / q :=
      (hcrit).1 hm2
    have hmul : (((2 ^ f.prec : Nat) : Rat) - halfRat) * q ≤ x := by
      have hqne : q ≠ 0 := (Rat.ne_of_lt hqpos).symm
      have h1 := Rat.mul_le_mul_of_nonneg_right hgecrit (Rat.le_of_lt hqpos)
      rw [Rat.div_mul_cancel hqne] at h1
      exact h1
    rw [hth_eq_emax hke, Rat.mul_comm]
    exact hmul
  have hfinite_not_overflow : ¬ (m = ((2 ^ f.prec : Nat) : Int) ∧ k = f.emax) →
      x < overflowThreshold f := by
    intro hnotboth
    by_cases hke : k = f.emax
    · have hmne : ¬ m = ((2 ^ f.prec : Nat) : Int) := by
        intro hm2; exact hnotboth ⟨hm2, hke⟩
      have hltcrit : x / q < ((2 ^ f.prec : Nat) : Rat) - halfRat := by
        have hnotge : ¬ ((2 ^ f.prec : Nat) : Rat) - halfRat ≤ x / q := by
          intro hge
          exact hmne ((hcrit).2 hge)
        exact Rat.not_le.mp hnotge
      have hmul : x < (((2 ^ f.prec : Nat) : Rat) - halfRat) * q :=
        (Rat.div_lt_iff hqpos).1 hltcrit
      rw [hth_eq_emax hke, Rat.mul_comm]
      exact hmul
    · have hklt : k < f.emax := by omega
      have hk1 : k + 1 ≤ f.emax := by omega
      have hxle : x < pow2 f.emax :=
        rat_lt_of_lt_le hkhi (pow2_mono hk1)
      exact rat_lt_trans hxle hthreshold_gt_emax
  -- shifted-normal case
  have shifted_finite : (¬ k = f.emax) → m = ((2 ^ f.prec : Nat) : Int) →
      x < overflowThreshold f ∧
      (roundMagnitude f x false) =
        .finite false (2 ^ (f.prec - 1)) (k + 1 - ((f.prec : Int) - 1)) ∧
      (roundMagnitude f x false).FiniteRepresentable f ∧
      (roundMagnitude f x false).SignMatches false ∧
      (∀ s : FVal, s.FiniteRepresentable f →
        ratDist x (roundMagnitude f x false).toRat ≤ ratDist x s.toRat) ∧
      (∀ s : FVal, s.FiniteRepresentable f →
        ratDist x (roundMagnitude f x false).toRat = ratDist x s.toRat →
        s ≠ roundMagnitude f x false →
        (roundMagnitude f x false).lsbOdd = false) := by
    intro hkne hm2
    have hklt : k < f.emax := by omega
    have hk1 : k + 1 ≤ f.emax := by omega
    have hxlt : x < overflowThreshold f := by
      have hxle : x < pow2 f.emax := rat_lt_of_lt_le hkhi (pow2_mono hk1)
      exact rat_lt_trans hxle hthreshold_gt_emax
    have hm2_shape : roundEvenInt (x / pow2 (floorLog2 x - ((f.prec : Int) - 1))) =
        ((2 ^ f.prec : Nat) : Int) := by
      dsimp [m, q, e] at hm2 ⊢
      exact hm2
    have hkne_shape : ¬ floorLog2 x = f.emax := by
      dsimp [k] at hkne
      exact hkne
    have hr_eq : roundMagnitude f x false =
        .finite false (2 ^ (f.prec - 1)) (floorLog2 x + 1 - ((f.prec : Int) - 1)) :=
      roundMagnitude_eq_normal_shift f x hnotlt hnotgt hm2_shape hkne_shape
    have hr_eq' : roundMagnitude f x false =
        .finite false (2 ^ (f.prec - 1)) (k + 1 - ((f.prec : Int) - 1)) := by
      simpa [k] using hr_eq
    have hrepr : (roundMagnitude f x false).FiniteRepresentable f := by
      rw [hr_eq']
      refine ⟨?_, rfl⟩
      change 1 ≤ 2 ^ (f.prec - 1) ∧ 2 ^ (f.prec - 1) < 2 ^ f.prec ∧
        f.minSubExp ≤ k + 1 - ((f.prec : Int) - 1) ∧
        k + 1 - ((f.prec : Int) - 1) ≤ f.maxNormExp ∧
        (k + 1 - ((f.prec : Int) - 1) = f.minSubExp ∨
          2 ^ (f.prec - 1) ≤ 2 ^ (f.prec - 1))
      refine ⟨Nat.one_le_two_pow, hpow_half_lt, ?_, ?_, Or.inr (Nat.le_refl _)⟩
      · unfold FloatFormat.minSubExp FloatFormat.emin at hk_ge ⊢
        omega
      · unfold FloatFormat.maxNormExp at hk_le ⊢
        omega
    have hsign : (roundMagnitude f x false).SignMatches false := by
      rw [hr_eq']
      rfl
    have htoN : ((m : Int) : Rat) = ((2 ^ f.prec : Nat) : Rat) := by
      rw [hm2]
      simp [Rat.intCast_natCast]
    have hrToRat_norm : (roundMagnitude f x false).toRat =
        ((m : Int) : Rat) * q := by
      rw [hr_eq']
      change ((2 ^ (f.prec - 1) : Nat) : Rat) *
          pow2 (k + 1 - ((f.prec : Int) - 1)) = ((m : Int) : Rat) * q
      rw [htoN, hpow_cast_prec, ← hpow_cast_pred]
      dsimp [q, e]
      calc
        pow2 ((f.prec : Int) - 1) * pow2 (k + 1 - ((f.prec : Int) - 1)) =
            pow2 (((f.prec : Int) - 1) + (k + 1 - ((f.prec : Int) - 1))) :=
              (pow2_add _ _).symm
        _ = pow2 ((f.prec : Int) + (k - ((f.prec : Int) - 1))) := by
              congr 1
              omega
        _ = pow2 (f.prec : Int) * pow2 (k - ((f.prec : Int) - 1)) :=
              pow2_add _ _
    have hnonzero : (roundMagnitude f x false).toRat ≠ 0 := by
      rw [hr_eq']
      exact FVal.finite_toRat_ne_zero (neg := false) (m := 2 ^ (f.prec - 1))
        (e := k + 1 - ((f.prec : Int) - 1)) Nat.one_le_two_pow
    have hcore_toRat : (roundMagnitude f x false).toRat =
        ((roundEvenInt (x / pow2 (floorLog2 x - ((f.prec : Int) - 1))) : Int) : Rat) *
          pow2 (floorLog2 x - ((f.prec : Int) - 1)) := by
      rw [← hm_eq, ← hq_eq]
      exact hrToRat_norm
    have hcore_lsbEven :
        roundEvenInt (x / pow2 (floorLog2 x - ((f.prec : Int) - 1))) % 2 = 0 →
        (roundMagnitude f x false).lsbOdd = false := by
      intro _
      rw [hr_eq']
      exact FVal.lsbOdd_two_pow_mant_false (neg := false)
        (prec := f.prec) (e := k + 1 - ((f.prec : Int) - 1)) hprec
    have hcore := normal_finite_core f hprec hx (by simpa [k] using hk_ge)
      hrepr hsign hcore_toRat hnonzero hcore_lsbEven
    exact ⟨hxlt, hr_eq', hrepr, hsign, hcore.1, hcore.2⟩
  -- ordinary normal finite case
  have ordinary_finite : ¬ m = ((2 ^ f.prec : Nat) : Int) →
      x < overflowThreshold f ∧
      (roundMagnitude f x false) = .finite false m.toNat e ∧
      (roundMagnitude f x false).FiniteRepresentable f ∧
      (roundMagnitude f x false).SignMatches false ∧
      (∀ s : FVal, s.FiniteRepresentable f →
        ratDist x (roundMagnitude f x false).toRat ≤ ratDist x s.toRat) ∧
      (∀ s : FVal, s.FiniteRepresentable f →
        ratDist x (roundMagnitude f x false).toRat = ratDist x s.toRat →
        s ≠ roundMagnitude f x false →
        (roundMagnitude f x false).lsbOdd = false) := by
    intro hmne
    have hxlt : x < overflowThreshold f :=
      hfinite_not_overflow (by intro h; exact hmne h.1)
    have hm2_shape : ¬ roundEvenInt (x / pow2 (floorLog2 x - ((f.prec : Int) - 1))) =
        ((2 ^ f.prec : Nat) : Int) := by
      intro h
      apply hmne
      rw [hm_eq]
      exact h
    have hr_eq := roundMagnitude_eq_normal_finite f x hnotlt hnotgt hm2_shape
    have hr_eq' : roundMagnitude f x false = .finite false m.toNat e := by
      simpa [k, m, e, q] using hr_eq
    have hm_lt : m < ((2 ^ f.prec : Nat) : Int) := by
      have hle := hm_le
      have hne := hmne
      omega
    have hto : (m.toNat : Int) = m := Int.toNat_of_nonneg hm_nonneg
    have hbase_int : (1 : Int) ≤ ((2 ^ (f.prec - 1) : Nat) : Int) :=
      Int.ofNat_le.mpr Nat.one_le_two_pow
    have hm_pos : 0 < m := by omega
    have h1 : 1 ≤ m.toNat := by
      have h0 : (0 : Int) < (m.toNat : Int) := by omega
      have h0nat : 0 < m.toNat := Int.ofNat_lt.mp h0
      omega
    have h2 : m.toNat < 2 ^ f.prec := by
      have hInt : (m.toNat : Int) < ((2 ^ f.prec : Nat) : Int) := by omega
      exact Int.ofNat_lt.mp hInt
    have hmin_nat : 2 ^ (f.prec - 1) ≤ m.toNat := by
      have hInt : ((2 ^ (f.prec - 1) : Nat) : Int) ≤ (m.toNat : Int) := by omega
      exact Int.ofNat_le.mp hInt
    have hrepr : (roundMagnitude f x false).FiniteRepresentable f := by
      rw [hr_eq']
      refine ⟨?_, rfl⟩
      change 1 ≤ m.toNat ∧ m.toNat < 2 ^ f.prec ∧
        f.minSubExp ≤ e ∧ e ≤ f.maxNormExp ∧
        (e = f.minSubExp ∨ 2 ^ (f.prec - 1) ≤ m.toNat)
      refine ⟨h1, h2, ?_, ?_, Or.inr hmin_nat⟩
      · unfold FloatFormat.minSubExp FloatFormat.emin at hk_ge ⊢
        omega
      · unfold FloatFormat.maxNormExp at hk_le ⊢
        omega
    have hsign : (roundMagnitude f x false).SignMatches false := by
      rw [hr_eq']
      rfl
    have hrToRat_norm : (roundMagnitude f x false).toRat =
        ((m : Int) : Rat) * q := by
      rw [hr_eq']
      change ((m.toNat : Nat) : Rat) * pow2 e = ((m : Int) : Rat) * q
      have hcast : ((m.toNat : Nat) : Rat) = ((m : Int) : Rat) := by
        rw [← Rat.intCast_natCast (m.toNat)]
        congr 1
      rw [hcast]
    have hnonzero : (roundMagnitude f x false).toRat ≠ 0 := by
      rw [hr_eq']
      exact FVal.finite_toRat_ne_zero (neg := false) (m := m.toNat) (e := e) h1
    have hcore_toRat : (roundMagnitude f x false).toRat =
        ((roundEvenInt (x / pow2 (floorLog2 x - ((f.prec : Int) - 1))) : Int) : Rat) *
          pow2 (floorLog2 x - ((f.prec : Int) - 1)) := by
      rw [← hm_eq, ← hq_eq]
      exact hrToRat_norm
    have hcore_lsbEven :
        roundEvenInt (x / pow2 (floorLog2 x - ((f.prec : Int) - 1))) % 2 = 0 →
        (roundMagnitude f x false).lsbOdd = false := by
      intro hEven
      rw [hr_eq']
      apply FVal.lsbOdd_finite_eq_false
      apply nat_mod_two_eq_zero_of_int_even (m := m.toNat)
      rw [hto]
      rw [hm_eq]
      exact hEven
    have hcore := normal_finite_core f hprec hx (by simpa [k] using hk_ge)
      hrepr hsign hcore_toRat hnonzero hcore_lsbEven
    exact ⟨hxlt, hr_eq', hrepr, hsign, hcore.1, hcore.2⟩
  -- assemble
  constructor
  · intro hov
    by_cases hm2 : m = ((2 ^ f.prec : Nat) : Int)
    · by_cases hke : k = f.emax
      · have hkne_raw : floorLog2 x = f.emax := by
          dsimp [k] at hke
          exact hke
        have hm2_shape : roundEvenInt (x / pow2 (floorLog2 x - ((f.prec : Int) - 1))) =
            ((2 ^ f.prec : Nat) : Int) := by
          dsimp [m, q, e] at hm2 ⊢
          exact hm2
        exact roundMagnitude_eq_normal_inf f x hnotlt hnotgt hm2_shape hkne_raw
      · exfalso
        have hshift := shifted_finite hke hm2
        exact (Rat.not_le.mpr hshift.1) hov
    · exfalso
      have hord := ordinary_finite hm2
      exact (Rat.not_le.mpr hord.1) hov
  · intro hltov
    by_cases hm2 : m = ((2 ^ f.prec : Nat) : Int)
    · by_cases hke : k = f.emax
      · exfalso
        have hov := hover_to_inf hm2 hke
        exact (Rat.not_le.mpr hltov) hov
      · have hshift := shifted_finite hke hm2
        exact ⟨hshift.2.2.1, hshift.2.2.2.1, hshift.2.2.2.2.1, hshift.2.2.2.2.2⟩
    · have hord := ordinary_finite hm2
      exact ⟨hord.2.2.1, hord.2.2.2.1, hord.2.2.2.2.1, hord.2.2.2.2.2⟩

theorem roundMagnitude_pos_spec (f : FloatFormat)
    (hprec : 2 ≤ f.prec) (hems : 1 ≤ f.emax)
    {x : Rat} (hx : 0 < x) :
    (overflowThreshold f ≤ x → roundMagnitude f x false = .inf false) ∧
    (x < overflowThreshold f →
      (roundMagnitude f x false).FiniteRepresentable f ∧
      (roundMagnitude f x false).SignMatches false ∧
      (∀ s : FVal, s.FiniteRepresentable f →
        ratDist x (roundMagnitude f x false).toRat ≤ ratDist x s.toRat) ∧
      (∀ s : FVal, s.FiniteRepresentable f →
        ratDist x (roundMagnitude f x false).toRat = ratDist x s.toRat →
        s ≠ roundMagnitude f x false →
        (roundMagnitude f x false).lsbOdd = false)) := by
  by_cases hklt : floorLog2 x < f.emin
  · have hsub := roundMagnitude_subnormal_spec f hprec hems hx hklt
    constructor
    · intro hov
      exfalso
      exact (Rat.not_le.mpr hsub.1) hov
    · intro _
      exact ⟨hsub.2.1, hsub.2.2.1, hsub.2.2.2.1, hsub.2.2.2.2⟩
  · by_cases hkgt : floorLog2 x > f.emax
    · have hr : roundMagnitude f x false = .inf false :=
        roundMagnitude_eq_overflow f x hems hkgt
      have hx_ge : overflowThreshold f ≤ x := by
        have hpowle : pow2 (f.emax + 1) ≤ pow2 (floorLog2 x) :=
          pow2_mono (by omega)
        have hxgepow : pow2 (floorLog2 x) ≤ x := (floorLog2_spec hx).1
        have hth_lt : overflowThreshold f < pow2 (f.emax + 1) := by
          unfold overflowThreshold
          have hpos := pow2_pos (f.emax - (f.prec : Int))
          grind
        exact Rat.le_trans (Rat.le_of_lt hth_lt) (Rat.le_trans hpowle hxgepow)
      constructor
      · intro _; exact hr
      · intro hlt
        exfalso
        exact (Rat.not_le.mpr hlt) hx_ge
    · exact roundMagnitude_normal_spec f hprec hems hx hklt hkgt

theorem ratDist_neg_neg (a b : Rat) : ratDist (-a) (-b) = ratDist a b := by
  unfold ratDist
  have h : -a - -b = -(a - b) := by grind
  rw [h, ratAbs_neg]

theorem roundMagnitude_neg_transfer (f : FloatFormat)
    (hprec : 2 ≤ f.prec) (hems : 1 ≤ f.emax)
    {y : Rat} (hy : 0 < y) :
    (overflowThreshold f ≤ y → roundMagnitude f y true = .inf true) ∧
    (y < overflowThreshold f →
      (roundMagnitude f y true).FiniteRepresentable f ∧
      (roundMagnitude f y true).SignMatches true ∧
      (∀ s : FVal, s.FiniteRepresentable f →
        ratDist (-y) (roundMagnitude f y true).toRat ≤ ratDist (-y) s.toRat) ∧
      (∀ s : FVal, s.FiniteRepresentable f →
        ratDist (-y) (roundMagnitude f y true).toRat = ratDist (-y) s.toRat →
        s ≠ roundMagnitude f y true →
        (roundMagnitude f y true).lsbOdd = false)) := by
  have hpos := roundMagnitude_pos_spec f hprec hems hy
  have hflip : roundMagnitude f y true =
      (roundMagnitude f y false).flipNeg := by
    simpa using (roundMagnitude_flip f y false)
  constructor
  · intro hov
    rw [hflip, hpos.1 hov]
    rfl
  · intro hlt
    obtain ⟨hrepr, hsign, hnear, htie⟩ := hpos.2 hlt
    refine ⟨?_, ?_, ?_, ?_⟩
    · rw [hflip]
      exact FVal.flipNeg_finiteRepresentable f hrepr
    · rw [hflip]
      have hneg : (roundMagnitude f y false).flipNeg.neg? = true := by
        rw [FVal.flipNeg_neg?]
        change (!(roundMagnitude f y false).neg?) = true
        rw [hsign]
        rfl
      exact hneg
    · intro s hs
      have hnear' := hnear s.flipNeg (FVal.flipNeg_finiteRepresentable f hs)
      have hdistR : ratDist (-y) (roundMagnitude f y true).toRat =
          ratDist y (roundMagnitude f y false).toRat := by
        rw [hflip]
        change ratDist (-y) (roundMagnitude f y false).flipNeg.toRat =
          ratDist y (roundMagnitude f y false).toRat
        rw [FVal.flipNeg_toRat]
        exact ratDist_neg_neg y (roundMagnitude f y false).toRat
      have hdistS : ratDist (-y) s.toRat = ratDist y s.flipNeg.toRat := by
        rw [FVal.flipNeg_toRat]
        simpa using ratDist_neg_neg y (-s.toRat)
      rw [hdistR, hdistS]
      exact hnear'
    · intro s hs hd hne
      have hnear_tie := htie s.flipNeg (FVal.flipNeg_finiteRepresentable f hs)
      have hdistR : ratDist (-y) (roundMagnitude f y true).toRat =
          ratDist y (roundMagnitude f y false).toRat := by
        rw [hflip]
        change ratDist (-y) (roundMagnitude f y false).flipNeg.toRat =
          ratDist y (roundMagnitude f y false).toRat
        rw [FVal.flipNeg_toRat]
        exact ratDist_neg_neg y (roundMagnitude f y false).toRat
      have hdistS : ratDist (-y) s.toRat = ratDist y s.flipNeg.toRat := by
        rw [FVal.flipNeg_toRat]
        simpa using ratDist_neg_neg y (-s.toRat)
      have hd' : ratDist y (roundMagnitude f y false).toRat =
          ratDist y s.flipNeg.toRat := by
        rw [← hdistR, ← hdistS]
        exact hd
      have hne' : s.flipNeg ≠ roundMagnitude f y false := by
        intro heq
        apply hne
        rw [hflip]
        have h2 := congrArg FVal.flipNeg heq
        simpa [FVal.flipNeg_involutive] using h2
      have hlsb' := hnear_tie hd' hne'
      rw [hflip, FVal.flipNeg_lsbOdd]
      exact hlsb'

theorem roundVal_correct (f : FloatFormat)
    (hprec : 2 ≤ f.prec) (hems : 1 ≤ f.emax) (x : Rat) (zeroNeg : Bool) :
    CorrectlyRounded f x zeroNeg (roundVal f x zeroNeg) := by
  unfold CorrectlyRounded roundVal
  by_cases hx0 : x = 0
  · simp [hx0]
  · simp only [if_neg hx0]
    by_cases hxpos : 0 < x
    · rw [if_pos hxpos]
      have hdec : decide (x < 0) = false := by
        have hnot : ¬ x < 0 := Rat.not_lt.mpr (Rat.le_of_lt hxpos)
        simp [hnot]
      rw [hdec]
      have hrabs : ratAbs x = x := ratAbs_of_nonneg (Rat.le_of_lt hxpos)
      rw [hrabs]
      have hspec := roundMagnitude_pos_spec f hprec hems hxpos
      by_cases hov : overflowThreshold f ≤ x
      · rw [if_pos hov]
        exact hspec.1 hov
      · rw [if_neg hov]
        exact hspec.2 (Rat.not_le.mp hov)
    · have hxlt : x < 0 := by
        have hle : x ≤ 0 := Rat.not_lt.mp hxpos
        exact Rat.lt_of_le_of_ne hle hx0
      rw [if_neg hxpos]
      have hdec : decide (x < 0) = true := by simp [hxlt]
      rw [hdec]
      have hrabs : ratAbs x = -x := ratAbs_of_neg hxlt
      rw [hrabs]
      let y : Rat := -x
      have hy : 0 < y := by dsimp [y]; grind
      have hyx : -y = x := by dsimp [y]; grind
      have hy_eq : y = -x := rfl
      have hspec := roundMagnitude_neg_transfer f hprec hems hy
      rw [show roundMagnitude f (-x) true = roundMagnitude f y true by rw [hy_eq]]
      by_cases hov : overflowThreshold f ≤ y
      · rw [if_pos hov]
        exact hspec.1 hov
      · rw [if_neg hov]
        have hprops := hspec.2 (Rat.not_le.mp hov)
        rw [hyx] at hprops
        exact hprops

theorem subnormal_representable_and_roundtrip (f : FloatFormat)
    (hprec : 2 ≤ f.prec) (hwidth : f.prec < f.width) (hems : 1 ≤ f.emax)
    (neg : Bool) (m : Nat) (hm1 : 1 ≤ m) (hmlt : m < 2 ^ (f.prec - 1)) :
    (FVal.finite neg m f.minSubExp).Representable f ∧
    FVal.fromBits f ((FVal.finite neg m f.minSubExp).toBits f) =
      some (FVal.finite neg m f.minSubExp) := by
  have hprec1 : 1 ≤ f.prec := by omega
  have hwidth1 : 1 ≤ f.width := by omega
  have hwidth_pos : 0 < f.width := by omega
  have hminmax : f.minSubExp ≤ f.maxNormExp := by
    unfold FloatFormat.minSubExp FloatFormat.maxNormExp FloatFormat.emin
    omega
  have hpowlt : 2 ^ (f.prec - 1) < 2 ^ f.prec :=
    Nat.pow_lt_pow_right (by decide : 1 < 2) (by omega)
  have hprec_le_width : f.prec ≤ f.width := by omega
  have hprec_pred_le_width : f.prec - 1 ≤ f.width - 1 := by omega
  have hpow_le : 2 ^ (f.prec - 1) ≤ 2 ^ (f.width - 1) :=
    Nat.pow_le_pow_right (by decide : 0 < 2) hprec_pred_le_width
  have hm_lt_wbit : m < 2 ^ (f.width - 1) := Nat.lt_of_lt_of_le hmlt hpow_le
  have hwidth_eq : 2 ^ f.width = 2 ^ (f.width - 1) * 2 := by
    have hw : f.width = (f.width - 1) + 1 := by omega
    calc
      2 ^ f.width = 2 ^ ((f.width - 1) + 1) := congrArg (fun n => 2 ^ n) hw
      _ = 2 ^ (f.width - 1) * 2 := Nat.pow_succ _ _
  have hsb : 2 ^ (f.width - 1) * 2 = 2 ^ (f.width - 1) + 2 ^ (f.width - 1) := by
    rw [Nat.mul_two]
  have hbits_lt : ∀ b : Bool,
      ((if b then 2 ^ (f.width - 1) else 0) + m) < 2 ^ f.width := by
    intro b
    cases b
    · simp only [Bool.false_eq_true, ↓reduceIte, Nat.zero_add]
      rw [hwidth_eq]
      exact Nat.lt_of_lt_of_le hm_lt_wbit (Nat.le_mul_of_pos_right _ (by decide : 0 < 2))
    · simp only [↓reduceIte]
      have : m < 2 ^ (f.width - 1) := hm_lt_wbit
      have hpos := two_pow_pos (f.width - 1)
      have hsum : m + 2 ^ (f.width - 1) <
          2 ^ (f.width - 1) + 2 ^ (f.width - 1) := by omega
      rw [hwidth_eq, hsb]
      omega
  have hfrom : ∀ b : Bool,
      FVal.fromBits f ((if b then 2 ^ (f.width - 1) else 0) + m) =
        some (FVal.finite b m f.minSubExp) := by
    intro b
    have hb_lt := hbits_lt b
    have hsign_val : ∀ bb : Bool,
        ((if bb then 2 ^ (f.width - 1) else 0) + m) / 2 ^ (f.width - 1) =
          (if bb then 1 else 0) := by
      intro bb
      cases bb
      · simp only [Bool.false_eq_true, ↓reduceIte, Nat.zero_add]
        exact Nat.div_eq_of_lt hm_lt_wbit
      · simp only [↓reduceIte]
        rw [Nat.add_comm]
        have h1 := Nat.add_div_right m (two_pow_pos (f.width - 1))
        rw [h1, Nat.div_eq_of_lt hm_lt_wbit]
    have hrest_val : ∀ bb : Bool,
        ((if bb then 2 ^ (f.width - 1) else 0) + m) % 2 ^ (f.width - 1) = m := by
      intro bb
      cases bb
      · simp only [Bool.false_eq_true, ↓reduceIte, Nat.zero_add]
        exact Nat.mod_eq_of_lt hm_lt_wbit
      · simp only [↓reduceIte]
        rw [Nat.add_comm]
        have h1 := Nat.add_mod_right m (2 ^ (f.width - 1))
        rw [h1, Nat.mod_eq_of_lt hm_lt_wbit]
    have hexpall_pos : 2 ^ f.expBits - 1 ≠ 0 := by
      have hgt : 1 < 2 ^ f.expBits := Nat.one_lt_pow (by
        unfold FloatFormat.expBits
        omega) (by decide : 1 < 2)
      omega
    have hsign_cond : ∀ bb : Bool,
        (((if bb then 2 ^ (f.width - 1) else 0) + m) / 2 ^ (f.width - 1) == 1) = bb := by
      intro bb
      rw [hsign_val bb]
      cases bb <;> rfl
    unfold FVal.fromBits
    rw [if_neg (Nat.not_le.mpr hb_lt)]
    dsimp only
    rw [hsign_cond b, hrest_val b]
    have hdiv0 : m / 2 ^ (f.prec - 1) = 0 := Nat.div_eq_of_lt hmlt
    have hmodm : m % 2 ^ (f.prec - 1) = m := Nat.mod_eq_of_lt hmlt
    rw [hdiv0, hmodm]
    have hexp_ne : (0 : Nat) ≠ 2 ^ f.expBits - 1 := by omega
    rw [if_neg (by intro h; exact hexpall_pos h.symm)]
    rw [if_pos rfl]
    rw [if_neg (by omega : ¬ m = 0)]
  constructor
  · change 1 ≤ m ∧ m < 2 ^ f.prec ∧ f.minSubExp ≤ f.minSubExp ∧
      f.minSubExp ≤ f.maxNormExp ∧
      (f.minSubExp = f.minSubExp ∨ 2 ^ (f.prec - 1) ≤ m)
    exact ⟨hm1, Nat.lt_trans hmlt hpowlt, Int.le_refl _, hminmax, Or.inl rfl⟩
  · have htoBits : (FVal.finite neg m f.minSubExp).toBits f =
        (if neg then 2 ^ (f.width - 1) else 0) + m := by
      simp [FVal.toBits, hmlt]
    rw [htoBits]
    exact hfrom neg

inductive NumericMode where
  | default
  | fastMath
  deriving DecidableEq, Repr

def NumericMode.isDefault : NumericMode → Bool
  | .default => true
  | .fastMath => false

def NumericMode.isFastMath : NumericMode → Bool
  | .default => false
  | .fastMath => true

def defaultNumericMode : NumericMode := .default

def BinOp.isFloatArith : BinOp → Bool
  | .add | .sub | .mul | .div | .rem => true
  | _ => false

def BinOp.isFloatCompare : BinOp → Bool
  | .eq | .ne | .lt | .le | .gt | .ge => true
  | _ => false

def BinOp.isFloatBinop (op : BinOp) : Bool :=
  op.isFloatArith || op.isFloatCompare

/-- Default typing rule for floating-point binary operations: operands must have
exactly the same floating-point type, with no implicit f32-to-f64 widening. -/
def defaultFloatType (op : BinOp) (a b : Ty) : Option Ty :=
  if op.isFloatArith then
    match a, b with
    | .f32, .f32 => some .f32
    | .f64, .f64 => some .f64
    | _, _ => none
  else if op.isFloatCompare then
    match a, b with
    | .f32, .f32 => some .bool
    | .f64, .f64 => some .bool
    | _, _ => none
  else none

theorem defaultFloatType_mixed_rejected (op : BinOp) :
    defaultFloatType op .f32 .f64 = none ∧
    defaultFloatType op .f64 .f32 = none := by
  cases op <;> simp [defaultFloatType, BinOp.isFloatArith, BinOp.isFloatCompare]

theorem defaultFloatType_same_type_preserved (op : BinOp)
    (hop : op.isFloatBinop = true) :
    (op.isFloatArith = true →
      defaultFloatType op .f32 .f32 = some .f32 ∧
      defaultFloatType op .f64 .f64 = some .f64) ∧
    (op.isFloatCompare = true →
      defaultFloatType op .f32 .f32 = some .bool ∧
      defaultFloatType op .f64 .f64 = some .bool) := by
  constructor
  · intro ha
    constructor
    · simp [defaultFloatType, ha]
    · simp [defaultFloatType, ha]
  · intro hc
    have hna : op.isFloatArith = false := by
      cases op <;> simp_all [BinOp.isFloatArith, BinOp.isFloatCompare, BinOp.isFloatBinop]
    constructor
    · simp [defaultFloatType, hna, hc]
    · simp [defaultFloatType, hna, hc]

theorem defaultFloatType_same_type_some (op : BinOp)
    (hop : op.isFloatBinop = true) :
    (∃ t, defaultFloatType op .f32 .f32 = some t) ∧
    (∃ t, defaultFloatType op .f64 .f64 = some t) := by
  by_cases ha : op.isFloatArith = true
  · have h := (defaultFloatType_same_type_preserved op hop).1 ha
    exact ⟨⟨.f32, h.1⟩, ⟨.f64, h.2⟩⟩
  · have hna : op.isFloatArith = false := by
      cases op <;> simp_all [BinOp.isFloatArith, BinOp.isFloatCompare, BinOp.isFloatBinop]
    have hc : op.isFloatCompare = true := by
      cases op <;> simp_all [BinOp.isFloatArith, BinOp.isFloatCompare, BinOp.isFloatBinop]
    have h := (defaultFloatType_same_type_preserved op hop).2 hc
    exact ⟨⟨.bool, h.1⟩, ⟨.bool, h.2⟩⟩

theorem f32Fmt_ne_f64Fmt : f32Fmt ≠ f64Fmt := by decide

def f32QuietNaNBits : Nat := 2143289344
def f64QuietNaNBits : Nat := 9221120237041090560

theorem f32QuietNaN_decodes_none :
    FVal.fromBits f32Fmt f32QuietNaNBits = none := by decide

theorem f64QuietNaN_decodes_none :
    FVal.fromBits f64Fmt f64QuietNaNBits = none := by decide

theorem zero_bits_fromBits_f32 (neg : Bool) :
    (FVal.zero neg).toBits f32Fmt =
        (if neg then 2 ^ (f32Fmt.width - 1) else 0) ∧
      (FVal.zero neg).neg? = neg ∧
      FVal.fromBits f32Fmt ((FVal.zero neg).toBits f32Fmt) =
        some (FVal.zero neg) := by
  cases neg <;> decide

theorem zero_bits_fromBits_f64 (neg : Bool) :
    (FVal.zero neg).toBits f64Fmt =
        (if neg then 2 ^ (f64Fmt.width - 1) else 0) ∧
      (FVal.zero neg).neg? = neg ∧
      FVal.fromBits f64Fmt ((FVal.zero neg).toBits f64Fmt) =
        some (FVal.zero neg) := by
  cases neg <;> decide

theorem T7_default_numeric_semantics :
    defaultNumericMode = .default ∧
    defaultNumericMode.isDefault = true ∧
    defaultNumericMode.isFastMath = false ∧
    (∀ mode : NumericMode, mode.isDefault = true → mode = .default) ∧
    (∀ mode : NumericMode, mode.isFastMath = true →
      mode = .fastMath ∧ mode.isDefault = false ∧
        defaultNumericMode.isFastMath = false) ∧
    (∀ mode : NumericMode, mode.isDefault = true →
      -- Correct rounding: round-to-nearest, ties-to-even
      ((∀ f : FloatFormat, 2 ≤ f.prec → 1 ≤ f.emax →
          ∀ x : Rat, ∀ zeroNeg : Bool,
            CorrectlyRounded f x zeroNeg (roundVal f x zeroNeg)) ∧
      -- No implicit widening and same-type preservation
      (f32Fmt ≠ f64Fmt ∧
       (∀ op : BinOp,
          defaultFloatType op .f32 .f64 = none ∧
          defaultFloatType op .f64 .f32 = none) ∧
       (∀ op : BinOp, op.isFloatBinop = true →
          (∃ t : Ty, defaultFloatType op .f32 .f32 = some t) ∧
          (∃ t : Ty, defaultFloatType op .f64 .f64 = some t)) ∧
       (∀ op : BinOp, op.isFloatArith = true →
          defaultFloatType op .f32 .f32 = some .f32 ∧
          defaultFloatType op .f64 .f64 = some .f64)) ∧
      -- Signed zero, subnormal preservation, and exact bit encodings
      ((∀ f : FloatFormat, (f = f32Fmt ∨ f = f64Fmt) → ∀ neg : Bool,
          (FVal.zero neg).toBits f =
              (if neg then 2 ^ (f.width - 1) else 0) ∧
          (FVal.zero neg).neg? = neg ∧
          FVal.fromBits f ((FVal.zero neg).toBits f) =
              some (FVal.zero neg)) ∧
       (∀ f : FloatFormat, (f = f32Fmt ∨ f = f64Fmt) →
          (FVal.finite false 1 f.minSubExp).Representable f ∧
          (FVal.finite false 1 f.minSubExp).toBits f = 1 ∧
          FVal.fromBits f ((FVal.finite false 1 f.minSubExp).toBits f) =
              some (FVal.finite false 1 f.minSubExp)) ∧
       (∀ f : FloatFormat, (f = f32Fmt ∨ f = f64Fmt) →
          roundVal f 0 true = .zero true ∧
          roundVal f 0 false = .zero false) ∧
       (∀ f : FloatFormat, (f = f32Fmt ∨ f = f64Fmt) →
          ∀ neg : Bool, ∀ m : Nat, 1 ≤ m → m < 2 ^ (f.prec - 1) →
            (FVal.finite neg m f.minSubExp).Representable f ∧
            FVal.fromBits f ((FVal.finite neg m f.minSubExp).toBits f) =
                some (FVal.finite neg m f.minSubExp))) ∧
      -- NaN payloads excluded: quiet NaN bit patterns do not decode
      (FVal.fromBits f32Fmt f32QuietNaNBits = none ∧
       FVal.fromBits f64Fmt f64QuietNaNBits = none))) := by
  have hcorrect : ∀ f : FloatFormat, 2 ≤ f.prec → 1 ≤ f.emax →
      ∀ x : Rat, ∀ zeroNeg : Bool,
        CorrectlyRounded f x zeroNeg (roundVal f x zeroNeg) := by
    intro f hprec hems x zeroNeg
    exact roundVal_correct f hprec hems x zeroNeg
  have htypes : f32Fmt ≠ f64Fmt ∧
      (∀ op : BinOp,
        defaultFloatType op .f32 .f64 = none ∧
        defaultFloatType op .f64 .f32 = none) ∧
      (∀ op : BinOp, op.isFloatBinop = true →
        (∃ t : Ty, defaultFloatType op .f32 .f32 = some t) ∧
        (∃ t : Ty, defaultFloatType op .f64 .f64 = some t)) ∧
      (∀ op : BinOp, op.isFloatArith = true →
        defaultFloatType op .f32 .f32 = some .f32 ∧
        defaultFloatType op .f64 .f64 = some .f64) := by
    refine ⟨f32Fmt_ne_f64Fmt, ?_, ?_, ?_⟩
    · intro op
      exact defaultFloatType_mixed_rejected op
    · intro op hop
      exact defaultFloatType_same_type_some op hop
    · intro op ha
      have hop : op.isFloatBinop = true := by
        cases op <;> simp_all [BinOp.isFloatBinop, BinOp.isFloatArith, BinOp.isFloatCompare]
      exact (defaultFloatType_same_type_preserved op hop).1 ha
  have hzero : ∀ f : FloatFormat, (f = f32Fmt ∨ f = f64Fmt) → ∀ neg : Bool,
      (FVal.zero neg).toBits f =
          (if neg then 2 ^ (f.width - 1) else 0) ∧
      (FVal.zero neg).neg? = neg ∧
      FVal.fromBits f ((FVal.zero neg).toBits f) =
          some (FVal.zero neg) := by
    intro f hf neg
    rcases hf with rfl | rfl
    · exact zero_bits_fromBits_f32 neg
    · exact zero_bits_fromBits_f64 neg
  have hsmall : ∀ f : FloatFormat, (f = f32Fmt ∨ f = f64Fmt) →
      (FVal.finite false 1 f.minSubExp).Representable f ∧
      (FVal.finite false 1 f.minSubExp).toBits f = 1 ∧
      FVal.fromBits f ((FVal.finite false 1 f.minSubExp).toBits f) =
          some (FVal.finite false 1 f.minSubExp) := by
    intro f hf
    rcases hf with rfl | rfl
    · have h := subnormal_representable_and_roundtrip f32Fmt (by decide) (by decide)
        (by decide) false 1 (by decide) (by decide)
      have hbits : (FVal.finite false 1 f32Fmt.minSubExp).toBits f32Fmt = 1 := by
        decide
      exact ⟨h.1, hbits, by simpa [hbits] using h.2⟩
    · have h := subnormal_representable_and_roundtrip f64Fmt (by decide) (by decide)
        (by decide) false 1 (by decide) (by decide)
      have hbits : (FVal.finite false 1 f64Fmt.minSubExp).toBits f64Fmt = 1 := by
        decide
      exact ⟨h.1, hbits, by simpa [hbits] using h.2⟩
  have hroundzero : ∀ f : FloatFormat, (f = f32Fmt ∨ f = f64Fmt) →
      roundVal f 0 true = .zero true ∧
      roundVal f 0 false = .zero false := by
    intro f hf
    simp [roundVal]
  have hsuball : ∀ f : FloatFormat, (f = f32Fmt ∨ f = f64Fmt) →
      ∀ neg : Bool, ∀ m : Nat, 1 ≤ m → m < 2 ^ (f.prec - 1) →
        (FVal.finite neg m f.minSubExp).Representable f ∧
        FVal.fromBits f ((FVal.finite neg m f.minSubExp).toBits f) =
            some (FVal.finite neg m f.minSubExp) := by
    intro f hf neg m hm1 hmlt
    rcases hf with rfl | rfl
    · exact subnormal_representable_and_roundtrip f32Fmt (by decide) (by decide)
        (by decide) neg m hm1 hmlt
    · exact subnormal_representable_and_roundtrip f64Fmt (by decide) (by decide)
        (by decide) neg m hm1 hmlt
  have hnan : FVal.fromBits f32Fmt f32QuietNaNBits = none ∧
      FVal.fromBits f64Fmt f64QuietNaNBits = none :=
    ⟨f32QuietNaN_decodes_none, f64QuietNaN_decodes_none⟩
  refine ⟨rfl, rfl, rfl, ?_, ?_, ?_⟩
  · intro mode hmode
    cases mode <;> simp_all [NumericMode.isDefault]
  · intro mode hmode
    cases mode <;> simp_all [NumericMode.isFastMath, NumericMode.isDefault, defaultNumericMode]
  · intro mode hmode
    exact ⟨hcorrect, htypes, ⟨hzero, hsmall, hroundzero, hsuball⟩, hnan⟩

end T7NumericTheorems

end Cerulean
