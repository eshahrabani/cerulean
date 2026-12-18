# Cerulean cookbook

Complete, compiler-checked programs for the tasks agents do most often. Every
`cerulean` code block whose first non-empty line is a `module ...;` declaration
is compiled by `tests/test_agent_docs.py`; multi-file examples use `// file:`
with a project marker. Use these as starting points and adjust types/names to
your task.

## 1. Hello and formatted output

```cerulean
module hello_cookbook;

fn double(x: i64) -> i64 {
    return x * 2;
}

fn main(_caps: Caps) {
    print("hello, cerulean");
    print(f"twice 21 is {double(21i64)}");
}
```

- `print` takes one value; use `f"...{expr}..."` to format.
- `1i64` is an explicitly typed literal; otherwise integer literals default to
  `i32`.

## 2. Command-line arguments

```cerulean
module cli_args_cookbook;

import std.args;

fn main(caps: Caps) {
    let values = caps.args.values();
    let verbose = args.has_flag(caps.args, "--verbose");
    let name = args.after(caps.args, "--name") ?? "world";
    if (verbose) {
        print(f"args={values.len()} name={name}");
    } else {
        print(f"hello {name}");
    }
}
```

Run with `./ceru build cli_args_cookbook.ceru --out /tmp/cli && /tmp/cli
--verbose --name ada` (program arguments exclude argv[0]). Or use MCP
`cerulean_run` with `"args": ["--verbose", "--name", "ada"]`.

## 3. Error handling with a custom error enum and `try`

```cerulean
module errors_cookbook;

enum ParseUserError {
    Empty,
    BadPort,
}

fn parse_user_name(raw: Text) -> Result[Text, ParseUserError] {
    let cleaned = raw.trim();
    if (cleaned.len() == 0) {
        return Err(ParseUserError.Empty);
    }
    return Ok(cleaned);
}

fn parse_port(raw: Text) -> Result[u16, ParseUserError] {
    let parsed = try raw.parse_u64().map_err(|_| ParseUserError.BadPort);
    return match (parsed as? u16) {
        Some(port) => Ok(port),
        None => Err(ParseUserError.BadPort),
    };
}

fn main(caps: Caps) -> Result[(), dyn Error] {
    let values = caps.args.values();
    let name_raw = values.get(0) ?? "";
    let port_raw = values.get(1) ?? "";
    let name = try parse_user_name(name_raw);
    let port = try parse_port(port_raw);
    print(f"{name}:{port}");
    return Ok(());
}
```

- `try` propagates the error early; error types must match the enclosing
  function's `Result` or coerce to `dyn Error` at `main`.
- `.map_err(|_| MyError.BadPort)` converts a foreign error type (here
  `ParseError` from `parse_u64`) into your domain error.
- Handle inputs by returning typed errors; use `panic` only for invariant bugs.

## 4. Structs, enums, methods, interfaces, and generics

```cerulean
module models_cookbook;

interface Describable {
    fn describe(self) -> Text;
}

struct Task {
    title: Text,
    done: bool,
}

impl Describable for Task {
    fn describe(self) -> Text {
        if (self.done) {
            return f"done: {self.title}";
        }
        return f"todo: {self.title}";
    }
}

enum Status {
    Empty,
    Active { count: usize },
    Complete,
}

fn status_text(status: Status) -> Text {
    return match (status) {
        Status.Empty => "empty",
        Status.Active { count } => f"active:{count}",
        Status.Complete => "complete",
    };
}

fn describe_item[T: Describable](item: T) -> Text {
    return item.describe();
}

fn main(_caps: Caps) {
    var task = Task { title: "write docs", done: false };
    task.done = true;
    let tasks = [Task { title: "one", done: true }, Task { title: "two", done: false }];
    let count = tasks.len();
    print(f"{describe_item(task)} {status_text(Status.Active { count: count })}");
}
```

- Methods go in `impl Type { ... }` or `impl Interface for Type { ... }`.
- User types have no static constructors (`Task.new()` is invalid); use a free
  function (`fn new_task(title: Text) -> Task`) if you need construction logic.
- Mutating methods use `fn m(inout self)` and require a `var` receiver.

## 5. Collections and sorting

```cerulean
module collections_cookbook;

import std.collections;
import std.sort;

fn main(_caps: Caps) {
    var numbers: List[i64] = List.filled(4, 0i64);
    numbers.set(0, 5i64);
    numbers.set(1, 1i64);
    numbers.set(2, 4i64);
    numbers.set(3, 2i64);
    sort.sort_i64(inout numbers);
    let (left, right) = numbers.split_at(2);

    var index: Map[Text, i64] = Map.new();
    index.insert("one", 1i64);
    index.insert("two", 2i64);

    var seen: Set[i64] = Set.new();
    seen.insert(2i64);
    let present = seen.contains(2i64);
    print(
        f"{collections.sum_i64(left)} {index.get("two") ?? 0i64} {present} {right.len()}"
    );
}
```

- Annotate empty collections (`let xs: List[i64] = List.new();`).
- Iterate map keys with `for (key in map.keys()) { let value = map.get(key) ?? default; ... }`.
- Use index loops with `.set(i, v)` to mutate elements; `for (x in inout xs)`
  does not mutate the list in B0.

## 6. Text processing

```cerulean
module text_cookbook;

import std.text;

fn parse_key_value(raw: Text) -> Result[(Text, Text), ParseError] {
    let line = raw.trim();
    let parts = line.split("=");
    if (parts.len() != 2) {
        return Err(ParseError { message: "expected key=value" });
    }
    let key = text.trim(parts.get(0) ?? "");
    let value = text.trim(parts.get(1) ?? "");
    if (key.is_empty()) {
        return Err(ParseError { message: "empty key" });
    }
    return Ok((key, value));
}

fn main(_caps: Caps) -> Result[(), dyn Error] {
    let input = "  name = cerulean  ";
    let kv = try parse_key_value(input);
    let (k, v) = kv;
    print(f"{k}={v} {input.byte_len()} {input.len()}");
    return Ok(());
}
```

- `Text.len()` = Unicode code points; `Text.byte_len()` = UTF-8 bytes.
- `parse_i64`/`parse_u64`/`parse_f64` methods return `Result[_, ParseError]`.
- For non-ASCII slicing, prefer `.chars()` or `std.text` helpers; B0
  `Text.slice` uses byte offsets.

## 7. JSON

```cerulean
module json_cookbook;

import std.json;

fn main(_caps: Caps) -> Result[(), dyn Error] {
    let raw = "{\"name\":\"ada\",\"port\":8080,\"tags\":[\"a\",\"b\"]}";
    let parsed = try json.parse(raw);
    let name = match (json.get(parsed, "name")) {
        Some(json.Json.Text { value: text_value }) => text_value,
        _ => "missing",
    };
    let port = match (json.get(parsed, "port")) {
        Some(json.Json.Int { value: number }) => number,
        _ => -1i64,
    };
    let second_tag = match (json.get(parsed, "tags")) {
        Some(json.Json.Array { items }) => match (items.get(1)) {
            Some(json.Json.Text { value: tag }) => tag,
            _ => "",
        },
        _ => "",
    };
    print(f"{name}:{port}:{second_tag}");
    print(json.stringify(parsed));
    return Ok(());
}
```

- `Json` variants carry named fields; match them exhaustively or use `_`.
- Avoid shadowing locals with pattern bindings (`E0105`).

## 8. Filesystem with the `Fs` capability

```cerulean
module files_cookbook;

fn main(caps: Caps) -> Result[(), dyn Error] {
    let area = try caps.fs.scope("build");
    try area.write_text("cookbook-note.txt", "hello from cerulean\n");
    let text = try area.read_text("cookbook-note.txt");
    print(f"bytes={text.byte_len()}");
    return Ok(());
}
```

- `caps.fs.scope("build")` attenuates the filesystem handle to that subtree.
- Use `caps.fs` methods directly (`read_text`, `write_text`, `append_text`,
  `open`, `scope`) or `std.fs` wrappers with the capability as first argument.
- In tests, use `FakeFs` (see next section) instead of real files.

## 9. Tests, properties, and capability fakes

```cerulean
module tests_cookbook;

fn normalize(fs: Fs, path: Text) -> Result[Text, IoError] {
    let raw = try fs.read_text(path);
    return Ok(raw.trim());
}

test "normalizes text from a fake filesystem" {
    var fake = FakeFs.new();
    let written = fake.write_text("input.txt", "  hello  ");
    assert(written.is_ok());
    let result = normalize(fake, "input.txt");
    assert(result.is_ok());
    let out = match (result) {
        Ok(text) => text,
        Err(_) => "",
    };
    assert(out == "hello");
}

property "bounded addition is commutative" forall (a: i64, b: i64) {
    assume a >= -1000000 && a <= 1000000 && b >= -1000000 && b <= 1000000;
    assert(a + b == b + a);
}

fn main(_caps: Caps) {}
```

- `FakeFs.new()` + `write_text` works in B0 tests; avoid `FakeFs.with_file`
  (runtime error `R0007`).
- Run this program's tests with `./ceru test ...` (or MCP `cerulean_test`); both
  tests pass and report seeds for the property.
- `property ... forall (...)` inputs are sampled deterministically; use
  `assume` to constrain inputs and `ceru test --seed N` to reproduce failures.
- Run: `./ceru test tests_cookbook.ceru --json` (or MCP `cerulean_test`).

## 10. Structured concurrency

```cerulean
module concurrency_cookbook;

fn sum(xs: [i64]) -> i64 {
    var total: i64 = 0;
    for (x in xs) {
        total += x;
    }
    return total;
}

fn parallel_sum(xs: [i64], spawn: Spawn) -> Result[i64, TaskError] {
    return spawn.scope(|s| {
        let (left, right) = xs.split_at(xs.len() / 2);
        let a = s.task(|| sum(left));
        let b = s.task(|| sum(right));
        return Ok(try a.join() + try b.join());
    });
}

fn main(caps: Caps) -> Result[(), dyn Error] {
    let total = try parallel_sum([1i64, 2, 3, 4], caps.spawn);
    print(f"{total}");
    return Ok(());
}
```

- `spawn.scope` joins all tasks before returning; task panics surface as
  `TaskError` at `join()`; tasks cannot safely detach.
- Async functions (`async fn` / `await`) are also accepted; B0 lowers them
  synchronously.

## 11. Unknown input narrowing

```cerulean
module unknown_cookbook;

fn describe(v: unknown) -> Text {
    if (v is Text) {
        return v;
    }
    return match (v) {
        Int(n) => f"int {n}",
        Bool(flag) => if (flag) { "true" } else { "false" },
        Float(f) => f"float {f}",
        _ => "other",
    };
}

fn main(_caps: Caps) {
    print(f"{describe(Text("hi"))} {describe(Int(7))} {describe(Bool(true))}");
}
```

- `unknown` supports `is`, `as?`, and type patterns only; narrow before field
  access, indexing, or arithmetic.

## 12. C FFI wrapper

```cerulean
module ffi_cookbook;

foreign "c" mathx {
    pub fn c_sqrt(x: f64) -> f64;
    code C
    #include <math.h>
    double c_sqrt(double x) { return sqrt(x); }
    end C
}

fn safe_sqrt(x: f64) -> f64
  requires x >= 0.0
{
    return unsafe "non-negative input; c_sqrt is pure and reads no memory" {
        mathx.c_sqrt(x)
    };
}

fn main(_caps: Caps) {
    print(f"{safe_sqrt(16.0)}");
}
```

- Foreign calls require `unsafe "reason" { ... }`; wrap them behind a safe
  function with a contract.
- Default builds fall back to the portable C backend with host linking when
  foreign code is present; `cc` must be installed.
- Example output: `4.0`.

## 13. Multi-file project

<!-- project: cookbook-project -->
```cerulean
// file: src/greeting.ceru
module greeting;

pub struct Person {
    pub name: Text,
}

pub fn greet(person: Person) -> Text {
    return f"hello, {person.name}";
}
```

<!-- project: cookbook-project -->
```cerulean
// file: src/main.ceru
module main;

import greeting;

fn main(_caps: Caps) {
    let person = greeting.Person { name: "cerulean" };
    print(greeting.greet(person));
}
```

Check the entry `src/main.ceru`; imports resolve under the project's `src/`
root. Every cross-module symbol (`Person` and its `name` field, `greet`) is
`pub`.

## 14. Filesystem + JSON + CLI combined pattern

```cerulean
module config_app;

import std.json;

fn main(caps: Caps) -> Result[(), dyn Error] {
    let area = try caps.fs.scope("build");
    try area.write_text("user.json", "{\"user\":\"ada\"}");
    let raw = try area.read_text("user.json");
    let parsed = try json.parse(raw);
    let user = match (json.get(parsed, "user")) {
        Some(json.Json.Text { value: name_value }) => name_value,
        _ => "anonymous",
    };
    let args = caps.args.values();
    let suffix = args.get(0) ?? "";
    print(f"hello {user}{suffix}");
    return Ok(());
}
```

This combines attenuated filesystem authority, `Result` propagation, JSON
object access, and CLI arguments. Remember `map_err` when a called function
returns a different error type than the enclosing one.
