import tkinter as tk
from tkinter import ttk, filedialog
from PIL import Image, ImageTk
import os

class GifPlayer:
    def __init__(self, root):
        self.root = root
        self.root.title("GIF 播放器")
        
        # 初始化变量
        self.frames = []
        self.current_frame = 0
        self.is_playing = False
        self.total_frames = 0
        
        # 创建界面元素
        self.create_widgets()
        
    def create_widgets(self):
        # 创建主框架
        self.main_frame = ttk.Frame(self.root, padding="10")
        self.main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # 创建图像显示标签
        self.image_label = ttk.Label(self.main_frame)
        self.image_label.grid(row=0, column=0, columnspan=3, pady=5)
        
        # 创建进度条
        self.progress_var = tk.DoubleVar()
        self.progress_bar = ttk.Scale(
            self.main_frame,
            from_=0,
            to=100,
            orient=tk.HORIZONTAL,
            variable=self.progress_var,
            command=self.on_slider_change
        )
        self.progress_bar.grid(row=1, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=5)
        
        # 创建按钮
        self.load_button = ttk.Button(self.main_frame, text="打开GIF", command=self.load_gif)
        self.load_button.grid(row=2, column=0, pady=5)
        
        self.play_button = ttk.Button(self.main_frame, text="播放", command=self.toggle_play)
        self.play_button.grid(row=2, column=1, pady=5)
        
        self.frame_label = ttk.Label(self.main_frame, text="帧: 0/0")
        self.frame_label.grid(row=2, column=2, pady=5)
        
    def load_gif(self):
        file_path = filedialog.askopenfilename(
            filetypes=[("GIF files", "*.gif"), ("All files", "*.*")]
        )
        if file_path:
            # 清除现有帧
            self.frames.clear()
            self.current_frame = 0
            
            # 加载GIF文件
            gif = Image.open(file_path)
            self.total_frames = 0
            
            try:
                while True:
                    # 复制当前帧
                    frame = gif.copy()
                    # 转换为PhotoImage
                    photo = ImageTk.PhotoImage(frame)
                    self.frames.append(photo)
                    self.total_frames += 1
                    # 移动到下一帧
                    gif.seek(gif.tell() + 1)
            except EOFError:
                pass
            
            # 更新进度条范围
            self.progress_bar.configure(to=self.total_frames - 1)
            self.update_display()
            
    def update_display(self):
        if self.frames:
            self.image_label.configure(image=self.frames[self.current_frame])
            self.progress_var.set(self.current_frame)
            self.frame_label.configure(text=f"帧: {self.current_frame + 1}/{self.total_frames}")
            
    def on_slider_change(self, value):
        if self.frames:
            self.current_frame = int(float(value))
            self.update_display()
            
    def toggle_play(self):
        if self.frames:
            self.is_playing = not self.is_playing
            self.play_button.configure(text="暂停" if self.is_playing else "播放")
            if self.is_playing:
                self.play_animation()
                
    def play_animation(self):
        if self.is_playing and self.frames:
            self.current_frame = (self.current_frame + 1) % self.total_frames
            self.update_display()
            self.root.after(100, self.play_animation)  # 每100毫秒更新一次

if __name__ == "__main__":
    root = tk.Tk()
    app = GifPlayer(root)
    root.mainloop()
