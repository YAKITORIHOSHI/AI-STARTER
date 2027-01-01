"""Visual theme and dialogs for the AI Starter desktop app."""

from io import BytesIO
import os
import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageColor, ImageDraw, ImageFilter


BG = "#10141c"
RAIL = "#0c1017"
PANEL = "#171e29"
FIELD = "#121925"
BORDER = "#2c374a"
TEXT = "#edf2fb"
MUTED = "#a3b0c4"
ACCENT = "#a8c2ff"
FOCUS = "#8db1fd"
SELECTED = "#2a3e60"
BUBBLE = "#233551"
CODE_HEADER = "#202b3c"
ERROR = "#ffb7bd"
FONT = "Segoe UI" if os.name == "nt" else "Ubuntu Sans"
MONO = "Consolas" if os.name == "nt" else "Ubuntu Sans Mono"


def ellipsize(value, font, width):
    if font.measure(value) <= width:
        return value
    while value and font.measure(value + "…") > width:
        value = value[:-1]
    return value.rstrip() + "…"


class StarterTheme:
    def __init__(self, root):
        self.root = root
        self.images = []
        self.style = style = ttk.Style(root)
        style.theme_create("starter", parent="clam")
        style.theme_use("starter")
        style.configure(".", background=BG, foreground=TEXT, font=(FONT, 11))

        self.button("", PANEL, BORDER, "#232e40", TEXT)
        self.button("Send.", "#b4ccff", "#b7cbfb", "#ceddff", "#101a2b", shade="#81a6f5")
        self.button("Quiet.", FIELD, FIELD, "#253146", TEXT, padding=(11, 7))
        self.button("Inline.", CODE_HEADER, CODE_HEADER, "#364862", TEXT, padding=(7, 3))
        self.button("Nav.", RAIL, RAIL, PANEL, TEXT, anchor="w")
        self.button("Active.Nav.", "#1c2b42", "#364e71", "#253a58", ACCENT, anchor="w")
        self.button("Danger.", "#2a202b", "#503442", "#3d2936", ERROR)

        for name, radius, fill in (
            ("Card", 16, PANEL), ("Table", 16, PANEL), ("Composer", 18, PANEL),
            ("Inset", 12, FIELD), ("Bubble", 14, BUBBLE),
        ):
            edge = fill if name == "Bubble" else BORDER
            # Tk tiles the center of each image. Larger tiles keep resizing the panels fast.
            size = (radius * 2 + 96, radius * 2 + 96)
            image = self.plate(size, radius, fill, edge)
            options = (("focus", self.plate(size, radius, fill, FOCUS)),) if name in ("Composer", "Table") else ()
            style.element_create(f"Starter.{name}", "image", image, *options, border=radius + 1, padding=0,
                                 width=1, height=1, sticky="nsew")
            style.layout(f"{name}.TFrame", [(f"Starter.{name}", {"sticky": "nsew"})])
        style.configure("Rail.Card.TFrame", background=RAIL)
        style.configure("Inset.TFrame", background=PANEL)

        self.switch("Panel.", PANEL)
        self.configure_dropdowns()
        self.configure_table()
        self.configure_tracks()

    def model_highlight(self):
        image = Image.new("RGBA", (620, 156), PANEL)
        light = Image.new("RGBA", image.size)
        draw = ImageDraw.Draw(light)
        draw.ellipse((90, 27, 540, 137), fill="#487cd777")
        draw.line(((116, 103), (240, 103), (295, 49), (493, 49)), width=11, fill="#7babff88", joint="curve")
        image = Image.alpha_composite(image, light.filter(ImageFilter.GaussianBlur(24)))
        draw = ImageDraw.Draw(image)
        draw.line(((126, 102), (237, 102), (292, 47), (494, 47)), fill="#415d86", width=2, joint="curve")
        draw.line(((197, 118), (264, 118), (310, 73), (526, 73)), fill="#344b6c", width=2, joint="curve")
        for x, y in ((126, 102), (494, 47), (197, 118), (526, 73)):
            draw.ellipse((x - 4, y - 4, x + 4, y + 4), fill="#6688b9")
        return self.photo(image, (310, 78))

    def photo(self, image, size):
        buffer = BytesIO()
        image.resize(size, Image.Resampling.LANCZOS).save(buffer, format="PNG")
        photo = tk.PhotoImage(data=buffer.getvalue(), master=self.root)
        self.images.append(photo)
        return photo

    def plate(self, size, radius, fill, edge=None, shade=None):
        width, height = size
        image = Image.new("RGBA", (width * 3, height * 3), fill)
        box = (1, 1, width * 3 - 2, height * 3 - 2)
        if shade:
            top, bottom = ImageColor.getrgb(fill), ImageColor.getrgb(shade)
            draw = ImageDraw.Draw(image)
            for y in range(3 * height):
                color = tuple(int(a + (b - a) * y / (3 * height - 1)) for a, b in zip(top, bottom))
                draw.line((0, y, width * 3, y), fill=color)
        mask = Image.new("L", image.size)
        ImageDraw.Draw(mask).rounded_rectangle(box, radius=radius * 3, fill=255)
        image.putalpha(mask)
        if edge:
            ImageDraw.Draw(image).rounded_rectangle(box, radius=radius * 3, outline=edge, width=3)
        return self.photo(image, size)

    def button(self, prefix, fill, edge, hover, ink, shade=None, anchor="center", padding=(15, 10)):
        style = self.style
        name = prefix + "TButton"
        element = "Starter." + prefix + "button"
        small = prefix == "Inline."
        size, radius = ((28, 24), 8) if small else ((38, 38), 11)
        style.element_create(
            element, "image", self.plate(size, radius, fill, edge, shade),
            ("disabled", self.plate(size, radius, fill, edge) if prefix == "Active.Nav."
             else self.plate(size, radius, "#191f2a", "#272f3d")),
            ("pressed", self.plate(size, radius, edge, edge)),
            ("focus", self.plate(size, radius, fill, FOCUS, shade)),
            ("active", self.plate(size, radius, hover, edge)),
            border=radius + 1, padding=0, sticky="nsew",
        )
        style.layout(name, [(element, {"sticky": "nsew", "children": [
            ("Button.padding", {"sticky": "nsew", "children": [("Button.label", {"sticky": "nsew"})]}),
        ]})])
        style.configure(name, background=RAIL if "Nav" in prefix else PANEL,
                        foreground=ink, anchor=anchor, padding=padding, font=(FONT, 10 if small else 11, "bold"))
        style.map(name, foreground=[("disabled", MUTED if prefix == "Active.Nav." else "#7b899e")])

    def switch(self, prefix, background):
        size = (43, 26)

        def indicator(selected, disabled=False, focused=False):
            image = Image.new("RGBA", (129, 78))
            draw = ImageDraw.Draw(image)
            draw.rounded_rectangle((1, 4, 111, 70), radius=33,
                                   fill=("#4f72b2" if disabled else "#7fa6f5") if selected else FIELD,
                                   outline=FOCUS if focused else ("#738fbc" if selected else "#596985"), width=3)
            offset = 52 if selected else 6
            draw.ellipse((offset, 11, offset + 52, 63),
                         fill="#dce8ff" if selected else ("#69788e" if disabled else "#a4b3ca"))
            return self.photo(image, size)

        element = "Starter." + prefix + "switch"
        self.style.element_create(
            element, "image", indicator(False),
            ("disabled", "selected", indicator(True, disabled=True)),
            ("disabled", indicator(False, disabled=True)),
            ("focus", "selected", indicator(True, focused=True)),
            ("focus", indicator(False, focused=True)), ("selected", indicator(True)),
        )
        name = prefix + "TCheckbutton"
        self.style.layout(name, [("Checkbutton.padding", {"sticky": "nsew", "children": [
            (element, {"side": "left", "sticky": "w"}),
            ("Checkbutton.label", {"side": "left", "sticky": "w"}),
        ]})])
        self.style.configure(name, padding=(2, 3), background=background, foreground=TEXT, font=(FONT, 10))
        self.style.map(name, foreground=[("disabled", "#7b899e"), ("focus", ACCENT), ("active", ACCENT)])

    def configure_dropdowns(self):
        style = self.style
        size = (30, 31)
        style.element_create("Starter.field", "image", self.plate(size, 9, FIELD, BORDER),
                             ("focus", self.plate(size, 9, FIELD, FOCUS)), border=10, padding=0, sticky="nsew")
        image = Image.new("RGBA", (60, 48))
        ImageDraw.Draw(image).line([(14, 19), (30, 34), (46, 19)], fill=ACCENT, width=4, joint="curve")
        style.element_create("Starter.downarrow", "image", self.photo(image, (20, 16)))
        for role, content in (("Combobox", "textarea"), ("Menubutton", "label")):
            style.layout("T" + role, [("Starter.field", {"sticky": "nsew", "children": [
                (role + ".padding", {"sticky": "nsew", "children": [
                    ("Starter.downarrow", {"side": "right", "sticky": "e"}),
                    (role + "." + content, {"sticky": "nsew"}),
                ]}),
            ]})])
            style.configure("T" + role, padding=(11, 7), background=PANEL if role == "Combobox" else BG,
                            fieldbackground=FIELD,
                            foreground=TEXT, font=(FONT, 10))
            style.map("T" + role, fieldbackground=[("disabled", FIELD), ("readonly", FIELD)],
                      foreground=[("disabled", "#7b899e")])
        for key, value in {
            "background": FIELD, "foreground": TEXT, "selectBackground": SELECTED, "selectForeground": TEXT,
            "font": (FONT, 10), "relief": "flat", "borderWidth": 0,
        }.items():
            self.root.option_add("*TCombobox*Listbox." + key, value)

    def configure_table(self):
        style = self.style
        style.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=TEXT,
                        font=(FONT, 11), rowheight=50, borderwidth=0, relief="flat")
        style.layout("Treeview", [("Treeview.treearea", {"sticky": "nsew"})])
        style.layout("Treeview.Heading", [("Treeheading.padding", {"sticky": "nsew", "children": [
            ("Treeheading.text", {"sticky": "nsew"}),
        ]})])
        style.configure("Treeview.Heading", foreground=MUTED, font=(FONT, 10, "bold"), padding=(14, 8))
        style.map("Treeview", background=[("selected", SELECTED)], foreground=[("selected", TEXT)])
        style.configure("History.Treeview", background=RAIL, fieldbackground=RAIL, rowheight=27,
                        font=(FONT, 10), borderwidth=0, indent=10)

    def configure_tracks(self):
        style = self.style
        style.element_create("Vertical.Scrollbar.trough", "image", self.plate((8, 18), 4, FIELD), border=4)
        style.element_create("Vertical.Scrollbar.thumb", "image", self.plate((8, 22), 4, "#43526b"),
                             ("active", self.plate((8, 22), 4, "#637796")), border=4)
        style.layout("Vertical.TScrollbar", [("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [
            ("Vertical.Scrollbar.thumb", {"sticky": "nsew"}),
        ]})])
        style.element_create("Horizontal.Progressbar.trough", "image", self.plate((68, 8), 4, FIELD),
                             border=(4, 3), padding=0, width=1)
        style.element_create("Horizontal.Progressbar.pbar", "image", self.plate((18, 8), 4, FOCUS),
                             border=(4, 3), padding=0)
        style.configure("Horizontal.TProgressbar", background=PANEL)
        style.configure("Header.Horizontal.TProgressbar", background=BG)
        style.configure("Reading.Vertical.TScrollbar", background=BG)


def dialog_surface(parent, title):
    window = tk.Toplevel(parent, bg=BG)
    window.withdraw()
    window.title(title)
    window.transient(parent)
    window.resizable(False, False)
    card = ttk.Frame(window, style="Card.TFrame", padding=22)
    card.pack(fill="both", expand=True, padx=10, pady=10)
    tk.Label(card, text=title, bg=PANEL, fg=TEXT, font=(FONT, 17, "bold")).pack(anchor="w")
    return window, card


def present_dialog(window, parent):
    window.update_idletasks()
    x = parent.winfo_rootx() + (parent.winfo_width() - window.winfo_reqwidth()) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - window.winfo_reqheight()) // 2
    window.geometry(f"+{max(0, x)}+{max(0, y)}")
    window.deiconify()
    window.wait_visibility()
    window.grab_set()


def show_dialog(parent, title, message, action="Close", cancel=False, destructive=False):
    window, card = dialog_surface(parent, title)
    confirmed = False

    def accept():
        nonlocal confirmed
        confirmed = True
        window.destroy()

    tk.Label(card, text=message, bg=PANEL, fg=MUTED, font=(FONT, 11), justify="left",
             wraplength=410).pack(anchor="w", pady=(9, 21))
    buttons = tk.Frame(card, bg=PANEL)
    buttons.pack(fill="x")
    primary = ttk.Button(buttons, text=action, style="Danger.TButton" if destructive else "Send.TButton",
                         command=accept)
    primary.pack(side="right")
    close = ttk.Button(buttons, text="Cancel", command=window.destroy) if cancel else primary
    if cancel:
        close.pack(side="right", padx=(0, 8))
    window.bind("<Escape>", lambda _: window.destroy())
    window.bind("<Return>", lambda event: event.widget.invoke() if isinstance(event.widget, ttk.Button) else None)
    present_dialog(window, parent)
    close.focus_set()
    parent.wait_window(window)
    return confirmed
