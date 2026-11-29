"""The Mods window's own widgets: a pause-menu look in forest green, gold and parchment (drawn, no picture files).

Import this only after tkinter was found (OoT Mods.pyw checks first). Every widget that stands for a switch gives
ttk's state(['disabled' | '!disabled']) and instate(), so the window greys it as it greys a ttk widget. Sizes are
logical pixels at 100 % scaling, made real with Theme.px(); fonts are in points, which Tk scales by itself."""
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

C = dict(
    forest900='#0F2A1D', forest800='#173D2A', forest700='#1F5137', forest600='#2E7D4F', status='#0B2016',
    gold500='#D4AF37', gold300='#E8CF7A', gold700='#9C7A1E', lit='#F4DC8A',
    parch100='#F3E7C9', card='#FBF4E2', hover='#EADBB4', border='#CDB98A', sep='#EADFC2',
    ink900='#2B2116', ink600='#5E4E36', title='#3B2A12', disabled='#8C7D5E', side_text='#E8DDBF',
    side_dim='#7FA08A', side_rule='#2A4A37', sub_on_dark='#A9C1AE',
    off_track='#B9A77E', knob='#FFFBEF', track_disabled='#D8CCAE', chip='#FFFBEF', chip_disabled='#F4ECD6',
    clash_bg='#F8DCD2', clash_fg='#7A1F1F', clash_bd='#C9806F', note_bg='#FFF1CC', note_fg='#4A3A12',
    live='#6FCF7F', idle='#5E7A68', status_text='#CFE0D2', ok='#0B6A0B', todo='#8A5300', red='#B3261E',
    on_text='#FFF7E0', trough='#1E3A2B')

HEAD_FAMILIES = ('Palatino Linotype', 'Book Antiqua', 'Georgia', 'Times New Roman')


def mix(a, b, t=0.5):
    """The colour t of the way from a to b (#rrggbb)."""
    pa = [int(a[k:k + 2], 16) for k in (1, 3, 5)]
    pb = [int(b[k:k + 2], 16) for k in (1, 3, 5)]
    return '#%02x%02x%02x' % tuple(int(round(x + (y - x) * t)) for x, y in zip(pa, pb))


def round_rect(cv, x0, y0, x1, y1, r, **kw):
    """A rectangle with rounded corners on a Canvas (a smoothed polygon: softer than ovals and rectangles)."""
    r = max(0, min(r, (x1 - x0) / 2, (y1 - y0) / 2))
    pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1,
           x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
    return cv.create_polygon(pts, smooth=True, splinesteps=16, **kw)


def soft_oval(cv, x0, y0, x1, y1, fill, bg, outline=None, **kw):
    """An oval with a ring halfway between its colour and what is behind it (Tk draws no smooth edges)."""
    return cv.create_oval(x0, y0, x1, y1, fill=fill, outline=outline or mix(fill, bg), **kw)


class Theme:
    """Colours, fonts and the ttk styles. One per window."""

    def __init__(self, root, unit):
        self.root, self.unit, self.c = root, unit, C
        families = set(tkfont.families(root))
        base = tkfont.nametofont('TkDefaultFont').actual('family')
        head = next((f for f in HEAD_FAMILIES if f in families), base)
        body = next((f for f in ('Segoe UI', 'Tahoma') if f in families), base)
        semi = 'Segoe UI Semibold' if 'Segoe UI Semibold' in families else body
        semi_weight = 'normal' if semi != body else 'bold'
        self.sym_family = 'Segoe UI Symbol' if 'Segoe UI Symbol' in families else body

        def f(family, size, weight='normal'):
            return tkfont.Font(root=root, family=family, size=size, weight=weight)

        self.f = dict(app=f(head, 17, 'bold'), title=f(head, 16, 'bold'), section=f(head, 11, 'bold'),
                      row=f(semi, 10, semi_weight), side=f(semi, 10, semi_weight), help=f(body, 9),
                      chip=f(semi, 9, semi_weight), body=f(body, 10), small=f(body, 9), tiny=f(body, 8),
                      btn=f(semi, 9, semi_weight), sym=f(self.sym_family, 10), symtiny=f(self.sym_family, 8),
                      key=f(semi, 9, semi_weight))
        self.style()

    def px(self, n):
        return int(round(n * self.unit))

    def style(self):
        c, px, f = self.c, self.px, self.f
        s = ttk.Style(self.root)
        if 'clam' in s.theme_names():
            s.theme_use('clam')        # (vista and xpnative ignore most colours)
        s.configure('.', font=f['body'], background=c['parch100'], foreground=c['ink900'], bordercolor=c['border'],
                    lightcolor=c['card'], darkcolor=c['border'], troughcolor=c['hover'], focuscolor=c['gold500'],
                    selectbackground=c['forest600'], selectforeground=c['on_text'], fieldbackground=c['chip'],
                    insertcolor=c['ink900'], arrowcolor=c['ink600'])

        def button(name, bg, fg, border, active, pad=(14, 5), font='btn', disabled_bg=None):
            s.configure(name, background=bg, foreground=fg, bordercolor=border, lightcolor=bg, darkcolor=bg,
                        focuscolor=c['gold500'], padding=(px(pad[0]), px(pad[1])), font=f[font], relief='flat',
                        anchor='center', focusthickness=1, width=-6)
            s.map(name, background=[('disabled', disabled_bg or mix(bg, c['parch100'], 0.55)), ('pressed', border),
                                    ('active', active)],
                  lightcolor=[('disabled', disabled_bg or mix(bg, c['parch100'], 0.55)), ('active', active)],
                  darkcolor=[('disabled', disabled_bg or mix(bg, c['parch100'], 0.55)), ('active', active)],
                  foreground=[('disabled', c['disabled'])],
                  bordercolor=[('disabled', mix(border, c['parch100'], 0.5)), ('focus', c['gold500'])])

        button('Gold.TButton', c['gold500'], c['ink900'], c['gold700'], '#DFBE55')
        button('Card.TButton', c['parch100'], c['ink900'], c['off_track'], c['hover'])
        button('Link.TButton', c['parch100'], c['forest600'], c['parch100'], c['hover'], pad=(8, 2), font='small')
        button('Side.TButton', c['forest800'], c['gold300'], c['gold700'], c['forest700'], pad=(12, 6),
               disabled_bg=c['forest900'])
        button('Status.TButton', c['status'], c['gold300'], c['gold700'], c['forest800'], pad=(10, 2),
               font='small', disabled_bg=c['status'])
        button('Empty.TButton', c['note_bg'], c['note_fg'], c['gold500'], c['hover'], pad=(10, 3), font='small')
        s.configure('Copies.Treeview', background=c['card'], fieldbackground=c['card'], foreground=c['ink900'],
                    rowheight=px(30), font=f['body'], bordercolor=c['border'], lightcolor=c['card'],
                    darkcolor=c['card'], borderwidth=0)
        s.map('Copies.Treeview', background=[('selected', c['hover'])], foreground=[('selected', c['ink900'])])
        # (Tk 8.6.9 drops the colours of rows without this)
        for option in ('foreground', 'background'):
            s.map('Copies.Treeview', **{option: [e for e in s.map('Copies.Treeview', query_opt=option)
                                                 if e[:2] != ('!disabled', '!selected')]})
        s.configure('Copies.Treeview.Heading', background=c['parch100'], foreground=c['title'], font=f['row'],
                    bordercolor=c['border'], lightcolor=c['parch100'], darkcolor=c['parch100'], relief='flat',
                    padding=(px(6), px(4)))
        s.map('Copies.Treeview.Heading', background=[('active', c['hover'])])
        s.configure('Remap.TCombobox', fieldbackground=c['chip'], background=c['card'], foreground=c['ink900'],
                    bordercolor=c['border'], lightcolor=c['chip'], darkcolor=c['chip'], arrowcolor=c['ink600'],
                    padding=(px(6), px(3)), arrowsize=px(12))
        s.map('Remap.TCombobox', fieldbackground=[('disabled', c['chip_disabled']), ('readonly', c['chip'])],
              foreground=[('disabled', c['disabled']), ('readonly', c['ink900'])],
              selectbackground=[('readonly', c['chip'])], selectforeground=[('readonly', c['ink900'])],
              bordercolor=[('focus', c['gold500']), ('hover', c['gold700'])],
              arrowcolor=[('disabled', c['disabled'])])
        self.root.option_add('*TCombobox*Listbox.background', c['card'])
        self.root.option_add('*TCombobox*Listbox.foreground', c['ink900'])
        self.root.option_add('*TCombobox*Listbox.selectBackground', c['forest600'])
        self.root.option_add('*TCombobox*Listbox.selectForeground', c['on_text'])
        self.root.option_add('*TCombobox*Listbox.font', f['body'])
        s.configure('Page.Vertical.TScrollbar', background=c['hover'], troughcolor=c['parch100'],
                    bordercolor=c['parch100'], lightcolor=c['hover'], darkcolor=c['hover'], arrowcolor=c['ink600'],
                    gripcount=0, arrowsize=px(12))
        s.map('Page.Vertical.TScrollbar', background=[('active', c['border'])])
        s.configure('Log.Vertical.TScrollbar', background=c['forest700'], troughcolor=c['status'],
                    bordercolor=c['status'], lightcolor=c['forest700'], darkcolor=c['forest700'],
                    arrowcolor=c['gold300'], gripcount=0, arrowsize=px(12))
        s.configure('Gold.Horizontal.TProgressbar', background=c['gold500'], troughcolor=c['trough'],
                    bordercolor=c['status'], lightcolor=c['gold300'], darkcolor=c['gold700'],
                    thickness=px(10))


class Stateful:
    """ttk's state() and instate() for the widgets drawn here (only 'disabled' matters)."""
    disabled = False

    def state(self, spec=None):
        if spec is None:
            return ('disabled',) if self.disabled else ()
        for flag in spec:
            if flag in ('disabled', '!disabled'):
                self.disabled = flag == 'disabled'
        self.redraw()
        return ()

    def instate(self, spec):
        return all((flag == 'disabled') == self.disabled if flag in ('disabled', '!disabled') else False
                   for flag in spec)

    def redraw(self):
        pass


class Pill(Stateful, tk.Canvas):
    """An on/off switch: a track with a knob, and "On" / "Off" to its left. variable: an IntVar."""

    def __init__(self, master, theme, variable, command=None, bg=None, words=True):
        self.t, self.var, self.command, self.words = theme, variable, command, words
        px = theme.px
        self.w, self.h = px(52), px(28)
        self.lead = px(38) if words else 0
        tk.Canvas.__init__(self, master, width=self.w + self.lead, height=self.h, bg=bg or theme.c['card'],
                           highlightthickness=0, bd=0, takefocus=0, cursor='hand2')
        self.var.trace_add('write', lambda *_: self.redraw())
        self.bind('<Button-1>', lambda e: self.invoke())
        self.redraw()

    def set_bg(self, bg):
        self.config(bg=bg)
        self.redraw()

    def invoke(self):
        if self.disabled:
            return
        self.var.set(0 if self.var.get() else 1)
        if self.command:
            self.command()

    def redraw(self):
        c, px = self.t.c, self.t.px
        self.delete('all')
        bg = self.cget('bg')
        on = bool(self.var.get())
        x0, x1, h = self.lead, self.lead + self.w - 1, self.h - 1
        track = c['track_disabled'] if self.disabled else c['forest600'] if on else c['off_track']
        round_rect(self, x0, 0, x1, h, h / 2, fill=track, outline=mix(track, bg, 0.45))
        k = px(22)
        kx = x1 - px(3) - k if on else x0 + px(3)
        ky = (h - k) / 2
        soft_oval(self, kx, ky, kx + k, ky + k, c['knob'], track,
                  outline=c['gold700'] if on and not self.disabled else mix(c['off_track'], c['ink600'], 0.4))
        if self.words:
            self.create_text(self.lead - px(9), h / 2, text='On' if on else 'Off', anchor='e', font=self.t.f['small'],
                             fill=c['disabled'] if self.disabled or not on else c['forest600'])


class Chips(Stateful, tk.Canvas):
    """A short row of choices, one always picked (like a Combobox: current() / current(i)).

    labels: their words; values: what the variable holds for each (by default the labels)."""

    def __init__(self, master, theme, labels, variable, values=None, command=None, bg=None):
        self.t, self.labels, self.var, self.command = theme, list(labels), variable, command
        self.values = list(values) if values is not None else list(labels)
        self.hot = None
        px, font = theme.px, theme.f['chip']
        self.h, self.gap = px(30), px(6)
        self.widths = [max(px(44), font.measure(t) + px(26)) for t in self.labels]
        self.lefts = []
        x = 1
        for w in self.widths:
            self.lefts.append(x)
            x += w + self.gap
        tk.Canvas.__init__(self, master, width=x - self.gap + 2, height=self.h + 2, bg=bg or theme.c['card'],
                           highlightthickness=0, bd=0, takefocus=0, cursor='hand2')
        self.var.trace_add('write', lambda *_: self.redraw())
        self.bind('<Button-1>', self.click)
        self.bind('<Motion>', self.motion)
        self.bind('<Leave>', lambda e: self.motion(None))
        self.redraw()

    def set_bg(self, bg):
        self.config(bg=bg)
        self.redraw()

    def at(self, x):
        for n, (left, w) in enumerate(zip(self.lefts, self.widths)):
            if left <= x <= left + w:
                return n
        return None

    def current(self, n=None):
        if n is None:
            got = self.var.get()
            for k, v in enumerate(self.values):
                if v == got or (isinstance(v, (int, float)) and not isinstance(got, str) and
                                abs(float(v) - float(got)) < 1e-6):
                    return k
            return -1
        self.var.set(self.values[n])
        return n

    def selection_clear(self):
        pass                            # (a Combobox's selected text; chips have none)

    def choose(self, n):
        if self.disabled or n is None or not 0 <= n < len(self.values):
            return
        before = self.current()
        self.current(n)
        if n != before and self.command:
            self.command()

    def click(self, e):
        self.choose(self.at(e.x))

    def step(self, d):
        now = self.current()
        self.choose(min(len(self.values) - 1, max(0, (now if now >= 0 else 0) + d)))

    def page(self, d):
        self.step(d * 4)

    def motion(self, e):
        hot = None if e is None or self.disabled else self.at(e.x)
        if hot != self.hot:
            self.hot = hot
            self.redraw()

    def redraw(self):
        c, px = self.t.c, self.t.px
        self.delete('all')
        bg = self.cget('bg')
        picked = self.current()
        for n, (label, left, w) in enumerate(zip(self.labels, self.lefts, self.widths)):
            on = n == picked
            if self.disabled:
                fill, out, fg = (c['track_disabled'] if on else c['chip_disabled']), mix(c['border'], bg, 0.4), \
                    c['disabled']
            else:
                fill = c['forest600'] if on else c['chip']
                out = c['gold700'] if on else c['gold500'] if n == self.hot else c['border']
                fg = c['on_text'] if on else c['ink900']
            round_rect(self, left, 1, left + w, self.h, self.h / 2, fill=fill, outline=out,
                       width=2 if n == self.hot and not on else 1)
            self.create_text(left + w / 2, 1 + self.h / 2, text=label, font=self.t.f['chip'], fill=fg)


class Stepper(Stateful, tk.Frame):
    """A number in steps: its value, [-], a notched track, [+]. Left/Right one step, Page Up/Down four.
    variable: a DoubleVar. value_label: the label the window writes the value into."""

    def __init__(self, master, theme, variable, least, most, step, command=None, bg=None):
        self.t, self.var, self.least, self.most, self.step_by, self.command = (theme, variable, least, most, step,
                                                                               command)
        px = theme.px
        bg = bg or theme.c['card']
        tk.Frame.__init__(self, master, bg=bg)
        self.value_label = tk.Label(self, bg=bg, fg=theme.c['ink900'], font=theme.f['row'], width=6, anchor='e')
        self.value_label.pack(side='left', padx=(0, px(8)))
        self.b = px(28)
        self.track = px(200)
        self.cv = tk.Canvas(self, width=self.b * 2 + self.track + px(20), height=self.b, bg=bg, highlightthickness=0,
                            bd=0, takefocus=0, cursor='hand2')
        self.cv.pack(side='left')
        self.var.trace_add('write', lambda *_: self.redraw())
        self.cv.bind('<Button-1>', self.click)
        self.cv.bind('<B1-Motion>', self.drag)
        self.redraw()

    def set_bg(self, bg):
        for w in (self, self.value_label, self.cv):
            w.config(bg=bg)
        self.redraw()

    def value(self):
        try:
            v = float(self.var.get())
        except (tk.TclError, ValueError):
            v = self.least
        return min(self.most, max(self.least, self.least + round((v - self.least) / self.step_by) * self.step_by))

    def set(self, v):
        if self.disabled:
            return
        v = min(self.most, max(self.least, v))
        if v != self.value():
            self.var.set(v)
            if self.command:
                self.command()

    def step(self, d):
        self.set(self.value() + d * self.step_by)

    def page(self, d):
        self.step(d * 4)

    def invoke(self):
        pass

    def x_of(self, v):
        left = self.b + self.t.px(10)
        return left + (v - self.least) / float(self.most - self.least) * self.track

    def click(self, e):
        if e.x < self.b:
            self.step(-1)
        elif e.x > self.b + self.track + self.t.px(20):
            self.step(1)
        else:
            self.drag(e)

    def drag(self, e):
        left = self.b + self.t.px(10)
        if left - self.t.px(10) <= e.x <= left + self.track + self.t.px(10):
            part = min(1.0, max(0.0, (e.x - left) / float(self.track)))
            self.set(self.least + round(part * (self.most - self.least) / self.step_by) * self.step_by)

    def redraw(self):
        c, px = self.t.c, self.t.px
        cv = self.cv
        cv.delete('all')
        bg = cv.cget('bg')
        dis = self.disabled
        self.value_label.config(fg=c['disabled'] if dis else c['ink900'])
        b, mid = self.b, self.b / 2
        for x0, sign in ((0, '-'), (b + self.track + px(20), '+')):
            fill = c['chip_disabled'] if dis else c['chip']
            soft_oval(cv, x0 + 1, 1, x0 + b - 2, b - 2, fill, bg, outline=c['border'] if dis else c['gold700'])
            w = px(5)
            cv.create_line(x0 + mid - w, mid - 0.5, x0 + mid + w, mid - 0.5, fill=c['disabled'] if dis else
                           c['ink900'], width=max(1, px(2)))
            if sign == '+':
                cv.create_line(x0 + mid - 0.5, mid - w, x0 + mid - 0.5, mid + w, fill=c['disabled'] if dis else
                               c['ink900'], width=max(1, px(2)))
        left, right = self.x_of(self.least), self.x_of(self.most)
        v = self.value()
        x = self.x_of(v)
        round_rect(cv, left, mid - px(3), right, mid + px(3), px(3), fill=c['track_disabled'] if dis else
                   c['off_track'], outline='')
        if not dis:
            round_rect(cv, left, mid - px(3), max(left + px(6), x), mid + px(3), px(3), fill=c['forest600'],
                       outline='')
        n = int(round((self.most - self.least) / self.step_by))
        for k in range(0, n + 1, 2 if n > 12 else 1):
            nx = self.x_of(self.least + k * self.step_by)
            cv.create_line(nx, mid + px(6), nx, mid + px(9), fill=c['border'] if dis else c['ink600'])
        k = px(18)
        soft_oval(cv, x - k / 2, mid - k / 2, x + k / 2, mid + k / 2, c['knob'], bg,
                  outline=c['border'] if dis else c['gold700'])


class Row(Stateful, tk.Frame):
    """One switch on a card: its title (and a small tag), its help under it, and its control on the right. The whole
    row clicks (a pill toggles), hovers, and takes the keyboard focus: Space/Enter toggles, Left/Right moves chips
    and steppers, Page Up/Down moves a stepper four steps. indent: a switch that belongs to the one above."""

    def __init__(self, master, theme, title, help_='', tag=None, indent=False):
        c, px = theme.c, theme.px
        self.t, self.base_bg, self.hovered = theme, c['card'], False
        tk.Frame.__init__(self, master, bg=self.base_bg, padx=px(10), pady=px(8), takefocus=1,
                          highlightthickness=max(1, px(2)), highlightcolor=c['gold500'],
                          highlightbackground=self.base_bg, cursor='hand2')
        self.control, self.extras, self.tag_kind, self.missing = None, [], tag, False
        col = 0
        if indent:
            tk.Frame(self, bg=c['gold500'], width=max(1, px(2))).grid(row=0, column=0, rowspan=3, sticky='ns',
                                                                      padx=(px(8), px(14)))
            col = 1
        self.col = col
        head = self.head = tk.Frame(self, bg=self.base_bg)
        head.grid(row=0, column=col, sticky='w')
        self.title = tk.Label(head, text=title, bg=self.base_bg, fg=c['ink900'], font=theme.f['row'], anchor='w')
        self.title.pack(side='left')
        self.tag = tk.Label(head, bg=self.base_bg, font=theme.f['symtiny'], anchor='w')
        self.tag.pack(side='left', padx=(px(8), 0), pady=(px(2), 0))
        self.help = tk.Label(self, text=help_, bg=self.base_bg, fg=c['ink600'], font=theme.f['help'], justify='left',
                             anchor='w', wraplength=px(420))
        self.help.grid(row=1, column=col, sticky='w', pady=(px(2), 0))
        self.right = tk.Frame(self, bg=self.base_bg)
        self.columnconfigure(col, weight=1)
        self.below = None
        self.place_right(False)
        self.show_tag()
        for w in (self, head, self.title, self.tag, self.help):
            w.bind('<Button-1>', self.click)
        self.bind('<Enter>', self.enter)
        self.bind('<Leave>', self.leave)
        self.bind('<Configure>', self.fit)
        for key, what in (('<space>', 'invoke'), ('<Return>', 'invoke'), ('<Left>', -1), ('<Right>', 1),
                          ('<Prior>', 'up'), ('<Next>', 'down')):
            self.bind(key, lambda e, what=what: self.key(what))

    def attach(self, control, *extras):
        """The row's control (it gets the clicks and keys), and other widgets on its right (recoloured with it)."""
        self.control, self.extras = control, list(extras)
        return control

    def place_right(self, below):
        """The controls right of the text, or under it when the row is too narrow for both."""
        if below == self.below:
            return
        self.below = below
        self.right.grid_forget()
        if below:
            self.right.grid(row=2, column=self.col, columnspan=2, sticky='w', pady=(self.t.px(8), 0))
        else:
            self.right.grid(row=0, column=self.col + 1, rowspan=2, sticky='e', padx=(self.t.px(14), 0))

    def fit(self, e=None):
        px = self.t.px
        width = self.winfo_width()
        if width <= 1:
            return
        need = self.right.winfo_reqwidth()
        lead = px(28) if self.col else 0
        self.place_right(need > (width - lead) * 0.55)
        text = width - lead - px(24) - (0 if self.below else need + px(14))
        text = max(px(160), text)
        if abs(int(self.help.cget('wraplength') or 0) - text) > 2:
            self.help.config(wraplength=text)

    def show_tag(self):
        c = self.t.c
        if self.missing:
            self.tag.config(text='not in your game version', fg=c['red'])
        elif self.tag_kind == 'live':
            self.tag.config(text='⚡ at once', fg=c['forest600'] if not self.disabled else c['disabled'])
        elif self.tag_kind == 'apply':
            self.tag.config(text='⚒ Apply', fg=c['gold700'] if not self.disabled else c['disabled'])
        else:
            self.tag.config(text='')

    def set_missing(self, missing):
        if missing != self.missing:
            self.missing = missing
            self.show_tag()

    def redraw(self):
        c = self.t.c
        self.title.config(fg=c['disabled'] if self.disabled else c['ink900'])
        self.help.config(fg=c['disabled'] if self.disabled else c['ink600'])
        self.config(cursor='' if self.disabled else 'hand2')
        self.show_tag()
        if self.control is not None and hasattr(self.control, 'state') and self.control is not self:
            self.control.state(['disabled' if self.disabled else '!disabled'])
        if self.disabled and self.hovered:
            self.paint(self.base_bg)
            self.hovered = False

    def click(self, e=None):
        self.focus_set()
        if not self.disabled and self.control is not None and hasattr(self.control, 'invoke'):
            if isinstance(self.control, Pill):
                self.control.invoke()
        return 'break'

    def key(self, what):
        ctl = self.control
        if ctl is None or self.disabled:
            return 'break'
        if what == 'invoke':
            if isinstance(ctl, Chips):
                ctl.step(1 if ctl.current() < len(ctl.values) - 1 else -len(ctl.values))
            elif hasattr(ctl, 'invoke'):
                ctl.invoke()
        elif what in ('up', 'down'):
            if hasattr(ctl, 'page'):
                ctl.page(1 if what == 'up' else -1)
        elif hasattr(ctl, 'step'):
            ctl.step(what)
        return 'break'

    def inside(self, e):
        w = self.winfo_containing(e.x_root, e.y_root)
        return w is not None and (w is self or str(w).startswith(str(self) + '.'))

    def enter(self, e):
        if not self.disabled and not self.hovered:
            self.hovered = True
            self.paint(self.t.c['hover'])

    def leave(self, e):
        if self.hovered and not self.inside(e):
            self.hovered = False
            self.paint(self.base_bg)

    def paint(self, bg):
        def walk(w):
            if isinstance(w, (Pill, Chips, Stepper)):
                w.set_bg(bg)
                return
            if isinstance(w, (tk.Frame, tk.Label, tk.Canvas)) and not getattr(w, 'keep_bg', False):
                w.config(bg=bg)
            for child in w.winfo_children():
                walk(child)
        self.config(highlightbackground=bg)
        walk(self)


class Card(tk.Frame):
    """A parchment card with a thin border; rows go in with add_row (a fine line between two rows)."""

    def __init__(self, master, theme):
        c = theme.c
        tk.Frame.__init__(self, master, bg=c['card'], highlightthickness=1, highlightbackground=c['border'],
                          highlightcolor=c['border'], padx=theme.px(4), pady=theme.px(4))
        self.t, self.count = theme, 0

    def line(self):
        f = tk.Frame(self, bg=self.t.c['sep'], height=1)
        f.keep_bg = True
        f.pack(fill='x', padx=self.t.px(12))
        return f

    def add_row(self, row, line=True):
        if self.count and line:
            self.line()
        self.count += 1
        row.pack(fill='x')
        return row


class Banner(tk.Frame):
    """A warning (clash) or a note on a coloured strip with a sign."""

    def __init__(self, master, theme, kind):
        c, px = theme.c, theme.px
        bg, fg, bd, mark = ((c['note_bg'], c['note_fg'], c['gold500'], 'ℹ') if kind == 'note' else
                            (c['clash_bg'], c['clash_fg'], c['clash_bd'], '⚠'))
        tk.Frame.__init__(self, master, bg=bg, highlightthickness=1, highlightbackground=bd, padx=px(10), pady=px(7))
        self.gap = px(10)
        tk.Label(self, text=mark, bg=bg, fg=fg, font=theme.f['sym']).pack(side='left', anchor='n', padx=(0, px(8)))
        self.label = tk.Label(self, bg=bg, fg=fg, font=theme.f['small'], justify='left', anchor='w',
                              wraplength=px(600))
        self.label.pack(side='left', fill='x', expand=True)
        self.bind('<Configure>', lambda e: self.label.config(wraplength=max(px(200), e.width - px(50))))


class Banners:
    """The window's self.clash and self.note: config(text=...) shows each line on the pages it is about.
    route(line) gives those pages (None: every page that has a banner)."""

    def __init__(self, route=None):
        self.places = []                # (banner, the widget it is packed before, its page)
        self.route = route
        self.text = ''

    def add(self, banner, before, page=None):
        self.places.append((banner, before, page))

    def config(self, text='', **_):
        self.text = text
        lines = [t for t in text.split('\n') if t]
        for banner, before, page in self.places:
            mine = [t for t in lines if self.route is None or page in self.route(t)]
            banner.label.config(text='\n'.join(mine))
            if mine:
                banner.pack(fill='x', pady=(0, banner.gap), before=before)
            else:
                banner.pack_forget()

    configure = config

    def cget(self, key):
        return self.text if key == 'text' else None


class ScrollPage(tk.Frame):
    """A page that scrolls when it is taller than the window: body holds the page. see(w) brings w into view."""

    def __init__(self, master, theme):
        c, px = theme.c, theme.px
        tk.Frame.__init__(self, master, bg=c['parch100'])
        self.t = theme
        self.canvas = tk.Canvas(self, bg=c['parch100'], highlightthickness=0, bd=0, yscrollincrement=px(20))
        self.bar = ttk.Scrollbar(self, orient='vertical', command=self.canvas.yview, style='Page.Vertical.TScrollbar')
        self.canvas.configure(yscrollcommand=self.scrolled)
        self.canvas.pack(side='left', fill='both', expand=True)
        self.body = tk.Frame(self.canvas, bg=c['parch100'])
        self.item = self.canvas.create_window(0, 0, window=self.body, anchor='nw')
        self.body.bind('<Configure>', lambda e: self.canvas.configure(scrollregion=(0, 0, e.width, e.height)))
        self.canvas.bind('<Configure>', lambda e: self.canvas.itemconfigure(self.item, width=e.width))
        self.shown_bar = False

    def scrolled(self, first, last):
        need = float(first) > 0.0 or float(last) < 1.0
        if need != self.shown_bar:
            self.shown_bar = need
            if need:
                self.bar.pack(side='right', fill='y', before=self.canvas)
            else:
                self.bar.pack_forget()
        self.bar.set(first, last)

    def wheel(self, delta):
        if self.shown_bar:
            self.canvas.yview_scroll(int(-delta / 120 * 3) or (-1 if delta > 0 else 1), 'units')

    def see(self, w):
        try:
            y = w.winfo_rooty() - self.body.winfo_rooty()
        except tk.TclError:
            return
        h, total = w.winfo_height(), max(1, self.body.winfo_height())
        top, view = self.canvas.canvasy(0), self.canvas.winfo_height()
        pad = self.t.px(12)
        if y - pad < top:
            self.canvas.yview_moveto(max(0.0, (y - pad) / total))
        elif y + h + pad > top + view:
            self.canvas.yview_moveto(min(1.0, (y + h + pad - view) / total))

    def top(self):
        self.canvas.yview_moveto(0.0)


def triforce(cv, x, y, size, fill=C['gold500'], edge=C['lit'], bg=C['forest900']):
    """Three triangles in one: apex at (x + size/2, y), base width size (drawn, not a copied logo)."""
    h = size * 0.866
    cx, mid, bot = x + size / 2.0, y + h / 2.0, y + h
    for t in ((cx, y, cx - size / 4.0, mid, cx + size / 4.0, mid), (cx - size / 4.0, mid, x, bot, cx, bot),
              (cx + size / 4.0, mid, cx, bot, x + size, bot)):
        cv.create_polygon(t, fill=fill, outline=mix(fill, bg, 0.35))
        cv.create_line(t[0], t[1], t[2], t[3], fill=edge)        # the lit left edge


def icon(cv, kind, x, y, col, u, back):
    """20x20 (logical) glyphs drawn from shapes: x, y the top left, u the scale, back the colour behind."""
    def p(*v):
        return [x + a * u if k % 2 == 0 else y + a * u for k, a in enumerate(v)]
    if kind == 'combat':                    # a shield
        cv.create_polygon(p(3, 2, 17, 2, 17, 10, 10, 19, 3, 10), fill=col, outline=mix(col, back))
        cv.create_line(p(10, 4, 10, 16), fill=back, width=max(1, u * 1.4))
    elif kind == 'move':                    # a boot
        cv.create_polygon(p(5, 2, 11, 2, 11, 12, 18, 14, 18, 18, 4, 18), fill=col, outline=mix(col, back))
    elif kind == 'buttons':                 # a controller
        round_rect(cv, *p(1, 5, 19, 16), r=5 * u, fill=col, outline=mix(col, back))
        cv.create_line(p(5, 10.5, 9, 10.5), fill=back, width=max(1, u * 1.5))
        cv.create_line(p(7, 8.5, 7, 12.5), fill=back, width=max(1, u * 1.5))
        cv.create_oval(p(13, 8, 15.5, 10.5), fill=back, outline='')
        cv.create_oval(p(15, 11, 17.5, 13.5), fill=back, outline='')
    elif kind == 'darklink':                # a dark face with red eyes
        cv.create_oval(p(2, 1, 18, 19), fill='#1B1B22', outline=col)
        cv.create_oval(p(6, 8, 9, 11), fill='#E0352B', outline='')
        cv.create_oval(p(11, 8, 14, 11), fill='#E0352B', outline='')
    elif kind == 'navi':                    # a fairy: a glowing ball with wings
        cv.create_oval(p(1, 3, 9, 9), outline=col)
        cv.create_oval(p(11, 3, 19, 9), outline=col)
        soft_oval(cv, *p(5, 7, 15, 17), fill=col, bg=back)
    elif kind == 'copies':                  # two game cards
        round_rect(cv, *p(6, 1, 19, 15), r=2 * u, fill='', outline=col, width=max(1, u * 1.5))
        round_rect(cv, *p(1, 5, 14, 19), r=2 * u, fill=col, outline=mix(col, back))


class Sidebar(tk.Frame):
    """The pause-menu list of pages on the left. command(key) shows a page. Up/Down move while it has the focus."""

    def __init__(self, master, theme, pages, groups, command):
        c, px = theme.c, theme.px
        tk.Frame.__init__(self, master, bg=c['forest900'], width=px(216))
        self.t, self.pages, self.groups, self.command = theme, pages, groups, command
        self.current, self.hot, self.badges, self.spots = pages[0][0], None, {}, []
        self.cv = tk.Canvas(self, bg=c['forest900'], highlightthickness=0, bd=0, width=px(216), takefocus=1)
        self.cv.pack(fill='both', expand=True)
        self.footer = tk.Frame(self, bg=c['forest900'])
        self.footer.pack(side='bottom', fill='x', before=self.cv, pady=(0, px(10)))
        self.cv.bind('<Configure>', lambda e: self.redraw())
        self.cv.bind('<Motion>', self.motion)
        self.cv.bind('<Leave>', lambda e: self.set_hot(None))
        self.cv.bind('<Button-1>', self.click)
        self.cv.bind('<FocusIn>', lambda e: self.redraw())
        self.cv.bind('<FocusOut>', lambda e: self.redraw())
        for key, d in (('<Up>', -1), ('<Down>', 1)):
            self.cv.bind(key, lambda e, d=d: self.move(d))
        self.redraw()

    def select(self, key):
        self.current = key
        self.redraw()

    def badge(self, key, text=None, kind='gold'):
        want = (text, kind) if text else None
        if self.badges.get(key) != want:
            if want:
                self.badges[key] = want
            else:
                self.badges.pop(key, None)
            self.redraw()

    def move(self, d):
        keys = [p[0] for p in self.pages]
        n = (keys.index(self.current) + d) % len(keys)
        self.command(keys[n])
        return 'break'

    def at(self, y):
        for key, y0, y1 in self.spots:
            if y0 <= y <= y1:
                return key
        return None

    def set_hot(self, key):
        if key != self.hot:
            self.hot = key
            self.cv.config(cursor='hand2' if key else '')
            self.redraw()

    def motion(self, e):
        self.set_hot(self.at(e.y))

    def click(self, e):
        key = self.at(e.y)
        if key:
            self.command(key)

    def redraw(self):
        c, px, f, cv = self.t.c, self.t.px, self.t.f, self.cv
        cv.delete('all')
        width = max(px(216), cv.winfo_width())
        focused = self.focus_get() is cv if self.winfo_exists() else False
        y = px(14)
        self.spots = []
        for n, (key, label, icon_key) in enumerate(self.pages):
            if key in self.groups:
                if n:
                    cv.create_line(px(16), y + px(4), px(200), y + px(4), fill=c['side_rule'])
                    y += px(14)
                cv.create_text(px(18), y, text=self.groups[key], anchor='nw', font=f['tiny'], fill=c['side_dim'])
                y += px(20)
            y0, y1 = y, y + px(44)
            sel, hot = key == self.current, key == self.hot
            if sel:                         # a tab tongue that joins the page
                round_rect(cv, px(8), y0, width + px(20), y1, px(8), fill=c['parch100'], outline=c['parch100'])
                round_rect(cv, px(8), y0 + px(8), px(12), y1 - px(8), px(2), fill=c['gold500'], outline='')
            elif hot:
                round_rect(cv, px(8), y0, px(208), y1, px(8), fill=c['forest700'], outline=c['forest700'])
            if focused and sel:
                round_rect(cv, px(9), y0 + 1, px(207), y1 - 1, px(8), fill='', outline=c['gold500'],
                           width=max(1, px(2)))
            back = c['parch100'] if sel else c['forest700'] if hot else c['forest900']
            icon(cv, icon_key, px(24), y0 + px(12), c['forest600'] if sel else c['gold300'], self.t.unit, back)
            cv.create_text(px(54), (y0 + y1) / 2, text=label, anchor='w', font=f['side'],
                           fill=c['ink900'] if sel else c['side_text'])
            if key in self.badges:
                text, kind = self.badges[key]
                bw = f['tiny'].measure(text) + px(14)
                colr = {'gold': c['gold500'], 'red': c['red']}.get(kind, c['gold500'])
                round_rect(cv, px(198) - bw, y0 + px(13), px(198), y1 - px(13), px(9), fill=colr, outline=colr)
                cv.create_text(px(198) - bw / 2, (y0 + y1) / 2, text=text, font=f['tiny'],
                               fill=c['ink900'] if kind == 'gold' else '#FFFFFF')
            self.spots.append((key, y0, y1))
            y = y1 + px(4)


class Header(tk.Canvas):
    """The band at the top: the Triforce, the name and version, and the copy chip (command(event) on a click)."""

    def __init__(self, master, theme, version, command):
        c, px = theme.c, theme.px
        tk.Canvas.__init__(self, master, height=px(66), bg=c['forest900'], highlightthickness=0, bd=0)
        self.t, self.version, self.command = theme, version, command
        self.copy = ('', 'No copy found · Add a copy...', 'idle')
        self.chip = (0, 0, 0, 0)
        self.bind('<Configure>', lambda e: self.redraw())
        self.bind('<Button-1>', self.click)
        self.bind('<Motion>', self.motion)

    def set_copy(self, title, text, dot):
        if (title, text, dot) != self.copy:
            self.copy = (title, text, dot)
            self.redraw()

    def in_chip(self, e):
        x0, y0, x1, y1 = self.chip
        return x0 <= e.x <= x1 and y0 <= e.y <= y1

    def motion(self, e):
        self.config(cursor='hand2' if self.in_chip(e) else '')

    def click(self, e):
        if self.in_chip(e):
            self.command(e)

    def redraw(self):
        c, px, f = self.t.c, self.t.px, self.t.f
        self.delete('all')
        w, h = max(self.winfo_width(), px(600)), px(66)
        steps = 16
        for i in range(steps):                   # a faint vertical shade
            y0, y1 = h * i / steps, h * (i + 1) / steps
            col = mix(c['forest900'], c['forest800'], 0.3 * i / steps)
            self.create_rectangle(0, y0, w, y1, fill=col, outline=col)
        triforce(self, px(20), px(13), px(40))
        self.create_text(px(74), px(24), text='OoT Mods', anchor='w', font=f['app'], fill=c['gold300'])
        tx = px(74) + f['app'].measure('OoT Mods') + px(8)
        self.create_text(tx, px(27), text=self.version, anchor='w', font=f['small'], fill=c['sub_on_dark'])
        self.create_text(px(74), px(47), text='One set of switches for every copy of the game', anchor='w',
                         font=f['tiny'], fill=c['sub_on_dark'])
        self.create_line(0, h - px(3), w, h - px(3), fill=c['gold500'], width=max(1, px(2)))
        self.create_line(0, h - 1, w, h - 1, fill=c['gold700'])
        # the copy chip: the copy that the per-copy parts work on
        title, text, dot = self.copy
        x1 = w - px(18)
        x0 = max(px(74) + f['app'].measure('OoT Mods  ') + px(140), w - px(390))
        y0, y1 = px(15), px(49)
        self.chip = (x0, y0, x1, y1)
        round_rect(self, x0, y0, x1, y1, px(17), fill=c['forest800'], outline=c['gold700'])
        x = x0 + px(16)
        self.create_text(x, (y0 + y1) / 2, text='Copy', anchor='w', font=f['small'], fill=c['sub_on_dark'])
        x += f['small'].measure('Copy') + px(10)
        colr = {'ok': c['live'], 'todo': c['gold500'], 'idle': c['idle']}.get(dot, c['idle'])
        soft_oval(self, x, (y0 + y1) / 2 - px(5), x + px(10), (y0 + y1) / 2 + px(5), colr, c['forest800'])
        x += px(18)
        room = x1 - px(30) - x
        if title:
            title = fit_text(f['btn'], title, room * 0.6)
            self.create_text(x, (y0 + y1) / 2, text=title, anchor='w', font=f['btn'], fill=c['side_text'])
            x += f['btn'].measure(title) + px(8)
            text = '·  ' + text
        text = fit_text(f['small'], text, x1 - px(30) - x)
        self.create_text(x, (y0 + y1) / 2, text=text, anchor='w', font=f['small'], fill=c['gold300'])
        self.create_text(x1 - px(16), (y0 + y1) / 2, text='▾', font=f['sym'], fill=c['gold300'])


def fit_text(font, text, room):
    """text, cut with an ellipsis to fit room pixels."""
    if font.measure(text) <= room:
        return text
    while text and font.measure(text + '…') > room:
        text = text[:-1]
    return text + '…'


class Swatches(Stateful, tk.Frame):
    """Navi's colours as cards with a fairy each (4 to a line, 2 when narrow). variable holds the picked one's
    text (items: [(key, text, card words, colour)]); command() after a pick. Arrow keys move while it has the
    focus."""

    def __init__(self, master, theme, items, variable, command=None, bg=None):
        c, px = theme.c, theme.px
        tk.Frame.__init__(self, master, bg=bg or c['card'], takefocus=1, highlightthickness=max(1, px(2)),
                          highlightcolor=c['gold500'], highlightbackground=bg or c['card'])
        self.t, self.items, self.var, self.command = theme, items, variable, command
        self.cards, self.across, self.hot = [], 0, None
        for n, item in enumerate(items):
            cv = tk.Canvas(self, width=px(148), height=px(100), bg=bg or c['card'], highlightthickness=0, bd=0,
                           cursor='hand2')
            cv.bind('<Button-1>', lambda e, n=n: (self.focus_set(), self.choose(n)))
            cv.bind('<Enter>', lambda e, n=n: self.set_hot(n))
            cv.bind('<Leave>', lambda e: self.set_hot(None))
            self.cards.append(cv)
        self.var.trace_add('write', lambda *_: self.redraw())
        self.bind('<Configure>', self.reflow)
        for key, d in (('<Left>', -1), ('<Right>', 1), ('<Up>', -4), ('<Down>', 4)):
            self.bind(key, lambda e, d=d: self.key(d))
        self.reflow()
        self.redraw()

    def picked(self):
        got = self.var.get()
        return next((n for n, it in enumerate(self.items) if it[1] == got), 0)

    def choose(self, n):
        if self.disabled or not 0 <= n < len(self.items):
            return
        before = self.picked()
        self.var.set(self.items[n][1])
        if n != before and self.command:
            self.command()

    def key(self, d):
        across = self.across or 4
        d = d if abs(d) == 1 else (across if d > 0 else -across)
        self.choose(min(len(self.items) - 1, max(0, self.picked() + d)))
        return 'break'

    def set_hot(self, n):
        if n != self.hot:
            self.hot = n
            self.redraw()

    def reflow(self, e=None):
        px = self.t.px
        width = self.winfo_width() if e is None else e.width
        across = 4 if width <= 1 or width >= px(160) * 4 + px(8) else 2
        if across == self.across:
            return
        self.across = across
        for n, cv in enumerate(self.cards):
            cv.grid(row=n // across, column=n % across, padx=px(6), pady=px(6))

    def redraw(self):
        c, px, f = self.t.c, self.t.px, self.t.f
        picked = self.picked()
        for n, (cv, (key, _, words, colour)) in enumerate(zip(self.cards, self.items)):
            cv.delete('all')
            bg = cv.cget('bg')
            sel, hot = n == picked, n == self.hot and not self.disabled
            w, h = px(148), px(100)
            fill = c['hover'] if sel else c['chip']
            if self.disabled:
                fill = c['chip_disabled']
            round_rect(cv, 1, 1, w - 2, h - 2, px(10), fill=fill,
                       outline=c['gold500'] if sel else c['gold700'] if hot else c['border'],
                       width=max(1, px(2)) if sel or hot else 1)
            bx, by, r = w / 2, px(36), px(17)
            wing = c['disabled'] if self.disabled else c['ink600']
            cv.create_oval(bx - px(34), by - px(14), bx - px(16), by - px(2), outline=wing)
            cv.create_oval(bx + px(16), by - px(14), bx + px(34), by - px(2), outline=wing)
            if isinstance(colour, tuple):
                soft_oval(cv, bx - r, by - r, bx + r, by + r, colour[0], fill)
                cv.create_arc(bx - r, by - r, bx + r, by + r, start=-90, extent=180, fill=colour[1], outline='')
                cv.create_oval(bx - r, by - r, bx + r, by + r, outline=c['gold700'])
            else:
                if key == 'black':
                    soft_oval(cv, bx - r - px(5), by - r - px(5), bx + r + px(5), by + r + px(5), '#FFFFFF', fill,
                              outline='#DDDDDD')
                soft_oval(cv, bx - r, by - r, bx + r, by + r, colour, fill, outline=c['gold700'])
            cv.create_text(bx, px(76), text=words, font=f['chip'], fill=c['disabled'] if self.disabled else
                           c['ink900'], width=w - px(16), justify='center')
            if sel:
                cv.create_text(w - px(12), px(12), text='✔', anchor='ne', font=f['sym'],
                               fill=c['disabled'] if self.disabled else c['forest600'])


class CompactRow(Stateful, tk.Frame):
    """One line of the button layout: the button as a key cap, an arrow, the job's list, and a gold dot when the
    job is not the button's own."""

    def __init__(self, master, theme, text, variable, values, command):
        c, px = theme.c, theme.px
        tk.Frame.__init__(self, master, bg=c['card'])
        self.t = theme
        cap = tk.Canvas(self, width=px(96), height=px(30), bg=c['card'], highlightthickness=0, bd=0)
        cap.pack(side='left')
        self.cap, self.text = cap, text
        tk.Label(self, text='→', bg=c['card'], fg=c['ink600'], font=theme.f['sym']).pack(side='left',
                                                                                          padx=(px(4), px(8)))
        self.combo = ttk.Combobox(self, textvariable=variable, state='readonly', width=14, values=values,
                                  style='Remap.TCombobox', font=theme.f['body'])
        self.combo.bind('<<ComboboxSelected>>', command)
        self.combo.pack(side='left')
        self.dot = tk.Canvas(self, width=px(14), height=px(14), bg=c['card'], highlightthickness=0, bd=0)
        self.dot.pack(side='left', padx=(px(6), 0))
        self.moved = None
        self.redraw()

    def set_moved(self, moved):
        if moved != self.moved:
            self.moved = moved
            self.dot.delete('all')
            if moved:
                soft_oval(self.dot, 2, 2, self.t.px(12), self.t.px(12), self.t.c['gold500'], self.t.c['card'])

    def redraw(self):
        c, px = self.t.c, self.t.px
        self.combo.state(['disabled' if self.disabled else '!disabled'])
        cv = self.cap
        cv.delete('all')
        f = self.t.f['key']
        w = min(px(94), max(px(46), f.measure(self.text) + px(22)))
        fill = c['track_disabled'] if self.disabled else c['forest800']
        round_rect(cv, 1, px(2), w, px(28), px(13), fill=fill, outline=mix(fill, c['card']))
        cv.create_text(1 + w / 2, px(15), text=self.text, font=f, fill=c['card'] if self.disabled else c['gold300'])
