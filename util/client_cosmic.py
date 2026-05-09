from config import ClientConfig as Config
from asyncio import Queue, AbstractEventLoop
import sounddevice as sd
from typing import List, Union

from rich.console import Console 
from rich.theme import Theme
my_theme = Theme({'markdown.code':'cyan', 'markdown.item.number':'yellow'})
console = Console(highlight=False, soft_wrap=False, theme=my_theme)


class Cosmic:
    """
    用一个 class 存储需要跨模块访问的变量值，命名为 Cosmic
    """
    on = False
    queue_in: Queue
    loop: Union[None, AbstractEventLoop] = None
    audio_files = {}
    stream: Union[None, sd.InputStream] = None
    kwd_list: List[str] = []
    api_mode = getattr(Config, 'api_mode', 'optimize')
    translate_target = getattr(Config, 'translate_target_default', 'zh')
