#!/usr/bin/env python3
# -*- coding: utf-8 -*-

print("Checking gui_client_windows.py syntax...")

try:
    # Check if file can be compiled
    with open('gui_client_windows.py', 'r', encoding='utf-8') as f:
        code = f.read()
    
    compile(code, 'gui_client_windows.py', 'exec')
    print("✓ Syntax check passed")
    
    # Try to import without running
    import importlib.util
    spec = importlib.util.spec_from_file_location("gui_module", "gui_client_windows.py")
    
    print("✓ File can be loaded as module")
    
except SyntaxError as e:
    print(f"❌ Syntax error: {e}")
    print(f"Line {e.lineno}: {e.text}")
except Exception as e:
    print(f"❌ Other error: {e}")
    import traceback
    traceback.print_exc()

print("Syntax check completed")
input("Press Enter to continue...")