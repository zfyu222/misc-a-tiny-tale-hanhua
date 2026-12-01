# Misc. A Tiny Tale 汉化项目

玩家可从 [GitHub Releases](https://github.com/zfyu222/misc-a-tiny-tale-hanhua/releases/) 下载补丁。

## 游戏信息
- 原名：Misc. A Tiny Tale
- 汉化译名：奇妙小故事
- 开发商及发行商：Tinyware Games
- 发行平台：Steam（Windows），2025-07-31 发售
- 本机版本：1.0.5，Steam Build 19456627（分别来自 `DefaultGame.ini` 与 Steam 安装清单）
- 引擎：Unreal Engine 4.22（来自本机程序的构建标识）
- 原语言：英语。Steam 商店标注界面、音频和字幕均为英文，简体中文不受支持。[Steam 商店](https://store.steampowered.com/app/1308940/?l=schinese)

## 游戏简介

Buddy 和 Bag Boy 是两个用零件拼成的小机器人。一场爆炸让金齿轮与垃圾从天而降，它们一路探访村落，通过平台跳跃探索环境、收集零件并帮助居民，逐步查清爆炸的来龙去脉。[Steam 商店](https://store.steampowered.com/app/1308940/)

## 汉化目标
- 范围：剧情、对话、菜单、设置、教程、交互、场景贴图文字及过场字幕
- 目标语言：简体中文
- 图片文字翻译：启用

## 图片文字流程
- 选择记录：`localization_project.json`，本项目启用。
- 启用时：常规解包 → `game-image-extract` → `game-translate`（常规/图片数据集独立）→ `game-image-repack` → 引擎回填。

## 技术栈
| 环节 | 工具 | 版本 |
|------|------|------|
| 提取 | repak / UAssetAPI / UModel | 0.2.3 / 1.1.0（UE4.22）/ Build 1590 |
| 翻译 | game-translate / translation_workflow.py | file-driven API，沿用本机工作区配置 |
| 回填 | UAssetAPI / repak / UE4 DDS Tools / DirectXTex Texconv | 1.1.0 / 0.2.3 / 0.6.1 / May 2026 |

## 文本提取
- 原包 `MiscATinyTale/Content/Paks/MiscATinyTale-WindowsNoEditor.pak`，V8A，挂载点 `../../../`，索引未加密。包内只有引擎和在线子系统的英文语言表，游戏文本存在游戏资产字段和蓝图字节码中。
- 解包后用 `Tools/AssetAdapter` 的 `scan` 模式检查游戏 Content 内全部 8,852 个资产与地图包。按包内类型名和地图扩展名筛出 1,354 个包，用 UAssetAPI 1.1.0 按 UE4.22 解码。7,498 个包未执行结构化解析，已解析包无失败及 RawExport。范围和计数见 `text-coverage.json`。
- `Tools/export_text.py` 导出 5,547 条单列记录、逐字段 mapping 和上下文。涵盖各章对话与说话人、选项、任务、菜单、设置、进度奖励、英文信件正文。排除已识别的模板、日志调试文字、纯数字和内部字符串。
- 对话样本及标题界面样本的 `.uasset` 空改写与原件字节一致。正式资源、蓝图字节码及运行时字体的验证结果见「回填」。视频和 Steam 客户端显示的成就独立于此文本扫描。

## 图片文字提取

- UModel Build 1590 在 UE4.22 模式导出 2,125 张游戏贴图，每张均绑定到纹理原包和对象。`ImageText/policy.json` 对 2,112 张去重贴图运行 RTX 5080 上的 PP-OCRv6 medium（CUDA），检出 12,248 个候选区域。选择性送本地 Qwen3-VL 8B 复核 400 张，有效回复 379 张，另外 21 张的原图均已另行查看。按策略与抽查路由完成 377 张视觉裁决，模型未检出不等于视觉确认。
- 用 `ImageText/supplement-policy.json` 复核三张最初因磨损或文字不是拉丁字母而漏过的贴图。另行运行同一 GPU OCR、本地 Qwen 和视觉核对。用 `Tools/merge_image_sources.py` 验证两次导出的原图来源、计划哈希及记录位置，合并为 258 条独立原文和 429 处位置，涵盖键鼠和手柄说明、设定集、标题、商标、建筑和包装标识。保留实体按键、解码表、尺子刻度及游戏虚构字符。
- 10 张图上的局部过小、磨损或低对比文字无法可靠逐字辨认，已保留其原图。能确认的段落已抽取，未决区域见 `misc-a-tiny-tale_images_text.mapping.json`。

### 过场字幕提取

- 对 12 个原始 MP4 取样 3,389 帧，使用 GPU PP-OCRv6 medium 生成 218 个候选段。对照接触表逐段核对，合并三处淡入淡出的识别变体，区分片尾旁白字幕与 19 个滚动制作名单识别结果。
- 字幕源文共 184 条，对应 196 处实测时轴位置。章末第九章视频的常规字幕位置未检出旁白字幕，整帧抽查看到的字样是场景道具；开机视频是制作方标志。源文件哈希、原文和逐处定位见 `misc-a-tiny-tale_cutscene_text.mapping.json`。

## 翻译
- 策略：按 `game-translate` 的 API 工作流，沿用已授权的工作区接口优先级与额度。项目配置见 `TranslateFiles/project_config.json`。
- 5,547 条常规源文已导入并完成术语提取。16 批独立术语审校已验收，冻结 85 个人物条目和 92 个其他专名或机制术语。审校恢复使用已保存回复和有绑定的原句，保留原始回复。
- 150 条随机试译完成，5 条标签与用词复测及 3 条角色术语复测通过。保护 UE 富文本标记（如 `<BLUE>`、`<SHAKE>`、`</>`）、命名变量和换行。方括号里的信件署名属于显示文本，可翻译。版本 4 将 Circuit 修订为「瑟基特」，保留「电路队长」称号中的双关。
- 5,547 条简体中文正式正文通过完整独立审校及最终结构、术语检查。按计分界面统一 34 处 `Difference Made` 为「改变值」。制作领地说明中的族群和分支关系参照当地组织说明。[Whadjuk Aboriginal Corporation](https://whadjuknoongar.org.au/about-the-corporation)
- 贴图译文 258 条，过场译文 184 条。两组分别使用独立的任务库，均通过试译、润色、独立审校与正式导出验收。贴图仿冒店统一为「办不到！」，过场沿用「发条造物」「招牌先生」「电路队长」等正文术语。图表刻度、实体按键字符和标志图案保留。

## 回填
- 常规文本以 `Tools/repack_text.py` 和 `Tools/AssetAdapter` 构建资源覆盖层。按逐字段映射核对原文，改写资源属性并重新解析。蓝图常量按原虚拟机长度写入 Unicode，并核对函数字节码长度，保留现有跳转地址。315 个蓝图字段在 81 个包中通过离线读回；试验用 LocRes 未能在窗口标题上验证，因此回填使用直接改写。
- `Tools/repack_textures.py` 读取正式贴图视觉验收清单，以原像素格式、尺寸和 mip 数量编码及导入。对键鼠教程样本的无改动 DDS 回填已通过，重新导出的字节与源 DDS 一致。
- 全量离线占位演练的 5,547 个字段、607 个包均通过读回验证。`repak pack --version V8A` 生成隔离样本 PAK，覆盖后的测试配置已改变隔离副本的窗口标题。
- 隔离副本用独立存档目录，实测标题界面两套配置的 10 个文本字段和补字后的三个 `.ufont` 资产。1100×650 主菜单截图 `Work/IsolatedChineseRuntime.png` 显示读取存档、新游戏、操作说明、设置和退出游戏均正常显示。主菜单和中文字体通过 1100×650 下的初次运行验证。
- 正式正文包 `Work/BodyOverlayVerified.pak` 的 5,539 个改写字段和 607 个包均通过逐字段读回。三个使用较长译文的蓝图保留 16 至 18 位十六进制本地化键，构建检查包括键碰撞和 VM 字节码长度。正式包包含 1,217 个资源文件。
- `Tools/repack_fonts.py` 按最终译文补入 Noto Sans SC 字形至三个游戏 `.ufont`，保留原字形和字宽。使用试译字库离线验证通过。
- `Tools/install_local.ps1` 校验 Steam Build 与载荷 SHA-256，在游戏的 `Content/Paks` 内添加 `MiscATinyTale_SC_P.pak`。隔离验证已覆盖初次安装、重复执行及升级备份。
- 三批贴图共交付 108 张改绘图、109 个纹理资源包和 340 处改绘区域。逐图检查排字、清字后底纹和英文重影，逐包检查 DDS 尺寸、像素格式、mip 层级及写入数据。
- 全量覆盖包包含 1,448 个文件，PAK 索引已与构建文件逐项比对。已同步至本机 Steam Build 19456627，安装后的 SHA-256 为 `7fd4589edad32d8a85660e80897779db171bec16d39b5626a02901487bee81a5`。隔离副本实测手柄操作页、第一章数据面板及过场播放器。使用最终覆盖包启动后，中文标题图及主菜单实测通过，截图见 `Work/IsolatedFinalTitle.png`。
- `Tools/localize_cutscene.py` 定位原字幕字形并修补画面，以 FFmpeg 7.1 和 H.264 NVENC 编码 10 段中文过场，覆盖 196 处字幕。原 AAC 流直接复制并逐段核对字节哈希，视频逐段核对帧数、1920×1080 分辨率、60 fps、时长及逐条字幕接触表。第一章原声中文字幕在游戏内播放正常。
- `Tools/install_cutscenes.ps1` 已将 10 段视频同步至本机。安装文件及原件备份均已回读核对 SHA-256，回执见 `Work/CutsceneInstallReceipt.json`，原件在 `Work/InstallBackup/Movies`。
- 隔离测试曾因 NTFS 硬链接覆盖本机第一章视频。Steam 校验重新下载了该片原件，恢复后的 SHA-256 为 `382998225e2d389c92898e546949dfa75ae3d505f95a723550b8ec900cd9c476`，与测试前一致，已单独备份后再安装中文字幕版。

## 已知问题

- 场景中尺寸过小或磨损严重的文字、未发现正式章节引用的演示版超时提示贴图、片尾滚动名单和制作方标志保留原样。第九章视频和启动视频未发现需替换的旁白字幕。
- 少数过场的高亮或复杂背景在字幕附近可见轻微清字修补痕迹。运行验证为针对性抽查。

## 对外发布

- 首发包为 `奇妙小故事_子非鱼汉化1.0.zip`，适配 Steam Windows 1.0.5（Build 19456627）。安装后从 Steam 启动。ZIP 大小为 242,763,480 字节，已通过 ZIP CRC、清单及全部载荷 SHA-256 校验。[玩家说明](Dispatch/补丁说明.txt) · [归档校验值](Dispatch/ZIP-SHA256.txt)
- 包内包括正文、字体和贴图覆盖包，以及 10 段过场的 196 处字幕字形、清字遮罩和时轴。安装器校验原游戏视频后在本机生成中文字幕版，保留原 AAC 音轨并备份原片供卸载恢复。首次安装从 PyPI 获取 SHA-256 锁定的 FFmpeg 工具。玩家无需预装 Python。
- [正文实机验收](TranslateFiles/reports/in_game_check.json)覆盖主菜单、手柄操作页、第一章章节任务状态和袋仔开场对白。正式译文哈希与原本安装版一致。
- 最终 ZIP 在带空格和中文的隔离路径通过首次安装、重复安装及卸载回放。十段视频通过编码、帧数、时长和原声哈希校验，卸载逐一恢复英文原件并核对设置哈希。第一章生成的视频通过游戏内播放抽查。[安装验收](Dispatch/install-verification.json)
- [发布封面](Dispatch/Artwork/title.jpg)使用 ImageGen 编辑 Steam 商店官方横幅。[素材来源](Dispatch/Artwork/source.json)
- 首发 ZIP 和安装说明发布于 GitHub。[下载](https://github.com/zfyu222/misc-a-tiny-tale-hanhua/releases/)

### 开发工程入口

- 正文：[译文](misc-a-tiny-tale_text_translated.csv)、[字段映射](misc-a-tiny-tale_text.mapping.json)、[回填工具](Tools/repack_text.py)及 [UAssetAPI 适配器](Tools/AssetAdapter/AssetAdapter.csproj)。
- 贴图：[译文](misc-a-tiny-tale_images_text_translated.csv)、[纹理映射](misc-a-tiny-tale_images_text.mapping.json)、[纹理回填](Tools/repack_textures.py)及[字体回填](Tools/repack_fonts.py)。
- 过场：[译文](misc-a-tiny-tale_cutscene_text_translated.csv)、[时轴映射](misc-a-tiny-tale_cutscene_text.mapping.json)和[本地视频回填工具](Tools/localize_cutscene.py)。本地生成依赖 Python 的 OpenCV、NumPy、Pillow、CJK 字体和 FFmpeg/ffprobe。
- 资源从自有 Steam 19456627 版本提取。使用 `repak unpack --output <工作目录> <原始PAK>` 获取资源，运行对应 Python 工具的 `--help` 核对路径参数，使用 `repak pack --version V8A <覆盖层目录> <输出PAK>` 生成覆盖包。贴图闭环还依赖原始 DDS 导出、改绘图和视觉验收清单，独立于公开译文本身。中文过场从原始 MP4 处理，不以游戏原文件作为工程附件。

### 首发包构建

1. 在 Windows 使用 Python 3.12，准备 OpenCV、NumPy、Pillow 和 PyInstaller。运行 [字幕数据构建工具](Tools/release_cutscene_data.py) 的 `--help`，指定正式过场译文、正式映射、质量报告、过场验证清单、原版 MP4 和 Noto Sans SC，把字形与遮罩导出成 `caption-data.zip`。
2. 用 `python -m PyInstaller --onedir --name RenderCaptions --distpath <目录> Tools/render_release_cutscenes.py` 构建 [本机字幕生成器](Tools/render_release_cutscenes.py)，保留运行时各组件的许可证。FFmpeg 地址和 SHA-256 由 [依赖清单](Tools/release_ffmpeg.json) 固定。[第三方组件](Tools/release-third-party.txt)
3. 从本机安装配置生成 `installer-config.json`。覆盖包为附加 PAK，配置的原件清单只收录 10 段英文视频及各自的 SHA-256。在 StaticHanHua 兼容工作区应用 [打包程序兼容补丁](Tools/release-packaging-support.patch) 时使用 `git apply --unidiff-zero`。随后运行 [首发打包入口](Tools/build_player_release.py) 并传入构建目录、便携运行时、经测试的 PAK 和下载地址。[玩家安装入口](Tools/install_player_release.ps1)

## 版本记录
- 2026-11-27 - 初始化汉化项目工作区（start-translate skill）
- 2026-11-27 - 安装并核验全量简体中文覆盖包及 10 段中文字幕过场。
- 2026-12-01 - 构建并验收 1.0 发布 ZIP。
