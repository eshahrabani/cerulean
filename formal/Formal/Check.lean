import Formal.Core

namespace Cerulean

/-! ### Checker helper predicates -/

def Ty.isNumeric : Ty → Bool
  | .int _ | .f32 | .f64 => true
  | _ => false

def paramPerm : ParamMode → Perm
  | .shared => .shared
  | .inout => .exclusive
  | .take => .owned

def paramInfo (p : Param) : LocalInfo :=
  { ty := p.ty
  , perm := paramPerm p.mode
  , mode := .own
  , mutable := (match p.mode with | .inout => true | _ => false)
  , sharedBorrows := 0
  , exclusiveBorrowed := false }

def variantPayload? (ty : Ty) (tag : Name) : Option (List Ty) :=
  match ty with
  | .option t =>
      if tag == "None" then some []
      else if tag == "Some" then some [t]
      else none
  | .result t e =>
      if tag == "Ok" then some [t]
      else if tag == "Err" then some [e]
      else none
  | .sum vs => lookupName vs tag
  | _ => none

inductive BorrowKind where
  | shared
  | exclusive
  deriving DecidableEq, Repr

abbrev Pending := List (Name × BorrowKind)

def localInfoBeqF (n : Nat) (a b : LocalInfo) : Bool :=
  tyBeqF n a.ty b.ty &&
  (match a.perm, b.perm with
   | .owned, .owned => true
   | .shared, .shared => true
   | .exclusive, .exclusive => true
   | _, _ => false) &&
  (match a.mode, b.mode with
   | .own, .own => true
   | .moved, .moved => true
   | .uninit, .uninit => true
   | .dropped, .dropped => true
   | _, _ => false) &&
  decide (a.mutable = b.mutable) &&
  decide (a.sharedBorrows = b.sharedBorrows) &&
  decide (a.exclusiveBorrowed = b.exclusiveBorrowed)

def ctxBeqF (n : Nat) (c1 c2 : Ctx) : Bool :=
  listPairBeq (fun a b => if a.1 = b.1 then localInfoBeqF n a.2 b.2 else false) c1 c2

def typesBeqF (n : Nat) (ts us : List Ty) : Bool :=
  listPairBeq (tyBeqF n) ts us

def unopResult (op : UnOp) (t : Ty) : Option Ty :=
  match op with
  | .neg => if t.isNumeric then some t else none
  | .not =>
      match t with
      | .bool => some .bool
      | _ => none

def binopResult (n : Nat) (op : BinOp) (a b : Ty) : Option Ty :=
  match op with
  | .add | .sub | .mul | .div | .rem =>
      if tyBeqF n a b && a.isNumeric then some a else none
  | .eq | .ne =>
      if tyBeqF n a b && a.isCopy then some .bool else none
  | .lt | .le | .gt | .ge =>
      if tyBeqF n a b && a.isNumeric then some .bool else none
  | .and | .or =>
      match a, b with
      | .bool, .bool => some .bool
      | _, _ => none

def checkPlaceRead (ctx : Ctx) (p : Place) : Except String (Ty × Ctx) :=
  match lookupName ctx p.root with
  | none => .error "unknown place"
  | some info =>
      match Ty.pathType info.ty p.path with
      | none => .error "bad field path"
      | some t =>
          if t.isCopy then
            if decide (info.mode = Mode.own) && !info.exclusiveBorrowed then
              .ok (t, ctx)
            else .error "copy place unavailable"
          else
            if p.path.isEmpty && decide (info.perm = Perm.owned) &&
               decide (info.mode = Mode.own) && info.sharedBorrows == 0 &&
               !info.exclusiveBorrowed then
              .ok (t, updateName ctx p.root (fun _ => { info with mode := Mode.moved }))
            else .error "cannot move place"

def releaseBorrows (ctx : Ctx) : Pending → Except String Ctx
  | [] => .ok ctx
  | (n, k) :: rest =>
      match lookupName ctx n with
      | none => .error "borrow release: unknown binding"
      | some li =>
          match k with
          | .shared =>
              if li.sharedBorrows = 0 then
                .error "shared borrow underflow"
              else
                releaseBorrows
                  (updateName ctx n (fun i => { i with sharedBorrows := i.sharedBorrows - 1 }))
                  rest
          | .exclusive =>
              if !li.exclusiveBorrowed then
                .error "exclusive borrow mismatch"
              else
                releaseBorrows
                  (updateName ctx n (fun i => { i with exclusiveBorrowed := false }))
                  rest

def cleanupBindings (ctx : Ctx) : List (Name × Ty) → Except String Ctx
  | [] => .ok ctx
  | (x, _) :: rest =>
      match lookupName ctx x with
      | none => .error "scope cleanup: missing binding"
      | some li =>
          if li.sharedBorrows == 0 && !li.exclusiveBorrowed then
            cleanupBindings (removeName ctx x) rest
          else .error "scope cleanup: borrowed local"

def addOwnedBindings (ctx : Ctx) (binds : List (Name × Ty)) : Ctx :=
  binds.foldl
    (fun c b =>
      insertName c b.1
        { ty := b.2
        , perm := .owned
        , mode := .own
        , mutable := false
        , sharedBorrows := 0
        , exclusiveBorrowed := false })
    ctx

def cleanupParams (ctx : Ctx) : List Param → Except String Ctx
  | [] => .ok ctx
  | p :: ps =>
      match lookupName ctx p.name with
      | none => .error "parameter cleanup: missing binding"
      | some li =>
          if li.sharedBorrows == 0 && !li.exclusiveBorrowed then
            cleanupParams (removeName ctx p.name) ps
          else .error "parameter cleanup: borrowed local"

mutual

def checkPattern : Nat → Ty → Pattern → Except String (List (Name × Ty))
  | 0, _, _ => .error "out of fuel"
  | _n + 1, _, .wild => .ok []
  | _n + 1, T, .bind x => .ok [(x, T)]
  | n + 1, T, .variant tag pats =>
      match variantPayload? T tag with
      | none => .error "unknown pattern variant"
      | some payloads => checkPatterns n payloads pats

def checkPatterns : Nat → List Ty → List Pattern → Except String (List (Name × Ty))
  | 0, _, _ => .error "out of fuel"
  | _n + 1, [], [] => .ok []
  | n + 1, t :: ts, p :: ps =>
      match checkPattern n t p with
      | .error err => .error err
      | .ok bs1 =>
          match checkPatterns n ts ps with
          | .error err => .error err
          | .ok bs2 => .ok (bs1 ++ bs2)
  | _n + 1, _, _ => .error "pattern arity mismatch"

end

mutual

def checkExpr (funcs : List (Name × FunDef)) :
    Nat → Bool → Ctx → Expr → Except String (Ty × Ctx)
  | 0, _, _, _ => .error "out of fuel"
  | n + 1, u, ctx, e =>
      match e with
      | .lit l =>
          match l with
          | .unit => .ok (.unit, ctx)
          | .bool _ => .ok (.bool, ctx)
          | .int w _ => .ok (.int w, ctx)
          | .f32 _ => .ok (.f32, ctx)
          | .f64 _ => .ok (.f64, ctx)
          | .text _ => .ok (.text, ctx)
      | .place p => checkPlaceRead ctx p
      | .unop op e1 =>
          match checkExpr funcs n u ctx e1 with
          | .error err => .error err
          | .ok (T, ctx1) =>
              match unopResult op T with
              | none => .error "bad unary operand"
              | some R => .ok (R, ctx1)
      | .binop op a b =>
          match checkExpr funcs n u ctx a with
          | .error err => .error err
          | .ok (Ta, ctx1) =>
              match checkExpr funcs n u ctx1 b with
              | .error err => .error err
              | .ok (Tb, ctx2) =>
                  match binopResult (n + 1) op Ta Tb with
                  | none => .error "bad binary operands"
                  | some R => .ok (R, ctx2)
      | .letE x mutable tyOpt initOpt body =>
          if (lookupName ctx x).isSome then
            .error "shadowing"
          else
            match initOpt with
            | none =>
                match tyOpt with
                | none => .error "let without type or initializer"
                | some T =>
                    let li : LocalInfo :=
                      { ty := T, perm := .owned, mode := .uninit, mutable := mutable
                      , sharedBorrows := 0, exclusiveBorrowed := false }
                    checkLetBody funcs n u ctx x li body
            | some e1 =>
                match checkExpr funcs n u ctx e1 with
                | .error err => .error err
                | .ok (Te, ctx1) =>
                    match tyOpt with
                    | some T =>
                        if tyBeqF (n + 1) Te T && (lookupName ctx1 x).isNone then
                          let li : LocalInfo :=
                            { ty := T, perm := .owned, mode := .own, mutable := mutable
                            , sharedBorrows := 0, exclusiveBorrowed := false }
                          checkLetBody funcs n u ctx1 x li body
                        else .error "initializer type mismatch or shadowing"
                    | none =>
                        if (lookupName ctx1 x).isNone then
                          let li : LocalInfo :=
                            { ty := Te, perm := .owned, mode := .own, mutable := mutable
                            , sharedBorrows := 0, exclusiveBorrowed := false }
                          checkLetBody funcs n u ctx1 x li body
                        else .error "shadowing after initializer" 
      | .assign p e1 =>
          if !p.path.isEmpty then
            .error "assignment to non-root place"
          else
            match lookupName ctx p.root with
            | none => .error "unknown assignment target"
            | some info =>
                if (decide (info.perm = Perm.owned) || decide (info.perm = Perm.exclusive)) &&
                   (info.mutable ||
                     (decide (info.perm = Perm.owned) &&
                      decide (info.mode = Mode.uninit))) &&
                   !decide (info.mode = Mode.dropped) &&
                   info.sharedBorrows == 0 &&
                   !info.exclusiveBorrowed then
                  match checkExpr funcs n u ctx e1 with
                  | .error err => .error err
                  | .ok (Te, ctx1) =>
                      if tyBeqF (n + 1) Te info.ty then
                        .ok (.unit, updateName ctx1 p.root (fun _ => { info with mode := Mode.own }))
                      else .error "assignment type mismatch"
                else .error "assignment target not writable"
      | .seq a b =>
          match checkExpr funcs n u ctx a with
          | .error err => .error err
          | .ok (_, ctx1) => checkExpr funcs n u ctx1 b
      | .ifE c t f =>
          match checkExpr funcs n u ctx c with
          | .error err => .error err
          | .ok (Tc, ctx1) =>
              match Tc with
              | .bool =>
                  match checkExpr funcs n u ctx1 t with
                  | .error err => .error err
                  | .ok (Tt, ctxT) =>
                      match checkExpr funcs n u ctx1 f with
                      | .error err => .error err
                      | .ok (Tf, ctxF) =>
                          if tyBeqF (n + 1) Tt Tf && ctxBeqF (n + 1) ctxT ctxF then
                            .ok (Tt, ctxT)
                          else .error "if branch mismatch"
              | _ => .error "if condition not bool"
      | .matchE scrut arms =>
          match checkExpr funcs n u ctx scrut with
          | .error err => .error err
          | .ok (Ts, ctx1) => checkMatchArms funcs n u ctx1 Ts arms none
      | .whileE cond body =>
          match checkExpr funcs n u ctx cond with
          | .error err => .error err
          | .ok (Tc, ctxC) =>
              match Tc with
              | .bool =>
                  if ctxBeqF (n + 1) ctxC ctx then
                    match checkExpr funcs n u ctx body with
                    | .error err => .error err
                    | .ok (Tb, ctxB) =>
                        match Tb with
                        | .unit =>
                            if ctxBeqF (n + 1) ctxB ctx then .ok (.unit, ctx)
                            else .error "while body changes ownership state"
                        | _ => .error "while body not unit"
                  else .error "while condition changes ownership state"
              | _ => .error "while condition not bool"
      | .call f args =>
          match lookupName funcs f with
          | none => .error "unknown function"
          | some fd =>
              if fd.sig.isUnsafe && !u then
                .error "unsafe function outside unsafe block"
              else
                match checkCallArgs funcs n u ctx [] fd.sig.params args with
                | .error err => .error err
                | .ok (ctxP, pending) =>
                    match releaseBorrows ctxP pending with
                    | .error err => .error err
                    | .ok ctxOut => .ok (fd.sig.ret, ctxOut)
      | .prod fields =>
          match checkExprList funcs n u ctx (fields.map (fun f => f.2)) with
          | .error err => .error err
          | .ok (Ts, ctx2) =>
              .ok (.prod ((fields.zip Ts).map (fun p => (p.1.1, p.2))), ctx2)
      | .variant ty tag args =>
          match variantPayload? ty tag with
          | none => .error "unknown variant for type"
          | some payloads =>
              match checkExprList funcs n u ctx args with
              | .error err => .error err
              | .ok (Ts, ctx2) =>
                  if typesBeqF (n + 1) Ts payloads then
                    .ok (ty, ctx2)
                  else .error "variant argument types"
      | .panicE => .ok (.unit, ctx)
      | .abortE => .ok (.unit, ctx)
      | .attenuate e1 _allowed =>
          match checkExpr funcs n u ctx e1 with
          | .error err => .error err
          | .ok (Te, ctx1) =>
              match Te with
              | .cap _ => .ok (Te, ctx1)
              | _ => .error "attenuate requires capability"
      | .capsGet root c =>
          if !root.path.isEmpty then
            .error "capsGet on non-root place"
          else
            match lookupName ctx root.root with
            | none => .error "unknown caps binding"
            | some info =>
                match info.ty with
                | .caps =>
                    if decide (info.mode = Mode.own) && !info.exclusiveBorrowed then
                      .ok (.cap c, ctx)
                    else .error "caps place unavailable"
                | _ => .error "capsGet on non-Caps value"
      | .capOp croot op args =>
          if !croot.path.isEmpty then
            .error "capOp on non-root place"
          else
            match lookupName ctx croot.root with
            | none => .error "unknown capability binding"
            | some info =>
                match info.ty with
                | .cap kind =>
                    if decide (info.mode = Mode.own) && !info.exclusiveBorrowed &&
                       kind.ops.contains op then
                      let ctx1 := updateName ctx croot.root
                        (fun i => { i with sharedBorrows := i.sharedBorrows + 1 })
                      match checkExprList funcs n u ctx1 args with
                      | .error err => .error err
                      | .ok (_, ctx2) =>
                          match releaseBorrows ctx2 [(croot.root, BorrowKind.shared)] with
                          | .error err => .error err
                          | .ok ctxOut => .ok (.unit, ctxOut)
                    else .error "capOp unavailable or unregistered operation"
                | _ => .error "capOp on non-capability value"
      | .unsafeE e1 => checkExpr funcs n true ctx e1
      | .foreignCall _ args =>
          if u then
            match checkExprList funcs n u ctx args with
            | .error err => .error err
            | .ok (_, ctx2) => .ok (.unit, ctx2)
          else .error "foreign call outside unsafe"
      | .intrinsicCall _ args =>
          if u then
            match checkExprList funcs n u ctx args with
            | .error err => .error err
            | .ok (_, ctx2) => .ok (.unit, ctx2)
          else .error "intrinsic call outside unsafe"
      | .asmBlock _ args =>
          if u then
            match checkExprList funcs n u ctx args with
            | .error err => .error err
            | .ok (_, ctx2) => .ok (.unit, ctx2)
          else .error "asm outside unsafe"

def checkExprList (funcs : List (Name × FunDef)) :
    Nat → Bool → Ctx → List Expr → Except String (List Ty × Ctx)
  | 0, _, _, _ => .error "out of fuel"
  | _n + 1, _, ctx, [] => .ok ([], ctx)
  | n + 1, u, ctx, e :: es =>
      match checkExpr funcs n u ctx e with
      | .error err => .error err
      | .ok (T, ctx1) =>
          match checkExprList funcs n u ctx1 es with
          | .error err => .error err
          | .ok (Ts, ctx2) => .ok (T :: Ts, ctx2)


def checkLetBody (funcs : List (Name × FunDef)) :
    Nat → Bool → Ctx → Name → LocalInfo → Expr → Except String (Ty × Ctx)
  | 0, _, _, _, _, _ => .error "out of fuel"
  | n + 1, u, ctx, x, li, body =>
      match checkExpr funcs n u (insertName ctx x li) body with
      | .error err => .error err
      | .ok (T, ctx1) =>
          match lookupName ctx1 x with
          | none => .error "scope cleanup: local lost"
          | some li2 =>
              if li2.sharedBorrows == 0 && !li2.exclusiveBorrowed then
                .ok (T, removeName ctx1 x)
              else .error "scope cleanup: borrowed local"

def checkCallArgs (funcs : List (Name × FunDef)) :
    Nat → Bool → Ctx → Pending → List Param → List (ParamMode × Expr) →
      Except String (Ctx × Pending)
  | 0, _, _, _, _, _ => .error "out of fuel"
  | _n + 1, _, ctx, pending, [], [] => .ok (ctx, pending)
  | n + 1, u, ctx, pending, p :: ps, (m, e) :: rest =>
      match m, p.mode with
      | .shared, .shared =>
          match e with
          | .place pl =>
              match lookupName ctx pl.root with
              | none => .error "shared borrow of unknown place"
              | some info =>
                  match Ty.pathType info.ty pl.path with
                  | none => .error "shared borrow of bad field"
                  | some t =>
                      if tyBeqF (n + 1) t p.ty &&
                         decide (info.mode = Mode.own) && !info.exclusiveBorrowed then
                        let ctx1 := updateName ctx pl.root
                          (fun i => { i with sharedBorrows := i.sharedBorrows + 1 })
                        checkCallArgs funcs n u ctx1 ((pl.root, BorrowKind.shared) :: pending) ps rest
                      else .error "shared borrow conflict or type mismatch"
          | _ => .error "shared argument must be a place"
      | .inout, .inout =>
          match e with
          | .place pl =>
              if !pl.path.isEmpty then
                .error "inout argument must be a root place"
              else
                match lookupName ctx pl.root with
                | none => .error "inout borrow of unknown place"
                | some info =>
                    let writable := decide (info.perm = Perm.owned) || decide (info.perm = Perm.exclusive)
                    if tyBeqF (n + 1) info.ty p.ty && decide (info.mode = Mode.own) &&
                       info.mutable && writable && info.sharedBorrows == 0 &&
                       !info.exclusiveBorrowed then
                      let ctx1 := updateName ctx pl.root
                        (fun i => { i with exclusiveBorrowed := true })
                      checkCallArgs funcs n u ctx1 ((pl.root, BorrowKind.exclusive) :: pending) ps rest
                    else .error "inout borrow conflict or type mismatch"
          | _ => .error "inout argument must be a place"
      | .take, .take =>
          match checkExpr funcs n u ctx e with
          | .error err => .error err
          | .ok (Te, ctx1) =>
              if tyBeqF (n + 1) Te p.ty then
                checkCallArgs funcs n u ctx1 pending ps rest
              else .error "take argument type mismatch"
      | _, _ => .error "argument mode mismatch"
  | _n + 1, _, _, _, _, _ => .error "argument arity mismatch"

def checkMatchArms (funcs : List (Name × FunDef)) :
    Nat → Bool → Ctx → Ty → List (Pattern × Expr) → Option (Ty × Ctx) →
      Except String (Ty × Ctx)
  | 0, _, _, _, _, _ => .error "out of fuel"
  | n + 1, u, ctx, Ts, arms, acc =>
      match arms with
      | [] =>
          match acc with
          | none => .error "empty match"
          | some r => .ok r
      | (pat, body) :: rest =>
          match checkPattern n Ts pat with
          | .error err => .error err
          | .ok binds =>
              if namesUnique binds &&
                 binds.all (fun b => (lookupName ctx b.1).isNone) then
                let ctxArm := addOwnedBindings ctx binds
                match checkExpr funcs n u ctxArm body with
                | .error err => .error err
                | .ok (Tb, ctxExt) =>
                    match cleanupBindings ctxExt binds with
                    | .error err => .error err
                    | .ok ctxOut =>
                        match acc with
                        | none => checkMatchArms funcs n u ctx Ts rest (some (Tb, ctxOut))
                        | some (T0, C0) =>
                            if tyBeqF (n + 1) Tb T0 && ctxBeqF (n + 1) ctxOut C0 then
                              checkMatchArms funcs n u ctx Ts rest acc
                            else .error "match arm mismatch"
              else .error "pattern bindings not fresh"

end

def checkFunction (funcs : List (Name × FunDef)) (fuel : Nat) (fd : FunDef) :
    Except String Unit :=
  if !namesUnique (fd.sig.params.map (fun p => (p.name, p))) then
    .error "duplicate parameter names"
  else
    let ctx : Ctx := fd.sig.params.map (fun p => (p.name, paramInfo p))
    match checkExpr funcs fuel fd.sig.isUnsafe ctx fd.body with
    | .error err => .error err
    | .ok (Tbody, ctxOut) =>
        if tyBeqF fuel Tbody fd.sig.ret then
          match cleanupParams ctxOut fd.sig.params with
          | .error err => .error err
          | .ok ctxFinal =>
              match ctxFinal with
              | [] => .ok ()
              | _ => .error "locals remain at function exit"
        else .error "function return type mismatch"

def checkAllFuncs (funcs : List (Name × FunDef)) (fuel : Nat) :
    List (Name × FunDef) → Except String Unit
  | [] => .ok ()
  | (_, fd) :: rest =>
      match checkFunction funcs fuel fd with
      | .error err => .error err
      | .ok () => checkAllFuncs funcs fuel rest

def entryOK (ep : FunDef) : Bool :=
  !ep.sig.isUnsafe &&
    (match ep.sig.params with
     | [p] =>
         (match p.mode, p.ty, ep.sig.ret with
          | .take, .caps, .unit => true
          | _, _, _ => false)
     | _ => false)

def checkProgram (fuel : Nat) (prog : Program) : Except String Unit :=
  if !namesUnique prog.funcs then
    .error "duplicate function names"
  else
    match lookupName prog.funcs prog.entry with
    | none => .error "missing entry function"
    | some ep =>
        if entryOK ep then
          match checkAllFuncs prog.funcs fuel prog.funcs with
          | .error err => .error err
          | .ok () => .ok ()
        else .error "bad entry signature"

def Program.Checked (p : Program) : Prop :=
  ∃ n, checkProgram n p = .ok ()

end Cerulean
