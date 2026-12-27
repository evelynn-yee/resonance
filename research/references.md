# Sources

Reading list assembled 25–26 December 2026. Leads for further reading, not a systematic review. Links and bibliographic metadata require verification before formal citation.

## AI lab methods

- Titans: Learning to Memorize at Test Time — arXiv 2501.00663 — https://arxiv.org/abs/2501.00663
- Titans + MIRAS (Google Research blog) — https://research.google/blog/titans-miras-helping-ai-have-long-term-memory/
- Titans NeurIPS 2025 proceedings PDF — https://proceedings.neurips.cc/paper_files/paper/2025/file/a4ca07aa108036f80cbb5b82285fd4b1-Paper-Conference.pdf
- Memory Layers at Scale (Meta AI, 2024) — search "Memory Layers at Scale arXiv 2412.09764"
- Memorizing Transformers (Google, kNN-augmented attention) — arXiv 2203.08913
- Letta (ex-MemGPT) — https://www.letta.com/ ; MemGPT paper arXiv 2310.08560
- Mem0 — https://mem0.ai/
- Zep / Graphiti (temporal knowledge graphs) — https://www.getzep.com/
- EWC: Overcoming catastrophic forgetting in neural networks — arXiv 1612.00796
- Brain-inspired replay for continual learning — https://www.nature.com/articles/s41467-020-17866-2
- Sparse Distributed Memory is a Continual Learner — https://openreview.net/forum?id=JknGeelZJpHP
- Agent memory framework comparisons (2026): https://aiagentskit.com/blog/mem0-vs-zep-vs-letta-agent-memory-comparison/ ; https://plur.ai/blog/mem0-vs-letta-vs-zep/
- Claude memory feature write-ups — https://www.cognee.ai/claude-memory
- End-to-end training of memory agents (EMNLP 2026) — https://aclanthology.org/2026.emnlp-main.1299.pdf

## Human memory

- Complementary Learning Systems (McClelland et al.) — https://pubmed.ncbi.nlm.nih.gov/22141588/
- Organizing memories for generalization in CLS — https://www.nature.com/articles/s41593-023-01382-9
- What Learning Systems do Intelligent Agents Need (CLS update, Kumaran/Hassabis/McClelland) — https://www.cnbc.cmu.edu/~tai/nc19journalclubs/KumaranHassabisMcC16CLSUpdate.pdf
- Engram neurons: encoding, consolidation, retrieval, forgetting — https://www.nature.com/articles/s41380-023-02137-5
- Memory and Sleep: consolidation via sleep reactivation — https://pmc.ncbi.nlm.nih.gov/articles/PMC7983127/
- Theories of Forgetting — https://www.simplypsychology.org/forgetting.html
- Encoding/storage/retrieval overview — https://nobaproject.com/modules/memory-encoding-storage-retrieval
- Spacing effect — https://neurosity.co/guides/spacing-effect-memory-distributed-practice

## Added 2026-12-25 (personality + salience tracks)

- The genetics of human personality (twin/family studies) — https://pmc.ncbi.nlm.nih.gov/articles/PMC7012279/
- How much of our personalities are determined at birth? (Big Five heritability 9–18% vs twin-study ~40%) — https://www.bbc.com/future/article/20260501-nature-vs-nurture-how-much-of-our-personalities-are-determined-at-birth
- Patient H.M. case study — https://www.simplypsychology.org/henry-molaison-patient-hm.html
- H.M.'s contributions to neuroscience: review + autopsy — https://pmc.ncbi.nlm.nih.gov/articles/PMC6007845/
- Making lasting memories: Remembering the significant (McGaugh, PNAS 2013) — https://www.pnas.org/doi/10.1073/pnas.1301209110
- Beyond fear: emotional memory mechanisms — https://pmc.ncbi.nlm.nih.gov/articles/PMC2443097/
- Dynamic brain mechanisms supporting salient memories — https://www.science.org/doi/10.1126/sciadv.adz4143
- Memory for rewards guides retrieval (dopamine prioritization) — https://www.nature.com/articles/s44271-024-00074-9
- Dopamine in motivational control — https://pmc.ncbi.nlm.nih.gov/articles/PMC3032992/
- The self-reference effect in memory: a meta-analysis — https://pubmed.ncbi.nlm.nih.gov/9136641/
- Anthropic: The components of agent memory (salience judgment, dreaming/sleep-time compute, Pokemon curation experiment) — https://www.anthropic.com/research/components-of-agent-memory
- Sleep-time compute (Letta/UC Berkeley) — https://arxiv.org/abs/2504.13171
- Google's sleep framework for LLM knowledge retention — https://research.google/blog/the-sleep-framework-a-new-way-for-llms-to-retain-knowledge-in-continual-learning/
- Memory-Centric Continual Learning for AI Agents (survey) — https://arxiv.org/html/2610.29357v1
- Agent Memory Atlas (Generative Agents importance scoring) — https://neoneye.github.io/agent-memory-atlas/
- Frey & Morris, synaptic tagging and LTP (Nature 1997) — https://www.nature.com/articles/385533a0

## Added 2026-12-25 (scorer-as-submodel design)

- Eywa: Provenance-Grounded Long-Term Memory for AI Agents (separates evidence capture/validation from the answer model; no LLM on the retrieval path) — https://arxiv.org/html/2605.30771v1
- What a Write-Time Importance Value in LLM Agent Memory Predicts (absolute LLM scores carry latent biases; write-time scoring) — https://lifeofresearch.com/articles/32/files/32/scored-before-the-question-exists.pdf
- A Rate–Distortion View of Memory Compaction in LLMs and Agents (small auxiliary model scores importance) — https://arxiv.org/html/2607.08032v1
- Governed Memory for Autonomous Agents (separation of authoritative records / append-only episodes / derived memories / transient context) — https://www.preprints.org/frontend/manuscript/a2568934c91b2aea77e2587b304bbcb5/download_pub

## Added 2026-12-25 (scorer sizing/training)

- Small Language Models as Judges: A Survey (quality degrades along language-competence and evaluation-norm axes) — https://www.preprints.org/manuscript/202611.0934
- A survey on LLM-as-a-judge — https://www.sciencedirect.com/science/article/pii/S2666675825004564
- Finetuning LLM Judges for Evaluation (measure agreement over time to catch drift) — https://cameronrwolfe.substack.com/p/finetuned-judge
- Fine-tuning vs prompt engineering 2026 guidance (move to SFT when you need a smaller model or frozen behavior) — https://llm-stats.com/blog/research/fine-tuning-vs-prompt-engineering-2026

## Added 2026-12-26 (memory → temperament)

- Sleep — a brain-state serving systems memory consolidation (hippocampal replay → schema-like neocortical memory) — https://www.sciencedirect.com/science/article/pii/S0896627323002015
- Sleep's Role in Schema Learning and Creative Insights — https://link.springer.com/article/10.1007/s40675-021-00202-5
- Hippocampo-neocortical interaction as compressive retrieval-augmented generation — https://www.nature.com/articles/s41467-026-74357-6
- Narrative Identity (McAdams & McLean 2013) — https://journals.sagepub.com/doi/abs/10.1177/0963721413475622
- From Practice to Model Weights: Consolidating the Skill Library of... (RAG memory → skill curation → LoRA transfer) — https://openreview.net/forum?id=QI800NwjXo
- How LoRA Remembers? A Parametric Memory Law for LLM Finetuning — https://arxiv.org/abs/2605.30260 (code: https://github.com/zjunlp/ParametricMemoryLaw)
- RPMem: Learning Long-Term Recurrent Parametric Memory — https://arxiv.org/html/2609.23466v1

## Caveats

- Several 2026 comparison posts are vendor blogs; treat benchmark claims as unverified.
- Neuroscience summaries here are textbook-level; specific claims (e.g., ~4-item working memory) are contested in the literature.
- Titans/Memory Layers details are from abstracts/blogs; read the papers before building on them.
