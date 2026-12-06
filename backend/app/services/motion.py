from __future__ import annotations
from app.db import db, rows, one, log


# 超速处置口（限幅钉 policy.speed_cap）只有两档，同拍只许一种处置
SPEED_GEAR_CAP = "cap"        # 超速封顶：本笔成功，落账速度帽到轴限速，角按点动方向变化
SPEED_GEAR_REJECT = "reject"  # 超速拒发：整笔不发，角保持裁前
SPEED_GEARS = (SPEED_GEAR_CAP, SPEED_GEAR_REJECT)

# speed-burst-jia：J3 腕滚的小幅超速点动。
# 速度 120 明显大于轴册抄录的 J3 限速 50；增量 5° 很小，目标 0→5 仍在软限 [-180,180] 内。
SPEED_BURST_JIA = {
    "id": "speed-burst-jia",
    "label": "J3 腕滚 · 小幅超速点动",
    "axis_id": "J3",
    "delta": 5.0,
    "speed": 120.0,
}
JOG_PRESETS = {SPEED_BURST_JIA["id"]: SPEED_BURST_JIA}


def list_jog_presets():
    return [dict(v) for v in JOG_PRESETS.values()]


def _num_or_none(v):
    if v is None or v == "":
        return None
    return float(v)


def _policy(con):
    return one(con, "SELECT * FROM policy WHERE id=1")


def _estop(con):
    return one(con, "SELECT * FROM estop WHERE id=1")


def _interlocks_ok(con) -> bool:
    p = _policy(con)
    if not p or not p["require_interlock"]:
        return True
    open_ones = rows(con, "SELECT * FROM interlocks WHERE closed=0")
    return len(open_ones) == 0


def _speed_decision(policy: dict | None, requested_speed: float, vel_limit: float) -> dict:
    """超速当拍的唯一裁决：阈值只来自轴册 vel_limit，处置档只听限幅钉 speed_cap 口。

    返回 over / gear / disposition / booked（封顶后的落账速度；拒发为 None）。
    未知档按封顶处理并由写入校验杜绝，保证永远只有 cap 成功或 reject 拒发两种结局。
    """
    req = float(requested_speed)
    lim = float(vel_limit)
    if req <= lim:
        return {
            "over": False, "gear": None, "disposition": "normal",
            "requested": req, "limit": lim, "booked": req,
        }
    gear = (policy or {}).get("speed_cap") or SPEED_GEAR_CAP
    if gear not in SPEED_GEARS:
        gear = SPEED_GEAR_CAP
    if gear == SPEED_GEAR_REJECT:
        return {
            "over": True, "gear": SPEED_GEAR_REJECT, "disposition": SPEED_GEAR_REJECT,
            "requested": req, "limit": lim, "booked": None,
        }
    return {
        "over": True, "gear": SPEED_GEAR_CAP, "disposition": SPEED_GEAR_CAP,
        "requested": req, "limit": lim, "booked": lim,
    }


def list_axes():
    with db() as con:
        return rows(con, "SELECT * FROM axes ORDER BY id")


def list_commands():
    with db() as con:
        return rows(con, "SELECT * FROM commands ORDER BY id DESC LIMIT 80")


def list_segments():
    with db() as con:
        return rows(con, "SELECT * FROM segments ORDER BY id DESC LIMIT 40")


def get_policy():
    with db() as con:
        return _policy(con)


def set_policy(soft_limit: str, speed_cap: str, estop_clears_queue: bool, require_interlock: bool):
    soft_limit = soft_limit if soft_limit in ("clamp", "reject") else "clamp"
    speed_cap = speed_cap if speed_cap in SPEED_GEARS else SPEED_GEAR_CAP
    with db() as con:
        con.execute(
            "UPDATE policy SET soft_limit=?, speed_cap=?, estop_clears_queue=?, require_interlock=? WHERE id=1",
            (soft_limit, speed_cap, 1 if estop_clears_queue else 0, 1 if require_interlock else 0),
        )
        log(con, "policy", f"限幅钉保存 soft={soft_limit} speed={speed_cap} 清队={estop_clears_queue} 互锁={require_interlock}")
        return {
            "结果": "已保存",
            "说明": "限幅钉已更新",
            "soft_limit": soft_limit,
            "speed_cap": speed_cap,
        }


def set_speed_cap(mode: str):
    """限幅钉上新开的超速处置口：只拨 speed_cap 这一枚权威档，其余策略保持不变并落库。"""
    mode = str(mode or "")
    if mode not in SPEED_GEARS:
        return {"结果": "失败", "说明": f"超速处置口只接受 {SPEED_GEAR_CAP}（超速封顶）或 {SPEED_GEAR_REJECT}（超速拒发）"}
    with db() as con:
        p = _policy(con)
        if not p:
            return {"结果": "失败", "说明": "限幅钉策略缺失，无法拨口"}
        con.execute("UPDATE policy SET speed_cap=? WHERE id=1", (mode,))
        if mode == SPEED_GEAR_CAP:
            text = "超速封顶：超限点动本笔成功，落账速度帽到轴限速，角按点动方向变化"
        else:
            text = "超速拒发：超限点动整笔拒发，不写运动，角保持裁前"
        log(con, "overspeed_port", f"限幅钉超速处置口拨到 {mode} · {text}")
        return {"结果": "口已拨", "说明": f"超速处置权威档已落库：{text}", "speed_cap": mode}


def list_interlocks():
    with db() as con:
        return rows(con, "SELECT * FROM interlocks ORDER BY id")


def set_interlock(iid: str, closed: bool):
    with db() as con:
        con.execute("UPDATE interlocks SET closed=? WHERE id=?", (1 if closed else 0, iid))
        log(con, "interlock", f"{iid} → {'合' if closed else '开'}")
        return {"结果": "互锁已改", "说明": f"{iid} 现为{'闭合' if closed else '断开'}"}


def get_estop():
    with db() as con:
        return _estop(con)


def engage_estop(reason: str = "手动急停"):
    with db() as con:
        p = _policy(con)
        con.execute("UPDATE estop SET engaged=1, reason=? WHERE id=1", (reason,))
        con.execute("UPDATE axes SET state='estop'")
        cut = 0
        if p and p["estop_clears_queue"]:
            cur = con.execute(
                "UPDATE commands SET status='cut', note='急停切断' WHERE status IN ('queued','running')"
            )
            cut = cur.rowcount
        else:
            con.execute(
                "UPDATE commands SET status='held', note='急停冻结' WHERE status IN ('queued','running')"
            )
        log(con, "estop", f"急停按下 · {reason} · 影响指令 {cut if p and p['estop_clears_queue'] else '冻结在途'}")
        return {"结果": "急停已按下", "说明": reason}


def clear_estop():
    with db() as con:
        e = _estop(con)
        if not e or not e["engaged"]:
            return {"结果": "无需恢复", "说明": "急停柱本来就松开"}
        if not _interlocks_ok(con):
            return {"结果": "拒恢复", "说明": "互锁环未全部闭合，恢复钥打不开"}
        con.execute("UPDATE estop SET engaged=0, reason='' WHERE id=1")
        con.execute("UPDATE axes SET state='idle' WHERE state='estop'")
        log(con, "recover", "急停松开，轴回空闲")
        return {"结果": "已恢复", "说明": "急停柱松开，轴态灯回空闲"}


def run_named_jog(preset_id: str, body: dict | None = None):
    """点动手上的具名动作（如 speed-burst-jia）。参数以服务端预设登记为准，
    也允许请求体覆盖轴/增量/速度，但处置仍只听限幅钉口。"""
    spec = JOG_PRESETS.get(str(preset_id))
    if not spec:
        return {"结果": "失败", "说明": f"未知点动预设：{preset_id}"}
    body = body or {}
    axis_id = str(body.get("axis_id") or spec["axis_id"])
    delta = float(body.get("delta", spec["delta"]))
    speed = _num_or_none(body.get("speed", spec["speed"]))
    return enqueue_jog(axis_id, delta, speed, ref=spec["id"])


def enqueue_jog(axis_id: str, delta: float, speed: float | None = None, ref: str = ""):
    with db() as con:
        ax = one(con, "SELECT * FROM axes WHERE id=?", (axis_id,))
        if not ax:
            return {"结果": "失败", "说明": "轴不存在"}
        e = _estop(con)
        if e and e["engaged"]:
            return {"结果": "拒动", "说明": "急停柱按下，点动手失效"}
        if not _interlocks_ok(con):
            return {"结果": "拒动", "说明": "互锁环未合，禁止点动"}
        p = _policy(con)
        delta = float(delta)
        angle_before = float(ax["pos"])
        target = angle_before + delta

        # 软限命运口（本单不是软限越界；burst 目标在软限内，这里保持既有处置顺序）
        note_parts: list[str] = []
        if ref:
            note_parts.append(f"动作={ref}")
        if p["soft_limit"] == "reject" and (target < ax["soft_min"] or target > ax["soft_max"]):
            log(con, "reject", f"{axis_id} 点动越软限拒发 ref={ref or '-'}")
            return {"结果": "拒发", "说明": f"目标 {target:.1f} 越出软限 [{ax['soft_min']},{ax['soft_max']}]"}
        if p["soft_limit"] == "clamp":
            clamped = min(max(target, ax["soft_min"]), ax["soft_max"])
            if clamped != target:
                note_parts.append(f"软限夹到 {clamped:.1f}")
                target = clamped

        # 速度参数只代表请求值；轴册限速是阈值；cap/reject 唯一来自限幅钉口
        requested = _num_or_none(speed)
        if requested is None:
            requested = float(ax["vel_limit"])  # 不填速度 = 默认轴限，必不超速
        d = _speed_decision(p, requested, ax["vel_limit"])

        # —— 档二：超速拒发。整笔不发：不碰轴角/轴态，指令槽留 rejected 速度迹，事记单列 ——
        if d["over"] and d["disposition"] == SPEED_GEAR_REJECT:
            note = (
                f"超速拒发：请求速度 {d['requested']:g} > {axis_id} 轴限速 {d['limit']:g}；"
                f"按限幅钉拒发档整笔拒发，角保持 {angle_before:.1f}°（Δ0.0）"
            )
            cur = con.execute(
                "INSERT INTO commands(axis_id, kind, target, speed, req_speed, status, disposition, note) "
                "VALUES (?,?,?,?,?, 'rejected','reject',?)",
                (axis_id, "jog", target, d["requested"], d["requested"],
                 " · ".join(note_parts + [note])),
            )
            cid = cur.lastrowid
            log(
                con, "overspeed_reject",
                f"{ref or 'overspeed-jog'} {axis_id} {ax['name']} 超速拒发（口档=reject）"
                f" 请求 {d['requested']:g}>轴限速 {d['limit']:g} 整笔不发"
                f" 角 {angle_before:.1f}→{angle_before:.1f} Δ0.0 指令#{cid} status=rejected",
            )
            return {
                "结果": "拒发",
                "说明": note,
                "disposition": "reject",
                "speed_cap": d["gear"],
                "preset": ref or "",
                "axis_id": axis_id,
                "指令号": cid,
                "角前": round(angle_before, 6),
                "角后": round(angle_before, 6),
                "角差": 0.0,
                "请求速度": d["requested"],
                "轴限速": d["limit"],
                "落账速度": None,
            }

        # —— 档一（含常规不超速）：执行成功。封顶时落账速度=轴限速，绝不按超限原速记账 ——
        booked = d["booked"]
        if d["disposition"] == SPEED_GEAR_CAP:
            note_parts.append(
                f"超速封顶：请求速度 {d['requested']:g} > 轴限速 {d['limit']:g}，"
                f"落账帽到 {booked:g}（≤{d['limit']:g}）"
            )
        note = " · ".join(note_parts)
        cur = con.execute(
            "INSERT INTO commands(axis_id, kind, target, speed, req_speed, status, disposition, note) "
            "VALUES (?,?,?,?,?, 'running',?,?)",
            (axis_id, "jog", target, booked, d["requested"], d["disposition"], note),
        )
        cid = cur.lastrowid
        con.execute("UPDATE axes SET pos=?, state='moving' WHERE id=?", (target, axis_id))
        con.execute("UPDATE commands SET status='done' WHERE id=?", (cid,))
        con.execute("UPDATE axes SET state='idle' WHERE id=?", (axis_id,))
        angle_after = float(target)

        if d["disposition"] == SPEED_GEAR_CAP:
            log(
                con, "overspeed_cap",
                f"{ref or 'overspeed-jog'} {axis_id} {ax['name']} 超速封顶成功（口档=cap）"
                f" 请求 {d['requested']:g}>轴限速 {d['limit']:g} → 落账 {booked:g}"
                f" 角 {angle_before:.1f}→{angle_after:.1f} Δ{angle_after - angle_before:+.1f}"
                f" 指令#{cid} status=done",
            )
            explain = (
                f"{axis_id} {ax['name']} 按超速封顶档执行成功：请求 {d['requested']:g} 超轴限速 {d['limit']:g}，"
                f"落账速度帽到 {booked:g}；角 {angle_before:.1f}→{angle_after:.1f}"
                f"（Δ{angle_after - angle_before:+.1f}，沿点动方向）"
            )
        else:
            log(
                con, "jog",
                f"{ref + ' ' if ref else ''}{axis_id} → {angle_after:.1f} @ {booked:g}"
                f" Δ{angle_after - angle_before:+.1f} 指令#{cid}",
            )
            explain = f"{axis_id} 到 {angle_after:.1f}（速度 {booked:g}）" + (f"（{note}）" if note else "")
        return {
            "结果": "点动完成",
            "说明": explain,
            "disposition": d["disposition"],
            "speed_cap": p["speed_cap"],
            "preset": ref or "",
            "axis_id": axis_id,
            "指令号": cid,
            "角前": round(angle_before, 6),
            "角后": round(angle_after, 6),
            "角差": round(angle_after - angle_before, 6),
            "请求速度": d["requested"],
            "轴限速": d["limit"],
            "落账速度": booked,
        }


def enqueue_goto(axis_id: str, target: float, speed: float | None = None):
    with db() as con:
        ax = one(con, "SELECT * FROM axes WHERE id=?", (axis_id,))
        if not ax:
            return {"结果": "失败", "说明": "轴不存在"}
        e = _estop(con)
        if e and e["engaged"]:
            return {"结果": "拒动", "说明": "急停柱按下"}
        if not _interlocks_ok(con):
            return {"结果": "拒动", "说明": "互锁环未合"}
        p = _policy(con)
        angle_before = float(ax["pos"])
        t = float(target)
        notes: list[str] = []
        if p["soft_limit"] == "reject" and (t < ax["soft_min"] or t > ax["soft_max"]):
            log(con, "reject", f"{axis_id} 到位令越软限拒发")
            return {"结果": "拒发", "说明": "到位目标越软限"}
        if p["soft_limit"] == "clamp":
            clamped = min(max(t, ax["soft_min"]), ax["soft_max"])
            if clamped != t:
                notes.append(f"软限夹到 {clamped:.1f}")
                t = clamped
        requested = _num_or_none(speed)
        if requested is None:
            requested = float(ax["vel_limit"])
        d = _speed_decision(p, requested, ax["vel_limit"])
        if d["over"] and d["disposition"] == SPEED_GEAR_REJECT:
            note = f"超速拒发：到位速度 {d['requested']:g} > {axis_id} 轴限速 {d['limit']:g}，整笔拒发"
            cur = con.execute(
                "INSERT INTO commands(axis_id, kind, target, speed, req_speed, status, disposition, note) "
                "VALUES (?,?,?,?,?, 'rejected','reject',?)",
                (axis_id, "goto", t, d["requested"], d["requested"], " · ".join(notes + [note])),
            )
            log(con, "overspeed_reject",
                f"{axis_id} goto 超速拒发（口档=reject）请求 {d['requested']:g}>限速 {d['limit']:g} 指令#{cur.lastrowid}")
            return {"结果": "拒发", "说明": note, "disposition": "reject", "指令号": cur.lastrowid,
                    "角前": angle_before, "角后": angle_before, "角差": 0.0}
        booked = d["booked"]
        if d["disposition"] == SPEED_GEAR_CAP:
            notes.append(f"超速封顶 请求{d['requested']:g}→帽{booked:g}")
        note = " · ".join(notes)
        cur = con.execute(
            "INSERT INTO commands(axis_id, kind, target, speed, req_speed, status, disposition, note) "
            "VALUES (?,?,?,?,?, 'done',?,?)",
            (axis_id, "goto", t, booked, d["requested"], d["disposition"], note),
        )
        con.execute("UPDATE axes SET pos=?, state='idle' WHERE id=?", (t, axis_id))
        log(con, "goto", f"{axis_id} goto {t:.1f} @ {booked:g}")
        return {"结果": "到位完成", "说明": f"{axis_id} → {t:.1f}", "指令号": cur.lastrowid,
                "disposition": d["disposition"], "请求速度": d["requested"], "落账速度": booked,
                "轴限速": d["limit"]}


def start_half(axis_id: str, target: float):
    with db() as con:
        ax = one(con, "SELECT * FROM axes WHERE id=?", (axis_id,))
        if not ax:
            return {"结果": "失败", "说明": "轴不存在"}
        e = _estop(con)
        if e and e["engaged"]:
            return {"结果": "拒动", "说明": "急停中"}
        if not _interlocks_ok(con):
            return {"结果": "拒动", "说明": "互锁未合"}
        mid = (ax["pos"] + target) / 2.0
        cur = con.execute(
            "INSERT INTO commands(axis_id, kind, target, speed, status, note) VALUES (?,?,?,?, 'running', '半截在途')",
            (axis_id, "half", target, ax["vel_limit"]),
        )
        cid = cur.lastrowid
        con.execute("UPDATE axes SET pos=?, state='moving' WHERE id=?", (mid, axis_id))
        con.execute(
            "INSERT INTO half_cut(command_id, phase, note) VALUES (?,?,?)",
            (cid, "mid", f"已到中点 {mid:.1f}，待确认收口或回退"),
        )
        log(con, "half", f"{axis_id} 半截令 #{cid} 停在中点")
        return {"结果": "半截挂起", "说明": f"指令 {cid} 在中点 {mid:.1f}", "指令号": cid, "中点": mid}


def finish_half(commit: bool):
    with db() as con:
        h = one(con, "SELECT * FROM half_cut ORDER BY id DESC LIMIT 1")
        if not h or h["phase"] != "mid":
            return {"结果": "无半截", "说明": "没有待收口的半截令"}
        cmd = one(con, "SELECT * FROM commands WHERE id=?", (h["command_id"],))
        if not cmd:
            return {"结果": "失败", "说明": "指令丢失"}
        ax = one(con, "SELECT * FROM axes WHERE id=?", (cmd["axis_id"],))
        if commit:
            con.execute("UPDATE axes SET pos=?, state='idle' WHERE id=?", (cmd["target"], cmd["axis_id"]))
            con.execute("UPDATE commands SET status='done', note='半截收口到位' WHERE id=?", (cmd["id"],))
            con.execute("UPDATE half_cut SET phase='committed' WHERE id=?", (h["id"],))
            log(con, "half", f"半截 #{cmd['id']} 收口到 {cmd['target']}")
            return {"结果": "半截收口", "说明": f"{cmd['axis_id']} 到 {cmd['target']}"}
        # rollback to pre-mid roughly: stay at mid recorded as abort
        con.execute("UPDATE axes SET state='idle' WHERE id=?", (cmd["axis_id"],))
        con.execute("UPDATE commands SET status='aborted', note='半截回退' WHERE id=?", (cmd["id"],))
        con.execute("UPDATE half_cut SET phase='aborted' WHERE id=?", (h["id"],))
        log(con, "half", f"半截 #{cmd['id']} 回退，轴停在 {ax['pos'] if ax else '?'}")
        return {"结果": "半截回退", "说明": f"指令 {cmd['id']} 已中止，轴保持当前角"}


def add_segment(name: str, axis_id: str, waypoints: str):
    with db() as con:
        con.execute(
            "INSERT INTO segments(name, axis_id, waypoints, status) VALUES (?,?,?, 'draft')",
            (name, axis_id, waypoints),
        )
        log(con, "segment", f"轨迹段 {name} 草稿")
        return {"结果": "已登记", "说明": f"轨迹段 {name}"}


def run_segment(sid: int):
    with db() as con:
        seg = one(con, "SELECT * FROM segments WHERE id=?", (sid,))
        if not seg:
            return {"结果": "失败", "说明": "无此轨迹段"}
        e = _estop(con)
        if e and e["engaged"]:
            return {"结果": "拒跑", "说明": "急停中"}
        if not _interlocks_ok(con):
            return {"结果": "拒跑", "说明": "互锁未合"}
        pts = [float(x.strip()) for x in seg["waypoints"].split(",") if x.strip()]
        if not pts:
            return {"结果": "失败", "说明": "路点空"}
        ax = one(con, "SELECT * FROM axes WHERE id=?", (seg["axis_id"],))
        p = _policy(con)
        last = pts[-1]
        if p["soft_limit"] == "reject" and ax and (last < ax["soft_min"] or last > ax["soft_max"]):
            con.execute("UPDATE segments SET status='rejected' WHERE id=?", (sid,))
            return {"结果": "拒跑", "说明": "末点越软限"}
        if p["soft_limit"] == "clamp" and ax:
            last = min(max(last, ax["soft_min"]), ax["soft_max"])
        con.execute("UPDATE axes SET pos=?, state='idle' WHERE id=?", (last, seg["axis_id"]))
        con.execute("UPDATE segments SET status='done' WHERE id=?", (sid,))
        con.execute(
            "INSERT INTO commands(axis_id, kind, target, speed, status, note) VALUES (?,?,?,?, 'done', ?)",
            (seg["axis_id"], "segment", last, ax["vel_limit"] if ax else 0, seg["name"]),
        )
        log(con, "segment", f"轨迹段 {seg['name']} 跑完 → {last}")
        return {"结果": "轨迹完成", "说明": f"{seg['name']} 末点 {last}"}


def list_events():
    with db() as con:
        return rows(con, "SELECT * FROM events ORDER BY id DESC LIMIT 100")


def list_half():
    with db() as con:
        return rows(con, "SELECT * FROM half_cut ORDER BY id DESC LIMIT 20")


def verify():
    with db() as con:
        axes = rows(con, "SELECT * FROM axes")
        open_cmds = rows(con, "SELECT * FROM commands WHERE status IN ('queued','running','held')")
        all_cmds = rows(con, "SELECT * FROM commands")
        e = _estop(con)
        bad = []
        for ax in axes:
            if e and e["engaged"] and ax["state"] != "estop":
                bad.append(f"{ax['id']} 急停中却非 estop 态")
            if (not e or not e["engaged"]) and ax["state"] == "estop":
                bad.append(f"{ax['id']} 急停已松仍为 estop")
        for c in open_cmds:
            if e and e["engaged"] and c["status"] == "running":
                bad.append(f"指令 {c['id']} 急停下仍 running")
        # 超速账合缝：成功/在途指令的落账速度不得超过轴册限速（封顶必须真帽住）；
        # rejected 行是拒发迹，不参与运动账。
        limits = {a["id"]: float(a["vel_limit"]) for a in axes}
        cap_n = rej_n = 0
        for c in all_cmds:
            disp = c["disposition"] or ""
            if disp == "cap":
                cap_n += 1
            if disp == "reject" or c["status"] == "rejected":
                rej_n += 1
            lim = limits.get(c["axis_id"])
            if lim is None:
                continue
            if c["status"] in ("done", "running", "queued") and c["speed"] is not None:
                if float(c["speed"]) > lim + 1e-9:
                    bad.append(
                        f"指令 {c['id']}（{c['axis_id']}）以超限速原速 {c['speed']}>"
                        f"{lim:g} 记账为 {c['status']}，超速账不平"
                    )
            if disp == "cap" and c["status"] == "done" and c["speed"] is not None and float(c["speed"]) > lim + 1e-9:
                bad.append(f"封顶指令 {c['id']} 落账速度 {c['speed']} 仍超 {lim:g}")
        ok = len(bad) == 0
        ledger = f"超速账 封顶成功 {cap_n} 笔 / 拒发 {rej_n} 笔"
        return {
            "结果": "合缝" if ok else "撕裂",
            "说明": ("指令册与轴态一致；" + ledger) if ok else "；".join(bad),
            "对齐": ok,
            "轴数": len(axes),
            "未完指令": len(open_cmds),
            "急停": bool(e and e["engaged"]),
            "超速封顶笔数": cap_n,
            "超速拒发笔数": rej_n,
        }
