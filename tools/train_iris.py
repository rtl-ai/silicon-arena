"""Reproduce frozen A0 model from the corrected sklearn Iris data.

Optional separate training environment:
pip install numpy==2.3.5 scipy==1.17.0 scikit-learn==1.8.0
Training happens on CPU, not the A0 ASIC. No network access by this script.
"""
import json
import sys
from pathlib import Path
import numpy as np
from sklearn.datasets import load_iris
from sklearn.model_selection import train_test_split
from sklearn.linear_model import LogisticRegression
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"software"))
from iris_model import OFFSET, WEIGHTS, BIAS, HOLDOUT

data=load_iris()
x=np.rint(data.data*10).astype(int)-np.array(OFFSET)
y=data.target
tr,te=train_test_split(np.arange(len(y)),test_size=.2,random_state=20261202,stratify=y)
model=LogisticRegression(C=10,max_iter=1000,solver="lbfgs",random_state=20261202).fit(x[tr]/10,y[tr])
coef=model.coef_/10
scale=120/np.max(np.abs(coef))
w=np.rint(coef*scale).astype(int)
b=np.rint(model.intercept_*scale).astype(int)
holdout=[(x[i].tolist(),int(y[i])) for i in te]
assert w.tolist()==WEIGHTS and b.tolist()==BIAS and holdout==HOLDOUT
print(json.dumps({"train":len(tr),"held_out":len(te),"float_correct":int((model.predict(x[te]/10)==y[te]).sum()),
                  "quantized_correct":int(((x[te]@w.T+b).argmax(1)==y[te]).sum()),"scale":float(scale)}))
