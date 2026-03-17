#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
快速认证脚本 - 立即解决认证过期问题

使用方法：
    python quick_auth.py

功能：
1. 检查认证状态
2. 如果过期，自动打开浏览器进行认证
3. 自动保存到多个路径
"""

import asyncio
import sys
import os
from pathlib import Path
from datetime import datetime, timedelta

# 设置Windows控制台为UTF-8编码
if sys.platform == "win32":
    os.system("chcp 65001 > nul 2>&1")

# 添加项目根目录到路径
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))


async def check_auth_status():
    """检查认证状态"""
    from src.auth.auth_manager import create_auth_manager

    print("=" * 70)
    print("  Auto-WriteBook 认证状态检查")
    print("=" * 70)
    print()

    manager = await create_auth_manager()

    # 检查所有路径
    all_paths = manager.store.get_all_paths()

    print(f"检查 {len(all_paths)} 个认证路径...")
    print()

    valid_paths = []
    for i, path in enumerate(all_paths, 1):
        exists = "[OK]" if path.exists() else "[--]"
        print(f"  [{i}] {path}")
        print(f"      存在: {exists}")

        if path.exists():
            status = await manager.validate_auth(path)
            if status.is_valid:
                if status.is_expired:
                    print(f"      状态: [!] 已过期")
                else:
                    print(f"      状态: [OK] 有效")
                    print(f"      过期时间: {status.expiry_time}")
                    valid_paths.append(path)
            else:
                print(f"      状态: [X] 无效 ({status.error})")
        print()

    return manager, valid_paths


async def quick_auth():
    """快速认证流程"""
    manager, valid_paths = await check_auth_status()

    if valid_paths:
        print("[OK] 发现有效认证文件，无需重新认证")
        print()
        print("最佳可用路径:", valid_paths[0])

        # 检查是否需要预防性刷新
        status = await manager.validate_auth(valid_paths[0])
        if status.time_until_expiry:
            days_left = status.time_until_expiry.total_seconds() / 86400
            if days_left < 1:
                print(f"[!] 认证即将过期（{days_left:.1f}天），建议刷新")
            else:
                print(f"[OK] 认证状态良好（剩余{days_left:.1f}天）")

        return True

    print("[X] 没有有效的认证文件")
    print()
    print("=" * 70)
    print("  认证向导")
    print("=" * 70)
    print()
    print("请选择认证方式：")
    print()
    print("  [1] 使用notebooklm-auth技能自动认证（推荐）")
    print("  [2] 手动认证指南")
    print("  [3] 退出")
    print()

    while True:
        try:
            choice = input("请输入选项 [1-3]: ").strip()

            if choice == "1":
                return await run_auto_auth()
            elif choice == "2":
                show_manual_auth_guide()
                return True
            elif choice == "3":
                print("退出")
                return False
            else:
                print("无效选项，请重新输入")
        except KeyboardInterrupt:
            print("\n退出")
            return False


async def run_auto_auth():
    """运行自动认证"""
    print()
    print("启动notebooklm-auth自动认证...")
    print()

    # 调用notebooklm-auth技能
    auth_script = Path.home() / ".claude/skills/notebooklm-auth/scripts/auth_login.py"

    if not auth_script.exists():
        print(f"[X] 认证脚本不存在: {auth_script}")
        print()
        return await quick_auth_fallback()

    # 执行认证脚本
    import subprocess
    try:
        result = subprocess.run(
            [sys.executable, str(auth_script)],
            cwd=auth_script.parent
        )

        if result.returncode == 0:
            print()
            print("[OK] 认证完成！")
            print()
            return True
        else:
            print(f"[X] 认证失败，返回码: {result.returncode}")
            print()
            return await quick_auth_fallback()

    except Exception as e:
        print(f"[X] 执行认证脚本失败: {e}")
        print()
        return await quick_auth_fallback()


async def quick_auth_fallback():
    """认证失败时的降级方案"""
    print("=" * 70)
    print("  手动认证指南")
    print("=" * 70)
    print()
    print("请按照以下步骤手动认证：")
    print()
    print("步骤 1: 打开浏览器访问 https://notebooklm.google.com")
    print("步骤 2: 使用Google账号登录")
    print("步骤 3: 登录成功后，停留10-15秒")
    print("步骤 4: 运行以下命令保存认证：")
    print()
    print("  python -c \"")
    print("import asyncio")
    print("from playwright.async_api import async_playwright")
    print("from pathlib import Path")
    print("")
    print("async def main():")
    print("    async with async_playwright() as p:")
    print("        browser = await p.chromium.launch_persistent_context(")
    print("            user_data_dir=str(Path.home() / '.notebooklm' / 'browser_profile'),")
    print("            headless=False")
    print("        )")
    print("        context = browser")
    print("        page = context.pages[0] if context.pages else await context.new_page()")
    print("        await page.goto('https://notebooklm.google.com')")
    print("        print('请在浏览器中登录，然后关闭浏览器窗口...')")
    print("        for _ in range(150):")
    print("            await asyncio.sleep(2)")
    print("            try:")
    print("                _ = page.url")
    print("            except:")
    print("                break")
    print("        await context.storage_state(path=str(Path.home() / '.notebooklm' / 'storage_state.json'))")
    print("        print('认证已保存!')")
    print("        await context.close()")
    print("")
    print("asyncio.run(main())")
    print("\"")
    print()
    print("步骤 5: 验证认证是否成功")
    print()

    input("按Enter键验证认证...")

    # 重新检查
    manager, valid_paths = await check_auth_status()

    if valid_paths:
        print()
        print("[OK] 认证成功！")
        print()
        print("认证文件位置:", valid_paths[0])

        # 同步到其他路径
        print("正在同步到其他路径...")
        await manager.backup_auth(valid_paths[0])

        return True
    else:
        print()
        print("[X] 认证仍然失败")
        return False


def show_manual_auth_guide():
    """显示手动认证指南"""
    print()
    print("=" * 70)
    print("  手动认证详细指南")
    print("=" * 70)
    print()
    print("方法1: 使用notebooklm-auth技能（推荐）")
    print("-" * 50)
    print("  cd C:\\Users\\91216\\.claude\\skills\\notebooklm-auth")
    print("  python scripts/auth_login.py")
    print()
    print("方法2: 使用项目内置认证")
    print("-" * 50)
    print("  python main.py --gui")
    print()
    print("方法3: 完全手动")
    print("-" * 50)
    print("  1. 访问 https://notebooklm.google.com")
    print("  2. 登录Google账号")
    print("  3. 使用浏览器开发者工具提取Cookie")
    print("  4. 保存为storage_state.json格式")
    print()


async def main():
    """主函数"""
    try:
        success = await quick_auth()

        if success:
            print()
            print("=" * 70)
            print("  下一步")
            print("=" * 70)
            print()
            print("认证已完成！现在可以运行项目：")
            print("  python main.py")
            print()
        else:
            print()
            print("认证未完成，请稍后重试")

    except KeyboardInterrupt:
        print("\n\n用户中断")
    except Exception as e:
        print(f"\n错误: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())
