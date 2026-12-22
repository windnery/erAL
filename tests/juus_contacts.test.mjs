import assert from 'node:assert/strict';
import test from 'node:test';
import { filterContacts } from '../frontend/js/ui/juus.js';

const contacts = [
    { name: 'Z23', id: 'Z23', alignment: '2', relationship_label: '恋人', chat_status_type: 'online' },
    { name: '标枪', id: 'javelin', alignment: '6', relationship_label: '恋人', chat_status_type: 'busy' },
    { name: '绫波', id: 'ayanami', alignment: '1', relationship_label: '陌生', chat_status_type: 'offline' },
];

test('啾信名称搜索兼容中文、代号和全角输入', () => {
    for (const [query, contact] of [[' ｚ ２３', 0], ['标', 1], ['JaVe', 1], ['绫波', 2]]) {
        assert.deepEqual(filterContacts(contacts, { query }), [contacts[contact]]);
    }
    assert.deepEqual(filterContacts(contacts, { query: '  ' }), contacts);
    assert.deepEqual(filterContacts(contacts, { query: '不在通讯录' }), []);
});

test('关系、状态、名称和阵营叠加，重置恢复原顺序', () => {
    const filters = { relation: '恋人', status: 'busy', query: '枪', faction: '6' };
    assert.deepEqual(filterContacts(contacts, filters), [contacts[1]]);
    for (const excluded of [{ relation: '陌生' }, { status: 'online' }, { faction: '2' }, { query: 'Z' }]) {
        assert.deepEqual(filterContacts(contacts, { ...filters, ...excluded }), []);
    }
    assert.deepEqual(filterContacts(contacts, { relation: '恋人' }), contacts.slice(0, 2));
    assert.deepEqual(filterContacts(contacts, { status: 'offline' }), contacts.slice(2));
    assert.deepEqual(filterContacts(contacts, { faction: 'all' }), contacts);
    assert.deepEqual(filterContacts([], filters), []);
});
