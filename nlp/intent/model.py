# -*- coding: utf-8 -*-
import os

import torch
from torch import nn
from transformers import AutoModel, AutoTokenizer

DEFAULT_DIR = os.environ.get("MINILM_DIR", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")


class IntentModel(nn.Module):
    """Pretrained multilingual MiniLM encoder -> masked mean pooling -> dropout -> linear head (7 logits)."""

    def __init__(self, model_dir=DEFAULT_DIR, n_labels=7, dropout=0.1):
        super().__init__()
        self.encoder = AutoModel.from_pretrained(model_dir)
        self.dropout = nn.Dropout(dropout)
        self.head = nn.Linear(self.encoder.config.hidden_size, n_labels)

    def pool(self, input_ids, attention_mask):
        h = self.encoder(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state   # [B, T, 384]
        m = attention_mask.unsqueeze(-1).to(h.dtype)                                           # padding -> 0
        return (h * m).sum(1) / m.sum(1).clamp(min=1e-9)                                        # [B, 384]

    def forward(self, input_ids, attention_mask):
        return self.head(self.dropout(self.pool(input_ids, attention_mask)))                    # [B, 7]


def tokenizer(model_dir=DEFAULT_DIR):
    return AutoTokenizer.from_pretrained(model_dir)


def trainable_state(model):
    """Fine-tuned weights only: the frozen 96M-parameter word-embedding matrix is not saved."""
    return {k: v.detach().clone() for k, v in model.state_dict().items()
            if not k.startswith("encoder.embeddings.word_embeddings")}


def load_checkpoint(path, model_dir=DEFAULT_DIR):
    ck = torch.load(path, map_location="cpu", weights_only=False)
    model = IntentModel(model_dir, n_labels=len(ck["labels"]), dropout=ck["config"]["dropout"])
    missing, unexpected = model.load_state_dict(ck["state"], strict=False)
    assert not unexpected and all(k.startswith("encoder.embeddings.word_embeddings") for k in missing)
    model.eval()
    return model, ck
