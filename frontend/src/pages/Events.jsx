import React, { useEffect, useState } from "react";
import { api } from "../api";
import { kindZh } from "../format";

export default function Events() {
  const [list, setList] = useState([]);
  const load = () => api.events().then(setList);
  useEffect(() => { load(); }, []);
  return (
    <div className="page">
      <h2>事记卷</h2>
      <p className="sub">点动、超速封顶、超速拒发、超速口拨档、急停、互锁、半截与合缝相关事件，按落账时间倒序（新在上）。超速拒与封顶成功是两条不同的事记，文案不混用。</p>
      <div className="panel">
        <div className="row"><button type="button" className="ghost" onClick={load}>刷新</button></div>
        <table>
          <thead><tr><th>时间</th><th>类</th><th>详情</th></tr></thead>
          <tbody>
            {list.map((e) => (
              <tr key={e.id} className={"event-row event-" + e.kind} data-testid={`event-row-${e.id}`} data-kind={e.kind}>
                <td>{e.at}</td>
                <td>
                  <span className={"kind-tag kind-" + e.kind}>{kindZh(e.kind)}</span>
                  <code className="kind-code">{e.kind}</code>
                </td>
                <td data-testid={`event-detail-${e.id}`}>{e.detail}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
