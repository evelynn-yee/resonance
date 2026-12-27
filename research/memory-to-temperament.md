# From memory to temperament

Consider the claim *Mira values being present over solving problems*. If we
only collect examples that fit, a model can learn to ignore direct requests.
The counterexample is part of the lesson.

1. Group independent observations, keeping revisions and shared sources together.
2. Ask for the narrowest claim that explains the evidence. Record what would
   contradict it and seek examples that do.
3. Write fresh examples in different settings. Hold entire source families
   out of training so a near-copy can't stand in for transfer.
4. Compare a base model, an explicit instruction, an adapter and their combination.
   Include cases where the tendency should **not** appear.
5. Reject the change if a simpler instruction works as well, private details
   resurface, or other capabilities deteriorate.

We call the proposed process *consolidation*. It need not involve a larger
teacher model, and it is different from Forge's independent attempt to reduce
quantization error. The [experiment journal](../docs/experiments/README.md)
describes the first test. Nothing here demonstrates durable personality change.
