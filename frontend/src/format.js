/** 接口结果收人话，禁止页面直接吐原始 JSON。 */
export function formatResult(x) {
  if (x == null) return "";
  if (typeof x === "string") return x;
  if (typeof x !== "object") return String(x);
  if (Array.isArray(x)) return `共 ${x.length} 条`;
  const parts = [];
  if (x.结果) parts.push(String(x.结果));
  if (x.说明) parts.push(String(x.说明));
  if (x.disposition) parts.push(`处置 ${dispositionZh(x.disposition)}`);
  if (x.指令号 != null) parts.push(`指令 ${x.指令号}`);
  if (x.中点 != null) parts.push(`中点 ${x.中点}`);
  if (x.角前 != null && x.角后 != null) parts.push(`角 ${Number(x.角前).toFixed(1)}→${Number(x.角后).toFixed(1)}（Δ${Number(x.角差).toFixed(1)}）`);
  if (x.请求速度 != null) parts.push(`请求速 ${x.请求速度}`);
  if (x.落账速度 != null) parts.push(`落账速 ${x.落账速度}`);
  if (x.轴限速 != null) parts.push(`轴限速 ${x.轴限速}`);
  if (x.对齐 != null) parts.push(x.对齐 ? "合缝" : "撕裂");
  if (x.轴数 != null) parts.push(`轴 ${x.轴数}`);
  if (x.未完指令 != null) parts.push(`未完令 ${x.未完指令}`);
  if (x.急停 != null) parts.push(x.急停 ? "急停中" : "急停松开");
  if (x.soft_limit) parts.push(`软限 ${x.soft_limit}`);
  if (x.speed_cap) parts.push(`超速口 ${gearZh(x.speed_cap)}`);
  if (x.超速封顶笔数 != null) parts.push(`封顶笔 ${x.超速封顶笔数}`);
  if (x.超速拒发笔数 != null) parts.push(`拒发笔 ${x.超速拒发笔数}`);
  if (x.engaged != null) parts.push(x.engaged ? `急停·${x.reason || ""}` : "急停松开");
  if (parts.length) return parts.join(" · ");
  return Object.keys(x)
    .map((k) => `${k} ${x[k]}`)
    .join(" · ");
}

export function gearZh(g) {
  return ({ cap: "超速封顶 cap", reject: "超速拒发 reject" }[g] || String(g));
}

export function dispositionZh(d) {
  return ({ cap: "超速封顶", reject: "超速拒发", normal: "常规通过" }[d] || d || "—");
}

export function kindZh(k) {
  return ({
    seed: "种子",
    policy: "限幅钉",
    overspeed_port: "超速口拨档",
    jog: "点动",
    overspeed_cap: "超速封顶",
    overspeed_reject: "超速拒发",
    reject: "越限拒发",
    interlock: "互锁",
    estop: "急停",
    recover: "恢复",
    half: "半截令",
    segment: "轨迹段",
  }[k] || k);
}

export function axisLabel(a) {
  if (!a) return "";
  return `${a.id} ${a.name} · 角 ${Number(a.pos).toFixed(1)} · 软限[${a.soft_min},${a.soft_max}] · 限速 ${a.vel_limit} · ${stateZh(a.state)}`;
}

export function stateZh(s) {
  return ({ idle: "空闲", moving: "运动中", held: "冻结", estop: "急停切断" }[s] || s);
}

export function cmdLabel(c) {
  if (!c) return "";
  return `#${c.id} ${c.axis_id} ${c.kind} → ${c.target ?? "-"} @${c.speed ?? "-"} · ${c.status}${c.note ? " · " + c.note : ""}`;
}
