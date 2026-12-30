"""Optional semantic nearest-neighbor classifier using a local embedding model."""

import json
import math
from urllib.request import Request, urlopen

from extract import examples


def embed(texts):
    request = Request(
        "http://127.0.0.1:11434/api/embed",
        json.dumps({"model": "all-minilm", "input": texts}).encode(),
        {"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=60) as response:
        return json.load(response)["embeddings"]


def cosine(a, b):
    return sum(x * y for x, y in zip(a, b)) / (math.hypot(*a) * math.hypot(*b))


class SemanticIntent:
    def __init__(self):
        self.vectors = embed([label for label, _ in examples])
        self.cache = {}

    def __call__(self, text):
        if text not in self.cache:
            vector = embed([text])[0]
            self.cache[text] = max(
                (cosine(vector, v), positive)
                for v, (_, positive) in zip(self.vectors, examples)
            )
        return self.cache[text]
