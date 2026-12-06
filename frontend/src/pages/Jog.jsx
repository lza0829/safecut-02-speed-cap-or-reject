import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { formatResult, stateZh, dispositionZh } from "../format";

const BURST_ID = "speed-burst-jia";
const BURST = { axis: "J3", delta: 5, speed: 120 };

export default function Jog() {
  const [axes, setAxes] = useState([]);
  const [policy, setPolicy] = useState(null);
  const [axisId, setAxisId] = useState(BURST.axis);
  const [delta, setDelta] = useState(BURST.delta);
  const [target, setTarget] = useState(40);
  const [speed, setSpeed] = useState("");
  const [msg, setMsg] = useState("");
  const [bad, setBad] = useState(false);
  const [busy, setBusy] = useState(false);
  const [last, setLast] = useState(null);

  const loadAxes = () => api.axes().then(setAxes).catch(() => {});
  const loadPolicy = () => api.policy().then(setPolicy).catch(() => {});
  useEffect(() => { loadAxes(); loadPolicy(); }, []);

  const j3 = axes.find((a) => a.id === BURST.axis);
  const gear = policy && policy.speed_cap === "reject" ? "reject" : "cap";
  const j3Angle = j3 ? Number(j3.pos) : null;
  const j3Limit = j3 ? Number(j3.vel_limit) : null;
  const burstTarget = j3Angle == null ? null : j3Angle + BURST.delta;

  const run = async (fn) => {
    setBusy(true);
    try {
      const r = await fn();
      setLast(r);
      setMsg(formatResult(r));
      setBad(String(r.结果 || "").includes("拒") || String(r.结果 || "").includes("失败"));
      await loadAxes();
      await loadPolicy();
      return r;
    } catch (e) {
      setMsg(String(e.message || e));
      setBad(true);
      return null;
    } finally {
      setBusy(false);
    }
  };

  // speed-burst-jia：具名超速小幅点动。参数以服务端预设登记为准，
  // 这里把表单同步成同一组参数，保证页面上速度参数框与按钮携带值同窗可核。
  const fireBurst = () => {
    setAxisId(BURST.axis);
    setDelta(BURST.delta);
    setSpeed(String(BURST.speed));
    return run(() => api.jogPreset(BURST_ID));
  };

  // 对照袋：不填超速速度（留空 → 后端取轴册限速），两档下都必须成功。
  const fireControl = () =>
    run(() => api.jog({ axis_id: BURST.axis, delta: BURST.delta, speed: null, ref: "control-default-jia" }));

  const fireManualJog = () =>
    run(() => api.jog({ axis_id: axisId, delta: Number(delta), speed: speed === "" ? null : Number(speed) }));
  const fireManualGoto = () =>
    run(() => api.goto({ axis_id: axisId, target: Number(target), speed: speed === "" ? null : Number(speed) }));

  return (
    <div className="page">
      <h2>点动手</h2>
      <p className="sub">相对点动或绝对到位。超速怎么处置只听「限幅钉」的超速处置口；轴册限速是阈值，速度框只带请求值，两者都不能顶替权威口。</p>

      <div className="panel burst-panel" data-testid="overspeed-main-bag">
        <div className="burst-head">
          <h3>超速主袋 · {BURST_ID}</h3>
          <span className={"auth-badge " + gear} data-testid="jog-authority-gear" data-gear={gear}>
            当前权威口档：{gear === "reject" ? "超速拒发 reject" : "超速封顶 cap"}
          </span>
          <Link className="port-link" to="/policy">去限幅钉拨口 →</Link>
        </div>

        <div className="copy-strip" data-testid="j3-axis-copy">
          <strong>{BURST.axis} 腕滚 · 轴册抄录</strong>
          <span>限速 <b data-testid="j3-limit-copy">{j3Limit ?? "…"}</b></span>
          <span>当前角 <b data-testid="j3-angle-copy">{j3Angle == null ? "…" : j3Angle.toFixed(1)}°</b></span>
          <span>软限 [{j3 ? j3.soft_min : "…"}, {j3 ? j3.soft_max : "…"}]</span>
          <span>轴态 <b>{j3 ? stateZh(j3.state) : "…"}</b></span>
        </div>

        <div className="copy-strip params-strip" data-testid="burst-params">
          <span>动作 <code>{BURST_ID}</code></span>
          <span>轴 <b>{BURST.axis}</b></span>
          <span>小幅增量 Δ=<b>{BURST.delta}°</b>（沿点动正方向）</span>
          <span>请求速度 <b className="over-speed">{BURST.speed}</b>（明显大于限速 {j3Limit ?? 50}）</span>
          <span>目标角 ≈ <b>{burstTarget == null ? "…" : burstTarget.toFixed(1)}°</b>，仍在软限内</span>
        </div>

        <div className="row burst-actions">
          <button
            type="button"
            id="speed-burst-jia"
            data-testid="speed-burst-jia"
            data-name={BURST_ID}
            data-preset={BURST_ID}
            data-axis={BURST.axis}
            data-delta={BURST.delta}
            data-speed={BURST.speed}
            className="burst-btn"
            disabled={busy}
            onClick={fireBurst}
          >
            {BURST_ID} · 发 J3 超速小幅点动（Δ{BURST.delta}° · 请求 {BURST.speed} &gt; 限速 {j3Limit ?? 50}）
          </button>
          <button
            type="button"
            className="ghost"
            data-testid="control-default-jia"
            data-name="control-default-jia"
            disabled={busy}
            onClick={fireControl}
          >
            对照袋 · 默认速度点动一笔（J3 Δ{BURST.delta}° · 速度留空=轴限）
          </button>
          <button type="button" className="ghost" onClick={() => { loadAxes(); loadPolicy(); }}>刷新同窗</button>
        </div>

        {msg && <div className={"flash" + (bad ? " bad" : "")} data-testid="jog-flash">{msg}</div>}

        {last && last.指令号 != null && (
          <div className="account-strip" data-testid="jog-account">
            <span className={"disp-tag " + (last.disposition || "normal")} data-testid="account-disposition">
              处置：{dispositionZh(last.disposition)}
            </span>
            {last.角前 != null && (
              <span data-testid="account-angle">
                轴角 {Number(last.角前).toFixed(1)} → {Number(last.角后).toFixed(1)}（Δ{Number(last.角差).toFixed(1)}）
              </span>
            )}
            {last.请求速度 != null && (
              <span data-testid="account-speed">
                请求速 {last.请求速度} ｜ 落账速 {last.落账速度 == null ? "—（拒发未执行）" : last.落账速度} ｜ 轴限速 {last.轴限速}
              </span>
            )}
            <span data-testid="account-cid">指令槽 #{last.指令号}</span>
          </div>
        )}
      </div>

      <div className="panel">
        <h3>通用点动手（任意轴 / 自定义增量与速度）</h3>
        <div className="row">
          <label>轴
            <select value={axisId} onChange={(e) => setAxisId(e.target.value)}>
              {axes.map((a) => <option key={a.id} value={a.id}>{a.id} {a.name}（限速 {a.vel_limit}）</option>)}
            </select>
          </label>
          <label>点动增量
            <input value={delta} onChange={(e) => setDelta(e.target.value)} />
          </label>
          <label>到位角
            <input value={target} onChange={(e) => setTarget(e.target.value)} />
          </label>
          <label>速度(可空)
            <input value={speed} onChange={(e) => setSpeed(e.target.value)} placeholder="默认轴限" />
          </label>
        </div>
        <div className="row">
          <button type="button" disabled={busy} onClick={fireManualJog}>点动</button>
          <button type="button" className="ghost" disabled={busy} onClick={fireManualGoto}>到位</button>
        </div>
        <p className="sub" style={{ marginBottom: 0 }}>速度框留空即按轴册限速；填入超过限速的值时，结果完全由限幅钉超速口决定（封顶成功或拒发不动角），本页不做本地擅断。</p>
      </div>

      <div className="panel">
        <h3>轴角同窗（轴册实时抄录）</h3>
        <div className="row">
          {axes.map((a) => (
            <div key={a.id} className="axis-card" data-testid={`axis-card-${a.id}`} data-state={a.state}>
              <strong>{a.id} {a.name}</strong>
              <div>角 <b data-testid={`axis-pos-${a.id}`}>{Number(a.pos).toFixed(1)}°</b></div>
              <div>限速 <b data-testid={`axis-limit-${a.id}`}>{a.vel_limit}</b> ｜ 软限 [{a.soft_min},{a.soft_max}]</div>
              <span className={"tag state-" + a.state} data-testid={`axis-state-${a.id}`}>{stateZh(a.state)}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
