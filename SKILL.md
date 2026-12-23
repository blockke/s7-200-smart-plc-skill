---
name: s7-200-smart-plc
version: "1.0.2"
display_name: "S7-200 SMART PLC 编程"
display_name_en: "S7-200 SMART PLC Programming"
description: "编写、审查和调试西门子 S7-200 SMART PLC 程序（STEP 7-Micro/WIN SMART，含 G2/V3）。支持梯形图 LAD、语句表 STL、功能块图 FBD 的程序设计、指令选型、I/O 地址分配、符号表编制、定时器与计数器编号选型、模拟量标定、PID、高速计数器与 PTO/PWM 脉冲输出、Modbus RTU / USS / PPI / 自由口 / 以太网 GET-PUT 通信、保持范围配置和 STL 静态检查。当用户提到 S7-200 SMART、200 SMART、200smart、MicroWIN SMART、CPU SR20/ST40/CR40s/ST60、.smart/.smartV3 项目、SM0.0、T33 定时器、VB/VW/VD 寻址、启保停、步序控制等西门子小型 PLC 任务时使用。"
description_zh: "面向西门子 S7-200 SMART（STEP 7-Micro/WIN SMART）小型 PLC 的编程助手。按 CPU 型号与固件版本规划 I/O 与 V 区地址，编写梯形图 LAD 和语句表 STL，编制符号表，选定定时器与计数器编号，配置保持范围，并覆盖模拟量标定、PID、高速计数器、PTO/PWM 脉冲输出以及 Modbus RTU / USS / PPI / 自由口 / 以太网通信。附带 STL 静态检查器与定时器选型计算器，可提前发现定时器编号误用、地址未对齐、地址越界、逻辑栈失衡等问题。注意：S7-200 SMART 不支持 SCL，也不属于 TIA Portal 产品线。"
description_en: "A programming assistant for Siemens S7-200 SMART small PLCs (STEP 7-Micro/WIN SMART). Plans I/O and V memory addresses for the exact CPU model and firmware, writes ladder (LAD) and statement list (STL) programs, builds symbol tables, selects timer and counter numbers, configures retentive ranges, and covers analog scaling, PID, high-speed counters, PTO/PWM pulse output, and Modbus RTU / USS / PPI / freeport / Ethernet communication. Ships with an STL static checker and a timer sizing calculator that catch timer number misuse, address misalignment, out-of-range addresses and unbalanced logic stacks early. Note: S7-200 SMART does not support SCL and is not part of the TIA Portal family."
examples_zh:
  - "用 200 SMART 写一个三段输送带顺序启动程序"
  - "帮我规划 ST40 的 I/O 地址和 V 区保持范围"
  - "检查这段 STL 有没有地址对齐和定时器编号问题"
examples_en:
  - "Write a three-stage conveyor sequential start program for S7-200 SMART"
  - "Plan I/O addresses and retentive V memory ranges for a CPU ST40"
  - "Check this STL for address alignment and timer number errors"
author: "xueziying"
license: "MIT"
---

# S7-200 SMART PLC 编程

编写和审查西门子 S7-200 SMART（STEP 7-Micro/WIN SMART）程序的专用技能。

## 首要事实：不要套用 TIA Portal 的知识

S7-200 SMART **不是** TIA Portal 产品线。凡是来自 S7-300/400/1200/1500 或 TIA Portal 的知识，对 200 SMART 多数是错的：

| 项目 | S7-200 SMART | TIA Portal 系（1200/1500） |
|---|---|---|
| 编程软件 | STEP 7-Micro/WIN SMART（V2.x / V3） | TIA Portal V17–V21 |
| 支持语言 | LAD / FBD / STL | LAD / FBD / SCL / STL(部分) / GRAPH |
| **SCL** | **不支持** | 支持 |
| 块结构 | MAIN + SBR(子程序) + INT(中断)，V3 另加 FB | OB / FB / FC / DB |
| 数据块 | 无 DB 概念，V 区 + 数据块初始值 | DB |
| 地址写法 | `I0.0`、`VW100`、`VD200`、`SM0.1` | `%IX0.0`、`%MW100`、`DB1.DBD4` |
| 定时器 | 编号决定时基，`T33, +100` | `TON` 实例 + IEC 时间 `T#2S` |

若用户提供 TIA Portal 的 SCL 或 S7-1500 风格代码，明确告知其无法用于 200 SMART，并改写为 LAD/STL。

## 交付形式：只能给文本，不能给工程文件

`.smart` / `.smartV3` 是 Micro/WIN SMART 的私有二进制格式，无法手写生成，也**不能**像 TIA 的 XML 那样从文本导入。因此本技能的交付物是**可手工录入的文本**：

1. **AWL 代码文件**（首选，便于全部导入到 STL 编辑器）
2. **STL 代码块**（便于整段粘贴到 STL 编辑器）
3. **LAD 梯形图的逐网络文字描述**（每网络的能流路径与指令盒参数）
4. **符号表 / 变量表**（地址 ↔ 符号 ↔ 数据类型 ↔ 注释，支持中文符号）
5. **I/O 分配表**与**保持范围**建议
6. **录入与调试步骤**（含 Micro/WIN SMART 菜单路径）

## 工作流程

### 第 1 步：确认硬件与版本（缺失则先问）

规格与指令集随型号/固件变化，必须先确认：

- **CPU 型号**：SR20/ST20/SR30/ST30/SR40/ST40/SR60/ST60（标准型）、CR20s/CR30s/CR40s/CR60s（经济型）、ST32 等 G2 新型号 → 见 `references/cpu-specs.md`
- **固件/软件版本**：V2.x（如 V2.8）还是 G2 的 V3（项目扩展名 `.smartV3`）。**V3 只能连固件 ≥3.0 的 CPU，V2.8 只能连 ≤2.8 的 CPU**，两版软件可同机共存
- **扩展模块与信号板**：EM DI/DT/DR/AI/AQ/AM/AR/AT，最多 6 个信号模块 + 1 个信号板（经济型不支持）
- **输出类型**：R（继电器，AC 供电，无高速脉冲输出）还是 T（晶体管，DC 供电，有 PTO/PWM）

### 第 2 步：规划地址（先分配，再写逻辑）

按 `references/memory-addressing.md` 规划：

- I/Q/M/V/SM/T/C/AI/AQ/S/L/SB 各区范围与对齐规则（**VW 必须偶数地址，VD/REAL 必须 4 的倍数**）
- V 区分区管理，避免后续冲突
- 需断电保持的数据 → 归入连续块，供"保持范围"组态（标准型上限 10KB，经济型 2KB）
- 定时器/计数器编号按 `references/timers-counters.md` 的时基表挑选，**编号一旦选定，时基即固定**

### 第 3 步：写程序

- 指令语法与陷阱见 `references/instruction-set.md`
- 程序组织（主程序/子程序/中断/高速计数器/脉冲输出/PID）见 `references/program-structure.md`
- 常用工艺模板（启保停、步序 SCR、报警锁存、模拟量标定与滤波、配方、产量计数）见 `references/patterns.md`
- 通信（Modbus RTU 主从、USS 变频器、PPI、自由口、以太网 GET/PUT）见 `references/communication.md`

### 第 4 步：静态检查（必须执行）

写完 STL 后，用内置检查器过一遍：

```bash
python scripts/check_stl.py <程序文件.stl> [--cpu SR40] [--fw v28|v30]
```

检查内容：未知指令、操作数个数、定时器编号与类型是否匹配、同一编号同时用作 TON 和 TOF、定时器重复使用、VW/VD 地址对齐、T/C/I/Q/M/V 地址越界、LPS/LRD/LPP 逻辑栈配对、FOR/NEXT 配对。

需要快速算定时器设定值时：

```bash
python scripts/timer_calc.py --delay 5000 --fw v28
```

### 第 5 步：给出录入与验证步骤

- 提示 STL 编辑器粘贴方式、符号表录入、系统块 CPU 型号/版本必须与实物一致（否则下载失败）
- 提示"保持范围"组态路径：项目树 → 系统块 → 保持范围
- 提示下载 `Ctrl+D`、RUN/STOP 切换、程序状态在线监视、状态图表
- 列出**本程序依赖的假设**（I/O 电气特性、传感器常开/常闭、变频器参数等）

## 硬性规则（违反即编译报错或运行异常）

1. **不支持 SCL**。需要循环时用 STL 的 `FOR`/`NEXT`，不要写 `IF...THEN...END_IF`。
2. **定时器编号决定时基**。`T7` 只能作 TONR，不能作 TON/TOF；1ms 的 TON/TOF 只有 T32/T96。
3. **同一编号不能既作 TON 又作 TOF**，也不能同一编号被两处定时器指令使用。
4. **子程序被多次调用时不能使用定时器**。改为放在主程序，或改用 `BGN_ITIME`/`CAL_ITIME`。
5. **100ms 定时器每个扫描周期只能执行一次**（指令执行时刷新）；10ms 定时器在扫描周期开始刷新；1ms 不与扫描周期同步。
6. **VW 偶数地址，VD/REAL 4 的倍数**。`VW101`、`VD102` 是非法地址。
7. **保持区不要高频写入**。永久存储器擦写寿命约 10 万次，参数应在确认键/上升沿时一次性写入。
8. **CPU 型号与固件版本必须与实物一致**，否则下载失败或程序不运行。
9. **经济型 CR 系列**无信号板/信号模块扩展、无高速脉冲输出、无实时时钟、无 microSD、保持区仅 2KB。
10. **R 型（继电器输出）CPU 无高速脉冲输出**，需要 PTO/PWM 必须选 T 型。

## 输出要求

- 输出AWL格式文档，文件编码采用GBK
- STL 代码中每个网络加 `//` 中文注释，注明工艺意图而非语法
- 给出完整符号表（地址、符号名、数据类型、注释），符号名用中文或英文均可（Micro/WIN SMART 支持中文符号）
- 明确标注哪些地址需配置保持
- 明确标注不确定、需现场确认的假设
- 若需求超出 200 SMART 能力（如需 SCL、大量 DB、完整 PROFINET、OPC UA），直接说明并建议改用 S7-1200/1500

## 参考文件索引

| 文件 | 内容 |
|---|---|
| `references/cpu-specs.md` | CPU 型号、订货号、I/O 点数、存储区、扩展能力、通信资源 |
| `references/memory-addressing.md` | 存储区范围、寻址方式、对齐规则、SM 特殊存储器、保持范围 |
| `references/instruction-set.md` | STL/LAD 指令语法、操作数格式、常见陷阱 |
| `references/timers-counters.md` | 定时器编号与时基表、刷新规律、计数器、延时扩展方案 |
| `references/program-structure.md` | POU 结构、子程序、中断、HSC、PTO/PWM、PID |
| `references/communication.md` | PPI、自由口、Modbus RTU、USS、以太网 GET/PUT |
| `references/patterns.md` | 常用工艺模板（启保停、步序、报警、模拟量、配方） |
