// 图纸、研发树和舰装栏共用基础资料，未强化、未计入实战修正。
export function gearStats(item) {
    const parts = Object.entries(item.stats).filter(([, value]) => value).map(([key, value]) => key + ' +' + value);
    const weapon = item.weapon;
    if (weapon['弹种']) parts.push(weapon['弹种']);
    if (weapon['伤害']) parts.push('伤害 ' + weapon['伤害']);
    if (weapon['飞机基础耐久']) parts.push('飞机耐久 ' + weapon['飞机基础耐久']);
    if (weapon['飞机速度']) parts.push('航速 ' + weapon['飞机速度']);
    return parts.join('　');
}
