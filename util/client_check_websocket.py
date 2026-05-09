import asyncio
import time

import websockets 
from websockets.protocol import State
from util.client_cosmic import Cosmic, console
from config import ClientConfig as Config

_last_log_ts = 0.0
_last_log_msg = ''


def _log_connect_fail(e: Exception):
    global _last_log_ts, _last_log_msg
    msg = f'无法连接到服务端 ws://{Config.addr}:{Config.port}（{type(e).__name__}: {e}）'
    now = time.time()
    if msg != _last_log_msg or now - _last_log_ts > 2:
        console.print(f'[red]{msg}[/]')
        _last_log_ts = now
        _last_log_msg = msg


async def check_websocket() -> bool:
    ws = Cosmic.websocket
    if ws and ws.state == State.OPEN:
        return True
    url = f"ws://{Config.addr}:{Config.port}"
    for _ in range(3):
        try:
            Cosmic.websocket = await websockets.connect(
                url,
                max_size=None,
                subprotocols=["binary"],
            )
            return True
        except Exception as e:
            _log_connect_fail(e)
            await asyncio.sleep(0.5)
    return False
