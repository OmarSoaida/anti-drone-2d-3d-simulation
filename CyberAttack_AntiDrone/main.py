import sys
import tkinter as tk
from tkinter import messagebox
import traceback

from dashboard.modern_app import ModernAntiDroneApp


def main():
    try:
        root = tk.Tk()
        root.withdraw()

        app = ModernAntiDroneApp(root)

        root.update_idletasks()
        width = root.winfo_reqwidth()
        height = root.winfo_reqheight()
        screen_width = root.winfo_screenwidth()
        screen_height = root.winfo_screenheight()
        x = max(0, (screen_width - width) // 2)
        y = max(0, (screen_height - height) // 2)
        root.geometry(f"+{x}+{y}")

        root.deiconify()
        root.mainloop()
        return app
    except Exception:
        error = traceback.format_exc()  
        print(error, file=sys.stderr)

        try:
            error_root = tk.Tk()
            error_root.withdraw()
            messagebox.showerror("Aeroscope Startup Error", error)
            error_root.destroy()
        except Exception:
            pass
        return None


if __name__ == "__main__":
    main()
