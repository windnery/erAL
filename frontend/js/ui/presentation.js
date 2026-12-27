import { parseColoredMessage } from './colored_text.js';

// 首次选择接上刚读完的正文，后续仅延续同一个事件。
export function beginEventHistory(enabled, eventId, previous) {
  if (!enabled) return null;
  const sameEvent = !previous?.eventId || previous.eventId === eventId;
  return { eventId, nodes: sameEvent ? [...(previous?.nodes ?? [])] : [] };
}

export function normalizePresentation(result) {
  if (result == null) return [];

  // 结构化分区保留后端给定的顺序。
  if (typeof result === 'object' && Array.isArray(result.blocks)) {
    const blocks = [];
    for (const block of result.blocks) {
      if (!block || typeof block !== 'object') continue;
      if (!Array.isArray(block.lines)) continue;
      const lines = block.lines.filter(line => typeof line === 'string');
      if (!lines.some(line => line.trim() !== '')) continue;
      const kind = typeof block.kind === 'string' ? block.kind : '';
      blocks.push({ kind, lines });
    }
    return blocks;
  }

  // 兼容旧消息列表，空字符串表示分区边界。
  const messages = typeof result === 'string' ? [result] : result;
  if (!Array.isArray(messages)) return [];
  const blocks = [];
  let lines = [];
  for (const message of messages) {
    if (typeof message !== 'string') continue;
    if (message === '') {
      if (lines.some(line => line.trim() !== '')) blocks.push({ kind: 'message', lines });
      lines = [];
    } else {
      lines.push(message);
    }
  }
  if (lines.some(line => line.trim() !== '')) blocks.push({ kind: 'message', lines });
  return blocks;
}

export function appendPresentationText(element, text) {
  for (const node of parseColoredMessage(text)) {
    // 只识别事件正文里成对的划线标记，口上和玩家姓名始终作为纯文字插入。
    const parts = node.text.split(/\[\[s\]\](.+?)\[\[\/s\]\]/g);
    parts.forEach((part, index) => {
      if (!part) return;
      const span = document.createElement(index % 2 ? 's' : 'span');
      span.textContent = part;
      if (node.color) span.style.color = node.color;
      element.appendChild(span);
    });
  }
}

export function createPresentationBlock(block) {
  const section = document.createElement('section');
  section.className = 'presentation-block';

  const kind = block && typeof block.kind === 'string' ? block.kind : '';
  section.dataset.kind = kind;

  const lines = block && Array.isArray(block.lines) ? block.lines : [];
  for (const line of lines) {
    if (typeof line !== 'string') continue;
    const p = document.createElement('p');
    if (line === '') p.appendChild(document.createElement('br'));
    appendPresentationText(p, line);
    section.appendChild(p);
  }

  return section;
}
