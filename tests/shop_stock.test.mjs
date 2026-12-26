import assert from 'node:assert/strict';
import test from 'node:test';
import { cappedCount, cartSummary, refreshLabel, shopLabel, stockLabel } from '../frontend/js/ui/daily_shop.js';
import { hasKitchenMenu } from '../frontend/js/ui/kitchen.js';

test('特卖、余量和解锁条件沿用原商品行，不能超买', () => {
    const item = { name: '园艺肥料', stock: 3, regular_price: 8, price: 6 };
    assert.equal(cappedCount(item, 10), 3);
    assert.equal(cappedCount(item, -1), 0);
    assert.equal(cappedCount({}, 30), 30);
    assert.equal(shopLabel(item, 2), '特卖 园艺肥料(¥6) x2');
    assert.equal(stockLabel(item), '余3');
    item.unavailable = '仅周末供应';
    assert.equal(cappedCount(item, 2), 0);
    assert.equal(stockLabel(item), '未开放');
    item.unavailable = '今日售罄，明日补货';
    item.stock = 0;
    assert.equal(stockLabel(item), '售罄');
});

test('逛街及喂食使用统一选择菜单', () => {
    for (const key of ['window_shop', 'window_shop_together', 'feed_snack']) assert.ok(hasKitchenMenu(key));
});

test('游戏时间的三个换价时刻标明今天或明天', () => {
    assert.equal(refreshLabel(720), '下次刷新 今日 12:00');
    assert.equal(refreshLabel(1440 + 1080), '下次刷新 今日 18:00');
    assert.equal(refreshLabel(1440 * 12), '下次刷新 明日 00:00');
});

test('整车按当前单价显示总价和节省金额，换价后保留数量并重新计算', () => {
    const quantities = { fertilizer: 2, rice: 1, tea_milk: 0, missing: 10 };
    const morning = [
        { item_id: 'fertilizer', price: 6, regular_price: 8, offer_until: 720 },
        { item_id: 'rice', price: 12, offer_until: 720 },
        { item_id: 'tea_milk', price: 18, offer_until: 720 },
    ];
    assert.deepEqual(cartSummary(morning, quantities), {
        counts: { fertilizer: 2, rice: 1 }, until: 720, price: 24, saved: 4,
    });
    const noon = [
        { item_id: 'fertilizer', price: 8, offer_until: 1080 },
        { item_id: 'rice', price: 10, regular_price: 12, offer_until: 1080 },
    ];
    assert.deepEqual(cartSummary(noon, quantities), {
        counts: { fertilizer: 2, rice: 1 }, until: 1080, price: 26, saved: 2,
    });
    assert.deepEqual(cartSummary([{ item_id: 'gift_rose', price: 70 }], { gift_rose: 1 }), {
        counts: { gift_rose: 1 }, until: null, price: 70, saved: 0,
    });
});
