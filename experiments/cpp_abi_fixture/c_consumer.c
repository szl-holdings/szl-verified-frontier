#include "affine.h"
int main(void) {
    szl_affine_result good=szl_affine_i32(3,4,-2), bad=szl_affine_i32(1001,4,0);
    return good.status==0 && good.value==10 && bad.status==1 && bad.value==0 ? 0 : 1;
}
