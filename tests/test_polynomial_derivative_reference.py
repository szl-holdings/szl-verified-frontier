"""Synthetic, exact-rational DAG derivative reference; no model or proof authority."""
from fractions import Fraction as Q

# Three inputs, additions, multiplications; duplicate parents are intentional.
DAG = (("input",0),("input",1),("input",2),("mul",0,0),("mul",0,1),
       ("add",3,4),("mul",2,2),("mul",1,6),("add",7,0),
       ("mul",5,5),("mul",8,8),("add",9,10))
OUTPUTS=(5,8)
LOSS=11  # f = F_0^2 + F_1^2

def sweep(x,v):
    if len(x)!=3 or len(v)!=3:
        raise ValueError("dimension")
    val=[]; tan=[]
    for op,*a in DAG:
        if op=="input":
            val.append(Q(x[a[0]])); tan.append(Q(v[a[0]]))
        elif op=="add":
            i,j=a; val.append(val[i]+val[j]); tan.append(tan[i]+tan[j])
        else:
            i,j=a; val.append(val[i]*val[j]); tan.append(tan[i]*val[j]+val[i]*tan[j])
    return val,tan

def pullback(val,tan,seeds):
    adj=[Q(0)]*len(DAG); dt=[Q(0)]*len(DAG)
    for i,s in seeds.items(): adj[i]=Q(s)
    for i in range(len(DAG)-1,-1,-1):
        op,*a=DAG[i]
        if op=="input": continue
        j,k=a
        if op=="add":
            for p in (j,k): adj[p]+=adj[i]; dt[p]+=dt[i]
        else:
            for p,o in ((j,k),(k,j)):
                adj[p]+=adj[i]*val[o]
                dt[p]+=dt[i]*val[o]+adj[i]*tan[o]
    return tuple(adj[:3]),tuple(dt[:3])

def dot(a,b):
    if len(a)!=len(b): raise ValueError("dimension")
    return sum((x*y for x,y in zip(a,b)),Q(0))

def oracle(x,v,w):
    a,b,c=map(Q,x)
    F=(a*a+a*b,b*c*c+a)
    J=((2*a+b,a,Q(0)),(Q(1),c*c,2*b*c))
    HF=(((2,1,0),(1,0,0),(0,0,0)),((0,0,0),(0,0,2*c),(0,2*c,2*b)))
    jv=tuple(dot(j,v) for j in J)
    vjp=tuple(sum(w[k]*J[k][i] for k in range(2)) for i in range(3))
    grad=tuple(2*sum(F[k]*J[k][i] for k in range(2)) for i in range(3))
    hv=tuple(2*sum(J[k][i]*jv[k]+F[k]*dot(HF[k][i],v) for k in range(2)) for i in range(3))
    return F,jv,vjp,grad,hv

import unittest
class DerivativeTests(unittest.TestCase):
    def test_reference(self):
        for x,v,w in (((2,-1,3),(1,2,-1),(2,-3)),((0,0,0),(1,0,1),(0,1)),
                      ((-2,3,-1),(0,-2,3),(1,1)),((Q(1,3),Q(-2,5),Q(4,7)),(Q(2,3),1,-1),(2,3))):
            with self.subTest(x=x):
                f,jv,jt,grad,hv=oracle(x,v,w)
                val,tan=sweep(x,v)
                self.assertEqual(tuple(val[i] for i in OUTPUTS),f)
                self.assertEqual(tuple(tan[i] for i in OUTPUTS),jv)
                self.assertEqual(pullback(val,tan,dict(zip(OUTPUTS,w)))[0],jt)
                self.assertEqual(dot(w,jv),dot(jt,v))
                g,h=pullback(val,tan,{LOSS:1})
                self.assertEqual(g,grad)
                self.assertEqual(h,hv)
                u=(3,-1,2)
                vu,tu=sweep(x,u)
                hu=pullback(vu,tu,{LOSS:1})[1]
                self.assertEqual(dot(u,h),dot(v,hu))
    def test_direction_zero(self):
        vals,tans=sweep((1,2,3),(0,0,0))
        self.assertEqual(pullback(vals,tans,{LOSS:1})[1],(0,0,0))
    def test_dimension_error(self):
        with self.assertRaises(ValueError): sweep((1,2),(1,2,3))
    def test_wrong_differential_control(self):
        x,v,w=(2,-1,3),(1,2,-1),(2,-3)
        _,jv,jt,_,hv=oracle(x,v,w)
        self.assertNotEqual(dot(w,jv)+1,dot(jt,v))
        val,tan=sweep(x,v)
        h=pullback(val,tan,{LOSS:1})[1]
        self.assertNotEqual((h[0]+1,*h[1:]),hv)
if __name__=="__main__": unittest.main()
