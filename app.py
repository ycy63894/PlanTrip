import streamlit as st
import pandas as pd
import json
from datetime import date, timedelta
from urllib.parse import quote

st.set_page_config(page_title="旅行行程記錄", page_icon="🧳", layout="wide")

MODES = ["🚇 公共交通", "🚗 駕駛私家車", "🚶 步行"]

# ---------- 初始化 ----------
if "trip" not in st.session_state:
    st.session_state.trip = {"name": "", "destination": "", "start": date.today().isoformat(),
                             "days": 3, "budget": 0.0, "notes": ""}
if "spots" not in st.session_state:
    # {id, day, name, intro, address, phone, remark, mode, minutes}
    # mode/minutes = 由「上一個景點」去到這個景點的交通
    st.session_state.spots = []
if "hotels" not in st.session_state:
    st.session_state.hotels = []
if "next_id" not in st.session_state:
    st.session_state.next_id = 1

trip = st.session_state.trip
start_date = date.fromisoformat(trip["start"])
spots = st.session_state.spots

def day_date(n):
    return start_date + timedelta(days=n - 1)

def hotel_for_day(n):
    return [h for h in st.session_state.hotels if h["check_in_day"] <= n < h["check_in_day"] + h["nights"]]

def spots_of_day(n):
    return [s for s in spots if s["day"] == n]

def map_link(addr):
    return f"https://www.google.com/maps/search/?api=1&query={quote(addr)}"

def move(spot, direction):
    ds = spots_of_day(spot["day"])
    idx = ds.index(spot)
    j = idx + direction
    if 0 <= j < len(ds):
        a, b = spots.index(ds[idx]), spots.index(ds[j])
        spots[a], spots[b] = spots[b], spots[a]

def travel_text(s):
    return f"{s['mode']} 約 {s['minutes']} 分鐘"

# ---------- 側邊欄 ----------
st.sidebar.title("🧳 旅行行程")
page = st.sidebar.radio("頁面", ["① 基本資料", "② 每日景點", "③ 酒店", "④ 完整行程"])
st.sidebar.divider()
data = {"trip": trip, "spots": spots, "hotels": st.session_state.hotels}
st.sidebar.download_button("💾 下載行程 (JSON)", json.dumps(data, ensure_ascii=False, indent=2),
                           file_name="trip.json", mime="application/json")
up = st.sidebar.file_uploader("📂 載入行程 JSON", type="json")
if up is not None and st.sidebar.button("載入"):
    d = json.load(up)
    st.session_state.trip = d["trip"]
    st.session_state.spots = d["spots"]
    st.session_state.hotels = d["hotels"]
    st.session_state.next_id = max([s.get("id", 0) for s in d["spots"]] + [0]) + 1
    st.rerun()

# ---------- ① 基本資料 ----------
if page == "① 基本資料":
    st.header("基本旅行資料")
    trip["name"] = st.text_input("旅程名稱", trip["name"])
    trip["destination"] = st.text_input("目的地", trip["destination"])
    c1, c2 = st.columns(2)
    trip["start"] = c1.date_input("出發日期", start_date).isoformat()
    trip["days"] = c2.number_input("旅行天數", 1, 60, int(trip["days"]))
    trip["budget"] = st.number_input("預算 (HKD)", 0.0, step=500.0, value=float(trip["budget"]))
    trip["notes"] = st.text_area("備註", trip["notes"])
    end = date.fromisoformat(trip["start"]) + timedelta(days=int(trip["days"]) - 1)
    st.info(f"行程:{trip['start']} 至 {end}(共 {trip['days']} 天)")

# ---------- ② 每日景點 ----------
elif page == "② 每日景點":
    st.header("每日景點")
    days = int(trip["days"])
    day = st.selectbox("選擇日子", range(1, days + 1),
                       format_func=lambda n: f"第 {n} 天 · {day_date(n)} ({day_date(n):%a})")

    with st.expander("➕ 新增景點", expanded=not spots_of_day(day)):
        with st.form("add_spot", clear_on_submit=True):
            name = st.text_input("景點名稱 *")
            intro = st.text_area("景點簡介", height=80)
            address = st.text_input("詳細地址 *")
            phone = st.text_input("電話號碼 *")
            remark = st.text_input("Remark(自訂備註)")
            st.caption("由上一個景點前往此景點的交通(第一個景點可忽略)")
            c1, c2 = st.columns(2)
            mode = c1.selectbox("交通方式", MODES)
            minutes = c2.number_input("所需時間(分鐘)", 0, 600, 15, step=5)
            if st.form_submit_button("新增景點"):
                if not (name.strip() and address.strip() and phone.strip()):
                    st.error("景點名稱、詳細地址和電話號碼都必須填寫")
                else:
                    spots.append({"id": st.session_state.next_id, "day": day, "name": name.strip(),
                                  "intro": intro, "address": address.strip(), "phone": phone.strip(),
                                  "remark": remark, "mode": mode, "minutes": int(minutes)})
                    st.session_state.next_id += 1
                    st.rerun()

    st.subheader(f"第 {day} 天行程")
    ds = spots_of_day(day)
    if not ds:
        st.caption("暫時沒有景點")
    for i, s in enumerate(ds):
        sid = s["id"]
        if i > 0:
            st.markdown(f"<div style='text-align:center;color:#888'>⬇ {travel_text(s)} ⬇</div>",
                        unsafe_allow_html=True)
        with st.container(border=True):
            st.markdown(f"### {i+1}. {s['name']}")
            if s["intro"]:
                st.write(s["intro"])
            st.write(f"📍 {s['address']}  ([導航]({map_link(s['address'])}))")
            st.write(f"📞 {s['phone']}")
            s["remark"] = st.text_input("📝 Remark", s["remark"], key=f"rm{sid}")
            if i > 0:
                c1, c2 = st.columns(2)
                s["mode"] = c1.selectbox("由上一站的交通", MODES, index=MODES.index(s["mode"]), key=f"md{sid}")
                s["minutes"] = c2.number_input("分鐘", 0, 600, int(s["minutes"]), step=5, key=f"mn{sid}")
            with st.expander("編輯資料"):
                s["name"] = st.text_input("名稱", s["name"], key=f"n{sid}")
                s["intro"] = st.text_area("簡介", s["intro"], key=f"i{sid}")
                s["address"] = st.text_input("地址", s["address"], key=f"a{sid}")
                s["phone"] = st.text_input("電話", s["phone"], key=f"p{sid}")
            b1, b2, b3, _ = st.columns([1, 1, 1, 6])
            if b1.button("⬆", key=f"up{sid}"):
                move(s, -1); st.rerun()
            if b2.button("⬇", key=f"dn{sid}"):
                move(s, 1); st.rerun()
            if b3.button("🗑", key=f"del{sid}"):
                spots.remove(s); st.rerun()

# ---------- ③ 酒店 ----------
elif page == "③ 酒店":
    st.header("酒店住宿")
    days = int(trip["days"])
    with st.form("add_hotel", clear_on_submit=True):
        name = st.text_input("酒店名稱")
        addr = st.text_input("地址")
        c1, c2, c3 = st.columns(3)
        ci = c1.selectbox("入住日(第幾天)", range(1, days + 1),
                          format_func=lambda n: f"第 {n} 天 · {day_date(n)}")
        nights = c2.number_input("住幾晚", 1, 30, 1)
        price = c3.number_input("總價 (HKD)", 0.0, step=100.0)
        note = st.text_input("備註(訂單編號等)")
        if st.form_submit_button("➕ 新增酒店") and name:
            st.session_state.hotels.append({"name": name, "address": addr, "check_in_day": ci,
                                            "nights": int(nights), "price": price, "note": note})
            st.rerun()
    for i, h in enumerate(st.session_state.hotels):
        out = h["check_in_day"] + h["nights"]
        c1, c2 = st.columns([8, 1])
        c1.write(f"🏨 **{h['name']}** — {day_date(h['check_in_day'])} 入住,"
                 f"{day_date(out)} 退房({h['nights']} 晚)· HKD {h['price']:,.0f}  \n{h['address']} {h['note']}")
        if c2.button("🗑", key=f"dh{i}"):
            st.session_state.hotels.pop(i); st.rerun()

# ---------- ④ 完整行程 ----------
else:
    st.header(f"🗺 {trip['name'] or '我的旅程'} · {trip['destination']}")
    total_hotel = sum(h["price"] for h in st.session_state.hotels)
    c1, c2, c3 = st.columns(3)
    c1.metric("天數", trip["days"])
    c2.metric("酒店總額", f"HKD {total_hotel:,.0f}")
    c3.metric("預算餘額", f"HKD {trip['budget'] - total_hotel:,.0f}")

    rows = []
    for n in range(1, int(trip["days"]) + 1):
        d = day_date(n)
        st.subheader(f"第 {n} 天 · {d} ({d:%a})")
        for h in hotel_for_day(n):
            st.write(f"🏨 {'入住' if h['check_in_day'] == n else '續住'}:{h['name']}")
            rows.append([n, d, "酒店", h["name"], h["address"], "", "", "", ""])
        for i, s in enumerate(spots_of_day(n)):
            if i > 0:
                st.caption(f"⬇ {travel_text(s)}")
            with st.container(border=True):
                st.markdown(f"**{i+1}. {s['name']}**")
                if s["intro"]:
                    st.write(s["intro"])
                st.write(f"📍 {s['address']} ([導航]({map_link(s['address'])}))  \n📞 {s['phone']}")
                if s["remark"]:
                    st.write(f"📝 {s['remark']}")
            rows.append([n, d, "景點", s["name"], s["address"], s["phone"], s["remark"],
                         s["mode"] if i > 0 else "", s["minutes"] if i > 0 else ""])
    if rows:
        df = pd.DataFrame(rows, columns=["天", "日期", "類型", "名稱", "地址", "電話", "Remark", "交通方式", "交通分鐘"])
        st.download_button("⬇️ 匯出 CSV", df.to_csv(index=False).encode("utf-8-sig"), file_name="itinerary.csv")