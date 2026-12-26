import assert from 'node:assert/strict';
import test from 'node:test';
import { cappedCount, shopLabel, stockLabel } from '../frontend/js/ui/daily_shop.js';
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
