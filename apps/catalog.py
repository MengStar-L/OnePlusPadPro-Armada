"""Stable identifiers are shared by the Windows wizard and Armada installer."""

ITEMS = {
    "game-touch": ("游戏触控", "游戏中模拟鼠标左键并隐藏光标，返回游戏库时恢复", True),
    "keyboard": ("屏幕键盘", "启用 Plasma Keyboard，添加中英文布局", True),
    "gesture": ("边缘手势", "从 KDE 屏幕右边缘向左划，显示桌面", True),
    "controls": ("平板控制台", "Wi-Fi、蓝牙与左右声道测试（实验性）", False),
    "mtp": ("USB 文件传输", "按需共享 Transfer 文件夹", False),
    "ssh": ("SSH 与文件管理", "仅密钥登录，所选电脑可获得 root 权限", False),
}


def choose(ask=input):
    result = []
    for key, (name, desc, default) in ITEMS.items():
        while True:
            answer = ask(f"安装{name}？{desc}  " + ("[Y/n] " if default else "[y/N] ")).strip().lower()
            if answer in {"y", "yes", "是", "n", "no", "否", ""}:
                if (not answer and default) or answer in {"y", "yes", "是"}:
                    result.append(key)
                break
            print("请键入 y 或 n，回车沿用大写的选项。")
    return result
