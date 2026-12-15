"""Single-hidden-unit sequence regressors fitted with deterministic full-batch Adam."""
import numpy as np
from scipy.special import expit

LENGTH = 5


def pack(history, width):
    padded = np.zeros((LENGTH,width))
    last = history[-LENGTH:]
    if last:
        padded[-len(last):] = np.clip(last,-4,4)
    return padded,len(last)


def initialize(kind,width):
    gates = 4 if kind=="lstm" else 3
    rng = np.random.default_rng(20261215)
    matrix = rng.normal(0,.2,(width+2,gates))
    output = rng.normal(0,.1,(2,width))
    output[1] = 0.
    return np.r_[matrix.ravel(),output.ravel()]


def forward(params,x,length,kind):
    n,steps,width = x.shape
    matrix = params[:-2*width].reshape(width+2,-1)
    output = params[-2*width:].reshape(2,width)
    h,c = np.zeros(n),np.zeros(n)
    tape = []
    for j in range(steps):
        active = j>=steps-length
        design = np.column_stack([x[:,j],h,np.ones(n)])
        logits = design@matrix
        if kind=="lstm":
            i,f,o = expit(logits[:,:3]).T
            g = np.tanh(logits[:,3])
            new_c = f*c+i*g
            new_h = o*np.tanh(new_c)
            tape.append((active,design,c,i,f,o,g,new_c))
            c = np.where(active,new_c,c)
        else:
            z,r = expit(logits[:,:2]).T
            gated = design.copy()
            gated[:,-2] *= r
            g = np.tanh(gated@matrix[:,2])
            new_h = z*h+(1-z)*g
            tape.append((active,design,gated,z,r,g))
        h = np.where(active,new_h,h)
    readout = np.column_stack([h,np.ones(n)])
    return readout@output,(tape,readout,matrix,output)


def objective(params,x,length,y,kind):
    prediction,(tape,readout,matrix,output) = forward(params,x,length,kind)
    error = prediction-y
    loss = .5*np.sum(error**2)/len(x)+.001*np.dot(params,params)
    derivative = error/len(x)
    grad_out = readout.T@derivative
    dh = derivative@output[0]
    dc = np.zeros(len(x))
    grad = np.zeros_like(matrix)
    for record in reversed(tape):
        active,design = record[:2]
        delta = active*dh
        prev_h = (~active)*dh
        if kind=="lstm":
            c,i,f,o,g,new_c = record[2:]
            tanh_c = np.tanh(new_c)
            dcell = active*dc+delta*o*(1-tanh_c**2)
            dc = (~active)*dc+dcell*f
            d = np.column_stack([dcell*g*i*(1-i),dcell*c*f*(1-f),
                                 delta*tanh_c*o*(1-o),dcell*i*(1-g*g)])
            grad += design.T@d
            dh = prev_h+d@matrix[-2]
        else:
            gated,z,r,g = record[2:]
            h = design[:,-2]
            dg = delta*(1-z)*(1-g*g)
            dz = delta*(h-g)*z*(1-z)
            dr = dg*matrix[-2,2]*h*r*(1-r)
            gates = np.column_stack([dz,dr])
            grad[:,:2] += design.T@gates
            grad[:,2] += gated.T@dg
            dh = prev_h+delta*z+gates@matrix[-2,:2]+dg*matrix[-2,2]*r
    return loss,np.r_[grad.ravel(),grad_out.ravel()]+.002*params


def train(x,length,y,kind,start=None,importance=None):
    p = initialize(kind,x.shape[2]) if start is None else start.copy()
    m,v = np.zeros_like(p),np.zeros_like(p)
    for epoch in range(1,61):
        _,g = objective(p,x,length,y,kind)
        if importance is not None:
            g += importance*(p-start)/len(x)
        m = .9*m+.1*g
        v = .999*v+.001*g*g
        p -= .012*(m/(1-.9**epoch))/(np.sqrt(v/(1-.999**epoch))+1e-8)
    assert np.isfinite(p).all()
    return p


def fit_all(x,length,y,new_x,new_length):
    def flat(values,lengths):
        mask = np.arange(LENGTH)>=LENGTH-lengths[:,None]
        return np.column_stack([values.reshape(len(values),-1),mask,np.ones(len(values))])
    design = flat(x,length)
    ridge = np.linalg.solve(design.T@design+25*np.eye(design.shape[1]),design.T@y)
    predictions = [flat(new_x,new_length)@ridge]
    fitted = {"ridge":ridge.tolist()}
    for kind in ("lstm","gru"):
        p = train(x,length,y,kind)
        predictions.append(forward(p,new_x,new_length,kind)[0])
        fitted[kind] = p.tolist()
    return np.array(predictions),fitted
