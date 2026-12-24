# DepotDownloaderGUI

一个给 [SteamRE/DepotDownloader](https://github.com/SteamRE/DepotDownloader) v3.4.0 用的 Windows 图形外壳：
所有命令行参数都做成输入框/勾选框，每个参数都带中文说明（默认收起，可在顶部一键展开，悬停也有提示），右边还有一页“参数速查”表。
下载日志直接在窗口里滚动显示，需要输 2FA 验证码时可以当场输入。

## 文件

| 文件 | 说明 |
|---|---|
| `DepotDownloaderGUI_v2.3.exe` | 主程序，单文件、免安装、无需 Python 环境（见 [Releases](https://github.com/reasuna0/DepotDownloaderGUI/releases/latest)） |
| `DepotDownloaderGUI.py` | 源码，想改可以自己改（Python 3.13 + PyInstaller 打包） |
| `DepotDownloaderGUI_v2.3.spec` | PyInstaller 打包配置 |
| `ddgui.ico` | 程序图标 |
| `README.md` | 本说明 |

![界面截图](screenshots/screenshot.png)

程序启动时会自动在下面两个位置找 `DepotDownloader.exe`：

1. 和本程序同一个目录；
2. `D:\Tools\DepotDownloader\DepotDownloader.exe`（默认兜底路径）。

找不到就点“浏览…”手动选。窗口顶部还能“查看版本”，确认是不是 v3.4.0。

## 用法

1. 填 **AppID**（必填）。比如黑神话悟空是 `2358720`；标题下面有一行绿色小字，点一下自动把 AppID 和本体 Depot 填好。
2. 只填 AppID = 下载该 App 全部默认 depot；再填 **DepotID** = 只下这一个 depot。
3. 选目录（注意：DepotDownloader 会先按总大小做预分配，D 盘那种剩余空间不够的会被瞬间写满）。
4. 点“开始下载”，日志里会实时显示分块进度；结束时状态栏显示退出码。
5. 需要登录的内容填用户名/密码，或用“扫码登录”；公开内容全留空就是匿名登录。

## 实时下载速率

“生成的命令行”下面新增一个 **实时下载速率** 面板，下载过程中每 0.5 秒刷新：

- 左边大字：**当前 MB/s** 和 **Mbps** 同时显示；
- 右边小字：本次**峰值**与**平均**，以及实际采样的网卡名（例如“以太网”）；
- 下方细条：最近 60 个采样点的柱状图，高低一目了然。

口径固定为：

- `MB/s = 字节数 / 1000000`
- `Mbps = 字节数 × 8 / 1000000`

所以 **MB/s × 8 恒等于 Mbps**（171.3 MB/s = 1370 Mbps），和 Steam 客户端、运营商带宽口径一致，不会出现“MB/s 好看、Mbps 对不上”的情况。

数据来自 Windows 网卡计数（`psutil`），是**整块网卡的接收流量**，包含本机其它程序；测速时可以先把浏览器下载、网盘同步停掉。进程结束后，日志里会追加一行本次的平均/峰值汇总。

## 窗口大小与说明文字

- 第一次启动默认**最大化**；之后关闭时记住窗口尺寸和最大化状态，下次按原样恢复，不用每次手动拉大。
- 顶部工具栏右侧有 **「显示详细说明」** 勾选框，默认**不勾**：只留字段名，整段灰色说明收起，一屏能看全所有参数；鼠标悬停控件仍有提示。
- 想看完整说明就勾上，说明会按原位置展开（内容超过一屏时用滚轮）。
- 勾选状态同样会记住。

## 参数一览（全部 29 个）

| 参数 | 界面名称 | 中文说明 | 取值 |
|---|---|---|---|
| `-app` | AppID | 要下载的程序（游戏/软件）的 Steam AppID | 数字，必填 |
| `-depot` | DepotID | 只下载指定仓库；留空 = 按 App 下全部默认 depot | 数字 |
| `-manifest` | ManifestID | 指定某个历史版本的清单（回滚旧版本用），必须配合 `-depot` | 数字 |
| `-branch` | 分支名 | 下载哪个分支，默认 `public`（正式版） | `public` / `beta` / `previous` … |
| `-branchpassword` | 分支密码 | 私有/加密分支的访问密码 | 文本 |
| `-all-platforms` | 全部平台 | 把 Windows/macOS/Linux 的 depot 全下下来 | 开关 |
| `-all-archs` | 全部架构 | 32 位和 64 位 depot 都下 | 开关 |
| `-os` | 目标系统 | 按哪个系统挑 depot；留空 = 当前系统 | `windows` / `macos` / `linux` |
| `-osarch` | 目标架构 | 按 32 或 64 位挑 depot；留空 = 本机 | `32` / `64` |
| `-all-languages` | 全部语言 | 所有语言包（含配音/字幕）都下，体积最大 | 开关 |
| `-language` | 语言 | 按哪个语言挑 depot，官方默认 `english` | `schinese` / `tchinese` … |
| `-lowviolence` | 低暴力版 | 下载德国等地区的低暴力 depot | 开关 |
| `-ugc` | UGC ID | 创意工坊物品的内部 UGC 编号 | 数字 |
| `-pubfile` | PublishedFileID | 创意工坊链接里 `id=` 后面的数字，自动换算成 UGC | 数字 |
| `-username` | Steam 用户名 | 下载需登录内容时填；公开内容可匿名 | 文本 |
| `-password` | Steam 密码 | 留空则运行时提示输入（注意：填了会以明文出现在命令行） | 文本 |
| `-remember-password` | 记住密码 | 把密码记进本机 Steam 凭据，下次免输 | 开关 |
| `-qr` | 扫码登录 | 显示二维码，用手机 Steam App 扫码 | 开关 |
| `-no-mobile` | 不用手机确认 | 优先让你手输 2FA 验证码，而不是手机点确认 | 开关 |
| `-dir` | 下载目录 | 文件保存位置；留空 = 工具所在目录 | 路径 |
| `-filelist` | 文件清单 | 只下清单里列的文件，一行一个；行首 `regex:` 表示正则 | 路径 |
| `-validate` | 校验已下载文件 | 对已有文件做 SHA1 校验，只补缺失/损坏的块 | 开关 |
| `-manifest-only` | 只下清单 | 只下可读的 manifest 文本，不下游戏内容 | 开关 |
| `-cellid` | CellID | 强制指定内容服务器区域编号（如 47 约等于上海） | 数字 |
| `-max-downloads` | 并发块数 | 同时下载的分块数，官方默认 8；调大可提速 | 数字 |
| `-loginid` | LogonID | 32 位整数，多开实例时必须各不相同 | 32 位整数 |
| `-use-lancache` | 走局域网缓存 | 强制走局域网 Lancache（网吧/多人环境） | 开关 |
| `-debug` | 调试日志 | 输出详细调试信息，排查登录/CDN 问题 | 开关 |
| `-V` / `--version` | — | 只打印版本和运行环境，不下载 | 按钮“查看版本” |

## 常见玩法

- **只要本体、不要全平台**：AppID + DepotID；想控制体积就再加 `-language schinese`。
- **回滚到旧版本**：`-app <AppID> -depot <DepotID> -manifest <旧清单ID> -branch public`。
- **创意工坊模组**：`-app <游戏AppID> -pubfile <工坊ID>`。
- **断点续传/修损坏文件**：勾“校验已下载文件”，目录指向已有文件，它只补缺的块。
- **提速**：把“并发块数”从 8 调到 32~64（实测 64 条 TCP 能跑满千兆以上，代价是内存和磁盘 IO 高）。

## 直接下载进 Steam 库（steamapps\common）

「⑤ 输出与校验」里新增 **Steam 库目录**：可直接手动输入，也可点「选择」挑 Steam 或 SteamLibrary 根目录（选到 `steamapps`、`steamapps\common` 也能自动归一化）。之后填 AppID，程序读本机 Steam 缓存 `appcache\appinfo\appinfo_XX.vdf` 里的 `installdir`，把下载目录自动拼成：

`<库根目录>\steamapps\common\<游戏文件夹名>`

例如 AppID 1687950 → `D:\Steam\steamapps\common\P5R`，下载完不用再挪文件。**「下载目录」只作展示、不手填，单击那行路径即可打开该游戏目录**（目录还没创建时打开其上级）。库目录和最终路径都会写进配置，下次启动自动恢复。

- 数据源是本机已缓存的 appinfo（实测缓存 2188 个应用），不联网；本机没缓存的 AppID 会先建成 `AppID_<数字>` 目录并提示改名。
- Steam 安装位置优先读注册表 `HKCU\Software\Valve\Steam\SteamPath`，再回退到常见盘符下的 `Steam` 目录。
- 手动点「下载目录」的「浏览」会退出这套自动逻辑，改回你自选目录。

## 下载完让 Steam 认作“已安装”（写 appmanifest）

「⑤ 输出与校验」里有一个 **下载成功后自动写入 appmanifest** 勾选框（默认勾上）和一个 **让 Steam 认作已安装（写 acf）** 按钮：

- 勾选框：下载进程 **退出码 0** 时自动执行下面整套流程，日志里会写“已自动写入 …”，不用再点按钮；写失败（缺 AppID、目录不对、没有清单等）把原因写进日志，不弹窗打断。设置会存进配置，下次启动保持。
- 按钮：随时手动补写（比如旧版下载完、或想换一份 acf）。

程序会：

1. 扫 `<游戏目录>\.DepotDownloader\*.manifest`，拿到本作自己的 depotID + manifestID；
2. 解析清单里的文件表，算出每个 depot 的真实字节数；
3. 对照 `appmanifest_228980.acf` 把 VC++/DirectX 这类共享运行库写成 `SharedDepots`（指向 228980），不混进本作；
4. 在 `<库>\steamapps\appmanifest_<AppID>.acf` 写 `StateFlags 4`（=已安装），已有同名文件先备份成 `.bak-时间戳`。

之后**完全退出 Steam 再重开**，库里就会显示已安装，右键 → 属性 → 已安装文件 → **验证游戏文件的完整性** 即可；缺块/坏块会被 Steam 自己补下来，不用重下整包。

- 游戏显示名取 Steam 商店接口（失败则用文件夹名）。
- `buildid` 写 0 时 Steam 可能显示“需要更新”，更新流程本身也是先校验本地文件，效果与验证一致。
- 下载目录里残留的 `.DepotDownloader`、`_CommonRedist` 属于额外文件，Steam 验证不会删它们。

## 没有 DepotDownloader.exe 时：一键下载

点「查看版本」「检查更新」或「开始下载」时，如果路径上的 `DepotDownloader.exe` 不存在，不再只弹“找不到程序”，而是问：

> 这个位置没有 DepotDownloader.exe：`<路径>`，要现在自动下载最新版并放到该目录吗？

- 选“是”：建好目录，读 GitHub 最新 release，按 **ghfast.top → gh-proxy.com → GitHub 直链** 顺序下载 `DepotDownloader-windows-x64.zip`，解压后写入该路径（含 LICENSE），状态栏显示进度，完成后自动校验 `-V` 并提示版本。**装好后顶部「DepotDownloader 程序」自动改成刚下好的 exe 完整路径**（光标移到末尾、命令预览同步刷新、配置保存），不用再手动「浏览…」。
- 选“否”：再问一次是否用浏览器打开 GitHub 下载页。
- 默认路径为空时用 `D:\Tools\DepotDownloader\DepotDownloader.exe`。

## 检查 / 更新 DepotDownloader（原地替换）

顶部工具栏有 **检查更新**：读 GitHub `releases/latest`，和本机 `-V` 输出里的版本号比对。

- 已是最新 → 弹“已是最新”，不发下载。
- 有新版 → 询问是否下载；确认后先试 GitHub 直链，失败自动换 `ghfast.top` / `gh-proxy.com` 镜像重试，状态栏显示百分比。
- 下载/解压失败 → 弹窗询问是否用浏览器打开 GitHub 下载页（手动下 `DepotDownloader-windows-x64.zip`）。
- 成功 → 解压到临时目录，把 `DepotDownloader.exe` **覆盖回原路径**（同一目录、同一文件名，GUI 配置和路径都不用改），旧版备份为 `DepotDownloader.exe.bak-<旧版本>`，顺带更新 `LICENSE`；最后再跑一次 `-V` 校验并提示新版本号。

更新期间不能有正在跑的下载任务（按钮会先拦下来）。DD 不在 GUI 里打包，换 exe 不影响 GUI。

## 注意事项

1. **预分配**：DepotDownloader 先按总体积占盘，空间不够会直接把盘写满（进程看起来像卡死）。下载前确认目标盘剩余空间 > 游戏体积。
2. **密码明文**：`-password` 会出现在命令行里，用“导出 .bat”时会写进文件。介意的话留空，运行时再输入。
3. **配置记忆**：程序会自动记住除密码外的选项，存在 exe 同目录的 `DepotDownloaderGUI.json`（目录不可写时改存 `%APPDATA%\DepotDownloaderGUI`）。
4. **有杀软误报**：PyInstaller 打的单文件 exe 偶尔会被误报，加白名单即可。
5. **速率数值偏高/偏低**：面板算的是整块网卡，不是 DepotDownloader 单个进程；同一时间有其它下载、系统更新、云盘同步时会被算进去。
6. **并发别开太大**：`-max-downloads 512` 实测会被 Steam CDN 直接 403 限流（大量 `Encountered 403 for chunk` / `Connection timeout`，最后 `App ... was not completely downloaded`，退出码 1）。家用 32~64 足够，失败后用同样的目录重跑（带 -validate）即可只补坏块。

## 自己重新打包

```powershell
# 需要 Python 3.13 + PyInstaller + psutil
python -m pip install psutil
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name DepotDownloaderGUI --icon ddgui.ico DepotDownloaderGUI.py
```

产物在 `dist\DepotDownloaderGUI.exe`。自带自检开关：`--autotest`（找 DD 本体）、`--argstest <txt>`（检查命令行拼装）、
`--speedtest <秒> <url> <txt>`（边下载边采样，用于核对 MB/s 口径）、`--shot <png> --tab 0|1 --appid <id> --steamlib <path>`（窗口截图，可带 AppID 与 Steam 库路径顺带验证自动拼目录）。

