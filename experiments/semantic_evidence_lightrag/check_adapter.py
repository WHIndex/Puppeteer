"""Offline integration check for the LightRAG asymmetric embedding boundary."""
import asyncio
import numpy as np
from support import REPO, sys
sys.path.insert(0,str(REPO))
from lightrag.utils import EmbeddingFunc


async def main():
    observed=[]
    async def spy(texts,context="document"):
        observed.append(context)
        return np.zeros((len(texts),4096),dtype=np.float32)
    configured=EmbeddingFunc(embedding_dim=4096,func=spy,supports_asymmetric=True)
    await configured(["body"],context="document")
    await configured(["query"],context="query")
    assert observed==["document","query"]
    default=EmbeddingFunc(embedding_dim=4096,func=spy)
    await default(["negative control"],context="query")
    assert observed[-1]=="document"
    print("PASS: original wrapper forwards query only with supports_asymmetric=True; no model/API used")


if __name__=="__main__":asyncio.run(main())
