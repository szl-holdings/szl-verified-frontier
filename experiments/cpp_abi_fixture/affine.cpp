#include "affine.h"
namespace {
constexpr bool accepted(int32_t x) noexcept { return x >= -1000 && x <= 1000; }
}
extern "C" szl_affine_result szl_affine_i32(int32_t a,int32_t b,int32_t c) {
    if (!accepted(a) || !accepted(b) || !accepted(c)) return {1, 0};
    const int64_t result = static_cast<int64_t>(a) * b + c;
    return {0, static_cast<int32_t>(result)};
}
