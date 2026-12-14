# openKylin磁盘空间诊断与大文件定位

第25组课程项目。成员为陈锦鸿、曾昭晟、吕海齐。提供openKylin原生Qt桌面应用、Python只读扫描器及Agent Skill。v1.2新增独立的人工确认清理页面；Agent Skill仍仅提供只读扫描。首次运行建议使用生成的演示目录。

## 快速开始

### openKylin原生桌面应用（推荐）

把随附的Debian安装包放到openKylin中，在安装包所在目录运行：

```bash
sudo apt install ./openkylin-disk-diagnose_1.5.6_all.deb
openkylin-disk-diagnose
```

也可在应用菜单搜索“磁盘空间诊断”。依赖为Python 3和PyQt5；缺少依赖时apt需要联网获取。v1.1提供指标卡片、类型环图、大文件占用条、分表排行、浅色/深色/跟随系统主题和Kylin Bot接入入口。“分析选项”展开排行阈值等参数。小屏窗口可滚动查看。扫描在后台线程运行，上次目录、选项和主题保存在当前用户的`~/.config/CourseGroup26/DiskDiagnose.conf`。

安装后可直接使用命令`openkylin-disk-scan`调用相同扫描核心。卸载应用：

```bash
sudo apt remove openkylin-disk-diagnose
```

卸载软件包后，已导出的报告、用户配置及单独安装的Agent技能保留在用户目录。桌面入口和程序文件由包管理器移除。

只使用源码时：

```bash
sudo apt install python3-pyqt5
python3 scripts/desktop_app.py
```

原生应用运行时不联网，也不启动网页服务。Agent若使用云端模型，其联网和数据传输由Agent宿主负责，详见SKILL.md。

### 浏览器兼容界面

解压后在项目文件夹打开终端。Windows运行：

```powershell
python scripts/start_gui.py
```

openKylin运行：

```bash
python3 scripts/start_gui.py
```

启动后会尝试打开默认浏览器。也可以手动访问 `http://127.0.0.1:8765`。输入实际目录路径，点击“开始分析”，查看概览、大文件排行、一级子目录排行、扩展名占比和跳过原因。JSON报告可通过界面按钮导出。

如果提示找不到python，Windows可尝试py。端口被占用时加 `--port 8766`。无需自动打开浏览器时加 `--no-browser`。关闭浏览器后服务仍在运行，回到终端按Ctrl+C退出。

界面只绑定本机127.0.0.1，页面资源内置，扫描结果展示在当前浏览器。每次启动生成页面请求令牌，禁止任意站点直接调用扫描接口。

### 答辩演示建议

先在openKylin应用菜单启动原生应用，用自己的测试目录扫描，讲解占用合计和文件数量。切换“大文件排行”和“一级子目录”，展示类型占比。选择文件并打开其所在文件夹。调整最小大小并重新扫描，解释排行变化。输入不存在的目录，展示错误提示。导出JSON，说明图形界面与Skill调用共享同一个扫描核心。最后在目标openKylin Agent中演示自然语言调用。

可以运行`python3 scripts/make_demo.py "$HOME/disk-diagnose-demo"`生成约30MiB的演示目录。样本扩展名仅用于展示分类，文件内容为生成数据，不能作为真实视频或压缩包打开。生成器拒绝使用已存在的目标目录。

### 命令行

解压后进入含本README的 `linux-disk-diagnose` 文件夹。使用Python 3.8及以上版本，无需pip安装。

Linux或openKylin终端运行：

```bash
python3 scripts/disk_diagnose.py "$HOME/Downloads" --format text
python3 scripts/disk_diagnose.py "$HOME/Downloads" --top-n 10 --min-size 104857600 --format json
python3 -m unittest discover -s tests -v
```

Windows可使用 `python` 或 `py` 替换 `python3`，目录换成实际路径。Windows默认统计逻辑大小，Linux默认使用已分配块。报告输出到标准输出，需要文件时可由终端重定向：

```bash
python3 scripts/disk_diagnose.py "$HOME/Downloads" --format json > report.json
```

报告含本机路径，分享前检查隐私。报告文件放在扫描目录之外，减少扫描期间写入对结果的影响。

## v1.5.6：柔和配色

空间地图改用雾蓝、薄荷绿和浅紫色，搭配深色文字、圆角与细留白；保留相同文件类型配色与全部交互。

## v1.4：矩形空间地图

分析目录后，侧边栏“空间地图”以矩形面积表示文件占用，按扩展名着色。悬停查看完整路径、大小及占当前扫描目录的比例；点击查看详情并打开所在文件夹；双击目录标题重新扫描该目录，点击“上一级”返回。

图中数据独立于Top N和排行大小阈值。扫描内存索引最多10000项，每个可见目录最多展开60项，最多显示三层图块；其余内容按真实汇总归入灰色“其他/未展开内容”。达到扫描预算时仅显示已扫描的部分，并明确提示。面积反映所选统计口径，不等于可回收空间。HTML导出仍为统计报告；交互地图在桌面端查看。Agent默认不生成地图索引。

## v1.3：演示、导航与清理反馈

空间概览右上角“生成演示数据”选择主文件夹内的保存位置，在后台新建带时间及随机后缀的独立目录（约49MiB）。生成的是明确标注的样本，不是有效安装包或应用；模拟的旧时间戳仅用于演示。目录已存在会拒绝覆盖，失败后可能留下未完成的样本目录供检查。生成完成自动填入分析与清理目录，选择逻辑大小；用户再点开始分析。已有扫描任务时仅提示样本位置，不打断任务。

“子目录”页双击记录可继续扫描，面包屑点击祖先目录或“上一级”会重新分析对应目录。保留统计口径和排行阈值，清空搜索条件；正在扫描时导航暂时禁用。进入后回到概览，空目录和权限错误沿用原来的提示。

清理完成按实际操作记录分别统计已移入、失败/待核对和未处理数量，并展示已移入文件的逻辑大小；不将其当作释放容量。可查看完整失败原因、跳转操作记录或打开Linux系统回收站。取消只停止后续文件，已经移入的文件可从记录恢复。恢复成功/失败有独立文字反馈。系统回收站打不开时提示从文件管理器进入。

## v1.2：空间概览、清理与录屏

v1.2.1更新视觉布局：深绿侧栏、无边框内容分区、真实容量仪表、大字容量与轻量标签导航。保留v1.2的分析、清理和恢复流程。

左侧导航包含“空间概览、文件分析、清理候选、操作记录”。空间概览显示主文件夹所在磁盘的总量、已用与剩余容量；它与所选目录的扫描合计不同。

文件分析提供真实目录项/文件计数和取消按钮，取消返回部分结果。大文件列表可按大小排序，按文件名/路径搜索和扩展名筛选；筛选只作用于当前排行，不代表搜索了全部文件。排行条数可在“分析选项”调整。HTML与JSON均导出本次报告，HTML内置样式、不联网，文件路径已转义。短窗口中导出按钮固定在滚动区外。

清理候选规则：默认至少30天未修改、逻辑大小至少0MiB，只列`.deb`、`.rpm`、`.iso`。仅支持当前主文件夹内非隐藏子目录；跳过链接、硬链接、其他挂载点和配置目录。候选扫描最多30秒、10万目录项、2000条候选，触及限制或取消会标记部分扫描。旧日期和扩展名不是无用文件的证明，所有候选默认不勾选。

用户勾选后点击移入回收站，在确认对话框可展开完整路径。执行前再次校验路径、大小、修改时间和文件身份；变化的文件拒绝处理。实际操作交给Linux GIO系统回收站，依赖`python3-gi`与`gvfs`。不支持回收站时停止并记录失败，不回退为永久删除。仍存在普通桌面文件操作与并发文件变化的边界，勿在恶意并发替换路径的目录中使用。

“操作记录”保存于`~/.local/share/openkylin-disk-diagnose/operations.sqlite3`，记录开始、成功、失败和恢复状态。恢复前检查回收站原路径/大小、当前目标和父目录，拒绝覆盖已存在的同名文件。如果回收站被外部清空或无法关联条目，需在系统回收站核对，不能保证恢复。操作记录最多显示最近500条。移入同盘回收站通常仍占空间，因此界面不把移入数量宣称为释放容量。本版本没有永久删除、清空回收站或定时自动删除功能。

录屏用新演示目录（约49MiB，文件及旧时间戳为生成数据，不是有效安装包或视频）：

```bash
python3 /usr/share/openkylin-disk-diagnose/scripts/make_demo.py "$HOME/disk-diagnose-demo-v12" --cleanup
```

建议顺序：空间概览→扫描该目录→查看大文件/筛选→导出HTML→清理候选选择该目录→默认30天条件应看到两个旧样本，共16MiB→只勾选一个移入回收站→操作记录恢复→文件管理器确认→Bot只读分析。近期rpm和AppImage不应被列为候选。

首次录制清理前，在openKylin桌面显式执行以下验收。它只新建一个唯一目录和4KiB样本，将该样本移入真实系统回收站后恢复并核对内容；不会操作其他已有文件。目录与验收JSON保留供检查：

```bash
python3 /usr/share/openkylin-disk-diagnose/scripts/verify_cleanup_target.py --run
```

当前开发环境已检查清理规则、界面确认流程与隔离测试回收站；真实GIO回收站和恢复必须以上述目标系统验收为准。

## 扫描参数

| 参数 | 默认值 | 含义 |
| --- | --- | --- |
| path | 必填 | 本人授权分析的目录 |
| --top-n | 10 | 文件与一级子目录排行条数，1至100 |
| --min-size | 0 | 排行最小字节数，0至2^63−1，合计不受影响 |
| --metric | auto | allocated为已分配块，apparent为逻辑大小，auto按系统支持选择 |
| --allowed-root | 空 | 可选授权边界，目标目录必须位于其中 |
| --timeout | 30 | 扫描时间预算，秒，大于0且不超过3600 |
| --max-entries | 1000000 | 最多处理的目录项，1至10000000 |
| --max-depth | 128 | 最深子目录层级，1至256 |
| --format | json | json或text |

时间预算在目录项之间检查，底层文件系统调用自身的阻塞时间可能超过预算。需要强制截止时由Agent宿主设置进程超时。

## 统计口径

统计常规文件，提供大小排序、一级子目录递归汇总、扩展名汇总和比例。目录自身的元数据块不计入文件合计，所以结果可能与 `du` 不完全一致。Linux的已分配块按照 `st_blocks * 512` 换算。压缩、共享块、稀疏文件等会影响逻辑大小、块统计和实际可回收空间的关系。

以设备号和inode去重硬链接，空间归入首次遍历到的路径，跨目录硬链接的目录归属可能随枚举次序变化。跳过符号链接、Windows重解析点、特殊文件与不同设备的挂载点。遇到无权限、文件消失或限额时返回部分结果及原因，最多保留100条跳过明细，同时保留全部原因计数。

实时扫描会受到同时修改文件的影响。Linux使用目录句柄与O_NOFOLLOW打开子目录，减少符号链接替换带来的越界风险。Windows兼容路径采用路径检查，不能作为隔离恶意并发修改的安全沙箱。`--allowed-root`为工具边界检查，不替代系统权限隔离。

## JSON接口

`scan(path, top_n=10, min_size=0, metric='auto', allowed_root=None, timeout=30, max_entries=1000000, max_depth=128)` 可通过Python模块导入调用。参数错误抛出 `DiagnosisError`，含 `code`。命令行会将其转换为JSON错误。

成功或部分成功返回字段：

- `status` 为ok或partial，`root`为规范化目录，`generated_at`为UTC时间。
- `total_bytes`按所选口径计数，`apparent_bytes`始终是逻辑文件大小合计。
- `files`为去重后的文件数，`directories`为发现的子目录数。
- `top_files`和`top_directories`是包含path及bytes的数组，后者仅列一级子目录。
- `types`包含extension、bytes、files、percent。
- `skipped_counts`、`skipped_details`、`skipped_details_truncated`说明跳过情况。
- `parameters`、`metric`、`accounting`记录参数与口径。

退出码为0完成、3部分完成、2输入或根目录错误、130主动中断。2和130返回 `status=error` 与 `error.code/message`。例如目录不存在返回PATH_ERROR，目录无法读取返回ROOT_UNREADABLE。CLI参数解析失败也返回JSON。

## Agent接入

本项目按openKylin技能仓库的SKILL.md与scripts目录结构组织。安装软件包后，为当前用户安装Skill：

```bash
python3 /usr/share/openkylin-disk-diagnose/scripts/install_skill.py --agent kylin-bot
```

安装器支持`kylin-bot`、`openclaw`、`workbuddy`，拒绝覆盖既有技能。**不要加sudo**。根据本机Kylin Bot实际识别结果，v1.2改为扁平目录`~/.kylinbot/workspace/skills/linux-disk-diagnose`，不再额外套linux-generic。安装器只复制只读扫描脚本和说明，不向Agent分发清理实现。已有Bot技能可继续使用，不因桌面升级自动覆盖。

可用`/usr/bin/kylin-bot skills list`检查发现情况。Kylin Bot自带安装器也支持`skills install <本地技能目录>`并执行检查；界面入口仅复制文件，不将此操作等同于宿主审查或实际调用成功。

宿主必须支持加载SKILL.md并调用Python进程。仅复制文件不代表接入已经完成。当前交付未在openKylin系统级Agent框架中完成实机调用，需要在目标环境验证。

建议验收请求为“分析我下载目录中占用最大的五个文件，给出类型占比”。确认Agent能选择本Skill、传入已授权路径、读取JSON和解释partial状态。

v1.1也可从界面右上角“接入 Kylin Bot”安装。这个入口负责复制技能文件并提供调用指引，不包含内置聊天模型。安装后在实际Kylin Bot中重新加载技能或退出并重新打开，开启新对话后发送：

> 请使用 linux-disk-diagnose 技能，按逻辑大小分析 /home/bolic/disk-diagnose-demo，找出最大的3个文件并说明类型占比。

请把路径改为自己的演示目录。检查Bot的工具调用记录确实执行了本技能的`scripts/disk_diagnose.py`，返回含`status`、`top_files`、`types`等字段的JSON；再与桌面应用中的同目录、同口径结果对照。仅收到自然语言回复不算完成验收。如果技能已存在，安装器会拒绝覆盖，需先检查并备份旧技能后再更新。云端模型可能接收路径和报告，联调先使用生成的演示目录。

如果Bot未发现技能，先检查终端安装器是否成功，并在Bot技能管理中查看`linux-disk-diagnose`。具体界面名称以当前Bot版本为准，不将其他AI助手的聊天页面视为本Skill接入成功的证据。

## 目标环境验证

在openKylin桌面会话中执行以下命令，输出系统版本、完整测试日志与原生界面检查结果，另存一张实际Qt窗口截图：

```bash
python3 /usr/share/openkylin-disk-diagnose/scripts/verify_target.py --gui --output "$HOME/disk-target-verification.json"
```

此脚本仅在识别到openKylin系统时生成验收记录。自动检查不替代Agent自然语言联调，记录中的Agent调用状态默认明确标为未验证，需附实际Agent交互证据。

## 三人协作

陈锦鸿负责扫描统计与边界处理，曾昭晟负责Skill接口与Agent联调，吕海齐负责测试文档与发布。上述分工沿用开题方案，本次代码由AI辅助生成，后续应由成员实际复核和运行。需求通过Issue记录，修改通过PR交叉评审，版本发布附测试结果及贡献记录。

## 许可证与参考

代码采用MulanPSL-2.0，见LICENSE。参考Python文件系统API与openKylin技能目录规范。

- https://docs.python.org/3/library/os.html
- https://gitee.com/openkylin/openkylin-skills/blob/master/docs/how-to-add-skill.md
- https://gitee.com/openkylin/openkylin-skills （Agent目录布局）

## v1.5.6 界面精简

工具栏改为纯文字；磁盘概览去除宣传标题、快捷入口上方标题和底部说明文字。清理候选的天数及最小大小改为可编辑下拉选择，支持常用值和自定义整数，单位单独显示，移除上下微调按钮。

## v1.5.6 导出兼容处理

HTML和JSON导出使用Qt自带保存对话框，避开系统原生文件选择器；捕获导出流程的Python异常并显示错误，成功后在状态栏显示保存位置。尚需在目标openKylin环境复测点击导出的退出问题。

## v1.5.6 清空操作记录

操作记录页增加“清空全部记录”。默认取消，确认后删除数据库全部历史（包含列表500条显示上限之外的记录），不操作文件和系统回收站。清空后不能再通过本软件的这些记录恢复，请使用系统回收站。清理或恢复进行中不允许清空。成功显示实际清除条数，失败显示原因。

## v1.5.6 打开文件夹兼容处理

文件列表、子目录列表及空间地图的打开位置功能改为独立进程调用peony（缺失时调用xdg-open），避开Qt平台URL处理器。路径作为独立参数传递，不经shell；检查目录存在性，异步报告启动和进程失败。尚需在目标openKylin环境复测此前点击即退出的问题。
