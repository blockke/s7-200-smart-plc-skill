# s7-200-smart-plc-skill

西门子 **S7-200 SMART** PLC 编程技能（STEP 7-Micro/WIN SMART，含 G2/V3）。

## 覆盖范围

- 程序设计：梯形图 LAD、语句表 STL、功能块图 FBD
- I/O 与 V 区地址规划、符号表编制、保持范围配置
- 定时器 / 计数器编号与选型（时基表、刷新规律）
- 模拟量标定、滑动滤波、断线检测、PID 回路
- 高速计数器 HSC、PTO/PWM 高速脉冲输出
- 通信：Modbus RTU 主从、USS 变频器、PPI、自由口、以太网 GET/PUT、开放式用户通信
- 附 STL 静态检查器与定时器选型计算器

## 目录结构

```
├── SKILL.md                          # 技能主文件（工作流程、硬性规则、输出要求）
├── references/
│   ├── cpu-specs.md                  # CPU 型号、订货号、I/O 点数、存储区、扩展能力、通信资源
│   ├── memory-addressing.md          # 存储区范围、寻址方式、对齐规则、SM 特殊存储器、保持范围
│   ├── instruction-set.md            # STL/LAD 指令语法、操作数格式、常见陷阱
│   ├── timers-counters.md            # 定时器编号与时基表、刷新规律、计数器、延时扩展方案
│   ├── program-structure.md          # POU 结构、子程序、中断、HSC、PTO/PWM、PID
│   ├── communication.md               # PPI、自由口、Modbus RTU、USS、以太网 GET/PUT
│   └── patterns.md                   # 常用工艺模板（启保停、步序、报警、模拟量、配方等）
└── scripts/
    ├── check_stl.py                  # STL 静态检查器
    └── timer_calc.py                 # 定时器选型与设定值计算器
```

## 脚本用法

```bash
# STL 静态检查：未知指令、操作数个数、定时器编号/类型匹配、地址对齐与越界、逻辑栈配对、FOR/NEXT 配对
python scripts/check_stl.py <程序文件.stl> [--cpu SR40] [--fw v28|v30]

# 定时器选型：按延时（毫秒）列出各时基方案并给出推荐编号
python scripts/timer_calc.py --delay 5000 --fw v28
```

## 重要约束

- S7-200 SMART **不支持 SCL**，也不属于 TIA Portal 产品线；不要套用 S7-1200/1500 或 TIA 知识。
- `.smart` / `.smartV3` 为 Micro/WIN SMART 私有二进制格式，技能交付物为可手工录入的文本（AWL / STL / LAD 文字描述 / 符号表 / I/O 分配表）。
- CPU 型号与固件版本必须与实物一致，否则下载失败或程序不运行。

## 许可证

MIT
