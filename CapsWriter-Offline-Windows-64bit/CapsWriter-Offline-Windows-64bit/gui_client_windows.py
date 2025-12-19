# coding: utf-8

print("=== 文件开始加载 ===")

import os
import sys
import asyncio
import math
import random
import time
import threading
import json
from pathlib import Path

print("基础模块导入完成")

import tkinter as tk
# 不导入ttk，避免主题事件问题
# from tkinter import ttk, messagebox, simpledialog
from tkinter import messagebox, simpledialog
import numpy as np
import keyboard

print("第三方模块导入完成")

print("开始导入项目模块...")

try:
    from config import ClientConfig as Config
    print("✓ config.py 导入成功")
except Exception as e:
    print(f"❌ config.py 导入失败: {e}")

try:
    from util.client_cosmic import console, Cosmic
    print("✓ client_cosmic 导入成功")
except Exception as e:
    print(f"❌ client_cosmic 导入失败: {e}")

try:
    from util.client_stream import stream_open, stream_close
    print("✓ client_stream 导入成功")
except Exception as e:
    print(f"❌ client_stream 导入失败: {e}")

try:
    from util.client_recv_result import recv_result
    print("✓ client_recv_result 导入成功")
except Exception as e:
    print(f"❌ client_recv_result 导入失败: {e}")

try:
    from util.client_hot_update import update_hot_all, observe_hot
    print("✓ client_hot_update 导入成功")
except Exception as e:
    print(f"❌ client_hot_update 导入失败: {e}")

try:
    from util.empty_working_set import empty_current_working_set
    print("✓ empty_working_set 导入成功")
except Exception as e:
    print(f"❌ empty_working_set 导入失败: {e}")

print("项目模块导入完成")

# 确保根目录位置正确
BASE_DIR = os.path.dirname(__file__)
os.chdir(BASE_DIR)

class SiriStyleOrb:
    """真正的Siri样式粒子球体 - 高级版本"""
    
    def __init__(self, canvas, x, y):
        self.canvas = canvas
        self.x = x
        self.y = y
        self.is_active = False
        self.audio_level = 0.0
        self.animation_running = False
        self.frame_count = 0
        
        # Siri样式的波形参数
        self.waves = []
        self.create_waves()
        
        # 中心发光效果
        self.glow_radius = 0
        self.glow_alpha = 0
        
    def create_waves(self):
        """创建多层波形"""
        # 创建7层不同的波形，模拟Siri的多层效果
        wave_configs = [
            {'amplitude': 15, 'frequency': 0.02, 'speed': 0.03, 'color_offset': 0, 'thickness': 8},
            {'amplitude': 12, 'frequency': 0.025, 'speed': 0.025, 'color_offset': 0.5, 'thickness': 6},
            {'amplitude': 10, 'frequency': 0.03, 'speed': 0.02, 'color_offset': 1.0, 'thickness': 4},
            {'amplitude': 8, 'frequency': 0.035, 'speed': 0.015, 'color_offset': 1.5, 'thickness': 3},
            {'amplitude': 6, 'frequency': 0.04, 'speed': 0.01, 'color_offset': 2.0, 'thickness': 2},
            {'amplitude': 4, 'frequency': 0.045, 'speed': 0.008, 'color_offset': 2.5, 'thickness': 2},
            {'amplitude': 3, 'frequency': 0.05, 'speed': 0.005, 'color_offset': 3.0, 'thickness': 1},
        ]
        
        for config in wave_configs:
            wave = {
                'amplitude': config['amplitude'],
                'frequency': config['frequency'],
                'speed': config['speed'],
                'phase': random.uniform(0, 2 * math.pi),
                'color_offset': config['color_offset'],
                'thickness': config['thickness'],
                'points': []
            }
            self.waves.append(wave)
    
    def update_waves(self):
        """更新波形状态"""
        if not self.animation_running:
            return
            
        self.frame_count += 1
        base_time = self.frame_count * 0.05
        
        for wave in self.waves:
            # 更新相位
            wave['phase'] += wave['speed']
            if wave['phase'] > 2 * math.pi:
                wave['phase'] -= 2 * math.pi
            
            # 生成波形点
            points = []
            num_points = 120  # 更多点以获得更平滑的曲线
            
            for i in range(num_points):
                angle = (i / num_points) * 2 * math.pi
                
                if self.is_active:
                    # 激活状态：复杂的波形变化
                    base_radius = 25
                    
                    # 多重频率叠加，创造复杂波形
                    amplitude1 = wave['amplitude'] * self.audio_level * math.sin(base_time + wave['phase'])
                    amplitude2 = wave['amplitude'] * 0.3 * self.audio_level * math.sin(base_time * 2 + angle * 3)
                    amplitude3 = wave['amplitude'] * 0.2 * self.audio_level * math.sin(base_time * 0.5 + angle * 5)
                    
                    radius = base_radius + amplitude1 + amplitude2 + amplitude3
                    
                    # 添加更多变化
                    radius += wave['amplitude'] * 0.1 * math.sin(angle * 8 + base_time * 3)
                else:
                    # 非激活状态：温和的呼吸效果
                    base_radius = 20
                    breath_effect = 3 * math.sin(base_time * 0.5 + wave['phase'])
                    radius = base_radius + breath_effect
                
                # 计算点的位置
                px = self.x + radius * math.cos(angle)
                py = self.y + radius * math.sin(angle)
                points.extend([px, py])
            
            wave['points'] = points
    
    def draw_waves(self):
        """绘制波形"""
        if not self.animation_running:
            return
            
        self.canvas.delete("siri_wave")
        
        # 绘制背景发光效果
        if self.is_active:
            self.glow_radius = min(40, self.glow_radius + 2)
            self.glow_alpha = min(0.3, self.glow_alpha + 0.02)
        else:
            self.glow_radius = max(0, self.glow_radius - 1)
            self.glow_alpha = max(0, self.glow_alpha - 0.01)
        
        # 绘制多层发光背景
        if self.glow_radius > 0:
            for i in range(5):
                alpha = self.glow_alpha * (1 - i * 0.15)
                radius = self.glow_radius + i * 8
                
                # 使用渐变色模拟发光
                if alpha > 0:
                    blue_val = int(100 + 100 * alpha)
                    color = f"#{blue_val:02x}{blue_val:02x}ff"
                    
                    self.canvas.create_oval(
                        self.x - radius, self.y - radius,
                        self.x + radius, self.y + radius,
                        fill=color, outline="", tags="siri_wave",
                        stipple="gray25"  # 添加透明效果
                    )
        
        # 绘制波形
        for i, wave in enumerate(self.waves):
            if len(wave['points']) < 4:
                continue
            
            # 计算颜色
            time_factor = math.sin(self.frame_count * 0.05 + wave['color_offset'])
            
            if self.is_active:
                # 激活时：蓝色到紫色的渐变
                r = int(50 + 150 * (0.5 + 0.5 * time_factor))
                g = int(100 + 100 * (0.5 + 0.3 * time_factor))
                b = int(200 + 55 * (0.5 + 0.5 * time_factor))
                
                # 根据音频级别调整亮度
                brightness = 0.7 + 0.3 * self.audio_level
                r = int(r * brightness)
                g = int(g * brightness)
                b = int(b * brightness)
            else:
                # 非激活时：温和的蓝灰色
                base_gray = 80 + int(30 * (0.5 + 0.5 * time_factor))
                r = base_gray
                g = base_gray + 20
                b = base_gray + 40
            
            # 确保颜色值在有效范围内
            r = max(0, min(255, r))
            g = max(0, min(255, g))
            b = max(0, min(255, b))
            color = f"#{r:02x}{g:02x}{b:02x}"
            
            # 绘制平滑波形
            try:
                self.canvas.create_line(
                    wave['points'],
                    fill=color,
                    width=wave['thickness'],
                    smooth=True,
                    tags="siri_wave",
                    capstyle=tk.ROUND,
                    joinstyle=tk.ROUND
                )
            except:
                pass  # 忽略绘制错误
        
        # 绘制中心点
        center_size = 3
        if self.is_active:
            center_size = 3 + int(2 * self.audio_level)
        
        center_color = "#ffffff" if self.is_active else "#6080a0"
        self.canvas.create_oval(
            self.x - center_size, self.y - center_size,
            self.x + center_size, self.y + center_size,
            fill=center_color, outline="", tags="siri_wave"
        )
    
    def set_active(self, active, audio_level=0):
        """设置激活状态和音频级别"""
        self.is_active = active
        self.audio_level = min(1.0, max(0.0, audio_level))
        
        # 音频级别越高，波形变化越剧烈
        if active and audio_level > 0:
            for wave in self.waves:
                wave['amplitude'] *= (1 + audio_level * 0.5)
    
    def start_animation(self):
        """开始动画"""
        self.animation_running = True
        self.animate()
    
    def stop_animation(self):
        """停止动画"""
        self.animation_running = False
    
    def animate(self):
        """动画循环"""
        if self.animation_running:
            self.update_waves()
            self.draw_waves()
            # 60FPS for smooth animation
            self.canvas.after(16, self.animate)


class HotWordTrainer:
    """热词训练器 - Windows优化版本"""
    
    def __init__(self, parent):
        self.parent = parent
        self.training_window = None
        self.is_recording = False
        self.recorded_text = ""
        
    def start_training(self):
        """启动热词训练"""
        if self.training_window is not None:
            self.training_window.lift()
            return
        
        self.create_training_window()
        
    def create_training_window(self):
        """创建训练窗口"""
        self.training_window = tk.Toplevel(self.parent)
        self.training_window.title("热词训练 - CapsWriter")
        self.training_window.geometry("450x350")
        self.training_window.resizable(False, False)
        
        # Windows样式
        self.training_window.configure(bg='#f0f0f0')
        
        # 居中显示
        self.center_window()
        
        # 创建主框架
        main_frame = tk.Frame(self.training_window, bg='#f0f0f0', padx=20, pady=20)
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # 标题
        title_label = tk.Label(
            main_frame, 
            text="🎤 热词训练", 
            font=("Microsoft YaHei", 18, "bold"),
            bg='#f0f0f0',
            fg='#2c3e50'
        )
        title_label.pack(pady=(0, 20))
        
        # 步骤说明框架 - 使用纯tkinter
        steps_frame = tk.Frame(
            main_frame, 
            bg='#f0f0f0',
            relief=tk.RIDGE,
            bd=1
        )
        steps_frame.pack(fill=tk.X, pady=(0, 20))
        
        # 步骤说明标题
        steps_title = tk.Label(
            steps_frame,
            text="训练步骤",
            font=("Microsoft YaHei", 10, "bold"),
            bg='#f0f0f0',
            fg='#34495e'
        )
        steps_title.pack(anchor='w', padx=10, pady=(5, 0))
        
        steps_text = """1. 按住 Ctrl+Shift 开始录制热词发音
2. 松开按键停止录制
3. 在下方输入对应的文字
4. 点击保存，系统将学习这个热词"""
        
        tk.Label(
            steps_frame,
            text=steps_text,
            font=("Microsoft YaHei", 9),
            bg='#f0f0f0',
            fg='#7f8c8d',
            justify=tk.LEFT
        ).pack(padx=10, pady=10)
        
        # 录音状态显示
        self.status_frame = tk.Frame(main_frame, bg='#f0f0f0')
        self.status_frame.pack(fill=tk.X, pady=(0, 15))
        
        self.status_label = tk.Label(
            self.status_frame,
            text="● 准备就绪，按住 Ctrl+Shift 开始录音",
            font=("Microsoft YaHei", 10),
            bg='#f0f0f0',
            fg='#27ae60'
        )
        self.status_label.pack()
        
        # 文本输入区域 - 使用纯tkinter
        input_frame = tk.Frame(
            main_frame,
            bg='#f0f0f0',
            relief=tk.RIDGE,
            bd=1
        )
        input_frame.pack(fill=tk.X, pady=(0, 20))
        
        # 输入框标题
        input_title = tk.Label(
            input_frame,
            text="热词文本",
            font=("Microsoft YaHei", 10, "bold"),
            bg='#f0f0f0',
            fg='#34495e'
        )
        input_title.pack(anchor='w', padx=10, pady=(5, 0))
        
        self.text_entry = tk.Entry(
            input_frame,
            width=40,
            font=("Microsoft YaHei", 12),
            relief=tk.RIDGE,
            bd=1
        )
        self.text_entry.pack(padx=10, pady=10)
        self.text_entry.bind('<Return>', lambda e: self.save_hotword())
        
        # 按钮区域
        button_frame = tk.Frame(main_frame, bg='#f0f0f0')
        button_frame.pack(fill=tk.X)
        
        # 保存按钮
        self.save_button = tk.Button(
            button_frame,
            text="💾 保存热词",
            command=self.save_hotword,
            font=("Microsoft YaHei", 10, "bold"),
            bg='#3498db',
            fg='white',
            relief=tk.FLAT,
            padx=20,
            pady=8,
            cursor='hand2'
        )
        self.save_button.pack(side=tk.LEFT, padx=(0, 10))
        
        # 取消按钮
        cancel_button = tk.Button(
            button_frame,
            text="❌ 取消",
            command=self.close_training_window,
            font=("Microsoft YaHei", 10),
            bg='#e74c3c',
            fg='white',
            relief=tk.FLAT,
            padx=20,
            pady=8,
            cursor='hand2'
        )
        cancel_button.pack(side=tk.LEFT)
        
        # 清除按钮
        clear_button = tk.Button(
            button_frame,
            text="🗑️ 清除",
            command=self.clear_input,
            font=("Microsoft YaHei", 10),
            bg='#95a5a6',
            fg='white',
            relief=tk.FLAT,
            padx=20,
            pady=8,
            cursor='hand2'
        )
        clear_button.pack(side=tk.RIGHT)
        
        # 绑定关闭事件
        self.training_window.protocol("WM_DELETE_WINDOW", self.close_training_window)
        
        # 启动按键监听
        self.start_key_listening()
        
    def center_window(self):
        """窗口居中"""
        self.training_window.update_idletasks()
        x = (self.training_window.winfo_screenwidth() // 2) - (450 // 2)
        y = (self.training_window.winfo_screenheight() // 2) - (350 // 2)
        self.training_window.geometry(f"450x350+{x}+{y}")
        
    def start_key_listening(self):
        """开始监听Ctrl+Shift组合键"""
        def key_listener():
            while self.training_window and self.training_window.winfo_exists():
                try:
                    if keyboard.is_pressed('ctrl+shift'):
                        if not self.is_recording:
                            self.training_window.after(0, self.start_recording)
                    else:
                        if self.is_recording:
                            self.training_window.after(0, self.stop_recording)
                    time.sleep(0.05)  # Windows上更频繁的检查
                except:
                    break
        
        threading.Thread(target=key_listener, daemon=True).start()
        
    def start_recording(self):
        """开始录音"""
        if self.is_recording:
            return
            
        self.is_recording = True
        self.status_label.config(
            text="🔴 正在录音... (松开 Ctrl+Shift 停止)",
            fg='#e74c3c'
        )
        
        # 启动录音逻辑
        if hasattr(Cosmic, 'queue_in') and Cosmic.queue_in:
            try:
                asyncio.run_coroutine_threadsafe(
                    Cosmic.queue_in.put({
                        'type': 'begin', 
                        'time': time.time(), 
                        'data': None
                    }),
                    Cosmic.loop
                )
                Cosmic.on = time.time()
            except Exception as e:
                print(f"录音启动失败: {e}")
        
    def stop_recording(self):
        """停止录音"""
        if not self.is_recording:
            return
            
        self.is_recording = False
        self.status_label.config(
            text="✅ 录音完成，请输入对应的热词文本",
            fg='#27ae60'
        )
        
        # 停止录音逻辑
        if hasattr(Cosmic, 'queue_in') and Cosmic.queue_in:
            try:
                asyncio.run_coroutine_threadsafe(
                    Cosmic.queue_in.put({
                        'type': 'finish',
                        'time': time.time(),
                        'data': None
                    }),
                    Cosmic.loop
                )
                Cosmic.on = False
            except Exception as e:
                print(f"录音停止失败: {e}")
        
        # 聚焦到文本输入框
        self.text_entry.focus_set()
        
    def save_hotword(self):
        """保存热词到系统"""
        text = self.text_entry.get().strip()
        if not text:
            messagebox.showwarning("提示", "请输入热词文本！")
            return
        
        try:
            # 保存到中文热词文件
            hot_zh_path = Path("hot-zh.txt")
            with open(hot_zh_path, "a", encoding="utf-8") as f:
                f.write(f"\n{text}")
            
            # 更新热词系统
            from util.client_hot_update import update_hot_zh
            update_hot_zh()
            
            messagebox.showinfo("成功", f"热词 '{text}' 已成功保存并加载到系统！")
            self.close_training_window()
            
        except Exception as e:
            messagebox.showerror("错误", f"保存热词失败:\n{str(e)}")
    
    def clear_input(self):
        """清除输入"""
        self.text_entry.delete(0, tk.END)
        self.text_entry.focus_set()
    
    def close_training_window(self):
        """关闭训练窗口"""
        if self.training_window:
            try:
                self.training_window.destroy()
            except:
                pass
            finally:
                self.training_window = None


class WindowsSiriGUI:
    """Windows优化的主GUI界面"""
    
    def __init__(self):
        self.root = tk.Tk()
        self.setup_window()
        self.setup_canvas()
        self.setup_orb()
        self.setup_variables()
        self.bind_events()
        self.start_systems()
        
    def setup_window(self):
        """设置窗口属性"""
        self.root.title("CapsWriter-Offline GUI")
        self.root.geometry("200x200")
        
        # 使用深色背景，更像Siri
        self.root.configure(bg='#1a1a1a')
        self.root.attributes('-topmost', True)
        self.root.overrideredirect(True)  # 无边框
        
        # 更好的透明效果
        try:
            self.root.attributes('-alpha', 0.85)
            # Windows特定设置
            self.root.wm_attributes('-transparentcolor', '#1a1a1a')
        except:
            pass
        
        # 居中显示
        self.center_window()
        
    def center_window(self):
        """窗口居中"""
        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        x = (screen_width - 200) // 2
        y = (screen_height - 200) // 2
        self.root.geometry(f"200x200+{x}+{y}")
        
    def setup_canvas(self):
        """设置画布"""
        self.canvas = tk.Canvas(
            self.root,
            width=200,
            height=200,
            bg='#1a1a1a',  # 深色背景
            highlightthickness=0,
            bd=0
        )
        self.canvas.pack()
        
    def setup_orb(self):
        """设置粒子球体"""
        self.orb = SiriStyleOrb(self.canvas, 100, 100)
        self.hotword_trainer = HotWordTrainer(self.root)
        
    def setup_variables(self):
        """设置变量"""
        self.dragging = False
        self.drag_start_x = 0
        self.drag_start_y = 0
        self.is_recording = False
        self.long_press_timer = None
        
    def bind_events(self):
        """绑定事件"""
        # 鼠标事件
        self.canvas.bind("<Button-1>", self.on_mouse_down)
        self.canvas.bind("<B1-Motion>", self.on_mouse_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_mouse_up)
        self.canvas.bind("<Button-3>", self.show_context_menu)
        self.canvas.bind("<Double-Button-1>", self.on_double_click)
        
        # 键盘事件
        self.root.bind("<Key>", self.on_key_press)
        
    def on_mouse_down(self, event):
        """鼠标按下"""
        self.drag_start_x = event.x
        self.drag_start_y = event.y
        
        # 检查是否在球体范围内
        distance = math.sqrt((event.x - 100)**2 + (event.y - 100)**2)
        if distance <= 60:
            self.dragging = True
            # 启动长按计时器
            self.long_press_timer = self.root.after(300, self.start_long_press_recording)
        
    def on_mouse_drag(self, event):
        """鼠标拖拽"""
        if self.dragging:
            # 取消长按录音
            if self.long_press_timer:
                self.root.after_cancel(self.long_press_timer)
                self.long_press_timer = None
            
            # 计算新位置
            dx = event.x_root - self.root.winfo_rootx() - self.drag_start_x
            dy = event.y_root - self.root.winfo_rooty() - self.drag_start_y
            
            new_x = self.root.winfo_x() + dx
            new_y = self.root.winfo_y() + dy
            
            # 边界检查
            screen_width = self.root.winfo_screenwidth()
            screen_height = self.root.winfo_screenheight()
            new_x = max(0, min(screen_width - 200, new_x))
            new_y = max(0, min(screen_height - 200, new_y))
            
            self.root.geometry(f"200x200+{new_x}+{new_y}")
        
    def on_mouse_up(self, event):
        """鼠标释放"""
        if self.long_press_timer:
            self.root.after_cancel(self.long_press_timer)
            self.long_press_timer = None
        
        self.dragging = False
        if self.is_recording:
            self.stop_recording()
            
    def on_double_click(self, event):
        """双击打开热词训练"""
        self.hotword_trainer.start_training()
        
    def start_long_press_recording(self):
        """长按开始录音"""
        if self.dragging and not self.is_recording:
            self.start_recording()
            self.long_press_timer = None
            
    def on_key_press(self, event):
        """按键处理"""
        pass  # 由后台线程处理
        
    def start_recording(self):
        """开始录音"""
        if self.is_recording:
            return
            
        self.is_recording = True
        print("🎤 开始录音...")
        
        # 启动录音逻辑 - 修复版本
        try:
            if hasattr(Cosmic, 'loop') and Cosmic.loop and not Cosmic.loop.is_closed():
                # 使用异步方式发送开始信号
                future = asyncio.run_coroutine_threadsafe(
                    Cosmic.queue_in.put({
                        'type': 'begin', 
                        'time': time.time(), 
                        'data': None
                    }),
                    Cosmic.loop
                )
                future.result(timeout=1.0)  # 等待最多1秒
                Cosmic.on = time.time()
                print("✓ 录音信号已发送")
            else:
                print("⚠️ 异步环境未就绪，使用本地模拟")
        except Exception as e:
            print(f"❌ 录音启动失败: {e}")
        
        # 模拟音频级别变化
        def simulate_audio():
            frame_count = 0
            while self.is_recording:
                # 生成更真实的音频级别变化
                frame_count += 1
                base_level = 0.4 + 0.6 * math.sin(frame_count * 0.1)
                noise = 0.15 * (random.random() - 0.5)
                audio_level = max(0.1, min(1.0, base_level + noise))
                
                self.orb.set_active(True, audio_level)
                time.sleep(0.05)  # 更频繁的更新
        
        # 启动音频模拟线程
        self.audio_thread = threading.Thread(target=simulate_audio, daemon=True)
        self.audio_thread.start()
                
    def stop_recording(self):
        """停止录音"""
        if not self.is_recording:
            return
            
        self.is_recording = False
        self.orb.set_active(False)
        print("🛑 停止录音...")
        
        # 停止录音逻辑 - 修复版本
        try:
            if hasattr(Cosmic, 'loop') and Cosmic.loop and not Cosmic.loop.is_closed():
                # 使用异步方式发送停止信号
                future = asyncio.run_coroutine_threadsafe(
                    Cosmic.queue_in.put({
                        'type': 'finish',
                        'time': time.time(),
                        'data': None
                    }),
                    Cosmic.loop
                )
                future.result(timeout=1.0)  # 等待最多1秒
                Cosmic.on = False
                print("✓ 停止信号已发送")
            else:
                print("⚠️ 异步环境未就绪")
        except Exception as e:
            print(f"❌ 录音停止失败: {e}")
                
    def start_systems(self):
        """启动各个系统"""
        # 启动动画
        self.orb.start_animation()
        
    def show_context_menu(self, event):
        """显示右键菜单"""
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label="🎤 热词训练", command=self.hotword_trainer.start_training)
        menu.add_separator()
        menu.add_command(label="📌 置顶", command=self.toggle_topmost)
        menu.add_command(label="❌ 退出", command=self.quit_app)
        
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()
            
    def toggle_topmost(self):
        """切换置顶状态"""
        current = self.root.attributes('-topmost')
        self.root.attributes('-topmost', not current)
        
    def quit_app(self):
        """退出应用"""
        try:
            self.orb.stop_animation()
            # 安全退出，避免ttk错误
            self.root.after(100, self._safe_quit)
        except:
            pass
    
    def _safe_quit(self):
        """安全退出GUI"""
        try:
            self.root.quit()
            self.root.destroy()
        except:
            pass
        
    def run(self):
        """运行GUI - 安全版本"""
        def safe_mainloop():
            try:
                self.root.mainloop()
            except KeyboardInterrupt:
                print("GUI被用户中断")
            except tk.TclError as e:
                if "application has been destroyed" in str(e):
                    print("GUI窗口已销毁")
                else:
                    print(f"GUI Tcl错误: {e}")
            except Exception as e:
                print(f"GUI运行错误: {e}")
            finally:
                # 确保资源清理
                try:
                    if hasattr(self, 'orb'):
                        self.orb.stop_animation()
                except:
                    pass
                
                try:
                    self.root.quit()
                except:
                    pass
        
        # 设置退出处理
        def on_closing():
            try:
                self.orb.stop_animation()
                self.root.after(50, self.root.quit)  # 延迟退出
            except:
                pass
        
        self.root.protocol("WM_DELETE_WINDOW", on_closing)
        
        # 运行主循环
        safe_mainloop()


def main_windows_gui():
    """Windows主函数 - 同步版本"""
    print("Step 6.1: 进入主函数")
    
    # 初始化系统
    print("Step 6.2: 初始化基础环境")
    
    console.print("🚀 启动CapsWriter GUI (Windows版)")
    
    # 加载热词
    print("Step 6.3: 加载热词系统")
    try:
        update_hot_all()
        observe_hot()
        print("  ✓ 热词系统加载完成")
    except Exception as e:
        print(f"  ⚠️ 热词系统加载失败: {e}")
    
    # 启动GUI
    print("Step 6.4: 创建GUI界面")
    try:
        gui = WindowsSiriGUI()
        console.print("🎨 GUI界面已启动")
        console.print("💡 使用说明:")
        console.print("   - 按住Ctrl键进行语音输入")
        console.print("   - 按住Ctrl+Shift进行热词训练")
        console.print("   - 拖拽球体移动位置")
        console.print("   - 右键打开菜单")
        print("  ✓ GUI界面创建成功")
    except Exception as e:
        print(f"  ❌ GUI界面创建失败: {e}")
        import traceback
        traceback.print_exc()
        return
    
    # 在后台线程处理异步任务
    print("Step 6.5: 启动后台服务")
    
    # 创建全局变量来存储后台服务状态
    backend_ready = threading.Event()
    
    def background_services():
        try:
            import asyncio
            print("  开始初始化后台服务...")
            
            # 创建新的事件循环
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
            # 初始化异步环境
            Cosmic.loop = loop
            Cosmic.queue_in = asyncio.Queue()
            Cosmic.queue_out = asyncio.Queue()
            print("  ✓ 异步环境初始化完成")
            
            async def async_services():
                # 连接服务器
                try:
                    import websockets
                    uri = f"ws://{Config.addr}:{Config.port}"
                    console.print(f"🔗 连接服务器: {uri}")
                    
                    # 使用更稳定的连接参数，并匹配服务端的subprotocol
                    Cosmic.websocket = await websockets.connect(
                        uri,
                        subprotocols=["binary"],
                        ping_interval=20,
                        ping_timeout=10,
                        close_timeout=10
                    )
                    
                    # 启动结果接收 - 修复版本
                    async def gui_recv_result():
                        """GUI专用的接收结果函数"""
                        try:
                            console.print('[green]连接成功\n')
                            while True:
                                # 接收消息
                                message = await Cosmic.websocket.recv()
                                message_data = json.loads(message)
                                text = message_data['text']
                                delay = message_data['time_complete'] - message_data['time_submit']

                                # 如果非最终结果，继续等待
                                if not message_data['is_final']:
                                    continue

                                # 热词替换
                                from util.client_hot_sub import hot_sub
                                text = hot_sub(text)

                                # 消除末尾标点
                                from util.client_strip_punc import strip_punc
                                text = strip_punc(text)

                                # 打字输出
                                from util.client_type_result import type_result
                                await type_result(text)

                                # 保存音频和日记
                                if Config.save_audio:
                                    from util.client_rename_audio import rename_audio
                                    from util.client_write_md import write_md
                                    
                                    file_audio = rename_audio(message_data['task_id'], text, message_data['time_start'])
                                    write_md(text, message_data['time_start'], file_audio)

                                # 控制台输出
                                console.print(f'    转录时延：{delay:.2f}s')
                                console.print(f'    识别结果：[green]{text}')

                        except websockets.exceptions.ConnectionClosed:
                            console.print("连接断开")
                        except Exception as e:
                            console.print(f"接收结果错误: {e}")
                    
                    recv_task = asyncio.create_task(gui_recv_result())
                    console.print("✅ 服务器连接成功")
                    print("  ✓ 服务器连接成功")
                    
                    # 标记后台服务就绪
                    backend_ready.set()
                    print("  ✓ 后台服务完全就绪")
                    
                    # 保持连接活跃
                    try:
                        await recv_task  # 等待接收任务完成
                    except websockets.exceptions.ConnectionClosed:
                        print("  WebSocket连接已关闭")
                    except Exception as e:
                        print(f"  WebSocket错误: {e}")
                    
                except Exception as e:
                    console.print(f"❌ 连接服务器失败: {e}", style="bright_red")
                    print(f"  ⚠️ 服务器连接失败: {e}")
                    # 即使连接失败也标记就绪，让GUI继续工作
                    backend_ready.set()
                
                # 打开音频流
                try:
                    Cosmic.stream = stream_open()
                    console.print("🎤 音频流已启动")
                    print("  ✓ 音频流启动成功")
                except Exception as e:
                    console.print(f"❌ 音频流启动失败: {e}", style="bright_red")
                    print(f"  ⚠️ 音频流启动失败: {e}")
                
                # 如果没有标记就绪，在这里标记
                if not backend_ready.is_set():
                    backend_ready.set()
                    print("  ✓ 后台服务完全就绪")
                
                # 保持运行
                try:
                    while True:
                        await asyncio.sleep(1)  # 降低CPU占用
                except asyncio.CancelledError:
                    print("  后台服务被取消")
                except Exception as e:
                    print(f"  后台服务错误: {e}")
            
            # 运行异步服务
            try:
                loop.run_until_complete(async_services())
            except KeyboardInterrupt:
                print("  后台服务被中断")
            finally:
                loop.close()
                print("  后台服务已关闭")
            
        except Exception as e:
            print(f"后台服务错误: {e}")
            backend_ready.set()  # 即使失败也要设置，避免GUI卡死
    
    # 启动后台服务线程
    service_thread = threading.Thread(target=background_services, daemon=True)
    service_thread.start()
    
    # 等待后台服务初始化完成（最多等待5秒）
    if backend_ready.wait(timeout=5):
        print("  ✓ 后台服务已启动")
    else:
        print("  ⚠️ 后台服务启动超时，继续运行GUI")
    
    # 启动按键监听线程
    print("Step 6.6: 启动按键监听")
    def key_monitor():
        ctrl_pressed = False
        ctrl_shift_pressed = False
        
        while True:
            try:
                # 检查Ctrl键
                if keyboard.is_pressed('ctrl') and not keyboard.is_pressed('shift'):
                    if not ctrl_pressed and not gui.is_recording:
                        ctrl_pressed = True
                        gui.root.after(0, gui.start_recording)
                else:
                    if ctrl_pressed and gui.is_recording and not gui.dragging:
                        ctrl_pressed = False
                        gui.root.after(0, gui.stop_recording)
                
                # 检查Ctrl+Shift组合键
                if keyboard.is_pressed('ctrl+shift'):
                    if not ctrl_shift_pressed:
                        ctrl_shift_pressed = True
                        gui.root.after(0, gui.hotword_trainer.start_training)
                else:
                    ctrl_shift_pressed = False
                
                time.sleep(0.05)
            except Exception as e:
                print(f"按键监听错误: {e}")
                time.sleep(0.1)
    
    # 启动按键监听线程
    key_thread = threading.Thread(target=key_monitor, daemon=True)
    key_thread.start()
    print("  ✓ 按键监听线程已启动")
    
    # 在主线程运行GUI
    print("Step 6.7: 启动GUI主循环")
    try:
        print("  GUI主线程启动")
        gui.run()
        print("  GUI主线程结束")
        
    except Exception as e:
        console.print(f"GUI错误: {e}", style="bright_red")
        print(f"  GUI主线程错误: {e}")
        import traceback
        traceback.print_exc()
    finally:
        print("Step 6.8: 清理资源")
        # 清理资源
        if hasattr(Cosmic, 'stream') and Cosmic.stream:
            try:
                Cosmic.stream.close()
                print("  ✓ 音频流已关闭")
            except:
                pass
        if hasattr(Cosmic, 'websocket') and Cosmic.websocket:
            try:
                import asyncio
                loop = asyncio.new_event_loop()
                loop.run_until_complete(Cosmic.websocket.close())
                print("  ✓ WebSocket连接已关闭")
            except:
                pass


if __name__ == "__main__":
    print("=== CapsWriter GUI 启动中 ===")
    print("Step 1: 开始导入模块...")
    
    try:
        # 检查依赖
        print("Step 2: 检查基础依赖包...")
        import tkinter as tk
        print("  ✓ tkinter")
        import numpy as np
        print("  ✓ numpy")
        import keyboard
        print("  ✓ keyboard")
        
        print("Step 3: 检查项目文件...")
        from config import ClientConfig as Config
        print("  ✓ config.py")
        from util.client_cosmic import console, Cosmic
        print("  ✓ client_cosmic")
        from util.client_stream import stream_open, stream_close
        print("  ✓ client_stream")
        from util.client_recv_result import recv_result
        print("  ✓ client_recv_result")
        from util.client_hot_update import update_hot_all, observe_hot
        print("  ✓ client_hot_update")
        from util.empty_working_set import empty_current_working_set
        print("  ✓ empty_working_set")
        
        print("Step 4: 所有导入完成，启动主程序...")
        
        # 尝试创建简单的测试窗口
        print("Step 5: 测试GUI环境...")
        root = tk.Tk()
        root.title("Test")
        root.geometry("100x100")
        print("  ✓ GUI窗口创建成功")
        root.destroy()
        
        print("Step 6: 启动完整GUI程序...")
        main_windows_gui()
        
    except ImportError as e:
        print(f"❌ 导入错误 (Step 2-3): {e}")
        print("请运行: pip install numpy keyboard websockets rich pillow sounddevice watchdog")
        input("按回车退出...")
    except tk.TclError as e:
        print(f"❌ GUI环境错误 (Step 5): {e}")
        print("可能的原因: 缺少图形界面支持或X11转发")
        input("按回车退出...")
    except KeyboardInterrupt:
        print("\n程序被用户中断")
    except Exception as e:
        print(f"❌ 程序错误: {e}")
        import traceback
        print("详细错误信息:")
        traceback.print_exc()
        input("按回车退出...")