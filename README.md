# PooCoastAir — 楼梯族参数批量编辑面板

一个 [pyRevit](https://github.com/pyrevitlabs/pyRevit) 扩展：在 **一个面板** 里列出 Revit 项目中
**全部楼梯族类型及其所有参数**，用可编辑表格集中修改，不用再逐个打开族编辑器，
也不用在一个个「类型属性」对话框之间来回翻找。

> 一个项目里十几个楼梯族、几十个参数，改一轮设计条件（层高变了、踢面踏面要统一）
> 以前要开十几次族 / 类型对话框。现在打开一个面板，改完点「应用」就行。

## 功能

### 楼梯参数批量编辑（主工具）

- **全量收集**：自动收集项目中的楼梯相关类型 —— 楼梯、梯段、平台、支撑/梯梁
  （类别按 Revit 版本逐项容错，缺失的类别自动跳过，兼容 2021–2025）
- **可编辑表格**：行 = 族类型 × 参数（取全部类型参数的并集，常用参数排在前面：
  最大踢面高度、最小踏面宽度、梯段最小宽度、最大踏步数……其余参数按名称排序）
- **暂存编辑**：改动先暂存在面板里并标为「已修改」，状态栏实时显示「已修改 N 项」；
  点「放弃修改」可一键还原，关掉面板不会动模型
- **按类型校验与换算**：按参数 `StorageType` 校验和转换 —— 长度参数按 **mm** 显示与输入
  （内部英尺自动换算、0.1mm 取整），整数、文本各自校验；只读参数和 `ElementId`
  参数锁定不可编辑
- **软提示**：踢面/踏面组合做 2h+b 舒适度检查，落在常用 600–630mm 之外只给提示，不拦应用
- **单事务应用**：点「应用」后所有改动在一个名为「批量修改楼梯族参数」的事务里写入，
  一次 Ctrl+Z 全部撤销；任一类型写入失败则整批回滚，并逐项报告错误
- **搜索与过滤**：按类别/族/类型/参数名搜索，按类别下拉过滤，「只显示已修改」开关
- **CSV 工作流**：导出 CSV 到 Excel 批量编辑，再导入回写到面板（按 族+类型+参数 匹配，
  不按行号），导入后仍走同一套校验与单事务应用

### 批量编号（附带工具）

为选中的构件按类别 / 标高 / 元素 ID 顺序批量写入编号（实例文本参数，支持前缀、
起始序号、补零位数）。写入前校验参数存在且可写、为文本类型，并检查计划编号
是否已被其他构件占用；全部写入在一个事务内完成，失败自动回滚。

## 安装

1. 安装 [pyRevit](https://github.com/pyrevitlabs/pyRevit)（≥ 4.8）
2. 把本仓库克隆 / 下载到 pyRevit 的扩展目录，例如：

   ```
   %APPDATA%\pyRevit\Extensions\
   └── PooCoastAir.extension\      ← 本仓库的这个文件夹
   ```

   或在 pyRevit Settings → Custom Extension Folders 里添加本仓库所在路径
3. 重载 pyRevit（pyRevit → Reload），功能区会出现 **PooCoastAir** 选项卡，
   包含「楼梯」面板（楼梯参数批量编辑）和「工具」面板（批量编号）

## 使用（楼梯面板）

1. 打开任意包含楼梯的项目文件，点击 **楼梯参数批量编辑**
2. 面板列出全部楼梯类型与参数；灰色 / 标「只读」的行是公式驱动或系统计算参数，不能改
3. 直接在「值」列改：长度填 mm 数字（可带 `mm` 后缀），改过的单元格会标「已修改」
4. 需要大批量调整时：**导出 CSV** → 在 Excel 里改 Value 列 → **导入 CSV** 回到面板核对
5. 点 **应用**：校验通过后在一个事务内写回模型；不满意按一次 Ctrl+Z 整体撤销

CSV 格式与导入匹配规则见 [docs/csv-format.md](docs/csv-format.md)，
面板细节与已知限制见 [docs/stair-panel.md](docs/stair-panel.md)。

## 兼容性

| 项 | 范围 |
|---|---|
| Revit | 2021 – 2025 |
| pyRevit | ≥ 4.8（IronPython 2.7） |
| 操作系统 | Windows（pyRevit 要求） |

## 截图

_（待补：面板全景 / 已修改暂存状态 / CSV 导入结果）_

- [ ] 面板全景：十几个楼梯类型同屏
- [ ] 编辑暂存：已修改高亮与状态栏计数
- [ ] 应用结果：模型中参数已更新 + 单次撤销演示

## 项目结构

```
PooCoastAir.extension/
├── extension.json
├── lib/stairtools/          # 纯逻辑 (无 Revit 依赖, 可独立测试)
│   ├── convert.py           # 英尺 <-> mm 换算与数值解析
│   ├── params.py            # 参数快照 / diff / 校验 / 2h+b 软提示
│   └── csvio.py             # CSV 导出 / 导入匹配回写
└── PooCoastAir.tab/
    ├── Stairs.panel/BatchEditStairs.pushbutton/   # script.py + panel.xaml + bundle.yaml
    └── Tools.panel/BatchNumber.pushbutton/        # script.py + bundle.yaml
tests/                       # unittest, 只测 lib 纯逻辑: python3 -m unittest discover -s tests
docs/                        # 面板说明与 CSV 格式
```

## Roadmap

- [ ] 参数预设方案：把一组常用参数值存成方案，一键套用到多个类型
- [ ] 按标高 / 楼梯间批量筛选类型
- [ ] 导出时附带一份「修改前后对照」差异报告
- [ ] 扶手、栏杆类型的参数纳入同一面板

## English Summary

**PooCoastAir** is a pyRevit extension for Revit (2021–2025) that puts every
stair family/system type in a project — stairs, runs, landings and supports —
into a single editable grid panel. Instead of opening each family in the
Family Editor or hunting through Type Properties dialogs, you edit all type
parameters in one place: values are staged, validated and converted per
storage type (lengths shown/entered in mm), read-only and formula-driven
parameters stay locked, and everything is applied in **one transaction** so a
single undo reverts the whole batch. A CSV export/import round-trip supports
bulk edits in Excel, and a 2h+b comfort check (600–630 mm) warns softly
without ever blocking an apply. The extension also ships a batch-numbering
tool for model elements. MIT licensed.

## License

MIT © 2026 glad — 见 [LICENSE](LICENSE)
