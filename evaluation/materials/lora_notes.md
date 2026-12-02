# Understanding Low Rank in Linear Algebra & LoRA Fine-Tuning

## Core idea: rank

In linear algebra, rank measures the true "information content" or dimensionality of a matrix: the maximum number of linearly independent rows or columns it contains.

When a matrix is low rank, most of its rows or columns are redundant combinations of just a few core vectors. Because of that redundancy, the whole matrix can be represented exactly (or very closely) by multiplying two much smaller matrices together.

## A concrete intuition

Imagine a 1000 × 1000 grid of numbers (1,000,000 total parameters).

- If every row is independent and captures unique information, the matrix has full rank (r = 1000). You need all 1,000,000 numbers to describe it.
- Now suppose every row is just a multiple of a single row (Row 2 is 2 × Row 1, Row 3 is 5 × Row 1). The grid is huge, but it contains only one independent pattern. Its rank is 1.

Instead of storing 1,000,000 numbers, you can store two vectors: a column vector A (1000 × 1) and a row vector B (1 × 1000). Multiplying A × B reconstructs the exact 1000 × 1000 grid using only 2,000 numbers, a 99.8% reduction.

## How this connects to LoRA

During full fine-tuning of an LLM, you update a large pretrained weight matrix W₀ (say 4096 × 4096 ≈ 16.7M parameters) by learning an update matrix ΔW of the same size:

W = W₀ + ΔW

The authors of LoRA (Low-Rank Adaptation) observed that when adapting a model to a specific downstream task, ΔW does not need to change the whole 4096-dimensional space independently. The meaningful changes live in a much smaller low-rank subspace (often r = 8 or r = 16).

So instead of learning the 4096 × 4096 matrix ΔW directly, LoRA freezes W₀ and decomposes ΔW into two thin, low-rank matrices:

ΔW = B · A

| Matrix | Dimensions (r = 8) | Parameters |
| --- | --- | --- |
| Full ΔW | 4096 × 4096 | 16,777,216 |
| LoRA matrix B | 4096 × 8 | 32,768 |
| LoRA matrix A | 8 × 4096 | 32,768 |
| Total LoRA (B · A) | effectively 4096 × 4096 | 65,536 (about 256× smaller) |

## Why it works so well

- During training, only A and B receive gradients, which cuts GPU memory use and speeds up backpropagation.
- During inference, you can compute W₀ + B · A once and merge it into the original weight matrix, adding zero latency at runtime.
