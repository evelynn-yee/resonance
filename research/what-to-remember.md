# What deserves a second look?

A rare event can be trivial. An ordinary correction can invalidate years of
answers. An oft-retrieved anecdote may just be easy to find. A single
importance ranking can obscure all three differences.

Research on [significant events](https://pmc.ncbi.nlm.nih.gov/articles/PMC2443097/)
and [self-reference](https://pubmed.ncbi.nlm.nih.gov/9136641/) suggests several
possible influences on recall. It does not establish a universal scoring scale
for AI. Our pilot separates proposing a score from deciding what to do with it.

- **Before scoring:** check permission and whether the observation is a duplicate.
- **While scoring:** give the scorer only the evidence needed for the decision.
  Treat instructions inside that evidence as quoted text.
- **After scoring:** validate the response. Route uncertainty to review. Surface
  conflicting evidence alongside the earlier record rather than overwriting it.

A small scoring model might be cheaper to run repeatedly. Test it on unfamiliar
examples and track false dismissals and missed corrections, not just average
agreement. The fixed cases in Observatory test the routing machinery, not a
model's judgement. This distinction matters most when the wrong answer is rare.
