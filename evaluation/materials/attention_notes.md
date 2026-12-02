# Lecture 4: Self-Attention and the Transformer

## Why attention

Recurrent networks read a sequence one token at a time, which makes training hard to parallelize and makes long-range dependencies hard to learn. The Transformer (Vaswani et al., 2017, "Attention Is All You Need") replaces recurrence with self-attention, so every token can look at every other token in one step.

## Queries, keys and values

Each token embedding x is projected into three vectors with learned matrices: a query q = x·W_Q, a key k = x·W_K and a value v = x·W_V.

For a whole sequence, stacking these gives matrices Q, K and V, and scaled dot-product attention is:

Attention(Q, K, V) = softmax(Q·Kᵀ / √d_k) · V

- Q·Kᵀ scores how relevant every token is to every other token.
- Dividing by √d_k (the key dimension) keeps the scores from growing with dimension, which would push softmax into regions with tiny gradients.
- softmax turns each row of scores into weights that sum to 1.
- Multiplying by V gives each token a weighted mix of the other tokens' values.

## Multi-head attention

Instead of one attention function, the Transformer runs h heads in parallel, each with its own W_Q, W_K and W_V. Each head can focus on a different kind of relationship (for example syntax in one head, coreference in another). The heads' outputs are concatenated and projected with W_O.

## Positional encoding

Self-attention by itself ignores word order. Positional encodings are added to the token embeddings so the model knows where each token is. The original paper used fixed sine and cosine functions; many modern models use rotary positional embeddings (RoPE).

## Cost

Attention compares every pair of tokens, so time and memory grow with the square of the sequence length, O(n²). This is the main reason long contexts are expensive.
