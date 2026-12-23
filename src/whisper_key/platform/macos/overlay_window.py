# overlay_window.py
# Tkinter version of the status window, with the same methods as the Windows one.
# Tk cannot do soft transparency everywhere, so the picture sits on a dark plate.
# Untested: nobody has tried Mindwire on a Mac yet.


class OverlayWindow:
    def __init__(self):
        import tkinter
        self._root = tkinter.Tk()
        self._root.withdraw()
        self._root.overrideredirect(True)
        self._root.attributes('-topmost', True)
        self._label = tkinter.Label(self._root, bd=0, bg='#080a09')
        self._label.pack()
        self._visible = False

    def active_screen(self) -> tuple:
        return (0, 25, self._root.winfo_screenwidth(), self._root.winfo_screenheight() - 80), 1.0

    def present(self, image, x: int, y: int, opacity: float = 1.0):
        from PIL import Image, ImageTk
        plate = Image.new('RGBA', image.size, '#080a09')
        plate.alpha_composite(image)
        self._picture = ImageTk.PhotoImage(plate.convert('RGB'), master=self._root)
        self._label.configure(image=self._picture)
        self._root.geometry(f'+{x}+{y}')
        self._root.attributes('-alpha', opacity)
        if not self._visible:
            self._root.deiconify()
            self._visible = True

    def hide(self):
        if self._visible:
            self._root.withdraw()
            self._visible = False

    def handle_messages(self):
        self._root.update()

    def close(self):
        self._root.destroy()
