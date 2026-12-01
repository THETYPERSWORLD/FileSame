# FileSame 1.0.0

判断两个文件是否**完全一致**。专门解决 Windows 文件冲突框只给「大小 + 修改时间」、看不出内容是否相同的问题。

## 跑法

| 场景 | 命令 / 操作 |
| --- | --- |
| 日常用（窗口） | 双击 `filesame.bat`，把两个文件拖进窗口，或点「浏览」 |
| 带路径直接比 | `filesame.bat "D:/a.txt" "D:/b.txt"`（也可把两个文件拖到 bat 上） |
| 资源管理器多选 | 选中两个文件 → 右键「发送到」→ FileSame（`filesame.bat` 的快捷方式放进 `%APPDATA%\Microsoft\Windows\SendTo`） |
| 脚本 / 批量 | `python main.py --cli A B`，退出码 0 一致 / 1 不一致 / 2 无法比较 |
| 机器可读 | `python main.py --cli --json A B` |

## 判定规则（按顺序，能早停就早停）

1. 路径相同或同一硬链接 → 一致，不读内容
2. 大小不同 → 不一致，不读内容
3. 等长 → 顺序读一遍（8 MiB 一块），同一趟里同时算 SHA-256 并定位首个不同字节
4. SHA-256 相同 → 一致；不同 → 不一致，给出首个差异偏移和两侧 64 字节 hex（界面显示各 32 字节，避免大字号下超出屏幕）

只读一遍是因为差异定位在块内用一次 XOR + `bit_length` 完成，不需要第二遍回读。

## 目录

```
FileSame/
  main.py              入口：参数解析，决定开窗还是 --cli
  core/compare.py      判定内核，纯函数，无界面依赖
  ui/gui.py            tkinter 窗口：三态结论、完整 SHA、帮助弹窗
  ui/drop.py           WM_DROPFILES 拖拽（纯 ctypes，无第三方库）
  filesame.bat         双击 / 拖拽用的启动壳
  filesame.ico         窗口与任务栏图标
  build.bat            打包：PyInstaller onedir
  filesame.spec        PyInstaller 配置（文件夹形式，窗口无黑框）
  tools/selfshot.py    开发用截图脚本：python tools/selfshot.py A B out.png [100] [help]
```

## 打包（文件夹形式）

产物默认输出到 `E:\WorkData\DevRelease\FileSame\`（工作区外，避免继承 Low 完整性标签导致双击弹「无法验证发布者」，见 `ISSUES.md` I-002）。只做 onedir（不追求单文件）：启动更快，整个目录拷走即可用。双击 `build.bat`，或指定输出目录：

    python -m PyInstaller --noconfirm --clean --distpath E:\WorkData\DevRelease filesame.spec

- exe 是 windowed，双击不闪黑框；带 `--cli` 跑时会 `AttachConsole` 挂回父控制台，输出与退出码（0 一致 / 1 不一致 / 2 无法比较）照常可用。
- `filesame.ico` 由 spec 的 `datas` 打进 `_internal`，窗口与任务栏图标不变。
