#!/usr/bin/env python3
"""OoT Remake Mods: the Mods window.

It lists the copies of the game on this PC (emulators, and the game folders of Hookshot, Longshot and ReLink), puts the
mod into them, and sets its switches: in every copy, and at once in a game that is running. Long jobs (an
install, a build) run as the command line does them (install.py); the window shows how they go."""
import os
import queue
import subprocess
import sys
import threading
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

APP = 'OoT Mods'


def stop(text):
    """Say why the window cannot open, where a player sees it."""
    if os.name == 'nt':
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, APP, 0x10)
    elif sys.stderr:
        sys.stderr.write(text + '\n')
    sys.exit(1)


if sys.version_info < (3, 8):
    stop('OoT Mods needs Python 3.8 or newer. This is Python %d.%d.' % sys.version_info[:2])
try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
except ImportError:
    stop('This Python has no tkinter, which the window is made with. Install Python from python.org (its '
         'installer brings tkinter), or use the command line: python install.py')

from ootmods import __version__, cli, install, live, options, ports, settings, targets    # noqa: E402
from ootmods import winlayout as layout, winwidgets as ww                                 # noqa: E402

POLL = 2.0              # seconds between two looks at the running games
DELAY = 350             # ms from a change of a switch to saving it
TICK = 100              # ms between two looks at what the threads have to say
REFRESH = 10.0          # seconds at least between two looks at the copies when the window comes to the front
LOG_LINES = 600
NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
DUMPS = [('Game dump', '*.nup'), ('All files', '*.*')]
FILES = [('off', None, 'Off'), ('n64', False, 'As on the N64'), ('trees', True, 'As on the N64, and trees too')]
NAVI = [('auto', 'As the look has it (red with Dark Link)'), ('game', 'The game\'s colour'), ('red', 'Red'),
        ('blue', 'Blue'), ('purple', 'Purple'), ('yellow', 'Yellow'), ('green', 'Green'),
        ('black', 'Black (white glow)')]
DOING = {'Install': 'Installing the mod in %s', 'Update': 'Updating the mod in %s',
         'Repair': 'Repairing the mod in %s', 'Build': 'Building %s'}
CHIP = {'Install': 'Not installed', 'Update': 'Update ready', 'Repair': 'Needs repair', 'Build': 'Needs a build'}
QUARTER = 'That takes about a quarter of an hour, and the game must stay closed meanwhile.'


def job_python():
    """The Python that runs a job: this one, as the program that opens no window of its own."""
    exe = sys.executable or 'python'
    folder, name = os.path.split(exe)
    plain = os.path.join(folder, 'python.exe')
    return plain if name.lower() == 'pythonw.exe' and os.path.isfile(plain) else exe


class App:
    def __init__(self, root):
        self.root = root
        self.unit = root.winfo_fpixels('1i') / 96.0
        self.config = targets.Config()
        self.copies, self.stats = [], []
        self.values = settings.defaults()
        self.have = {}                  # the parts of the mod: does a copy that has the mod have them?
        self.job = None                 # the job that is going on: dict(proc, title, copy, args, mark, said)
        self.held = set()               # the copies a job works on: no switches are written there meanwhile
        self.files = threading.Lock()   # held while switches are written to the copies
        self.todo = queue.Queue()       # for the thread that watches the running games
        self.news = queue.Queue()       # from the threads, for the window
        self.pending = None             # a change of the switches that is not saved yet (an after() id)
        self.giving = 0                 # gives sent to the watcher whose report has not come back yet
        self.loading = False
        self.running = None             # the games that run now, as the copies were last checked against
        self.looked = 0.0               # when the copies were last looked at
        self.griped = ''
        self.live_seen = {}             # pid of a running Longshot game -> its switches as last seen
        self.live_pushed = {}           # pid -> the switches this window last wrote into that game
        self.port_pids = set()          # the running games of a port, as last seen
        self.tabs = {}                  # normcase(Longshot folder) -> targets.tab_status() of the in-game tab
        self.tab_busy = False           # a thread runs retab.py (a check, or an add)
        self.tab_again = False          # look at the tabs again when that thread is done
        self.tab_work = None            # (normcase(folder), its last line) while the tab is being added there
        root.title('%s %s' % (APP, __version__))
        root.report_callback_exception = self.trouble
        self.rows = self.others_key = self.files_key = self.look_key = None     # what the lists show now
        self.build()
        self.reload(first=True)
        if not self.copies:
            self.show_page('copies')
        root.update_idletasks()
        wide = min(self.px(1000), root.winfo_screenwidth() - self.px(40))
        high = min(self.px(700), root.winfo_screenheight() - self.px(96))     # (less the taskbar and the title)
        root.minsize(min(self.px(820), wide), min(self.px(560), high))
        root.geometry('%dx%d' % (wide, high))
        self.todo.put(('look', False))
        # The switches the window shows, into every copy that has the mod: a copy may have missed the last
        # change (its file was in use, or the window closed before the change was written). Copies that have
        # them already are left alone.
        self.giving += 1
        self.todo.put(('give', list(self.values), list(self.copies), True))
        self.watcher = threading.Thread(target=self.watch, args=(list(self.config.programs),), daemon=True)
        self.watcher.start()
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.bind('<FocusIn>', self.front)
        root.after(TICK, self.tick)

    def px(self, n):
        return int(round(n * self.unit))

    # ---- the window's parts ----

    def build(self):
        """A pause menu: the band at the top, the pages on the left, the page on the right, and a status line at
        the bottom (with the log above it, opened with its button or Ctrl+L)."""
        px = self.px
        theme = self.theme = ww.Theme(self.root, self.unit)
        c, f = theme.c, theme.f
        self.small, self.bold = f['small'], f['row']
        root = self.root
        root.configure(bg=c['parch100'])
        root.columnconfigure(0, weight=1)
        root.rowconfigure(1, weight=1)
        self.header = ww.Header(root, theme, 'v' + __version__, self.copy_menu)
        self.header.grid(row=0, column=0, sticky='ew')
        body = tk.Frame(root, bg=c['parch100'])
        body.grid(row=1, column=0, sticky='nsew')
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)
        self.side = ww.Sidebar(body, theme, [(k, layout.PAGE_TITLE[k], k) for k in layout.PAGE_KEYS],
                               layout.GROUPS, lambda key: self.show_page(key, focus=True))
        self.side.grid(row=0, column=0, sticky='ns')
        stack = tk.Frame(body, bg=c['parch100'])
        stack.grid(row=0, column=1, sticky='nsew')
        stack.rowconfigure(0, weight=1)
        stack.columnconfigure(0, weight=1)
        self.pages, self.heads, self.cards, self.first = {}, {}, {}, {}
        self.page = None
        self.clash = ww.Banners(lambda text: layout.clash_pages([text]))
        self.note = ww.Banners(layout.note_pages)
        for key in layout.PAGE_KEYS:
            self.build_page(stack, key)
        self.build_switches()
        self.build_look()
        self.build_copies()
        self.build_bottom()
        self.b_start = ttk.Button(self.side.footer, text='Starting values', style='Side.TButton',
                                  command=self.starting)
        self.b_start.pack(anchor='w', padx=(px(18), px(12)))
        tk.Label(self.side.footer, text='Every switch back as the mod comes', bg=c['forest900'], fg=c['side_dim'],
                 font=f['tiny'], anchor='w', justify='left').pack(anchor='w', padx=px(18), pady=(px(4), px(10)))
        tk.Label(self.side.footer, text='Ctrl+1 ... Ctrl+6  pages\nCtrl+L  the log', bg=c['forest900'],
                 fg=c['side_dim'], font=f['tiny'], anchor='w', justify='left').pack(anchor='w', padx=px(18))
        self.keys()
        self.show_page(layout.PAGE_KEYS[0])

    def build_page(self, stack, key):
        """A page: its title, the line under it, a gold rule, the warnings (settings pages), and its sections."""
        px, c, f = self.px, self.theme.c, self.theme.f
        page = ww.ScrollPage(stack, self.theme)
        page.grid(row=0, column=0, sticky='nsew')
        page.grid_remove()
        self.pages[key] = page
        inner = page.inner = tk.Frame(page.body, bg=c['parch100'])
        inner.pack(fill='x', padx=px(28), pady=(px(18), px(24)))
        tk.Label(inner, text=layout.PAGE_TITLE[key], bg=c['parch100'], fg=c['title'], font=f['title'],
                 anchor='w').pack(fill='x')
        sub = tk.Label(inner, text=layout.PAGE_SUB[key], bg=c['parch100'], fg=c['ink600'], font=f['help'],
                       anchor='w', justify='left')
        sub.pack(fill='x', pady=(px(2), 0))
        sub.bind('<Configure>', lambda e, w=sub: w.config(wraplength=max(px(200), e.width - px(4))))
        rule = tk.Canvas(inner, height=px(14), bg=c['parch100'], highlightthickness=0, bd=0)
        rule.pack(fill='x', pady=(px(6), px(10)))

        def draw(e, cv=rule):
            cv.delete('all')
            m, d = px(7), px(5)
            cv.create_line(0, m, e.width, m, fill=c['border'])
            cv.create_line(0, m, px(120), m, fill=c['gold500'], width=max(1, px(2)))
            cv.create_polygon(px(126), m, px(126) + d, m - d, px(126) + 2 * d, m, px(126) + d, m + d,
                              fill=c['gold500'], outline=c['gold700'])
        rule.bind('<Configure>', draw)
        mark = tk.Frame(inner, bg=c['parch100'], height=1)
        mark.pack(fill='x')
        if key in layout.SETTINGS_PAGES:
            self.clash.add(ww.Banner(inner, self.theme, 'clash'), mark, key)
            self.note.add(ww.Banner(inner, self.theme, 'note'), mark, key)
        for sec, title in layout.sections(key, options.OPTIONS):
            if title is not None:
                head = tk.Frame(inner, bg=c['parch100'])
                head.pack(fill='x', pady=(px(4), px(6)))
                label = tk.Label(head, text=title, bg=c['parch100'], fg=c['title'], font=f['section'], anchor='w')
                label.pack(side='left')
                note = tk.Label(head, text=layout.SECTION_NOTE.get((key, sec), ''), bg=c['parch100'],
                                fg=c['ink600'], font=f['tiny'], anchor='e')
                note.pack(side='right')
                self.heads[(key, sec)] = (label, note)
            card = ww.Card(inner, self.theme)
            card.pack(fill='x', pady=(0, px(16)))
            self.cards[(key, sec)] = card

    def build_switches(self):
        """The switches of options.py, each on its page (winlayout.py says where), the same for every copy."""
        px, theme, opts = self.px, self.theme, options.OPTIONS
        n = len(opts)
        self.vars, self.inputs, self.greyed, self.shown = [None] * n, [None] * n, [None] * n, {}
        self.parents = layout.parents(opts)
        self.row_of, self.compact = [None] * n, {}
        place = layout.placement(opts)
        cells = {}                      # card -> (the frame of compact rows, how many it has)
        for i in layout.order(opts):
            o = opts[i]
            page, sec = place[i]
            card = self.cards[(page, sec)]
            change = lambda *_, i=i: self.changed(i)        # noqa: E731
            if o.get('compact'):        # a line of the button layout: two to a line, without help
                if card not in cells:
                    grid = tk.Frame(card, bg=theme.c['card'])
                    grid.pack(fill='x', padx=px(14), pady=(px(10), px(4)))
                    cells[card] = [grid, 0]
                grid, k = cells[card]
                var = tk.StringVar()
                row = ww.CompactRow(grid, theme, o['text'], var, options.labels(o), change)
                row.grid(row=k // 2, column=k % 2, sticky='w', padx=(0, px(36)), pady=px(5))
                row.combo.bind('<MouseWheel>', lambda e: (self.wheel(e), 'break')[1])
                cells[card][1] = k + 1
                self.vars[i], self.inputs[i], self.greyed[i] = var, row.combo, [row]
                self.compact[i] = row
                self.first.setdefault(page, row.combo)
                continue
            child = self.parents[i] is not None
            row = ww.Row(card, theme, layout.title(o), layout.help_text(o), indent=child)
            card.add_row(row, line=not child)
            kind = layout.control(o)
            if kind == 'pill':
                var = tk.IntVar()
                w = ww.Pill(row.right, theme, var, command=change)
            elif kind == 'chips':
                if o['kind'] == 'number':
                    var = tk.DoubleVar()
                    w = ww.Chips(row.right, theme, layout.chip_labels(o), var, values=layout.number_values(o),
                                 command=change)
                else:
                    var = tk.StringVar()
                    w = ww.Chips(row.right, theme, layout.chip_labels(o), var, values=options.labels(o),
                                 command=change)
            elif kind == 'stepper':
                var = tk.DoubleVar()
                w = ww.Stepper(row.right, theme, var, o['least'], o['most'], o.get('step', 1), command=change)
                self.shown[i] = w.value_label
            else:
                var = tk.StringVar()
                w = ttk.Combobox(row.right, textvariable=var, state='readonly', width=26, values=options.labels(o),
                                 style='Remap.TCombobox')
                w.bind('<<ComboboxSelected>>', change)
                w.bind('<MouseWheel>', lambda e: (self.wheel(e), 'break')[1])
            w.pack(side='left')
            row.attach(w)
            self.vars[i], self.inputs[i], self.greyed[i], self.row_of[i] = var, w, [row], row
            self.first.setdefault(page, row)
        rows = self.cards.get(('buttons', 'rows'))
        if rows is not None:
            foot = tk.Frame(rows, bg=theme.c['card'])
            foot.pack(fill='x', padx=px(14), pady=(px(4), px(12)))
            self.b_reset = ttk.Button(foot, text='Reset rows to the game\'s', style='Card.TButton',
                                      command=self.reset_rows)
            self.b_reset.pack(side='left')
            tk.Label(foot, text='every button back to its own job (the gold dots mark the moved ones)',
                     bg=theme.c['card'], fg=theme.c['ink600'], font=theme.f['help']).pack(side='left',
                                                                                     padx=(px(10), 0))
        else:
            self.b_reset = None

    def build_look(self):
        """The game files made for the copy that is picked: Dark Link's look and Navi's colour (one Apply for
        both, on either page), and the hookshot targets."""
        px, theme, c = self.px, self.theme, self.theme.c
        # Dark Link's look
        self.look_box, self.effects_need = self.heads[('darklink', 'look')][0], self.heads[('darklink', 'effects')][1]
        self.effects_need.config(fg=c['gold700'])
        card = self.cards[('darklink', 'look')]
        row = self.look_row = ww.Row(card, theme, 'Dark Link\'s look', '', tag='apply')
        card.add_row(row)
        self.look_var = tk.IntVar(value=0)
        self.look_now = None
        self.c_look = ww.Pill(row.right, theme, self.look_var, command=self.look_choice)
        self.c_look.pack(side='left')
        self.b_look = ttk.Button(row.right, text='Apply', style='Gold.TButton', command=self.apply_look)
        self.b_look.pack(side='left', padx=(px(12), 0))
        self.b_look_off = ttk.Button(row.right, text='Remove', style='Card.TButton', command=self.remove_look)
        self.b_look_off.pack(side='left', padx=(px(6), 0))
        row.attach(self.c_look, self.b_look, self.b_look_off)
        self.look_note = row.help
        self.first['darklink'] = row
        # Navi's colour
        card = self.cards[('navi', 'colour')]
        self.navi_var = tk.StringVar(value=NAVI[0][1])
        items = [(key, text) + layout.NAVI_SWATCH.get(key, (text, '#BFE3FF')) for key, text in NAVI]
        self.navi_box = ww.Swatches(card, theme, items, self.navi_var, command=self.look_choice)
        self.navi_box.pack(fill='x', padx=px(8), pady=(px(8), px(4)))
        card.line()
        foot = tk.Frame(card, bg=c['card'])
        foot.pack(fill='x', padx=px(14), pady=px(12))
        self.b_navi_off = ttk.Button(foot, text='Remove', style='Card.TButton', command=self.remove_look)
        self.b_navi_off.pack(side='right')
        self.b_navi = ttk.Button(foot, text='Apply', style='Gold.TButton', command=self.apply_look)
        self.b_navi.pack(side='right', padx=(0, px(6)))
        self.navi_state = tk.Label(foot, bg=c['card'], fg=c['ink900'], font=theme.f['small'], anchor='w',
                                   justify='left')
        self.navi_state.pack(side='left', fill='x', expand=True)
        foot.bind('<Configure>', lambda e: self.navi_state.config(wraplength=max(px(160), e.width - px(200))))
        self.first['navi'] = self.navi_box
        # the hookshot targets
        self.targets_box = self.heads[('move', 'hookshot')][0]
        card = self.cards[('move', 'hookshot')]
        row = self.files_row = ww.Row(card, theme, 'What the hookshot can grab', '', tag='apply')
        card.add_row(row)
        self.files_var = tk.StringVar(value='off')
        self.files_now = None
        self.files_chips = ww.Chips(row.right, theme, [layout.FILES_SHORT.get(k, t) for k, _, t in FILES],
                                    self.files_var, values=[k for k, _, _ in FILES], command=self.files_choice)
        self.files_chips.pack(side='left')
        self.b_files = ttk.Button(row.right, text='Apply', style='Gold.TButton', command=self.apply_files)
        self.b_files.pack(side='left', padx=(px(12), 0))
        row.attach(self.files_chips, self.b_files)
        self.files_note = row.help

    def build_copies(self):
        px, theme, c = self.px, self.theme, self.theme.c
        card = self.cards[('copies', 'copies')]
        intro = tk.Label(card, bg=c['card'], fg=c['ink600'], font=theme.f['help'], justify='left', anchor='w',
                         text='The switches are the same in every copy that has the mod, and a change shows at once '
                              'in a game that is running.')
        intro.pack(fill='x', padx=px(14), pady=(px(10), 0))
        intro.bind('<Configure>', lambda e: intro.config(wraplength=max(px(200), e.width - px(4))))
        self.tree = ttk.Treeview(card, columns=('name', 'state'), show='headings', height=5, selectmode='browse',
                                 style='Copies.Treeview')
        self.tree.heading('name', text='Game', anchor='w')
        self.tree.heading('state', text='The mod', anchor='w')
        self.tree.column('name', width=px(190), stretch=False)
        self.tree.column('state', width=px(370), stretch=True)
        self.tree.tag_configure('ok', foreground=c['ok'])
        self.tree.tag_configure('todo', foreground=c['todo'])
        self.tree.pack(fill='x', padx=px(14), pady=(px(8), 0))
        self.tree.bind('<<TreeviewSelect>>', lambda e: self.show_copy())
        self.first['copies'] = self.tree
        row = tk.Frame(card, bg=c['card'])
        row.pack(fill='x', padx=px(14), pady=(px(10), 0))
        self.b_act = ttk.Button(row, text='Install', style='Gold.TButton', command=self.act)
        self.b_fit = ttk.Button(row, text='Fit to a game dump...', style='Card.TButton', command=self.fit)
        self.b_remove = ttk.Button(row, text='Remove', style='Card.TButton', command=self.remove)
        self.b_refresh = ttk.Button(row, text='Refresh', style='Card.TButton', command=self.reload)
        self.b_forget = ttk.Button(row, text='Forget', style='Card.TButton', command=self.forget)
        self.b_add = ttk.Button(row, text='Add a copy...', style='Card.TButton', command=self.add)
        for b in (self.b_act, self.b_fit, self.b_remove):
            b.pack(side='left', padx=(0, px(6)))
        for b in (self.b_add, self.b_forget, self.b_refresh):
            b.pack(side='right', padx=(px(6), 0))
        hold = tk.Frame(card, bg=c['card'], height=px(124))     # (a fixed height: the page does not jump)
        hold.pack(fill='x', padx=px(14), pady=(px(10), px(12)))
        hold.pack_propagate(False)
        self.detail = tk.Label(hold, bg=c['card'], fg=c['ink900'], font=theme.f['small'], justify='left',
                               anchor='nw')
        self.detail.pack(fill='both', expand=True)
        hold.bind('<Configure>', lambda e: self.detail.config(wraplength=max(px(200), e.width - px(4))))
        self.b_tab = ttk.Button(hold, text='Add the in-game tab again', style='Card.TButton',
                                command=self.add_tab)    # (when needed)

        self.others = self.heads[('copies', 'others')][0]
        card = self.cards[('copies', 'others')]
        self.others_body = tk.Frame(card, bg=c['card'])
        self.others_body.pack(fill='x')
        self.others_note = tk.Label(card, bg=c['clash_bg'], fg=c['clash_fg'], font=theme.f['small'],
                                    justify='left', anchor='w', padx=px(10), pady=px(6))

    def build_bottom(self):
        """The status line (the running games, what is going on) and the log above it."""
        px, theme, c, f = self.px, self.theme, self.theme.c, self.theme.f
        drawer = self.log_box = tk.Frame(self.root, bg=c['status'])
        drawer.grid(row=2, column=0, sticky='ew')
        self.log = tk.Text(drawer, height=8, wrap='word', state='disabled', font=f['small'], relief='flat',
                           borderwidth=0, padx=px(10), pady=px(6), bg='#10261A', fg=c['status_text'],
                           insertbackground=c['status_text'], selectbackground=c['forest600'],
                           highlightthickness=1, highlightbackground=c['gold700'], highlightcolor=c['gold500'])
        bar = ttk.Scrollbar(drawer, command=self.log.yview, style='Log.Vertical.TScrollbar')
        self.log.config(yscrollcommand=bar.set)
        bar.pack(side='right', fill='y')
        self.log.pack(side='left', fill='both', expand=True)
        drawer.grid_remove()
        self.log_open = False
        line = tk.Frame(self.root, bg=c['status'])
        line.grid(row=3, column=0, sticky='ew')
        tk.Frame(line, bg=c['gold700'], height=1).pack(side='top', fill='x')
        inside = tk.Frame(line, bg=c['status'])
        inside.pack(fill='x', padx=px(12), pady=px(5))
        self.b_log = ttk.Button(inside, text='Log ▴', style='Status.TButton', command=self.toggle_log)
        self.b_log.pack(side='right', padx=(px(8), 0))
        self.stage = tk.Label(inside, bg=c['status'], fg=c['gold300'], font=f['small'], justify='right',
                              anchor='e', wraplength=px(380))
        self.stage.pack(side='right', padx=(px(8), 0))
        self.b_deep = ttk.Button(inside, text='Search the running emulator', style='Status.TButton',
                                 command=self.deep)     # (shown when needed)
        self.bar = ttk.Progressbar(inside, mode='determinate', maximum=1000, length=px(150),
                                   style='Gold.Horizontal.TProgressbar')      # (shown while a job goes on)
        self.live_dot = tk.Canvas(inside, width=px(12), height=px(12), bg=c['status'], highlightthickness=0, bd=0)
        self.live_dot.create_oval(1, 1, px(11), px(11), fill=c['idle'], outline=ww.mix(c['idle'], c['status']),
                                  tags=('dot',))
        self.live_dot.pack(side='left', anchor='n', pady=(px(3), 0))
        tk.Label(inside, text='Running now:', bg=c['status'], fg=c['gold300'], font=f['row']).pack(
            side='left', anchor='n', padx=(px(6), 0))
        self.live = tk.Label(inside, text='Looking ...', bg=c['status'], fg=c['status_text'], font=f['small'],
                             justify='left', anchor='w', wraplength=px(420))
        self.live.pack(side='left', anchor='n', padx=(px(8), 0), pady=(px(1), 0), fill='x', expand=True)

    # ---- moving about ----

    def keys(self):
        root = self.root
        for n, key in enumerate(layout.PAGE_KEYS, 1):
            root.bind('<Control-Key-%d>' % n, lambda e, key=key: self.show_page(key, focus=True) or 'break')
        root.bind('<Control-Tab>', lambda e: self.turn(1))
        for seq in ('<Control-Shift-Tab>', '<Control-ISO_Left_Tab>'):
            try:
                root.bind(seq, lambda e: self.turn(-1))
            except tk.TclError:         # (no such key here)
                pass
        root.bind('<F5>', lambda e: self.reload() if str(self.b_refresh.cget('state')) != 'disabled' else None)
        root.bind('<Control-l>', lambda e: self.toggle_log() or 'break')
        root.bind('<Control-L>', lambda e: self.toggle_log() or 'break')
        root.bind('<Escape>', lambda e: self.toggle_log(False))
        root.bind_all('<FocusIn>', self.focused, add='+')
        root.bind_all('<MouseWheel>', self.wheel, add='+')

    def show_page(self, key, focus=False):
        """Show a page (its key in winlayout.PAGES; the 2.0 names mods/darklink/buttons work too). focus: put the
        keyboard focus on its first switch."""
        key = key if key in self.pages else layout.PAGE_FALLBACK.get(key, layout.PAGE_KEYS[0])
        if key != self.page:
            if self.page:
                self.pages[self.page].grid_remove()
            self.page = key
            self.pages[key].grid()
            self.pages[key].top()
            self.side.select(key)
        if focus and key in self.first:
            self.first[key].focus_set()
        return None

    def turn(self, d):
        keys = layout.PAGE_KEYS
        self.show_page(keys[(keys.index(self.page) + d) % len(keys)], focus=True)
        return 'break'

    def focused(self, e):
        """A switch got the keyboard focus: scroll it into view."""
        w = e.widget
        if not isinstance(w, tk.Misc) or not self.page:
            return
        page = self.pages[self.page]
        if str(w).startswith(str(page.body) + '.'):
            self.root.after_idle(lambda: page.see(w))

    def wheel(self, e):
        """The mouse wheel scrolls the page under the pointer (a list or the log scrolls itself)."""
        try:
            w = self.root.winfo_containing(e.x_root, e.y_root)
        except (tk.TclError, KeyError):
            return
        if w is None or not self.page or w.winfo_class() in ('Treeview', 'Text', 'Listbox'):
            return
        page = self.pages[self.page]
        if str(w) == str(page) or str(w).startswith(str(page) + '.'):
            page.wheel(e.delta)

    def toggle_log(self, show=None):
        shown = self.log_open
        show = not shown if show is None else show
        self.log_open = show
        if show and not shown:
            self.log_box.grid()
            self.log.see('end')
        elif not show and shown:
            self.log_box.grid_remove()
        self.b_log.config(text='Log ▾' if show else 'Log ▴')

    def copy_menu(self, event):
        """The copy chip in the band at the top: pick another copy, or go to the copies."""
        c = self.theme.c
        menu = tk.Menu(self.root, tearoff=0, bg=c['card'], fg=c['ink900'], activebackground=c['forest600'],
                       activeforeground=c['on_text'], font=self.theme.f['body'])
        picked = self.tree.selection()
        for n, copy in enumerate(self.copies):
            mark = '✓  ' if picked and picked[0] == str(n) else '     '
            menu.add_command(label=mark + copy.title(), command=lambda n=n: (self.tree.selection_set(str(n)),
                                                                             self.tree.see(str(n)), self.show_copy()))
        if self.copies:
            menu.add_separator()
        menu.add_command(label='Game copies page', command=lambda: self.show_page('copies', focus=True))
        menu.add_command(label='Add a copy...', command=self.add,
                         state='normal' if str(self.b_add.cget('state')) != 'disabled' else 'disabled')
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def reset_rows(self):
        """Every line of the button layout back to the button's own job."""
        self.loading = True
        for i in self.compact:
            self.inputs[i].current(options.OPTIONS[i]['start'])
        self.loading = False
        self.changed()

    def show_marks(self):
        """The marks in the list of pages, the gold dots of the button layout, and the copy in the top band."""
        v = self.values
        red = layout.clash_pages(options.clashes(v))
        for key in layout.SETTINGS_PAGES:
            self.side.badge(key, '!' if key in red else None, 'red')
        moved = False
        for i, row in self.compact.items():
            off = v[i] != options.OPTIONS[i]['start']
            row.set_moved(off)
            moved = moved or off
        if self.b_reset is not None:
            remap = options.INDEX.get('remap')
            on = remap is None or bool(v[remap])
            self.b_reset.state(['!disabled' if on and moved else 'disabled'])

    def show_chip(self, copy, st):
        if copy is None:
            self.header.set_copy('', 'No copy found · Add a copy...', 'idle')
            self.side.badge('copies', None)
            return
        if st['state'] == 'ok':
            text, dot = 'Installed', 'ok'
        elif st['action']:
            text, dot = CHIP.get(st['action'], st['action']), 'todo'
        else:
            text, dot = st['text'], 'idle'
        self.header.set_copy(copy.title(), text, dot)
        todo = sum(1 for s in self.stats if s['action'] and s['state'] != 'absent')
        if self.job:
            self.side.badge('copies', 'busy', 'gold')
        else:
            self.side.badge('copies', str(todo) if todo else None, 'gold')

    # ---- saying things ----

    def say(self, text):
        self.log.config(state='normal')
        self.log.insert('end', text + '\n')
        if int(self.log.index('end-1c').split('.')[0]) > LOG_LINES:
            self.log.delete('1.0', '%d.0' % (LOG_LINES // 3))
        self.log.see('end')
        self.log.config(state='disabled')

    def trouble(self, exc, value, tb):
        """An error in the window's own code: keep it, and show it."""
        text = ''.join(traceback.format_exception(exc, value, tb))
        try:
            os.makedirs(targets.config_dir(), exist_ok=True)
            with open(os.path.join(targets.config_dir(), 'window-errors.log'), 'a', encoding='utf-8') as f:
                f.write('%s\n%s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), text))
        except OSError:
            pass
        if hasattr(self, 'log_open'):
            self.toggle_log(True)
        messagebox.showerror(APP, 'Something went wrong in the window itself:\n\n%s' % text[-1200:],
                             parent=self.root)

    def error(self, text):
        self.toggle_log(True)
        messagebox.showerror(APP, text, parent=self.root)

    # ---- the copies of the game ----

    @staticmethod
    def status(copy):
        try:
            return targets.status(copy)
        except (OSError, ValueError, install.InstallError) as e:
            return dict(state='unread', rec=None, text='Cannot be read: %s' % e, action='', missing=[])

    def selected(self):
        """(the copy that is picked, how the mod stands in it), or (None, None)."""
        picked = self.tree.selection()
        n = int(picked[0]) if picked else -1
        return (self.copies[n], self.stats[n]) if 0 <= n < len(self.copies) else (None, None)

    def reload(self, pick=None, first=False):
        """Look at the copies of the game again."""
        self.looked = time.monotonic()
        if pick is None and self.selected()[0]:
            pick = self.selected()[0].path
        self.copies = targets.discover(self.config)
        self.stats = [self.status(c) for c in self.copies]
        # A Longshot game's settings file that got switches in the game (its OoT Mods tab) since this window
        # last wrote it: they are taken, and given to every copy.
        took = self.take_inis()
        if first:
            self.values = targets.start_values(self.config, self.copies, take=False)
            self.show_values()
        elif took:
            self.give(quiet=True)
        rows = [(os.path.normcase(c.path), c.title(), st['text'],
                 'ok' if st['state'] == 'ok' else 'todo' if st['action'] and st['state'] != 'absent' else '')
                for c, st in zip(self.copies, self.stats)]
        keys = [r[0] for r in rows]
        if rows != self.rows:           # (the list is made again only when it has something else to say)
            self.rows = rows
            self.tree.delete(*self.tree.get_children())
            for n, (_, title, text, tag) in enumerate(rows):
                self.tree.insert('', 'end', iid=str(n), values=(title, text), tags=(tag,))
        todo = [n for n, st in enumerate(self.stats) if st['action']]
        if pick and os.path.normcase(pick) in keys:
            n = keys.index(os.path.normcase(pick))
        else:
            n = todo[0] if todo else 0
        if self.copies and tuple(self.tree.selection()) != (str(n),):
            self.tree.selection_set(str(n))
            self.tree.see(str(n))
        have = {}
        for st in self.stats:
            parts = st['rec'].get('features') if isinstance(st['rec'], dict) else None
            if st['state'] not in ('absent', 'nofolder', 'unread') and isinstance(parts, dict):
                for part, there in parts.items():
                    have[part] = have.get(part, False) or bool(there)
        self.have = have
        self.show_copy()
        self.sync()
        self.check_tabs()

    def take_inis(self):
        """Take the switches a Longshot game's settings file got in the game since this window last wrote it or
        took it (targets.take_ini). Not while a change made here waits to be given, or a give has not reported
        back yet: the file this window just wrote is not recorded then, and would look changed in the game. True
        when the window's switches changed."""
        if self.pending or self.giving:
            return False
        try:
            took = targets.take_ini(self.config, self.copies)
        except OSError as e:
            self.say('The switches could not be taken from a game\'s settings file: %s' % e)
            return False
        if not took or took[0] == self.values:
            return False
        self.say('The switches were changed in the game (%s): taken from there, and given to every copy.' % took[1])
        self.values = took[0]
        self.show_values()
        return True

    def show_copy(self):
        """The buttons and the lists for the copy that is picked."""
        copy, st = self.selected()
        free = not self.job

        def state(on):
            return 'normal' if on and free else 'disabled'

        self.b_add.config(state=state(True))
        self.b_refresh.config(state=state(True))
        if self.job:
            self.bar.pack(side='right', padx=(self.px(8), 0), before=self.stage)
        else:
            self.bar.pack_forget()
        self.show_chip(copy, st)
        tab = copy is not None and copy.kind == 'hookshot' and copy.longshot() and targets.tab_tools()
        key = os.path.normcase(copy.path) if copy is not None else None
        if tab and (self.tab_work or (self.tabs.get(key) or {}).get('state') in targets.TAB_MISSING):
            self.b_tab.config(state=state(not self.tab_work), text=targets.tab_button(self.tabs.get(key)))
            self.b_tab.pack(side='bottom', anchor='w', before=self.detail)
        else:
            self.b_tab.pack_forget()
        if copy is None:
            for b in (self.b_act, self.b_fit, self.b_remove, self.b_forget, self.b_files):
                b.config(state='disabled')
            self.b_act.config(text='Install')
            self.detail.config(text='No copy of the game was found. "Add a copy..." takes a Hookshot, Longshot or '
                                    'ReLink game folder, or the data folder of an emulator (the emulator opens it '
                                    'from its File menu).')
            self.show_others(None)
            self.show_files(None)
            self.show_look(None)
            return
        self.b_act.config(text=st['action'] or 'Install', state=state(st['action']))
        self.b_fit.config(state=state(copy.kind == 'emulator'))
        self.b_remove.config(state=state(st['state'] not in ('absent', 'nofolder', 'unread')))
        self.b_forget.config(state=state(copy.by_hand))
        lines = [copy.path]
        if st['missing']:
            lines.append('Not in this version of the game, and left out: %s.' % ', '.join(st['missing']))
        if copy.kind == 'emulator' and st['state'] == 'ok':
            lines.append('The game starts with the mod the next time it is started in %s.' % copy.title())
        elif copy.kind == 'emulator' and st['state'] == 'refit':
            lines.append('Repair fits it to the version of the game that %s runs now.' % copy.title())
        elif copy.kind == 'hookshot' and st['action']:
            lines.append('%s builds the game again with %s (about a quarter of an hour).'
                         % (st['action'], copy.port.builder))
        lines += targets.port_notes(copy)
        if tab:
            if self.tab_work and self.tab_work[0] == key:
                lines.append('In-game tab: being added ... %s' % self.tab_work[1])
            else:
                lines.append(targets.tab_text(self.tabs.get(key)))
        self.detail.config(text='\n'.join(lines))
        self.show_others(copy)
        self.show_files(copy)
        self.show_look(copy)

    def show_others(self, copy):
        mods, bad, wrong = [], {}, ''
        if copy is not None:
            try:
                mods, bad = copy.mods(), copy.conflicts()
            except (OSError, install.InstallError) as e:
                wrong = str(e)
        key = (copy.path if copy else None, tuple(mods), tuple(sorted(bad.items())), wrong, bool(self.job))
        if key == self.others_key:      # (made again only when there is something else to show)
            return
        self.others_key = key
        for w in self.others_body.winfo_children():
            w.destroy()
        self.others_note.pack_forget()
        self.others.config(text='Other mods in %s' % copy.title() if copy else 'Other mods')
        c, px = self.theme.c, self.px
        if wrong or not mods:
            tk.Label(self.others_body, text='They cannot be read: %s' % wrong if wrong else 'None.' if copy else
                     'No copy is picked.', bg=c['card'], fg=c['clash_fg'] if wrong else c['ink600'],
                     font=self.theme.f['help'], anchor='w', justify='left').pack(fill='x', padx=px(14), pady=px(10))
        for n, (name, on) in enumerate(mods):
            var = tk.IntVar(value=1 if on else 0)
            row = ww.Row(self.others_body, self.theme, name, '')
            if n:
                tk.Frame(self.others_body, bg=c['sep'], height=1).pack(fill='x', padx=px(12))
            row.pack(fill='x')
            row.help.grid_remove()
            pill = ww.Pill(row.right, self.theme, var, command=lambda name=name, var=var: self.switch_mod(name, var))
            pill.pack(side='left')
            row.attach(pill)
            row.var = var                               # (kept alive with the row)
            row.state(['disabled' if self.job else '!disabled'])
        clashing = ['Turn off "%s": %s.' % (name, bad[name]) for name, on in mods if on and name in bad]
        if clashing:
            self.others_note.config(text='\n'.join(clashing), wraplength=px(560))
            self.others_note.pack(fill='x', padx=px(10), pady=(px(4), px(10)))

    def switch_mod(self, name, var):
        copy = self.selected()[0]
        if copy is None:
            return
        on = bool(var.get())
        try:
            if on and name in targets.look_companions(copy):     # (Nightmare: made on top of the look)
                problem = targets.companion_on_problem(copy, name)
                if problem and not messagebox.askokcancel(APP, '%s%s\n\nTurn "%s" on anyway?'
                                                          % (problem[:1].upper(), problem[1:], name),
                                                          parent=self.root):
                    self.show_copy()
                    return
                targets.look_put_first(copy)        # the look before it in Longshot's list of mods
            copy.switch(name, on)
        except (install.InstallError, OSError) as e:
            self.error(str(e))
        self.show_copy()

    def show_files(self, copy):
        now = None
        if copy is not None:
            try:
                now = targets.files_state(copy)
            except OSError:
                now = None
        self.files_now = now
        key = (copy.path if copy else None, now)
        if key != self.files_key:       # (a choice that is not applied yet stays as the player made it)
            self.files_key = key
            self.files_var.set('trees' if now is True else 'off' if now is None else 'n64')
        self.targets_box.config(text='Hookshot targets in %s' % copy.title() if copy else 'Hookshot targets')
        text = ('Wood takes the hookshot as on the N64: bridges, beams, large crates, the roofs of Kakariko, '
                'and every torch stand. A mod of game files that is made from your own game in about a minute, '
                'and used the next time the game starts.')
        if now == 'broken':
            text = 'The files are only half made: apply once more.'
        self.files_note.config(text=text)
        self.files_chips.state(['!disabled' if copy is not None and not self.job else 'disabled'])
        self.files_choice()

    def files_choice(self):
        copy = self.selected()[0]
        want = {key: value for key, value, _ in FILES}[self.files_var.get()]
        differs = self.files_now == 'broken' or want is not self.files_now
        self.b_files.config(state='normal' if copy is not None and differs and not self.job else 'disabled')

    def show_look(self, copy):
        now = None
        if copy is not None:
            try:
                now = targets.look_state(copy)
            except OSError:
                now = None
        self.look_now = now
        key = (copy.path if copy else None, repr(now))
        if key != self.look_key:        # (a choice that is not applied yet stays as the player made it)
            self.look_key = key
            made = now if isinstance(now, dict) else {}
            navi = made.get('navi', 'auto')
            if navi == ('red' if made.get('look') else 'game'):
                navi = 'auto'           # (what the stamp keeps is the colour that "as the look has it" gave)
            self.look_var.set(1 if made.get('look') else 0)
            self.navi_var.set(dict(NAVI).get(navi, NAVI[0][1]))
        self.look_box.config(text='Dark Link look in %s' % copy.title() if copy else 'Dark Link look')
        if now == 'broken':
            text = 'The look is only half made: apply once more, or remove it.'
        elif targets.look_outdated(now):
            text = ('Made by an older OoT Mods: %s, without his dark items and young Dark Link. Apply once more to '
                    'add them (a few minutes, from your own game).' % targets.look_text(now))
        elif now:
            text = ('Made: %s. The smoke around Link and the sword\'s red glow follow the switches under Effects. '
                    'A change here is made again from your own game in a few minutes.' % targets.look_text(now))
        else:
            text = ('Link as Dark Link: his model, gear, items, voice and red eyes, young Link too, with Navi in the '
                    'colour her page chooses. A mod of game files that is made from your own game in a few minutes, '
                    'and used the next time the game starts. The smoke and the sword\'s red glow under Effects need '
                    'the look.')
        self.look_note.config(text=text)
        made = isinstance(now, dict) and now.get('look')
        self.effects_need.config(text='' if made else 'these need Dark Link\'s look (above)')
        free = copy is not None and not self.job
        self.c_look.state(['!disabled' if free else 'disabled'])
        self.navi_box.state(['!disabled' if free else 'disabled'])
        for b in (self.b_look_off, self.b_navi_off):
            b.config(state='normal' if free and now is not None else 'disabled')
        self.look_choice()

    def look_want(self):
        """(the look on, Navi's choice) as the window shows them"""
        names = {text: key for key, text in NAVI}
        return bool(self.look_var.get()), names.get(self.navi_var.get(), 'auto')

    def look_choice(self):
        copy, now = self.selected()[0], self.look_now
        dark, navi = self.look_want()
        navi = navi if navi != 'auto' else 'red' if dark else 'game'
        if isinstance(now, dict):
            differs = (bool(now.get('look')) != dark or now.get('navi') != navi or
                       (dark and (now.get('aura'), now.get('glow')) != ('low', 'low')) or
                       (dark and targets.look_outdated(now)))
        else:
            differs = now == 'broken' or dark or navi != 'game'
        for b in (self.b_look, self.b_navi):
            b.config(state='normal' if copy is not None and differs and not self.job else 'disabled')
        made = 'nothing yet' if now is None else targets.look_text(now)
        if copy is None:
            text = 'No copy is picked: the look and Navi\'s colour are made into a copy of the game.'
        elif differs:
            want = 'nothing (Remove)' if not dark and navi == 'game' else targets.look_text(dict(look=dark, navi=navi))
            if want == made and targets.look_outdated(now):
                text = ('Made by an older OoT Mods: %s. Apply once more to add his dark items and young Dark Link.'
                        % made)
            else:
                text = 'Not applied yet: %s. Made now: %s.' % (want, made)
        else:
            text = 'Made now: %s.' % made
        self.navi_state.config(text=text)

    def apply_look(self):
        copy = self.selected()[0]
        if copy is None:
            return
        dark, navi = self.look_want()
        if not dark and navi in ('auto', 'game'):
            self.remove_look()
            return
        args = ['look', copy.path, '--dark', 'on' if dark else 'off', '--navi', navi]
        try:
            on = targets.mods_on(copy)          # (less those Longshot's own Mods menu turned off)
        except (OSError, install.InstallError):
            on = []
        replaced = [name for name in on if name in targets.look_superseded(copy)]
        misfit = [] if targets.look_fits_companions(dark, navi) else [
            name for name in on if name in targets.look_companions(copy)]
        if replaced:
            names = ' and '.join('"%s"' % n for n in replaced)
            if not messagebox.askokcancel(APP, 'The mod %s is on in %s. The look does what %s, and the two cannot be '
                                          'on together.\n\nTurn %s off? Nothing is deleted: the list of other mods '
                                          'can turn %s on again.' % (names, copy.title(), 'they do' if
                                                                     len(replaced) > 1 else 'it does',
                                                                     'them' if len(replaced) > 1 else 'it',
                                                                     'them' if len(replaced) > 1 else 'it'),
                                          parent=self.root):
                return
            args.append('--supersede')
        if misfit:
            many = len(misfit) > 1
            names = ' and '.join('"%s"' % n for n in misfit)
            if not messagebox.askokcancel(APP, 'The mod %s is on in %s. %s made on top of Dark Link\'s look with '
                                          'Navi in a colour, and a look made %s would leave %s without files %s '
                                          'needs.\n\nTurn %s off? Nothing is deleted: the list of other mods can '
                                          'turn %s on again once the look has Dark Link\'s look on and Navi in a '
                                          'colour.' % (names, copy.title(), 'They are' if many else 'It is',
                                                       "without Dark Link's look" if not dark else
                                                       "with Navi in the game's colour",
                                                       'them' if many else 'it', 'they' if many else 'it',
                                                       'them' if many else 'it', 'them' if many else 'it'),
                                          parent=self.root):
                return
            args.append('--companions-off')
        self.start('Making the look in %s' % copy.title(), copy, args)

    def remove_look(self):
        copy = self.selected()[0]
        if copy is None or self.look_now is None:
            return
        try:
            on = targets.mods_on(copy)
        except (OSError, install.InstallError):
            on = []
        # (a mod made on top of the look misses its files without it, unless a Dark Link mod it also works on is on)
        hang = [] if any(name in targets.LOOK_BASES for name in on) else [
            name for name in on if name in targets.look_companions(copy)]
        text = ('Remove Dark Link\'s look and Navi\'s colour from %s? Its folder goes to the Recycle Bin; Apply makes '
                'it again.' % copy.title())
        args = ['look', copy.path, '--off']
        if hang:
            many = len(hang) > 1
            text += ('\n\nThe mod %s is made on top of the look and is on: without the look parts of the game would '
                     'miss files %s needs, so %s is turned off as well. Nothing is deleted: the list of other mods '
                     'can turn %s on again.' % (' and '.join('"%s"' % n for n in hang), 'they' if many else 'it',
                                                'they are' if many else 'it', 'them' if many else 'it'))
            args.append('--companions-off')
        if not messagebox.askokcancel(APP, text, parent=self.root):
            return
        self.start('Removing the look from %s' % copy.title(), copy, args)

    # ---- the switches ----

    def show_values(self):
        self.loading = True
        for i, (o, v) in enumerate(zip(options.OPTIONS, self.values)):
            if o['kind'] in ('button', 'choice'):
                self.inputs[i].current(v)
            else:
                self.vars[i].set(v)
        self.loading = False
        self.sync()

    def read(self):
        out = []
        for o, var, w in zip(options.OPTIONS, self.vars, self.inputs):
            if o['kind'] == 'switch':
                out.append(1 if var.get() else 0)
            elif o['kind'] in ('button', 'choice'):
                out.append(max(0, w.current()))
            else:
                step = o.get('step', 1)
                v = o['least'] + int(round((float(var.get()) - o['least']) / step)) * step
                out.append(min(o['most'], max(o['least'], v)))
        return out

    def changed(self, i=None):
        """A switch was moved: show what follows from it, and save it a moment later."""
        if self.loading:
            return
        values = self.read()
        if i is not None and options.OPTIONS[i]['kind'] in ('button', 'choice'):
            self.inputs[i].selection_clear()            # (the choice is not left looking marked)
        if i is not None and options.OPTIONS[i]['kind'] == 'number':
            self.loading = True
            self.vars[i].set(values[i])                 # the slider stops only at whole steps
            self.loading = False
        if values == self.values:
            return
        self.values = values
        self.sync()
        if self.pending:
            self.root.after_cancel(self.pending)
        self.pending = self.root.after(DELAY, self.give)

    def sync(self):
        """Grey the switches that do nothing as things stand, and say what does not go together."""
        v = self.values
        lacking = []
        for i, o in enumerate(options.OPTIONS):
            absent = self.have.get(o['feature']) is False
            if absent and self.parents[i] is None:
                lacking.append(o['text'])
            off = absent or (self.parents[i] is not None and not v[self.parents[i]])
            for w in self.greyed[i]:
                w.state(['disabled' if off else '!disabled'])
            if self.row_of[i] is not None:
                self.row_of[i].set_missing(absent)
            if i in self.shown:
                self.shown[i].config(text=options.show_value(o, v[i]).replace('%', ' %'))
        self.clash.config(text='\n'.join(options.clashes(v)))
        notes = options.notes(v)
        if lacking:
            notes.append('Not in your version of the game: %s.' % ', '.join(lacking))
        self.note.config(text='\n'.join(notes))
        self.show_marks()

    def give(self, quiet=False):
        """Save the switches, and give them to every copy of the game and to the games that run now. quiet: say
        nothing about it when it goes well (the player changed nothing)."""
        if self.pending:
            self.root.after_cancel(self.pending)
            self.pending = None
        self.config.set_values(self.values)
        try:
            self.config.save()
        except OSError as e:
            self.say('The switches could not be saved: %s' % e)
        self.giving += 1
        self.todo.put(('give', list(self.values), list(self.copies), quiet))

    def starting(self):
        self.values = settings.defaults()
        self.show_values()
        self.give()

    def given(self, done, quiet, report=None):
        self.giving = max(0, self.giving - 1)
        report = report or {}
        if targets.record(self.config, report):     # the game settings files that hold the switches now
            try:
                self.config.save()
            except OSError as e:
                self.say('The switches could not be saved: %s' % e)
        self.live_pushed.update(report.get('pushed') or {})
        inis = [t[:-len(targets.INI_UNSAVED) - 2] for t in done if t.endswith(': ' + targets.INI_UNSAVED)]
        if inis:
            self.say('%s: %s.' % (', '.join(inis), targets.INI_UNSAVED[:1].upper() + targets.INI_UNSAVED[1:]))
        saved = [t.rpartition(': ')[0] for t in done if t.endswith(': saved')]
        live_ = [t.rpartition(': ')[0] for t in done if t.endswith(': changed in the running game')]
        failed = [t.rpartition(': ')[0] for t in done if t.endswith('could not be changed')]
        unsaved = [t[:-len(targets.UNSAVED) - 2] for t in done if t.endswith(': ' + targets.UNSAVED)]
        held = [t[:-len(targets.LATER) - 2] for t in done if t.endswith(': ' + targets.LATER)]
        if quiet and not failed and not unsaved:
            return
        parts = []
        if live_:
            parts.append('changed in the running game (%s)' % ', '.join(live_))
        if saved:
            parts.append('saved in %s' % ', '.join(saved))
        if held:
            parts.append('saved in %s once its game has closed' % ', '.join(held))
        if failed:
            parts.append('the running game could not be changed (%s)' % ', '.join(failed))
        if unsaved:
            parts.append('NOT saved in %s (is a file of the mod in use, or write-protected?)' % ', '.join(unsaved))
        text = 'Switches: ' + '; '.join(parts) if parts else \
            'Switches saved. No copy of the game has the mod yet: it is installed with them.'
        if not self.job:
            self.stage.config(text=text)

    # ---- what the buttons do ----

    def act(self):
        copy, st = self.selected()
        if copy is None or not st['action']:
            return
        command = cli.COMMAND[st['action']]
        if copy.kind == 'hookshot':
            what = ('%s builds %s again from the code it keeps, with the mod in it.' % (copy.port.builder, copy.title())
                    if command == 'build' else
                    'The mod goes into the code that %s is built from, and %s then builds the game again.'
                    % (copy.title(), copy.port.builder))
            if not messagebox.askokcancel(APP, '%s %s' % (what, QUARTER), parent=self.root):
                return
        elif not self.clear_way(copy):
            return
        self.start(DOING[st['action']] % copy.title(), copy, [command, copy.path])

    def clear_way(self, copy):
        """Before the mod goes into an emulator: offer to turn off the mods that get in its way. False when the
        player calls the whole thing off."""
        try:
            bad = copy.conflicts()
            clashing = [name for name, on in copy.mods() if on and name in bad]
        except (OSError, install.InstallError):
            return True
        if not clashing:
            return True
        answer = messagebox.askyesnocancel(
            APP, '%s\n\nTurn %s off first? Nothing is deleted: a mod that is off can be turned on again here.'
            % ('\n'.join('"%s" gets in the way of this mod: %s.' % (name, bad[name]) for name in clashing),
               'it' if len(clashing) == 1 else 'them'), parent=self.root)
        if answer is None:
            return False
        if answer:
            try:
                for name in clashing:
                    copy.switch(name, False)
            except (install.InstallError, OSError) as e:
                self.error(str(e))
                return False
        return True

    def fit(self):
        copy = self.selected()[0]
        if copy is None or copy.kind != 'emulator' or not self.clear_way(copy):
            return
        path = self.ask_dump()
        if path:
            self.start('Fitting the mod in %s to your game dump' % copy.title(), copy,
                       ['install', copy.path, '--game', path])

    def ask_dump(self):
        folder = os.path.dirname(self.config.source) if self.config.source else ''
        path = filedialog.askopenfilename(parent=self.root, title='Your dump of the game', filetypes=DUMPS,
                                          initialdir=folder if os.path.isdir(folder) else None)
        return os.path.normpath(path) if path else ''

    def remove(self):
        copy = self.selected()[0]
        if copy is None:
            return
        text = 'Take the mod out of %s?' % copy.title()
        if copy.kind == 'hookshot':
            text += ' %s then builds the game again without it. %s' % (copy.port.builder, QUARTER)
        if messagebox.askokcancel(APP, text, parent=self.root):
            self.start('Removing the mod from %s' % copy.title(), copy, ['remove', copy.path])

    def add(self):
        folder = filedialog.askdirectory(parent=self.root, mustexist=True,
                                         title='A Hookshot, Longshot or ReLink game folder, or the data folder of an '
                                               'emulator')
        if not folder:
            return
        try:
            copy = targets.add_copy(self.config, os.path.normpath(folder))
        except (install.InstallError, OSError) as e:
            self.error(str(e))
            return
        self.reload(pick=copy.path)

    def forget(self):
        copy = self.selected()[0]
        if copy is not None and targets.forget_copy(self.config, copy):
            self.say('%s is out of the list. Nothing in its folder was changed.' % copy.title())
            self.reload()

    def apply_files(self):
        copy = self.selected()[0]
        if copy is None:
            return
        want = self.files_var.get()
        if want == 'off':
            self.start('Removing the hookshot targets from %s' % copy.title(), copy, ['files', copy.path, '--off'])
        else:
            self.start('Making the hookshot targets in %s' % copy.title(), copy,
                       ['files', copy.path] + (['--trees'] if want == 'trees' else []))

    # ---- a job ----

    def start(self, title, copy, args):
        """Run a job as the command line does it, and show how it goes."""
        if self.job:
            return
        if self.tab_work:
            self.error('The in-game tab is being added. Wait until that is done.')
            return
        if self.pending:
            self.give()                 # the job installs with the switches as they are now
        cmd = [job_python(), os.path.join(HERE, 'install.py'), '--raw'] + args
        try:
            with self.files:            # (no switches are being written to this copy now, and none will be)
                proc = subprocess.Popen(cmd, cwd=HERE, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                        stderr=subprocess.STDOUT, creationflags=NO_WINDOW)
                self.held.add(os.path.normcase(copy.path))
        except OSError as e:
            self.error('The job could not be started: %s' % e)
            return
        self.job = dict(proc=proc, title=title, copy=copy, args=args, mark='', said=[])
        threading.Thread(target=self.read_job, args=(proc,), daemon=True).start()
        self.say(title + ' ...')
        self.toggle_log(True)
        self.stage.config(text=title)
        self.bar_show(None)
        self.show_copy()

    def read_job(self, proc):
        """(a thread of its own) Pass on what the job says, and how it ended."""
        for raw in proc.stdout:
            self.news.put(('line', proc, raw.decode('utf-8', 'replace').rstrip('\r\n')))
        self.news.put(('done', proc, proc.wait()))

    def bar_show(self, part):
        """The progress bar: a part of the way (0 to 1), or None for 'busy'."""
        if part is None:
            if str(self.bar.cget('mode')) != 'indeterminate':
                self.bar.config(mode='indeterminate')
                self.bar.start(30)
        else:
            if str(self.bar.cget('mode')) != 'determinate':
                self.bar.stop()
                self.bar.config(mode='determinate')
            self.bar.config(value=part * 1000)

    def job_line(self, line):
        job = self.job
        if line.startswith('@@'):
            got = targets.progress_of(line)
            if got is None:
                if line[2:].strip() in ('ask', 'game', 'error'):    # why the job stopped: the text follows
                    job['mark'] = line[2:].strip()
            elif got[0] == 'stage':
                self.stage.config(text='%s: %s' % (job['title'], got[1]))
                self.bar_show(None)
                self.say('  ' + got[1])
            else:
                self.bar_show(got[1])
            return
        if job['mark']:
            job['said'].append(line)
            if job['mark'] != 'error':
                return                  # (asked in a window of its own)
        self.say(line)

    def job_done(self, code):
        job, self.job = self.job, None
        with self.files:
            self.held.discard(os.path.normcase(job['copy'].path))
        self.bar.stop()
        self.bar.config(mode='determinate', value=0)
        self.stage.config(text='')
        text = '\n'.join(job['said']).strip()
        again = None
        if code == 0:
            self.say('Done.')
        elif code == cli.ASK and job['mark'] == 'ask':
            if messagebox.askyesno(APP, text[:1].upper() + text[1:] + '\n\nBuild the game with the builder on this '
                                   'PC?', parent=self.root):
                again = job['args'] + ['--other-builder']
        elif code == cli.NEED_GAME and job['mark'] == 'game':
            messagebox.showinfo(APP, text[:1].upper() + text[1:] + '\n\nChoose your dump of the game in the next '
                                'window.', parent=self.root)
            path = self.ask_dump()
            if path:
                again = job['args'] + ['--game', path]
        elif job['args'][:1] == ['look'] and '--companions-off' not in job['args'] and '(companions off)' in text:
            # (a mod made on top of the look does not fit it in a way the window could not see before: its files)
            said = text.replace(' (companions off)', '')
            if messagebox.askyesno(APP, said[:1].upper() + said[1:] + '\n\nTurn it off and go on? Nothing is '
                                   'deleted: the list of other mods can turn it on again.', parent=self.root):
                again = job['args'] + ['--companions-off']
        else:
            self.error('%s did not work.\n\n%s' % (job['title'], text[:1].upper() + text[1:] if text else
                                                  'The lines at the bottom of the window say more.'))
        if again:
            self.start(job['title'], job['copy'], again)
            return
        if code:
            self.say('Not done.')
        self.config = targets.Config()      # the job may have written to the settings
        self.reload()
        self.give(quiet=True)               # the switches as they are now, into what the job made

    # ---- the OoT Mods tab in Longshot's own menu (retab.py, in a thread of its own) ----

    def check_tabs(self):
        """Ask retab.py how the in-game tab stands in each Longshot copy."""
        longs = targets.longshots(self.copies) if targets.tab_tools() else []
        if not longs:
            return
        if self.tab_busy:
            self.tab_again = True
            return
        self.tab_busy = True
        threading.Thread(target=self.tab_thread, args=(longs, self.config.tab_root), daemon=True).start()

    def tab_thread(self, longs, root):
        for copy in longs:
            try:
                st = targets.tab_status(copy, root)
            except Exception as e:      # (the thread always says that it is done)
                st = dict(state='unknown', tag=None, dll_sha256=None, message=str(e))
            self.news.put(('tab', os.path.normcase(copy.path), st))
        self.news.put(('tabs done',))

    def add_tab(self):
        copy = self.selected()[0]
        if copy is None or self.job or self.tab_work or self.tab_busy:
            return
        if copy.running():
            self.error('The game in %s is running: close it first.' % copy.path)
            return
        if not messagebox.askokcancel(APP, 'Build the OoT Mods tab for the version of Longshot in %s and put it into '
                                      'the game (its renderer, bin\\longshot_vk.dll, is replaced; Longshot\'s own '
                                      'one is kept)? The switches stay as they are. The game must stay closed '
                                      'meanwhile.' % copy.title(), parent=self.root):
            return
        self.tab_busy = True
        self.tab_work = (os.path.normcase(copy.path), 'starting')
        self.say('Adding the in-game tab to %s ...' % copy.title())
        threading.Thread(target=self.tab_add_thread, args=(copy, self.config.tab_root), daemon=True).start()
        self.show_copy()

    def tab_add_thread(self, copy, root):
        try:
            code, last = targets.run_retab('add', copy, root, log=lambda line: self.news.put(('tab line', line)))
        except Exception as e:          # (the thread always says that it is done)
            code, last = 1, str(e)
        self.news.put(('tab added', os.path.normcase(copy.path), code, last))

    def tab_news(self, item):
        if item[0] == 'tab':
            self.tabs[item[1]] = item[2]
        elif item[0] == 'tabs done':
            self.tab_busy = False
            if self.tab_again:
                self.tab_again = False
                self.check_tabs()
        elif item[0] == 'tab line':
            if self.tab_work:
                self.tab_work = (self.tab_work[0], item[1])
            self.say('  ' + item[1])
            if not self.job:
                self.stage.config(text='In-game tab: %s' % item[1])
        elif item[0] == 'tab added':
            self.tab_busy, self.tab_work = False, None
            self.tabs.pop(item[1], None)
            self.say('Done.' if item[2] == 0 else 'Not done: %s' % (item[3] or 'retab.py ended with code %s'
                                                                     % item[2]))
            if not self.job:
                self.stage.config(text='In-game tab: %s' % (item[3] or ('done' if item[2] == 0 else 'not done')))
            self.check_tabs()
        self.show_copy()

    # ---- the running games ----

    def watch(self, programs):
        """(a thread of its own) Look at the running games every two seconds, and write the switches to the
        copies and to the running games when the window asks. Whatever reads or writes a running game happens
        here, one thing at a time."""
        games = live.Live(programs)
        while True:
            try:
                what = self.todo.get(timeout=POLL)
            except queue.Empty:
                what = ('look', False)
            if what[0] == 'stop':
                return
            try:
                if what[0] == 'give':
                    report = {}
                    with self.files:
                        done = targets.spread_values(what[2], what[1], games, set(self.held), report)
                    self.news.put(('given', done, what[3], report))
                else:
                    self.news.put(('games', games.poll(deep=what[1])))
            except Exception:           # (the thread lives on: the next look may go well)
                self.news.put(('trouble', traceback.format_exc()))
                if what[0] == 'give':   # (the window counts the gives that have not reported back)
                    self.news.put(('given', [], True, {}))

    def show_games(self, found):
        if not live.WINDOWS:
            text = 'Running games are only looked into on Windows. Changes are used the next time a game starts.'
        elif not found:
            text = 'No game. Changes are used the next time a game starts.'
        else:
            text = '\n'.join(r.text() for r in found)
        self.live.config(text=text)
        self.live_dot.itemconfig('dot', fill='#6FCF7F' if found else '#5E7A68')
        if any(r.kind == 'emulator' and not r.found() and not r.error for r in found):
            self.b_deep.config(state='normal')
            self.b_deep.pack(side='right', anchor='n', before=self.stage)
        else:
            self.b_deep.pack_forget()
        self.take_live(found)
        now = sorted((r.pid, r.found()) for r in found)
        if now != self.running:         # a game started or ended: is it a copy that is not in the list yet?
            self.running = now
            if targets.adopt_running(self.config, found):
                self.reload()
        pids = {r.pid for r in found if r.kind == 'hookshot'}
        if self.port_pids - pids:
            # A port's game closed: the files it kept to itself while it ran (a held Longshot copy's kept module,
            # image.bin and settings file) get the switches now. First what its OoT Mods tab saved since the last
            # look (the last change before quitting, or every change when its memory could not be read). Files
            # that have the switches already are left alone.
            self.take_inis()
            self.give(quiet=True)
        self.port_pids = pids

    def take_live(self, found):
        """A running Longshot game whose switches changed by themselves (the OoT Mods tab in its menu, or the
        tab's push at start): take them, and give them to the other copies."""
        alive = set()
        for r in found:
            if r.port is not ports.LONGSHOT or not r.found() or not r.count:
                continue
            alive.add(r.pid)
            before = self.live_seen.get(r.pid, r.started)
            now = list(r.opt)
            take = targets.live_take(before, self.live_pushed.get(r.pid), now, self.values)
            self.live_seen[r.pid] = now
            if take is None:
                continue
            # Only the switches the tab changed: a change made here and not given yet stays.
            values = targets.live_merge(before, take, self.values)
            if values == self.values:
                continue
            self.values = values
            self.show_values()
            self.say('The switches were changed in %s (its OoT Mods tab): taken, and given to every copy.'
                     % r.label())
            if not self.pending:                        # (a change waiting here is given with them)
                self.give(quiet=True)
        for pid in [p for p in self.live_seen if p not in alive]:
            del self.live_seen[pid]
        for pid in [p for p in self.live_pushed if p not in alive]:
            del self.live_pushed[pid]

    def deep(self):
        self.b_deep.config(state='disabled')
        self.live.config(text='Searching the memory of the running emulator. This takes some seconds ...')
        self.todo.put(('look', True))

    def tick(self):
        """Take what the threads have to say."""
        try:
            while True:
                item = self.news.get_nowait()
                if item[0] == 'line':
                    if self.job and item[1] is self.job['proc']:
                        self.job_line(item[2])
                elif item[0] == 'done':
                    if self.job and item[1] is self.job['proc']:
                        self.job_done(item[2])
                elif item[0] == 'given':
                    self.given(*item[1:])
                elif item[0].startswith('tab'):
                    self.tab_news(item)
                elif item[0] == 'games':
                    self.show_games(item[1])
                elif item[1] != self.griped:
                    self.griped = item[1]
                    self.say(item[1])
        except queue.Empty:
            pass
        finally:
            self.root.after(TICK, self.tick)

    def front(self, event):
        """The window comes to the front: the copies may have changed meanwhile."""
        if event.widget is self.root and not self.job and time.monotonic() - self.looked > REFRESH:
            self.reload()

    def close(self):
        if self.job:
            messagebox.showinfo(APP, '%s is still going on. The window stays open until that is done: stopping in '
                                'the middle could leave the game half built.' % self.job['title'], parent=self.root)
            return
        if self.tab_work:
            messagebox.showinfo(APP, 'The in-game tab is still being added. The window stays open until that is done '
                                'and says whether it went in; keep the game closed meanwhile.', parent=self.root)
            return
        if self.pending:
            self.give()
        self.todo.put(('stop',))
        self.root.destroy()


def main():
    if os.name == 'nt':
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)      # sharp text on a scaled screen
        except (AttributeError, OSError):
            try:
                ctypes.windll.user32.SetProcessDPIAware()       # (Windows 7 and 8)
            except (AttributeError, OSError):
                pass
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('RickyZPR.OoTMods')
        except (AttributeError, OSError):
            pass
    root = tk.Tk()
    app = App(root)
    root.mainloop()
    app.watcher.join(10)                # (it may still be writing the last change)


if __name__ == '__main__':
    main()
