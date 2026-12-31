#ifndef SZL_AFFINE_FIXTURE_H
#define SZL_AFFINE_FIXTURE_H
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
/* Synthetic fixed-width ABI. status 0 = accepted, 1 = outside fixture domain. */
typedef struct { int32_t status; int32_t value; } szl_affine_result;
szl_affine_result szl_affine_i32(int32_t a, int32_t b, int32_t c);
#ifdef __cplusplus
}
#endif
#endif
