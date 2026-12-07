# Retrieval accuracy (2026-12-04 19:30)

Embedding model: gemini-embedding-001

Materials: lora_notes.md (3 chunks), attention_notes.md (3 chunks), lipids.txt (6 chunks). Retrieval: k = 4; MMR fetch_k = 16, lambda = 0.5.

| Strategy | hit@1 | hit@k | MRR | right file first |
| --- | --- | --- | --- | --- |
| similarity | 94% | 100% | 0.97 | 100% |
| mmr | 94% | 100% | 0.97 | 100% |

16 answerable questions, 5 unanswerable.

## Weak-retrieval threshold (RAG_LOW_RELEVANCE)

- Best relevance, answerable questions: 0.670, 0.708, 0.710, 0.712, 0.735, 0.739, 0.741, 0.744, 0.744, 0.746, 0.756, 0.756, 0.758, 0.762, 0.815, 0.827
- Best relevance, unanswerable questions: 0.551, 0.569, 0.601, 0.609, 0.613
- Suggested threshold: **0.641** (21/21 questions on the right side; the two groups separate cleanly). Set it with RAG_LOW_RELEVANCE in .env.

## Per question

| Question | Answer in | similarity rank | MMR rank | best relevance |
| --- | --- | --- | --- | --- |
| What does the rank of a matrix measure? | lora_notes.md | 1 | 1 | 0.708 |
| How many numbers do you need to store a rank-1 1000 by 1000 matrix? | lora_notes.md | 1 | 1 | 0.758 |
| Why doesn't LoRA have to update every entry of the weight matrix? | lora_notes.md | 2 | 2 | 0.827 |
| How many trainable parameters does LoRA add for a 4096x4096 layer with rank 8? | lora_notes.md | 1 | 1 | 0.815 |
| Does using LoRA make the model slower when it answers? | lora_notes.md | 1 | 1 | 0.741 |
| Why is the dot product divided by the square root of the key dimension? | attention_notes.md | 1 | 1 | 0.670 |
| What problems with RNNs did the Transformer fix? | attention_notes.md | 1 | 1 | 0.712 |
| What is the point of having several attention heads? | attention_notes.md | 1 | 1 | 0.739 |
| How does a transformer know what order the words are in? | attention_notes.md | 1 | 1 | 0.744 |
| Why are very long context windows so expensive? | attention_notes.md | 1 | 1 | 0.746 |
| What is a triglyceride made of? | lipids.txt | 1 | 1 | 0.744 |
| How are saturated and unsaturated fatty acids different? | lipids.txt | 1 | 1 | 0.735 |
| Why does the head of a phospholipid like water? | lipids.txt | 1 | 1 | 0.710 |
| What does the body need cholesterol for? | lipids.txt | 1 | 1 | 0.762 |
| How does cholesterol get carried around the body? | lipids.txt | 1 | 1 | 0.756 |
| What jobs do fats do in the body? | lipids.txt | 1 | 1 | 0.756 |
| What is the late homework policy for CIS 4626? | (not in notes) | — | — | 0.551 |
| When is the midterm exam? | (not in notes) | — | — | 0.569 |
| How do pooling layers work in a convolutional neural network? | (not in notes) | — | — | 0.609 |
| What happens in the Krebs cycle? | (not in notes) | — | — | 0.601 |
| How does gradient descent with momentum work? | (not in notes) | — | — | 0.613 |

## Misses and what came back instead

None: MMR found the answering passage for every question.