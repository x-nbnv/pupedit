import click

from prompt_toolkit.application import Application
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import Layout, HSplit, Window, FloatContainer, Float
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.widgets import TextArea, Frame
from prompt_toolkit.styles import Style, merge_styles
from prompt_toolkit.styles.pygments import style_from_pygments_cls
from prompt_toolkit.lexers import PygmentsLexer
from prompt_toolkit.completion import Completer, Completion
from prompt_toolkit.filters import Condition, Filter, has_completions
from prompt_toolkit.layout.menus import MultiColumnCompletionsMenu
from prompt_toolkit.document import Document
from prompt_toolkit.clipboard.pyperclip import PyperclipClipboard
from prompt_toolkit.shortcuts import prompt
from prompt_toolkit.layout.controls import BufferControl
from prompt_toolkit.buffer import Buffer
from prompt_toolkit.widgets import Dialog, Button, Label

from pygments.lexers import get_lexer_for_filename
from pygments.lexers import TextLexer
from pygments.styles import get_style_by_name

import os
import asyncio

class AutocompleteFilter(Filter):
    """
    Return True if the cursor is NOT inside a string or a comment.
    """
    def __init__(self, textarea):
        self.textarea = textarea

    def __call__(self):
        doc = self.textarea.buffer.document
        pos = doc.cursor_position
        text_before_cursor = doc.text[:pos]

        # Count quotes
        in_string = (text_before_cursor.count("'") % 2 != 0) or \
                    (text_before_cursor.count('"') % 2 != 0)

        # Check if cursor is after a # on the same line
        line_before_cursor = doc.current_line_before_cursor
        comment_pos = line_before_cursor.find("#")
        in_comment = comment_pos != -1  # True if there's a # before cursor on this line

        # Only allow completion if not in string and not in comment
        return not in_string and not in_comment

class EverywhereNestedCompleter(Completer):
    """
    This some bs, but it works kinda...
    atleast its a merged completer
    thank the lord for prompt_toolkit
    """
    def __init__(self, nested):
        self.nested = nested

    def get_completions(self, document, complete_event):
        text_before_cursor = document.current_line_before_cursor

        # Regex: capture Python-style expressions including *, **, dots, and underscores
        # Matches things like: sys, sys.argv, *sys.argv, **kwargs
        m = re.search(r"(\*{0,2}[\w_][\w\d_]*(?:\.[\w_][\w\d_]*)*)$", text_before_cursor)
        if not m:
            return

        token = m.group(1)

        fake_doc = Document(text=token, cursor_position=len(token))

        for c in self.nested.get_completions(fake_doc, complete_event):
            # Replace only the last segment after the final dot
            last_part = token.split('.')[-1]
            yield Completion(
                c.text,
                start_position=-len(last_part)
            )



class DottedPathCompleter(Completer):
    """
    completes dotted things like:
      os.path.join
    so typing 'os.' will suggest 'path', typing 'os.path.' suggests 'join', etc.
    this made my A-level compsci brain hurt but its worth it (not worth the 1200 line paw file for python though!)
    """
    def __init__(self, entries):
        self.tree = {}
        for item in entries:
            node = self.tree
            for part in item.split('.'):
                node = node.setdefault(part, {})

    def get_completions(self, document, complete_event):
        # You might ALSO want to make this indentation-safe, but DO NOT use `self.nested` here!
        token = document.get_word_before_cursor(WORD=True)
        if not token:
            return

        parts = token.split(".")
        node = self.tree
        for part in parts[:-1]:
            node = node.get(part)
            if node is None:
                return
        last = parts[-1]
        for key in node.keys():
            if key.startswith(last):
                yield Completion(key, start_position=-len(last))


def load_paw_completer(path):
    base = os.path.splitext(path)[1].strip(".")
    script_dir = os.path.dirname(os.path.abspath(__file__))
    completions_dir = os.path.join(script_dir, "paws")
    
    
    candidates = [
        os.path.join(completions_dir, f"{base}.paw"),
    ]

    for p in candidates:
        if os.path.exists(p):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    raw_lines = [
                        line.strip() for line in f
                        if line.strip() and not line.lstrip().startswith("#")
                    ]
                if not raw_lines:
                    return None
                print(f"loaded {len(raw_lines)} completions from {p}")
                return DottedPathCompleter(raw_lines)
            except Exception as e:
                print(f"uhoh failed to load completer from {p}: {e}")

    # No file found
    print("no .paw file found for this language TwT\nare you sure its in the /completions folder?")
    return None


@click.command()
@click.option("--readonly", is_flag=True, help="Open in read-only mode")
@click.option("--syntax-theme", type=click.Choice(["lightbulb", "github-dark", "sas", "default", "zenburn", "coffee"]), default="default", help="Syntax highlighting theme")
@click.option("--theme", type=click.Choice(["dark", "light", "solarized"]), default="dark", help="Choose UI theme")
@click.option("--wrap", is_flag=True, help="Enable line wrapping")
@click.option("--linenumbers/--no-linenumbers", default=True, help="Toggle line numbers")
@click.option("--title", default=None, help="Custom title for the editor")
@click.option("--autosave-interval", type=int, default=0, help="Autosave interval in seconds (0 to disable)")
@click.argument("path")
def editor(path, readonly, syntax_theme, theme, wrap, linenumbers, title, autosave_interval):
    quit_prompt_active = {"active": False}
    clipboard = PyperclipClipboard()
    create_mode = False
    # UI theme styles
    theme_styles = {
        "dark": {
            "frame.border": "#888888",
            "status": "reverse",
            "status.key": "bold fg:#ffff00",
            "status.msg": "fg:#ffffff",
        },
        "light": {
            "frame.border": "#444444",
            "status": "bg:#eeeeee fg:#000000",
            "status.key": "bold fg:#0000ff",
            "status.msg": "fg:#333333",
        },
        "solarized": {
            "frame.border": "#586e75",
            "status": "bg:#002b36 fg:#839496",
            "status.key": "bold fg:#b58900",
            "status.msg": "fg:#93a1a1",
        }
    }

    # Load syntax highlighting style
    try:
        pygments_style = get_style_by_name(syntax_theme)
    except Exception:
        pygments_style = get_style_by_name("default")

    style = merge_styles([
        style_from_pygments_cls(pygments_style),
        Style.from_dict(theme_styles.get(theme, theme_styles["dark"]))
    ])

    # Load file content
    try:
        with open(path, "r", encoding="utf-8") as fh:
            text = fh.read()
    except FileNotFoundError:
        create_mode = True
        text = ""

    # Detect lexer
    try:
        lexer_instance = get_lexer_for_filename(path)
        pygments_lexer = PygmentsLexer(lexer_instance.__class__)
    except Exception:
        pygments_lexer = PygmentsLexer(TextLexer)
    completer = load_paw_completer(path)
    textarea = TextArea(
        text,
        scrollbar=True,
        line_numbers=linenumbers,
        wrap_lines=wrap,
        read_only=readonly,
        lexer=pygments_lexer,
        completer=completer,
        complete_while_typing=Condition(lambda: AutocompleteFilter(textarea)()),
    )

    kb = KeyBindings()
    saved_flag = {"saved": True}

    async def _clear_message_after(app, delay: float):
        await asyncio.sleep(delay)
        app.status_bar_text = app.default_status
        app.invalidate()

    def set_message(app, msg: str, transient: float = 0):
        if not app.is_running:
            return
        app.status_bar_text = msg
        app.invalidate()
        if transient > 0:
            app.create_background_task(_clear_message_after(app, transient))

    @kb.add("c-f")
    def _(event):
        app = event.app

        def accept_search(buf):
            search_text = buf.text
            if not search_text:
                set_message(app, "No search string provided", transient=2.0)
            else:
                doc = textarea.buffer.document
                index = doc.find(search_text)
                if index is not None:
                    textarea.buffer.cursor_position += index
                    set_message(app, f"Found '{search_text}'", transient=2.0)
                else:
                    set_message(app, f"'{search_text}' not found", transient=2.0)
            float_container.floats.remove(search_float)  # <-- remove from FloatContainer
            app.layout.focus(textarea)

        search_buffer = Buffer()
        search_textarea = TextArea(
            height=1,
            prompt="Find: ",
            multiline=False,
            wrap_lines=False,
            accept_handler=accept_search
        )
        search_textarea.buffer = search_buffer

        search_float = Float(
            content=Frame(search_textarea, title="Search"),
            xcursor=True,
            ycursor=True
        )

        float_container.floats.append(search_float)  # <-- append to FloatContainer
        app.layout.focus(search_textarea)

    @kb.add("c-s")
    def _(event):
        if readonly:
            set_message(event.app, "you're in read-only mode... save disabled", transient=3.0)
            return
        try:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(textarea.text)
            saved_flag["saved"] = True
            if create_mode == False:
                set_message(event.app, f"saved to: {path} ^w^", transient=2.0)
            else:
                set_message(event.app, f"file created (and saved) at: {path} ^w^", transient=2.0)
        except Exception as e:
            set_message(event.app, f"save failed! TwT {e}", transient=4.0)

    @kb.add("c-q")
    def _(event):
        app = event.app
        if not saved_flag["saved"] and not readonly:
            if create_mode == False:
                app.status_bar_text = "Save modified buffer before quitting? (y)es / (n)o / (c)ancel"
            else:
                app.status_bar_text = "Save modified buffer to new file before quitting? (y)es / (n)o / (c)ancel"
            app.invalidate()
            quit_prompt_active["active"] = True
        else:
            app.exit()

    @kb.add("c-g")
    def _(event):
        set_message(event.app, "Help: Ctrl-S Save  Ctrl-Q Quit  Ctrl-G Help Ctrl-C Copy Ctrl-V Paste Ctrl-F Find", transient=4.0)

    @kb.add("y", filter=Condition(lambda: quit_prompt_active["active"]))
    def _(event):
        app = event.app
        try:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(textarea.text)
            saved_flag["saved"] = True
            if create_mode == False:
                app.status_bar_text = f"saved to: {path} ^w^"
            else:
                app.status_bar_text = f"file created (and saved) at: {path} ^w^"
        except Exception as e:
            app.status_bar_text = f"save failed! TwT {e}"
        app.invalidate()
        app.exit()

    @kb.add("n", filter=Condition(lambda: quit_prompt_active["active"]))
    def _(event):
        event.app.exit()

    @kb.add("c", filter=Condition(lambda: quit_prompt_active["active"]))
    def _(event):
        app = event.app
        app.status_bar_text = app.default_status
        app.invalidate()
        quit_prompt_active["active"] = False

    def on_text_changed(buf):
        saved_flag["saved"] = False
        if app_ref:
            app_ref.status_bar_text = "modified file — remember to save!"
            app_ref.invalidate()

    textarea.buffer.on_text_changed += on_text_changed

    def make_footer_control():
        def get_text():
            keys = [("class:status.key", s) for s in [" ^S Save ", " ^Q Quit ", " ^G Help "]]
            sep = [("class:status", " 🐾 ")]
            msg = [("class:status.msg", app.status_bar_text)] if app.status_bar_text else []
            return keys + sep + msg
        return FormattedTextControl(get_text)


    footer_window = Window(content=make_footer_control(), height=1, style="class:status")
    frame_title = title if title else (f"{path} - CREATE MODE" if create_mode else path)
    frame = Frame(textarea, title=frame_title)
    completions_float = Float(
        content=MultiColumnCompletionsMenu(extra_filter=has_completions),
        xcursor=True,
        ycursor=True
        # position directly below cursor (prompt_toolkit will handle horizontal position)
    )
    float_container = FloatContainer(
        content=frame,
        floats=[completions_float],
    )
    container = HSplit([float_container, footer_window])
    layout = Layout(container)

    app = Application(layout=layout, key_bindings=kb, full_screen=True, style=style, clipboard=clipboard)
    global app_ref
    app_ref = app
    app.default_status = "puppy editor!"
    app.status_bar_text = app.default_status

    async def autosave_loop():
        while True:
            await asyncio.sleep(autosave_interval)
            if not saved_flag["saved"] and not readonly:
                try: 
                    with open(path, "w", encoding="utf-8") as fh:
                        fh.write(textarea.text)
                    saved_flag["saved"] = True
                    set_message(app, f"autosaved: {path} ^w^", transient=2.0)
                except Exception as e:
                    set_message(app, f"autosave failed! TwT {e}", transient=4.0)

    if autosave_interval > 0 and not readonly:
        app.create_background_task(autosave_loop())

    app.run()

if __name__ == "__main__":
    app_ref = None
    editor()
