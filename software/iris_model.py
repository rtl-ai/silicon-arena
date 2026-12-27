"""Frozen signed INT8 Iris classifier, trained by tools/train_iris.py.

Fisher, R. (1936). Iris [Dataset]. UCI ML Repository.
https://doi.org/10.24432/C56C76 — CC BY 4.0.
Inputs in tenths of cm minus OFFSET; weights and biases quantized.
Only the three dot products are offloaded; host computes bias and argmax.
"""
from arena_a0 import gemv_program

OFFSET = [58,30,37,12]
WEIGHTS = [[-7,52,-109,-53],[28,-6,-11,-60],[-21,-47,120,113]]
BIAS = [-96,1120,-1023]
# Held-out test split; adapted corrected sklearn Iris dataset.
HOLDOUT = [
    ([-12,2,-23,-10],0),([1,2,11,6],1),([-8,4,-21,-8],0),
    ([6,-2,19,9],2),([-2,-5,2,-1],1),([0,-2,14,12],2),
    ([21,8,27,8],2),([-6,11,-22,-11],0),([-8,4,-22,-10],0),
    ([13,0,22,9],2),([-2,0,8,3],1),([9,1,19,12],2),
    ([6,1,18,6],2),([-3,-6,0,-2],1),([-8,3,-23,-10],0),
    ([-14,2,-24,-10],0),([5,-5,12,3],1),([18,0,29,9],2),
    ([-13,-7,-24,-9],0),([9,1,10,3],1),([7,-2,9,3],1),
    ([-2,0,4,1],1),([-7,8,-22,-9],0),([-1,-2,8,1],1),
    ([4,-1,6,1],1),([19,8,30,10],2),([-15,0,-26,-11],0),
    ([7,0,18,6],2),([-10,4,-18,-10],0),([9,3,20,13],2),
]


def classify_program(centered):
    values = yield from gemv_program(WEIGHTS, centered)
    logits = [v+b for v,b in zip(values,BIAS)]
    return logits, max(range(3), key=lambda i: logits[i])
