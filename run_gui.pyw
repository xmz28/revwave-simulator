import traceback
from tkinter import messagebox

try:
    from main import main

    main()
except Exception:
    messagebox.showerror("Engine Sound Lab 启动失败", traceback.format_exc())

