# Why keep two kinds of memory?

A person can remember the first time a recipe failed, know that too much heat
burns butter, and lower the flame without consciously recalling either. A
particular episode, a general fact and a practiced skill can be tested separately.

[Complementary learning systems](https://pubmed.ncbi.nlm.nih.gov/22141588/)
offers one account of how rapid learning of individual events can coexist with
slower learning of regularities. Research on [sleep and replay](https://pmc.ncbi.nlm.nih.gov/articles/PMC7983127/)
suggests that prior activity can be revisited during later processing. Neither
result tells us to fine-tune a language model every night. The useful question
is what a slower process should preserve, and what it should throw away.

**Design implication:** keep a correctable record first. Derive a tentative
generalization separately, with links back to the evidence that could disprove it.
Reviewing a record ten times should not turn it into ten independent experiences.

**Limit:** a model failing to retrieve a record doesn't mean it has been deleted.
Forgetting, access control and destruction are distinct operations.
