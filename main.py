# -*- coding: utf-8 -*-
"""cursor-quick —— 鼠标样式快捷工具箱

功能分区：快速 / 常用 / 收藏 / 搜索（当前实现：快速）
"""
import argparse
import os
import subprocess
import sys

# Win11 各鼠标设置页直达 URI
SETTINGS_URIS = {
    "mouse": "ms-settings:mouse",                # 蓝牙和其他设备 > 鼠标
    "pointer": "ms-settings:accessibility\\mouse-pointer",  # 鼠标指针样式与大小
    "touchpad": "ms-settings:touchpad",
    "device": "ms-settings:bluetooth",
}

# 经典"鼠标属性"对话框（指针主题就在这里换）
MOUSE_CPL = "main.cpl"


def open_settings(uri: str) -> None:
    """打开 Win11 设置页"""
    os.startfile(uri)  # noqa: S606


def open_mouse_properties() -> None:
    """打开经典『鼠标属性』对话框（指针/指针方案选项卡所在处）"""
    subprocess.run(["control", MOUSE_CPL], check=False)


QUICK_ACTIONS = {
    "mouse": lambda: open_settings(SETTINGS_URIS["mouse"]),  # 快速：鼠标设置
    "pointer": lambda: open_settings(SETTINGS_URIS["pointer"]),  # 快速：指针样式
    "properties": open_mouse_properties,  # 快速：经典鼠标属性对话框
}


def cmd_quick(args: argparse.Namespace) -> None:
    target = args.target
    action = QUICK_ACTIONS[target]
    action()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cursor-quick", description="鼠标样式快捷工具箱")
    sub = parser.add_subparsers(dest="command", required=True)

    p_quick = sub.add_parser("quick", aliases=["q"], help="快速直达 Win11 鼠标界面")
    p_quick.add_argument(
        "target",
        nargs="?",
        default="pointer",
        choices=sorted(QUICK_ACTIONS),
        help="mouse=鼠标设置 | pointer=指针样式与大小 | properties=经典鼠标属性对话框（默认 pointer）",
    )
    p_quick.set_defaults(func=cmd_quick)

    args = parser.parse_args(argv)
    args.func(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
