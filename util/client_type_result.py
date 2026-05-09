from config import ClientConfig as Config
import keyboard
import pyclip
import platform
import asyncio


async def send_hotkey(combo: str):
    keys = [k.strip().lower() for k in combo.split('+') if k.strip()]
    if not keys:
        return False
    try:
        for key in keys:
            keyboard.press(key)
            await asyncio.sleep(0.01)
        for key in reversed(keys):
            keyboard.release(key)
            await asyncio.sleep(0.01)
        return True
    except Exception as e:
        print(f"[DEBUG] 发送快捷键失败: {combo}, 异常: {type(e).__name__}")
        return False


async def type_result(text):
    
    # 如果文本为空，直接返回
    if not text:
        return

    # 模拟粘贴
    if Config.paste:
        # 保存剪切板
        try:
            temp = pyclip.paste().decode('utf-8')
        except:
            temp = ''

        # 复制结果
        pyclip.copy(text)
        
        await asyncio.sleep(0.05)

        # 粘贴结果
        if platform.system() == 'Darwin':
            keyboard.press(55)
            keyboard.press(9)
            keyboard.release(55)
            keyboard.release(9)
        else:
            # 非 macOS 平台统一固定使用 Ctrl+Shift+V
            await send_hotkey('ctrl + shift + v')
            
            await asyncio.sleep(0.05)

        # 还原剪贴板
        if Config.restore_clip:
            await asyncio.sleep(0.1)
            pyclip.copy(temp)

    # 直接输出模式
    else:
        success = False
        
        # 方法1: 尝试使用 keyboard.write
        try:
            loop = asyncio.get_event_loop()
            
            def safe_write():
                try:
                    keyboard.write(text)
                    return True
                except Exception as e:
                    return False
            
            result = await loop.run_in_executor(None, safe_write)
            if result:
                success = True
                print(f"[DEBUG] keyboard.write 成功输出: {text[:20]}...")
            else:
                print(f"[DEBUG] keyboard.write 失败，尝试其他方法...")
        except Exception as e:
            print(f"[DEBUG] keyboard.write 异常: {type(e).__name__}")
        
        # 方法2: 如果 keyboard.write 失败，尝试使用 xdotool
        if not success and platform.system() == 'Linux':
            try:
                import subprocess
                # 使用 xdotool 输入文本
                subprocess.run(['xdotool', 'type', '--', text], check=True)
                success = True
                print(f"[DEBUG] xdotool 成功输出")
            except (FileNotFoundError, subprocess.CalledProcessError):
                print(f"[DEBUG] xdotool 不可用或失败")
            except Exception as e:
                print(f"[DEBUG] xdotool 异常: {type(e).__name__}")
        
        if not success:
            print(f"[INFO] 文本输出到其他应用失败，仅在控制台显示")
