import React, { useEffect, useState } from "react";
import { api } from "../api";
import { formatResult, cmdLabel, dispositionZh } from "../format";

export default function Commands() {
  const [list, setList] = useState([]);
  const [msg, setMsg] = useState("");
  const load = () => api.commands().then(setList);
  useEffect(() => { load(); }, []);
  return (
    <div className="page">
      <h2>指令槽</h2>
      <p className="sub">已下发的点动、到位、半截与轨迹令。请求速是点动手带来的参数；落账速是实际记账速度（封顶档=轴限速，拒发档不执行）。看状态，不看原始报文。</p>
      <div className="panel">
        <div className="row"><button type="button" className="ghost" onClick={load}>刷新</button></div>
        <table>
          <thead>
            <tr>
              <th>号</th><th>轴</th><th>类型</th><th>目标</th>
              <th>请求速</th><th>落账速</th><th>处置</th><th>状态</th><th>备注</th>
            </tr>
          </thead>
          <tbody>
            {list.map((c) => {
              const rejected = c.status === "rejected";
              return (
                <tr key={c.id} className={rejected ? "row-rejected" : ""} data-testid={`cmd-row-${c.id}`} data-status={c.status}>
                  <td>{c.id}</td>
                  <td>{c.axis_id}</td>
                  <td>{c.kind}</td>
                  <td>{c.target ?? "-"}</td>
                  <td data-testid={`cmd-req-${c.id}`}>{c.req_speed ?? c.speed ?? "-"}</td>
                  <td data-testid={`cmd-book-${c.id}`}>
                    {c.disposition === "reject" || rejected ? "—（拒发未执行）" : (c.speed ?? "-")}
                  </td>
                  <td><span className={"disp-tag " + (c.disposition || "normal")}>{dispositionZh(c.disposition)}</span></td>
                  <td><span className={"status-tag status-" + c.status}>{c.status}</span></td>
                  <td>{c.note}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
        <p className="sub" style={{ marginTop: 12 }}>{list.slice(0, 5).map(cmdLabel).join(" ｜ ")}</p>
        {msg && <div className="flash">{formatResult(msg)}</div>}
      </div>
    </div>
  );
}
