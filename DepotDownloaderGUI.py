# -*- coding: utf-8 -*-
"""
DepotDownloader 图形界面 (v1.0)
- 覆盖 DepotDownloader v3.4.0 全部命令行参数
- 每个参数均有中文说明（界面内 + "参数速查"页）
- 实时显示下载日志，可向进程输入 2FA 验证码
"""
import os
import sys
import json
import struct
import glob
import subprocess
import threading
import time
import tkinter as tk
from collections import deque
from tkinter import ttk, filedialog, messagebox

try:
    import psutil
except Exception:  # 极端情况下没装 psutil，速率显示会退化
    psutil = None

APP_TITLE = "DepotDownloader 图形界面 v2.3"
RELEASE_API = "https://api.github.com/repos/SteamRE/DepotDownloader/releases/latest"
RELEASE_PAGE = "https://github.com/SteamRE/DepotDownloader/releases/latest"
DL_MIRRORS = ("https://ghfast.top/", "https://gh-proxy.com/")
FONT = ("Microsoft YaHei UI", 9)
FONT_BOLD = ("Microsoft YaHei UI", 9, "bold")
FONT_DESC = ("Microsoft YaHei UI", 8)
FONT_MONO = ("Consolas", 9)

# ---------------- 参数说明（唯一数据源：界面与速查表共用） ----------------
HELP = {
    "app": ("AppID", "要下载的程序（游戏/软件）在 Steam 上的 AppID，就是商店页链接 steamdb.info/app/<数字> 里的数字。必填（除非只查版本）。"),
    "depot": ("DepotID", "要单独下载的仓库编号。游戏通常由多个 depot 组成（如本体、DLC、语言包、启动器）。留空表示按 App 下载全部默认 depot。"),
    "manifest": ("ManifestID", "指定下载某个历史版本的清单 ID（例如回滚旧版本）。必须配合 -depot 使用；不填则下载当前分支的最新版本。"),
    "branch": ("分支名", "下载哪个分支，默认 public（正式版）。测试版常见 beta、public-beta、previous 等。"),
    "branchpassword": ("分支密码", "私有/加密分支的访问密码，普通分支不需要填。"),
    "all_platforms": ("全部平台", "按 App 下载时，把所有平台（Windows/macOS/Linux）的 depot 都下下来，而不只是当前系统。体积会明显变大。"),
    "all_archs": ("全部架构", "按 App 下载时，把 32 位和 64 位架构的 depot 都下载。"),
    "os": ("目标系统", "按哪个操作系统选取 depot：windows / macos / linux。留空=当前运行的系统。"),
    "osarch": ("目标架构", "按 32 或 64 位选取 depot。留空=本机架构。"),
    "all_languages": ("全部语言", "按 App 下载时，把所有语言版本都下载（含配音/字幕包），体积最大。"),
    "language": ("语言", "按哪个语言选取 depot，官方默认 english。简体中文填 schinese，繁体填 tchinese。"),
    "lowviolence": ("低暴力版", "下载德国等地区使用的“低暴力”版本 depot（部分游戏才有）。"),
    "ugc": ("UGC ID", "创意工坊物品的内部 UGC 编号，用于直接下载某个工坊物品。"),
    "pubfile": ("PublishedFileID", "创意工坊物品页面链接里的 id= 数字，工具会自动换算成 UGC ID。"),
    "username": ("Steam 用户名", "下载需要登录的内容（如已购游戏）时填。公开内容可留空，工具会用匿名方式登录。"),
    "password": ("Steam 密码", "账号密码。留空则运行时在控制台提示输入。注意：会以明文出现在命令行里。"),
    "remember_password": ("记住密码", "登录成功后把密码记在本机 Steam 凭据里，下次同一账号免输入。"),
    "qr": ("扫码登录", "不输入账号密码，直接在窗口里显示二维码，用手机 Steam App 扫码登录。"),
    "no_mobile": ("不用手机确认", "登录时优先让你手动输入 2FA 验证码，而不是往手机 App 推送确认。"),
    "dir": ("下载目录", "文件保存到哪个文件夹。留空=工具自己所在目录。注意：预分配会先按总大小占满磁盘。"),
    "filelist": ("文件清单", "只下载清单里列出的文件：文本文件，一行一个路径。行首加 regex: 表示按正则匹配。"),
    "validate": ("校验已下载文件", "对已存在的文件做 SHA1 校验，只补缺失/损坏的块。断点续传/修复时用，速度会慢一些。"),
    "manifest_only": ("只下清单", "只下载人类可读的 manifest 清单文件，不下载游戏内容。用于查版本号、文件列表。"),
    "cellid": ("服务器地区 ID", "强制指定内容服务器所在区域编号（如 47=上海一带）。用于避开慢的 CDN 节点。"),
    "max_downloads": ("并发块数", "同时下载的分块数量，官方默认 8。调大可提升速度（实测 64 并发能跑满千兆以上），但吃内存和磁盘 IO。"),
    "loginid": ("登录 ID", "32 位整数，同时开多个 DepotDownloader 实例时必须各自不同，避免 Steam 会话互相踢下线。"),
    "use_lancache": ("走局域网缓存", "强制通过局域网里的 Lancache 缓存服务器下载（网吧/多人环境用），家庭网络一般不需要。"),
    "debug": ("调试日志", "输出更详细的调试信息，排查登录/CDN 问题时用。"),
}

DOWNLOAD_KEYS = ["app", "depot", "manifest", "branch", "branchpassword",
                 "all_platforms", "all_archs", "os", "osarch", "all_languages",
                 "language", "lowviolence", "ugc", "pubfile", "username",
                 "password", "remember_password", "qr", "no_mobile", "dir",
                 "filelist", "validate", "manifest_only", "cellid",
                 "max_downloads", "loginid", "use_lancache", "debug"]


def base_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


CONFIG_KEYS = [k for k in DOWNLOAD_KEYS if k != "password"]


# ---------------- 从本机 Steam 缓存读取“安装文件夹名”（installdir） ----------------
def steam_root():
    """定位 Steam 安装目录（注册表优先，其次常见路径）。"""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            p, _ = winreg.QueryValueEx(k, "SteamPath")
            if p and os.path.isdir(p):
                return os.path.normpath(p)
    except Exception:
        pass
    cands = [r"C:\Program Files (x86)\Steam", r"C:\Program Files\Steam"]
    for letter in "CDEFGHIJK":
        for sub in ("Steam", "Games\\Steam", "SteamLibrary"):
            cands.append(f"{letter}:\\{sub}")
    for d in cands:
        if os.path.isdir(os.path.join(d, "appcache")):
            return d
    return None


def _appinfo_strings(d):
    """解析分片里的字符串表（appinfo 开头，连续的 null 结尾字符串）。"""
    st = d.find(b"appinfo\x00")
    if st < 0:
        return None
    i, table = st, []
    while i < len(d):
        j = d.find(b"\x00", i)
        if j < 0:
            break
        s = d[i:j]
        if not s or any(c < 32 or c > 126 for c in s):
            break
        table.append(s.decode("latin1"))
        i = j + 1
    return table


def _scan_appinfo_shard(path):
    """扫描一个 appinfo_XX.vdf 分片，返回 {appid: installdir}。"""
    d = open(path, "rb").read()
    table = _appinfo_strings(d)
    if not table or "appid" not in table or "installdir" not in table:
        return {}
    i_app = table.index("appid")
    i_ins = table.index("installdir")
    pat_app = b"\x02" + struct.pack("<I", i_app)   # appid 是 int32 值
    pat_ins = b"\x01" + struct.pack("<I", i_ins)   # installdir 是字符串值
    res, pos, cur = {}, 0, None
    while True:
        pa = d.find(pat_app, pos)
        pi = d.find(pat_ins, pos)
        if pa < 0 and pi < 0:
            break
        if pa >= 0 and (pi < 0 or pa < pi):
            cur = struct.unpack("<I", d[pa + 5:pa + 9])[0]
            pos = pa + 9
            continue
        j = d.find(b"\x00", pi + 5)
        val = d[pi + 5:j]
        if cur is not None and val and all(32 <= c <= 126 for c in val):
            res.setdefault(cur, val.decode("latin1"))
        pos = pi + 5
    return res


_INSTALLDIR_MAP = {}
_INSTALLDIR_MAP_LOCK = threading.Lock()


def steam_installdir_map():
    with _INSTALLDIR_MAP_LOCK:
        if _INSTALLDIR_MAP:
            return _INSTALLDIR_MAP
        root = steam_root()
        if not root:
            return _INSTALLDIR_MAP
        shards = glob.glob(os.path.join(root, "appcache", "appinfo", "*.vdf"))
        for f in shards:
            try:
                _INSTALLDIR_MAP.update(_scan_appinfo_shard(f))
            except Exception:
                continue
        return _INSTALLDIR_MAP


def steam_installdir(appid):
    """查某个 AppID 对应的 steamapps\\common\\ 目录名；查不到返回 None。"""
    return steam_installdir_map().get(int(appid))


def config_path():
    p1 = os.path.join(base_dir(), "DepotDownloaderGUI.json")
    try:
        if os.path.exists(p1) or os.access(base_dir(), os.W_OK):
            return p1
    except Exception:
        pass
    d = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "DepotDownloaderGUI")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "DepotDownloaderGUI.json")


CONFIG_PATH = config_path()


class ToolTip:
    def __init__(self, widget, text):
        self.widget = widget
        self.text = text
        self.tip = None
        widget.bind("<Enter>", self.show, add="+")
        widget.bind("<Leave>", self.hide, add="+")

    def show(self, _=None):
        if self.tip:
            return
        x = self.widget.winfo_rootx() + 12
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        self.tip = tk.Toplevel(self.widget)
        self.tip.wm_overrideredirect(True)
        self.tip.wm_geometry(f"+{x}+{y}")
        tk.Label(self.tip, text=self.text, justify="left", background="#ffffe0",
                 relief="solid", borderwidth=1, font=FONT_DESC,
                 wraplength=380).pack(ipadx=4, ipady=2)

    def hide(self, _=None):
        if self.tip:
            self.tip.destroy()
            self.tip = None


class SpeedMeter(threading.Thread):
    """按 0.5 秒采样本机网卡的接收字节数，算出 MB/s 与 Mbps。"""

    def __init__(self, on_sample=None, interval=0.5, pid_getter=None):
        super().__init__(daemon=True)
        self.interval = interval
        self.on_sample = on_sample
        self.pid_getter = pid_getter
        self._stop = threading.Event()
        self.nic = None
        self.mb_s = 0.0
        self.mbps = 0.0
        self.peak_mb = 0.0
        self.samples = deque(maxlen=60)
        self.total_bytes = 0
        self.elapsed = 0.0
        self.conns = 0          # 当前实际并发（DD 进程已建立的 TCP 连接数）
        self.peak_conns = 0

    def _count_conns(self):
        """数 DD 进程当前已建立的外部 TCP 连接，等价于实际并发块数。"""
        if not (psutil and self.pid_getter):
            return 0
        try:
            pid = self.pid_getter()
            if not pid:
                return 0
            n = 0
            for c in psutil.Process(pid).net_connections(kind="tcp"):
                if getattr(c, "status", "") == psutil.CONN_ESTABLISHED and getattr(c, "raddr", None):
                    n += 1
            return n
        except Exception:
            return 0

    @staticmethod
    def pick_nic():
        if not psutil:
            return None
        try:
            addrs = psutil.net_if_addrs()
            for name, items in addrs.items():
                for a in items:
                    if getattr(a, "family", None) == 2 and str(a.address).startswith("192.168."):
                        return name
            io = psutil.net_io_counters(pernic=True)
            skip = ("loopback", "vethernet", "isatap", "teredo", "bluetooth", "wan miniport")
            cand = {n: v.bytes_recv + v.bytes_sent for n, v in io.items()
                    if not any(s in n.lower() for s in skip)}
            return max(cand, key=cand.get) if cand else None
        except Exception:
            return None

    def run(self):
        if not psutil:
            return
        try:
            io = psutil.net_io_counters(pernic=True)
            self.nic = self.pick_nic()
            if not self.nic or self.nic not in io:
                return
            prev = io[self.nic].bytes_recv
            prev_t = time.monotonic()
            while not self._stop.is_set():
                self._stop.wait(self.interval)
                cur = psutil.net_io_counters(pernic=True)[self.nic].bytes_recv
                now = time.monotonic()
                dt = now - prev_t
                if dt <= 0:
                    continue
                delta = cur - prev if cur >= prev else 0
                prev, prev_t = cur, now
                self.total_bytes += delta
                self.elapsed += dt
                self.mb_s = delta / dt / 1e6
                self.mbps = self.mb_s * 8
                self.peak_mb = max(self.peak_mb, self.mb_s)
                self.samples.append(self.mb_s)
                self.conns = self._count_conns()
                self.peak_conns = max(self.peak_conns, self.conns)
                if self.on_sample:
                    try:
                        self.on_sample(self.mb_s, self.mbps)
                    except Exception:
                        pass
        except Exception:
            pass

    def stop_meter(self):
        self._stop.set()

    @property
    def avg_mb(self):
        return (self.total_bytes / self.elapsed / 1e6) if self.elapsed > 0 else 0.0


class App:
    def __init__(self, root):
        self.root = root
        self.proc = None
        self.reader_thread = None
        self.vars = {}
        self.widgets = {}
        self.log_lines = 0
        self.meter = None
        self._help_labels = []

        root.title(APP_TITLE)
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        w, h = max(1100, min(1500, sw - 80)), max(700, min(980, sh - 120))
        root.geometry(f"{w}x{h}")
        root.minsize(1000, 680)

        style = ttk.Style()
        try:
            style.theme_use("vista")
        except tk.TclError:
            pass
        style.configure(".", font=FONT)
        style.configure("TLabelframe.Label", font=FONT_BOLD)

        self.build_toolbar()
        self.build_body()
        self._collect_help_labels(self.page_main)
        self.load_config()
        self._apply_help_visibility(save=False)
        self.refresh_command()
        self.set_status("就绪")

        root.protocol("WM_DELETE_WINDOW", self.on_close)

    # ---------------- 顶部：DD 路径 ----------------
    def build_toolbar(self):
        bar = ttk.Frame(self.root, padding=(10, 8, 10, 2))
        bar.pack(fill="x")
        ttk.Label(bar, text="DepotDownloader 程序：", font=FONT_BOLD).pack(side="left")
        self.dd_path_var = tk.StringVar()
        ent = ttk.Entry(bar, textvariable=self.dd_path_var, font=FONT)
        ent.pack(side="left", fill="x", expand=True, padx=4)
        self.dd_entry = ent
        ttk.Button(bar, text="浏览…", command=self.pick_dd).pack(side="left")
        ttk.Button(bar, text="查看版本", command=self.show_version).pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="检查更新", command=self.check_update).pack(side="left", padx=(6, 0))
        self.show_help_var = tk.BooleanVar(value=False)
        self.help_cb = ttk.Checkbutton(bar, text="显示详细说明", variable=self.show_help_var,
                                       command=self._apply_help_visibility)
        self.help_cb.pack(side="left", padx=(10, 0))
        ToolTip(self.help_cb, "勾上：每个输入框下面显示整段中文说明（窗口会变长）；不勾：只留字段，鼠标悬停仍能看到说明。")

    def pick_dd(self):
        p = filedialog.askopenfilename(title="选择 DepotDownloader.exe",
                                       filetypes=[("DepotDownloader", "DepotDownloader.exe"), ("可执行文件", "*.exe")])
        if p:
            self.dd_path_var.set(p)
            self.save_config()

    def guess_dd(self):
        cands = [
            os.path.join(base_dir(), "DepotDownloader.exe"),
            r"D:\Tools\DepotDownloader\DepotDownloader.exe",
        ]
        for c in cands:
            if os.path.isfile(c):
                return c
        return ""

    # ---------------- 主体 ----------------
    def build_body(self):
        nb = ttk.Notebook(self.root)
        nb.pack(fill="both", expand=True, padx=10, pady=4)
        self.nb = nb

        self.page_main = ttk.Frame(nb)
        nb.add(self.page_main, text="  下载设置  ")
        self.build_main_page(self.page_main)

        self.page_help = ttk.Frame(nb)
        nb.add(self.page_help, text="  参数速查  ")
        self.build_help_page(self.page_help)

        nb.select(self.page_main)

    def build_main_page(self, parent):
        # 上部：可滚动的参数区（权重 3），下部：命令 + 日志（权重 2）
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(0, weight=1)
        parent.rowconfigure(1, weight=0, minsize=172)

        top = ttk.Frame(parent)
        top.grid(row=0, column=0, sticky="nsew")

        canvas = tk.Canvas(top, highlightthickness=0)
        vsb = ttk.Scrollbar(top, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        inner = ttk.Frame(canvas, padding=(6, 4))
        win = canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win, width=e.width))

        def wheel(e):
            canvas.yview_scroll(int(-1 * (e.delta / 120)), "units")
        for w in (canvas, inner):
            w.bind("<MouseWheel>", wheel)
        canvas.bind("<Enter>", lambda e: canvas.bind_all("<MouseWheel>", wheel))
        canvas.bind("<Leave>", lambda e: canvas.unbind_all("<MouseWheel>"))
        self.opt_canvas = canvas
        canvas.after(300, lambda: canvas.yview_moveto(0))

        two_col = ttk.Frame(inner)
        two_col.pack(fill="x")
        left = ttk.Frame(two_col)
        left.pack(side="left", fill="both", expand=True, padx=(0, 8))
        right = ttk.Frame(two_col)
        right.pack(side="left", fill="both", expand=True)

        self.section_target(left)
        self.section_platform(left)
        self.section_workshop(left)

        self.section_login(right)
        self.section_output(right)
        self.section_advanced(right)

        # 下部：命令预览 + 日志（固定高度，把空间留给参数区，避免每次手动拉窗口）
        bottom = ttk.Frame(parent, height=172)
        bottom.grid(row=1, column=0, sticky="nsew", pady=(4, 0))
        bottom.grid_propagate(False)

        cmdbox = ttk.LabelFrame(bottom, text="生成的命令行（可直接复制到 CMD 用）", padding=6)
        cmdbox.pack(fill="x")
        self.cmd_text = tk.Text(cmdbox, height=3, font=FONT_MONO, wrap="word",
                                bg="#1e1e1e", fg="#dcdcdc", insertbackground="white")
        self.cmd_text.pack(fill="x")
        self.cmd_text.configure(state="disabled")

        btns = ttk.Frame(cmdbox)
        btns.pack(fill="x", pady=(4, 0))
        ttk.Button(btns, text="复制命令", command=self.copy_cmd).pack(side="left")
        ttk.Button(btns, text="导出 .bat", command=self.export_bat).pack(side="left", padx=6)
        self.start_btn = ttk.Button(btns, text="开始下载", command=self.start, style="Accent.TButton")
        self.start_btn.pack(side="right")
        self.stop_btn = ttk.Button(btns, text="停止", command=self.stop, state="disabled")
        self.stop_btn.pack(side="right", padx=6)
        ttk.Button(btns, text="打开下载目录", command=self.open_dir).pack(side="right", padx=6)

        speedbox = ttk.LabelFrame(
            bottom, padding=(8, 4),
            text="实时下载速率（MB/s 与 Mbps 同步显示；口径 MB/s×8=Mbps，取自本机网卡接收流量）")
        speedbox.pack(fill="x", pady=(4, 0))

        speedrow = ttk.Frame(speedbox)
        speedrow.pack(fill="x")
        self.rate_var = tk.StringVar(value="0.0 MB/s")
        self.rate_mbps_var = tk.StringVar(value="0.0 Mbps")
        self.peak_var = tk.StringVar(value="峰值 0.0 MB/s（0.0 Mbps）　平均 0.0 MB/s　网卡 —")
        tk.Label(speedrow, text="当前：", font=FONT).pack(side="left")
        tk.Label(speedrow, textvariable=self.rate_var, font=("Consolas", 20, "bold"),
                 foreground="#00a884").pack(side="left")
        tk.Label(speedrow, textvariable=self.rate_mbps_var, font=("Consolas", 14, "bold"),
                 foreground="#555555").pack(side="left", padx=(8, 0))
        ttk.Label(speedrow, textvariable=self.peak_var, font=FONT_DESC,
                  foreground="#666").pack(side="right")
        self.spark = tk.Canvas(speedbox, height=24, bg="#0b1014", highlightthickness=0)
        self.spark.pack(fill="x", pady=(4, 0))
        self.spark.bind("<Configure>", lambda e: self.draw_spark())

        logbox = ttk.LabelFrame(bottom, text="运行日志", padding=4)
        logbox.pack(fill="both", expand=True, pady=(4, 0))

        # 底部输入区先 pack，保证不会被日志框挤压
        stdinbar = ttk.Frame(logbox)
        stdinbar.pack(side="bottom", fill="x", pady=(4, 0))
        self.stdin_var = tk.StringVar()
        ttk.Label(stdinbar, text="发送给程序（2FA 验证码 / 密码）：", font=FONT_DESC,
                  foreground="#666").pack(side="left")
        ttk.Button(stdinbar, text="发送", command=self.send_stdin).pack(side="right")
        self.stdin_entry = ttk.Entry(stdinbar, textvariable=self.stdin_var, font=FONT)
        self.stdin_entry.pack(side="right", fill="x", expand=True, padx=(4, 4))
        self.stdin_entry.bind("<Return>", lambda e: self.send_stdin())

        logtext = ttk.Frame(logbox)
        logtext.pack(fill="both", expand=True)
        self.log = tk.Text(logtext, height=4, font=FONT_MONO, bg="#111111", fg="#e0e0e0",
                           insertbackground="white", wrap="none")
        lsb = ttk.Scrollbar(logtext, orient="vertical", command=self.log.yview)
        self.log.configure(yscrollcommand=lsb.set, state="disabled")
        lsb.pack(side="right", fill="y")
        self.log.pack(side="left", fill="both", expand=True)

        self.status = ttk.Label(self.root, text="就绪", anchor="w", font=FONT_DESC, foreground="#444")
        self.status.pack(fill="x", padx=12, pady=(0, 6))

    # ----- 通用控件 -----
    def _collect_help_labels(self, root):
        """把「下载设置」页里所有灰色说明文字登记下来，用于一键收起/展开。"""
        self._help_labels = []

        def walk(w):
            for c in w.winfo_children():
                if isinstance(c, ttk.Label):
                    try:
                        fg = str(c.cget("foreground")).lower()
                        fnt = str(c.cget("font"))
                    except Exception:
                        fg, fnt = "", ""
                    if fg in ("#666666", "#666", "#888888", "#888", "green", "#008000") and " 8" in fnt:
                        try:
                            info = c.pack_info()
                            kw = {k: info[k] for k in ("side", "fill", "expand", "padx", "pady", "anchor")
                                  if k in info}
                            sibs = c.master.pack_slaves()
                            i = sibs.index(c)
                            nxt = sibs[i + 1] if i + 1 < len(sibs) else None
                            self._help_labels.append((c, kw, nxt))
                        except Exception:
                            pass
                walk(c)

        walk(root)

    def _apply_help_visibility(self, save=True):
        show = bool(self.show_help_var.get())
        for lbl, kw, nxt in self._help_labels:
            try:
                if show:
                    opts = dict(kw)
                    if nxt is not None and nxt.winfo_exists():
                        opts["before"] = nxt
                    lbl.pack(**opts)
                else:
                    lbl.pack_forget()
            except Exception:
                pass
        if save:
            self.save_config()

    def _bind_wrap(self, container, label, indent):
        def on_cfg(e):
            try:
                label.configure(wraplength=max(120, e.width - indent))
            except Exception:
                pass
        container.bind("<Configure>", on_cfg, add="+")
        on_cfg(type("E", (), {"width": container.winfo_width()}))

    def _row(self, parent, key, widget_builder, desc=None):
        lbl, tip = HELP[key]
        f = ttk.Frame(parent)
        f.pack(fill="x", pady=(2, 0))
        head = ttk.Frame(f)
        head.pack(fill="x")
        ttk.Label(head, text=lbl + "：", width=15, anchor="w", font=FONT).pack(side="left")
        w = widget_builder(head)
        w.pack(side="left", fill="x", expand=True)
        d = ttk.Label(f, text=desc or tip, font=FONT_DESC, foreground="#666",
                      wraplength=400, justify="left")
        d.pack(fill="x", padx=(108, 0), pady=(1, 0))
        self._bind_wrap(f, d, 112)
        ToolTip(w, tip)
        return w

    def entry(self, parent, key, show=None):
        var = tk.StringVar()
        self.vars[key] = var
        var.trace_add("write", lambda *_: self.refresh_command())

        def build(head):
            e = ttk.Entry(head, textvariable=var, font=FONT, show=show)
            self.widgets[key] = e
            return e
        return self._row(parent, key, build)

    def entry_with_button(self, parent, key, btn_text, cmd, btn_width=6):
        var = tk.StringVar()
        self.vars[key] = var
        var.trace_add("write", lambda *_: self.refresh_command())

        def build(head):
            frame = ttk.Frame(head)
            e = ttk.Entry(frame, textvariable=var, font=FONT)
            e.pack(side="left", fill="x", expand=True)
            ttk.Button(frame, text=btn_text, width=btn_width, command=cmd).pack(side="left", padx=(4, 0))
            self.widgets[key] = e
            return frame
        return self._row(parent, key, build)

    def check(self, parent, key):
        var = tk.BooleanVar()
        self.vars[key] = var
        var.trace_add("write", lambda *_: self.refresh_command())
        lbl, tip = HELP[key]
        f = ttk.Frame(parent)
        f.pack(fill="x", pady=(2, 0))
        cb = ttk.Checkbutton(f, text=lbl, variable=var, command=self.refresh_command)
        cb.pack(anchor="w")
        ToolTip(cb, tip)
        d = ttk.Label(f, text=tip, font=FONT_DESC, foreground="#666", wraplength=400,
                      justify="left")
        d.pack(fill="x", padx=(20, 0))
        self._bind_wrap(f, d, 24)
        return cb

    def check_inline(self, parent, keys, padx=0):
        """把几个勾选项排在同一行，省纵向空间（说明走 ToolTip）。"""
        f = ttk.Frame(parent)
        f.pack(fill="x", pady=(2, 0), padx=padx)
        for k in keys:
            var = tk.BooleanVar()
            self.vars[k] = var
            var.trace_add("write", lambda *_: self.refresh_command())
            lbl, tip = HELP[k]
            cb = ttk.Checkbutton(f, text=lbl, variable=var, command=self.refresh_command)
            cb.pack(side="left", padx=(0, 14))
            ToolTip(cb, tip)
        return f

    def combo(self, parent, key, values, default=""):
        var = tk.StringVar(value=default)
        self.vars[key] = var
        var.trace_add("write", lambda *_: self.refresh_command())

        def build(head):
            c = ttk.Combobox(head, textvariable=var, values=values, font=FONT, state="normal")
            self.widgets[key] = c
            return c
        return self._row(parent, key, build)

    # ----- 各分组 -----
    def section_target(self, parent):
        box = ttk.LabelFrame(parent, text="① 下载目标", padding=6)
        box.pack(fill="x", pady=(0, 2))
        self._sync_job = None
        self.entry(box, "app")
        self.vars["app"].trace_add("write", self._schedule_steam_sync)
        hint = ttk.Label(box, text="示例：黑神话悟空 AppID = 2358720（其本体 depot = 2358721）  点这里自动填",
                         font=FONT_DESC, foreground="#0a6", cursor="hand2")
        hint.pack(anchor="w", padx=108, pady=(2, 0))
        hint.bind("<Button-1>", lambda e: (self.vars["app"].set("2358720"), self.vars["depot"].set("2358721")))
        self.entry(box, "depot")
        self.entry(box, "manifest")
        self.entry(box, "branch")
        self.entry(box, "branchpassword")
        ttk.Label(box, text="下载范围二选一：只填 AppID = 下全部默认 depot；填 AppID + DepotID = 只下这一个 depot。",
                  font=FONT_DESC, foreground="#888").pack(anchor="w", pady=(4, 0))

    def _schedule_steam_sync(self, *_):
        if getattr(self, "_sync_job", None):
            try:
                self.root.after_cancel(self._sync_job)
            except Exception:
                pass
        self._sync_job = self.root.after(500, self.apply_steam_lib)

    def apply_steam_lib(self):
        """Steam 库目录 + AppID → 自动把下载目录定为 <库>\\steamapps\\common\\<installdir>。"""
        self._sync_job = None
        if not hasattr(self, "steam_target_var"):
            return
        lib = self.steam_lib_var.get().strip() if hasattr(self, "steam_lib_var") else ""
        appid = self.vars["app"].get().strip()
        if not lib:
            self.steam_target_var.set("")
            return
        common = os.path.join(lib, "steamapps", "common")
        try:
            name = steam_installdir(appid) if appid.isdigit() else None
        except Exception:
            name = None
        if name:
            target = os.path.join(common, name)
            self.vars["dir"].set(target)
            self.steam_target_var.set(f"实际下载目录：{target}")
        elif appid.isdigit():
            target = os.path.join(common, f"AppID_{appid}")
            self.vars["dir"].set(target)
            self.steam_target_var.set(
                f"实际下载目录：{target}　（本机缓存里没这个 AppID 的文件夹名，先按 AppID 建目录，下完手动改名）")
        else:
            self.steam_target_var.set(
                f"实际下载目录：{os.path.join(common, '<游戏文件夹名>')}　（填好 AppID 才会自动补上文件夹名）")

    @staticmethod
    def normalize_steam_lib(p):
        p = os.path.normpath(p)
        for suf in ("steamapps" + os.sep + "common", "steamapps"):
            tail = os.sep + suf
            if p.lower().endswith(tail.lower()):
                p = p[: len(p) - len(tail)]
                break
        if os.path.isdir(os.path.join(p, "steamapps", "common")):
            return p
        return None

    def pick_steam_lib(self):
        p = filedialog.askdirectory(title="选择 Steam 或 SteamLibrary 目录（选到 steamapps 也可以）")
        if not p:
            return
        lib = self.normalize_steam_lib(p)
        if not lib:
            messagebox.showwarning("不是 Steam 库目录",
                                   "这个目录下没有 steamapps\\common，\n请选择 Steam 或 SteamLibrary 的根目录。")
            return
        self.steam_lib_var.set(lib)
        self.apply_steam_lib()

    def section_platform(self, parent):
        box = ttk.LabelFrame(parent, text="② 平台与语言", padding=6)
        box.pack(fill="x", pady=(0, 2))
        self.combo(box, "os", ["", "windows", "macos", "linux"])
        self.combo(box, "osarch", ["", "32", "64"])
        self.entry(box, "language")
        ttk.Label(box, text="常用语言值：english / schinese（简中） / tchinese（繁中） / japanese",
                  font=FONT_DESC, foreground="#888").pack(anchor="w", padx=108)
        self.check(box, "all_platforms")
        self.check(box, "all_archs")
        self.check(box, "all_languages")
        self.check(box, "lowviolence")

    def section_workshop(self, parent):
        box = ttk.LabelFrame(parent, text="③ 创意工坊 / 模组", padding=6)
        box.pack(fill="x", pady=(0, 2))
        self.entry(box, "pubfile")
        self.entry(box, "ugc")
        ttk.Label(box, text="两个填一个即可，都需要配合上面的 AppID。pubfile 会自动换算成 UGC。",
                  font=FONT_DESC, foreground="#888").pack(anchor="w", pady=(4, 0))

    def section_login(self, parent):
        box = ttk.LabelFrame(parent, text="④ 账号登录（公开内容可全部留空，走匿名）", padding=6)
        box.pack(fill="x", pady=(0, 2))
        self.entry(box, "username")
        self.entry(box, "password", show="*")
        # 显示密码
        f = ttk.Frame(box)
        f.pack(fill="x")
        self.show_pw = tk.BooleanVar(value=False)
        ttk.Checkbutton(f, text="显示密码", variable=self.show_pw,
                        command=self.toggle_pw).pack(anchor="w", padx=(108, 0))
        self.check_inline(box, ["remember_password", "qr", "no_mobile"])

    def toggle_pw(self):
        w = self.widgets.get("password")
        if w:
            w.configure(show="" if self.show_pw.get() else "*")

    def section_output(self, parent):
        box = ttk.LabelFrame(parent, text="⑤ 输出与校验", padding=6)
        box.pack(fill="x", pady=(0, 2))
        # Steam 库目录（选库后自动定位到 steamapps\common\<游戏文件夹名>）
        f = ttk.Frame(box)
        f.pack(fill="x", pady=(0, 0))
        head = ttk.Frame(f)
        head.pack(fill="x")
        ttk.Label(head, text="Steam 库目录：", width=15, anchor="w", font=FONT).pack(side="left")
        self.steam_lib_var = tk.StringVar()
        e = ttk.Entry(head, textvariable=self.steam_lib_var, font=FONT)
        e.pack(side="left", fill="x", expand=True)
        ttk.Button(head, text="选择", width=6, command=self.pick_steam_lib).pack(side="left", padx=(4, 0))
        self.steam_lib_var.trace_add("write", self._schedule_steam_sync)
        self.steam_target_var = tk.StringVar()
        desc = ttk.Label(f, text="可直接输入或点「选择」指定 Steam / SteamLibrary 根目录（选到 steamapps 也行）。"
                                 "填好 AppID 后自动定位到 steamapps\\common\\<游戏文件夹名>。",
                         font=FONT_DESC, foreground="#666", wraplength=400, justify="left")
        desc.pack(fill="x", padx=(108, 0), pady=(1, 0))
        self._bind_wrap(f, desc, 112)
        ToolTip(e, "Steam 库根目录，可手动改写。程序会读本机 Steam 缓存的 installdir，自动拼出完整下载目录。")

        # 下载目录：自动生成的游戏目录，单击直接打开
        f2 = ttk.Frame(box)
        f2.pack(fill="x", pady=(4, 0))
        h2 = ttk.Frame(f2)
        h2.pack(fill="x")
        ttk.Label(h2, text="下载目录：", width=15, anchor="w", font=FONT).pack(side="left")
        dir_var = tk.StringVar()
        self.vars["dir"] = dir_var
        dir_var.trace_add("write", lambda *_: self.refresh_command())
        link = ttk.Label(h2, textvariable=dir_var, font=FONT, foreground="#0a6", cursor="hand2")
        link.pack(side="left", fill="x", expand=True)
        link.bind("<Button-1>", lambda e: self.open_dir())
        self._bind_wrap(f2, link, 112)
        d2 = ttk.Label(f2, text="自动生成（Steam 库目录 + AppID），不用手填；单击上面的路径可直接打开这个游戏目录。",
                       font=FONT_DESC, foreground="#666", wraplength=400, justify="left")
        d2.pack(fill="x", padx=(108, 0), pady=(1, 0))
        self._bind_wrap(f2, d2, 112)
        ToolTip(link, "单击打开这个游戏目录（不存在时打开其上级目录）。")

        self.entry_with_button(box, "filelist", "浏览", self.pick_filelist)
        self.check(box, "validate")
        self.check(box, "manifest_only")

        # 让 Steam 认作已安装：写 appmanifest_<appid>.acf
        self.auto_acf_var = tk.BooleanVar(value=True)
        fa = ttk.Frame(box)
        fa.pack(fill="x", pady=(8, 0))
        cb = ttk.Checkbutton(fa, text="下载成功后自动写入 appmanifest",
                             variable=self.auto_acf_var, command=self.save_config)
        cb.pack(anchor="w")
        da = ttk.Label(fa, text="退出码 0 时自动按 .DepotDownloader 里的清单生成 appmanifest，"
                                "Steam 库里就会显示“已安装”，不用再手动点按钮；失败会写进日志。",
                       font=FONT_DESC, foreground="#666", wraplength=400, justify="left")
        da.pack(fill="x", padx=(20, 0), pady=(1, 0))
        self._bind_wrap(fa, da, 20)
        ToolTip(cb, "自动写入后仍需完全退出 Steam 再重开，库里才会显示“已安装”。")

        f3 = ttk.Frame(box)
        f3.pack(fill="x", pady=(4, 0))
        btn = ttk.Button(f3, text="让 Steam 认作已安装（写 acf）", command=self.write_steam_acf)
        btn.pack(anchor="w", padx=(108, 0))
        hint = ttk.Label(f3, text="也可以手动点这里补写：按 .DepotDownloader 里的清单生成 appmanifest，"
                                  "已有同名文件会先备份成 .bak-时间戳。",
                         font=FONT_DESC, foreground="#666", wraplength=400, justify="left")
        hint.pack(fill="x", padx=(128, 0), pady=(1, 0))
        self._bind_wrap(f3, hint, 128)
        ToolTip(btn, "需要先关掉 Steam 再重开，库里才会显示“已安装”。")

    # ---------- 生成 Steam 安装清单 ----------
    @staticmethod
    def _parse_manifest_files(path):
        """解析 DD 的 .manifest（magic + protobuf 文件表），返回 [(文件名, 字节数)]。"""
        with open(path, "rb") as f:
            b = f.read()

        def uv(i):
            r = s = 0
            while True:
                x = b[i]
                i += 1
                r |= (x & 0x7f) << s
                s += 7
                if not x & 0x80:
                    return r, i

        out = []
        i, n = 8, len(b)   # 前 8 字节是 magic + 版本
        while i < n:
            try:
                key = b[i]
                i += 1
                if key >> 3 != 1 or key & 7 != 2:
                    break
                ln, i = uv(i)
                sub = i + ln
                name, size = "", 0
                j = i
                while j < sub:
                    k = b[j]
                    j += 1
                    ff, ww = k >> 3, k & 7
                    if ww == 0:
                        v, j = uv(j)
                        if ff == 2:
                            size = v
                    elif ww == 2:
                        l, j = uv(j)
                        if ff == 1 and not name:
                            name = b[j:j + l].decode("utf-8", "replace")
                        j += l
                    elif ww == 5:
                        j += 4
                    elif ww == 1:
                        j += 8
                    else:
                        break
                out.append((name, size))
                i = sub
            except Exception:
                break
        return out

    def _acf_fail(self, title, msg, auto=False):
        if auto:
            self.append_log(f"未写入 appmanifest（{title}）：{msg}\n")
            self.set_status(f"未写入 appmanifest：{title}")
        else:
            messagebox.showwarning(title, msg)

    def write_steam_acf(self, auto=False):
        import re
        appid = (self.vars["app"].get() or "").strip()
        if not appid.isdigit():
            self._acf_fail("缺 AppID", "先填 AppID（纯数字），否则不知道该写哪份清单。", auto)
            return
        d = (self.vars["dir"].get() or "").strip().replace("/", "\\")
        if not d or not os.path.isdir(d):
            self._acf_fail("找不到目录", "下载目录不存在，先把游戏下完。", auto)
            return
        # 库根：优先用界面里的库目录，没有再按 steamapps 反推
        lib = self.normalize_steam_lib(self.steam_lib_var.get().strip()) or ""
        parts = d.split("\\")
        low = [p.lower() for p in parts]
        if "steamapps" in low:
            lib = "\\".join(parts[:low.index("steamapps")])
        if not lib:
            self._acf_fail("认不出库", "下载目录不在某个 Steam 库里，先填「Steam 库目录」。", auto)
            return
        steamapps = os.path.join(lib, "steamapps")
        installdir = os.path.basename(d.rstrip("\\"))
        acf = os.path.join(steamapps, f"appmanifest_{appid}.acf")

        # 系统盘里的 228980 清单：区分“共享 depots”和本作自己的 depots
        shared_ids = set()
        other = os.path.join(steamapps, "appmanifest_228980.acf")
        if os.path.isfile(other):
            try:
                txt = open(other, encoding="utf-8", errors="replace").read()
                shared_ids = set(re.findall(r'"(\d{6,8})"\s*\{\s*"manifest"', txt))
            except Exception:
                pass

        manifests = sorted(glob.glob(os.path.join(d, ".DepotDownloader", "*.manifest")))
        if not manifests:
            self._acf_fail("没有清单", "目录里没有 .DepotDownloader\\*.manifest，\n"
                                       "是不是还没用本工具下载过？", auto)
            return
        depots, shared, total = [], [], 0
        for m in manifests:
            base = os.path.basename(m)                 # 1687951_179949564195054526.manifest
            try:
                depot_id, man_id = base.split(".manifest")[0].split("_")
            except Exception:
                continue
            size = sum(s for _, s in self._parse_manifest_files(m))
            if depot_id in shared_ids:
                shared.append(depot_id)
            else:
                depots.append((depot_id, man_id, size))
                total += size
        if not depots:
            self._acf_fail("没有主 depot", "只找到共享运行库清单，没找到本作自己的 depot。", auto)
            return

        # 游戏显示名：查商店接口，失败就用文件夹名
        name = installdir
        try:
            import urllib.request
            u = (f"https://store.steampowered.com/api/appdetails?appids={appid}"
                 "&filters=basic&l=english")
            js = json.loads(urllib.request.urlopen(u, timeout=6).read().decode("utf-8"))
            name = js[appid]["data"]["name"] or installdir
        except Exception:
            pass

        if os.path.isfile(acf):
            bak = acf + time.strftime(".bak-%Y%m%d%H%M%S")
            try:
                os.replace(acf, bak)
            except Exception as e:
                self._acf_fail("备份失败", f"{acf}\n{e}", auto)
                return

        lib_disp = (lib[:1].upper() + lib[1:]) if len(lib) > 1 and lib[1] == ":" else lib
        lines = [
            '"AppState"', "{",
            f'\t"appid"\t\t"{appid}"',
            '\t"Universe"\t\t"1"',
            f'\t"LauncherPath"\t\t"{lib_disp.replace(chr(92), chr(92) * 2)}\\\\steam.exe"',
            f'\t"name"\t\t"{name}"',
            '\t"StateFlags"\t\t"4"',
            f'\t"installdir"\t\t"{installdir}"',
            f'\t"LastUpdated"\t\t"{int(time.time())}"',
            '\t"LastPlayed"\t\t"0"',
            f'\t"SizeOnDisk"\t\t"{total}"',
            '\t"StagingSize"\t\t"0"',
            '\t"buildid"\t\t"0"',
            '\t"DownloadType"\t\t"2"',
            '\t"UpdateResult"\t\t"0"',
            f'\t"BytesToDownload"\t\t"{total}"',
            f'\t"BytesDownloaded"\t\t"{total}"',
            f'\t"BytesToStage"\t\t"{total}"',
            f'\t"BytesStaged"\t\t"{total}"',
            '\t"TargetBuildID"\t\t"0"',
            '\t"AutoUpdateBehavior"\t\t"0"',
            '\t"AllowOtherDownloadsWhileRunning"\t\t"0"',
            '\t"ScheduledAutoUpdate"\t\t"0"',
            '\t"InstalledDepots"', "\t{",
        ]
        for depot_id, man_id, size in depots:
            lines += [f'\t\t"{depot_id}"', "\t\t{",
                      f'\t\t\t"manifest"\t\t"{man_id}"',
                      f'\t\t\t"size"\t\t"{size}"', "\t\t}"]
        lines += ["\t}", '\t"SharedDepots"', "\t{"]
        for sid in sorted(shared):
            lines.append(f'\t\t"{sid}"\t\t"228980"')
        lines += ["\t}", '\t"UserConfig"', "\t{", '\t\t"language"\t\t"english"', "\t}",
                  '\t"MountedConfig"', "\t{", '\t\t"language"\t\t"english"', "\t}", "}"]
        try:
            with open(acf, "w", encoding="utf-8", newline="\n") as f:
                f.write("\n".join(lines) + "\n")
        except Exception as e:
            self._acf_fail("写入失败", f"{acf}\n{e}", auto)
            return
        self.set_status(f"已写入 {os.path.basename(acf)}")
        if auto:
            self.append_log(
                f"[{time.strftime('%H:%M:%S')}] 已自动写入 {acf}\n"
                f"  主 depot {len(depots)} 个、共享运行库 {len(shared)} 个，"
                f"总大小 {total / 1024**3:.2f} GiB；完全退出 Steam 再重开即可看到“已安装”。\n")
            return
        messagebox.showinfo(
            "已写入安装清单",
            f"{acf}\n\n主 depot：{len(depots)} 个，共享运行库：{len(shared)} 个\n"
            f"总大小：{total / 1024**3:.2f} GiB\n\n"
            "接下来：\n1) 完全退出 Steam（托盘也要退）\n2) 重开 Steam，库里会显示“已安装”\n"
            "3) 右键游戏 → 属性 → 已安装文件 → 验证游戏文件的完整性")

    def open_dir(self):
        d = (self.vars["dir"].get() or "").strip()
        if not d:
            messagebox.showinfo("提示", "还没算出下载目录：先在上面选 Steam 库目录并填 AppID。")
            return
        if os.path.isdir(d):
            os.startfile(d)
            return
        parent = os.path.dirname(d)
        if parent and os.path.isdir(parent):
            os.startfile(parent)
            self.set_status(f"目录还没创建，已打开上级：{parent}")
        else:
            messagebox.showinfo("目录不存在", f"{d}\n\n该目录和上级目录都还不存在。")

    def section_advanced(self, parent):
        box = ttk.LabelFrame(parent, text="⑥ 服务器与高级选项", padding=6)
        box.pack(fill="x", pady=(0, 2))
        self.entry(box, "cellid")
        self.entry(box, "max_downloads")
        self.maxdl_hint = tk.StringVar(value="")
        h = ttk.Label(box, textvariable=self.maxdl_hint, font=FONT_DESC, foreground="#a60",
                      wraplength=400, justify="left")
        h.pack(fill="x", padx=(108, 0), pady=(1, 0))
        self._bind_wrap(h.master, h, 112)
        self.vars["max_downloads"].trace_add("write", lambda *_: self.update_maxdl_hint())
        self.update_maxdl_hint()
        self.entry(box, "loginid")
        self.check(box, "use_lancache")
        self.check(box, "debug")

    def update_maxdl_hint(self):
        if not hasattr(self, "maxdl_hint"):
            return
        v = (self.vars["max_downloads"].get() or "").strip()
        if not v.isdigit():
            self.maxdl_hint.set("")
            return
        n = int(v)
        if n <= 8:
            self.maxdl_hint.set("官方默认值，偏保守。")
        elif n <= 64:
            self.maxdl_hint.set("常用提速区间：家用千兆一般 32~64 就能跑满。")
        elif n <= 128:
            self.maxdl_hint.set("高并发：每条连接都要独立缓冲，收益递减，内存和磁盘 IO 压力明显变大。")
        else:
            self.maxdl_hint.set("数值过高：DepotDownloader 本身不限制，但 512 路连接会大量占用内存/句柄，"
                                "机械盘还会随机读写打满，速度反而可能掉。一般没必要超过 64。")

    # ----- 文件选择 -----
    def pick_dir(self):
        p = filedialog.askdirectory(title="选择下载目录")
        if p:
            if hasattr(self, "steam_lib_var"):
                self.steam_lib_var.set("")
            if hasattr(self, "steam_target_var"):
                self.steam_target_var.set("已改用手动下载目录（不再按 Steam 库自动拼路径）")
            self.vars["dir"].set(os.path.normpath(p))

    def pick_filelist(self):
        p = filedialog.askopenfilename(title="选择文件清单 txt",
                                       filetypes=[("文本文件", "*.txt"), ("所有文件", "*.*")])
        if p:
            self.vars["filelist"].set(p)

    # ---------------- 参数速查页 ----------------
    def build_help_page(self, parent):
        top = ttk.Frame(parent, padding=8)
        top.pack(fill="x")
        ttk.Label(top, text="DepotDownloader v3.4.0 全部命令行参数（中文说明）", font=FONT_BOLD).pack(anchor="w")
        ttk.Label(top, text="提示：布尔型参数在界面里是复选框，勾上就等于带上该参数。",
                  font=FONT_DESC, foreground="#666").pack(anchor="w")

        frame = ttk.Frame(parent, padding=(8, 0, 8, 8))
        frame.pack(fill="both", expand=True)
        cols = ("参数", "界面名称", "中文说明", "取值")
        tv = ttk.Treeview(frame, columns=cols, show="headings", height=20)
        for c, w in zip(cols, (120, 150, 760, 150)):
            tv.heading(c, text=c)
            tv.column(c, width=w, anchor="w")
        vsb = ttk.Scrollbar(frame, orient="vertical", command=tv.yview)
        hsb = ttk.Scrollbar(frame, orient="horizontal", command=tv.xview)
        tv.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        vsb.pack(side="right", fill="y")
        hsb.pack(side="bottom", fill="x")
        tv.pack(side="left", fill="both", expand=True)

        rows = [
            ("-app", "AppID", HELP["app"][1], "数字，必填"),
            ("-depot", "DepotID", HELP["depot"][1], "数字"),
            ("-manifest", "ManifestID", HELP["manifest"][1], "数字"),
            ("-branch", "分支名", HELP["branch"][1], "public / beta …"),
            ("-branchpassword", "分支密码", HELP["branchpassword"][1], "文本"),
            ("-all-platforms", "全部平台", HELP["all_platforms"][1], "开关"),
            ("-all-archs", "全部架构", HELP["all_archs"][1], "开关"),
            ("-os", "目标系统", HELP["os"][1], "windows/macos/linux"),
            ("-osarch", "目标架构", HELP["osarch"][1], "32 / 64"),
            ("-all-languages", "全部语言", HELP["all_languages"][1], "开关"),
            ("-language", "语言", HELP["language"][1], "english/schinese…"),
            ("-lowviolence", "低暴力版", HELP["lowviolence"][1], "开关"),
            ("-ugc", "UGC ID", HELP["ugc"][1], "数字"),
            ("-pubfile", "PublishedFileID", HELP["pubfile"][1], "数字"),
            ("-username", "Steam 用户名", HELP["username"][1], "文本"),
            ("-password", "Steam 密码", HELP["password"][1], "文本"),
            ("-remember-password", "记住密码", HELP["remember_password"][1], "开关"),
            ("-qr", "扫码登录", HELP["qr"][1], "开关"),
            ("-no-mobile", "不用手机确认", HELP["no_mobile"][1], "开关"),
            ("-dir", "下载目录", HELP["dir"][1], "路径"),
            ("-filelist", "文件清单", HELP["filelist"][1], "路径"),
            ("-validate", "校验已下载文件", HELP["validate"][1], "开关"),
            ("-manifest-only", "只下清单", HELP["manifest_only"][1], "开关"),
            ("-cellid", "服务器地区 ID", HELP["cellid"][1], "数字，如 47"),
            ("-max-downloads", "并发块数", HELP["max_downloads"][1], "数字，默认 8"),
            ("-loginid", "登录 ID", HELP["loginid"][1], "32 位整数"),
            ("-use-lancache", "走局域网缓存", HELP["use_lancache"][1], "开关"),
            ("-debug", "调试日志", HELP["debug"][1], "开关"),
            ("-V / --version", "—", "打印工具版本和运行环境，不执行下载。", "开关"),
        ]
        for r in rows:
            tv.insert("", "end", values=r)

    # ---------------- 命令生成 ----------------
    def build_args(self):
        g = lambda k: (self.vars[k].get() or "").strip()
        args = []

        def add(flag, key):
            v = g(key)
            if v:
                args.extend([flag, v])

        add("-app", "app")
        add("-depot", "depot")
        add("-manifest", "manifest")
        add("-branch", "branch")
        add("-branchpassword", "branchpassword")
        add("-os", "os")
        add("-osarch", "osarch")
        add("-language", "language")
        add("-ugc", "ugc")
        add("-pubfile", "pubfile")
        add("-username", "username")
        add("-password", "password")
        add("-dir", "dir")
        add("-filelist", "filelist")
        add("-cellid", "cellid")
        add("-max-downloads", "max_downloads")
        add("-loginid", "loginid")

        for flag, key in [("-all-platforms", "all_platforms"), ("-all-archs", "all_archs"),
                          ("-all-languages", "all_languages"), ("-lowviolence", "lowviolence"),
                          ("-remember-password", "remember_password"), ("-qr", "qr"),
                          ("-no-mobile", "no_mobile"), ("-validate", "validate"),
                          ("-manifest-only", "manifest_only"), ("-use-lancache", "use_lancache"),
                          ("-debug", "debug")]:
            if self.vars[key].get():
                args.append(flag)
        return args

    def quote(self, s):
        if s == "" or any(c in s for c in ' \t"'):
            return '"' + s.replace('"', '\\"') + '"'
        return s

    def command_string(self):
        dd = self.dd_path_var.get().strip() or "DepotDownloader.exe"
        return " ".join([self.quote(dd)] + [self.quote(a) for a in self.build_args()])

    def refresh_command(self):
        if not hasattr(self, "cmd_text"):
            return
        s = self.command_string()
        self.cmd_text.configure(state="normal")
        self.cmd_text.delete("1.0", "end")
        self.cmd_text.insert("1.0", s)
        self.cmd_text.configure(state="disabled")

    def validate(self):
        g = lambda k: (self.vars[k].get() or "").strip()
        if not g("app"):
            return "必须填写 AppID（-app）。"
        for k, flag in (("cellid", "-cellid"), ("max_downloads", "-max-downloads"), ("loginid", "-loginid")):
            v = g(k)
            if v and not v.isdigit():
                return f"{flag} 必须是数字，当前填的是：{v}"
        if g("max_downloads") and not (1 <= int(g("max_downloads")) <= 512):
            return "-max-downloads 建议在 1~512 之间。"
        if g("manifest") and not g("depot"):
            return "-manifest 必须配合 -depot 使用（先填 DepotID）。"
        if (g("pubfile") or g("ugc")) and (g("depot") or g("manifest")):
            return "创意工坊（-pubfile/-ugc）不能和 -depot/-manifest 同时使用。"
        if g("password") and not g("username"):
            return "填了密码就必须填用户名。"
        if g("dir"):
            d = g("dir")
            if not os.path.isdir(d) and os.path.dirname(d) and not os.path.isdir(os.path.dirname(d)):
                return f"下载目录的上级目录不存在：{d}"
        return None

    # ---------------- 实时速率 ----------------
    def start_meter(self):
        self.stop_meter(quiet=True)
        self._last_samples = []
        self.rate_var.set("0.0 MB/s")
        self.rate_mbps_var.set("0.0 Mbps")
        self.peak_var.set("峰值 0.0 MB/s（0.0 Mbps）　平均 0.0 MB/s　实际并发 0　网卡 —")
        self.meter = SpeedMeter(on_sample=self._on_speed,
                                pid_getter=lambda: (self.proc.pid if self.proc and self.proc.poll() is None else None))
        self.meter.start()
        self._draw_spark_job()

    def stop_meter(self, quiet=False):
        if self.meter:
            self.meter.stop_meter()
            last = self.meter
            self.meter = None
            if not quiet:
                self._last_samples = list(last.samples)
                self.rate_var.set("已停止")
                self.rate_mbps_var.set(f"峰值 {last.peak_mb:.1f} MB/s")
        if not quiet:
            self.draw_spark()

    def _draw_spark_job(self):
        self.draw_spark()
        if self.meter:
            self.root.after(500, self._draw_spark_job)

    def _on_speed(self, mb_s, mbps):
        def ui():
            if not self.meter:  # 已停止后不再刷新，避免把“已停止”又改回数字
                return
            self.rate_var.set(f"{mb_s:.1f} MB/s")
            self.rate_mbps_var.set(f"{mbps:.0f} Mbps")
            m = self.meter
            if m:
                self.peak_var.set(
                    f"峰值 {m.peak_mb:.1f} MB/s（{m.peak_mb * 8:.0f} Mbps）　"
                    f"平均 {m.avg_mb:.1f} MB/s　实际并发 {m.conns}（峰值 {m.peak_conns}）　网卡 {m.nic or '—'}")
        try:
            self.root.after(0, ui)
        except Exception:
            pass

    def draw_spark(self):
        try:
            c = self.spark
            w, h = c.winfo_width(), c.winfo_height()
            if w <= 1:
                return
            c.delete("all")
            c.create_line(0, h - 1, w, h - 1, fill="#1c2a33")
            samples = list(self.meter.samples) if self.meter else list(getattr(self, "_last_samples", []))
            if not samples:
                c.create_text(6, h / 2, anchor="w", text="等待下载…", fill="#4a7a86",
                              font=FONT_DESC)
                return
            peak = max(max(samples), 0.001)
            n = 60
            bw = w / n
            for i, v in enumerate(samples):
                bh = max(1, int(v / peak * (h - 4)))
                x0 = i * bw
                c.create_rectangle(x0, h - bh, x0 + bw - 1.2, h - 1,
                                   fill="#00c2a8", outline="")
        except Exception:
            pass

    def demo_speed(self, mb=171.3, peak=182.6):
        """截图演示用：填一组假数据，方便确认面板样式。"""
        import math
        self._last_samples = [abs(peak * (0.55 + 0.45 * math.sin(i / 6.0)) +
                                    0.08 * peak * math.sin(i / 1.7)) for i in range(60)]
        self.rate_var.set(f"{mb:.1f} MB/s")
        self.rate_mbps_var.set(f"{mb * 8:.0f} Mbps")
        self.peak_var.set(f"峰值 {peak:.1f} MB/s（{peak * 8:.0f} Mbps）　平均 {mb:.1f} MB/s　实际并发 126（峰值 128）　网卡 以太网")
        self.draw_spark()

    # ---------------- 运行 ----------------
    def start(self):
        if self.proc and self.proc.poll() is None:
            messagebox.showinfo("提示", "当前已有下载任务在运行。")
            return
        err = self.validate()
        if err:
            messagebox.showwarning("参数有问题", err)
            return
        dd = self.dd_path_var.get().strip()
        if not os.path.isfile(dd):
            self.offer_download(dd)
            return

        self.save_config()
        args = self.build_args()
        self.log_clear()
        self.append_log(f"[{time.strftime('%H:%M:%S')}] 开始执行：\n{self.command_string()}\n\n")
        self.append_log("速率显示取自本机网卡接收流量（含本机其它程序），MB/s × 8 = Mbps。\n\n")
        self.set_status("运行中…")

        flags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
        try:
            self.proc = subprocess.Popen(
                [dd] + args,
                cwd=os.path.dirname(dd) or None,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                creationflags=flags,
            )
        except Exception as e:
            messagebox.showerror("启动失败", str(e))
            self.set_status("启动失败")
            return

        self.start_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.reader_thread = threading.Thread(target=self.read_output, daemon=True)
        self.reader_thread.start()
        self.start_meter()
        self.root.after(400, self.poll_proc)

    def read_output(self):
        proc = self.proc
        buf = b""
        while True:
            chunk = proc.stdout.read1(4096) if hasattr(proc.stdout, "read1") else proc.stdout.read(4096)
            if not chunk:
                break
            buf += chunk
            text = buf.decode("utf-8", errors="replace")
            buf = b""
            text = text.replace("\r\n", "\n").replace("\r", "\n")
            self.append_log(text)
        self.append_log("\n")

    def append_log(self, text):
        try:
            self.root.after(0, self._append_log_ui, text)
        except Exception:
            pass

    def _append_log_ui(self, text):
        self.log.configure(state="normal")
        self.log.insert("end", text)
        self.log_lines += text.count("\n")
        if self.log_lines > 4000:
            self.log.delete("1.0", "2000.0")
            self.log_lines -= 2000
        self.log.see("end")
        self.log.configure(state="disabled")
        low = text.lower()
        # 只认真正的输入提示，不能用 "code" 这种泛词（日志里 "manifest request code" 会误触发）
        prompts = (
            "enter account password",
            "enter steam guard code",
            "enter 2fa code",
            "enter login code",
            "please enter the",
            "steam guard code:",
        )
        if any(p in low for p in prompts):
            self.set_status("等待输入（验证码/密码）")
        elif "403 for chunk" in low or "failed to find any server with chunk" in low:
            self.set_status("被 CDN 限流（403）：并发开太高了，把「并发块数」降到 32~64 后重试（会接着补块）")
        elif "was not completely downloaded" in low:
            self.set_status("下载未完成：有块被限流/超时，降低并发后重跑即可补齐")
        elif ("pre-allocating" in low or "downloading depot" in low
              or "total downloaded" in low or "validating" in low):
            if getattr(self, "status", None) is not None and "等待输入" in self.status.cget("text"):
                self.set_status("运行中…")

    def log_clear(self):
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        self.log_lines = 0

    def poll_proc(self):
        if not self.proc:
            return
        rc = self.proc.poll()
        if rc is None:
            self.root.after(500, self.poll_proc)
            return
        self.append_log(f"\n[{time.strftime('%H:%M:%S')}] 进程结束，退出码 {rc}\n")
        m = self.meter
        if m:
            mb, mbps = m.avg_mb, m.avg_mb * 8
            self.append_log(f"本次平均速率：{mb:.1f} MB/s（{mbps:.0f} Mbps），"
                            f"峰值 {m.peak_mb:.1f} MB/s（{m.peak_mb * 8:.0f} Mbps），"
                            f"实际并发峰值 {m.peak_conns}\n")
        self.stop_meter()
        self.start_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        self.set_status("完成" if rc == 0 else f"结束（退出码 {rc}）")
        if rc == 0 and self.vars["dir"].get().strip():
            self.append_log(f"文件已保存到：{self.vars['dir'].get().strip()}\n")
            if self.auto_acf_var.get():
                self.root.after(300, lambda: self.write_steam_acf(auto=True))

    def send_stdin(self):
        if not self.proc or self.proc.poll() is not None:
            return
        s = self.stdin_var.get()
        try:
            self.proc.stdin.write((s + "\n").encode("utf-8"))
            self.proc.stdin.flush()
            self.append_log(f">>> {s}\n")
            self.stdin_var.set("")
            self.set_status("运行中…")
        except Exception as e:
            messagebox.showerror("发送失败", str(e))

    def stop(self):
        if not self.proc or self.proc.poll() is not None:
            return
        if not messagebox.askyesno("确认", "要终止当前下载吗？已下载的部分文件会保留。"):
            return
        try:
            subprocess.run(["taskkill", "/PID", str(self.proc.pid), "/T", "/F"],
                           capture_output=True, creationflags=0x08000000)
        except Exception as e:
            self.append_log(f"停止失败：{e}\n")
        self.stop_meter()
        self.set_status("已停止")

    def show_version(self):
        dd = self.dd_path_var.get().strip()
        if not os.path.isfile(dd):
            self.offer_download(dd)
            return
        try:
            out = subprocess.run([dd, "-V"], capture_output=True, text=True, timeout=20,
                                 creationflags=0x08000000)
            messagebox.showinfo("版本信息", (out.stdout or out.stderr or "无输出").strip())
        except Exception as e:
            messagebox.showerror("读取失败", str(e))

    # ---------------- 检查 / 更新 DepotDownloader ----------------
    def _after(self, fn, *args):
        try:
            self.root.after(0, lambda: fn(*args))
        except Exception:
            pass

    @staticmethod
    def _ver_tuple(s):
        try:
            return tuple(int(x) for x in str(s).split("."))
        except Exception:
            return (0,)

    def local_dd_version(self, dd):
        import re
        try:
            out = subprocess.run([dd, "-V"], capture_output=True, text=True, timeout=20,
                                 creationflags=0x08000000)
            m = re.search(r"v(\d+\.\d+\.\d+)", (out.stdout or "") + (out.stderr or ""))
            return m.group(1) if m else None
        except Exception:
            return None

    def check_update(self):
        dd = self.dd_path_var.get().strip()
        if not os.path.isfile(dd):
            self.offer_download(dd)
            return
        if self.proc and self.proc.poll() is None:
            messagebox.showinfo("正在下载", "先停掉当前下载任务，再更新 DepotDownloader。")
            return
        self.set_status("检查更新中…")
        threading.Thread(target=self._check_update_worker, args=(dd,), daemon=True).start()

    # ---------------- 本地没有 DD 时：一键下载 ----------------
    def offer_download(self, dd):
        dd = dd or os.path.join(r"D:\Tools\DepotDownloader", "DepotDownloader.exe")
        if messagebox.askyesno(
                "没有找到 DepotDownloader",
                f"这个位置没有 DepotDownloader.exe：\n{dd}\n\n"
                "要现在自动下载最新版并放到该目录吗？\n"
                "（GitHub 失败会自动换国内镜像；都不行会给你下载页）"):
            parent = os.path.dirname(dd)
            try:
                os.makedirs(parent, exist_ok=True)
            except Exception as e:
                messagebox.showerror("建目录失败", f"{parent}\n{e}")
                return
            self.dd_path_var.set(dd)
            self.set_status("正在获取最新版信息…")
            threading.Thread(target=self._fetch_and_install_worker, args=(dd,),
                             daemon=True).start()
        elif messagebox.askyesno("打开下载页",
                                 "要打开 GitHub 下载页，自己下载 DepotDownloader-windows-x64.zip 吗？"):
            import webbrowser
            webbrowser.open(RELEASE_PAGE)

    def _fetch_and_install_worker(self, dd):
        import json
        import urllib.request
        try:
            req = urllib.request.Request(RELEASE_API, headers={"User-Agent": "DepotDownloaderGUI"})
            js = json.loads(urllib.request.urlopen(req, timeout=20).read().decode("utf-8"))
        except Exception as e:
            self._after(self._download_failed, "最新版", f"连不上 GitHub：{e}")
            return
        tag = (js.get("tag_name") or "").replace("DepotDownloader_", "").lstrip("v") or "最新版"
        asset = next((a for a in (js.get("assets") or [])
                      if "windows-x64" in a["name"].lower()), None)
        if not asset:
            self._after(self._download_failed, tag, "发布页里没找到 windows-x64 的包")
            return
        self._download_update_worker(dd, tag, asset["browser_download_url"])

    def _check_update_worker(self, dd):
        import json
        import urllib.request
        try:
            req = urllib.request.Request(RELEASE_API, headers={"User-Agent": "DepotDownloaderGUI"})
            js = json.loads(urllib.request.urlopen(req, timeout=20).read().decode("utf-8"))
        except Exception as e:
            self._after(self._check_update_err, f"连不上 GitHub：{e}")
            return
        tag = (js.get("tag_name") or "").replace("DepotDownloader_", "").lstrip("v")
        assets = js.get("assets") or []
        asset = next((a for a in assets if "windows-x64" in a["name"].lower()), None)
        local = self.local_dd_version(dd)
        if not tag or not asset:
            self._after(self._check_update_err, "发布页里没找到 windows-x64 的包。")
            return
        if local and self._ver_tuple(tag) <= self._ver_tuple(local):
            self._after(self._update_up_to_date, local, tag)
        else:
            self._after(self._ask_download, dd, tag, local or "未知", asset["browser_download_url"])

    def _check_update_err(self, msg):
        self.set_status("检查更新失败")
        if messagebox.askyesno("检查更新失败",
                               f"{msg}\n\n要打开 GitHub 下载页手动下载吗？\n"
                               "（页面上选 DepotDownloader-windows-x64.zip，解压后覆盖同目录的 exe）"):
            import webbrowser
            webbrowser.open(RELEASE_PAGE)

    def _update_up_to_date(self, local, latest):
        self.set_status(f"已是最新版本 {local}")
        messagebox.showinfo("已是最新", f"本机 DepotDownloader：{local}\nGitHub 最新：{latest}\n\n不用更新。")

    def _ask_download(self, dd, latest, local, url):
        self.set_status(f"发现新版本 {latest}")
        if messagebox.askyesno("发现新版本",
                               f"DepotDownloader 有新版本：\n\n当前 {local}  →  最新 {latest}\n\n"
                               f"下载后直接替换到同一个目录：\n{os.path.dirname(dd)}\n\n"
                               "先试 GitHub，失败自动换国内镜像（ghfast.top / gh-proxy.com）。现在下载吗？"):
            self.set_status("下载新版本…")
            threading.Thread(target=self._download_update_worker, args=(dd, latest, url),
                             daemon=True).start()

    def _download_update_worker(self, dd, latest, url):
        import tempfile
        import urllib.request
        tmp = tempfile.mkdtemp(prefix="dd_upd_")
        zpath = os.path.join(tmp, "DepotDownloader.zip")
        err = None
        for base in DL_MIRRORS + (None,):   # 国内镜像优先，最后才直连 GitHub
            u = url if base is None else base + url
            try:
                req = urllib.request.Request(u, headers={"User-Agent": "DepotDownloaderGUI"})
                with urllib.request.urlopen(req, timeout=30) as r, open(zpath, "wb") as f:
                    total = int(r.headers.get("Content-Length") or 0)
                    got = 0
                    while True:
                        b = r.read(65536)
                        if not b:
                            break
                        f.write(b)
                        got += len(b)
                        if total:
                            self._after(self._upd_progress, got, total)
                if os.path.getsize(zpath) > 1_000_000:
                    err = None
                    break
                err = "文件太小，可能不是安装包"
            except Exception as e:
                err = str(e)
                try:
                    os.remove(zpath)
                except Exception:
                    pass
        if err:
            self._after(self._download_failed, latest, err)
            return
        try:
            self._install_update(dd, latest, zpath, tmp)
        except Exception as e:
            self._after(self._download_failed, latest, f"解压/替换失败：{e}")

    def _upd_progress(self, got, total):
        self.set_status(f"下载新版本… {got / total * 100:.0f}%（{got / 1e6:.1f}/{total / 1e6:.1f} MB）")

    def _download_failed(self, latest, err):
        self.set_status("更新失败")
        if messagebox.askyesno("下载失败",
                               f"{latest} 的安装包没下下来：\n{err}\n\n"
                               "要打开 GitHub 下载页，用浏览器手动下载吗？\n"
                               "（选 DepotDownloader-windows-x64.zip，解压后覆盖到同一目录）"):
            import webbrowser
            webbrowser.open(RELEASE_PAGE)

    def _install_update(self, dd, latest, zpath, tmp):
        import zipfile
        import shutil
        out = os.path.join(tmp, "x")
        with zipfile.ZipFile(zpath) as z:
            z.extractall(out)
        dest_dir = os.path.dirname(dd)
        old = self.local_dd_version(dd) or "old"
        try:
            shutil.copy2(dd, dd + f".bak-{old}")
        except Exception:
            pass
        count = 0
        for root, _dirs, files in os.walk(out):
            for fn in files:
                src = os.path.join(root, fn)
                rel = os.path.relpath(src, out)
                dst = dd if fn.lower() == "depotdownloader.exe" else os.path.join(dest_dir, rel)
                os.makedirs(os.path.dirname(dst) or dest_dir, exist_ok=True)
                shutil.copy2(src, dst)
                count += 1
        newver = self.local_dd_version(dd)
        shutil.rmtree(tmp, ignore_errors=True)
        self._after(self._update_done, newver or latest, count, dest_dir, dd)

    def _update_done(self, newver, count, dest_dir, dd=None):
        # 下载/更新完成后，把顶部路径改成刚下好的 exe 完整路径
        if dd:
            self.dd_path_var.set(dd)
            try:
                self.dd_entry.icursor("end")
                self.dd_entry.xview_moveto(1)
            except Exception:
                pass
            self.refresh_command()
        self.set_status(f"DepotDownloader {newver} 已就绪：{dd or dest_dir}")
        self.save_config()
        if os.path.isfile(self.dd_path_var.get().strip()):
            messagebox.showinfo("DepotDownloader 已就绪",
                                f"版本：{newver}\n"
                                f"程序路径（已自动填入顶部）：\n{dd or os.path.join(dest_dir, 'DepotDownloader.exe')}\n\n"
                                f"写入文件 {count} 个。直接点「开始下载」即可；旧版会留一份 "
                                "DepotDownloader.exe.bak-<旧版本>。")

    def copy_cmd(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.command_string())
        self.set_status("命令已复制到剪贴板")

    def export_bat(self):
        p = filedialog.asksaveasfilename(title="保存 bat", defaultextension=".bat",
                                         filetypes=[("批处理", "*.bat")],
                                         initialfile="download.bat")
        if not p:
            return
        with open(p, "w", encoding="utf-8") as f:
            f.write("@echo off\r\nchcp 65001 >nul\r\n")
            f.write(self.command_string() + "\r\n")
            f.write("pause\r\n")
        self.set_status(f"已导出：{p}")

    def open_dir(self):
        d = self.vars["dir"].get().strip()
        if d and os.path.isdir(d):
            os.startfile(d)
        else:
            messagebox.showinfo("提示", "下载目录还没设置或不存在。")

    def set_status(self, s):
        if hasattr(self, "status"):
            self.status.configure(text=s)

    # ---------------- 配置存取 ----------------
    def collect_config(self):
        cfg = {"_dd_path": self.dd_path_var.get()}
        if hasattr(self, "steam_lib_var"):
            cfg["_steam_lib"] = self.steam_lib_var.get()
        if hasattr(self, "auto_acf_var"):
            cfg["_auto_acf"] = bool(self.auto_acf_var.get())
        if hasattr(self, "show_help_var"):
            cfg["_show_help"] = bool(self.show_help_var.get())
        try:
            cfg["_win_geo"] = self.root.geometry()
            cfg["_win_max"] = (self.root.state() == "zoomed")
        except Exception:
            pass
        for k in CONFIG_KEYS:
            cfg[k] = self.vars[k].get()
        return cfg

    def save_config(self):
        try:
            with open(config_path(), "w", encoding="utf-8") as f:
                json.dump(self.collect_config(), f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def load_config(self):
        guess = self.guess_dd()
        cfg = {}
        path = config_path()
        if os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
            except Exception:
                cfg = {}
        self.dd_path_var.set(cfg.get("_dd_path") or guess)
        for k in CONFIG_KEYS:
            if k in cfg and cfg[k] not in (None, ""):
                try:
                    self.vars[k].set(cfg[k])
                except Exception:
                    pass
        saved_lib = (cfg.get("_steam_lib") or "").strip()
        if hasattr(self, "auto_acf_var") and "_auto_acf" in cfg:
            self.auto_acf_var.set(bool(cfg["_auto_acf"]))
        if hasattr(self, "show_help_var") and "_show_help" in cfg:
            self.show_help_var.set(bool(cfg["_show_help"]))
        if hasattr(self, "steam_lib_var"):
            if saved_lib:
                self.steam_lib_var.set(saved_lib)
                self.apply_steam_lib()
            else:
                # 没有保存过库目录，且也没有手动下载目录时，才自动识别 Steam 根目录
                if not (cfg.get("dir") or "").strip():
                    root_dir = steam_root()
                    if root_dir:
                        self.steam_lib_var.set(root_dir)
                        self.steam_target_var.set("已自动识别 Steam 目录，填好 AppID 即可自动拼出下载路径")
        # 窗口大小：记住上次的尺寸/最大化状态；首次启动直接最大化，省得手动拉
        geo = (cfg.get("_win_geo") or "").strip()
        if geo:
            try:
                self.root.geometry(geo)
            except Exception:
                pass
        if cfg.get("_win_max", True):
            try:
                self.root.state("zoomed")
            except Exception:
                pass
        self.refresh_command()

    def on_close(self):
        if self.proc and self.proc.poll() is None:
            if not messagebox.askyesno("确认退出", "下载还在进行，确定退出并终止下载吗？"):
                return
            try:
                subprocess.run(["taskkill", "/PID", str(self.proc.pid), "/T", "/F"],
                               capture_output=True, creationflags=0x08000000)
            except Exception:
                pass
        self.stop_meter(quiet=True)
        self.save_config()
        self.root.destroy()


def autotest():
    """--autotest：不开窗口，验证打包后的程序能构建命令并调用 DepotDownloader。"""
    out = []
    code = 1
    try:
        dd = ""
        for c in [os.path.join(base_dir(), "DepotDownloader.exe"),
                  r"D:\Tools\DepotDownloader\DepotDownloader.exe"]:
            if os.path.isfile(c):
                dd = c
                break
        out.append(f"exe_dir={base_dir()}")
        out.append(f"frozen={getattr(sys, 'frozen', False)}")
        out.append(f"dd={dd}")
        if dd:
            r = subprocess.run([dd, "-V"], capture_output=True, text=True, timeout=20,
                               creationflags=0x08000000)
            out.append("VERSION_OUT=" + (r.stdout or r.stderr).strip().replace("\n", " | "))
            code = 0 if r.returncode == 0 else 1
        else:
            out.append("DD_NOT_FOUND")
    except Exception:
        import traceback
        out.append("EXCEPTION:\n" + traceback.format_exc())
        code = 2

    text = "\n".join(out)
    for p in [os.path.join(base_dir(), "ddgui_autotest.log"),
              os.path.join(os.environ.get("TEMP", "."), "ddgui_autotest.log")]:
        try:
            with open(p, "w", encoding="utf-8") as f:
                f.write(text)
        except Exception:
            pass
    return code


def capture_window(hwnd, path):
    """用 PrintWindow 把窗口渲染成 PNG（纯标准库实现，无需 PIL）"""
    import ctypes
    import struct
    import zlib
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32

    class RECT(ctypes.Structure):
        _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long),
                    ("r", ctypes.c_long), ("b", ctypes.c_long)]

    class BIH(ctypes.Structure):
        _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_long),
                    ("biHeight", ctypes.c_long), ("biPlanes", ctypes.c_ushort),
                    ("biBitCount", ctypes.c_ushort), ("biCompression", ctypes.c_uint32),
                    ("biSizeImage", ctypes.c_uint32), ("biXPelsPerMeter", ctypes.c_long),
                    ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", ctypes.c_uint32),
                    ("biClrImportant", ctypes.c_uint32)]

    r = RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    w, h = r.r - r.l, r.b - r.t
    hdc = user32.GetWindowDC(hwnd)
    mdc = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    gdi32.SelectObject(mdc, bmp)
    user32.PrintWindow(hwnd, mdc, 2)

    bi = BIH()
    bi.biSize = ctypes.sizeof(BIH)
    bi.biWidth = w
    bi.biHeight = -h
    bi.biPlanes = 1
    bi.biBitCount = 32
    bi.biCompression = 0
    buf = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bi), 0)

    raw = bytearray()
    mv = memoryview(buf.raw)
    for y in range(h):
        raw.append(0)
        row = mv[y * w * 4:(y + 1) * w * 4]
        for x in range(w):
            b, g, rr = row[x * 4], row[x * 4 + 1], row[x * 4 + 2]
            raw += bytes((rr, g, b))

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 6))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)

    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(mdc)
    user32.ReleaseDC(hwnd, hdc)


def shot_mode(path, tab_index=0):
    root = tk.Tk()
    app = App(root)
    app.nb.select(app.page_main if tab_index == 0 else app.page_help)
    if "--appid" in sys.argv:
        app.vars["app"].set(sys.argv[sys.argv.index("--appid") + 1])
    if "--steamlib" in sys.argv:
        app.steam_lib_var.set(sys.argv[sys.argv.index("--steamlib") + 1])
        app.apply_steam_lib()
    if "--demo" in sys.argv:
        app.demo_speed()
    root.update()

    def do_shot():
        root.deiconify()
        root.lift()
        root.update()
        hwnd = root.winfo_id()
        for attempt in range(3):
            try:
                capture_window(hwnd, path)
            except Exception:
                capture_window(ctypes.windll.user32.GetParent(hwnd), path)
            try:
                if os.path.getsize(path) > 20000:
                    break
            except Exception:
                pass
            root.update_idletasks()
            time.sleep(0.6)
        root.destroy()

    root.after(1800, do_shot)
    root.mainloop()


def argstest(path):
    root = tk.Tk()
    root.withdraw()
    app = App(root)
    app.vars["app"].set("2358720")
    app.vars["depot"].set("2358721")
    app.vars["dir"].set(r"I:\black mon key")
    app.vars["max_downloads"].set("64")
    app.vars["validate"].set(True)
    app.vars["branch"].set("public")
    cmd = app.command_string()
    err = app.validate()
    with open(path, "w", encoding="utf-8") as f:
        f.write("CMD=" + cmd + "\nVALIDATE=" + str(err) + "\n")
    root.destroy()


def speedtest(seconds, url, out_path):
    """无人值守自检：一边多线程下载，一边用 SpeedMeter 采样，核对 MB/s 口径。"""
    import urllib.request
    total = [0]
    lock = threading.Lock()
    stop_evt = threading.Event()

    def worker():
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                while not stop_evt.is_set():
                    b = r.read(256 * 1024)
                    if not b:
                        break
                    with lock:
                        total[0] += len(b)
        except Exception:
            pass

    meter = SpeedMeter()
    meter.start()
    n = 6
    ts = [threading.Thread(target=worker, daemon=True) for _ in range(n)]
    for t in ts:
        t.start()
    time.sleep(seconds)
    stop_evt.set()
    for t in ts:
        t.join(timeout=5)
    meter.stop_meter()
    with lock:
        got = total[0]
    lines = [
        f"网卡={meter.nic}",
        f"时长={meter.elapsed:.1f}s",
        f"网卡统计字节={meter.total_bytes}",
        f"下载器字节={got}",
        f"平均 MB/s={meter.avg_mb:.2f}  平均 Mbps={meter.avg_mb * 8:.0f}",
        f"峰值 MB/s={meter.peak_mb:.2f}  峰值 Mbps={meter.peak_mb * 8:.0f}",
        f"偏差(%)= {(meter.total_bytes - got) / got * 100 if got else 0:.1f}",
    ]
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


def streamtest(dd, out_path, seconds=12):
    """自检：确认界面日志是实时流式刷新的，而不是等进程结束才一次性冒出。"""
    root = tk.Tk()
    root.withdraw()
    app = App(root)
    app.dd_path_var.set(dd)
    app.vars["app"].set("228980")
    app.vars["depot"].set("228990")
    app.vars["manifest_only"].set(True)
    app.vars["dir"].set(os.path.join(os.environ.get("TEMP", "."), "dd_stream_check"))
    os.makedirs(app.vars["dir"].get(), exist_ok=True)

    marks = []
    t0 = time.monotonic()

    def tick(tag, at):
        def run():
            txt = app.log.get("1.0", "end").strip()
            marks.append(f"--- t={at}s chars={len(txt)} ---\n{txt}")
            if at >= seconds:
                root.quit()
        root.after(int(at * 1000), run)

    for t in (3, 5, 8, seconds):
        tick(t, t)

    root.after(800, app.start)
    root.mainloop()
    try:
        app.stop_meter(quiet=True)
        if app.proc and app.proc.poll() is None:
            app.proc.kill()
    except Exception:
        pass
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n\n".join(marks))
    print("\n\n".join(marks))


def main():
    if "--autotest" in sys.argv:
        sys.exit(autotest())
    if "--speedtest" in sys.argv:
        i = sys.argv.index("--speedtest")
        secs = float(sys.argv[i + 1])
        url = sys.argv[i + 2]
        out = sys.argv[i + 3] if len(sys.argv) > i + 3 else "speedtest.txt"
        speedtest(secs, url, out)
        return
    if "--streamtest" in sys.argv:
        i = sys.argv.index("--streamtest")
        out = sys.argv[i + 1]
        dd = sys.argv[i + 2] if len(sys.argv) > i + 2 else r"D:\Tools\DepotDownloader\DepotDownloader.exe"
        streamtest(dd, out)
        return
    if "--argstest" in sys.argv:
        argstest(sys.argv[sys.argv.index("--argstest") + 1])
        return
    if "--shot" in sys.argv:
        import ctypes
        p = sys.argv[sys.argv.index("--shot") + 1]
        tab = int(sys.argv[sys.argv.index("--tab") + 1]) if "--tab" in sys.argv else 0
        shot_mode(p, tab)
        return
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()






