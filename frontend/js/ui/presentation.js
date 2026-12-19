import { parseColoredMessage } from './colored_text.js';

const KIND_LABELS = {
  source: '行为反应（Source）',
  stamina: '体力与气力',
  palam: '参数与状态',
  favor: '关系变化',
  work: '工作量',
  exp: '经验',
  ejaculation: '状态变化',
  npc_events: '期间事件',
  time: '时间',
  exhaustion: '其他结算',
  finance: '资金',
  ability: '能力',
  talent: '素质',
  settlement: '日终结算',
  item: '道具效果'
};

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
    const span = document.createElement('span');
    span.textContent = node.text;
    if (node.color) span.style.color = node.color;
    element.appendChild(span);
  }
}

export function createPresentationBlock(block) {
  const section = document.createElement('section');
  section.className = 'presentation-block';

  const kind = block && typeof block.kind === 'string' ? block.kind : '';
  section.dataset.kind = kind;

  if (Object.prototype.hasOwnProperty.call(KIND_LABELS, kind)) {
    const heading = document.createElement('h3');
    heading.className = 'presentation-heading';
    heading.textContent = KIND_LABELS[kind];
    section.appendChild(heading);
  }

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
