"""Character TF-IDF with exact cosine search. No remote embedding or unsafe index loads."""

import hashlib
import math
import re
from collections import Counter
from pathlib import Path

import faiss
import numpy as np
from langchain_core.documents import Document
from pypdf import PdfReader


def passages(path):
    if path.suffix.lower() == ".pdf":
        for i, page in enumerate(PdfReader(path).pages, 1):
            yield f"第 {i} 页", page.extract_text() or ""
    elif path.suffix.lower() in (".md", ".txt"):
        section = "正文"
        for part in re.split(r"(?m)^#+\s+", path.read_text(encoding="utf-8")):
            if not part.strip():
                continue
            title, newline, body = part.partition("\n")
            if path.suffix.lower() == ".md" and newline:
                section, part = title.strip(), body
            yield section, part


def grams(text):
    clean = re.sub(r"[^\w]+", "", text.lower())
    return Counter(clean[i : i + n] for n in (2, 3) for i in range(len(clean) - n + 1))


class Manual:
    def __init__(self, folder):
        self.docs = []
        fingerprint = hashlib.sha256()
        for path in sorted(Path(folder).iterdir()):
            if not path.is_file() or path.is_symlink():
                continue
            for section, body in passages(path):
                text = " ".join(body.split())
                for i in range(0, len(text), 360):
                    part = text[i : i + 420]
                    source = f"{path.name} · {section} · 段 {1+i//360}"
                    self.docs.append(Document(page_content=part, metadata={"source": source}))
                    fingerprint.update((source + part).encode())
                    if i + 420 >= len(text):
                        break
        self.version = fingerprint.hexdigest()
        counts = Counter()
        for doc in self.docs:
            counts.update(grams(doc.page_content).keys())
        self.idf = {k: 1 + math.log((1 + len(self.docs)) / (1 + v)) for k, v in counts.items()}
        self.index = faiss.IndexFlatIP(4096)
        if self.docs:
            self.index.add(np.vstack([self.vector(d.page_content) for d in self.docs]))

    def vector(self, text):
        vec = np.zeros(4096, dtype="float32")
        for gram, count in grams(text).items():
            if gram in self.idf:
                pos = int.from_bytes(hashlib.blake2b(gram.encode(), digest_size=2).digest(), "big")
                vec[pos % len(vec)] += (1 + math.log(count)) * self.idf[gram]
        return vec / max(float(np.linalg.norm(vec)), 1.0)

    def search(self, question):
        query = re.sub(r"怎么|如何|什么|为什么|可以|请问|多少|支持|是否", " ", question)
        vec = self.vector(query)
        if not vec.any():
            return []
        scores, ids = self.index.search(vec.reshape(1, -1), 4)
        hits = []
        for score, idx in zip(scores[0], ids[0]):
            if idx < 0 or score < max(0.045, 0.55 * scores[0][0]):
                continue
            doc = self.docs[int(idx)]
            if grams(query).keys() & grams(doc.page_content).keys():
                hits.append({"source": doc.metadata["source"], "text": doc.page_content})
        return hits[:3]
