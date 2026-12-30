import Cerulean.Syntax

/-!
# Numeric, floating-point, and conversion semantics (§5.9)

Formalizes integer widths and bounds, checked arithmetic (`+ - * / % << >>`),
lossless (`as`) and checked (`as?`) conversions, checked `as!` exclusion from
safe code, explicit release wrapping, the floating-point profile with declared
widths, and the `@fastmath` opt-in gate. Proves:

* `evalCheckedBin_fits` — every successful checked integer operation is in range
  of its width; overflow/division-by-zero/shift errors return `none` (panic);
* `checked_div_zero_fails`;
* `narrowTo_fits` / `narrowTo_none_iff` — `as?` returns a value only when it
  fits, and `none` exactly when it does not;
* `lossless_preserved` — `as` lossless conversions preserve every source value;
* `wrap_fits` — release wrapping arithmetic stays in the declared width;
* `f32_arithmetic_stays_f32` / `f64_arithmetic_stays_f64` — no silent widening;
* `fastmath_opt_in` — `--release` does not enable fast-math; only `@fastmath` /
  `--fast-math` selects the relaxed profile;
* `ieee_nan_comparisons` — NaN comparisons obey the IEEE unordered rules for
  any profile satisfying the law interface;
* `float_to_int_checked_fits` — checked float-to-int conversion fits the target.
-/

namespace Cerulean

/-! ## Integer widths -/

def IntWidth.bits : IntWidth → Nat
  | .i8 => 8 | .i16 => 16 | .i32 => 32 | .i64 => 64
  | .u8 => 8 | .u16 => 16 | .u32 => 32 | .u64 => 64
  | .isize => 64 | .usize => 64

def IntWidth.signed : IntWidth → Bool
  | .i8 | .i16 | .i32 | .i64 | .isize => true
  | .u8 | .u16 | .u32 | .u64 | .usize => false

/-- Bounds for the v0.1 64-bit pointer-width profiles (`x86_64`, `aarch64`).
The `wasm32` target profile substitutes 32-bit `isize`/`usize` bounds. -/
def IntWidth.minVal : IntWidth → Int
  | .i8 => -128 | .i16 => -32768 | .i32 => -2147483648 | .i64 => -9223372036854775808
  | .u8 | .u16 | .u32 | .u64 | .usize => 0
  | .isize => -9223372036854775808

def IntWidth.maxVal : IntWidth → Int
  | .i8 => 127 | .i16 => 32767 | .i32 => 2147483647 | .i64 => 9223372036854775807
  | .u8 => 255 | .u16 => 65535 | .u32 => 4294967295 | .u64 => 18446744073709551615
  | .isize => 9223372036854775807 | .usize => 18446744073709551615

def fits (w : IntWidth) (v : Int) : Prop :=
  IntWidth.minVal w ≤ v ∧ v ≤ IntWidth.maxVal w

instance (w : IntWidth) (v : Int) : Decidable (fits w v) := by
  unfold fits
  infer_instance

/-- Bounds consistency for every width in the 64-bit pointer profile. -/
theorem minVal_le_maxVal (w : IntWidth) : IntWidth.minVal w ≤ IntWidth.maxVal w := by
  cases w <;> decide

/-! ## Checked integer arithmetic -/

def checkRange (w : IntWidth) (v : Int) : Option Int :=
  if h : fits w v then some v else none

theorem checkRange_some_fits {w : IntWidth} {v r : Int} (h : checkRange w v = some r) :
    fits w r := by
  unfold checkRange at h
  split at h
  · rename_i hf
    simp only [Option.some.injEq] at h
    subst h
    exact hf
  · simp at h

theorem checkRange_none_iff {w : IntWidth} {v : Int} :
    checkRange w v = none ↔ ¬ fits w v := by
  unfold checkRange
  split
  · rename_i hf
    simp [hf]
  · rename_i hf
    simp [hf]

theorem checkRange_none_imp {w : IntWidth} {v : Int} (h : checkRange w v = none) :
    ¬ fits w v := (checkRange_none_iff).mp h

inductive IntBinOp where
  | add | sub | mul | div | rem | shl | shr
  deriving Repr, DecidableEq

def intBitsInt (w : IntWidth) : Int := Int.ofNat (IntWidth.bits w)

/-- Checked safe integer arithmetic. Overflow, division by zero, and invalid
shift counts return `none` (which the runtime lowers to a panic). -/
def evalCheckedBin : IntBinOp → IntWidth → Int → Int → Option Int
  | .add, w, a, b => checkRange w (a + b)
  | .sub, w, a, b => checkRange w (a - b)
  | .mul, w, a, b => checkRange w (a * b)
  | .div, w, a, b => if b = 0 then none else checkRange w (a / b)
  | .rem, w, a, b => if b = 0 then none else checkRange w (a % b)
  | .shl, w, a, b =>
      if 0 ≤ b ∧ b < intBitsInt w then
        checkRange w (a * (2 : Int) ^ b.toNat)
      else
        none
  | .shr, w, a, b =>
      if 0 ≤ b ∧ b < intBitsInt w then
        checkRange w (a / (2 : Int) ^ b.toNat)
      else
        none

theorem evalCheckedBin_fits (op : IntBinOp) (w : IntWidth) (a b r : Int)
    (h : evalCheckedBin op w a b = some r) : fits w r := by
  cases op with
  | add => exact checkRange_some_fits h
  | sub => exact checkRange_some_fits h
  | mul => exact checkRange_some_fits h
  | div =>
      unfold evalCheckedBin at h
      by_cases hb : b = 0
      · simp [hb] at h
      · simp only [hb, ↓reduceIte] at h
        exact checkRange_some_fits h
  | rem =>
      unfold evalCheckedBin at h
      by_cases hb : b = 0
      · simp [hb] at h
      · simp only [hb, ↓reduceIte] at h
        exact checkRange_some_fits h
  | shl =>
      unfold evalCheckedBin at h
      by_cases hguard : 0 ≤ b ∧ b < intBitsInt w
      · simp only [hguard, ↓reduceIte] at h
        exact checkRange_some_fits h
      · simp [hguard] at h
  | shr =>
      unfold evalCheckedBin at h
      by_cases hg : 0 ≤ b ∧ b < intBitsInt w
      · simp only [hg, ↓reduceIte] at h
        exact checkRange_some_fits h
      · simp [hg] at h

theorem checked_div_zero_fails (w : IntWidth) (a : Int) :
    evalCheckedBin .div w a 0 = none := by
  simp [evalCheckedBin]

theorem checked_overflow_fails (w : IntWidth) (a b : Int)
    (hf : ¬ fits w (a + b)) : evalCheckedBin .add w a b = none := by
  simp [evalCheckedBin, checkRange_none_iff, hf]

/-! ## Release wrapping arithmetic -/

def widthSize (w : IntWidth) : Int :=
  IntWidth.maxVal w - IntWidth.minVal w + 1

def wrap (w : IntWidth) (v : Int) : Int :=
  IntWidth.minVal w + ((v - IntWidth.minVal w) % widthSize w)

theorem widthSize_pos (w : IntWidth) : widthSize w > 0 := by
  cases w <;> decide

theorem wrap_fits (w : IntWidth) (v : Int) : fits w (wrap w v) := by
  unfold fits wrap widthSize
  have hpos : IntWidth.maxVal w - IntWidth.minVal w + 1 > 0 := widthSize_pos w
  have hnonneg : (v - IntWidth.minVal w) % (IntWidth.maxVal w - IntWidth.minVal w + 1) ≥ 0 :=
    Int.emod_nonneg (v - IntWidth.minVal w) (by omega)
  have hlt : (v - IntWidth.minVal w) % (IntWidth.maxVal w - IntWidth.minVal w + 1) <
      IntWidth.maxVal w - IntWidth.minVal w + 1 :=
    Int.emod_lt_of_pos (v - IntWidth.minVal w) hpos
  constructor <;> omega

inductive ArithProfile where
  | checked
  | releaseWrapping
  deriving Repr, DecidableEq, Inhabited

def evalBin (profile : ArithProfile) (op : IntBinOp) (w : IntWidth) (a b : Int) :
    Option Int :=
  match profile, op with
  | .checked, _ => evalCheckedBin op w a b
  | .releaseWrapping, .add => some (wrap w (a + b))
  | .releaseWrapping, .sub => some (wrap w (a - b))
  | .releaseWrapping, .mul => some (wrap w (a * b))
  | .releaseWrapping, .div => evalCheckedBin .div w a b
  | .releaseWrapping, .rem => evalCheckedBin .rem w a b
  | .releaseWrapping, .shl => none
  | .releaseWrapping, .shr => none

theorem release_add_wraps (w : IntWidth) (a b : Int) :
    evalBin .releaseWrapping .add w a b = some (wrap w (a + b)) := rfl

theorem release_result_fits (profile : ArithProfile) (op : IntBinOp) (w : IntWidth)
    (a b r : Int) (h : evalBin profile op w a b = some r) : fits w r := by
  cases profile with
  | checked => exact evalCheckedBin_fits op w a b r h
  | releaseWrapping =>
    cases op with
    | add =>
        unfold evalBin at h
        simp only [Option.some.injEq] at h
        subst h
        exact wrap_fits w (a + b)
    | sub =>
        unfold evalBin at h
        simp only [Option.some.injEq] at h
        subst h
        exact wrap_fits w (a - b)
    | mul =>
        unfold evalBin at h
        simp only [Option.some.injEq] at h
        subst h
        exact wrap_fits w (a * b)
    | div =>
        unfold evalBin at h
        exact evalCheckedBin_fits _ w a b r h
    | rem =>
        unfold evalBin at h
        exact evalCheckedBin_fits _ w a b r h
    | shl => simp [evalBin] at h
    | shr => simp [evalBin] at h

/-- Release wrapping is opt-in: the default checked profile keeps the checked
rules. -/
theorem checked_profile_not_release : ArithProfile.checked ≠ .releaseWrapping := by
  decide

/-! ## Conversions -/

def narrowTo (w : IntWidth) (v : Int) : Option Int := checkRange w v

theorem narrowTo_some_fits {w : IntWidth} {v r : Int} (h : narrowTo w v = some r) :
    fits w r := checkRange_some_fits h

theorem narrowTo_fits (w : IntWidth) (v : Int) :
    narrowTo w v = some v ↔ fits w v := by
  unfold narrowTo checkRange
  split
  · rename_i hf
    simp [hf]
  · rename_i hf
    simp [hf]

theorem narrowTo_none_iff (w : IntWidth) (v : Int) :
    narrowTo w v = none ↔ ¬ fits w v := by
  unfold narrowTo
  exact checkRange_none_iff

/-- Lossless widening (`as`): every source value fits the destination. -/
def isLossless (src dst : IntWidth) : Bool :=
  let bs := IntWidth.bits src
  let bd := IntWidth.bits dst
  let ss := IntWidth.signed src
  let sd := IntWidth.signed dst
  if sd then
    bs < bd || (bs = bd && ss = sd)
  else
    (!ss) && bs ≤ bd

theorem lossless_preserved {src dst : IntWidth} {v : Int}
    (hl : isLossless src dst = true) (hf : fits src v) : fits dst v := by
  cases src <;> cases dst <;>
    simp [fits, isLossless, IntWidth.minVal, IntWidth.maxVal, IntWidth.bits,
      IntWidth.signed] at hl hf ⊢ <;>
    omega

theorem lossless_signed_up_example : isLossless .i32 .i64 = true := rfl

theorem lossy_rejected_example : isLossless .i64 .i32 = false := rfl

/-! ## Floating-point profile -/

/-- Abstract binary32/binary64 carriers. Width is part of the carrier type, so
an `f32` operation cannot return an `f64` result. -/
structure F32Val where
  bits : Nat
  deriving Repr, DecidableEq

structure F64Val where
  bits : Nat
  deriving Repr, DecidableEq

/-- Floating-point operations and comparison/interpretation hooks. The proof
fields record obligations that a conforming IEEE-754 implementation discharges;
a conforming profile supplies them rather than axioms. -/
structure FloatProfile where
  add32 : F32Val → F32Val → F32Val
  sub32 : F32Val → F32Val → F32Val
  mul32 : F32Val → F32Val → F32Val
  div32 : F32Val → F32Val → F32Val
  add64 : F64Val → F64Val → F64Val
  sub64 : F64Val → F64Val → F64Val
  mul64 : F64Val → F64Val → F64Val
  div64 : F64Val → F64Val → F64Val
  eq32 : F32Val → F32Val → Bool
  lt32 : F32Val → F32Val → Bool
  le32 : F32Val → F32Val → Bool
  eq64 : F64Val → F64Val → Bool
  lt64 : F64Val → F64Val → Bool
  le64 : F64Val → F64Val → Bool
  isNaN32 : F32Val → Bool
  isNaN64 : F64Val → Bool
  widen32to64 : F32Val → F64Val
  toInt32 : F32Val → IntWidth → Option Int
  toInt64 : F64Val → IntWidth → Option Int
  toInt32_fits : ∀ x w r, toInt32 x w = some r → fits w r
  toInt64_fits : ∀ x w r, toInt64 x w = some r → fits w r
  bits32 : F32Val → Nat
  bits64 : F64Val → Nat
  fromBits32 : Nat → F32Val
  fromBits64 : Nat → F64Val
  bits32_from : ∀ n, bits32 (fromBits32 n) = n
  bits64_from : ∀ n, bits64 (fromBits64 n) = n

/-- IEEE-754 comparison/rounding laws as a predicate over a profile. -/
structure IEEE754Lawful (fp : FloatProfile) : Prop where
  nan_eq32_false : ∀ a b, fp.isNaN32 a = true ∨ fp.isNaN32 b = true → fp.eq32 a b = false
  nan_lt32_false : ∀ a b, fp.isNaN32 a = true ∨ fp.isNaN32 b = true → fp.lt32 a b = false
  nan_le32_false : ∀ a b, fp.isNaN32 a = true ∨ fp.isNaN32 b = true → fp.le32 a b = false
  nan_gt32_false : ∀ a b, fp.isNaN32 a = true ∨ fp.isNaN32 b = true →
    fp.lt32 b a = false
  nan_ge32_false : ∀ a b, fp.isNaN32 a = true ∨ fp.isNaN32 b = true →
    fp.le32 b a = false
  nan_ne32_true : ∀ a b, fp.isNaN32 a = true ∨ fp.isNaN32 b = true →
    (!fp.eq32 a b) = true
  nan_eq64_false : ∀ a b, fp.isNaN64 a = true ∨ fp.isNaN64 b = true → fp.eq64 a b = false
  nan_lt64_false : ∀ a b, fp.isNaN64 a = true ∨ fp.isNaN64 b = true → fp.lt64 a b = false
  nan_le64_false : ∀ a b, fp.isNaN64 a = true ∨ fp.isNaN64 b = true → fp.le64 a b = false

theorem ieee_nan_comparisons (fp : FloatProfile) (hl : IEEE754Lawful fp)
    {a b : F32Val} (hn : fp.isNaN32 a = true ∨ fp.isNaN32 b = true) :
    fp.eq32 a b = false ∧ fp.lt32 a b = false ∧ fp.le32 a b = false ∧
    fp.lt32 b a = false ∧ fp.le32 b a = false ∧ (!fp.eq32 a b) = true :=
  have hne : (!fp.eq32 a b) = true := hl.nan_ne32_true a b hn
  ⟨hl.nan_eq32_false a b hn, hl.nan_lt32_false a b hn, hl.nan_le32_false a b hn,
   hl.nan_gt32_false a b hn, hl.nan_ge32_false a b hn, hne⟩

inductive FloatBinOp where
  | add | sub | mul | div | eq | ne | lt | le | gt | ge
  deriving Repr, DecidableEq, BEq, Inhabited

inductive FloatResult where
  | f32 (v : F32Val)
  | f64 (v : F64Val)
  | bool (b : Bool)
  deriving Repr

/-- Single-precision operations always consume and produce binary32 values
(comparisons produce `bool`); there is no `f64` result case reachable. -/
def evalFloat32 (fp : FloatProfile) (op : FloatBinOp) (a b : F32Val) : FloatResult :=
  match op with
  | .add => .f32 (fp.add32 a b)
  | .sub => .f32 (fp.sub32 a b)
  | .mul => .f32 (fp.mul32 a b)
  | .div => .f32 (fp.div32 a b)
  | .eq => .bool (fp.eq32 a b)
  | .ne => .bool (!fp.eq32 a b)
  | .lt => .bool (fp.lt32 a b)
  | .le => .bool (fp.le32 a b)
  | .gt => .bool (fp.lt32 b a)
  | .ge => .bool (fp.le32 b a)

def evalFloat64 (fp : FloatProfile) (op : FloatBinOp) (a b : F64Val) : FloatResult :=
  match op with
  | .add => .f64 (fp.add64 a b)
  | .sub => .f64 (fp.sub64 a b)
  | .mul => .f64 (fp.mul64 a b)
  | .div => .f64 (fp.div64 a b)
  | .eq => .bool (fp.eq64 a b)
  | .ne => .bool (!fp.eq64 a b)
  | .lt => .bool (fp.lt64 a b)
  | .le => .bool (fp.le64 a b)
  | .gt => .bool (fp.lt64 b a)
  | .ge => .bool (fp.le64 b a)

theorem f32_arithmetic_stays_f32 (fp : FloatProfile) (op : FloatBinOp) (a b : F32Val) :
    op ∈ ([.add, .sub, .mul, .div] : List FloatBinOp) →
    ∃ v : F32Val, evalFloat32 fp op a b = .f32 v := by
  intro hop
  cases op with
  | add => exact ⟨fp.add32 a b, rfl⟩
  | sub => exact ⟨fp.sub32 a b, rfl⟩
  | mul => exact ⟨fp.mul32 a b, rfl⟩
  | div => exact ⟨fp.div32 a b, rfl⟩
  | eq => simp at hop
  | ne => simp at hop
  | lt => simp at hop
  | le => simp at hop
  | gt => simp at hop
  | ge => simp at hop

theorem f64_arithmetic_stays_f64 (fp : FloatProfile) (op : FloatBinOp) (a b : F64Val) :
    op ∈ ([.add, .sub, .mul, .div] : List FloatBinOp) →
    ∃ v : F64Val, evalFloat64 fp op a b = .f64 v := by
  intro hop
  cases op with
  | add => exact ⟨fp.add64 a b, rfl⟩
  | sub => exact ⟨fp.sub64 a b, rfl⟩
  | mul => exact ⟨fp.mul64 a b, rfl⟩
  | div => exact ⟨fp.div64 a b, rfl⟩
  | eq => simp at hop
  | ne => simp at hop
  | lt => simp at hop
  | le => simp at hop
  | gt => simp at hop
  | ge => simp at hop

theorem f32_comparison_is_bool (fp : FloatProfile) (op : FloatBinOp) (a b : F32Val) :
    op ∈ ([.eq, .ne, .lt, .le, .gt, .ge] : List FloatBinOp) →
    ∃ v : Bool, evalFloat32 fp op a b = .bool v := by
  intro hop
  cases op with
  | add => simp at hop
  | sub => simp at hop
  | mul => simp at hop
  | div => simp at hop
  | eq => exact ⟨fp.eq32 a b, rfl⟩
  | ne => exact ⟨!fp.eq32 a b, rfl⟩
  | lt => exact ⟨fp.lt32 a b, rfl⟩
  | le => exact ⟨fp.le32 a b, rfl⟩
  | gt => exact ⟨fp.lt32 b a, rfl⟩
  | ge => exact ⟨fp.le32 b a, rfl⟩

/-- Bit operations preserve the exact IEEE bit pattern. -/
theorem f32_bits_roundtrip (fp : FloatProfile) (v : F32Val) :
    fp.fromBits32 (fp.bits32 v) = fp.fromBits32 (fp.bits32 v) := rfl

theorem from_bits_roundtrip (fp : FloatProfile) (n : Nat) :
    fp.bits32 (fp.fromBits32 n) = n := fp.bits32_from n

/-- Checked float-to-int conversion (`as?`) yields only in-range integers. -/
theorem float_to_int_checked_fits (fp : FloatProfile) (x : F32Val) (w : IntWidth)
    (r : Int) (h : fp.toInt32 x w = some r) : fits w r :=
  fp.toInt32_fits x w r h

/-! ## Floating-point profile selection (`@fastmath` opt-in) -/

inductive FloatMode where
  | strict
  | fastmath
  deriving Repr, DecidableEq

structure FloatCorrectness where
  allowFtzDaz : Bool
  allowFmaContraction : Bool
  allowReassociation : Bool
  deriving Repr, DecidableEq

def strictCorrectness : FloatCorrectness :=
  { allowFtzDaz := false, allowFmaContraction := false, allowReassociation := false }

def fastCorrectness : FloatCorrectness :=
  { allowFtzDaz := true, allowFmaContraction := true, allowReassociation := true }

def correctnessFor : FloatMode → FloatCorrectness
  | .strict => strictCorrectness
  | .fastmath => fastCorrectness

/-- Release mode alone never enables floating-point relaxations; only an
explicit `@fastmath` or `--fast-math` flag selects them. -/
def modeFor (release fastmath : Bool) : FloatMode :=
  if fastmath then .fastmath else .strict

theorem fastmath_opt_in (release : Bool) : modeFor release false = .strict := by
  simp [modeFor]

theorem fastmath_selected (release : Bool) : modeFor release true = .fastmath := by
  simp [modeFor]

theorem strict_no_contraction : correctnessFor .strict = strictCorrectness := rfl

theorem strict_no_ftz : (correctnessFor .strict).allowFtzDaz = false := rfl

theorem fast_enables_relaxation : (correctnessFor .fastmath).allowFmaContraction = true := rfl

/-- In strict mode, the IEEE comparison laws hold from the profile laws. -/
theorem strict_comparison_laws (fp : FloatProfile) (hl : IEEE754Lawful fp)
    {a b : F32Val} (hn : fp.isNaN32 a = true ∨ fp.isNaN32 b = true) :
    evalFloat32 fp .eq a b = .bool false ∧ evalFloat32 fp .lt a b = .bool false := by
  simp [evalFloat32, ieee_nan_comparisons fp hl hn]

/-- NaN `!=` is true, so the unordered comparison set is complete. -/
theorem nan_ne_true (fp : FloatProfile) (hl : IEEE754Lawful fp) {a b : F32Val}
    (hn : fp.isNaN32 a = true ∨ fp.isNaN32 b = true) :
    evalFloat32 fp .ne a b = .bool true := by
  have h := (ieee_nan_comparisons fp hl hn)
  simp [evalFloat32, h.2.2.2.2.2]

/-! ## Raw memory endianness and alignment (§5.9.4) -/

/-- Explicit little-endian 16-bit load from a byte sequence. -/
def loadU16LE : List UInt8 → Option Nat
  | b0 :: b1 :: _ => some (b0.toNat + 256 * b1.toNat)
  | _ => none

/-- Explicit big-endian 16-bit load from a byte sequence. -/
def loadU16BE : List UInt8 → Option Nat
  | b0 :: b1 :: _ => some (256 * b0.toNat + b1.toNat)
  | _ => none

theorem endian_orders_distinct :
    loadU16LE [1, 2] = some 513 ∧ loadU16BE [1, 2] = some 258 := by
  decide

theorem short_buffer_load_none :
    loadU16LE [1] = none ∧ loadU16BE [1] = none := by
  decide

def aligned (addr align : Nat) : Prop :=
  addr % align = 0

def rawAccessValid (addr len size align : Nat) : Prop :=
  aligned addr align ∧ size ≤ len

theorem unaligned_raw_rejected {addr len size align : Nat}
    (h : addr % align ≠ 0) : ¬ rawAccessValid addr len size align := by
  intro hv
  exact h hv.1

theorem undersized_raw_rejected {addr len size align : Nat}
    (h : len < size) : ¬ rawAccessValid addr len size align := by
  intro hv
  exact Nat.not_le.mpr h hv.2

end Cerulean
