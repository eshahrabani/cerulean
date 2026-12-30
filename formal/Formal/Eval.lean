import Formal.Numeric
import Formal.Check

namespace Cerulean

/-! ### Evaluation results -/

structure RVal where
  val : TVal
  deriving Repr

inductive ERes where
  | val (st : State) (rv : RVal)
  | panic (st : State)
  | abort (st : State)
  | noFuel (st : State)
  | fault (st : State)
  deriving Repr

inductive MatchRes where
  | matched (bs : List (Name × TVal))
  | noMatch
  | noFuel
  deriving Repr

inductive EListRes where
  | ok (st : State) (vals : List RVal)
  | failed (res : ERes)

inductive ArgsRes where
  | ok (st : State) (bindings : List (Name × Binding)) (pending : Pending)
  | failed (res : ERes)

/-! ### State helpers -/

def State.setBindingT (st : State) (n : Name) (b : Binding) : State :=
  match st.frames with
  | [] => st
  | fr :: rest =>
      { st with frames := { fr with bindings := updateName fr.bindings n (fun _ => b) } :: rest }

def State.updateBindingT (st : State) (n : Name) (f : Binding → Binding) : State :=
  match st.frames with
  | [] => st
  | fr :: rest =>
      { st with frames := { fr with bindings := updateName fr.bindings n f } :: rest }

def State.insertBindingT (st : State) (n : Name) (b : Binding) : State :=
  match st.frames with
  | [] => st
  | fr :: rest =>
      { st with frames := { fr with bindings := insertName fr.bindings n b } :: rest }

def State.removeBindingT (st : State) (n : Name) : State :=
  match st.frames with
  | [] => st
  | fr :: rest =>
      { st with frames := { fr with bindings := removeName fr.bindings n } :: rest }

def State.popFrameT (st : State) : State :=
  match st.frames with
  | [] => st
  | _ :: rest => { st with frames := rest }

def State.addSharedBorrowT (st : State) (root : Name) : State :=
  match st.lookupBinding root with
  | none => st
  | some b =>
      if decide (b.info.mode = Mode.own) && !b.info.exclusiveBorrowed then
        st.setBindingT root
          { b with info := { b.info with sharedBorrows := b.info.sharedBorrows + 1 } }
      else st

def State.releaseOneSharedT (st : State) (root : Name) : State :=
  match st.lookupBinding root with
  | none => st
  | some b =>
      if b.info.sharedBorrows = 0 then st
      else
        st.setBindingT root
          { b with info := { b.info with sharedBorrows := b.info.sharedBorrows - 1 } }

def State.addExclusiveBorrowT (st : State) (root : Name) : State :=
  match st.lookupBinding root with
  | none => st
  | some b =>
      let writable :=
        decide (b.info.perm = Perm.owned) || decide (b.info.perm = Perm.exclusive)
      if decide (b.info.mode = Mode.own) && b.info.mutable && writable &&
         decide (b.info.sharedBorrows = 0) && !b.info.exclusiveBorrowed then
        st.setBindingT root
          { b with info := { b.info with exclusiveBorrowed := true } }
      else st

def State.releasePendingT : State → Pending → State
  | st, [] => st
  | st, (root, k) :: rest =>
      let st1 :=
        match st.lookupBinding root with
        | none => st
        | some b =>
            match k with
            | .shared =>
                if b.info.sharedBorrows = 0 then st
                else
                  st.setBindingT root
                    { b with
                        info :=
                          { b.info with sharedBorrows := b.info.sharedBorrows - 1 } }
            | .exclusive =>
                if b.info.exclusiveBorrowed then
                  st.setBindingT root
                    { b with info := { b.info with exclusiveBorrowed := false } }
                else st
      st1.releasePendingT rest

def applyBacksT : State → List (Name × TVal) → State
  | st, [] => st
  | st, (root, v) :: rest =>
      let st1 :=
        match st.lookupBinding root with
        | none => st
        | some b => st.setBindingT root { b with value := some v }
      applyBacksT st1 rest

def collectInoutBack (st : State) : List Param → List (ParamMode × Expr) →
    List (Name × TVal)
  | [], _ => []
  | _, [] => []
  | p :: ps, (m, e) :: rest =>
      let back := collectInoutBack st ps rest
      match m, e with
      | .inout, .place pl =>
          match st.lookupBinding p.name with
          | some b =>
              match b.value with
              | some v => (pl.root, v) :: back
              | none => back
          | none => back
      | _, _ => back

structure PlaceRef where
  root : Name
  binding : Binding
  path : List Name
  ty : Ty

def State.resolvePlace (st : State) (p : Place) : Option PlaceRef :=
  match st.lookupBinding p.root with
  | none => none
  | some b =>
      match Ty.pathType b.info.ty p.path with
      | none => none
      | some t => some { root := p.root, binding := b, path := p.path, ty := t }

def State.readPlace (st : State) (pr : PlaceRef) : Option TVal :=
  match pr.binding.value with
  | none => none
  | some v => v.getPath pr.path

/-! ### Pattern matching -/

mutual

def matchPattern : Nat → Pattern → TVal → MatchRes
  | 0, _, _ => .noFuel
  | _n + 1, .wild, _ => .matched []
  | _n + 1, .bind x, v => .matched [(x, v)]
  | n + 1, .variant tag pats, v =>
      match v with
      | .variant _ tag' args =>
          if tag == tag' then matchPatterns n pats args else .noMatch
      | _ => .noMatch

def matchPatterns : Nat → List Pattern → List TVal → MatchRes
  | 0, _, _ => .noFuel
  | _n + 1, [], [] => .matched []
  | n + 1, p :: ps, v :: vs =>
      match matchPattern n p v with
      | .noMatch => .noMatch
      | .noFuel => .noFuel
      | .matched bs1 =>
          match matchPatterns n ps vs with
          | .noMatch => .noMatch
          | .noFuel => .noFuel
          | .matched bs2 => .matched (bs1 ++ bs2)
  | _n + 1, _, _ => .noMatch

end

/-! ### Float helpers for CoreSafe evaluation -/

def f32NanBits : Nat := 2143289344
def f64NanBits : Nat := 9221120237041090560

def floatArith (fmt : FloatFormat) (op : FloatOp) (nanBits : Nat)
    (a b : Nat) : Nat :=
  match FVal.fromBits fmt a, FVal.fromBits fmt b with
  | some x, some y => (defaultOp fmt op x y false).toBits fmt
  | _, _ => nanBits

def floatFlipSign (width : Nat) (bits : Nat) : Nat :=
  let b := bits % 2 ^ width
  b ^ 2 ^ (width - 1)

def fvalCmp (x y : FVal) : Ordering :=
  match x, y with
  | .inf true, .inf true => .eq
  | .inf false, .inf false => .eq
  | .inf true, _ => .lt
  | _, .inf true => .gt
  | .inf false, _ => .gt
  | _, .inf false => .lt
  | _, _ =>
      let rx := x.toRat
      let ry := y.toRat
      if rx < ry then .lt else if ry < rx then .gt else .eq

def floatCmp (fmt : FloatFormat) (a b : Nat) : Option Ordering :=
  match FVal.fromBits fmt a, FVal.fromBits fmt b with
  | some x, some y => some (fvalCmp x y)
  | _, _ => none

def intBinop (op : BinOp) (a b : Int) : Option Int :=
  match op with
  | .add => some (a + b)
  | .sub => some (a - b)
  | .mul => some (a * b)
  | .div => if b = 0 then none else some (a / b)
  | .rem => if b = 0 then none else some (a % b)
  | _ => none

def evalIntCmp (op : BinOp) (a b : Int) : Option Bool :=
  match op with
  | .eq => some (a = b)
  | .ne => some (a != b)
  | .lt => some (a < b)
  | .le => some (a <= b)
  | .gt => some (a > b)
  | .ge => some (a >= b)
  | _ => none

def evalBoolCmp (op : BinOp) (a b : Bool) : Option Bool :=
  match op with
  | .eq => some (a = b)
  | .ne => some (a != b)
  | .and => some (a && b)
  | .or => some (a || b)
  | _ => none

def evalFloatCmp (op : BinOp) (fmt : FloatFormat) (a b : Nat) : Option Bool :=
  match op, floatCmp fmt a b with
  | .eq, some .eq => some true
  | .eq, some _ => some false
  | .ne, none => some true
  | .ne, some .eq => some false
  | .ne, some _ => some true
  | .lt, some .lt => some true
  | .lt, some _ => some false
  | .le, some .lt => some true
  | .le, some .eq => some true
  | .le, some _ => some false
  | .gt, some .gt => some true
  | .gt, some _ => some false
  | .ge, some .gt => some true
  | .ge, some .eq => some true
  | .ge, some _ => some false
  | _, _ => none

def evalBinopVals (op : BinOp) (a b : TVal) : Option TVal :=
  match op, a, b with
  | .and, .bool x, .bool y => some (.bool (x && y))
  | .or, .bool x, .bool y => some (.bool (x || y))
  | .eq, .unit, .unit => some (.bool true)
  | .ne, .unit, .unit => some (.bool false)
  | .eq, .bool x, .bool y => some (.bool (x = y))
  | .ne, .bool x, .bool y => some (.bool (x != y))
  | .eq, .int _ x, .int _ y => some (.bool (x = y))
  | .ne, .int _ x, .int _ y => some (.bool (x != y))
  | .eq, .f32 x, .f32 y =>
      match evalFloatCmp .eq f32Fmt x y with
      | some r => some (.bool r)
      | none => some (.bool false)
  | .ne, .f32 x, .f32 y =>
      match evalFloatCmp .ne f32Fmt x y with
      | some r => some (.bool r)
      | none => some (.bool true)
  | .eq, .f64 x, .f64 y =>
      match evalFloatCmp .eq f64Fmt x y with
      | some r => some (.bool r)
      | none => some (.bool false)
  | .ne, .f64 x, .f64 y =>
      match evalFloatCmp .ne f64Fmt x y with
      | some r => some (.bool r)
      | none => some (.bool true)
  | .lt, .int _ x, .int _ y => some (.bool (x < y))
  | .le, .int _ x, .int _ y => some (.bool (x <= y))
  | .gt, .int _ x, .int _ y => some (.bool (x > y))
  | .ge, .int _ x, .int _ y => some (.bool (x >= y))
  | .lt, .f32 x, .f32 y => (evalFloatCmp .lt f32Fmt x y).map TVal.bool
  | .le, .f32 x, .f32 y => (evalFloatCmp .le f32Fmt x y).map TVal.bool
  | .gt, .f32 x, .f32 y => (evalFloatCmp .gt f32Fmt x y).map TVal.bool
  | .ge, .f32 x, .f32 y => (evalFloatCmp .ge f32Fmt x y).map TVal.bool
  | .lt, .f64 x, .f64 y => (evalFloatCmp .lt f64Fmt x y).map TVal.bool
  | .le, .f64 x, .f64 y => (evalFloatCmp .le f64Fmt x y).map TVal.bool
  | .gt, .f64 x, .f64 y => (evalFloatCmp .gt f64Fmt x y).map TVal.bool
  | .ge, .f64 x, .f64 y => (evalFloatCmp .ge f64Fmt x y).map TVal.bool
  | .add, .int w x, .int _ y => (intBinop .add x y).map (fun r => .int w r)
  | .sub, .int w x, .int _ y => (intBinop .sub x y).map (fun r => .int w r)
  | .mul, .int w x, .int _ y => (intBinop .mul x y).map (fun r => .int w r)
  | .div, .int w x, .int _ y => (intBinop .div x y).map (fun r => .int w r)
  | .rem, .int w x, .int _ y => (intBinop .rem x y).map (fun r => .int w r)
  | .add, .f32 x, .f32 y => some (.f32 (floatArith f32Fmt .add f32NanBits x y))
  | .sub, .f32 x, .f32 y => some (.f32 (floatArith f32Fmt .sub f32NanBits x y))
  | .mul, .f32 x, .f32 y => some (.f32 (floatArith f32Fmt .mul f32NanBits x y))
  | .div, .f32 x, .f32 y => some (.f32 (floatArith f32Fmt .div f32NanBits x y))
  | .add, .f64 x, .f64 y => some (.f64 (floatArith f64Fmt .add f64NanBits x y))
  | .sub, .f64 x, .f64 y => some (.f64 (floatArith f64Fmt .sub f64NanBits x y))
  | .mul, .f64 x, .f64 y => some (.f64 (floatArith f64Fmt .mul f64NanBits x y))
  | .div, .f64 x, .f64 y => some (.f64 (floatArith f64Fmt .div f64NanBits x y))
  | _, _, _ => none

def evalUnopVal (op : UnOp) (v : TVal) : Option TVal :=
  match op, v with
  | .not, .bool b => some (.bool (!b))
  | .neg, .int w x => some (.int w (-x))
  | .neg, .f32 bits => some (.f32 (floatFlipSign 32 bits))
  | .neg, .f64 bits => some (.f64 (floatFlipSign 64 bits))
  | _, _ => none

def addMatchBindings : State → List (Name × TVal) → State
  | st, [] => st
  | st, (x, v) :: rest =>
      let st1 :=
        st.insertBindingT x
          { info :=
              { ty := v.ty, perm := .owned, mode := .own, mutable := false
              , sharedBorrows := 0, exclusiveBorrowed := false }
          , value := some v }
      addMatchBindings st1 rest

def cleanupMatchBindingsT : State → List (Name × TVal) → State
  | st, [] => st
  | st, (x, _) :: rest =>
      cleanupMatchBindingsT (st.removeBindingT x) rest

def fieldVals : List (Name × Expr) → List RVal → List (Name × TVal)
  | fields, vals => (fields.zip vals).map (fun p => (p.1.1, p.2.val))

def evalAssign (st : State) (root : Name) (info : LocalInfo) (rv : RVal) : ERes :=
  .val
    (st.setBindingT root
      { info := { info with mode := Mode.own }
      , value := some rv.val })
    { val := .unit }

/-! ### Main evaluator -/

mutual

def evalExpr (prog : Program) : Nat → State → Expr → ERes
  | 0, st, _ => .noFuel st
  | n + 1, st, e =>
      match e with
      | .lit l =>
          match l with
          | .unit => .val st { val := .unit }
          | .bool b => .val st { val := .bool b }
          | .int w v => .val st { val := .int w v }
          | .f32 bits => .val st { val := .f32 bits }
          | .f64 bits => .val st { val := .f64 bits }
          | .text s => .val st { val := .text s }
      | .place p =>
          match st.resolvePlace p with
          | none => .fault st
          | some pr =>
              if pr.ty.isCopy then
                if decide (pr.binding.info.mode = Mode.own) &&
                   !pr.binding.info.exclusiveBorrowed then
                  match st.readPlace pr with
                  | some v => .val st { val := v }
                  | none => .fault st
                else .fault st
              else
                if p.path.isEmpty && decide (pr.binding.info.perm = Perm.owned) &&
                   decide (pr.binding.info.mode = Mode.own) &&
                   decide (pr.binding.info.sharedBorrows = 0) &&
                   !pr.binding.info.exclusiveBorrowed then
                  match pr.binding.value with
                  | none => .fault st
                  | some v =>
                      .val
                        (st.setBindingT p.root
                          { pr.binding with
                              info := { pr.binding.info with mode := Mode.moved }
                            , value := none })
                        { val := v }
                else .fault st
      | .unop op e1 =>
          match evalExpr prog n st e1 with
          | .val st1 rv =>
              match evalUnopVal op rv.val with
              | some v => .val st1 { val := v }
              | none => .panic st1
          | .panic st1 => .panic st1
          | .abort st1 => .abort st1
          | .noFuel st1 => .noFuel st1
          | .fault st1 => .fault st1
      | .binop op a b =>
          match evalExpr prog n st a with
          | .val st1 rva =>
              match evalExpr prog n st1 b with
              | .val st2 rvb =>
                  match evalBinopVals op rva.val rvb.val with
                  | some v => .val st2 { val := v }
                  | none => .panic st2
              | .panic st2 => .panic st2
              | .abort st2 => .abort st2
              | .noFuel st2 => .noFuel st2
              | .fault st2 => .fault st2
          | .panic st1 => .panic st1
          | .abort st1 => .abort st1
          | .noFuel st1 => .noFuel st1
          | .fault st1 => .fault st1
      | .letE x mutable tyOpt initOpt body =>
          match initOpt with
          | none =>
              match tyOpt with
              | none => .fault st
              | some T =>
                  let st1 :=
                    st.insertBindingT x
                      { info :=
                          { ty := T, perm := .owned, mode := .uninit, mutable := mutable
                          , sharedBorrows := 0, exclusiveBorrowed := false }
                      , value := none }
                  evalLetBody prog n st1 x body
          | some e1 =>
              match evalExpr prog n st e1 with
              | .val st1 rv =>
                  let ty := match tyOpt with | some T => T | none => rv.val.ty
                  let st2 :=
                    st1.insertBindingT x
                      { info :=
                          { ty := ty, perm := .owned, mode := .own, mutable := mutable
                          , sharedBorrows := 0, exclusiveBorrowed := false }
                      , value := some rv.val }
                  evalLetBody prog n st2 x body
              | .panic st1 => .panic st1
              | .abort st1 => .abort st1
              | .noFuel st1 => .noFuel st1
              | .fault st1 => .fault st1
      | .assign p e1 =>
          if !p.path.isEmpty then .fault st
          else
            match st.lookupBinding p.root with
            | none => .fault st
            | some b0 =>
                let writable :=
                  decide (b0.info.perm = Perm.owned) || decide (b0.info.perm = Perm.exclusive)
                let mutOK := b0.info.mutable ||
                  (decide (b0.info.perm = Perm.owned) && decide (b0.info.mode = Mode.uninit))
                if writable && mutOK && !decide (b0.info.mode = Mode.dropped) &&
                   decide (b0.info.sharedBorrows = 0) && !b0.info.exclusiveBorrowed then
                  match evalExpr prog n st e1 with
                  | .val st1 rv => evalAssign st1 p.root b0.info rv
                  | .panic st1 => .panic st1
                  | .abort st1 => .abort st1
                  | .noFuel st1 => .noFuel st1
                  | .fault st1 => .fault st1
                else .fault st
      | .seq a b =>
          match evalExpr prog n st a with
          | .val st1 _ => evalExpr prog n st1 b
          | .panic st1 => .panic st1
          | .abort st1 => .abort st1
          | .noFuel st1 => .noFuel st1
          | .fault st1 => .fault st1
      | .ifE c t f =>
          match evalExpr prog n st c with
          | .val st1 rv =>
              match rv.val with
              | .bool true => evalExpr prog n st1 t
              | .bool false => evalExpr prog n st1 f
              | _ => .fault st1
          | .panic st1 => .panic st1
          | .abort st1 => .abort st1
          | .noFuel st1 => .noFuel st1
          | .fault st1 => .fault st1
      | .matchE scrut arms =>
          match evalExpr prog n st scrut with
          | .val st1 rv => evalMatchArms prog n st1 rv arms
          | .panic st1 => .panic st1
          | .abort st1 => .abort st1
          | .noFuel st1 => .noFuel st1
          | .fault st1 => .fault st1
      | .whileE cond body =>
          match evalExpr prog n st cond with
          | .val st1 rv =>
              match rv.val with
              | .bool true =>
                  match evalExpr prog n st1 body with
                  | .val st2 _ => evalExpr prog n st2 (.whileE cond body)
                  | .panic st2 => .panic st2
                  | .abort st2 => .abort st2
                  | .noFuel st2 => .noFuel st2
                  | .fault st2 => .fault st2
              | .bool false => .val st1 { val := .unit }
              | _ => .fault st1
          | .panic st1 => .panic st1
          | .abort st1 => .abort st1
          | .noFuel st1 => .noFuel st1
          | .fault st1 => .fault st1
      | .call f args => evalCall prog n st f args
      | .prod fields =>
          match evalExprList prog n st (fields.map (fun f => f.2)) with
          | .failed res => res
          | .ok st1 vals =>
              let all := fieldVals fields vals
              let ty := Ty.prod (all.map (fun f => (f.1, f.2.ty)))
              .val st1 { val := .prod ty all }
      | .variant ty tag args =>
          match evalExprList prog n st args with
          | .failed res => res
          | .ok st1 vals =>
              let vs := vals.map (fun rv => rv.val)
              .val st1 { val := .variant ty tag vs }
      | .panicE => .panic st
      | .abortE => .abort st
      | .attenuate e1 allowed =>
          match evalExpr prog n st e1 with
          | .val st1 rv =>
              match rv.val with
              | .cap kind scope =>
                  let scope' := scope.filter (fun x => allowed.contains x)
                  .val st1 { val := .cap kind scope' }
              | _ => .fault st1
          | .panic st1 => .panic st1
          | .abort st1 => .abort st1
          | .noFuel st1 => .noFuel st1
          | .fault st1 => .fault st1
      | .capsGet root c =>
          if !root.path.isEmpty then .fault st
          else
            match st.lookupBinding root.root with
            | none => .fault st
            | some b =>
                match b.info.ty with
                | .caps =>
                    if decide (b.info.mode = Mode.own) && !b.info.exclusiveBorrowed then
                      match b.value with
                      | some (.caps authority) =>
                          .val st { val := .cap c (authority.scopeOf c) }
                      | _ => .fault st
                    else .fault st
                | _ => .fault st
      | .capOp croot op args => evalCapOp prog n st croot op args
      | .unsafeE e1 =>
          let st0 := { st with unsafeEvents := "unsafe" :: st.unsafeEvents }
          evalExpr prog n st0 e1
      | .foreignCall name args => evalTrust prog n st name args
      | .intrinsicCall name args => evalTrust prog n st name args
      | .asmBlock name args => evalTrust prog n st name args

def evalLetBody (prog : Program) : Nat → State → Name → Expr → ERes
  | 0, st, _, _ => .noFuel st
  | n + 1, st, x, body =>
      match evalExpr prog n st body with
      | .val st1 rv => .val (st1.removeBindingT x) rv
      | .panic st1 => .panic (st1.removeBindingT x)
      | .abort st1 => .abort (st1.removeBindingT x)
      | .noFuel st1 => .noFuel st1
      | .fault st1 => .fault st1

def evalMatchArms (prog : Program) :
    Nat → State → RVal → List (Pattern × Expr) → ERes
  | 0, st, _, _ => .noFuel st
  | n + 1, st, rv, arms =>
      match arms with
      | [] => .panic st
      | (pat, body) :: rest =>
          match matchPattern (n + 1) pat rv.val with
          | .noFuel => .noFuel st
          | .noMatch => evalMatchArms prog n st rv rest
          | .matched bs =>
              let st1 := addMatchBindings st bs
              match evalExpr prog n st1 body with
              | .val st2 rvBody => .val (cleanupMatchBindingsT st2 bs) rvBody
              | .panic st2 => .panic (cleanupMatchBindingsT st2 bs)
              | .abort st2 => .abort (cleanupMatchBindingsT st2 bs)
              | .noFuel st2 => .noFuel st2
              | .fault st2 => .fault st2

def evalExprList (prog : Program) : Nat → State → List Expr → EListRes
  | 0, st, _ => .failed (.noFuel st)
  | _n + 1, st, [] => .ok st []
  | n + 1, st, e :: es =>
      match evalExpr prog n st e with
      | .val st1 rv =>
          match evalExprList prog n st1 es with
          | .ok st2 vals => .ok st2 (rv :: vals)
          | .failed res => .failed res
      | .panic st1 => .failed (.panic st1)
      | .abort st1 => .failed (.abort st1)
      | .noFuel st1 => .failed (.noFuel st1)
      | .fault st1 => .failed (.fault st1)


def evalCallArgs (prog : Program) :
    Nat → State → List (Name × Binding) → Pending →
      List Param → List (ParamMode × Expr) → ArgsRes
  | 0, st, _, _, _, _ => .failed (.noFuel st)
  | _n + 1, st, bindings, pending, [], [] => .ok st bindings pending
  | n + 1, st, bindings, pending, p :: ps, (m, e) :: rest =>
      match m, p.mode with
      | .shared, .shared =>
          match e with
          | .place pl =>
              match st.resolvePlace pl with
              | none => .failed (.fault st)
              | some pr =>
                  if decide (pr.binding.info.mode = Mode.own) &&
                     !pr.binding.info.exclusiveBorrowed then
                    match st.readPlace pr with
                    | none => .failed (.fault st)
                    | some v =>
                        let st1 := st.addSharedBorrowT pl.root
                        let subj : Binding :=
                          { info :=
                              { ty := p.ty, perm := .shared, mode := .own
                              , mutable := false, sharedBorrows := 0
                              , exclusiveBorrowed := false }
                          , value := some v }
                        evalCallArgs prog n st1 (bindings ++ [(p.name, subj)])
                          ((pl.root, BorrowKind.shared) :: pending) ps rest
                  else .failed (.fault st)
          | _ => .failed (.fault st)
      | .inout, .inout =>
          match e with
          | .place pl =>
              if !pl.path.isEmpty then .failed (.fault st)
              else
                match st.resolvePlace pl with
                | none => .failed (.fault st)
                | some pr =>
                    let writable :=
                      decide (pr.binding.info.perm = Perm.owned) ||
                      decide (pr.binding.info.perm = Perm.exclusive)
                    if decide (pr.binding.info.mode = Mode.own) &&
                       pr.binding.info.mutable && writable &&
                       decide (pr.binding.info.sharedBorrows = 0) &&
                       !pr.binding.info.exclusiveBorrowed then
                      match pr.binding.value with
                      | none => .failed (.fault st)
                      | some v =>
                          let st1 := st.addExclusiveBorrowT pl.root
                          let subj : Binding :=
                            { info :=
                                { ty := p.ty, perm := .exclusive, mode := .own
                                , mutable := true, sharedBorrows := 0
                                , exclusiveBorrowed := false }
                            , value := some v }
                          evalCallArgs prog n st1 (bindings ++ [(p.name, subj)])
                            ((pl.root, BorrowKind.exclusive) :: pending) ps rest
                    else .failed (.fault st)
          | _ => .failed (.fault st)
      | .take, .take =>
          match evalExpr prog n st e with
          | .val st1 rv =>
              let subj : Binding :=
                { info :=
                    { ty := p.ty, perm := .owned, mode := .own
                    , mutable := false, sharedBorrows := 0
                    , exclusiveBorrowed := false }
                , value := some rv.val }
              evalCallArgs prog n st1 (bindings ++ [(p.name, subj)])
                pending ps rest
          | .panic st1 => .failed (.panic (st1.releasePendingT pending))
          | .abort st1 => .failed (.abort (st1.releasePendingT pending))
          | .noFuel st1 => .failed (.noFuel st1)
          | .fault st1 => .failed (.fault st1)
      | _, _ => .failed (.fault st)
  | _n + 1, st, _, _, _, _ => .failed (.fault st)

def evalCapOp (prog : Program) : Nat → State → Place → Name → List Expr → ERes
  | 0, st, _, _, _ => .noFuel st
  | n + 1, st, croot, op, args =>
      if !croot.path.isEmpty then .fault st
      else
        match st.lookupBinding croot.root with
        | none => .fault st
        | some b =>
            match b.info.ty with
            | .cap kind =>
                if decide (b.info.mode = Mode.own) && !b.info.exclusiveBorrowed &&
                   kind.ops.contains op then
                  match b.value with
                  | some (.cap k scope) =>
                      if k = kind then
                        let st1 := st.addSharedBorrowT croot.root
                        match evalExprList prog n st1 args with
                        | .failed res =>
                            match res with
                            | .val _ _ => .fault st1
                            | .panic st2 => .panic (st2.releaseOneSharedT croot.root)
                            | .abort st2 => .abort (st2.releaseOneSharedT croot.root)
                            | .noFuel st2 => .noFuel (st2.releaseOneSharedT croot.root)
                            | .fault st2 => .fault st2
                        | .ok st2 _ =>
                            .val
                              { (st2.releaseOneSharedT croot.root) with
                                capLog := (kind, op, scope) ::
                                  (st2.releaseOneSharedT croot.root).capLog }
                              { val := .unit }
                      else .fault st
                  | _ => .fault st
                else .fault st
            | _ => .fault st

def evalTrust (prog : Program) : Nat → State → Name → List Expr → ERes
  | 0, st, _, _ => .noFuel st
  | n + 1, st, name, args =>
      let st0 := { st with unsafeEvents := name :: st.unsafeEvents }
      match evalExprList prog n st0 args with
      | .failed res => res
      | .ok st1 _ => .val st1 { val := .unit }

def evalCall (prog : Program) : Nat → State → Name → List (ParamMode × Expr) → ERes
  | 0, st, _, _ => .noFuel st
  | n + 1, st, f, args =>
      match lookupName prog.funcs f with
      | none => .fault st
      | some fd =>
          match evalCallArgs prog n st [] [] fd.sig.params args with
          | .failed res => res
          | .ok stArgs bindings pending =>
              let stPush : State :=
                { stArgs with frames := { func := f, bindings := bindings } :: stArgs.frames }
              match evalExpr prog n stPush fd.body with
              | .val stBody rv =>
                  let stCaller := stBody.popFrameT
                  let stRel := stCaller.releasePendingT pending
                  .val stRel rv
              | .panic stBody =>
                  .panic ((stBody.popFrameT).releasePendingT pending)
              | .abort stBody =>
                  .abort ((stBody.popFrameT).releasePendingT pending)
              | .noFuel stBody => .noFuel stBody
              | .fault stBody => .fault stBody

end

def emptyState : State :=
  { frames := [], unsafeEvents := [], capLog := [] }

/-- Evaluate a whole program from an initial capability authority. -/
def evalProgram (fuel : Nat) (prog : Program) (initAuthority : CapScope) : ERes :=
  match lookupName prog.funcs prog.entry with
  | none => .fault emptyState
  | some fd =>
      match fd.sig.params with
      | [p] =>
          let capsBinding : Binding :=
            { info := paramInfo p, value := some (.caps initAuthority) }
          let st0 : State :=
            { frames := [ { func := prog.entry, bindings := [(p.name, capsBinding)] } ]
            , unsafeEvents := []
            , capLog := [] }
          match evalExpr prog fuel st0 fd.body with
          | .val stBody rv => .val stBody.popFrameT rv
          | .panic stBody => .panic stBody.popFrameT
          | .abort stBody => .abort stBody.popFrameT
          | .noFuel stBody => .noFuel stBody
          | .fault stBody => .fault stBody
      | _ => .fault emptyState

end Cerulean
