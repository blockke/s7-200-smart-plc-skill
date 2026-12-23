#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
S7-200 SMART 定时器选型与设定值计算

用法:
    python timer_calc.py --delay 5000            # 5000 ms 延时，看各时基方案
    python timer_calc.py --delay 5000 --type TONR --fw v30
    python timer_calc.py --delay 5000 --exact    # 只显示设定值可精确表示的方案
    python timer_calc.py --list                  # 列出全部定时器编号与时基

参数:
    --delay  延时时间（毫秒）
    --type   TON / TOF / TONR（默认 TON）
    --fw     v28（默认，T0-T255）或 v30（G2，T0-T511）
    --exact  只保留 PT 为整数的方案
    --list   列出定时器编号与时基对照表
"""

import argparse
import sys

PT_MAX = 32767

RANGES_V28 = {
    "TONR": {
        1:   [(0, 0), (64, 64)],
        10:  [(1, 4), (65, 68)],
        100: [(5, 31), (69, 95)],
    },
    "TONTOF": {
        1:   [(32, 32), (96, 96)],
        10:  [(33, 36), (97, 100)],
        100: [(37, 63), (101, 255)],
    },
}

RANGES_V30 = {
    "TONR": {
        1:   [(0, 0), (64, 64), (256, 261)],
        10:  [(1, 4), (65, 68), (268, 291)],
        100: [(5, 31), (69, 95), (316, 413)],
    },
    "TONTOF": {
        1:   [(32, 32), (96, 96), (262, 267)],
        10:  [(33, 36), (97, 100), (292, 315)],
        100: [(37, 63), (101, 255), (414, 511)],
    },
}

MAX_SECONDS = {1: 32.767, 10: 327.67, 100: 3276.7}


def table(fw, kind):
    base = RANGES_V30 if fw == "v30" else RANGES_V28
    return base["TONR" if kind == "TONR" else "TONTOF"]


def expand(ranges):
    nums = []
    for lo, hi in ranges:
        nums.extend(range(lo, hi + 1))
    return sorted(nums)


def fmt_range(ranges):
    return ", ".join(f"T{lo}" if lo == hi else f"T{lo}-T{hi}" for lo, hi in ranges)


def cmd_list(fw):
    print(f"定时器编号与时基对照表（固件 {fw}）\n")
    for kind, label in (("TONR", "TONR（有记忆，需手动复位，可保持）"),
                        ("TONTOF", "TON / TOF（非保持）")):
        print(f"== {label} ==")
        print(f"{'时基':>6}  {'最大定时值':>12}  {'可用编号':<60}  个数")
        for tb in (1, 10, 100):
            rngs = table(fw, kind)[tb]
            count = sum(hi - lo + 1 for lo, hi in rngs)
            print(f"{tb:>4} ms  {MAX_SECONDS[tb]:>10} s  {fmt_range(rngs):<60}  {count}")
        print()


def cmd_calc(delay_ms, kind, fw, exact_only):
    label = "TONR" if kind == "TONR" else "TON/TOF"
    print(f"延时 {delay_ms} ms = {delay_ms / 1000:.3f} s，类型 {label}，固件 {fw}\n")

    if delay_ms <= 0:
        print("[错误] 延时必须大于 0", file=sys.stderr)
        return 2

    rows = []
    for tb in (1, 10, 100):
        pt = delay_ms / tb
        pt_int = round(pt)
        ok_range = pt_int <= PT_MAX
        exact = abs(pt - pt_int) < 1e-9
        nums = expand(table(fw, kind)[tb])
        rows.append((tb, pt, pt_int, ok_range, exact, nums))

    print(f"{'时基':>6}  {'PT 设定值':>10}  {'实际延时':>12}  {'误差':>8}  可用编号")
    print("-" * 100)
    any_ok = False
    for tb, pt, pt_int, ok_range, exact, nums in rows:
        if not ok_range:
            print(f"{tb:>4} ms  {pt:>10.1f}  {'超出上限':>12}  {'—':>8}  "
                  f"最大 {MAX_SECONDS[tb]} s，PT 上限 {PT_MAX}")
            continue
        actual = pt_int * tb
        err = actual - delay_ms
        err_pct = (err / delay_ms * 100) if delay_ms else 0
        exact_mark = "" if exact else "  (非整数)"
        show = f"T{nums[0]}" if len(nums) == 1 else f"T{nums[0]} 起共 {len(nums)} 个"
        print(f"{tb:>4} ms  {pt_int:>10}  {actual:>9.1f} ms  {err_pct:>+7.2f}%  {show}{exact_mark}")
        if not exact_only or exact:
            any_ok = True

    print()
    if not any_ok:
        print("[提示] 没有可用方案，见下方替代方案。")

    # 推荐：优先 PT 为整数的方案；同等条件下选最粗的时基，节省稀缺的 1ms/10ms 编号
    print("== 推荐 ==")
    best = None
    for tb, pt, pt_int, ok_range, exact, nums in rows:
        if not ok_range:
            continue
        if exact_only and not exact:
            continue
        # 排序键：精确优先（0 优于 1），其次时基越粗越好
        key = (0 if exact else 1, -tb)
        if best is None or key < best[0]:
            best = (key, tb, pt_int, nums, exact)
    if best:
        _, tb, pt_int, nums, exact = best
        note = "" if exact else f"（PT 非整数，实际延时 {pt_int * tb} ms）"
        print(f"  {label} T{nums[0]}, +{pt_int}    # {tb} ms 时基 × {pt_int} = {pt_int * tb} ms{note}")
        if tb == 1:
            print("  注意：1 ms 时基只有 T32/T96（TON/TOF）或 T0/T64（TONR），数量极少，"
                  "请留给真正需要毫秒精度的场合")
        elif tb == 100:
            print("  注意：100 ms 定时器在指令执行时刷新，每个扫描周期只能执行一次")
        print()

    # 超出范围
    max_ms = 3276.7 * 1000
    if delay_ms > max_ms:
        print("== 超出定时器能力 ==")
        print(f"  定时器最长 {max_ms / 1000:.1f} s（100 ms 时基，PT=32767），"
              f"当前需求 {delay_ms / 1000:.1f} s 超出。")
        print("  替代方案:")
        print("    1. BGN_ITIME / CAL_ITIME —— 双字毫秒计时，最长约 49.7 天，不占定时器资源，"
              "子程序内也可用（推荐）")
        print("    2. 定时器 + 计数器组合")
        print("    3. 多个定时器串联")
        print()

    print("== 限制提醒 ==")
    print("  - 同一编号不能既作 TON 又作 TOF，也不能被两处定时器指令使用")
    print("  - 定时器不能放在被多次调用的子程序中")
    print("  - 100 ms 定时器每个扫描周期只能执行一次")
    print("  - TONR 可配置保持（系统块 → 保持范围 → 数据区选 T）；TON/TOF 不可保持")
    print("  - 定时器位和计数器位每次上电都会清零，保持的只是当前值")
    return 0


def main():
    ap = argparse.ArgumentParser(
        description="S7-200 SMART 定时器选型与设定值计算",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--delay", type=float, help="延时时间（毫秒）")
    ap.add_argument("--type", default="TON", choices=["TON", "TOF", "TONR"],
                    help="定时器类型（默认 TON）")
    ap.add_argument("--fw", default="v28", choices=["v28", "v30"],
                    help="固件版本: v28=T0-T255（默认）, v30=G2=T0-T511")
    ap.add_argument("--exact", action="store_true", help="只保留 PT 为整数的方案")
    ap.add_argument("--list", action="store_true", help="列出定时器编号与时基对照表")
    args = ap.parse_args()

    if args.list:
        cmd_list(args.fw)
        return 0

    if args.delay is None:
        ap.print_help()
        return 2

    return cmd_calc(args.delay, args.type, args.fw, args.exact)


if __name__ == "__main__":
    sys.exit(main())
