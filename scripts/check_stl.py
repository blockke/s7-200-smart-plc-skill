#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
S7-200 SMART STL 程序静态检查器

用法:
    python check_stl.py <program.stl> [--cpu SR40] [--fw v28|v30] [--quiet]

检查项:
  [错误] 未知指令 / 操作数个数不符
  [错误] 定时器编号与定时器类型不匹配（TON/TOF vs TONR）
  [错误] 同一编号被多个定时器指令使用 / 同一编号同时作 TON 和 TOF
  [错误] VW/VD/AIW/AQW 地址未对齐（VW 偶数, VD 4 的倍数, AIW/AQW 偶数）
  [错误] 地址越界（按 CPU 型号与固件版本）
  [错误] LPS/LRD/LPP 逻辑栈不配对、嵌套超 9 层
  [错误] FOR/NEXT 不配对
  [错误] 主程序缺少 MEND
  [警告] 定时器指令出现在子程序中（被多次调用时会时序错乱）
  [警告] 100ms 定时器在同一网络内被多次执行
  [警告] 定时器设定值 PT 超过 32767
  [警告] 同一输出位在多个网络被赋值
  [警告] S/R 指令的连续位数越界
  [警告] 未知操作码（可能是库指令，确认拼写）

退出码: 0 = 无错误（可有警告）; 1 = 有错误; 2 = 用法/文件错误
"""

import argparse
import re
import sys
from collections import defaultdict

# ---------------------------------------------------------------------------
# CPU 规格
# ---------------------------------------------------------------------------

# V 区最大字节地址（按数据存储区大小）
V_MAX = {
    "SR20": 8191, "ST20": 8191,
    "SR30": 12287, "ST30": 12287,
    "SR40": 16383, "ST40": 16383,
    "SR60": 20479, "ST60": 20479,
    "CR20": 8191, "CR30": 8191, "CR40": 8191, "CR60": 8191,
    "CR20S": 8191, "CR30S": 8191, "CR40S": 8191, "CR60S": 8191,
}

I_MAX = 31      # I0.0 - I31.7
Q_MAX = 31      # Q0.0 - Q31.7
M_MAX = 31      # M0.0 - M31.7
S_MAX = 31      # S0.0 - S31.7
L_MAX = 63      # LB0 - LB63
C_MAX = 255     # C0 - C255
SM_MAX = 1599   # SM 区约 1600 字节
PT_MAX = 32767  # 定时器/计数器设定值上限

# ---------------------------------------------------------------------------
# 定时器时基表
# ---------------------------------------------------------------------------

def _ranges(*specs):
    """把 ('T0',) / (1, 4) / (32, 32) 形式统一成 (lo, hi) 列表"""
    out = []
    for s in specs:
        if isinstance(s, tuple) and len(s) == 2:
            out.append(s)
        else:
            out.append((s, s))
    return out


TONR_V28 = {
    1:  _ranges((0, 0), (64, 64)),
    10: _ranges((1, 4), (65, 68)),
    100: _ranges((5, 31), (69, 95)),
}
TONTOF_V28 = {
    1:  _ranges((32, 32), (96, 96)),
    10: _ranges((33, 36), (97, 100)),
    100: _ranges((37, 63), (101, 255)),
}
TONR_V30 = {
    1:  TONR_V28[1] + _ranges((256, 261)),
    10: TONR_V28[10] + _ranges((268, 291)),
    100: TONR_V28[100] + _ranges((316, 413)),
}
TONTOF_V30 = {
    1:  TONTOF_V28[1] + _ranges((262, 267)),
    10: TONTOF_V28[10] + _ranges((292, 315)),
    100: TONTOF_V28[100] + _ranges((414, 511)),
}

T_MAX = {"v28": 255, "v30": 511}


def timebase_of(num, kind, fw):
    """返回定时器号的时基(ms)，不属于该类型则返回 None"""
    if fw == "v30":
        table = TONR_V30 if kind == "TONR" else TONTOF_V30
    else:
        table = TONR_V28 if kind == "TONR" else TONTOF_V28
    for tb, rngs in table.items():
        for lo, hi in rngs:
            if lo <= num <= hi:
                return tb
    return None


def valid_timer_numbers(kind, fw):
    if fw == "v30":
        table = TONR_V30 if kind == "TONR" else TONTOF_V30
    else:
        table = TONR_V28 if kind == "TONR" else TONTOF_V28
    nums = []
    for rngs in table.values():
        for lo, hi in rngs:
            nums.extend(range(lo, hi + 1))
    return sorted(nums)


# ---------------------------------------------------------------------------
# 指令表（操作数个数）
# ---------------------------------------------------------------------------

# S7-300/400 或 TIA Portal 才有、200 SMART 不支持的指令 -> 正确写法
WRONG_OPCODES = {
    "FP": "EU（200 SMART 的上升沿是 EU，不是 FP）",
    "FN": "ED（200 SMART 的下降沿是 ED，不是 FN）",
    "OPN": "200 SMART 无 DB 概念，直接用 V 区地址",
    "L": "200 SMART 的装载用 LD（位）或 MOV*（数据），没有 S7-300 的 L 指令",
    "T": "200 SMART 没有 S7-300 的 T 传送指令，用 MOVB/MOVW/MOVD/MOVR",
    "TAK": "200 SMART 无此指令",
    "PUSH": "200 SMART 无此指令",
    "POP": "200 SMART 无此指令",
    "CALL_FC": "200 SMART 用 CALL 调用子程序",
    "SET": "200 SMART 用 S bit, N",
    "CLR": "200 SMART 用 R bit, N",
    "BEC": "200 SMART 用 RET",
    "BE": "200 SMART 用 MEND（主程序）或 RET（子程序）",
}

# SCL 关键字（200 SMART 完全不支持 SCL）
SCL_KEYWORDS = {
    "IF", "THEN", "ELSE", "ELSIF", "END_IF", "CASE", "OF", "END_CASE",
    "WHILE", "DO", "END_WHILE", "REPEAT", "UNTIL", "END_REPEAT",
    "VAR", "END_VAR", "VAR_INPUT", "VAR_OUTPUT", "VAR_IN_OUT",
    "VAR_TEMP", "FUNCTION", "FUNCTION_BLOCK", "END_FUNCTION",
    "DATA_BLOCK", "END_DATA_BLOCK", "REGION", "END_REGION",
    "GOTO", "EXIT", "CONTINUE", "RETURN",
}

ARITY = {
    # 位逻辑
    "LD": 1, "LDN": 1, "A": 1, "AN": 1, "O": 1, "ON": 1, "=": 1,
    "LDI": 1, "AI": 1, "ANI": 1, "OI": 1, "ONI": 1, "=I": 1,
    "S": 2, "R": 2,
    "NOT": 0, "EU": 0, "ED": 0, "AENO": 0,
    "ALD": 0, "OLD": 0, "LPS": 0, "LRD": 0, "LPP": 0, "LDS": 1,
    # 程序控制
    "END": 0, "MEND": 0, "RET": 0, "RETI": 0, "STOP": 0, "WDR": 0, "NOP": 0,
    "JMP": 1, "LBL": 1, "FOR": 3, "NEXT": 0, "CALL": 1,
    # 定时器 / 计数器
    "TON": 2, "TOF": 2, "TONR": 2,
    "CTU": 2, "CTD": 2, "CTUD": 2,
    "BGN_ITIME": 1, "CAL_ITIME": 2,
    # 传送
    "MOVB": 2, "MOVW": 2, "MOVD": 2, "MOVR": 2,
    "BLKMOV_B": 3, "BLKMOV_W": 3, "BLKMOV_D": 3,
    "SWAP": 1, "FILL": 3, "SHRB": 3,
    # 数学
    "SQRT": 2, "LN": 2, "EXP": 2, "SIN": 2, "COS": 2, "TAN": 2,
    "PID": 2,
    # 中断
    "ATCH": 2, "DTCH": 1, "ENI": 0, "DISI": 0, "CLR_EVNT": 1,
    # 通信
    "XMT": 2, "RCV": 2,
    # 运动
    "HSC": 1, "PLS": 1,
    # 时钟
    "READ_RTC": 1, "SET_RTC": 1, "READ_RTCX": 1, "SET_RTCX": 1,
    # 顺序控制
    "LSCR": 1, "SCRT": 1, "SCRE": 0,
    # 表格
    "ATT": 2, "FIFO": 2, "LIFO": 2, "FND": 3,
    # 字符串
    "SCPY": 2, "SCAT": 2, "SLEN": 2, "SSCPY": 3, "SFIND": 3,
}

# 正则族: (pattern, 最小操作数, 最大操作数)
FAMILIES = [
    (re.compile(r"^(LD|A|O)(B|W|D|R)(=|<>|>=|<=|>|<)$"), 2, 2),   # 比较
    (re.compile(r"^[+-](I|D|R)$"), 2, 2),                        # 加减
    (re.compile(r"^(MUL|DIV)$"), 2, 2),                         # 乘除
    (re.compile(r"^(INC|DEC)_(B|W|DW)$"), 1, 1),                # 加一减一
    (re.compile(r"^(WAND|WOR|WXOR)_(B|W|DW)$"), 2, 2),          # 逻辑运算
    (re.compile(r"^INV_(B|W|DW)$"), 1, 1),                      # 取反
    (re.compile(r"^(SHL|SHR|ROL|ROR)_(B|W|DW)$"), 3, 3),        # 移位循环
    (re.compile(r"^(BCD_I|I_BCD|B_I|I_B|B_I|ITB|BTI)$"), 2, 2),
    (re.compile(r"^(DI_I|I_DI|DI_R|I_R|DTR|ITD|DTI)$"), 2, 2),
    (re.compile(r"^(ROUND|TRUNC|ATH|HTA|SEG|ENCO|DECO)$"), 2, 2),
    (re.compile(r"^(LDR|LD)(=|<>|>=|<=|>|<)$"), 2, 2),
]

# ---------------------------------------------------------------------------
# 地址解析
# ---------------------------------------------------------------------------

RE_BIT = re.compile(r"^([IQMSV])(\d+)\.([0-7])$")
RE_BIT_SM = re.compile(r"^SM(\d+)\.([0-7])$")
RE_BYTE = re.compile(r"^(VB|MB|QB|IB|LB|SMB)(\d+)$")
RE_WORD = re.compile(r"^(VW|MW|QW|IW|LW|SMW)(\d+)$")
RE_DWORD = re.compile(r"^(VD|MD|QD|ID|LD|SMD)(\d+)$")
RE_TIMER = re.compile(r"^T(\d+)$")
RE_COUNTER = re.compile(r"^C(\d+)$")
RE_ANALOG = re.compile(r"^(AIW|AQW)(\d+)$")
RE_CONST = re.compile(r"^[+-]?\d+$")
RE_HEX = re.compile(r"^16#[0-9A-Fa-f]+$")
RE_BIN = re.compile(r"^2#[01]+$")
RE_PTR = re.compile(r"^&(V|M|Q|I|L|SM)B(\d+)$")
RE_IND = re.compile(r"^\*(V|M|Q|I|L|SM)D(\d+)$")

AREA_MAX = {"I": I_MAX, "Q": Q_MAX, "M": M_MAX, "S": S_MAX}


class Addr:
    __slots__ = ("area", "kind", "index", "bit", "raw")

    def __init__(self, area, kind, index, bit, raw):
        self.area = area      # I/Q/M/V/S/SM/L/T/C/AI/AQ
        self.kind = kind      # bit/byte/word/dword/timer/counter/analog
        self.index = index
        self.bit = bit
        self.raw = raw

    def __repr__(self):
        return self.raw


def parse_addr(tok):
    """解析地址，返回 Addr；常量/指针/间接/符号名返回 None"""
    tok = tok.strip()
    m = RE_BIT.match(tok)
    if m:
        return Addr(m.group(1), "bit", int(m.group(2)), int(m.group(3)), tok)
    m = RE_BIT_SM.match(tok)
    if m:
        return Addr("SM", "bit", int(m.group(1)), int(m.group(2)), tok)
    m = RE_BYTE.match(tok)
    if m:
        return Addr(m.group(1)[0], "byte", int(m.group(2)), None, tok)
    m = RE_WORD.match(tok)
    if m:
        return Addr(m.group(1)[0], "word", int(m.group(2)), None, tok)
    m = RE_DWORD.match(tok)
    if m:
        return Addr(m.group(1)[0], "dword", int(m.group(2)), None, tok)
    m = RE_TIMER.match(tok)
    if m:
        return Addr("T", "timer", int(m.group(1)), None, tok)
    m = RE_COUNTER.match(tok)
    if m:
        return Addr("C", "counter", int(m.group(1)), None, tok)
    m = RE_ANALOG.match(tok)
    if m:
        return Addr(m.group(1)[:2], "analog", int(m.group(2)), None, tok)
    return None


def is_constant(tok):
    return bool(RE_CONST.match(tok) or RE_HEX.match(tok) or RE_BIN.match(tok))


def const_value(tok):
    if RE_CONST.match(tok):
        return int(tok)
    if RE_HEX.match(tok):
        return int(tok[3:], 16)
    if RE_BIN.match(tok):
        return int(tok[2:], 2)
    return None


# ---------------------------------------------------------------------------
# 检查器
# ---------------------------------------------------------------------------

class Checker:
    def __init__(self, cpu="SR40", fw="v28"):
        self.cpu = cpu.upper()
        self.fw = fw.lower()
        self.errors = []
        self.warnings = []
        self.vmax = V_MAX.get(self.cpu)
        if self.vmax is None:
            self.vmax = 8191
            self.warn(0, f"未知 CPU 型号 {cpu}，V 区范围按 8KB(VB0-VB8191) 保守估算")
        self.tmax = T_MAX.get(self.fw, 255)

        self.network = None
        self.pou = "MAIN"
        self.lps_depth = 0
        self.lps_max = 0
        self.for_depth = 0
        self.timers = defaultdict(list)     # T编号 -> [(kind, line, pou, network)]
        self.t100_lines = defaultdict(list)  # (pou, network) -> [line]
        self.outputs = defaultdict(list)    # 位地址 -> [(line, network)]
        self.has_mend = False
        self.instr_count = 0

    # -- 报告 ---------------------------------------------------------------
    def err(self, line, msg):
        self.errors.append((line, msg))

    def warn(self, line, msg):
        self.warnings.append((line, msg))

    # -- 主入口 -------------------------------------------------------------
    def check(self, lines):
        for lineno, raw in enumerate(lines, start=1):
            self._line(lineno, raw)
        self._finalize()
        return self

    def _strip_comment(self, text):
        idx = text.find("//")
        return text[:idx] if idx >= 0 else text

    def _line(self, lineno, raw):
        text = self._strip_comment(raw).strip()
        if not text:
            return

        # POU 标记: "SBR_0:" / "MAIN:" / "INT_0:"
        m = re.match(r"^(MAIN|SBR_\d+|INT_\d+|FB_\d+)\s*:?\s*$", text, re.I)
        if m:
            self.pou = m.group(1).upper()
            self.network = None
            return

        # 网络标记
        m = re.match(r"^NETWORK\s*(\d+)?$", text, re.I)
        if m:
            self.network = int(m.group(1)) if m.group(1) else (self.network or 0) + 1
            return

        # 指令行
        if ":=" in text:
            self.err(lineno,
                     "检测到 SCL 赋值语法 ':='；S7-200 SMART 不支持 SCL（仅 LAD/FBD/STL），"
                     "请改用 STL 的 LD/A/O + =/S/R")
            return

        parts = text.split(None, 1)
        op = parts[0].upper().rstrip(";")
        operands = []
        if len(parts) > 1:
            operands = [o.strip() for o in parts[1].split(",") if o.strip()]

        self.instr_count += 1
        self._check_opcode(lineno, op, operands)
        self._check_addresses(lineno, op, operands)
        self._check_special(lineno, op, operands)

    # -- 操作码 -------------------------------------------------------------
    def _arity(self, op):
        if op in ARITY:
            return ARITY[op], ARITY[op]
        for pat, lo, hi in FAMILIES:
            if pat.match(op):
                return lo, hi
        return None

    def _check_opcode(self, lineno, op, operands):
        if op in SCL_KEYWORDS:
            self.err(lineno,
                     f"'{op}' 是 SCL 语法，S7-200 SMART 不支持 SCL（仅 LAD/FBD/STL）。"
                     f"请改用 STL 的 LD/A/O + JMP/LBL 或 FOR/NEXT")
            return
        if op in WRONG_OPCODES:
            self.err(lineno, f"'{op}' 不是 S7-200 SMART 指令；应改为 {WRONG_OPCODES[op]}")
            return
        rng = self._arity(op)
        if rng is None:
            self.warn(lineno, f"未知操作码 '{op}'（可能是库指令或拼写有误，请确认）")
            return
        lo, hi = rng
        n = len(operands)
        if n < lo or n > hi:
            self.err(lineno, f"指令 '{op}' 需要 {lo}{'' if lo == hi else '-' + str(hi)} 个操作数，实际 {n} 个")

    # -- 地址 ---------------------------------------------------------------
    def _check_addresses(self, lineno, op, operands):
        for tok in operands:
            if RE_PTR.match(tok) or RE_IND.match(tok):
                continue
            a = parse_addr(tok)
            if a is None:
                if not is_constant(tok) and not re.match(r"^[\w\u4e00-\u9fff.]+$", tok):
                    self.warn(lineno, f"无法识别的操作数 '{tok}'")
                continue

            # 对齐
            if a.kind == "word" and a.index % 2 != 0:
                self.err(lineno, f"字地址 '{tok}' 未对齐：VW/MW/QW/IW/LW/SMW 必须是偶数地址")
            elif a.kind == "dword" and a.index % 4 != 0:
                self.err(lineno, f"双字地址 '{tok}' 未对齐：VD/MD/QD/ID/LD/SMD 必须是 4 的倍数")
            elif a.kind == "analog" and a.index % 2 != 0:
                self.err(lineno, f"模拟量地址 '{tok}' 未对齐：AIW/AQW 必须是偶数地址")

            # 越界
            if a.area in AREA_MAX and a.index > AREA_MAX[a.area]:
                self.err(lineno, f"地址 '{tok}' 越界：{a.area} 区最大字节地址为 {AREA_MAX[a.area]}")
            elif a.area == "V" and a.index > self.vmax:
                self.err(lineno, f"地址 '{tok}' 越界：CPU {self.cpu} 的 V 区最大为 VB{self.vmax}")
            elif a.area == "SM" and a.index > SM_MAX:
                self.warn(lineno, f"地址 '{tok}' 超出 SM 区常规范围（约 1600 字节），请查系统手册确认")
            elif a.area == "L" and a.index > L_MAX:
                self.err(lineno, f"地址 '{tok}' 越界：L 区为 LB0-LB{L_MAX}")
            elif a.area == "C" and a.index > C_MAX:
                self.err(lineno, f"计数器 '{tok}' 越界：范围 C0-C{C_MAX}")
            elif a.area == "T" and a.index > self.tmax:
                self.err(lineno, f"定时器 '{tok}' 越界：固件 {self.fw} 支持 T0-T{self.tmax}")

    # -- 专项检查 -----------------------------------------------------------
    def _check_special(self, lineno, op, operands):
        # 定时器
        if op in ("TON", "TOF", "TONR"):
            if not operands:
                return
            a = parse_addr(operands[0])
            if a is None or a.kind != "timer":
                self.err(lineno, f"{op} 的第一个操作数必须是定时器号（如 T33），实际 '{operands[0]}'")
                return
            num = a.index
            kind = "TONR" if op == "TONR" else "TONTOF"
            tb = timebase_of(num, kind, self.fw)
            if tb is None:
                other = "TONR" if kind == "TONTOF" else "TON/TOF"
                valid = valid_timer_numbers(kind, self.fw)
                hint = ", ".join(f"T{n}" for n in valid[:8]) + " ..."
                self.err(lineno,
                         f"T{num} 不能用作 {op}（该编号属于 {other} 专用）。"
                         f"{op} 可用编号示例: {hint}")
            else:
                self.timers[num].append((op, lineno, self.pou, self.network, tb))
                if tb == 100:
                    self.t100_lines[(self.pou, self.network)].append(lineno)

            if len(operands) >= 2 and is_constant(operands[1]):
                pt = const_value(operands[1])
                if pt is not None and pt > PT_MAX:
                    self.warn(lineno, f"定时器设定值 {pt} 超过上限 {PT_MAX}")

            if self.pou.startswith("SBR"):
                self.warn(lineno,
                          f"子程序 {self.pou} 中使用了定时器 T{num}；"
                          f"若该子程序被多次调用会造成时序错乱，请改用 BGN_ITIME/CAL_ITIME 或移至主程序")

        # 计数器
        if op in ("CTU", "CTD", "CTUD") and operands:
            a = parse_addr(operands[0])
            if a is None or a.kind != "counter":
                self.err(lineno, f"{op} 的第一个操作数必须是计数器号（如 C0），实际 '{operands[0]}'")

        # 逻辑栈
        if op == "LPS":
            self.lps_depth += 1
            self.lps_max = max(self.lps_max, self.lps_depth)
            if self.lps_depth > 9:
                self.err(lineno, f"逻辑栈嵌套 {self.lps_depth} 层，超过上限 9 层")
        elif op == "LPP":
            self.lps_depth -= 1
            if self.lps_depth < 0:
                self.err(lineno, "LPP 没有对应的 LPS（逻辑栈出栈过度）")
                self.lps_depth = 0
        elif op == "LRD":
            if self.lps_depth <= 0:
                self.err(lineno, "LRD 没有对应的 LPS（逻辑栈为空）")

        # FOR/NEXT
        if op == "FOR":
            self.for_depth += 1
        elif op == "NEXT":
            self.for_depth -= 1
            if self.for_depth < 0:
                self.err(lineno, "NEXT 没有对应的 FOR")
                self.for_depth = 0

        # 主程序结束
        if op == "MEND":
            self.has_mend = True

        # 输出位重复赋值
        if op in ("=", "=I") and operands:
            a = parse_addr(operands[0])
            if a is not None and a.kind == "bit":
                self.outputs[a.raw].append((lineno, self.network))

        # S/R 位数越界
        if op in ("S", "R") and len(operands) >= 2:
            a = parse_addr(operands[0])
            if a is not None and a.kind == "bit" and is_constant(operands[1]):
                n = const_value(operands[1])
                if n is not None:
                    if n < 1 or n > 255:
                        self.err(lineno, f"{op} 的位数 N 必须在 1-255 之间，实际 {n}")
                    elif a.area in AREA_MAX:
                        last_byte = a.index + (a.bit + n - 1) // 8
                        if last_byte > AREA_MAX[a.area]:
                            self.warn(lineno,
                                      f"{op} {a.raw}, {n} 会延伸到 VB{last_byte}，"
                                      f"超出 {a.area} 区上限 {AREA_MAX[a.area]}")

    # -- 收尾 ---------------------------------------------------------------
    def _finalize(self):
        if self.lps_depth != 0:
            self.err(0, f"逻辑栈未平衡：还有 {self.lps_depth} 个 LPS 没有对应的 LPP")
        if self.for_depth != 0:
            self.err(0, f"循环未平衡：还有 {self.for_depth} 个 FOR 没有对应的 NEXT")
        if not self.has_mend:
            self.warn(0, "未找到 MEND 指令；主程序应以 MEND 结束")

        for num, uses in sorted(self.timers.items()):
            if len(uses) > 1:
                kinds = {u[0] for u in uses}
                lines = ", ".join(f"第{u[1]}行({u[0]})" for u in uses)
                if len(kinds) > 1:
                    self.err(uses[-1][1],
                             f"T{num} 被同时用作 {' 和 '.join(sorted(kinds))}（同一编号不能混用 TON/TOF/TONR）：{lines}")
                else:
                    self.err(uses[-1][1],
                             f"T{num} 被 {len(uses)} 处定时器指令重复使用（同一编号只能用于一处）：{lines}")

        for (pou, net), lines in self.t100_lines.items():
            if len(lines) > 1:
                self.warn(lines[-1],
                          f"100ms 定时器在 POU {pou} 网络 {net} 中出现 {len(lines)} 次"
                          f"（第 {', '.join(map(str, lines))} 行）；100ms 定时器每扫描周期只能执行一次")

        for addr, uses in sorted(self.outputs.items()):
            nets = {u[1] for u in uses}
            if len(nets) > 1:
                lines = ", ".join(f"第{u[0]}行(网络{u[1]})" for u in uses)
                self.warn(uses[-1][0],
                          f"输出位 {addr} 在 {len(nets)} 个不同网络被赋值（后执行的网络生效）：{lines}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def read_lines(path):
    for enc in ("utf-8-sig", "utf-8", "gbk", "cp936", "latin-1","gb2312"):
        try:
            with open(path, "r", encoding=enc) as f:
                return f.read().splitlines()
        except (UnicodeDecodeError, LookupError):
            continue
    raise IOError(f"无法解码文件: {path}")


def main():
    ap = argparse.ArgumentParser(
        description="S7-200 SMART STL 程序静态检查器",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="示例:\n  python check_stl.py main.stl --cpu ST40 --fw v28\n"
               "  python check_stl.py main.stl --cpu ST60 --fw v30\n")
    ap.add_argument("file", help="STL 程序文件")
    ap.add_argument("--cpu", default="SR40",
                    help="CPU 型号，如 SR20/ST40/CR40s/ST60（默认 SR40）")
    ap.add_argument("--fw", default="v28", choices=["v28", "v30"],
                    help="固件/软件版本: v28=T0-T255（默认）, v30=G2=T0-T511")
    ap.add_argument("--quiet", action="store_true", help="只显示错误，不显示警告")
    args = ap.parse_args()

    try:
        lines = read_lines(args.file)
    except (IOError, OSError) as e:
        print(f"[文件错误] {e}", file=sys.stderr)
        return 2

    ck = Checker(cpu=args.cpu, fw=args.fw).check(lines)

    print(f"文件: {args.file}")
    print(f"配置: CPU {ck.cpu} / 固件 {ck.fw} / V区 VB0-VB{ck.vmax} / 定时器 T0-T{ck.tmax}")
    print(f"指令数: {ck.instr_count}")
    print("-" * 60)

    if ck.errors:
        print(f"\n错误 ({len(ck.errors)}):")
        for line, msg in ck.errors:
            loc = f"第 {line} 行" if line else "整体"
            print(f"  [E] {loc}: {msg}")

    if ck.warnings and not args.quiet:
        print(f"\n警告 ({len(ck.warnings)}):")
        for line, msg in ck.warnings:
            loc = f"第 {line} 行" if line else "整体"
            print(f"  [W] {loc}: {msg}")

    print("-" * 60)
    if ck.errors:
        print(f"结果: 失败 —— {len(ck.errors)} 个错误, {len(ck.warnings)} 个警告")
        return 1
    if ck.warnings:
        print(f"结果: 通过（有 {len(ck.warnings)} 个警告需人工确认）")
        return 0
    print("结果: 通过，无问题")
    return 0


if __name__ == "__main__":
    sys.exit(main())
