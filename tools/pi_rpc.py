#!/usr/bin/env python3
"""通过 Pi 的 JSONL RPC 协议管理相互独立的本地模型任务。"""

from __future__ import annotations

import argparse
import json
import math
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
TASK_ROOT = PROJECT_ROOT / 'build' / 'pi-rpc'
MODEL = 'local-muse/muse-glimmer-1.5-30b'
THINKING = 'xhigh'
CONTROL_ACTIONS = ('steer', 'follow_up', 'prompt', 'abort', 'stop')
TERMINAL_PHASES = ('completed', 'failed', 'aborted', 'timed_out')


def task_dir(task_root: Path, task: str) -> Path:
    """任务名同时作为日志目录名，避免路径越界或 Windows 特殊名称。"""
    reserved = {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}
    if (not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}', task)
            or task.endswith('.') or task.split('.')[0].upper() in reserved):
        raise ValueError(f'非法任务名：{task}')
    return task_root / task


def atomic_json(path: Path, value: dict) -> None:
    """使用同目录临时文件，避免控制进程读到尚未写完的 JSON。"""
    temporary = path.with_name(f'{path.name}.{uuid.uuid4().hex}.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False) + '\n', encoding='utf-8')
    try:
        for attempt in range(5):
            try:
                temporary.replace(path)
                return
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.05)
    finally:
        temporary.unlink(missing_ok=True)


def read_json(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def print_json(value: dict | list) -> None:
    print(json.dumps(value, ensure_ascii=False), flush=True)


def build_pi_command(tools: str, model: str = MODEL, thinking: str = THINKING) -> list[str]:
    """Windows 上直接启动 npm 包的 Node.js 入口，避免额外命令解释器进程。"""
    if os.name == 'nt':
        launcher = shutil.which('pi.cmd')
        node = shutil.which('node.exe') or shutil.which('node')
        if not launcher or not node:
            raise RuntimeError('找不到本机 pi.cmd 或 Node.js')
        npm_dir = Path(launcher).resolve().parent
        cli = npm_dir / 'node_modules/@earendil-works/pi-coding-agent/dist/bundle/cli.js'
        if not cli.is_file():
            raise RuntimeError(f'找不到 Pi 的 Node.js 入口：{cli}')
        command = [node, str(cli)]
    else:
        launcher = shutil.which('pi')
        if not launcher:
            raise RuntimeError('找不到 Pi 可执行程序')
        command = [launcher]
    return command + [
        '--model', model, '--offline', '--no-approve', '--no-context-files',
        '--no-skills', '--no-mcp', '--tools', tools, '--no-session',
        '--thinking', thinking, '--mode', 'rpc',
    ]


def collect_prompt(args) -> str:
    prompt = args.prompt if args.prompt is not None else Path(args.prompt_file).read_text(encoding='utf-8-sig')
    for filename in args.context:
        path = Path(filename)
        prompt += f'\n\n文件 {filename}\n```\n{path.read_text(encoding="utf-8-sig")}\n```'
    return prompt


class TaskRunner:
    """负责一个 RPC 会话的命令、事件、状态与子进程生命周期。"""

    def __init__(self, directory: Path, command: list[str], prompt: str, timeout: float,
                 keep_open: bool, idle_timeout: float):
        self.directory = directory
        self.command = command
        self.initial_prompt = prompt
        self.timeout = timeout
        self.keep_open = keep_open
        self.idle_timeout = idle_timeout
        self.events = queue.Queue()
        self.pending = {}
        self.process = None
        self.reader = None
        self.phase = 'starting'
        self.active = False
        self.closing = False
        self.round_number = 0
        self.current_prompt = None
        self.round_deadline = None
        self.idle_since = None
        self.cancel_id = None
        self.cancel_phase = None
        self.cancel_deadline = None
        self.tool_starts = 0
        self.tool_ends = 0
        self.tool_errors = 0
        self.last_tool_error = None
        self.last_tool = None
        self.stop_reason = None
        self.final_text = ''
        self.error = None

    def status(self) -> None:
        value = {
            'task': self.directory.name, 'phase': self.phase,
            'alive': self.process is not None and self.process.poll() is None,
            'pid': self.process.pid if self.process else None,
            'round': self.round_number, 'tool_calls': self.tool_ends,
            'tool_starts': self.tool_starts, 'tool_errors': self.tool_errors,
            'last_tool': self.last_tool, 'last_tool_error': self.last_tool_error,
            'stop_reason': self.stop_reason,
            'final_text': self.final_text[-1000:], 'error': self.error,
            'updated_at': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
        }
        atomic_json(self.directory / 'status.json', value)

    def report(self, kind: str, **details) -> None:
        print_json({'task': self.directory.name, 'event': kind, **details})

    def read_stdout(self) -> None:
        """独立读取线程持续消费 stdout；只将需要处理的事件交给主循环。"""
        try:
            with (self.directory / 'events.jsonl').open('ab') as log:
                for line in self.process.stdout:
                    log.write(line)
                    log.flush()
                    try:
                        event = json.loads(line)
                        if not isinstance(event, dict):
                            raise ValueError('RPC 记录必须为 JSON 对象')
                    except (UnicodeError, ValueError) as exc:
                        self.events.put({'type': 'protocol_error', 'error': str(exc)})
                        continue
                    if event.get('type') not in ('message_update', 'tool_execution_update'):
                        self.events.put(event)
        except OSError as exc:
            self.events.put({'type': 'protocol_error', 'error': str(exc)})
        finally:
            self.events.put({'type': 'eof'})

    def send_rpc(self, action: str, message: str | None = None, cid: str | None = None) -> str:
        cid = cid or uuid.uuid4().hex
        command = {'id': cid, 'type': action}
        if message is not None:
            command['message'] = message
        self.pending[cid] = action
        self.write_rpc(command)
        return cid

    def write_rpc(self, command: dict) -> None:
        encoded = (json.dumps(command, ensure_ascii=False) + '\n').encode('utf-8')
        with (self.directory / 'commands.jsonl').open('ab') as log:
            log.write(encoded)
        self.process.stdin.write(encoded)
        self.process.stdin.flush()

    def respond(self, cid: str, success: bool, **details) -> None:
        atomic_json(self.directory / 'responses' / f'{cid}.json', {'id': cid, 'success': success, **details})

    def start_prompt(self, message: str, cid: str | None = None) -> None:
        self.active = True
        self.phase = 'running'
        self.round_number += 1
        self.round_deadline = time.monotonic() + self.timeout if self.timeout else None
        self.idle_since = None
        self.error = self.stop_reason = None
        self.final_text = ''
        self.current_prompt = self.send_rpc('prompt', message, cid)
        self.status()
        self.report('round_started', round=self.round_number)

    def settle(self, phase: str) -> None:
        self.phase = phase
        self.active = False
        self.idle_since = time.monotonic()
        self.round_deadline = None
        self.cancel_phase = None
        self.status()
        self.report('round_settled', phase=phase, round=self.round_number, text=self.final_text[-500:])

    def begin_cancel(self, cid: str | None, phase: str, close: bool) -> None:
        """先通过真正的 RPC clear_queue 清除待执行消息，再请求 abort。"""
        self.closing = self.closing or close
        if not self.active:
            if cid:
                self.respond(cid, True, disposition='idle')
            return
        if self.cancel_deadline:
            if cid:
                self.respond(cid, False, error='已有取消操作正在进行')
            return
        self.cancel_id = cid or uuid.uuid4().hex
        self.cancel_phase = phase
        self.cancel_deadline = time.monotonic() + 5
        self.send_rpc('clear_queue')
        self.report('cancel_requested', reason=phase)

    def handle_response(self, event: dict) -> None:
        cid = event.get('id')
        action = self.pending.pop(cid, None)
        if action is None:
            return
        self.respond(cid, bool(event.get('success')), command=action,
                     data=event.get('data'), error=event.get('error'))
        self.report('response', id=cid, command=action, success=bool(event.get('success')))
        if action == 'clear_queue' and self.cancel_id:
            if not event.get('success'):
                self.error = event.get('error') or '清理 Pi 队列失败'
                self.closing = True
            self.send_rpc('abort', cid=self.cancel_id)
        elif action == 'abort' and cid == self.cancel_id:
            self.cancel_id = None
            if not event.get('success'):
                self.error = event.get('error') or '取消命令失败'
                self.closing = True
            if not self.active:
                self.cancel_deadline = None
        elif action == 'prompt' and cid == self.current_prompt:
            if not event.get('success'):
                self.error = event.get('error') or 'prompt 未被 Pi 接受'
                self.settle('failed')
            elif self.active and (event.get('data') or {}).get('disposition') == 'handled':
                self.settle('completed')

    def handle_event(self, event: dict) -> None:
        kind = event.get('type')
        if kind == 'response':
            self.handle_response(event)
        elif kind == 'tool_execution_start':
            self.tool_starts += 1
            args = event.get('args') or {}
            self.last_tool = {'name': event.get('toolName'), 'path': args.get('path') or args.get('filePath')}
            self.status()
            self.report('tool_start', **self.last_tool)
        elif kind == 'tool_execution_end':
            self.tool_ends += 1
            failed = bool(event.get('isError'))
            self.tool_errors += int(failed)
            if failed:
                self.last_tool_error = next((str(block.get('text', ''))[:240]
                    for block in (event.get('result') or {}).get('content', []) if block.get('type') == 'text'), None)
            self.status()
            self.report('tool_end', name=event.get('toolName'), success=not failed,
                        error=self.last_tool_error if failed else None)
        elif kind == 'message_end' and event.get('message', {}).get('role') == 'assistant':
            message = event['message']
            self.stop_reason = message.get('stopReason')
            self.error = message.get('errorMessage') if self.stop_reason == 'error' else None
            self.final_text = '\n'.join(block.get('text', '') for block in message.get('content', []) if block.get('type') == 'text')
            self.status()
        elif kind == 'agent_settled':
            # agent_end 可能继续重试或执行排队指令；只有 settled 表示本轮空闲。
            phase = self.cancel_phase or ('aborted' if event.get('aborted') else 'completed')
            if phase == 'completed' and self.stop_reason in ('error', 'length'):
                phase = 'failed'
                if self.stop_reason == 'length':
                    self.error = '模型输出达到长度上限，结果可能被截断。请检查已写入的文件并拆分任务。'
            self.settle(phase)
            if self.cancel_id is None:
                self.cancel_deadline = None
        elif kind == 'extension_ui_request' and event.get('method') in ('select', 'confirm', 'input', 'editor'):
            # CLI 不代替用户批准扩展对话，主动取消以免等待无人处理的窗口。
            self.write_rpc({'type': 'extension_ui_response', 'id': event['id'], 'cancelled': True})
        elif kind == 'extension_ui_request' and event.get('method') == 'notify':
            self.report('extension_notify', message=str(event.get('message', ''))[:240])
        elif kind in ('extension_error', 'auto_retry_start', 'auto_retry_end'):
            self.report(kind, error=event.get('error') or event.get('errorMessage') or event.get('finalError'))
            if kind == 'auto_retry_end' and event.get('success') is False:
                self.stop_reason = 'error'
                self.error = event.get('finalError') or 'Pi 重试失败'
                self.status()
        elif kind == 'protocol_error':
            raise RuntimeError(f"Pi RPC 协议错误：{event['error']}")
        elif kind == 'eof':
            if self.active or self.pending:
                raise RuntimeError('Pi 子进程在会话结算或命令确认前退出')
            self.closing = True

    def poll_controls(self) -> None:
        for path in sorted((self.directory / 'inbox').glob('*.json')):
            command = read_json(path)
            path.unlink()
            if not isinstance(command, dict) or not re.fullmatch(r'[a-f0-9]{32}', str(command.get('id', ''))):
                self.report('invalid_control')
                continue
            cid, action, message = command['id'], command.get('action'), command.get('message')
            if self.closing or self.cancel_deadline:
                self.respond(cid, False, error='任务正在结束或取消')
            elif action in ('abort', 'stop'):
                self.begin_cancel(cid, 'aborted', close=action == 'stop')
            elif action == 'prompt' and not self.active:
                self.start_prompt(message, cid)
            elif action in ('steer', 'follow_up') and self.active:
                self.send_rpc(action, message, cid)
            else:
                self.respond(cid, False, error=f'当前状态不支持 {action}')

    def loop(self) -> None:
        self.start_prompt(self.initial_prompt)
        while True:
            try:
                self.handle_event(self.events.get(timeout=0.1))
            except queue.Empty:
                pass
            self.poll_controls()
            now = time.monotonic()
            if self.active and self.round_deadline is not None and now >= self.round_deadline and not self.cancel_deadline:
                self.begin_cancel(None, 'timed_out', close=True)
            if self.cancel_deadline and now >= self.cancel_deadline:
                self.error = '取消超过宽限时间，结束 Pi 子进程'
                self.phase = self.cancel_phase or self.phase
                self.process.terminate()
                break
            if not self.active and not self.pending:
                if self.closing or not self.keep_open:
                    break
                if self.idle_timeout and self.idle_since and now - self.idle_since >= self.idle_timeout:
                    self.report('idle_timeout')
                    break

    def close_process(self) -> None:
        if not self.process:
            return
        try:
            self.process.stdin.close()
        except OSError:
            pass
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.terminate()
            try:
                self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        if self.reader:
            self.reader.join(timeout=3)
        self.process.stdout.close()

    def run(self) -> int:
        # 独立目录及单一运行者；重复任务名不会覆盖正在执行的会话。
        self.directory.mkdir(parents=True, exist_ok=False)
        (self.directory / 'inbox').mkdir()
        (self.directory / 'responses').mkdir()
        self.status()
        try:
            with (self.directory / 'stderr.log').open('wb') as stderr:
                self.process = subprocess.Popen(self.command, cwd=PROJECT_ROOT, stdin=subprocess.PIPE,
                                                stdout=subprocess.PIPE, stderr=stderr)
                self.reader = threading.Thread(target=self.read_stdout, daemon=True)
                self.reader.start()
                self.loop()
        except KeyboardInterrupt:
            self.phase = 'aborted'
            self.error = '调度进程被中断'
            if self.process and self.process.poll() is None:
                self.process.terminate()
        except Exception as exc:
            self.phase = 'failed'
            self.error = str(exc)
        finally:
            self.close_process()
            # 子进程异常退出时，将尚未确认的操作明确标为失败。
            for cid in set(self.pending) | ({self.cancel_id} if self.cancel_id else set()):
                self.respond(cid, False, error=self.error or 'Pi 未确认该操作便退出')
            if self.phase == 'completed' and self.process and self.process.returncode:
                self.phase = 'failed'
                self.error = f'Pi 退出码 {self.process.returncode}'
            self.status()
            self.report('closed', phase=self.phase, error=self.error)
        return 0 if self.phase == 'completed' else 3 if self.phase == 'timed_out' else 1


def run_task(args, command=None, task_root: Path = TASK_ROOT) -> int:
    runner = TaskRunner(task_dir(task_root, args.task),
                        command or build_pi_command(args.tools, args.model, args.thinking),
                        collect_prompt(args), args.timeout, args.keep_open, args.idle_timeout)
    return runner.run()


def cmd_status(args, task_root: Path = TASK_ROOT) -> int:
    if args.task is None:
        print_json([status for path in sorted(task_root.glob('*/status.json')) if (status := read_json(path))])
        return 0
    status = read_json(task_dir(task_root, args.task) / 'status.json')
    print_json(status or {'task': args.task, 'phase': 'missing', 'alive': False})
    return 0 if status else 1


def cmd_send(args, task_root: Path = TASK_ROOT) -> int:
    directory = task_dir(task_root, args.task)
    state = read_json(directory / 'status.json')
    if not state or not state.get('alive'):
        print_json({'success': False, 'error': '任务未运行'})
        return 1
    if args.action in ('prompt', 'steer', 'follow_up') and not args.message:
        raise ValueError(f'{args.action} 需要消息内容')
    cid = uuid.uuid4().hex
    atomic_json(directory / 'inbox' / f'{time.time_ns()}-{cid}.json',
                {'id': cid, 'action': args.action, 'message': args.message})
    if args.wait == 0:
        print_json({'id': cid, 'submitted': True, 'confirmed': False})
        return 0
    deadline = time.monotonic() + args.wait
    while time.monotonic() <= deadline:
        response = read_json(directory / 'responses' / f'{cid}.json')
        if response:
            print_json(response)
            return 0 if response['success'] else 1
        time.sleep(0.1)
    print_json({'id': cid, 'success': False, 'error': '等待 RPC 确认超时，可检查任务及响应文件'})
    return 3


def seconds(value: str) -> float:
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise argparse.ArgumentTypeError('秒数应为非负有限数字')
    return number


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description='管理本地模型的 Pi RPC 会话')
    sub = parser.add_subparsers(dest='command', required=True)
    run = sub.add_parser('run', help='启动独立任务，会话结束后默认关闭')
    run.add_argument('task')
    prompt = run.add_mutually_exclusive_group(required=True)
    prompt.add_argument('--prompt')
    prompt.add_argument('--prompt-file', help='UTF-8 提示词文件')
    run.add_argument('--context', action='append', default=[], help='追加文件上下文，可重复使用')
    run.add_argument('--model', default=MODEL, help=f'Pi 模型标识，默认 {MODEL}')
    run.add_argument('--thinking', default=THINKING, help=f'Pi 推理档位，默认 {THINKING}')
    run.add_argument('--tools', default='read,edit,write', help='逗号分隔的 Pi 工具')
    run.add_argument('--timeout', type=seconds, default=600, help='每轮秒数，0 表示不限')
    run.add_argument('--keep-open', action='store_true', help='结算后保留会话供后续 prompt')
    run.add_argument('--idle-timeout', type=seconds, default=600, help='保留会话的空闲秒数，0 表示不限')
    run.set_defaults(func=run_task)
    status = sub.add_parser('status', help='查看指定任务，省略任务名时列出全部')
    status.add_argument('task', nargs='?')
    status.set_defaults(func=cmd_status)
    send = sub.add_parser('send', help='向运行中任务投递指令并等待 RPC 确认')
    send.add_argument('task')
    send.add_argument('action', choices=CONTROL_ACTIONS)
    send.add_argument('message', nargs='?')
    send.add_argument('--wait', type=seconds, default=10)
    send.set_defaults(func=cmd_send)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (OSError, RuntimeError, ValueError) as exc:
        print_json({'success': False, 'error': str(exc)})
        return 1


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    raise SystemExit(main())
