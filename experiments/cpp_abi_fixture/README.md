# C++ execution interoperability fixture (research only)

Proposed portable boundary beneath Willay/Quartet, not a new language or replacement for Rust. This isolated original fixture is a by-value, fixed-width C-compatible function implementing bounded integer affine arithmetic. Inputs in [-1000,1000] are accepted; all outside the declared domain return a distinct status and zero placeholder. No pointers, memory ownership, I/O, callbacks, exceptions, real data, or provider calls. The fixture does not establish general ABI safety, formal proof, library qualification, or a Willay native backend.

## Reproduce on a disposable Linux environment
```sh
g++ -std=c++20 -O0 -Wall -Wextra -Werror -fPIC -shared affine.cpp -o libaffine0.so
g++ -std=c++20 -O2 -Wall -Wextra -Werror -fPIC -shared affine.cpp -o libaffine2.so
cc -std=c11 -Wall -Wextra -Werror c_consumer.c -L. -laffine2 -Wl,-rpath,'$ORIGIN' -o c_consumer
./c_consumer
python -B check.py libaffine0.so libaffine2.so
python -B -O check.py libaffine0.so libaffine2.so
```
Observed g++ Debian 14.2.0, C consumer passed, 1,331 input triples (343 accepted/988 refused) matched independent Python integer oracle across two optimization levels and both Python modes (5,324 comparisons), identical output SHA256 3d3535018fc0eecb61b80960a46fbaf2f2e714cf0b4ed59471c4d7cd3cb1a963. No Rust compiler was available in this isolated environment; no Rust, Windows, WebAssembly or Lean parity claimed. No timing/speed claim.

Research anchors: [Rust FFI](https://doc.rust-lang.org/nomicon/ffi.html), [CXX](https://github.com/dtolnay/cxx), [MLIR dialect conversion](https://mlir.llvm.org/docs/DialectConversion/) and [MLIR LangRef](https://mlir.llvm.org/docs/LangRef/). No external packages or upstream source copied. The existing Rust kernel remains independent. Future review: exact ABI/version and platform layout checks, allocation/ownership and failure semantics, explicit finite domain and integer bounds, differential Rust oracle and Lean theorem/refinement, deterministic source/compiler/target identities, Khipu receipt binding, Willay typed lowering and COFFEE units when applicable. No implicit foreign calls or access, no automatic live provider writes. No C++ execution backend is released or installed.
