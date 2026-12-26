"""Numerical equivalence and rank failures in the prior-season football margin model."""
import json
import sys
from pathlib import Path
import numpy as np
from scipy import linalg as la
from scipy.sparse.linalg import cg,gmres,minres
from scipy.special import ndtr
from head_to_head import baseline_seasons

DIRECT = ["svd","qr","pivoted_qr","complete_orthogonal"]
NORMAL = ["lu","ldlt","cg","gmres","minres","jacobi","gauss_seidel"]


class Unusable(ValueError):
    pass


def solve(x,y,method):
    tol = np.finfo(float).eps*max(x.shape)
    if method=="ldlt_kkt":
        # Map aliased coefficients to the three identified coefficients, then
        # solve the equality-constrained minimum Euclidean norm problem.
        reduced=x[:,:3]
        q,r=la.qr(reduced,mode="economic")
        target=la.solve_triangular(r,q.T@y)
        mapping=np.column_stack([np.eye(3),[0.,.5,.5]])
        system=np.block([[np.eye(4),mapping.T],[mapping,np.zeros((3,3))]])
        lu,d,idx=la.ldl(system)
        lower=lu[idx,:]
        z=la.solve_triangular(lower,np.r_[np.zeros(4),target][idx],lower=True,unit_diagonal=True)
        z=la.solve(d,z,assume_a="sym")
        v=np.empty_like(z)
        v[idx]=la.solve_triangular(lower.T,z,unit_diagonal=True)
        b,rank=v[:4],3
    elif method in ("svd","complete_orthogonal"):
        b,_,rank,_ = la.lstsq(x,y,cond=tol,lapack_driver="gelsd" if method=="svd" else "gelsy")
    elif method in ("qr","pivoted_qr"):
        if method=="qr":
            q,r=la.qr(x,mode="economic")
            pivot=np.arange(x.shape[1])
        else:
            q,r,pivot=la.qr(x,mode="economic",pivoting=True)
        rank=int(np.sum(abs(r.diagonal())>tol*abs(r[0,0])))
        if method=="qr" and rank<x.shape[1]:
            raise Unusable("rank deficient triangular solve")
        b=np.zeros(x.shape[1])
        b[pivot[:rank]]=la.solve_triangular(r[:rank,:rank],q[:,:rank].T@y)
    else:
        a,rhs=x.T@x,x.T@y
        rank=x.shape[1]  # callers restrict normal equations to the full-rank design
        if method=="lu":
            b=la.lu_solve(la.lu_factor(a),rhs)
        elif method=="ldlt":
            lu,d,idx=la.ldl(a)
            lower=lu[idx,:]
            z=la.solve_triangular(lower,rhs[idx],lower=True,unit_diagonal=True)
            z=la.solve(d,z,assume_a="sym")
            b=np.empty_like(z)
            b[idx]=la.solve_triangular(lower.T,z,unit_diagonal=True)
        elif method in ("cg","gmres","minres"):
            b,status={"cg":cg,"gmres":gmres,"minres":minres}[method](a,rhs,rtol=1e-13,maxiter=500)
            if status:
                raise Unusable("iteration limit")
        else:
            M=np.diag(np.diag(a)) if method=="jacobi" else np.tril(a)
            b=np.zeros_like(rhs)
            for _ in range(500):
                res=rhs-a@b
                if la.norm(res)<=1e-13*max(1.,la.norm(rhs)):
                    break
                b+=la.solve_triangular(M,res,lower=True)
                if not np.all(np.isfinite(b)) or la.norm(b)>1e12:
                    raise Unusable("divergence")
            else:
                raise Unusable("500 iterations without tolerance")
    a,rhs=x.T@x,x.T@y
    backward=la.norm(a@b-rhs,np.inf)/(la.norm(a,np.inf)*la.norm(b,np.inf)+la.norm(rhs,np.inf))
    denom=abs(a)@abs(b)+abs(rhs)
    componentwise=np.max(np.divide(abs(a@b-rhs),denom,out=np.zeros_like(rhs),where=denom>0))
    return b,dict(rank=int(rank),normal_equation_backward_error=backward,componentwise_backward_error=componentwise)


def pipeline(train,z,x,h,a,method):
    b,r1=solve(train,z,method)
    v,r2=solve(train,(z-train@b)**2,method)
    location=h-a+np.sqrt(h+a)*(x@b)
    sd=np.sqrt((h+a)*np.clip(x@v,.25,4.))
    home,away=ndtr((location-.5)/sd),ndtr((-.5-location)/sd)
    return np.column_stack([home,1-home-away,away]),np.r_[b,v],dict(mean=r1,variance=r2)


def alias(x):
    return np.column_stack([x,.5*(x[:,1]+x[:,2])])


def run(folder):
    history,targets,out=[],[],{}
    archive=json.loads(Path(__file__).with_name("influence_margin_results.json").read_text())
    for season,games,rows,digest,_ in baseline_seasons(folder):
        h,a=np.array([r["rates"] for r in rows]).T
        x=np.column_stack([np.ones(len(h)),h-a,h+a])
        labels=np.array([r["y"] for r in rows])
        r=dict(n=len(rows),fixture_sha256=digest,training=sum(map(len,history)),solves={})
        assert digest==archive[season]["fixture_sha256"]
        if history:
            train,z=np.vstack(history),np.concatenate(targets)
            ref,_,_=pipeline(train,z,x,h,a,"svd")
            obs=np.arange(len(h))
            loss=-np.log(ref[obs,labels]).mean()
            assert abs(loss-archive[season]["metrics"][2]["loss"])<1e-12
            center,scale=train.mean(axis=0),train.std(axis=0)
            center[0],scale[0]=0.,1.
            for design,xt,xx,methods in [("full",train,x,DIRECT+NORMAL),("aliased",alias(train),alias(x),DIRECT+["ldlt_kkt"]),
                    ("scaled",(train-center)/scale,(x-center)/scale,["jacobi","gauss_seidel"])]:
                _,refcoef,_=pipeline(xt,z,xx,h,a,"svd")
                for method in methods:
                    try:
                        p,b,diag=pipeline(xt,z,xx,h,a,method)
                    except Unusable as e:
                        r["solves"][design+"/"+method]=dict(failure=str(e),covered=0)
                        continue
                    err=np.max(abs(p-ref))
                    r["solves"][design+"/"+method]=dict(**diag,covered=len(rows),max_probability_error=err,
                        loss_difference=-np.log(p[obs,labels]).mean()-loss,
                        coefficient_difference_from_minimum_norm=np.max(abs(b-refcoef)),within_1e_minus_9=bool(err<=1e-9))
        out[season]=r
        margin={"|".join([g["date"],g["team1"],g["team2"]]):np.subtract(*g["score"]["ft"]) for g in games}
        history.append(x)
        targets.append((np.array([margin[t["id"]] for t in rows])-(h-a))/np.sqrt(h+a))
    return out


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2,allow_nan=False))
