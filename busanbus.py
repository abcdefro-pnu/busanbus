from typing import Any
from urllib.parse import quote
import xml.etree.ElementTree as ET
import base64
import io
import json
import math
from PIL import Image, ImageDraw
import pandas as pd
import pydeck as pdk
import requests
import streamlit as st
from streamlit_geolocation import streamlit_geolocation

st.set_page_config(page_title="부산 버스정보시스템 (Busan BIMS v2.0)", layout="wide")

DEFAULT_BASE_URL = "https://apis.data.go.kr/6260000/BusanBIMS"

# 버스 아이콘 색상 (일반: 빨강 / 저상: 초록)
RED_RGBA = (239, 68, 68, 245)
GREEN_RGBA = (34, 197, 94, 245)

# ---------------------------------------------------------------------------
# 1. 폴백/테스트용 샘플 데이터 (활용가이드 v2.0 필드 구조 기준)
# ---------------------------------------------------------------------------
SAMPLE_STOPS = [
    {"bstopid": "505780000", "bstopnm": "부산시청", "arsno": "13708", "gpsx": 129.07691415917, "gpsy": 35.179937855685, "stoptype": "일반"},
    {"bstopid": "175090301", "bstopnm": "부곡4동주민센터(온천장역)", "arsno": "11106", "gpsx": 129.0886784, "gpsy": 35.2207808, "stoptype": "일반"},
    {"bstopid": "192120101", "bstopnm": "서면역", "arsno": "05501", "gpsx": 129.0591, "gpsy": 35.1578, "stoptype": "일반"},
]

SAMPLE_ROUTES = [
    {
        "lineid": "5200179000",
        "buslinenum": "179",
        "bustype": "일반버스",
        "startpoint": "회동동",
        "endpoint": "국제백양",
        "firsttime": "04:55",
        "endtime": "23:05",
        "headway": "5-6",
    },
    {
        "lineid": "5201010000",
        "buslinenum": "1010",
        "bustype": "급행버스",
        "startpoint": "기장군",
        "endpoint": "서면",
        "firsttime": "05:00",
        "endtime": "22:50",
        "headway": "10-15",
    },
]

SAMPLE_ARRIVALS_BY_STOP: dict[str, list[dict[str, Any]]] = {
    "505780000": [
        {
            "lineid": "5201010000",
            "lineno": "1010",
            "bustype": "급행버스",
            "nodenm": "부산시청",
            "bstopidx": "53",
            "carno1": "5217",
            "min1": "5",
            "station1": "2",
            "lowplate1": "0",
            "seat1": "-1",
            "carno2": "5201",
            "min2": "운행대기",
            "station2": "5",
            "lowplate2": "0",
            "seat2": "-1",
        },
        {
            "lineid": "5200179000",
            "lineno": "179",
            "bustype": "일반버스",
            "nodenm": "부산시청",
            "bstopidx": "28",
            "carno1": "2938",
            "min1": "3",
            "station1": "1",
            "lowplate1": "1",
            "seat1": "-1",
            "carno2": "2775",
            "min2": "8",
            "station2": "4",
            "lowplate2": "0",
            "seat2": "-1",
        },
    ],
    "175090301": [
        {
            "lineid": "5200179000",
            "lineno": "179",
            "bustype": "일반버스",
            "nodenm": "부곡4동주민센터(온천장역)",
            "bstopidx": "14",
            "carno1": "2758",
            "min1": "2",
            "station1": "1",
            "lowplate1": "1",
            "seat1": "-1",
            "carno2": "2810",
            "min2": "7",
            "station2": "3",
            "lowplate2": "0",
            "seat2": "-1",
        }
    ],
    "192120101": [
        {
            "lineid": "5201010000",
            "lineno": "1010",
            "bustype": "급행버스",
            "nodenm": "서면역",
            "bstopidx": "31",
            "carno1": "5217",
            "min1": "6",
            "station1": "3",
            "lowplate1": "0",
            "seat1": "-1",
            "carno2": "",
            "min2": "",
            "station2": "",
            "lowplate2": "",
            "seat2": "",
        }
    ],
}

SAMPLE_LINE_STATIONS_AND_BUSES: dict[str, list[dict[str, Any]]] = {
    "5200179000": [
        {"bstopidx": 14, "bstopnm": "부곡4동주민센터(온천장역)", "arsno": "11106", "nodeid": "175090301", "nodekn": "3", "rpoint": "0", "lat": 35.2207808, "lon": 129.0886784, "carno": "70자2758", "direction": "1", "gpsym": "174503", "lowplate": "1"},
        {"bstopidx": 28, "bstopnm": "부산시청", "arsno": "13708", "nodeid": "505780000", "nodekn": "3", "rpoint": "0", "lat": 35.179937855685, "lon": 129.07691415917, "carno": "", "direction": "", "gpsym": "", "lowplate": ""},
        {"bstopidx": 35, "bstopnm": "서면역", "arsno": "05501", "nodeid": "192120101", "nodekn": "3", "rpoint": "0", "lat": 35.1578, "lon": 129.0591, "carno": "70자2938", "direction": "1", "gpsym": "174510", "lowplate": "0"},
    ],
    "5201010000": [
        {"bstopidx": 31, "bstopnm": "서면역", "arsno": "05501", "nodeid": "192120101", "nodekn": "3", "rpoint": "0", "lat": 35.1578, "lon": 129.0591, "carno": "", "direction": "", "gpsym": "", "lowplate": ""},
        {"bstopidx": 53, "bstopnm": "부산시청", "arsno": "13708", "nodeid": "505780000", "nodekn": "3", "rpoint": "0", "lat": 35.179937855685, "lon": 129.07691415917, "carno": "74사5217", "direction": "1", "gpsym": "174515", "lowplate": "0"},
    ],
}


# ---------------------------------------------------------------------------
# 2. 세션 상태 및 이동/즐겨찾기/지도 포커스 헬퍼 (버튼의 on_click 콜백으로 사용)
# ---------------------------------------------------------------------------
def init_state() -> None:
    defaults: dict[str, Any] = {
        "page": "홈",
        "selected_stop": SAMPLE_STOPS[0],
        "selected_route": SAMPLE_ROUTES[0],
        # 처음부터 비어 있게 하려면 아래 두 줄을 [] 로 바꾸세요.
        "fav_stops": [SAMPLE_STOPS[0]],
        "fav_routes": [SAMPLE_ROUTES[0]],
        "my_loc": None,
        "focus_me": False,
        "map_nonce": 0,
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


def go_stop(stop: dict[str, Any]) -> None:
    st.session_state.selected_stop = stop
    st.session_state.page = "정류장"


def go_route(route: dict[str, Any]) -> None:
    st.session_state.selected_route = route
    st.session_state.page = "노선"
    st.session_state.focus_me = False


def toggle_fav_stop(stop: dict[str, Any]) -> None:
    sid = str(stop["bstopid"])
    favs: list[dict[str, Any]] = st.session_state.fav_stops
    if any(str(x["bstopid"]) == sid for x in favs):
        st.session_state.fav_stops = [x for x in favs if str(x["bstopid"]) != sid]
    else:
        favs.append(stop)


def toggle_fav_route(route: dict[str, Any]) -> None:
    rid = str(route["lineid"])
    favs: list[dict[str, Any]] = st.session_state.fav_routes
    if any(str(x["lineid"]) == rid for x in favs):
        st.session_state.fav_routes = [x for x in favs if str(x["lineid"]) != rid]
    else:
        favs.append(route)


def request_focus_me() -> None:
    """'내 위치 중심' 버튼: 누를 때마다 지도를 새로 만들어 내 위치로 이동"""
    st.session_state.focus_me = True
    st.session_state.map_nonce += 1


def clear_focus_me() -> None:
    """'노선 중심으로 되돌리기' 버튼"""
    st.session_state.focus_me = False
    st.session_state.map_nonce += 1


# ---------------------------------------------------------------------------
# 3. 인증키(st.secrets["busankey"]) 및 Busan BIMS XML API 호출
# ---------------------------------------------------------------------------
def get_api_key() -> str:
    try:
        인증키 = str(st.secrets["busankey"]).strip()
        return 인증키 if 인증키 and 인증키 != "YOUR_API_KEY" else ""
    except Exception:
        return ""


def call_bims_xml(operation: str, params: dict[str, Any], base_url: str = DEFAULT_BASE_URL) -> list[dict[str, str]]:
    """
    Busan BIMS REST GET XML 호출 및 <item> 파싱.
    st.secrets["busankey"] 값을 serviceKey 파라미터로 전달합니다.
    """
    인증키 = get_api_key()
    if not 인증키:
        raise RuntimeError('st.secrets["busankey"] 인증키가 설정되지 않았습니다.')

    query_items = [f"serviceKey={인증키}"]
    for k, v in params.items():
        if v is not None and str(v).strip() != "":
            query_items.append(f"{k}={quote(str(v).strip())}")

    clean_base = base_url.rstrip("/")
    url = f"{clean_base}/{operation}?{'&'.join(query_items)}"

    resp = requests.get(url, timeout=8)
    resp.raise_for_status()

    root = ET.fromstring(resp.content)
    result_code = (root.findtext(".//resultCode") or "").strip()
    result_msg = (root.findtext(".//resultMsg") or "").strip()

    if result_code and result_code != "00":
        raise RuntimeError(f"OpenAPI 오류 [{result_code}]: {result_msg}")

    rows: list[dict[str, str]] = []
    for item in root.findall(".//item"):
        entry = {child.tag.lower(): (child.text or "").strip() for child in item}
        if entry:
            rows.append(entry)
    return rows


def format_eta_label(min_val: str, station_val: str) -> str:
    m = (min_val or "").strip()
    s = (station_val or "").strip()
    if not m and not s:
        return "정보 없음"
    if m.isdigit():
        return f"{m}분 후 ({s}정류장 전)" if s else f"{m}분 후"
    return f"{m} ({s}정류장 전)" if s else m


def eta_sort_key(min_val: str) -> tuple[int, int]:
    m = (min_val or "").strip()
    if m.isdigit():
        return (0, int(m))
    return (1, 9999)


@st.cache_data(ttl=60, show_spinner=False)
def fetch_stops(query: str, live: bool, base_url: str) -> list[dict[str, Any]]:
    """1) 정류소정보 조회 (busStopList): bstopnm, arsno, pageNo, numOfRows"""
    q = query.strip()
    if live and get_api_key():
        try:
            params: dict[str, Any] = {"pageNo": 1, "numOfRows": 20}
            if q:
                if q.isdigit() and len(q) <= 5:
                    params["arsno"] = q
                else:
                    params["bstopnm"] = q
            raw_rows = call_bims_xml("busStopList", params, base_url)
            parsed = []
            for r in raw_rows:
                lon = pd.to_numeric(r.get("gpsx"), errors="coerce")
                lat = pd.to_numeric(r.get("gpsy"), errors="coerce")
                parsed.append({
                    "bstopid": r.get("bstopid", ""),
                    "bstopnm": r.get("bstopnm", ""),
                    "arsno": r.get("arsno", "-"),
                    "gpsx": float(lon) if pd.notna(lon) else 129.0756,
                    "gpsy": float(lat) if pd.notna(lat) else 35.1796,
                    "stoptype": r.get("stoptype", "일반"),
                })
            if parsed:
                return parsed
        except Exception as exc:
            st.warning(f"정류소정보 조회(busStopList) 오류 — 샘플 표시: {exc}")

    if not q:
        return SAMPLE_STOPS
    return [s for s in SAMPLE_STOPS if q.lower() in s["bstopnm"].lower() or q in str(s["arsno"])]


@st.cache_data(ttl=60, show_spinner=False)
def fetch_routes(query: str, live: bool, base_url: str) -> list[dict[str, Any]]:
    """2) 노선정보 조회 (busInfo): lineno, lineid"""
    q = query.strip()
    if live and get_api_key():
        try:
            params: dict[str, Any] = {}
            if q:
                if q.isdigit() and len(q) >= 8:
                    params["lineid"] = q
                else:
                    params["lineno"] = q
            raw_rows = call_bims_xml("busInfo", params, base_url)
            parsed = []
            for r in raw_rows:
                parsed.append({
                    "lineid": r.get("lineid", ""),
                    "buslinenum": r.get("buslinenum") or r.get("lineno") or q,
                    "bustype": r.get("bustype", "일반버스"),
                    "startpoint": r.get("startpoint", ""),
                    "endpoint": r.get("endpoint", ""),
                    "firsttime": r.get("firsttime", ""),
                    "endtime": r.get("endtime", ""),
                    "headway": r.get("headway", ""),
                })
            if parsed:
                return parsed
        except Exception as exc:
            st.warning(f"노선정보 조회(busInfo) 오류 — 샘플 표시: {exc}")

    if not q:
        return SAMPLE_ROUTES
    return [
        r for r in SAMPLE_ROUTES
        if q.lower() in str(r["buslinenum"]).lower()
        or q.lower() in r["startpoint"].lower()
        or q.lower() in r["endpoint"].lower()
    ]


@st.cache_data(ttl=20, show_spinner=False)
def fetch_stop_arrivals(bstopid: str, arsno: str, mode: str, live: bool, base_url: str) -> list[dict[str, Any]]:
    """4) 정류소 도착정보 조회(stopArrByBstopid) 또는 6) ARS 조회(bitArrByArsno)"""
    if live and get_api_key():
        try:
            if mode == "ARS번호(bitArrByArsno)" and arsno and arsno != "-":
                raw_rows = call_bims_xml("bitArrByArsno", {"arsno": arsno}, base_url)
            else:
                raw_rows = call_bims_xml("stopArrByBstopid", {"bstopid": bstopid}, base_url)
            if raw_rows:
                return raw_rows
        except Exception as exc:
            st.warning(f"정류소 도착정보 조회 오류 — 샘플 표시: {exc}")

    return SAMPLE_ARRIVALS_BY_STOP.get(str(bstopid), [])


@st.cache_data(ttl=20, show_spinner=False)
def fetch_route_stations_and_buses(lineid: str, live: bool, base_url: str) -> list[dict[str, Any]]:
    """3) 노선 정류소 조회: 실제 포털 오퍼레이션명(busInfoByRouteId 등)으로 조회"""
    if live and get_api_key() and lineid:
        candidate_ops = ["busInfoByRouteId", "busInfoByRouteld"]
        raw_rows: list[dict[str, str]] = []
        last_exc: Exception | None = None

        for op in candidate_ops:
            try:
                raw_rows = call_bims_xml(op, {"lineid": lineid}, base_url)
                last_exc = None
                break
            except Exception as exc:
                last_exc = exc

        if last_exc is not None:
            st.warning(f"노선 정류소/버스 위치 조회 오류 — 샘플 표시: {last_exc}")
        elif raw_rows:
            parsed = []
            for r in raw_rows:
                lat = pd.to_numeric(r.get("lat"), errors="coerce")
                lon = pd.to_numeric(r.get("lin") or r.get("lon") or r.get("gpsx"), errors="coerce")
                seq = pd.to_numeric(r.get("bstopidx"), errors="coerce")
                parsed.append({
                    "bstopidx": int(seq) if pd.notna(seq) else 0,
                    "bstopnm": r.get("bstopnm", ""),
                    "arsno": r.get("arsno", ""),
                    "nodeid": r.get("nodeid", ""),
                    "nodekn": r.get("nodekn", ""),
                    "rpoint": r.get("rpoint", "0"),
                    "lat": float(lat) if pd.notna(lat) else None,
                    "lon": float(lon) if pd.notna(lon) else None,
                    "carno": r.get("carno", ""),
                    "direction": r.get("direction", ""),
                    "gpsym": r.get("gpsym", ""),
                    "lowplate": r.get("lowplate", ""),
                })
            if parsed:
                return parsed

    return SAMPLE_LINE_STATIONS_AND_BUSES.get(str(lineid), [])


# ---------------------------------------------------------------------------
# 4. 공통 UI 헬퍼 (CSS, 즐겨찾기 빈 화면, URL 복사 버튼, 지도 아이콘, 범례)
# ---------------------------------------------------------------------------
def inject_css() -> None:
    """즐겨찾기 삭제(휴지통) 버튼을 빨간 테두리로 표시"""
    st.markdown(
        """
        <style>
        [class*="st-key-del_"] button {
            border: 1.5px solid #ef4444 !important;
            color: #ef4444 !important;
        }
        [class*="st-key-del_"] button:hover {
            background: rgba(239, 68, 68, 0.12) !important;
            border-color: #ef4444 !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_empty_favorite(title: str) -> None:
    st.markdown(
        f"""
        <div style="padding:18px 0; text-align:center;">
            <div style="color:#9ca3af; font-size:1rem;">{title}</div>
            <div style="color:#9ca3af; font-size:0.8rem; margin-top:4px;">
                즐겨찾기를 추가하여 더 편리하게 이용해보세요!
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_copy_button(text: str) -> None:
    """브라우저에서 직접 클립보드에 복사하는 버튼 (서버 쪽 코드로는 클립보드 접근 불가)"""
    html = """
    <style>
      body { margin: 0; font-family: "Source Sans", "Source Sans Pro", sans-serif; }
      button {
        width: 100%; height: 38px; border-radius: 8px; cursor: pointer;
        border: 1px solid rgba(128,128,128,0.5); background: #31333F; color: #fff; font-size: 14px;
      }
      button:hover { border-color: #ff4b4b; color: #ff4b4b; }
      #msg { margin-top: 6px; font-size: 12px; min-height: 16px; }
    </style>
    <button id="copy-btn">URL 복사하기</button>
    <div id="msg"></div>
    <script>
      const url = __URL__;
      const msg = document.getElementById("msg");
      function done() {
        msg.style.color = "#21c354";
        msg.textContent = "URL이 클립보드에 복사되었습니다.";
      }
      function fallbackCopy() {
        const ta = document.createElement("textarea");
        ta.value = url;
        ta.style.position = "fixed";
        ta.style.opacity = "0";
        document.body.appendChild(ta);
        ta.select();
        try {
          document.execCommand("copy");
          done();
        } catch (err) {
          msg.style.color = "#ef4444";
          msg.textContent = "복사에 실패했습니다. 주소를 직접 선택해 복사해 주세요.";
        }
        document.body.removeChild(ta);
      }
      document.getElementById("copy-btn").addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(url);
          done();
        } catch (e) {
          fallbackCopy();
        }
      });
    </script>
    """.replace("__URL__", json.dumps(text))
    try:
        import streamlit.components.v1 as components

        components.html(html, height=80)
    except Exception:
        # 컴포넌트를 쓸 수 없으면 코드 블록(우측 상단 복사 아이콘)으로 대체
        st.code(text, language=None)


def _compute_bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """두 좌표 (lat1, lon1) -> (lat2, lon2)의 진행 방위각(북=0, 시계방향=0~360) 계산"""
    if abs(lat2 - lat1) < 1e-7 and abs(lon2 - lon1) < 1e-7:
        return 0.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dlon = math.radians(lon2 - lon1)
    x = math.sin(dlon) * math.cos(phi2)
    y = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(dlon)
    bearing = math.degrees(math.atan2(x, y))
    return (bearing + 360.0) % 360.0


@st.cache_data(show_spinner=False)
def _arrow_png_bytes(fill_rgba: tuple[int, int, int, int]) -> bytes:
    """위쪽(북=0도)을 가리키는 128x128 투명 배경 화살표 PNG 바이트 생성"""
    outline_rgba = (255, 255, 255, 255)
    size = 128
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    arrow_points = [(64, 10), (110, 110), (64, 84), (18, 110)]
    draw.polygon(arrow_points, fill=fill_rgba, outline=outline_rgba)
    draw.line(arrow_points + [arrow_points[0]], fill=outline_rgba, width=6, joint="curve")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _icon_spec(fill_rgba: tuple[int, int, int, int]) -> dict[str, Any]:
    encoded = base64.b64encode(_arrow_png_bytes(fill_rgba)).decode("ascii")
    return {
        "url": f"data:image/png;base64,{encoded}",
        "width": 128,
        "height": 128,
        "anchorX": 64,
        "anchorY": 64,
        "mask": False,
    }


def _lowplate_mark(value: Any) -> str:
    s = str(value).strip()
    if s == "1":
        return "O"
    if s == "0":
        return "X"
    return "-"


def render_map_legend() -> None:
    """지도 바깥 범례: 일반(빨강) / 저상(초록)"""
    for rgba, label in ((RED_RGBA, "일반"), (GREEN_RGBA, "저상")):
        c_icon, c_text = st.columns([0.4, 12], vertical_alignment="center")
        c_icon.image(_arrow_png_bytes(rgba), width=24)
        c_text.markdown(f"\\- {label}")


# ---------------------------------------------------------------------------
# 5. 화면 렌더링: 홈 / 정류장 / 노선
# ---------------------------------------------------------------------------
def render_home(live: bool, base_url: str) -> None:
    st.title("부산 버스정보시스템 (Busan BIMS)")
    st.caption("공공데이터 오픈API 활용가이드 v2.0 기준 — 검색·즐겨찾기 홈 화면")

    st.subheader("즐겨찾기")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**즐겨찾기 정류장**")
        if st.session_state.fav_stops:
            for s in list(st.session_state.fav_stops):
                b_open, b_del = st.columns([5, 1])
                with b_open:
                    st.button(
                        f"{s['bstopnm']} ({s['arsno']})",
                        key=f"fav_s_{s['bstopid']}",
                        width="stretch",
                        on_click=go_stop,
                        args=(s,),
                    )
                with b_del:
                    st.button(
                        "🗑️",
                        key=f"del_s_{s['bstopid']}",
                        help="즐겨찾기 해제",
                        on_click=toggle_fav_stop,
                        args=(s,),
                    )
        else:
            render_empty_favorite("즐겨찾기한 정류장이 없습니다.")

    with c2:
        st.markdown("**즐겨찾기 노선**")
        if st.session_state.fav_routes:
            for r in list(st.session_state.fav_routes):
                label = f"{r['buslinenum']}번"
                if r.get("startpoint") or r.get("endpoint"):
                    label += f" ({r.get('startpoint', '')} ↔ {r.get('endpoint', '')})"
                b_open, b_del = st.columns([5, 1])
                with b_open:
                    st.button(
                        label,
                        key=f"fav_r_{r['lineid']}",
                        width="stretch",
                        on_click=go_route,
                        args=(r,),
                    )
                with b_del:
                    st.button(
                        "🗑️",
                        key=f"del_r_{r['lineid']}",
                        help="즐겨찾기 해제",
                        on_click=toggle_fav_route,
                        args=(r,),
                    )
        else:
            render_empty_favorite("즐겨찾기한 노선이 없습니다.")

    st.divider()
    query = st.text_input("정류장명, ARS 번호, 또는 버스번호 검색", placeholder="예: 부산시청, 13708, 179, 1010")

    stops = fetch_stops(query, live, base_url)
    routes = fetch_routes(query, live, base_url)

    col_s, col_r = st.columns(2)
    with col_s:
        st.subheader("정류장 검색 (busStopList)")
        for s in stops:
            b_open, b_star = st.columns([5, 1])
            with b_open:
                st.button(
                    f"{s['bstopnm']} [ARS {s['arsno']}]",
                    key=f"open_s_{s['bstopid']}",
                    width="stretch",
                    on_click=go_stop,
                    args=(s,),
                )
            with b_star:
                starred = any(str(x["bstopid"]) == str(s["bstopid"]) for x in st.session_state.fav_stops)
                st.button(
                    "★" if starred else "☆",
                    key=f"star_s_{s['bstopid']}",
                    on_click=toggle_fav_stop,
                    args=(s,),
                )

    with col_r:
        st.subheader("노선 검색 (busInfo)")
        for r in routes:
            b_open, b_star = st.columns([5, 1])
            with b_open:
                info_txt = f"{r['buslinenum']}번 ({r.get('bustype', '')})"
                if r.get("startpoint") or r.get("endpoint"):
                    info_txt += f" — {r.get('startpoint', '')} → {r.get('endpoint', '')}"
                st.button(
                    info_txt,
                    key=f"open_r_{r['lineid']}",
                    width="stretch",
                    on_click=go_route,
                    args=(r,),
                )
            with b_star:
                starred = any(str(x["lineid"]) == str(r["lineid"]) for x in st.session_state.fav_routes)
                st.button(
                    "★" if starred else "☆",
                    key=f"star_r_{r['lineid']}",
                    on_click=toggle_fav_route,
                    args=(r,),
                )


def render_stop(live: bool, base_url: str) -> None:
    stop = st.session_state.selected_stop
    h_title, h_fav = st.columns([5, 1])
    with h_title:
        st.title(f"정류장: {stop['bstopnm']}")
        st.caption(f"정류소ID: {stop['bstopid']} | ARS 번호: {stop['arsno']} | 구분: {stop.get('stoptype', '일반')}")
    with h_fav:
        starred = any(str(x["bstopid"]) == str(stop["bstopid"]) for x in st.session_state.fav_stops)
        st.button(
            "★ 해제" if starred else "☆ 추가",
            key="cur_s_star",
            width="stretch",
            on_click=toggle_fav_stop,
            args=(stop,),
        )

    c_mode, c_ref = st.columns([3, 1])
    with c_mode:
        arr_mode = st.selectbox(
            "도착정보 조회 오퍼레이션 선택",
            ["정류장ID(stopArrByBstopid)", "ARS번호(bitArrByArsno)"],
        )
    with c_ref:
        st.write("")
        if st.button("실시간 도착 새로고침", width="stretch"):
            fetch_stop_arrivals.clear()

    arrivals = fetch_stop_arrivals(str(stop["bstopid"]), str(stop["arsno"]), arr_mode, live, base_url)
    if not arrivals:
        st.info("현재 도착 예정 버스 정보가 없습니다.")
        return

    sorted_arrivals = sorted(arrivals, key=lambda x: eta_sort_key(str(x.get("min1", ""))))
    st.subheader(f"경유 노선 실시간 도착 정보 ({len(sorted_arrivals)}개 노선)")

    for idx, item in enumerate(sorted_arrivals):
        with st.container(border=True):
            c1, c2, c3, c4 = st.columns([2, 2.5, 2.5, 2])
            c1.markdown(f"### {item.get('lineno', '-')}번")
            c1.caption(f"{item.get('bustype', '')} · 순번 {item.get('bstopidx', '-')}")

            bus1_type = "저상" if str(item.get("lowplate1", "")) == "1" else "일반"
            c2.markdown("**앞차 도착정보**")
            c2.write(format_eta_label(str(item.get("min1", "")), str(item.get("station1", ""))))
            c2.caption(f"차량번호: {item.get('carno1') or '-'} ({bus1_type})")

            c3.markdown("**뒷차 도착정보**")
            if item.get("min2") or item.get("station2") or item.get("carno2"):
                bus2_type = "저상" if str(item.get("lowplate2", "")) == "1" else "일반"
                c3.write(format_eta_label(str(item.get("min2", "")), str(item.get("station2", ""))))
                c3.caption(f"차량번호: {item.get('carno2') or '-'} ({bus2_type})")
            else:
                c3.caption("뒷차 정보 없음")

            with c4:
                st.write("")
                route_info = {
                    "lineid": item.get("lineid", ""),
                    "buslinenum": item.get("lineno", ""),
                    "bustype": item.get("bustype", ""),
                    "startpoint": "",
                    "endpoint": item.get("nodenm", stop["bstopnm"]),
                }
                st.button(
                    "노선 버스 위치 지도",
                    key=f"map_btn_{item.get('lineid', idx)}_{idx}",
                    width="stretch",
                    on_click=go_route,
                    args=(route_info,),
                )


def render_route(live: bool, base_url: str) -> None:
    route = st.session_state.selected_route
    h_title, h_fav = st.columns([5, 1])
    with h_title:
        st.title(f"노선: {route.get('buslinenum', '')}번")
        meta_parts = [f"노선ID: {route.get('lineid', '')}"]
        if route.get("bustype"):
            meta_parts.append(f"종류: {route['bustype']}")
        if route.get("startpoint") or route.get("endpoint"):
            meta_parts.append(f"기점→종점: {route.get('startpoint', '')} → {route.get('endpoint', '')}")
        if route.get("headway"):
            meta_parts.append(f"배차간격: {route['headway']}분")
        st.caption(" | ".join(meta_parts))
    with h_fav:
        starred = any(str(x["lineid"]) == str(route["lineid"]) for x in st.session_state.fav_routes)
        st.button(
            "★ 해제" if starred else "☆ 추가",
            key="cur_r_star",
            width="stretch",
            on_click=toggle_fav_route,
            args=(route,),
        )

    if st.button("실시간 버스 위치 새로고침"):
        fetch_route_stations_and_buses.clear()

    records = fetch_route_stations_and_buses(str(route["lineid"]), live, base_url)
    if not records:
        st.info("조회된 노선 정류소 및 버스 위치 데이터가 없습니다.")
        return

    df_all = pd.DataFrame(records).sort_values("bstopidx").reset_index(drop=True)
    df_coords = df_all.dropna(subset=["lat", "lon"]).copy()
    # 정류장 점에 마우스를 올렸을 때 표시할 문구
    df_coords["tip"] = [
        f"정류장: {nm} (순번 {idx})" for nm, idx in zip(df_coords["bstopnm"], df_coords["bstopidx"])
    ]

    next_lat_map: dict[int, float] = {}
    next_lon_map: dict[int, float] = {}
    coord_rows = df_coords.to_dict("records")
    for i in range(len(coord_rows) - 1):
        curr_idx = int(coord_rows[i]["bstopidx"])
        next_lat_map[curr_idx] = float(coord_rows[i + 1]["lat"])
        next_lon_map[curr_idx] = float(coord_rows[i + 1]["lon"])

    df_buses = df_coords[df_coords["carno"].fillna("").astype(str).str.strip() != ""].copy()

    if not df_buses.empty:
        angles: list[float] = []
        dir_labels: list[str] = []
        for _, row in df_buses.iterrows():
            idx_val = int(row["bstopidx"])
            lat1 = float(row["lat"])
            lon1 = float(row["lon"])
            if idx_val in next_lat_map:
                bearing = _compute_bearing_deg(lat1, lon1, next_lat_map[idx_val], next_lon_map[idx_val])
            else:
                dir_code = str(row.get("direction", "")).strip()
                bearing = 90.0 if dir_code in ("1", "상행", "정방향") else (270.0 if dir_code in ("2", "하행", "역방향") else 0.0)

            pydeck_angle = (-bearing) % 360.0
            angles.append(pydeck_angle)
            dir_labels.append(f"{bearing:.0f}°")

        low_flags = [str(v).strip() == "1" for v in df_buses["lowplate"]]
        df_buses["angle"] = angles
        df_buses["heading_deg"] = dir_labels
        df_buses["lowplate_ox"] = [_lowplate_mark(v) for v in df_buses["lowplate"]]
        # 저상버스는 차량번호 뒤에 (저상) 표시
        df_buses["carno_label"] = [
            f"{str(c).strip()}(저상)" if low else str(c).strip()
            for c, low in zip(df_buses["carno"], low_flags)
        ]
        df_buses["tip"] = [
            f"차량: {cl}\n정류장: {nm} (순번 {idx})\n진행방위: {hd}\nGPS시간: {gp}"
            for cl, nm, idx, hd, gp in zip(
                df_buses["carno_label"],
                df_buses["bstopnm"],
                df_buses["bstopidx"],
                df_buses["heading_deg"],
                df_buses["gpsym"],
            )
        ]
        # 저상: 초록 / 일반: 빨강
        icon_red = _icon_spec(RED_RGBA)
        icon_green = _icon_spec(GREEN_RGBA)
        df_buses["icon_data"] = [icon_green if low else icon_red for low in low_flags]

    st.subheader("실시간 운행 버스 위치 지도 (busInfoByRouteld)")
    layers = []

    if not df_coords.empty:
        layers.append(
            pdk.Layer(
                "ScatterplotLayer",
                data=df_coords,
                get_position=["lon", "lat"],
                get_radius=40,
                radius_min_pixels=3,
                radius_max_pixels=8,
                get_fill_color=[148, 163, 184, 170],
                pickable=True,
            )
        )

    if not df_buses.empty:
        layers.append(
            pdk.Layer(
                "IconLayer",
                data=df_buses,
                get_icon="icon_data",
                get_position=["lon", "lat"],
                get_angle="angle",
                size_units="meters",
                get_size=200,
                size_scale=1,
                size_min_pixels=14,
                size_max_pixels=40,
                pickable=True,
            )
        )

    my_loc = st.session_state.get("my_loc")
    use_my_loc = bool(my_loc) and st.session_state.get("focus_me", False)

    # 내 위치 파란 점 표시
    if my_loc:
        df_me = pd.DataFrame([{"lat": my_loc["lat"], "lon": my_loc["lon"]}])
        layers.append(
            pdk.Layer(
                "ScatterplotLayer",
                data=df_me,
                get_position=["lon", "lat"],
                get_radius=30,
                radius_min_pixels=7,
                radius_max_pixels=14,
                get_fill_color=[37, 99, 235, 255],
                stroked=True,
                get_line_color=[255, 255, 255, 255],
                line_width_min_pixels=2,
                pickable=False,
            )
        )

    center_df = df_buses if not df_buses.empty else df_coords
    if use_my_loc or not center_df.empty:
        if use_my_loc:
            view = pdk.ViewState(
                latitude=my_loc["lat"],
                longitude=my_loc["lon"],
                zoom=14,
                pitch=0,
            )
        else:
            valid_busan = center_df[
                center_df["lat"].between(34.9, 35.5) & center_df["lon"].between(128.7, 129.4)
            ]
            target_df = valid_busan if not valid_busan.empty else center_df
            view = pdk.ViewState(
                latitude=float(target_df["lat"].mean()),
                longitude=float(target_df["lon"].mean()),
                zoom=12,
                pitch=0,
            )
        # key가 바뀌면 지도가 새로 만들어져 시작 위치로 다시 이동합니다 (내 위치 버튼용).
        st.pydeck_chart(
            pdk.Deck(
                layers=layers,
                initial_view_state=view,
                tooltip={"text": "{tip}"},
            ),
            width="stretch",
            key=f"route_map_{route.get('lineid', '')}_{st.session_state.get('map_nonce', 0)}",
        )
        render_map_legend()
    else:
        st.info("지도에 표시할 좌표 데이터가 없습니다.")

    c_bus_tbl, c_st_tbl = st.columns(2)
    with c_bus_tbl:
        st.subheader(f"현재 운행 중 버스 ({len(df_buses)}대)")
        if not df_buses.empty:
            st.dataframe(
                df_buses[["carno", "bstopnm", "bstopidx", "heading_deg", "gpsym", "lowplate_ox"]].rename(
                    columns={
                        "carno": "차량번호",
                        "bstopnm": "위치 정류장",
                        "bstopidx": "순번",
                        "heading_deg": "진행방위",
                        "gpsym": "GPS시간",
                        "lowplate_ox": "저상",
                    }
                ),
                width="stretch",
                hide_index=True,
            )
        else:
            st.caption("현재 좌표가 잡힌 운행 차량이 없습니다.")

    with c_st_tbl:
        st.subheader(f"노선 정류소 목록 ({len(df_all)}개)")
        st.dataframe(
            df_all[["bstopidx", "bstopnm", "arsno", "nodekn", "rpoint"]].rename(
                columns={
                    "bstopidx": "순번",
                    "bstopnm": "정류소명",
                    "arsno": "ARS",
                    "nodekn": "노드구분",
                    "rpoint": "회차점",
                }
            ),
            width="stretch",
            hide_index=True,
        )


# ---------------------------------------------------------------------------
# 6. 메인
# ---------------------------------------------------------------------------
def main() -> None:
    init_state()
    inject_css()

    live = bool(get_api_key())
    base_url = DEFAULT_BASE_URL

    with st.sidebar:
        st.header("화면 이동")
        pages = ["홈", "정류장", "노선"]
        choice = st.radio("메뉴", pages, index=pages.index(st.session_state.page))
        if choice != st.session_state.page:
            st.session_state.page = choice
            st.rerun()

        st.divider()
        st.markdown("Busan BIMS API를 사용합니다.")
        st.caption(DEFAULT_BASE_URL)
        render_copy_button(DEFAULT_BASE_URL)
        if not live:
            st.caption('`.streamlit/secrets.toml` 또는 Streamlit Secrets에 `busankey`를 설정하면 실데이터를 호출합니다.')

        st.divider()
        st.markdown("**내 위치**")
        loc = streamlit_geolocation()
        if loc and loc.get("latitude") is not None and loc.get("longitude") is not None:
            st.session_state.my_loc = {
                "lat": float(loc["latitude"]),
                "lon": float(loc["longitude"]),
            }
        if st.session_state.get("my_loc"):
            st.button(
                "지도를 내 위치 중심으로",
                key="btn_focus_me",
                width="stretch",
                on_click=request_focus_me,
            )
            if st.session_state.get("focus_me"):
                st.button(
                    "노선 중심으로 되돌리기",
                    key="btn_focus_route",
                    width="stretch",
                    on_click=clear_focus_me,
                )
        else:
            st.caption("위 버튼을 누르고 브라우저의 위치 권한을 허용하세요.")

    if st.session_state.page == "홈":
        render_home(live, base_url)
    elif st.session_state.page == "정류장":
        render_stop(live, base_url)
    else:
        render_route(live, base_url)


if __name__ == "__main__":
    main()
