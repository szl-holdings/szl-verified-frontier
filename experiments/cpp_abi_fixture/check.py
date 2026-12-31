import ctypes, itertools, json, sys
from pathlib import Path
class Result(ctypes.Structure):
    _fields_=[("status",ctypes.c_int32),("value",ctypes.c_int32)]
def run(path):
    f=ctypes.CDLL(str(Path(path).resolve())).szl_affine_i32
    f.argtypes=[ctypes.c_int32]*3
    f.restype=Result
    values=[-(2**31),-1001,-1000,-999,-1,0,1,999,1000,1001,2**31-1]
    cases=[]
    for a,b,c in itertools.product(values,repeat=3):
        expected=(0,a*b+c) if all(-1000<=x<=1000 for x in (a,b,c)) else (1,0)
        actual=f(a,b,c)
        if (actual.status,actual.value)!=expected: raise RuntimeError((a,b,c))
        cases.append([a,b,c,*expected])
    return cases
first,second=(run(x) for x in sys.argv[1:])
if first!=second: raise RuntimeError("backend mode disagreement")
print(json.dumps({"cases":len(first),"accepted":sum(x[3]==0 for x in first),"refused":sum(x[3]==1 for x in first),"parity":True,"authority":"NONE"},sort_keys=True,separators=(",",":")))
