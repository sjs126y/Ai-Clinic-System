"""
小马 CC 协调器 — 管理编写CC和测试CC的持久会话

用法:
  ./cc.sh 编写 "任务"                    # 给编写CC发任务
  ./cc.sh 测试 "跑测试"                  # 给测试CC发任务
  ./cc.sh 编写 "继续上次的讨论"           # resume 同一会话
  ./cc.sh broadcast "所有CC: 检查项目状态" # 并行发给两个CC
  ./cc.sh compact 编写                   # fork新会话，旧会话存档
  ./cc.sh list                           # 查看两个CC状态
  ./cc.sh history 编写                   # 读编写CC最近对话
"""

import asyncio
import json
import sys
import os
import shutil
from datetime import datetime
from pathlib import Path
from claude_agent_sdk import (
    query,
    ClaudeAgentOptions,
    ResultMessage,
    AssistantMessage,
)

# ── 路径 ──────────────────────────────────────────
PROJECT_DIR = Path(__file__).parent
SESSIONS_FILE = PROJECT_DIR / "cc_sessions.json"
BACKUP_DIR = PROJECT_DIR / "cc_sessions_backups"

# ── CC 配置 ───────────────────────────────────────
CC_CONFIG = {
    "编写": {
        "tools": ["Read", "Write", "Edit", "Bash", "Grep", "Glob"],
        "max_turns": 12,  # 小步快跑，CC提问自然停下
    },
    "测试": {
        "tools": ["Bash", "Read", "Grep", "Glob"],
        "max_turns": 8,
    },
}


# ── 环境自检 ──────────────────────────────────────
def _check_env():
    """检测 Hermes VIRTUAL_ENV 污染"""
    ve = os.environ.get("VIRTUAL_ENV", "")
    if "hermes" in ve.lower():
        print("⚠️  检测到 VIRTUAL_ENV 指向 Hermes，请用 ./cc.sh 运行！")
        print(f"   当前: VIRTUAL_ENV={ve}")
        sys.exit(1)


# ── 会话持久化 ────────────────────────────────────
def load_sessions() -> dict:
    if SESSIONS_FILE.exists():
        try:
            return json.loads(SESSIONS_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            # 文件损坏，尝试从备份恢复
            backups = sorted(BACKUP_DIR.glob("cc_sessions_*.json"))
            if backups:
                print(f"⚠️  cc_sessions.json 损坏，从备份恢复: {backups[-1].name}")
                return json.loads(backups[-1].read_text(encoding="utf-8"))
    return {"编写": None, "测试": None}


def save_sessions(data: dict) -> None:
    """原子写入 + 备份"""
    BACKUP_DIR.mkdir(exist_ok=True)
    # 备份旧文件
    if SESSIONS_FILE.exists():
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        shutil.copy2(SESSIONS_FILE, BACKUP_DIR / f"cc_sessions_{ts}.json")
        # 只保留最近 10 个备份
        backups = sorted(BACKUP_DIR.glob("cc_sessions_*.json"))
        for old in backups[:-10]:
            old.unlink()

    # 原子写入
    tmp = SESSIONS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(SESSIONS_FILE)


# ── 核心：给 CC 发任务 ────────────────────────────
async def send_to_cc(cc_name: str, prompt: str):
    sessions = load_sessions()
    if cc_name not in CC_CONFIG:
        print(f"❌ 未知 CC: {cc_name}，可用: {list(CC_CONFIG.keys())}")
        return

    cfg = CC_CONFIG[cc_name]
    session_id = sessions[cc_name]

    print(f"\n{'=' * 60}")
    tag = f"[会话 {session_id[:20]}...]" if session_id else "[新会话]"
    print(f"🐴 → {cc_name}CC {tag}")
    print(f"📋 {prompt[:200]}{'...' if len(prompt) > 200 else ''}")
    print(f"{'=' * 60}\n")

    opts = ClaudeAgentOptions(
        allowed_tools=cfg["tools"],
        permission_mode="auto",
        max_turns=cfg["max_turns"],
    )
    if session_id:
        opts.resume = session_id

    new_session_id = None
    stop_reason = None
    last_assistant_text = ""

    try:
        async for msg in query(prompt=prompt, options=opts):
            if isinstance(msg, AssistantMessage):
                for block in (
                    msg.content if isinstance(msg.content, list) else [msg.content]
                ):
                    text = (
                        block.get("text", "") if isinstance(block, dict) else str(block)
                    )
                    if text:
                        print(text, end="", flush=True)
                        last_assistant_text += text
            elif isinstance(msg, ResultMessage):
                new_session_id = new_session_id or msg.session_id
                stop_reason = msg.subtype  # "end_turn" | "max_turns" | "error"
                dur = msg.duration_ms
                cost = getattr(msg, "total_cost_usd", None)

                print(f"\n{'=' * 60}")
                print(f"✅ 完成 | stop={stop_reason} | 耗时={dur / 1000:.1f}s", end="")
                if cost is not None:
                    print(f" | 费用=${cost:.4f}", end="")
                print(f"\n{'=' * 60}")

                # 判断 CC 是否在提问（max_turns 耗尽但有未完成的对话）
                if stop_reason == "max_turns" and last_assistant_text.strip():
                    if (
                        "?" in last_assistant_text[-300:]
                        or "？" in last_assistant_text[-300:]
                    ):
                        print("⏸️  CC 似乎在提问——请将问题转给小苏，回答后 resume 继续")

    except Exception as e:
        print(f"\n❌ 错误: {e}")
        # 会话不丢——SDK 的 .jsonl 文件在磁盘上
        if session_id:
            print(
                f'💡 会话 {session_id[:20]}... 仍在磁盘上，可用 ./cc.sh {cc_name} "retry" 重试'
            )

    # 保存新会话 ID
    if new_session_id:
        sessions[cc_name] = new_session_id
        save_sessions(sessions)
        print(f"💾 {cc_name}CC 会话已保存: {new_session_id[:24]}...")


# ── 并行广播 ──────────────────────────────────────
async def broadcast(prompt: str):
    """同时给两个 CC 发任务"""
    sessions = load_sessions()
    tasks = []
    for name in CC_CONFIG:
        sid = sessions.get(name)
        if sid:  # 只发给已有会话的 CC
            tasks.append(send_to_cc(name, prompt))
    if not tasks:
        print("❌ 没有活跃的 CC 会话，请先 init 并首次对话")
        return
    await asyncio.gather(*tasks)


# ── 上下文压缩（fork 新会话）───────────────────────
async def compact_cc(cc_name: str):
    """Fork 新会话，旧会话存档到 sessions.backup"""
    sessions = load_sessions()
    old_id = sessions.get(cc_name)
    if not old_id:
        print(f"❌ {cc_name} 还没有会话")
        return

    from claude_agent_sdk import fork_session

    try:
        new_id = fork_session(old_id)
        sessions[cc_name] = new_id
        # 旧 ID 存到 history
        history = sessions.setdefault("_history", {})
        history.setdefault(cc_name, []).append(
            {
                "id": old_id,
                "archived_at": datetime.now().isoformat(),
            }
        )
        save_sessions(sessions)
        print(f"✅ {cc_name}CC 已 fork: {old_id[:20]}... → {new_id[:20]}...")
        print("   旧会话存档保留，新会话从当前上下文开始")
    except Exception as e:
        print(f"❌ Fork 失败: {e}")


# ── 历史 ──────────────────────────────────────────
async def show_history(cc_name: str):
    from claude_agent_sdk import get_session_messages

    sessions = load_sessions()
    session_id = sessions.get(cc_name)
    if not session_id:
        print(f"❌ {cc_name} 还没有会话")
        return

    try:
        msgs = get_session_messages(session_id, limit=20)
        print(f"\n📜 {cc_name}CC 最近对话 [{session_id[:24]}...]")
        print("-" * 60)
        for m in msgs:
            role = m.get("role", "?")
            content = str(m.get("content", ""))[:200]
            if role in ("user", "assistant"):
                label = "👤 小马" if role == "user" else f"🤖 {cc_name}"
                print(f"{label}: {content}")
                print()
    except Exception as e:
        print(f"❌ 读历史失败: {e}")


# ── CLI ───────────────────────────────────────────
async def main():
    _check_env()

    if len(sys.argv) < 2:
        print(__doc__)
        return

    cmd = sys.argv[1]

    if cmd == "init":
        sessions = {"编写": None, "测试": None}
        BACKUP_DIR.mkdir(exist_ok=True)
        save_sessions(sessions)
        print("✅ 已初始化 CC 会话文件")

    elif cmd == "list":
        sessions = load_sessions()
        for name in CC_CONFIG:
            sid = sessions.get(name)
            status = f"🟢 {sid[:24]}..." if sid else "⚪ 未创建"
            print(f"  {name}CC: {status}")
        # 显示归档
        history = sessions.get("_history", {})
        for name, archived in history.items():
            for a in archived:
                print(
                    f"  📦 {name}CC 归档: {a['id'][:20]}... ({a['archived_at'][:16]})"
                )

    elif cmd == "broadcast":
        prompt = sys.argv[2] if len(sys.argv) > 2 else ""
        if not prompt:
            print('用法: ./cc.sh broadcast "所有CC任务"')
            return
        await broadcast(prompt)

    elif cmd == "compact":
        if len(sys.argv) < 3:
            print("用法: ./cc.sh compact <编写|测试>")
            return
        await compact_cc(sys.argv[2])

    elif cmd == "history":
        if len(sys.argv) < 3:
            print("用法: ./cc.sh history <编写|测试>")
            return
        await show_history(sys.argv[2])

    else:
        cc_name = cmd
        prompt = sys.argv[2] if len(sys.argv) > 2 else ""
        if not prompt:
            print(f'用法: ./cc.sh {cc_name} "任务描述"')
            return
        await send_to_cc(cc_name, prompt)


if __name__ == "__main__":
    asyncio.run(main())
