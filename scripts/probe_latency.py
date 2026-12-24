"""Split model latency into network, text prompt and image cost. 8 calls per variant, interleaved."""
import asyncio
import statistics as st
import sys
from probe_models import shots
from reflex.config import Config
from reflex.prompt import messages
from reflex.providers import Model
from reflex.state import now


async def main():
    data = (await shots())[0]
    say, _, _, _, table, jpg, _ = data
    models = [f"accounts/fireworks/{m}" for m in sys.argv[1:]] or [Config().model]
    for name in models:
        m = Model(Config(model=name))
        await m.warm()
        res = {"network round trip": [], "text only": [], "with 768 px image": []}
        for i in range(8):
            t = now(); await m.client.get("/models/none"); res["network round trip"].append(now() - t)
            for k in ("text only", "with 768 px image"):
                msg = messages(False, table, f"data:image/jpeg;base64,{jpg}", (768, 432), f"{say} {i}", [])
                if k == "text only":
                    msg[1]["content"] = [p for p in msg[1]["content"] if p["type"] == "text"]
                t, u, first = now(), {}, None
                async for tok in m.stream(msg, u):
                    first = first or now() - t
                res[k].append(first or now() - t)
        await m.close()
        print(name.split("/")[-1], u.get("prompt_tokens"), u.get("completion_tokens"), u.get("prompt_tokens_details"), f"jpeg {len(jpg) * 3 // 4096} KB")
        for k, v in res.items():
            print(f"   {k:20} p50 {st.median(v) * 1000:5.0f} ms   min {min(v) * 1000:5.0f}   max {max(v) * 1000:5.0f}")

asyncio.run(main())
