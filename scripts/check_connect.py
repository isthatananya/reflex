"""Does a new AssemblyAI session open quickly after the last one closed?"""
import asyncio, os, socket, sys, time
import websockets
from reflex import providers  # noqa: F401
U = "wss://streaming.assemblyai.com/v3/ws?sample_rate=16000&speech_model=assemblyai-stt-3-7-realtime-agent"

async def one(i, terminate):
    t = time.perf_counter()
    try:
        async with websockets.connect(U, additional_headers={"Authorization": os.environ["ASSEMBLYAI_API_KEY"]}, open_timeout=20) as ws:
            a = time.perf_counter() - t
            m = await asyncio.wait_for(ws.recv(), 20)
            print(i, f"open {a:.2f}s  Begin {time.perf_counter() - t:.2f}s", ws.remote_address[0], m[:40], flush=True)
            for _ in range(10):
                await ws.send(b"\0" * 1600); await asyncio.sleep(0.05)
            if terminate:
                await ws.send('{"type":"Terminate"}')
                while "Termination" not in await asyncio.wait_for(ws.recv(), 5): pass
    except Exception as e:
        print(i, f"FAILED after {time.perf_counter() - t:.2f}s", repr(e)[:200], flush=True)

async def main():
    print({a[4][0] for a in socket.getaddrinfo("streaming.assemblyai.com", 443)})
    for i in range(6):
        await one(i, True)
asyncio.run(main())
