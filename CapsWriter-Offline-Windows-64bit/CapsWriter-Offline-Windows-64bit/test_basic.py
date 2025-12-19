#!/usr/bin/env python3
# -*- coding: utf-8 -*-

print("Basic test started...")

try:
    import sys
    print(f"Python version: {sys.version}")
    
    import os
    print(f"Current directory: {os.getcwd()}")
    
    import tkinter as tk
    print("tkinter imported successfully")
    
    # Test basic tkinter
    root = tk.Tk()
    root.title("Basic Test")
    root.geometry("200x100")
    
    label = tk.Label(root, text="GUI Test OK")
    label.pack()
    
    print("GUI test window created")
    
    # Show for 3 seconds then close
    root.after(3000, root.quit)
    root.mainloop()
    
    print("GUI test completed successfully")
    
except Exception as e:
    print(f"Error occurred: {e}")
    import traceback
    traceback.print_exc()

print("Test finished")
input("Press Enter to exit...")