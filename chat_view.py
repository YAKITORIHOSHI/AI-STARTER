"""Tk transcript, Markdown rendering, and message composer."""

from dataclasses import dataclass
import time
import tkinter as tk
from tkinter import font as tkfont, ttk

from markdown_it import MarkdownIt
from markdown_it.tree import SyntaxTreeNode

from starter_ui import ACCENT, BG, BUBBLE, CODE_HEADER, ERROR, FIELD, FONT, MONO, MUTED, PANEL, SELECTED, TEXT, ellipsize


AUTO_SKILL = "Auto-select skill"
NO_SKILL = "No skill"
NO_AGENT = "No agent"
MARKDOWN = MarkdownIt("commonmark", {"html": False}).enable(["table", "strikethrough"])
COLUMN_WIDTH = 760
COMPOSER_PADDING = (12, 10)
RENDER_INTERVAL = 0.15


@dataclass(frozen=True)
class CodeBlock:
    text: str
    language: str


def markdown_spans(nodes, tags=(), depth=0):
    for node in nodes:
        kind = node.type
        if kind in ("inline", "list_item"):
            yield from markdown_spans(node.children, tags, depth)
        elif kind == "paragraph":
            yield from markdown_spans(node.children, tags, depth)
            yield ("\n" if node.hidden else "\n\n"), tags
        elif kind == "heading":
            size = "md_title" if node.tag in ("h1", "h2") else "md_heading"
            yield from markdown_spans(node.children, (*tags, size), depth)
            yield "\n\n", tags
        elif kind in ("fence", "code_block"):
            language = node.info.split(maxsplit=1)[0][:24] if node.info.strip() else "Code"
            yield CodeBlock(node.content, language), (*tags, "md_code")
            yield "\n", tags
        elif kind in ("bullet_list", "ordered_list"):
            start = int(node.attrs.get("start", 1))
            for number, item in enumerate(node.children, start):
                marker = f"{number}." if kind == "ordered_list" else "•"
                yield f"{'    ' * depth}{marker} ", tags
                yield from markdown_spans(item.children, tags, depth + 1)
            if depth == 0:
                yield "\n", tags
        elif kind == "table":
            rows = [
                ["".join(text for text, _ in markdown_spans(cell.children)) for cell in row.children]
                for section in node.children for row in section.children
            ]
            widths = [max(map(len, column)) for column in zip(*rows)]
            for number, row in enumerate(rows):
                cells = (cell.ljust(width) for cell, width in zip(row, widths))
                yield "  │  ".join(cells).rstrip() + "\n", (*tags, "md_table")
                if number == 0:
                    yield "──┼──".join("─" * width for width in widths) + "\n", (*tags, "md_table")
            yield "\n", tags
        elif kind in ("blockquote", "strong", "em", "s"):
            yield from markdown_spans(node.children, (*tags, f"md_{kind}"), depth)
        elif kind == "link":
            yield from markdown_spans(node.children, (*tags, "md_link"), depth)
            url = node.attrs["href"]
            if not (len(node.children) == 1 and node.children[0].content == url):
                yield f" ({url})", (*tags, "notice")
        elif kind == "code_inline":
            yield node.content, (*tags, "md_inline_code")
        elif kind in ("softbreak", "hardbreak"):
            yield "\n", tags
        elif kind == "hr":
            yield "────────────────────\n\n", (*tags, "notice")
        else:
            yield node.content, tags


class ChatView:
    def __init__(self, parent, title, status, thinking, *, send, stop, attach, remove_attachment,
                 clear_queue, continue_reply):
        self.parent = parent
        self.remove_attachment = remove_attachment
        self.continue_reply = continue_reply
        self.continue_button = None
        self.full_rows = set()
        self.bubble_labels = set()
        self.resize_draft_job = None
        self.small_font = tkfont.Font(root=parent, font=(FONT, 10, "bold"))

        self.column = tk.Frame(parent, bg=BG)
        self.column.place(relx=0.5, relheight=1, anchor="n", width=COLUMN_WIDTH)
        self.column.columnconfigure(0, weight=1)
        self.column.rowconfigure(1, weight=1)
        parent.bind("<Configure>", self.resize_column, add="+")

        header = tk.Frame(self.column, bg=BG)
        header.grid(row=0, column=0, sticky="ew", pady=(18, 10))
        activity = tk.Frame(header, bg=BG)
        activity.pack(side="right", padx=(10, 0))
        self.activity_bar = ttk.Progressbar(activity, length=42, mode="indeterminate",
                                            style="Header.Horizontal.TProgressbar")
        tk.Label(activity, textvariable=status, bg=BG, fg=MUTED, font=(FONT, 10)).pack(side="right")
        tk.Label(header, textvariable=title, bg=BG, fg=TEXT, anchor="w", width=1,
                 font=(FONT, 14, "bold")).pack(side="left", fill="x", expand=True)

        self.build_transcript(thinking)
        self.build_composer(thinking, send, stop, attach, clear_queue)
        self.begin_reply()

    def resize_column(self, event):
        self.column.place_configure(width=min(COLUMN_WIDTH, max(1, event.width - 44)))

    def build_transcript(self, thinking):
        body = tk.Frame(self.column, bg=BG)
        body.grid(row=1, column=0, sticky="nsew")
        body.rowconfigure(0, weight=1)
        body.columnconfigure(0, weight=1)
        body.columnconfigure(1, minsize=13)
        scrollbar = ttk.Scrollbar(body, orient="vertical", style="Reading.Vertical.TScrollbar")
        scrollbar.grid(row=0, column=1, sticky="ns", padx=(5, 0))

        def scroll(first, last):
            scrollbar.set(first, last)
            if float(first) == 0 and float(last) == 1:
                scrollbar.grid_remove()
            elif not scrollbar.winfo_manager():
                scrollbar.grid()

        self.transcript = tk.Text(
            body, wrap="word", bg=BG, fg=TEXT, font=(FONT, 12), padx=3, pady=5, borderwidth=0,
            highlightthickness=1, highlightbackground=BG, highlightcolor=ACCENT, state="disabled", takefocus=True,
            yscrollcommand=scroll, selectbackground=SELECTED, selectforeground=TEXT, spacing2=3,
        )
        self.transcript.grid(row=0, column=0, sticky="nsew")
        scrollbar.configure(command=self.transcript.yview)
        self.transcript.bind("<Configure>", self.resize_messages)
        self.transcript.bind("<<Copy>>", self.copy_selection)
        self.transcript.tag_configure("user_row", justify="right", spacing1=6, spacing3=9, rmargin=2)
        self.transcript.tag_configure("heading", foreground=MUTED, font=(FONT, 10, "bold"), spacing1=6, spacing3=4)
        self.transcript.tag_configure("welcome", foreground=TEXT, font=(FONT, 21, "bold"), spacing1=14, spacing3=7)
        self.transcript.tag_configure("approach_heading", foreground=MUTED, font=(FONT, 10, "bold"), spacing3=3)
        self.transcript.tag_configure("approach", foreground=MUTED, lmargin1=12, lmargin2=12, rmargin=12)
        self.transcript.tag_configure("notice", foreground=MUTED)
        self.transcript.tag_configure("error", foreground=ERROR)
        self.transcript.tag_configure("md_title", font=(FONT, 17, "bold"))
        self.transcript.tag_configure("md_heading", font=(FONT, 14, "bold"))
        self.transcript.tag_configure("md_strong", font=(FONT, 12, "bold"))
        self.transcript.tag_configure("md_em", font=(FONT, 12, "italic"))
        self.transcript.tag_configure("md_s", overstrike=True)
        self.transcript.tag_configure("md_link", foreground=ACCENT, underline=True)
        self.transcript.tag_configure("md_blockquote", foreground=MUTED, lmargin1=18, lmargin2=18)
        mono = (MONO, 11)
        self.transcript.tag_configure("md_inline_code", font=mono, background=FIELD, foreground=ACCENT)
        self.transcript.tag_configure("md_code", font=mono, background=FIELD, foreground="#d7e5ff",
                                      lmargin1=12, lmargin2=12, rmargin=10, spacing2=2)
        self.transcript.tag_configure("md_table", font=mono, lmargin1=12, lmargin2=12)
        self.transcript.tag_raise("sel")

        def show_thinking(*_):
            for tag in ("approach_heading", "approach"):
                self.transcript.tag_configure(tag, elide=not thinking.get())

        show_thinking()
        trace = thinking.trace_add("write", show_thinking)
        self.transcript.bind("<Destroy>", lambda _: thinking.trace_remove("write", trace))

    def build_composer(self, thinking, send, stop, attach, clear_queue):
        self.composer = ttk.Frame(self.column, style="Composer.TFrame", padding=COMPOSER_PADDING)
        self.composer.grid(row=2, column=0, sticky="ew", pady=(9, 17))
        self.composer.columnconfigure(0, weight=1)
        self.attachment_row = tk.Frame(self.composer, bg=PANEL)
        self.attachment_row.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 5))
        self.attachment_row.grid_remove()
        self.attachment_row.bind("<Configure>", self.place_chips)

        self.entry = tk.Text(
            self.composer, height=1, width=1, wrap="word", undo=True, bg=PANEL, fg=TEXT, insertbackground=TEXT,
            selectbackground=SELECTED, font=(FONT, 12), padx=3, pady=4, borderwidth=0, highlightthickness=0,
        )
        self.entry.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        self.entry_hint = tk.Label(self.entry, text="Message…  (Shift+Enter for a new line)", bg=PANEL, fg=MUTED,
                                   font=(FONT, 11), borderwidth=0, padx=0, pady=0)
        self.entry_hint.bind("<Button-1>", lambda _: self.entry.focus_set())
        self.entry.bind("<<Modified>>", self.update_draft)
        self.entry.bind("<Configure>", self.update_draft)
        self.entry.bind("<FocusIn>", lambda _: self.composer.state(["focus"]))
        self.entry.bind("<FocusOut>", lambda _: self.composer.state(["!focus"]))
        self.entry.bind("<Return>", send)
        self.entry.bind("<KP_Enter>", send)
        self.entry.bind("<Shift-Return>", self.newline)
        self.entry.bind("<Shift-KP_Enter>", self.newline)

        self.tools = tk.Frame(self.composer, bg=PANEL)
        self.tools.grid(row=2, column=0, sticky="w")
        self.attach_button = ttk.Button(self.tools, text="+ Attach", command=attach, style="Quiet.TButton")
        self.attach_button.pack(side="left", padx=(0, 6))
        self.skill_picker = ttk.Combobox(self.tools, width=13, height=14, font=(FONT, 10), state="disabled")
        self.skill_picker.set("Skill")
        self.skill_picker.pack(side="left", padx=(0, 6))
        self.agent_picker = ttk.Combobox(self.tools, width=9, height=14, font=(FONT, 10), state="disabled")
        self.agent_picker.set("Agent")
        self.agent_picker.pack(side="left", padx=(0, 8))
        ttk.Checkbutton(self.tools, text="Thinking", variable=thinking,
                        style="Panel.TCheckbutton").pack(side="left")
        self.send_actions = tk.Frame(self.composer, bg=PANEL)
        self.send_actions.grid(row=2, column=1, sticky="e")
        self.stop_button = ttk.Button(self.send_actions, text="Stop", command=stop, style="Danger.TButton")
        self.send_button = ttk.Button(self.send_actions, text="Send", command=send, style="Send.TButton", width=7)
        self.send_button.pack(side="right")
        self.composer.bind("<Configure>", self.fit_tools)
        self.send_actions.bind("<Configure>", self.fit_tools)

        self.queue_row = tk.Frame(self.composer, bg=PANEL)
        self.queue_row.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(5, 0))
        self.queue_counter = tk.Label(self.queue_row, bg=PANEL, fg=MUTED, font=(FONT, 10))
        self.queue_counter.pack(side="left")
        ttk.Button(self.queue_row, text="Clear queue", command=clear_queue, style="Inline.TButton").pack(side="right")
        self.queue_row.grid_remove()
        self.update_draft()

    def fit_tools(self, _event):
        required = self.tools.winfo_reqwidth() + self.send_actions.winfo_reqwidth() + 2 * COMPOSER_PADDING[0] + 8
        row = 3 if self.composer.winfo_width() < required else 2
        if int(self.send_actions.grid_info()["row"]) != row:
            self.send_actions.grid_configure(row=row)
            self.tools.grid_configure(columnspan=2 if row == 3 else 1)

    def newline(self, _event):
        self.entry.insert("insert", "\n")
        return "break"

    def update_draft(self, _event=None):
        if self.entry.edit_modified():
            self.entry.edit_modified(False)
        if self.resize_draft_job is None:
            self.resize_draft_job = self.entry.after_idle(self.resize_draft)

    def resize_draft(self):
        self.resize_draft_job = None
        if self.entry.get("1.0", "end-1c"):
            self.entry_hint.place_forget()
        else:
            self.entry_hint.place(x=3, y=4, bordermode="outside")
        lines, = self.entry.count("1.0", "end", "displaylines") or (1,)
        height = min(8, max(1, lines))
        if self.entry.cget("height") != height:
            self.entry.configure(height=height)
            self.entry.see("insert")

    def clear_draft(self):
        state = self.entry.cget("state")
        self.entry.configure(state="normal")
        self.entry.delete("1.0", "end")
        self.entry.edit_reset()
        self.entry.configure(state=state)
        self.update_draft()

    def set_attachments(self, files):
        for chip in self.attachment_row.winfo_children():
            chip.destroy()
        for path in files:
            name = ellipsize(path.name, self.small_font, 162)
            ttk.Button(self.attachment_row, text=f"{name}  ×", style="Inline.TButton",
                       command=lambda path=path: self.remove_attachment(path))
        if files:
            self.attachment_row.grid()
            self.place_chips()
        else:
            self.attachment_row.grid_remove()

    def place_chips(self, _event=None):
        available = max(1, self.attachment_row.winfo_width())
        x = y = line_height = 0
        for chip in self.attachment_row.winfo_children():
            width, height = chip.winfo_reqwidth() + 6, chip.winfo_reqheight() + 3
            if x and x + width > available:
                x, y, line_height = 0, y + line_height, 0
            chip.place(x=x, y=y)
            x += width
            line_height = max(line_height, height)
        self.attachment_row.configure(height=max(1, y + line_height))

    def set_queue(self, count, preview=""):
        if count:
            self.queue_counter.configure(text=f"{count} queued  ·  {preview}")
            self.queue_row.grid()
        else:
            self.queue_row.grid_remove()

    def set_workspace_options(self, skills, agents, selected_skill="", selected_agent="", workspace=False):
        for field, choices, selected, default, label in (
            (self.skill_picker, (AUTO_SKILL, NO_SKILL, *skills) if skills else (), selected_skill, AUTO_SKILL, "Skill"),
            (self.agent_picker, (NO_AGENT, *agents) if agents else (), selected_agent, NO_AGENT, "Agent"),
        ):
            field.configure(values=choices, state="readonly" if choices and self.entry.cget("state") == "normal" else "disabled")
            field.set((selected if selected in choices else default) if choices else (f"No {label.lower()}" if workspace else label))

    def set_available(self, available):
        self.entry.configure(state="normal" if available else "disabled")
        for field in (self.skill_picker, self.agent_picker):
            field.configure(state="readonly" if available and field.cget("values") else "disabled")
        for button in (self.attach_button, self.send_button, *self.attachment_row.winfo_children()):
            button.state(["!disabled"] if available else ["disabled"])
        if self.continue_button is not None:
            self.continue_button.state(["!disabled"] if available else ["disabled"])

    def set_generating(self, generating):
        if generating:
            self.stop_button.state(["!disabled"])
            self.stop_button.pack(side="left", padx=(0, 6))
            self.activity_bar.pack(side="right", padx=(0, 10))
            self.activity_bar.start(22)
        else:
            self.stop_button.pack_forget()
            self.activity_bar.stop()
            self.activity_bar.pack_forget()

    def resize_messages(self, _event):
        for row in self.full_rows:
            row.configure(width=self.row_width())
        for label in self.bubble_labels:
            label.configure(wraplength=self.bubble_width())

    def row_width(self):
        return max(1, self.transcript.winfo_width() - 10)

    def bubble_width(self):
        return max(80, int(self.transcript.winfo_width() * 0.70) - 28)

    def copy(self, value):
        self.transcript.clipboard_clear()
        self.transcript.clipboard_append(value)

    def copy_selection(self, _event):
        if self.transcript.tag_ranges("sel"):
            self.copy(self.transcript.get("sel.first", "sel.last"))
        return "break"

    def copy_row(self, index, label, value, *, code=False):
        bg = CODE_HEADER if code else BG
        frame = tk.Frame(self.transcript, bg=bg, width=self.row_width())
        self.full_rows.add(frame)
        frame.bind("<Destroy>", lambda _: self.full_rows.discard(frame))
        caption = tk.Label(frame, text=label, bg=bg, fg=MUTED, anchor="w", font=(FONT, 10, "bold"), width=1)

        def copy():
            self.copy(value())
            button.configure(text="Copied")

        button = ttk.Button(frame, text="Copy", command=copy, style="Inline.TButton", width=6)
        button.bind("<Leave>", lambda _: button.configure(text="Copy"))
        button.bind("<FocusOut>", lambda _: button.configure(text="Copy"))
        button.pack(side="right", padx=(6, 5 if code else 0), pady=(2, 2))
        caption.pack(side="left", fill="x", expand=True, padx=(10 if code else 0, 0))
        frame.configure(height=max(self.small_font.metrics("linespace") + 8, button.winfo_reqheight() + 4))
        frame.pack_propagate(False)
        self.transcript.window_create(index, window=frame)
        self.transcript.insert(index, "\n")

    def write(self, *parts):
        follow = self.transcript.yview()[1] >= 0.99
        self.transcript.configure(state="normal")
        for text, tag in parts:
            self.transcript.insert("end", text, (tag,) if tag else ())
        self.transcript.configure(state="disabled")
        if follow:
            self.transcript.see("end")

    def write_user(self, message):
        bubble = ttk.Frame(self.transcript, style="Bubble.TFrame", padding=(13, 9))
        wraplength = self.bubble_width()
        lines = []
        if message.get("skill"):
            lines.append(f'Skill · {message["skill"]}')
        if message.get("agent"):
            lines.append(f'Agent · {message["agent"]}')
        if message.get("files"):
            lines.append("Files · " + ", ".join(message["files"]))
        for value, font, color in ((message["content"], (FONT, 12), TEXT), ("\n".join(lines), (FONT, 9), MUTED)):
            if not value:
                continue
            label = tk.Label(bubble, text=value, bg=BUBBLE, fg=color, font=font, anchor="w", justify="left",
                             wraplength=wraplength, padx=0, pady=0, borderwidth=0)
            self.bubble_labels.add(label)
            label.bind("<Destroy>", lambda _, label=label: self.bubble_labels.discard(label))
            label.pack(anchor="w")
        self.transcript.configure(state="normal")
        start = self.transcript.index("end-1c")
        self.transcript.window_create("end-1c", window=bubble, align="top")
        self.transcript.insert("end", "\n", ("user_row",))
        self.transcript.tag_add("user_row", start, f"{start} lineend")
        self.transcript.configure(state="disabled")
        self.transcript.see("end")

    def write_sources(self, reply):
        if reply.get("sources"):
            sources = [(f"[{index}] {title}\n{url}\n", "notice")
                       for index, (title, url) in enumerate(reply["sources"], 1)]
            label = "Earlier web sources\n" if reply.get("reused_sources") else "Web sources\n"
            self.write((label, "heading"), *sources, ("\n", ""))

    def clear_transcript(self):
        self.continue_button = None
        self.transcript.configure(state="normal")
        self.transcript.delete("1.0", "end")
        self.transcript.configure(state="disabled")
        self.begin_reply()

    def begin_reply(self):
        if self.continue_button is not None:
            index = str(self.continue_button)
            self.transcript.configure(state="normal")
            self.transcript.delete(index)
            self.transcript.configure(state="disabled")
            self.continue_button = None
        self.transcript.mark_unset("reply-start", "reply-end")
        self.shown_approach = self.shown_answer = ""
        self.next_draw = 0

    def show_reply(self, reply, *, final=False):
        now = time.monotonic()
        if not final and now < self.next_draw:
            return
        self.next_draw = now + RENDER_INTERVAL
        approach, answer = reply.get("approach", ""), reply["content"]
        if approach != self.shown_approach:
            if not self.shown_approach:
                self.write(("Approach\n", "approach_heading"))
            self.write((approach[len(self.shown_approach):], "approach"))
            self.shown_approach = approach
        if answer == self.shown_answer:
            return
        if not self.shown_answer:
            if self.shown_approach:
                self.write(("\n\n", "approach"))
            self.transcript.configure(state="normal")
            self.copy_row("end-1c", reply.get("model", "Assistant"), lambda: reply["content"])
            for mark in ("reply-start", "reply-end"):
                self.transcript.mark_set(mark, "end-1c")
                self.transcript.mark_gravity(mark, "left")
            self.transcript.configure(state="disabled")
        self.render_reply(answer)
        self.shown_answer = answer

    def render_reply(self, answer):
        tree = SyntaxTreeNode(MARKDOWN.parse(answer))
        spans = list(markdown_spans(tree.children))
        while spans and isinstance(spans[-1][0], str) and not spans[-1][0].strip():
            spans.pop()
        if spans and isinstance(spans[-1][0], str):
            last, tags = spans[-1]
            spans[-1] = last.rstrip("\n"), tags
        follow = self.transcript.yview()[1] >= 0.99
        self.transcript.configure(state="normal")
        self.transcript.delete("reply-start", "reply-end")
        self.transcript.mark_gravity("reply-end", "right")
        for value, tags in spans:
            if isinstance(value, CodeBlock):
                self.copy_row("reply-end", value.language, lambda value=value: value.text, code=True)
                self.transcript.insert("reply-end", value.text, tags)
            else:
                self.transcript.insert("reply-end", value, tags)
        self.transcript.mark_gravity("reply-end", "left")
        self.transcript.configure(state="disabled")
        if follow:
            self.transcript.see("end")

    def finish_reply(self, reply, can_continue=False):
        status = reply.get("status")
        if status == "error":
            self.write(("\n" + reply.get("error", "The reply failed."), "error"))
        elif status == "stopped":
            self.write(("\nStopped", "notice"))
        elif status == "queued":
            self.write(("Queued when this chat closed.", "notice"))
        elif status == "pending":
            self.write(("The app closed before this reply finished.", "notice"))
        elif status == "length":
            self.write(("\n\nReply reached the context limit. ", "notice"))
            if can_continue:
                self.continue_button = ttk.Button(self.transcript, text="Continue", command=self.continue_reply,
                                                  style="Inline.TButton")
                self.transcript.configure(state="normal")
                self.transcript.window_create("end-1c", window=self.continue_button, padx=5)
                self.transcript.configure(state="disabled")
        elif not reply["content"]:
            self.write(("\nThe model ended before giving an answer.", "notice"))
        self.write(("\n\n", ""))
