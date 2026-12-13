"""Experimental host encoder: exact intervals measured in 483, not names."""
SCALES={
    (0, 2, 3, 5, 7, 8, 10): 0,
    (0, 2, 4, 5, 7, 9, 11): 1,
    (0, 2, 3, 5, 7, 9, 10): 2,
    (0, 1, 3, 5, 7, 8, 10): 3,
    (0, 2, 4, 5, 7, 9, 10): 4,
    (0, 2, 3, 5, 7, 9, 11): 5,
    (0, 2, 3, 5, 7, 8, 11): 6,
    (0, 3, 4, 5, 7, 9, 10): 7,
    (0, 3, 5, 6, 7, 10): 8,
    (0, 3, 5, 7, 10): 9,
    (0, 2, 3, 6, 7, 8, 11): 10,
    (0, 2, 3, 6, 7, 9, 10): 11,
    (0, 1, 4, 6, 7, 9, 11): 12,
    (0, 1, 3, 6, 7, 8, 11): 13,
    (0, 2, 4, 6, 8, 10): 14,
    (0, 2, 3, 7, 8): 15,
}
def encode(root,intervals):
    steps=tuple(intervals)
    if type(root)!=int or not 0<=root<12 or steps not in SCALES:
        raise ValueError('unsupported scale or tonic')
    return bytes([240,125,76,80,83,1,root,SCALES[steps],247])
