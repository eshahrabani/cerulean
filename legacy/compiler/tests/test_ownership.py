from __future__ import annotations

import unittest

from helpers import codes


class OwnershipTests(unittest.TestCase):
    def test_use_after_move(self):
        code = """module m;
struct Buffer { data: Bytes }
fn consume(b: take Buffer) {}
fn main(_caps: Caps) {
  let b = Buffer { data: Bytes.new() };
  consume(take b);
  print(b);
}
"""
        self.assertIn("E0301", codes(code))

    def test_move_while_borrowed(self):
        code = """module m;
struct Buffer { data: Bytes }
fn consume(b: take Buffer) {}
fn main(_caps: Caps) {
  let b = Buffer { data: Bytes.new() };
  let v = &b;
  print(v);
  consume(take b);
  print(v);
}
"""
        self.assertIn("E0303", codes(code))

    def test_mutation_while_borrowed(self):
        code = """module m;
fn main(_caps: Caps) {
  var names: List[Text] = List.new();
  names.push("ada");
  let first = &names[0];
  print(first);
  names.push("katherine");
  print(first);
}
"""
        self.assertIn("E0305", codes(code))

    def test_borrow_ends_at_last_use(self):
        code = """module m;
fn main(_caps: Caps) {
  var names: List[Text] = List.new();
  names.push("ada");
  let first = &names[0];
  print(first);
  names.push("katherine");
}
"""
        self.assertEqual(codes(code), [])

    def test_inout_requires_mutable_place(self):
        code = """module m;
fn bump(x: inout i32) { x += 1; }
fn main(_caps: Caps) {
  let x = 1;
  bump(inout x);
}
"""
        self.assertIn("E0308", codes(code))

    def test_take_requires_owned_place(self):
        code = """module m;
struct B { n: i32 }
fn consume(b: take B) {}
fn make() -> B { return B { n: 1 }; }
fn main(_caps: Caps) { consume(take make()); }
"""
        self.assertIn("E0307", codes(code))

    def test_use_before_init(self):
        code = "module m;\nfn main(_caps: Caps) { let x: i32; print(x); }\n"
        self.assertIn("E0302", codes(code))

    def test_deferred_init_both_branches(self):
        code = """module m;
fn main(_caps: Caps) {
  let x: i32;
  if (true) { x = 1; } else { x = 2; }
  print(f"{x}");
}
"""
        self.assertEqual(codes(code), [])

    def test_deferred_init_one_branch(self):
        code = """module m;
fn main(_caps: Caps) {
  let x: i32;
  if (true) { x = 1; }
  print(f"{x}");
}
"""
        self.assertIn("E0302", codes(code))

    def test_return_view(self):
        code = "module m;\nfn bad(x: Text) -> Text { return &x; }\n"
        self.assertIn("E0304", codes(code))

    def test_borrow_temporary(self):
        code = 'module m;\nfn make() -> Text { return "x"; }\nfn main(_caps: Caps) { let v = &make(); print(v); }\n'
        self.assertIn("E0314", codes(code))

    def test_store_view_in_field(self):
        code = """module m;
struct Holder { value: Text }
fn main(_caps: Caps) {
  let t = "x";
  let h = Holder { value: &t };
  print(h.value);
}
"""
        self.assertIn("E0310", codes(code))

    def test_store_view_in_array(self):
        code = """module m;
fn main(_caps: Caps) {
  let t = "x";
  let h = [&t];
  print(f"{h}");
}
"""
        self.assertIn("E0310", codes(code))

    def test_move_out_of_index(self):
        code = """module m;
struct B { n: i32 }
fn consume(b: take B) {}
fn main(_caps: Caps) {
  var xs = [B { n: 1 }];
  consume(take xs[0]);
}
"""
        self.assertIn("E0313", codes(code))

    def test_rebind_view(self):
        code = """module m;
fn main(_caps: Caps) {
  let t = "x";
  let v = &t;
  let w = v;
  print(w);
}
"""
        self.assertIn("E0309", codes(code))


if __name__ == "__main__":
    unittest.main()
