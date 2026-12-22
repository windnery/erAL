"""Pi RPC 调度的真实子进程管道与控制信箱回归测试。"""

import json
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from tools import pi_rpc


FAKE_PI = '''
import json
import sys

def emit(**event):
    print(json.dumps(event, ensure_ascii=False), flush=True)

def response(command, success=True, **data):
    emit(type="response", id=command["id"], command=command["type"], success=success, data=data)

def settle(text, reason="stop", aborted=False):
    emit(type="message_end", message={"role":"assistant", "stopReason":reason,
         "content":[{"type":"text", "text":text}], "errorMessage":"提供方失败" if reason=="error" else None})
    emit(type="agent_settled", aborted=aborted)

round_count = 0
for line in sys.stdin.buffer:
    command = json.loads(line)
    action, message = command["type"], command.get("message")
    if action == "prompt":
        round_count += 1
        if message == "exit":
            sys.exit(0)
        if message == "handled":
            response(command, disposition="handled")
            continue
        emit(type="agent_start")
        if message == "early":
            settle(f"第{round_count}轮\\u2028结束")
            response(command, disposition="started")
            continue
        response(command, disposition="started")
        if message == "provider_error":
            settle("", reason="error")
        elif message == "truncated":
            settle("", reason="length")
        elif message == "recovered":
            emit(type="message_end", message={"role":"assistant", "stopReason":"length"})
            settle("重试后完成")
        else:
            emit(type="tool_execution_start", toolCallId="read1", toolName="read", args={"path":"临时文件.txt"})
            emit(type="tool_execution_end", toolCallId="read1", toolName="read", isError=True)
            emit(type="agent_end", willRetry=True)
    elif action in ("steer", "follow_up"):
        response(command, disposition="queued")
        settle(message)
    elif action == "clear_queue":
        response(command)
    elif action == "abort":
        settle("取消", aborted=True)
        response(command)
'''


@pytest.fixture
def fake_command(tmp_path):
    script = tmp_path / 'fake_pi.py'
    script.write_text(FAKE_PI, encoding='utf-8')
    return [sys.executable, '-X', 'utf8', '-u', str(script)]


def run_args(task, message, keep_open=False, timeout=5):
    return SimpleNamespace(task=task, prompt=message, prompt_file=None, context=[], tools='read,edit',
                           timeout=timeout, keep_open=keep_open, idle_timeout=5)


def test_model_and_thinking_selection(tmp_path, monkeypatch):
    """默认使用 Muse xhigh，同时允许显式切换本地模型和推理档位。"""
    cli = tmp_path / 'node_modules/@earendil-works/pi-coding-agent/dist/bundle/cli.js'
    cli.parent.mkdir(parents=True)
    cli.touch()
    monkeypatch.setattr(pi_rpc.shutil, 'which', lambda name: str(tmp_path / name))
    parser = pi_rpc.build_parser()
    default = parser.parse_args(['run', 'default', '--prompt', '测试'])
    override = parser.parse_args([
        'run', 'override', '--prompt', '测试',
        '--model', 'local-strata/qwen4-35b-strata', '--thinking', 'off',
    ])

    for args, model, thinking in (
        (default, 'local-muse/muse-glimmer-1.5-30b', 'xhigh'),
        (override, 'local-strata/qwen4-35b-strata', 'off'),
    ):
        command = pi_rpc.build_pi_command(args.tools, args.model, args.thinking)
        assert command[command.index('--model') + 1] == model
        assert command[command.index('--thinking') + 1] == thinking


def wait_for_status(root, task, predicate):
    deadline = time.monotonic() + 6
    path = root / task / 'status.json'
    while time.monotonic() < deadline:
        state = pi_rpc.read_json(path)
        if state and predicate(state):
            return state
        time.sleep(0.025)
    raise AssertionError(f'未达到预期任务状态：{pi_rpc.read_json(path)}')


def send(root, task, action, message=None):
    return pi_rpc.cmd_send(SimpleNamespace(task=task, action=action, message=message, wait=3), root)


def test_control_steer_resume_abort_and_stop(tmp_path, fake_command):
    root = tmp_path / 'tasks'
    exits = []
    worker = threading.Thread(target=lambda: exits.append(pi_rpc.run_task(
        run_args('interactive', 'wait', keep_open=True), fake_command, root)), daemon=True)
    worker.start()
    try:
        # agent_end 即使已经出现，仍可实时纠正，因为尚未 agent_settled。
        state = wait_for_status(root, 'interactive', lambda s: s['tool_calls'] == 1)
        assert state['phase'] == 'running'
        assert state['tool_errors'] == 1
        assert state['last_tool']['path'] == '临时文件.txt'
        assert send(root, 'interactive', 'steer', '调整为中文') == 0
        first = wait_for_status(root, 'interactive', lambda s: s['phase'] == 'completed')
        assert first['alive'] and first['final_text'] == '调整为中文'

        # 继续同一进程，确认取消会向 Pi 发送 clear_queue 和 abort。
        assert send(root, 'interactive', 'prompt', 'wait') == 0
        wait_for_status(root, 'interactive', lambda s: s['round'] == 2 and s['phase'] == 'running')
        assert send(root, 'interactive', 'abort') == 0
        wait_for_status(root, 'interactive', lambda s: s['phase'] == 'aborted' and s['alive'])

        # abort 后保留上下文，重新 prompt；结算事件先于命令确认也不能错过确认。
        assert send(root, 'interactive', 'prompt', 'early') == 0
        final = wait_for_status(root, 'interactive', lambda s: s['round'] == 3 and s['phase'] == 'completed')
        assert final['pid'] == first['pid']
        assert final['final_text'] == '第3轮\u2028结束'
        assert send(root, 'interactive', 'stop') == 0
    finally:
        worker.join(timeout=8)
    assert not worker.is_alive()
    assert exits == [0]
    assert not pi_rpc.read_json(root / 'interactive/status.json')['alive']
    commands = [json.loads(line) for line in (root / 'interactive/commands.jsonl').read_text(encoding='utf-8').splitlines()]
    assert [cmd['type'] for cmd in commands] == ['prompt', 'steer', 'prompt', 'clear_queue', 'abort', 'prompt']
    assert len({cmd['id'] for cmd in commands}) == len(commands)


@pytest.mark.parametrize(('message', 'expected', 'exit_code'), [
    ('early', 'completed', 0), ('handled', 'completed', 0),
    ('truncated', 'failed', 1), ('recovered', 'completed', 0),
    ('provider_error', 'failed', 1), ('exit', 'failed', 1), ('wait', 'timed_out', 3),
])
def test_settlement_and_timeout(tmp_path, fake_command, message, expected, exit_code):
    root = tmp_path / 'tasks'
    assert pi_rpc.run_task(run_args('single', message, timeout=0.4 if message == 'wait' else 5), fake_command, root) == exit_code
    status = pi_rpc.read_json(root / 'single/status.json')
    assert status['phase'] == expected and not status['alive']
    if message == 'truncated':
        assert status['stop_reason'] == 'length' and '截断' in status['error']
    if message == 'recovered':
        assert status['stop_reason'] == 'stop' and not status['error']
    if message == 'wait':
        actions = [json.loads(line)['type'] for line in (root / 'single/commands.jsonl').read_text().splitlines()]
        assert actions == ['prompt', 'clear_queue', 'abort']


def test_task_names_and_conflicts(tmp_path, fake_command):
    for name in ('..', '../task', 'CON', 'NUL.txt', 'case.'):
        with pytest.raises(ValueError):
            pi_rpc.task_dir(tmp_path, name)
    args = run_args('conflict', 'handled')
    assert pi_rpc.run_task(args, fake_command, tmp_path) == 0
    with pytest.raises(FileExistsError):
        pi_rpc.run_task(args, fake_command, tmp_path)


def test_parallel_tasks_and_busy_stop(tmp_path, fake_command):
    root = tmp_path / 'tasks'
    exits = {}

    def run(name):
        exits[name] = pi_rpc.run_task(run_args(name, 'wait'), fake_command, root)

    workers = [threading.Thread(target=run, args=(name,), daemon=True) for name in ('first', 'second')]
    for worker in workers:
        worker.start()
    try:
        first = wait_for_status(root, 'first', lambda s: s['tool_calls'] == 1)
        second = wait_for_status(root, 'second', lambda s: s['tool_calls'] == 1)
        assert first['pid'] != second['pid']
        assert send(root, 'first', 'follow_up', '仅结束第一个任务') == 0
        wait_for_status(root, 'first', lambda s: s['phase'] == 'completed' and not s['alive'])
        assert pi_rpc.read_json(root / 'second/status.json')['phase'] == 'running'
        assert send(root, 'second', 'stop') == 0
    finally:
        for worker in workers:
            worker.join(timeout=8)
    assert exits == {'first': 0, 'second': 1}
    assert pi_rpc.read_json(root / 'second/status.json')['phase'] == 'aborted'
