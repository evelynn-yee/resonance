# Working framework · two paths from an experience

**Record path:** authorized observation → inspect evidence → retain, defer or
decline → allow later correction. A future retrieval layer would use the current
record to answer a factual question. Observatory currently tests processing
and review, not automatic injection into conversations.

**Learning path:** separately authorized examples → candidate interpretation →
counterexample review → editorial approval → curated dataset → controlled
adapter trial. The operator decides whether to keep an experiment. Distillery
and Forge support a manual trial with invented examples.

The paths deliberately diverge. Remembering a correction doesn't imply permission
to train on it. A training example need not contain the original episode.

## The feedback problem

A model trained to notice one pattern might preferentially select evidence of
that same pattern. To detect this, hold a fixed comparison set outside the
curation loop. Compare selection rates and rejected counterexamples before and
after each update. Don't treat model-generated reflection as independent evidence.

**Still open:** how to propagate withdrawals to derived artifacts, measure
long-term drift, calibrate small scorers and separate useful generalization
from imitation. The [roadmap](../ROADMAP.md) lists the engineering prerequisites.
