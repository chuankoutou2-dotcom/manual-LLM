"""WSL のループバックとコンテナ内のループバックを専用の Unix ソケットで結ぶ。"""
import asyncio
from contextlib import suppress


async def pipe(reader, writer):
    while data := await reader.read(65536):
        writer.write(data)
        await writer.drain()
    writer.write_eof()


async def forward(reader, writer, connect):
    peer = None
    try:
        other, peer = await connect()
        async with asyncio.TaskGroup() as tasks:
            tasks.create_task(pipe(reader, peer))
            tasks.create_task(pipe(other, writer))
    except* OSError:
        pass
    finally:
        for stream in (writer, peer):
            if stream:
                stream.close()
                with suppress(OSError):
                    await stream.wait_closed()


async def listen(path, port, *, inside=False):
    if inside:
        def connect():
            return asyncio.open_connection("127.0.0.1", port)
        return await asyncio.start_unix_server(lambda r, w: forward(r, w, connect), path)

    def connect():
        return asyncio.open_unix_connection(path)
    return await asyncio.start_server(lambda r, w: forward(r, w, connect), "127.0.0.1", port)
