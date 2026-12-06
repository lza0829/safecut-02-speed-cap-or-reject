import React, { useEffect, useState } from "react";
import { api } from "../api";
import { formatResult, gearZh } from "../format";

const GEARS = [
  {
    value: "cap",
    testid: "overspeed-cap",
    id: "overspeed-cap",
    title: "超速封顶",
    code: "cap",
    desc: "超限笔仍判成功：落账速度帽到轴限速，角按点动方向变化，禁止按超限原速记账。",
  },
  {
    value: "reject",
    testid: "overspeed-reject",
    id: "overspeed-reject",
    title: "超速拒发",
    code: "reject",
    desc: "超限笔整笔拒发：不建运动、轴角保持裁前，指令槽留 rejected 速度迹，事记单列。",
  },
];

export default function Policy() {
  const [p, setP] = useState(null);
  const [msg, setMsg] = useState("");
  const [portMsg, setPortMsg] = useState("");
  const [portBusy, setPortBusy] = useState(false);
  const load = () => api.policy().then(setP);
  useEffect(() => { load(); }, []);
  if (!p) return <div className="page"><h2>限幅钉</h2></div>;

  // 超速处置口：拨档即调后端专口落库，是唯一权威；不经过“保存”也立即生效，
  // 整页重进 / 冷加载后都从库里读回同一档。
  const persistPort = async (mode) => {
    if (mode !== "cap" && mode !== "reject") return;
    const prev = p.speed_cap;
    if (mode === prev) {
      setPortMsg(`超速处置口当前已是「${gearZh(mode)}」，无需重复拨档。`);
      return;
    }
    setPortBusy(true);
    setPortMsg("");
    setP({ ...p, speed_cap: mode });
    try {
      const r = await api.setSpeedCap(mode);
      setPortMsg(formatResult(r));
      await load();
    } catch (e) {
      setP({ ...p, speed_cap: prev });
      setPortMsg(String(e.message || e));
    } finally {
      setPortBusy(false);
    }
  };

  const save = async () => {
    const r = await api.setPolicy({
      soft_limit: p.soft_limit,
      speed_cap: p.speed_cap,
      estop_clears_queue: !!p.estop_clears_queue,
      require_interlock: !!p.require_interlock,
    });
    setMsg(formatResult(r));
    load();
  };

  return (
    <div className="page">
      <h2>限幅钉</h2>
      <p className="sub">软限越界怎么处置、超速听哪一枚口、急停是否清队、动前是否强制互锁合上。限速数字在轴册、速度参数在点动手，都不是超速处置权威。</p>

      <div className="panel port-panel" data-testid="overspeed-port-panel">
        <div className="port-head">
          <h3>超速处置口（唯一权威）</h3>
          <span
            className={"port-current " + p.speed_cap}
            data-testid="overspeed-port-value"
            data-gear={p.speed_cap}
          >
            口档：{gearZh(p.speed_cap)}
          </span>
        </div>
        <p className="sub" style={{ marginBottom: 12 }}>
          对 J3 腕滚 <code>speed-burst-jia</code>（请求 120 &gt; 轴册限速 50）这类超速点动，当拍只许一种处置：
          封顶则本笔成功且落账速度 ≤ 50、角差非零；拒发则本笔不成功、角差为零。把口拨到对面再发同构笔，成败必须反过来。
        </p>
        <div className="port-switch" role="radiogroup" aria-label="超速处置口" data-testid="overspeed-port">
          {GEARS.map((g) => (
            <button
              key={g.value}
              type="button"
              role="radio"
              aria-checked={p.speed_cap === g.value}
              id={g.id}
              data-testid={g.testid}
              data-gear={g.value}
              className={"port-btn " + g.value + (p.speed_cap === g.value ? " on" : "")}
              disabled={portBusy}
              onClick={() => persistPort(g.value)}
            >
              <span className="port-btn-title"><strong>{g.title}</strong><code>{g.code}</code></span>
              <span className="port-btn-desc">{g.desc}</span>
            </button>
          ))}
        </div>
        <div className="row port-select-row">
          <label htmlFor="speed-cap-select">下拉等价拨档</label>
          <select
            id="speed-cap-select"
            data-testid="speed-cap-select"
            value={p.speed_cap}
            disabled={portBusy}
            onChange={(e) => persistPort(e.target.value)}
          >
            <option value="cap">超速封顶 cap</option>
            <option value="reject">超速拒发 reject</option>
          </select>
          <span className="sub" style={{ margin: 0 }}>拨档即落库，刷新页面与冷加载后仍在。</span>
        </div>
        {portMsg && (
          <div className={"flash " + (p.speed_cap === "reject" ? " bad" : "")} data-testid="overspeed-port-flash">
            {portMsg}
          </div>
        )}
      </div>

      <div className="panel">
        <div className="row">
          <label htmlFor="soft-limit-select">软限命运口</label>
          <select
            id="soft-limit-select"
            value={p.soft_limit}
            onChange={(e) => setP({ ...p, soft_limit: e.target.value })}
          >
            <option value="clamp">夹到边界</option>
            <option value="reject">越界拒发</option>
          </select>
          <label><input type="checkbox" checked={!!p.estop_clears_queue} onChange={(e) => setP({ ...p, estop_clears_queue: e.target.checked ? 1 : 0 })} /> 急停清队</label>
          <label><input type="checkbox" checked={!!p.require_interlock} onChange={(e) => setP({ ...p, require_interlock: e.target.checked ? 1 : 0 })} /> 动前要互锁合</label>
          <button type="button" onClick={save}>保存限幅钉</button>
        </div>
        {msg && <div className="flash" data-testid="policy-save-flash">{msg}</div>}
      </div>
    </div>
  );
}
