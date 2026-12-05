"""Labelled questions for the retrieval-accuracy evaluation (retrieval_eval.py).

Each answerable question names the file and a short passage that answers it; retrieval
counts as a hit if a returned chunk contains that passage. Questions are paraphrased, not
copied, so retrieval has to match meaning rather than words. All three files are loaded
together, so the other topics act as distractors.

The unanswerable questions are about things the notes do not cover. Their best relevance
scores show what "nothing relevant found" looks like for this embedding model, which is
how RAG_LOW_RELEVANCE (the live weak-retrieval threshold) is calibrated.
"""
from __future__ import annotations

from dataclasses import dataclass

MATERIALS = {
    "lora_notes.md": "CIS 4626",
    "attention_notes.md": "CIS 4626",
    "lipids.txt": "BIO 3224",
}


@dataclass(frozen=True)
class Question:
    question: str
    file: str | None = None      # None = not answerable from the notes
    passage: str | None = None   # text a correct chunk contains


ANSWERABLE = [
    # LoRA
    Question("What does the rank of a matrix measure?",
             "lora_notes.md", "maximum number of linearly independent rows or columns"),
    Question("How many numbers do you need to store a rank-1 1000 by 1000 matrix?",
             "lora_notes.md", "using only 2,000 numbers"),
    Question("Why doesn't LoRA have to update every entry of the weight matrix?",
             "lora_notes.md", "meaningful changes live in a much smaller low-rank subspace"),
    Question("How many trainable parameters does LoRA add for a 4096x4096 layer with rank 8?",
             "lora_notes.md", "65,536"),
    Question("Does using LoRA make the model slower when it answers?",
             "lora_notes.md", "adding zero latency at runtime"),
    # Attention
    Question("Why is the dot product divided by the square root of the key dimension?",
             "attention_notes.md", "keeps the scores from growing with dimension"),
    Question("What problems with RNNs did the Transformer fix?",
             "attention_notes.md", "makes training hard to parallelize"),
    Question("What is the point of having several attention heads?",
             "attention_notes.md", "runs h heads in parallel"),
    Question("How does a transformer know what order the words are in?",
             "attention_notes.md", "Positional encodings are added to the token embeddings"),
    Question("Why are very long context windows so expensive?",
             "attention_notes.md", "grow with the square of the sequence length"),
    # Lipids
    Question("What is a triglyceride made of?",
             "lipids.txt", "a glycerol molecule and three fatty acids"),
    Question("How are saturated and unsaturated fatty acids different?",
             "lipids.txt", "unsaturated fatty acids have one or multiple carbon-carbon double bonds"),
    Question("Why does the head of a phospholipid like water?",
             "lipids.txt", "the phosphate (head) contains an electrical charge"),
    Question("What does the body need cholesterol for?",
             "lipids.txt", "production of vitamin D, hormones, and bile"),
    Question("How does cholesterol get carried around the body?",
             "lipids.txt", "transported around the body with substances called lipoproteins"),
    Question("What jobs do fats do in the body?",
             "lipids.txt", "Storage of energy"),
]

UNANSWERABLE = [
    Question("What is the late homework policy for CIS 4626?"),
    Question("When is the midterm exam?"),
    Question("How do pooling layers work in a convolutional neural network?"),
    Question("What happens in the Krebs cycle?"),
    Question("How does gradient descent with momentum work?"),
]
