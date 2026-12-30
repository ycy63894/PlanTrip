import streamlit as st
import pandas as pd
import json, os, requests
from datetime import date, timedelta, datetime
from urllib.parse import quote

st.set_page_config(page_title="旅行行程記錄", page_icon="🧳", layout="wide")
MODES = ["🚇 公共交通", "🚗 駕駛私家車", "🚶 步行"]
LOCAL_FILE = "trips.json"

# ---------- 儲存層 ----------
def use_sheets():
    try:
        return "gsheets" in st.secrets["connections"]
    except Exception:
        return False

def store_read():
    cols = ["name", "data", "updated"]
    if use_sheets():
        from streamlit_gsheets import GSheetsConnection
        conn = st.connection("gsheets", type=GSheetsConnection)
        df = conn.read(worksheet="trips", ttl=0)
        df = df.dropna(how="all")
        for c in cols:
            if c not in df.columns:
                df[c] = ""
        return df[cols]
    if os.path.exists(LOCAL_FILE):
        return pd.DataFrame(json.load(open(LOCAL_FILE, encoding="utf-8")), columns=cols)
    return pd.DataFrame(columns=cols)

def store_write(df):
    if use_sheets():
        from streamlit_gsheets import GSheetsConnection
        st.connection("gsheets", type=GSheetsConnection).update(worksheet="trips", data=df)
    else:
        json.dump(df.to_dict("records"), open(LOCAL_FILE, "w", encoding="utf-8"), ensure_ascii=False)

def save_trip(name):
    payload = json.dumps({"trip": st.session_state.trip, "spots": st.session_state.spots,
                          "hotels": st.session_state.hotels}, ensure_ascii=False)
    df = store_read()
    df = df[df["name"] != name]
    row = pd.DataFrame([{"name": name, "data": payload,
                         "updated": datetime.now().strftime("%Y-%m-%d %H:%M")}])
    store_write(pd.concat([df, row], ignore_index=True))

def load_trip(name):
    df = store_read()
    d = json.loads(df[df["name"] == name].iloc[0]["data"])
    st.session_state.trip = d["trip"]
    st.session_state.spots = d["spots"]
    st.session_state.hotels = d["hotels"]
    st.session_state.next_id = max([s.get("id", 0) for s in d["spots"]] + [0]) + 1

def delete_trip(name):
    df = store_read()
    store_write(df[df["name"] != name])

# ---------- Google Places ----------
API_KEY = st.secrets.get("GOOGLE_MAPS_API_KEY", "") if hasattr(st, "secrets") else ""
try:
    API_KEY = st.secrets["GOOGLE_MAPS_API_KEY"]
except Exception:
    API_KEY = ""

def search_places(q):
    r = requests.post(
        "https://places.googleapis.com/v1/places:searchText",
        headers={"X-Goog-Api-Key": API_KEY, "Content-Type": "application/json",
                 "X-Goog-FieldMask": "places.id,places.displayName,places.formattedAddress,"
                                     "places.nationalPhoneNumber,places.editorialSummary,places.googleMapsUri"},
        json={"textQuery": q, "languageCode": "zh-HK", "pageSize": 6}, timeout=10)
    r.raise_for_status()
    out = []
    for p in r.json().get("places", []):
        out.append({"name": p.get("displayName", {}).get("text", ""),
                    "address": p.get("formattedAddress", ""),
                    "phone": p.get("nationalPhoneNumber", ""),
                    "intro": p.get("editorialSummary", {}).get("text", ""),
                    "uri": p.get("googleMapsUri", "")})
    return out

def apply_place(p):
    st.session_state.ns_name = p["name"]
    st.session_state.ns_addr = p["address"]
    st.session_state.ns_phone = p["phone"]
    st.session_state.ns_intro = p["intro"]
    st.session_state.ns_uri = p["uri"]

# ---------- 初始化 ----------
ss = st.session_state
if "trip" not in ss:
    ss.trip = {"name": "", "destination": "", "start": date.today().isoformat(),
               "days": 3, "budget": 0.0, "notes": ""}
for k, v in {"spots": [], "hotels": [], "next_id": 1, "results": [], "ns_uri": ""}.items():
    if k not in ss:
        ss[k] = v

trip, spots = ss.trip, ss.spots
start_date = date.fromisoformat(trip["start"])

def day_date(n): return start_date + timedelta(days=n - 1)
def hotel_for_day(n): return [h for h in ss.hotels if h["check_in_day"] <= n < h["check_in_day"] + h["nights"]]
def spots_of_day(n): return [s for s in spots if s["day"] == n]
def map_link(s):
    return s.get("uri") or f"https://www.google.com/maps/search/?api=1&query={quote(s['address'])}"
def travel_text(s): return f"{s['mode']} 約 {s['minutes']} 分鐘"

def move(spot, direction):
    ds = spots_of_day(spot["day"])
    idx = ds.index(spot); j = idx + direction
    if 0 <= j < len(ds):
        a, b = spots.index(ds[idx]), spots.index(ds[j])
        spots[a], spots[b] = spots[b], spots[a]

# ---------- 側邊欄 ----------
st.sidebar.title("🧳 旅行行程")
page = st.sidebar.radio("頁面", ["① 基本資料", "② 每日景點", "③ 酒店", "④ 完整行程"])
st.sidebar.divider()
st.sidebar.subheader("💾 儲存 / 載入")
if not use_sheets():
    st.sidebar.warning("未設定 Google Sheets,目前只存本機檔案(Cloud 重啟後會消失)")
try:
    saved = store_read()
except Exception as e:
    saved = pd.DataFrame(columns=["name", "data", "updated"])
    st.sidebar.error(f"讀取失敗:{e}")

if st.sidebar.button("💾 儲存目前行程", type="primary", use_container_width=True):
    if not trip["name"].strip():
        st.sidebar.error("請先在「基本資料」填寫旅程名稱")
    else:
        try:
            save_trip(trip["name"].strip())
            st.sidebar.success("已儲存")
        except Exception as e:
            st.sidebar.error(f"儲存失敗:{e}")

if len(saved):
    labels = {r["name"]: f"{r['name']}({r['updated']})" for _, r in saved.iterrows()}
    pick = st.sidebar.selectbox("已儲存行程", list(labels), format_func=labels.get)
    c1, c2 = st.sidebar.columns(2)
    if c1.button("📂 載入"):
        load_trip(pick); st.rerun()
    if c2.button("🗑 刪除"):
        delete_trip(pick); st.rerun()

st.sidebar.download_button("⬇️ 備份 JSON", json.dumps(
    {"trip": trip, "spots": spots, "hotels": ss.hotels}, ensure_ascii=False, indent=2),
    file_name="trip.json", mime="application/json")

# ---------- ① 基本資料 ----------
if page == "① 基本資料":
    st.header("基本旅行資料")
    trip["name"] = st.text_input("旅程名稱(儲存時用作識別)", trip["name"])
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
        st.markdown("**🔎 用 Google 地圖搜尋**")
        if not API_KEY:
            st.caption("未設定 GOOGLE_MAPS_API_KEY,請手動輸入")
        else:
            sc1, sc2 = st.columns([4, 1])
            q = sc1.text_input("輸入關鍵字(例如:太平山)", key="search_q")
            use_dest = sc2.checkbox("加目的地", value=True)
            if sc2.button("搜尋") and q.strip():
                try:
                    ss.results = search_places(f"{q} {trip['destination']}" if use_dest else q)
                    if not ss.results:
                        st.warning("找不到結果")
                except Exception as e:
                    st.error(f"搜尋失敗:{e}")
            if ss.results:
                idx = st.radio("選擇正確的地點", range(len(ss.results)),
                               format_func=lambda i: f"{ss.results[i]['name']} — {ss.results[i]['address']}")
                st.button("✅ 套用到下方表格", on_click=apply_place, args=(ss.results[idx],))

        with st.form("add_spot", clear_on_submit=True):
            name = st.text_input("景點名稱 *", key="ns_name")
            intro = st.text_area("景點簡介", height=80, key="ns_intro")
            address = st.text_input("詳細地址 *", key="ns_addr")
            phone = st.text_input("電話號碼 *", key="ns_phone")
            remark = st.text_input("Remark(自訂備註)", key="ns_remark")
            st.caption("由上一個景點前往此景點的交通(第一個景點可忽略)")
            c1, c2 = st.columns(2)
            mode = c1.selectbox("交通方式", MODES)
            minutes = c2.number_input("所需時間(分鐘)", 0, 600, 15, step=5)
            if st.form_submit_button("新增景點"):
                if not (name.strip() and address.strip() and phone.strip()):
                    st.error("景點名稱、詳細地址和電話號碼都必須填寫")
                else:
                    spots.append({"id": ss.next_id, "day": day, "name": name.strip(), "intro": intro,
                                  "address": address.strip(), "phone": phone.strip(), "remark": remark,
                                  "mode": mode, "minutes": int(minutes), "uri": ss.get("ns_uri", "")})
                    ss.next_id += 1
                    ss.ns_uri = ""
                    ss.results = []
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
            st.write(f"📍 {s['address']}  ([Google 地圖]({map_link(s)}))")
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
    st.caption("記得按左側「儲存目前行程」,修改才會保存。")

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
            ss.hotels.append({"name": name, "address": addr, "check_in_day": ci,
                              "nights": int(nights), "price": price, "note": note})
            st.rerun()
    for i, h in enumerate(ss.hotels):
        out = h["check_in_day"] + h["nights"]
        c1, c2 = st.columns([8, 1])
        c1.write(f"🏨 **{h['name']}** — {day_date(h['check_in_day'])} 入住,"
                 f"{day_date(out)} 退房({h['nights']} 晚)· HKD {h['price']:,.0f}  \n{h['address']} {h['note']}")
        if c2.button("🗑", key=f"dh{i}"):
            ss.hotels.pop(i); st.rerun()

# ---------- ④ 完整行程 ----------
else:
    st.header(f"🗺 {trip['name'] or '我的旅程'} · {trip['destination']}")
    total_hotel = sum(h["price"] for h in ss.hotels)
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
                st.write(f"📍 {s['address']} ([Google 地圖]({map_link(s)}))  \n📞 {s['phone']}")
                if s["remark"]:
                    st.write(f"📝 {s['remark']}")
            rows.append([n, d, "景點", s["name"], s["address"], s["phone"], s["remark"],
                         s["mode"] if i > 0 else "", s["minutes"] if i > 0 else ""])
    if rows:
        df = pd.DataFrame(rows, columns=["天", "日期", "類型", "名稱", "地址", "電話", "Remark", "交通方式", "交通分鐘"])
        st.download_button("⬇️ 匯出 CSV", df.to_csv(index=False).encode("utf-8-sig"), file_name="itinerary.csv")
