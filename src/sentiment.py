"""Clause-level sentiment with two interchangeable backends.

  xlmr  : cardiffnlp/twitter-xlm-roberta-base-sentiment  (free, local, multilingual:
          handles English, Hindi and Hinglish; trained on ~200M tweets)
  stars : baseline: copy the review's star rating (1-2 neg, 3 neu, 4-5 pos)

Comparing them is itself an insight: how often does a 4-star review hide a
negative clause about refunds?
"""
import pandas as pd

from src.utils import get_logger

log = get_logger("sentiment")

MODEL_NAME = "cardiffnlp/twitter-xlm-roberta-base-sentiment"
LABELS = ["negative", "neutral", "positive"]


def stars_sentiment(ratings: pd.Series) -> pd.DataFrame:
    lab = ratings.map(lambda r: "negative" if r <= 2 else ("neutral" if r == 3 else "positive"))
    return pd.DataFrame({"sentiment": lab, "sent_score": ratings.map({1: -1, 2: -.5, 3: 0, 4: .5, 5: 1})})


class XLMRSentiment:
    def __init__(self, batch_size: int = 64):
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        self.torch = torch
        self.device = ("mps" if torch.backends.mps.is_available()
                       else "cuda" if torch.cuda.is_available() else "cpu")
        log.info(f"loading {MODEL_NAME} on {self.device} (first run downloads ~1 GB)")
        self.tok = AutoTokenizer.from_pretrained(MODEL_NAME)
        self.model = AutoModelForSequenceClassification.from_pretrained(MODEL_NAME).to(self.device).eval()
        self.batch_size = batch_size

    def predict(self, texts: list[str]) -> pd.DataFrame:
        out_lab, out_score = [], []
        n = len(texts)
        for start in range(0, n, self.batch_size):
            batch = texts[start:start + self.batch_size]
            enc = self.tok(batch, padding=True, truncation=True, max_length=96,
                           return_tensors="pt").to(self.device)
            with self.torch.no_grad():
                probs = self.model(**enc).logits.softmax(-1).cpu().numpy()
            for p in probs:
                out_lab.append(LABELS[p.argmax()])
                out_score.append(float(p[2] - p[0]))      # -1 (neg) .. +1 (pos)
            if (start // self.batch_size) % 50 == 0:
                log.info(f"sentiment: {min(start + self.batch_size, n):,}/{n:,}")
        return pd.DataFrame({"sentiment": out_lab, "sent_score": out_score})
